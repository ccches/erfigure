# -*- coding: utf-8 -*-
"""MySQL 建表脚本（DDL）→ E-R 图规格（spec.json）导入器。

补上「喂一份 .sql 自动出 E-R 图」这条链的第一环。此前每换一个库都要人肉
读建表脚本、人肉排坐标；本模块把这一步变成可复跑的确定性流程。

职责切分（与本项目既定架构一致 —— LLM 做语义、代码做判定）：

  代码做（确定性，可复跑，不会猜错）：
    · 解析 CREATE TABLE / 列 / 主键 / 唯一键 / 索引 / 注释
    · 按命名约定推断外键：`xxx_id` → 表 `xxx`，或表 `*_xxx`（`author_id` → `sys_author`）
    · 判定 m:n 中间表：两外键指向两个不同实体 + 复合唯一键正好覆盖这两列
    · BFS 分层自动布局 + 菱形避让 + 复用 gen_er 的四项几何自检
    · 忠实报告：哪些结论是「推断」的、哪些判不了、需要什么语义输入

  语义留给 LLM / 人（通过 --config 覆盖文件落盘，不写进代码）：
    · 中文名（表注释缺失，或注释在导出时被破坏时）
    · 联系动词（「包含 / 拥有 / 安置」这类）
    · 哪些 2 外键的表其实是 m:n 联系而不是实体
    · 哪些外键是审计字段，不该进概念模型

用法：
    python ddl_to_spec.py schema.sql -o spec.json
    python ddl_to_spec.py schema.sql -o spec.json --config overrides.json
    python ddl_to_spec.py schema.sql -o spec.json --no-route     # 不跑路由器
    python ddl_to_spec.py schema.sql -o spec.json --detail       # 出「局部图规格」（列作属性椭圆）
                                                                 # 再配 erfigure 的 --view 出多档视图

覆盖文件（全部可选）：
    {
      "entity_labels":   {"teacher": "授课教师"},              # 表名 → 中文名
      "relation_labels": {"lesson.course_id": "包含",          # 「子表.列」→ 动词
                          "enrollment": "选修"},               # 中间表名 → 动词
      "join_tables":     ["enrollment"],                       # 强制判为 m:n 联系
      "force_entities":  [],                                   # 强制判为实体
      "exclude_fks":     ["borrow_record.operator_id"],         # 排除的外键（审计字段）
      "alias":           {"operator": "staff"}                  # 外键词根 → 表名
    }
"""
import argparse
import json
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen_er as G                                      # noqa: E402
import stress_test as S                                 # noqa: E402

KEY_HEADS = ('PRIMARY', 'UNIQUE', 'INDEX', 'KEY', 'CONSTRAINT',
             'FOREIGN', 'FULLTEXT', 'SPATIAL', 'CHECK')
# 分层布局：列距 / 行距 / 画布边距。实测（12 表示例）：
#   330/265 → 2000x1145 直排即全 0，但画布偏大
#   280/235 → 1710x1015 直排 1 处穿框，交给路由器档 1 清掉，四项全 0  ← 默认
#   240/210 → 1490x920  仍全 0，但连线更贴框，`--gap` 可自行收紧
GAPX, GAPY, MARGIN = 280.0, 235.0, 155.0
DECLARED_RE = re.compile(r'FOREIGN\s+KEY\s*\(([^)]*)\)\s*REFERENCES\s+'
                         r'`?([A-Za-z_][\w$]*)`?\s*\(([^)]*)\)', re.I)


# ------------------------------------------------------------------ 文本工具

def _split_top(s, sep=','):
    """按顶层分隔符切分，忽略括号内与引号内的分隔符。"""
    out, depth, cur, quote = [], 0, [], None
    for ch in s:
        if quote:
            cur.append(ch)
            if ch == quote:
                quote = None
            continue
        if ch in "'\"`":
            quote = ch
            cur.append(ch)
            continue
        if ch == '(':
            depth += 1
        elif ch == ')':
            depth -= 1
        if ch == sep and depth == 0:
            out.append(''.join(cur))
            cur = []
        else:
            cur.append(ch)
    if cur:
        out.append(''.join(cur))
    return out


def _unquote(ident):
    return ident.strip().strip('`"[]').strip()


def _col_list(s):
    """取出一组列名。索引定义里会带修饰词：`student_id` ASC, `course_id` ASC USING BTREE
    —— 所以只取每段的**开头标识符**，不整段去引号（否则会得到 'student_id` ASC'）。"""
    out = []
    for piece in _split_top(s):
        m = re.match(r'\s*[`"\[]?([A-Za-z_][\w$]*)', piece)
        if m:
            out.append(m.group(1))
    return out


def detect_broken_comment(s):
    """判断表/列注释是否在导出时被破坏（乱码）。

    实测样例：`COMMENT = '鑷?姩鍖栬?鍒欐棩蹇楄〃'` —— 原文「自动化规则日志表」的
    UTF-8 字节被按 GBK 读了一遍，且其中 2 个字节已被替换成 '?'。对照字节流：

        实际 gbk 字节 : e8 87 3f 8a a8 e5 8c 96 e8 3f e5 88 99 ...
        原文 utf8 字节: e8 87 aa e5 8a a8 e5 8c 96 e8 a7 84 e5 88 99 ...

    丢失的 2 个字节无法用任何解码组合补回来，所以**不做自动还原**（猜出来的
    中文比明说「不可读」更危险）。这里只做检测：命中就标 needs_review，
    由 --config 的 entity_labels 补正确名称。

    判据：含 '?' 且含非 ASCII（正常中文表注释不会带 '?'）。
    """
    if not s:
        return False
    return '?' in s and any(ord(c) > 127 for c in s)


def try_repair_comment(s):
    """对「字节完整、只是被按 GBK 读了一遍」的乱码做无损还原；做不到就返回 None。

    与 detect_broken_comment 的分工：这里只接受**严格成功**的还原
    （encode('gbk') → decode('utf-8') 全程无错、结果又确实变了），
    一旦出现 '?'（字节已丢）就老实返回 None，不猜。
    """
    if not s or not any(ord(c) > 127 for c in s):
        return None
    if detect_broken_comment(s):
        return None
    try:
        fixed = s.encode('gbk').decode('utf-8')
    except (UnicodeEncodeError, UnicodeDecodeError):
        return None
    if fixed == s or not any('\u4e00' <= c <= '\u9fff' for c in fixed):
        return None
    return fixed


# ------------------------------------------------------------------ 解析 DDL

def parse_ddl(text):
    """把建表脚本切成表结构列表。只认 CREATE TABLE，不执行任何 SQL。"""
    tables = []
    pat = re.compile(r'CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?'
                     r'`?([A-Za-z_][\w$]*)`?\s*\(', re.I)
    for m in pat.finditer(text):
        name = m.group(1)
        # 从 '(' 之后扫描到配对的那个 ')'（类型里的 decimal(10,2) 也算深度）
        i, depth = m.end(), 1
        while i < len(text) and depth > 0:
            if text[i] == '(':
                depth += 1
            elif text[i] == ')':
                depth -= 1
            i += 1
        body, tail_end = text[m.end():i - 1], text[i:]
        semi = tail_end.find(';')
        tail = tail_end if semi < 0 else tail_end[:semi]

        t = {'name': name, 'cols': [], 'pk': [], 'unique': [], 'index': [],
             'declared_fks': [], 'raw_comment': '', 'comment': '',
             'comment_broken': False, 'comment_repaired': False}
        # 表选项里 COMMENT 有两种写法：`COMMENT = 'x'` 与 `COMMENT 'x'`（后者更常见）。
        cm = re.search(r"COMMENT\s*=?\s*'((?:[^']|'')*)'", tail, re.I)
        if cm:
            raw = cm.group(1).replace("''", "'")
            t['raw_comment'] = raw
            if detect_broken_comment(raw):
                t['comment_broken'] = True
            else:
                fixed = try_repair_comment(raw)
                t['comment_repaired'] = fixed is not None
                t['comment'] = fixed or raw

        for item in _split_top(body):
            it = item.strip()
            if not it:
                continue
            head = re.match(r'^[`"]?([A-Za-z_][\w$]*)', it)
            if head and head.group(1).upper() in KEY_HEADS:
                up = it.upper()
                # 不能只看行首是不是 FOREIGN —— 常见写法是
                #   CONSTRAINT `fk_x` FOREIGN KEY (`col`) REFERENCES `t` (`id`)
                # 行首是 CONSTRAINT，按行首判会被误当成 INDEX 而把外键整条丢掉。
                if re.search(r'FOREIGN\s+KEY', it, re.I):
                    fm = DECLARED_RE.search(it)
                    if fm:
                        t['declared_fks'].append(
                            {'cols': _col_list(fm.group(1)), 'ref': fm.group(2)})
                    continue
                if up.startswith('PRIMARY'):
                    pm = re.search(r'\(([^)]*)\)', it)
                    if pm:
                        t['pk'] = _col_list(pm.group(1))
                    continue
                if up.startswith('UNIQUE'):
                    um = re.search(r'\(([^)]*)\)', it)
                    if um:
                        t['unique'].append(_col_list(um.group(1)))
                    continue
                im = re.search(r'\(([^)]*)\)', it)
                if im:
                    t['index'].append(_col_list(im.group(1)))
                continue
            cm2 = re.search(r"COMMENT\s+'((?:[^']|'')*)'", it, re.I)
            ctex = cm2.group(1).replace("''", "'") if cm2 else ''
            # 行内主键：`id bigint AUTO_INCREMENT PRIMARY KEY` —— 极常见写法，
            # 以前只认表级 PRIMARY KEY(...)，会把这类表的主键整张丢掉（PK=-）。
            # 判据要在「列定义」里找，且不能被 COMMENT 文本里的字样骗到。
            if re.search(r'\bPRIMARY\s+KEY\b', re.sub(r"COMMENT\s+'(?:[^']|'')*'", '', it, flags=re.I), re.I):
                cname = _unquote(it.split()[0])
                if cname not in t['pk']:
                    t['pk'].append(cname)
            t['cols'].append({
                'name': _unquote(it.split()[0]),
                'type': (re.match(r'^[`"]?[A-Za-z_][\w$]*[`"]?\s+(\S+)', it) or
                         [None, ''])[1],
                'not_null': bool(re.search(r'\bNOT\s+NULL\b', it, re.I)),
                'comment': ctex,
                'comment_broken': detect_broken_comment(ctex),
            })
        tables.append(t)
    return tables


# ------------------------------------------------------------------ 语义推定

def infer_fk_target(stem, names, alias):
    """外键词根 → 目标表。支持显式别名，也支持 `*_词根` 兜底。

    `author_id` → 没有表叫 author，但有 sys_author，靠 `*_author` 命中；
    `record_id` → borrow_record，同理。两个及以上候选则判不了，返回 None
    （宁可不判也不乱连）。
    """
    if stem in alias:
        return alias[stem] if alias[stem] in names else None
    exact = [n for n in names if n == stem]
    if len(exact) == 1:
        return exact[0]
    suf = [n for n in names if n.endswith('_' + stem)]
    if len(suf) == 1:
        return suf[0]
    return None


def analyse(tables, cfg):
    """结构化判定：外键、中间表、被排除的列、判不了的列。"""
    names = [t['name'] for t in tables]
    by = {t['name']: t for t in tables}
    alias = cfg.get('alias', {})
    forced_join = set(cfg.get('join_tables', []))
    forced_ent = set(cfg.get('force_entities', []))
    excl = set(cfg.get('exclude_fks', []))

    report = {'fk': [], 'unresolved': [], 'excluded': [], 'join': [], 'broken': []}

    # 1) 外键：显式约束优先，其次命名约定
    for t in tables:
        t['fks'] = []
        declared = {}
        for d in t['declared_fks']:
            for c in d['cols']:
                declared[c] = d['ref']
        for c in t['cols']:
            col = c['name']
            if col == 'id' or not col.lower().endswith('_id'):
                continue
            if col in declared:
                t['fks'].append({'col': col, 'ref': declared[col], 'method': 'declared'})
                continue
            stem = col[:-3]
            tgt = infer_fk_target(stem, names, alias)
            if tgt is None:
                report['unresolved'].append({'table': t['name'], 'col': col,
                                             'stem': stem})
            else:
                t['fks'].append({'col': col, 'ref': tgt, 'method': 'naming'})
        # 声明了但列名不以 _id 结尾的外键（少见，但别漏）
        for c, ref in declared.items():
            if not any(f['col'] == c for f in t['fks']):
                t['fks'].append({'col': c, 'ref': ref, 'method': 'declared'})

    # 2) 中间表判定
    for t in tables:
        refs = []
        for f in t['fks']:
            if f['ref'] not in refs:
                refs.append(f['ref'])
        t['join_refs'] = refs
        t['is_join'] = False
        if t['name'] in forced_ent:
            continue
        if t['name'] in forced_join:
            t['is_join'] = True
            t['join_why'] = 'config 指定'
            continue
        if len(refs) != 2:
            continue
        fkcols = set(f['col'] for f in t['fks'])
        # 复合键可能是 PRIMARY KEY(`a_id`,`b_id`)（标准中间表写法），也可能是
        # UNIQUE INDEX uk_x(`a_id`,`b_id`)（带代理主键时的写法）—— 两种都要认。
        pk_hit = len(t['pk']) == 2 and set(t['pk']) == fkcols
        uk_hit = any(len(u) == 2 and set(u) == fkcols for u in t['unique'])
        if pk_hit or uk_hit:
            t['is_join'] = True
            t['join_why'] = ('两外键 + 复合主键(%s)' % ','.join(sorted(fkcols))
                             if pk_hit else
                             '两外键 + 复合唯一键(%s)' % ','.join(sorted(fkcols)))

    # 3) 排除项 / 判定不了项
    for t in tables:
        keep = []
        for f in t['fks']:
            key = '%s.%s' % (t['name'], f['col'])
            if key in excl:
                report['excluded'].append({'key': key, 'ref': f['ref']})
            else:
                keep.append(f)
        t['fks'] = keep
    for t in tables:
        if t['comment_broken']:
            report['broken'].append({'table': t['name'], 'raw': t['raw_comment']})

    return report


# ------------------------------------------------------------------ 生成规格

def _norm_label(s, cfg):
    """表注释通常是「设备类型表」这种带「表」后缀的写法；图里要的是「设备类型」。
    （可通过 config 的 strip_table_suffix=false 关掉）"""
    s = (s or '').strip()
    if cfg.get('strip_table_suffix', True) and len(s) > 1 and s.endswith('表'):
        s = s[:-1]
    return s


def build_spec(tables, cfg, report):
    names = [t['name'] for t in tables]
    labels = cfg.get('entity_labels', {})
    rlabels = cfg.get('relation_labels', {})
    ents_meta, rels_meta = [], []

    for t in tables:
        if t['is_join']:
            report['join'].append({'table': t['name'], 'why': t['join_why'],
                                   'refs': t['join_refs']})
            a, b = t['join_refs'][0], t['join_refs'][1]
            rels_meta.append({'label': rlabels.get(t['name'],
                                                   _norm_label(t['comment'], cfg) or t['name']),
                              'a': a, 'b': b, 'ca': 'm', 'cb': 'n',
                              'from': '中间表 ' + t['name'],
                              'label_src': 'config' if t['name'] in rlabels else 'auto'})
        else:
            cn = labels.get(t['name']) or _norm_label(t['comment'], cfg) or t['name']
            ents_meta.append({'id': t['name'], 'label': cn, 'table': t['name'],
                              'label_src': ('config' if t['name'] in labels else
                                            'comment' if t['comment'] else 'table-name')})
            for f in t['fks']:
                key = '%s.%s' % (t['name'], f['col'])
                rels_meta.append({'label': rlabels.get(key, '关联'),
                                  'a': f['ref'], 'b': t['name'], 'ca': '1', 'cb': 'n',
                                  'from': key,
                                  'label_src': 'config' if key in rlabels else 'auto'})
                report['fk'].append({'key': key, 'ref': f['ref'],
                                     'method': f['method']})

    # 只保留两端都在实体集合里的联系（外键指向中间表这种少见情况直接剔除并报告）
    ent_ids = set(e['id'] for e in ents_meta)
    kept, dropped = [], []
    for r in rels_meta:
        if r['a'] in ent_ids and r['b'] in ent_ids:
            kept.append(r)
        else:
            dropped.append(r)
    report['dropped_relations'] = dropped
    return ents_meta, kept


# ------------------------------------------------------------------ 升格为局部图规格

def _col_label(c, table=None, attr_labels=None):
    """列的显示名：attr_labels 覆盖 > 列注释 > 列名。

    attr_labels 用 `表名.列名` 定位（也可只写列名，全局生效），例如
        {"fitness_profile.period_cycle_days": "周期天数",
         "week_structure": "周结构"}
    列注释常常是给开发看的说明句（枚举取值、JSON 结构、注意事项），
    直接当属性名会溢出椭圆 —— 这里给一个显式的覆盖口。
    """
    if attr_labels:
        if table:
            hit = attr_labels.get('%s.%s' % (table, c['name']))
            if hit:
                return hit
        hit = attr_labels.get(c['name'])
        if hit:
            return hit
    return (c.get('comment') or '').strip() or c['name']


def build_detail(tables, entities, relations, attr_labels=None):
    """把「总图规格」升格成「局部图规格」——实体/联系转节点，列转属性椭圆。

    列怎么取舍（概念模型口径，不是物理表口径）：
      · 主键列      → 保留，画成带下划线的主键属性
      · 外键列      → 不画（它已经被那条联系表达了，再画一遍是重复）
      · 其余列      → 全画
      · m:n 中间表除两个外键之外的列 → 挂到那条联系自己的菱形上
        （对应「联系也可以有属性」，如「选修」上的成绩 / 学期）

    属性一律**不带坐标**，交给 gen_er_detail.layout_attrs 自动排位 —— 于是
    同一份规格配上 `--view global|basic|full` 就能出三种图。
    """
    by = {t['name']: t for t in tables}
    nodes, rel_list = {}, []
    for eid, label, table, cx, cy in entities:
        nodes[eid] = {'kind': 'rect', 'label': label, 'sub': table,
                      'cx': round(cx, 1), 'cy': round(cy, 1)}
    for i, (label, a, b, cx, cy, ca, cb) in enumerate(relations):
        rid = 'rel%d' % i
        nodes[rid] = {'kind': 'diamond', 'label': label,
                      'cx': round(cx, 1), 'cy': round(cy, 1)}
        rel_list.append([rid, a, b, ca, cb])

    attrs = []
    for eid, label, table, cx, cy in entities:          # ① 实体列
        t = by.get(table)
        if not t:
            continue
        fkcols = set(f['col'] for f in t['fks'])
        for c in t['cols']:
            if c['name'] in fkcols:
                continue
            attrs.append([eid, _col_label(c, table, attr_labels), c['name'] in t['pk']])

    # ② 联系自身列：只有 m:n 联系（ca=='m'）才承载中间表自己的列。
    # 同一对实体之间可能既有 m:n 联系、又有普通 1:n 外键 —— 例如「家庭 ─加入─ 用户」
    # 与「家庭.creator_id → 用户」共存，两条菱形连的是同一对实体。此前只按
    # frozenset(a,b) 配对，两条都会命中中间表，把成员ID/家庭角色/加入时间重复挂到
    # 「创建」菱形上。改按 ca 区分，且同一实体对只认第一条 m:n 联系。
    join_by_pair = {frozenset(t['join_refs']): t
                    for t in tables
                    if t['is_join'] and len(t.get('join_refs') or []) == 2}
    used_pairs = set()
    for rid, a, b, ca, cb in rel_list:                   # ② 联系自身列
        if ca != 'm':
            continue
        pair = frozenset((a, b))
        jt = join_by_pair.get(pair)
        if not jt or pair in used_pairs:
            continue
        used_pairs.add(pair)
        fkcols = set(f['col'] for f in jt['fks'])
        for c in jt['cols']:
            if c['name'] in fkcols:
                continue
            attrs.append([rid, _col_label(c, jt['name'], attr_labels), False])

    return {'nodes': nodes, 'attrs': attrs, 'relations': rel_list}


# ------------------------------------------------------------------ 自动布局

def layered_layout(ids, pairs):
    """BFS 分层：从度数最大的实体起，逐层往下；同层按表名排序（可复现）。"""
    adj = {i: set() for i in ids}
    for a, b in pairs:
        adj[a].add(b)
        adj[b].add(a)
    root = sorted(ids, key=lambda k: (-len(adj[k]), k))[0] if ids else None
    lv, q = {root: 0}, [root]
    while q:
        u = q.pop(0)
        for v in sorted(adj[u]):
            if v not in lv:
                lv[v] = lv[u] + 1
                q.append(v)
    for i in ids:
        lv.setdefault(i, 0)
    layers = {}
    for i, l in lv.items():
        layers.setdefault(l, []).append(i)
    widest = max(len(v) for v in layers.values())
    W = MARGIN * 2 + (widest - 1) * GAPX
    H = MARGIN * 2 + (len(layers) - 1) * GAPY
    pos = {}
    for l in sorted(layers):
        row = sorted(layers[l])
        x0 = (W - (len(row) - 1) * GAPX) / 2.0
        for i, k in enumerate(row):
            pos[k] = (x0 + i * GAPX, MARGIN + l * GAPY)
    return pos, W, H


def place_diamonds(ents, rels_meta):
    """菱形优先放连线中点，被挡就沿连线法向两侧推开（与手工排版同思路）。

    输入 rels_meta 是 dict 列表（含 label/a/b/ca/cb），输出 gen_er 要的元组列表。
    """
    get = {e[0]: e for e in ents}
    placed, out, cant = [], [], 0
    for r in sorted(rels_meta, key=lambda x: (x['a'], x['b'], x['label'])):
        ax, ay = get[r['a']][3], get[r['a']][4]
        bx, by = get[r['b']][3], get[r['b']][4]
        mx, my = (ax + bx) / 2.0, (ay + by) / 2.0
        dx, dy = bx - ax, by - ay
        L = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / L, dx / L
        spot = None
        for step in range(S.DIAMOND_TRIES):
            cand = [(mx, my)] if step == 0 else [
                (mx + nx * step * S.DIAMOND_STEP, my + ny * step * S.DIAMOND_STEP),
                (mx - nx * step * S.DIAMOND_STEP, my - ny * step * S.DIAMOND_STEP)]
            for (px, py) in cand:
                p = S.dia_poly(px, py)
                if any(S.hit(p, S.rect_poly(e[3], e[4])) for e in ents):
                    continue
                if any(S.hit(p, q) for q in placed):
                    continue
                spot = (px, py)
                break
            if spot:
                break
        if not spot:
            spot = (mx, my)
            cant += 1
        placed.append(S.dia_poly(*spot))
        out.append((r['label'], r['a'], r['b'], spot[0], spot[1], r['ca'], r['cb']))
    return out, cant


# ------------------------------------------------------------------ 主流程

def load_config(path):
    if not path:
        return {}
    with open(path, encoding='utf-8') as f:
        cfg = json.load(f)
    for k in ('entity_labels', 'relation_labels', 'alias', 'attr_labels'):
        cfg.setdefault(k, {})
    for k in ('join_tables', 'force_entities', 'exclude_fks'):
        cfg.setdefault(k, [])
    return cfg


def convert(sql_text, cfg, do_route=True, optimize=None, detail=False):
    tables = parse_ddl(sql_text)
    if not tables:
        raise SystemExit('没有解析到任何 CREATE TABLE —— 确认输入是建表脚本')
    report = analyse(tables, cfg)
    ents_meta, rels_meta = build_spec(tables, cfg, report)

    pairs = set((r['a'], r['b']) for r in rels_meta)
    pos, W, H = layered_layout([e['id'] for e in ents_meta], pairs)
    ents = [(e['id'], e['label'], e['table'], pos[e['id']][0], pos[e['id']][1])
            for e in ents_meta]
    rels, cant = place_diamonds(ents, rels_meta)

    spec = {'entities': [list(e) for e in ents], 'relations': [list(r) for r in rels],
            'W': W, 'H': H}
    route = None
    if do_route:
        import route_engine as R
        route = R.route(spec['entities'], spec['relations'], W, H)
        if route.get('optimized'):
            o = route['optimized']
            spec = {'entities': o['entities'], 'relations': o['relations'],
                    'W': o['W'], 'H': o['H']}

    G.ENTITIES, G.RELATIONS, G.W, G.H = (spec['entities'], spec['relations'],
                                         spec['W'], spec['H'])
    _svg, chk = G.build()

    meta = {'tables_parsed': [{'name': t['name'], 'comment': t['comment'],
                               'comment_raw': t['raw_comment'],
                               'comment_broken': t['comment_broken'],
                               'pk': t['pk'], 'columns': len(t['cols']),
                               'is_join': t['is_join'],
                               'join_why': t.get('join_why', '')} for t in tables],
            'labels': {'entities': {e['id']: {'label': e['label'],
                                              'source': e['label_src']}
                                    for e in ents_meta},
                       'relations': {r['from']: {'label': r['label'],
                                                 'source': r['label_src']}
                                     for r in rels_meta}},
            'inferred_fks': report['fk'],
            'excluded_fks': report['excluded'],
            'unresolved_id_columns': report['unresolved'],
            'join_tables': report['join'],
            'broken_comments': report['broken'],
            'dropped_relations': [r['from'] for r in report['dropped_relations']],
            'diamonds_fallback_to_midpoint': cant,
            'self_check': {k: chk[k] for k in ('rect_out', 'box_overlap',
                                               'line_cross', 'line_thru')},
            'route': ({k: route[k] for k in ('tier', 'engine', 'passed', 'action',
                                             'reason')} if route else None)}

    out = spec
    if detail:
        # 升格成局部图规格：列 → 属性椭圆（坐标留空，出图时按 --view 自动排位）
        import gen_er_detail as D
        d = build_detail(tables, spec['entities'], spec['relations'],
                         cfg.get('attr_labels'))
        d['W'], d['H'] = spec['W'], spec['H']
        # 用副本跑一次自动排位 + 自检，只为报告「详图口径下放不放得下」，不改写出的坐标
        probe = {'W': d['W'], 'H': d['H'],
                 'nodes': {k: dict(v) for k, v in d['nodes'].items()},
                 'attrs': [tuple(a) for a in d['attrs']],
                 'relations': [tuple(r) for r in d['relations']]}
        placed, failed = D.layout_attrs(probe)
        _s, dchk = D.build(probe)
        meta['detail'] = {
            'attrs_total': len(d['attrs']),
            'attrs_key': sum(1 for a in d['attrs'] if a[2]),
            'entities': sum(1 for n in d['nodes'].values() if n['kind'] == 'rect'),
            'relations': len(d['relations']),
            'auto_placed': placed, 'auto_failed': failed,
            'self_check': {k: dchk[k] for k in ('rect_out', 'box_overlap',
                                                'line_cross', 'line_thru')},
        }
        out = d

    out['_meta'] = meta
    out['_check'] = chk
    return out


def print_report(spec, out_path=None):
    m = spec['_meta']
    print('== 解析 ==')
    for t in m['tables_parsed']:
        tag = 'm:n 联系' if t['is_join'] else '实体'
        note = ''
        if t['comment_broken']:
            note = '  ⚠ 注释乱码（原件字节已坏，需语义层补名）'
        elif not t['comment']:
            note = '  ⚠ 无表注释（已回退用表名）'
        print('  %-22s %-8s %2d 列  PK=%-4s  %s%s'
              % (t['name'], tag, t['columns'], ','.join(t['pk']) or '-',
                 t['comment'] or t['comment_raw'] or '(无)', note))
    print('  → 实体 %d 个 / m:n 联系 %d 个'
          % (sum(1 for t in m['tables_parsed'] if not t['is_join']),
             sum(1 for t in m['tables_parsed'] if t['is_join'])))
    print()
    print('== 外键推断（%d 条）==' % len(m['inferred_fks']))
    for f in m['inferred_fks']:
        print('  %-34s → %-22s [%s]' % (f['key'], f['ref'], f['method']))
    if m['excluded_fks']:
        print('  -- 按 config 排除（审计字段，不进概念模型）--')
        for f in m['excluded_fks']:
            print('  %-34s → %-22s' % (f['key'], f['ref']))
    if m['unresolved_id_columns']:
        print('  -- 判不了的外键列（词根找不到对应表，需语义层决定）--')
        for f in m['unresolved_id_columns']:
            print('  %-34s 词根「%s」无匹配表' % (f['table'] + '.' + f['col'], f['stem']))
    print()
    print('== 命名 ==')
    by_src = {}
    for k, v in m['labels']['entities'].items():
        by_src.setdefault(v['source'], []).append(k)
    for src in sorted(by_src):
        print('  实体中文名 来自 %-11s : %s' % (src, ', '.join(sorted(by_src[src]))))
    rel_auto = [k for k, v in m['labels']['relations'].items() if v['source'] == 'auto']
    if rel_auto:
        print('  ⚠ 联系动词仍是默认「关联」（未在 config 指定）:', ', '.join(rel_auto))
    print()
    print('== 布局与自检 ==')
    print('  画布 %dx%d   菱形退回中点 %d 条' % (spec['W'], spec['H'],
                                              m['diamonds_fallback_to_midpoint']))
    c = m['self_check']
    print('  rect_out=%d  box_overlap=%d  line_cross=%d  line_thru=%d'
          % (c['rect_out'], c['box_overlap'], c['line_cross'], c['line_thru']))
    if m.get('route'):
        r = m['route']
        print('  路由器: 档 %s (%s) passed=%s' % (r['tier'], r['engine'], r['passed']))
        print('          %s' % r['reason'])
    if m.get('detail'):
        d = m['detail']
        print()
        print('== 局部图规格（列 → 属性椭圆）==')
        print('  %d 实体 / %d 联系 / %d 属性（其中主键 %d 条）'
              % (d['entities'], d['relations'], d['attrs_total'], d['attrs_key']))
        print('  自动排位: 放置 %d / 失败 %d' % (d['auto_placed'], d['auto_failed']))
        dc = d['self_check']
        print('  详图口径自检  rect_out=%d  box_overlap=%d  line_cross=%d  line_thru=%d'
              % (dc['rect_out'], dc['box_overlap'], dc['line_cross'], dc['line_thru']))
    if out_path:
        print('\nSPEC -> %s' % out_path)
    hard = c['rect_out'] or c['box_overlap'] or c['line_thru']
    if m.get('detail'):
        dc = m['detail']['self_check']
        hard = hard or dc['rect_out'] or dc['box_overlap'] or dc['line_thru']
    return 0 if not hard else 1


def main(argv=None):
    global GAPX, GAPY, MARGIN
    ap = argparse.ArgumentParser(description='MySQL DDL → E-R 图规格')
    ap.add_argument('sql', help='建表脚本（.sql）')
    ap.add_argument('-o', '--out', help='输出的 spec.json')
    ap.add_argument('-c', '--config', help='语义覆盖文件（.json）')
    ap.add_argument('--gap', help='分层布局的列距,行距（默认 %.0f,%.0f）'
                                  % (GAPX, GAPY))
    ap.add_argument('--margin', type=float, help='画布边距（默认 %.0f）' % MARGIN)
    ap.add_argument('--no-route', action='store_true', help='不跑路由器，直接用直排坐标')
    ap.add_argument('--detail', action='store_true',
                    help='输出「局部图规格」（nodes + attrs + relations，列作属性椭圆）；'
                         '再配 erfigure gen/detail/views 的 --view 出多档视图')
    ap.add_argument('--quiet', action='store_true', help='只输出 spec，不打印报告')
    a = ap.parse_args(argv)

    if a.gap:
        gx, gy = a.gap.split(',')
        GAPX, GAPY = float(gx), float(gy)
    if a.margin is not None:
        MARGIN = a.margin

    enc = 'utf-8'
    try:
        with open(a.sql, encoding=enc) as f:
            text = f.read()
    except UnicodeDecodeError:
        with open(a.sql, encoding='gbk', errors='replace') as f:
            text = f.read()

    spec = convert(text, load_config(a.config), do_route=not a.no_route,
                   detail=a.detail)
    out = a.out or os.path.splitext(a.sql)[0] + '.spec.json'
    out = os.path.abspath(out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    keys = ('nodes', 'attrs', 'relations', 'W', 'H', '_meta') if a.detail \
        else ('entities', 'relations', 'W', 'H', '_meta')
    payload = {k: spec[k] for k in keys}
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)
    if a.quiet:
        print(out)
        return 0
    return print_report(spec, out)


if __name__ == '__main__':
    sys.exit(main())
