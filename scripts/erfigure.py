#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""erfigure —— E-R 图工具链的统一入口。

一条命令覆盖「建表脚本 / 规格 JSON → 矢量 E-R 图」的全过程：

    erfigure gen      spec.json -o fig.svg        总图（实体 + 联系 + 基数）
    erfigure detail   spec.json -o detail.svg     局部图（属性椭圆，主键带下划线）
    erfigure detail   spec.json --view basic      同一份规格换成「基本图」口径
    erfigure views    spec.json -d figs/          一份规格 → 三档视图各出一张
    erfigure entities spec.json -o figs/          一张表一张图：每个节点一张单体属性图
    erfigure entities spec.json -o figs/ --html album.html   同上 + 整体图 + 一份图册页面
    erfigure web      spec.json -o editor.html    单文件拖拽微调编辑器（离线 HTML）
    erfigure from-ddl schema.sql -c cfg.json -o spec.json [--detail] [--views DIR]
    erfigure route    spec.json                   该走哪一档引擎（结论 + 证据）
    erfigure check    spec.json                   只跑四项自检，不落盘

三种视图档位（--view）—— 范围由规格决定，档位只决定属性画到多深：
    global  0 属性    全局（总）E-R 图
    basic   只剩主键   基本 E-R 图
    full    全部属性   局部（详）E-R 图   ← 默认

分工（这是本工具的架构前提，不是建议）：
  · 语义（哪些表是实体、联系动词、中文名、哪些外键是审计字段）→ 由 LLM 或人给。
  · 几何（坐标、避让、布局）与判定（自检、选档）→ 全部由脚本算。
  · LLM **不得覆盖**自检结论 —— 档位与合格判定是纯函数，见 route_engine.py。
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

__version__ = '0.9.0'


# ----------------------------------------------------------------- 子命令实现

# --------------------------------------------------- PNG（可选，附赠而非主产物）

RESVG_PKG = os.path.join('@resvg', 'resvg-js')


def _node_modules_candidates():
    """可能装着 @resvg/resvg-js 的 node_modules 目录（按可信度排序）。

    三处常见位置：仓库里自己装的、NODE_PATH 指定的、WorkBuddy 沙箱的 node 工作区
    （这台机器上 resvg 就装在那里）。只有真的存在该包才会被返回 —— 找不到就当成没装，
    不猜、不装、不联网。
    """
    cands = [os.path.normpath(os.path.join(HERE, os.pardir, 'node_modules')),
             os.path.normpath(os.path.join(HERE, os.pardir, os.pardir, 'node_modules'))]
    cands += [p for p in (os.environ.get('NODE_PATH') or '').split(os.pathsep) if p]
    cands.append(os.path.join(os.path.expanduser('~'), '.workbuddy', 'binaries',
                              'node', 'workspace', 'node_modules'))
    out = []
    for p in cands:
        p = os.path.normpath(p)
        if p not in out and os.path.isdir(os.path.join(p, RESVG_PKG)):
            out.append(p)
    return out


def svg_dir_to_png(svg_dir, quiet=False):
    """把一个目录里的 SVG 栅格化成 <dir>/png/*.png（2×，白底）。

    依赖可选的 node + @resvg/resvg-js。缺任一样都只是**跳过并说明**，不把已经出好的
    SVG 那一趟搞成失败 —— PNG 是附赠，SVG 才是主产物。返回 True 表示确实渲了。
    """
    import shutil
    import subprocess
    node = shutil.which('node') or shutil.which('node.exe')
    if not node:
        if not quiet:
            print('  未出 PNG：没找到 node（SVG 本身可直接插 Word 2016+ / LibreOffice）')
        return False
    env = dict(os.environ)
    extra = _node_modules_candidates()
    if extra:
        keep = [p for p in [env.get('NODE_PATH')] if p]
        env['NODE_PATH'] = os.pathsep.join(extra + keep)
    r = subprocess.run([node, os.path.join(HERE, 'render_svg2png.js'), svg_dir],
                       capture_output=True, env=env)
    out = (r.stdout + r.stderr).decode('utf-8', 'replace').strip()
    if 'not installed' in out:
        if not quiet:
            print('  未出 PNG：没装 @resvg/resvg-js —— 需要时先跑一次\n'
                  '    npm install @resvg/resvg-js --no-audit --no-fund')
        return False
    if r.returncode != 0:
        if not quiet:
            print('  未出 PNG：渲染失败（%s）'
                  % (out.splitlines()[-1] if out else '无输出'))
        return False
    if not quiet:
        for line in out.splitlines():
            print('  ' + line)
    return True


def _leading_spec(argv):
    """把首个位置参数解释为「输入规格」。

    gen_er.py / gen_er_detail.py 的旧式位置参数是**输出路径**（为兼容老命令），
    而统一 CLI 里 `erfigure gen spec.json -o out.svg` 的直觉读法是「输入规格 +
    输出路径」。两种含义都合法，所以在这里显式翻译成 --spec，避免 argparse
    把 spec.json 吃成 out_pos（那样会静默画出内置示例图，是个很难发现的坑）。
    """
    argv = list(argv)
    if argv and not argv[0].startswith('-'):
        return ['--spec', argv[0]] + argv[1:]
    return argv


def cmd_gen(argv):
    """总图：实体矩形 + 联系菱形 + 基数标注。"""
    import gen_er
    return gen_er.main(_leading_spec(argv))


def cmd_detail(argv):
    """局部图：含属性椭圆（主键下划线）与联系自身属性。--view 可切档位。"""
    import gen_er_detail
    return gen_er_detail.main(_leading_spec(argv))


def cmd_views(argv):
    """一份规格 → 多档视图各出一张（总图 / 基本图 / 详图），共用同一套骨架坐标。

    加 --focus 可先切出「局部子图」再出图 —— 范围（多大）与档位（多深）两轴正交。
    """
    ap = argparse.ArgumentParser(prog='erfigure views',
                                 description='一份规格 → 多档属性视图（global/basic/full）')
    ap.add_argument('spec', help='规格 JSON（局部图格式：nodes + attrs + relations）')
    ap.add_argument('-d', '--outdir', required=True, help='输出目录')
    ap.add_argument('--stem', help='文件名主干（默认取规格文件名）')
    ap.add_argument('--views', default='global,basic,full',
                    help='要出哪几档，逗号分隔（默认 global,basic,full）')
    ap.add_argument('--focus', help='先切局部：以该实体为中心取子图')
    ap.add_argument('--depth', type=int, default=1,
                    help='取局部时往外扩几跳（实体到实体算一跳，默认 1）')
    a = ap.parse_args(argv)

    import gen_er_detail as D
    views = [v.strip() for v in a.views.split(',') if v.strip()]
    bad = [v for v in views if v not in D.VIEW_MODES]
    if bad:
        ap.error('未知档位 %s，可选 %s' % (','.join(bad), '/'.join(D.VIEW_MODES)))
    stem = a.stem or os.path.splitext(os.path.basename(a.spec))[0]
    if a.focus:
        stem += '-' + a.focus
    outdir = os.path.abspath(a.outdir)
    os.makedirs(outdir, exist_ok=True)
    rc = 0
    for v in views:
        spec = D.load_spec(a.spec)
        if a.focus:
            import scope
            spec = scope.extract(spec, a.focus, a.depth)
        D.apply_view(spec, v)
        _placed, _failed = D.layout_attrs(spec)
        svg, chk = D.build(spec)
        out = os.path.join(outdir, '%s-%s.svg' % (stem, v))
        with open(out, 'w', encoding='utf-8', newline='\n') as f:
            f.write(svg)
        hard = any(chk[k] for k in ('rect_out', 'box_overlap', 'line_cross', 'line_thru'))
        rc = rc or (1 if hard else 0)
        print('%-32s view=%-6s attrs=%2d size=%dx%d  rect_out=%d  box_overlap=%d  '
              'line_cross=%d  line_thru=%d'
              % (os.path.basename(out), v, len(spec['attrs']), spec['W'], spec['H'],
                 chk['rect_out'], chk['box_overlap'], chk['line_cross'], chk['line_thru']))
    return rc


def cmd_scope(argv):
    """以某个实体为中心切出局部子图（大 schema 拆图那一档的机械化实现）。"""
    import scope
    return scope.main(argv)


def _esc_html(s):
    return (s.replace('&', '&amp;').replace('<', '&lt;')
             .replace('>', '&gt;').replace('"', '&quot;'))


def build_album(items, title, sub, out, quiet=False):
    """把若干张图合成一份「左侧目录 / 右侧大图」的离线图册（单文件 HTML）。

    每张图预置在页面里，切换零重建；支持筛选、键盘翻页与缩放。

    图册里的每一张**都能拖**：模板会内联 webui/erfigure-core.js（与
    scripts/gen_er_detail.py 逐行对照的那份几何实现），每项再带上自己的
    几何数据（items[i]['spec']），于是「查看」与「微调」是同一个页面 ——
    拖着改完可以直接导出 SVG / PNG / 坐标。每张图的改动各自独立。

    数据来源仍是已经写出的产物：`items[i]['svg']` 是磁盘上那份 .svg 的字节
    （未改动时导出即原文件），`items[i]['spec']` 是生成它的那套坐标。
    两者在回归里互相锚定（core 用 spec 重画的 SVG 必须与 svg 字段逐字节相同）。
    """
    ui_dir = os.path.normpath(os.path.join(HERE, os.pardir, 'webui'))
    tpl_path = os.path.join(ui_dir, 'album.template.html')
    core_path = os.path.join(ui_dir, 'erfigure-core.js')
    for p in (tpl_path, core_path):
        if not os.path.exists(p):
            sys.stderr.write('找不到图册资源：%s\n' % p)
            return 0
    with open(tpl_path, encoding='utf-8') as f:
        tpl = f.read()
    with open(core_path, encoding='utf-8') as f:
        core = f.read()
    payload = {'title': title, 'sub': sub, 'items': items}
    # 内联 JSON 里的 `</` 必须打断，否则会提前闭合 <script>
    blob = json.dumps(payload, ensure_ascii=False).replace('</', '<\\/')
    html = (tpl.replace('/*__ALBUM_CORE__*/', core)
               .replace('__ALBUM_PAYLOAD__', blob)
               .replace('__ALBUM_TITLE__', _esc_html(title)))
    out = os.path.abspath(out)
    parent = os.path.dirname(out)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        f.write(html)
    size = os.path.getsize(out)
    if not quiet:
        print('图册 %d 张 → %s  %d KB  （左侧挑表，右侧可拖可导出）'
              % (len(items), out, size // 1024))
    return size


def _whole_figure(src, view):
    """整份规格 → 一张「整体图」（全库范围，属性按档位裁剪）。

    与 `erfigure detail spec.json --view V` **同源**：节点、联系、已有坐标一律沿用，
    只按档位过滤属性；坐标有缺才自动排位。所以这张图和命令行单独出一份**逐字节一致**
    —— 图册里那张「整体」不是另画的，就是同一张图。

    返回 (svg, chk, spec)。
    """
    import gen_er_detail as D
    w = {
        'W': src['W'], 'H': src['H'],
        'nodes': {k: dict(v) for k, v in src['nodes'].items()},
        'attrs': [list(x) for x in src['attrs']],
        'relations': [list(r) for r in src['relations']],
    }
    if src.get('auto_attrs'):
        w['auto_attrs'] = True
    D.apply_view(w, view)
    D.layout_attrs(w)          # 坐标齐全时空操作；只有缺坐标的才排
    svg, chk = D.build(w)
    return svg, chk, w


WHOLE_STEM = {'global': '00-整体总图', 'basic': '00-整体基本图',
              'full': '00-整体全属性图'}


def cmd_entities(argv):
    """一份规格 → 每个节点一张单体图（单表属性图）。

    每张图里只有**一个**节点（矩形 = 实体 / 菱形 = 联系）和它名下的属性椭圆 ——
    没有联系、没有别的表。回答的是「这张表由哪些列构成」，适合论文里逐表说明
    结构；也可以只挑其中一张出来微调（配 `--spec-out` 出规格 JSON，交给
    `erfigure web` 拖动或 `erfigure detail` 重出图）。

    与 `scope --depth 0` 的分工：那条路要求焦点是**实体**且沿实体图取子图；
    这条对矩形/菱形一视同仁，恒出「一个节点 + 它的属性」，且能一次出全套。

    加 `--html` 还会合成一份**图册页面**（单文件离线 HTML）：左侧列全部表、
    右侧看大图，可筛选 / 键盘翻页 / 缩放。**每张图都能拖** —— 页面里内联了
    与命令行同源的几何实现，所以整体图和每一张单体图都是一个小编辑器，改完
    直接导出 SVG / PNG / 坐标；各张图的改动互相独立。

    出图册时（`--whole auto`，默认）会**额外带一张「整体图」放在图册最前** ——
    全库一张，默认取 `global` 档（无属性的总图），于是「整体 → 逐表」在一份
    页面里就能上下贯通；它同时落盘为 `<outdir>/00-整体总图.svg`（可进 `--png`
    批量），内容与 `erfigure detail spec.json --view global` 逐字节一致。
    `--whole basic|full` 换成带主键 / 带全部属性；`--whole off` 不要整体图。
    """
    ap = argparse.ArgumentParser(prog='erfigure entities',
                                 description='一份规格 → 每个节点一张单体图（单表属性图）')
    ap.add_argument('spec', help='规格 JSON（局部图格式：nodes + attrs + relations）')
    ap.add_argument('-o', '--outdir', required=True, help='输出目录')
    ap.add_argument('--kind', choices=('rect', 'diamond', 'all'), default='rect',
                    help='出哪些节点：rect=实体（默认）/ diamond=联系 / all=全部')
    ap.add_argument('--view', choices=('basic', 'full'), default='full',
                    help='属性档位：basic=只主键 / full=全部属性（默认）')
    ap.add_argument('--name', choices=('id', 'label'), default='id',
                    help='文件名取节点 id（默认）还是中文 label（重名自动加编号）')
    ap.add_argument('--spec-out', action='store_true',
                    help='同时写出每张图的规格 JSON（可交给 detail / web 复用）')
    ap.add_argument('--png', action='store_true',
                    help='顺带栅格化 PNG 到 <outdir>/png/（需 node + @resvg/resvg-js）')
    ap.add_argument('--html', metavar='FILE',
                    help='顺带出一份图册页面（单文件离线 HTML）：左侧列全部表，'
                         '点哪张看哪张，可筛选 / 键盘翻页 / 缩放；每张图都能拖动'
                         '微调并导出 SVG / PNG / 坐标')
    ap.add_argument('--whole', choices=('auto', 'off', 'global', 'basic', 'full'),
                    default='auto',
                    help='图册最前那张「整体图」的属性档位：auto=出图册时用 global'
                         '（默认）/ off=不要 / global=无属性总图 / basic=带主键 / '
                         'full=带全部属性')
    ap.add_argument('--title', help='图册页面标题（默认取规格文件名）')
    ap.add_argument('--quiet', action='store_true', help='只输出路径')
    a = ap.parse_args(argv)

    whole_mode = a.whole
    if whole_mode == 'auto':                      # 出图册才自动带整体图，纯出图集时不带
        whole_mode = 'global' if a.html else 'off'

    import gen_er_detail as D
    src = D.load_spec(a.spec)
    outdir = os.path.abspath(a.outdir)
    os.makedirs(outdir, exist_ok=True)

    picked = [(nid, n) for nid, n in src['nodes'].items()
              if a.kind == 'all' or n['kind'] == a.kind]
    if not picked:
        ap.error('规格里没有 kind=%s 的节点' % a.kind)

    def safe(s):                                  # 只挡文件名层面的非法字符
        for ch in '\\/:*?"<>|':
            s = s.replace(ch, '_')
        return s.strip() or 'node'

    names, used = {}, {}
    for nid, node in picked:
        base = safe(nid if a.name == 'id' else (node.get('label') or nid))
        k = used.get(base, 0)
        used[base] = k + 1
        names[nid] = base if not k else '%s-%d' % (base, k + 1)

    rc, skipped, done = 0, [], 0
    album = []                                    # --html 的页面数据（按出图顺序）

    # ---- 整体图：全库一张，放在图册最前（与逐表图同处一份页面）----
    if whole_mode != 'off':
        svg_w, chk_w, spec_w = _whole_figure(src, whole_mode)
        wstem = WHOLE_STEM[whole_mode]
        with open(os.path.join(outdir, wstem + '.svg'), 'w',
                  encoding='utf-8', newline='\n') as f:
            f.write(svg_w)
        keys = ('rect_out', 'box_overlap', 'line_cross', 'line_thru')
        hard_w = sum(1 for k in keys if chk_w[k])
        rc = rc or (1 if hard_w else 0)
        n_e = sum(1 for n in spec_w['nodes'].values() if n['kind'] == 'rect')
        n_r = len(spec_w['nodes']) - n_e
        w_labels = {'global': '整体总图', 'basic': '整体基本图', 'full': '整体全属性图'}
        album.append({
            'id': '__whole__',
            'en': '',
            'label': w_labels[whole_mode],
            'kind': 'whole',
            'nattrs': len(spec_w['attrs']),
            'file': wstem,
            'svg': svg_w,
            'W': spec_w['W'], 'H': spec_w['H'],
            'hard': hard_w,
            'note': '整库 · %d 实体 · %d 联系 · 属性档位 %s'
                    % (n_e, n_r, whole_mode),
            # 页面里靠这份坐标把同一张图重画一遍（可拖动微调）；与 svg 字段同源
            'spec': {'nodes': spec_w['nodes'],
                     'attrs': [list(x) for x in spec_w['attrs']],
                     'relations': [list(r) for r in spec_w['relations']]},
            'view': whole_mode,
        })
        if not a.quiet:
            print('%-24s %-8s attrs=%2d size=%dx%d  rect_out=%d  box_overlap=%d  '
                  'line_cross=%d  line_thru=%d'
                  % (wstem + '.svg', '整体(%s)' % whole_mode, len(spec_w['attrs']),
                     spec_w['W'], spec_w['H'], chk_w['rect_out'], chk_w['box_overlap'],
                     chk_w['line_cross'], chk_w['line_thru']))

    for nid, node in picked:
        # 单体图 = 一个节点 + 它的属性；坐标一律重排（原图坐标对单张图没有意义）
        sub = {
            'nodes': {nid: dict(node)},
            'attrs': [list(x) for x in src['attrs'] if x[0] == nid],
            'relations': [],
            'auto_attrs': True,
        }
        sub['nodes'][nid]['cx'] = 0.0
        sub['nodes'][nid]['cy'] = 0.0
        D.apply_view(sub, a.view)
        if not sub['attrs']:                      # 空框没有意义，跳过并如实报告
            skipped.append(nid)
            continue
        placed, failed = D.layout_attrs(sub)
        svg, chk = D.build(sub)
        target = os.path.join(outdir, names[nid] + '.svg')
        with open(target, 'w', encoding='utf-8', newline='\n') as f:
            f.write(svg)
        if a.spec_out:
            with open(os.path.join(outdir, names[nid] + '.spec.json'), 'w',
                      encoding='utf-8', newline='\n') as f:
                json.dump({'nodes': sub['nodes'],
                           'attrs': [list(x) for x in sub['attrs']],
                           'relations': [], 'W': sub['W'], 'H': sub['H']},
                          f, ensure_ascii=False, indent=1)
        hard = any(chk[k] for k in ('rect_out', 'box_overlap', 'line_cross', 'line_thru'))
        rc = rc or (1 if hard else 0)
        done += 1
        if a.html:                                # 图册页面逐张收集（SVG 直接复用，不重算）
            lab = node.get('label') or nid
            album.append({
                'id': nid,
                'en': '' if lab == nid else nid,
                'label': lab,
                'kind': node['kind'],
                'nattrs': len(sub['attrs']),
                'file': names[nid],
                'svg': svg,
                'W': sub['W'], 'H': sub['H'],
                'hard': sum(1 for k in ('rect_out', 'box_overlap',
                                        'line_cross', 'line_thru') if chk[k]),
                'spec': {'nodes': sub['nodes'],
                         'attrs': [list(x) for x in sub['attrs']],
                         'relations': []},
                'view': a.view,
            })
        if not a.quiet:
            print('%-24s %-8s attrs=%2d size=%dx%d  rect_out=%d  box_overlap=%d  '
                  'line_cross=%d  line_thru=%d'
                  % (os.path.basename(target), node.get('label', ''), len(sub['attrs']),
                     sub['W'], sub['H'], chk['rect_out'], chk['box_overlap'],
                     chk['line_cross'], chk['line_thru']))
    if not a.quiet:
        print('%d 张单体图（view=%s）→ %s' % (done, a.view, outdir))
        if skipped:
            print('  跳过 %d 个无属性节点：%s'
                  % (len(skipped), ', '.join(skipped)))
    if a.png and done:
        svg_dir_to_png(outdir, a.quiet)
    if a.html and album:
        n_ent = sum(1 for x in album if x['kind'] == 'rect')
        n_rel = sum(1 for x in album if x['kind'] == 'diamond')
        n_all = sum(1 for x in album if x['kind'] == 'whole')
        stem = os.path.splitext(os.path.basename(a.spec))[0]
        bits = ([('%d 实体' % n_ent)] if n_ent else []) + \
               ([('%d 联系' % n_rel)] if n_rel else [])
        sub = '%d 张 · %s · view=%s' % (len(album), ' + '.join(bits), a.view)
        if n_all:
            sub += ' ＋ 整体图（%s）' % whole_mode
        build_album(album, a.title or ('E-R 单体图 — %s' % stem), sub,
                    a.html, a.quiet)
    return rc


def cmd_web(argv):
    """规格 → 单文件拖拽编辑器（离线 HTML，双击即用，无服务端）。

    引擎先把坐标全部算好（坐标留空的属性在这里补齐），再把结果注入一份自包含的
    HTML：浏览器里用**同一套几何与四项自检**做实时渲染，因此拖动是零延迟的。

    编辑器里改完有三条出路：
      · 导出 SVG —— 渲染规则与命令行一致，可直接插 Word；
      · 导出 PNG —— 浏览器端栅格化（零依赖、离线、不联网），白底，倍率 1×~4×；
      · 导出坐标 JSON —— 回灌 `erfigure detail` 重跑，得到与命令行逐字节一致的产物。
    正式交付建议走后一条：命令行才是唯一渲染源。
    """
    ap = argparse.ArgumentParser(prog='erfigure web',
                                 description='规格 → 单文件拖拽微调编辑器（离线 HTML）')
    ap.add_argument('spec', help='规格 JSON（nodes / attrs / relations 格式）')
    ap.add_argument('-o', '--out', required=True, help='输出的 .html')
    ap.add_argument('--view', choices=('global', 'basic', 'full'), default='full',
                    help='打开时的默认档位（默认 full）')
    ap.add_argument('--title', help='页面标题（默认取规格文件名）')
    ap.add_argument('--stem', help='导出文件名主干（默认取 --title，否则规格文件名）')
    ap.add_argument('--quiet', action='store_true', help='只输出路径')
    a = ap.parse_args(argv)

    import gen_er_detail as D
    spec = D.load_spec(a.spec)
    placed, failed = D.layout_attrs(spec)      # 编辑器需要完整坐标，留空的在这里补齐

    n_ent = sum(1 for n in spec['nodes'].values() if n['kind'] == 'rect')
    n_rel = len(spec['relations'])

    here = os.path.dirname(os.path.abspath(__file__))
    ui_dir = os.path.normpath(os.path.join(here, '..', 'webui'))
    tpl_path = os.path.join(ui_dir, 'editor.template.html')
    core_path = os.path.join(ui_dir, 'erfigure-core.js')
    for p in (tpl_path, core_path):
        if not os.path.exists(p):
            sys.stderr.write('找不到编辑器资源：%s\n' % p)
            return 2
    with open(tpl_path, encoding='utf-8') as f:
        tpl = f.read()
    with open(core_path, encoding='utf-8') as f:
        core = f.read()

    # 导出文件名主干：--stem > --title > 规格文件名。
    # 光靠规格文件名会得到 `spec.svg` / `spec.png` 这种交付时说不清是什么的名字。
    stem = a.stem or a.title or os.path.splitext(os.path.basename(a.spec))[0]

    payload = {
        'W': spec['W'], 'H': spec['H'],
        'nodes': spec['nodes'],
        'attrs': [list(x) for x in spec['attrs']],
        'relations': [list(r) for r in spec['relations']],
        'view': a.view,
        'stem': stem,
    }
    # 内联 JSON 里的 `</` 必须打断，否则会提前闭合 <script>
    blob = json.dumps(payload, ensure_ascii=False).replace('</', '<\\/')

    def esc_html(s):
        return (s.replace('&', '&amp;').replace('<', '&lt;')
                 .replace('>', '&gt;').replace('"', '&quot;'))

    title = esc_html(a.title or ('E-R 图拖拽编辑器 — %s' % stem))
    sub = esc_html('%d 实体 · %d 联系 · %d 属性' % (n_ent, n_rel, len(spec['attrs'])))

    html = (tpl.replace('/*__ERFIGURE_CORE__*/', core)
               .replace('__ERFIGURE_PAYLOAD__', blob)
               .replace('__ERFIGURE_TITLE__', title)
               .replace('__ERFIGURE_SUB__', sub))

    out = os.path.abspath(a.out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        f.write(html)

    if not a.quiet:
        print('entities=%d  relations=%d  attrs=%d  view=%s%s'
              % (n_ent, n_rel, len(spec['attrs']), a.view,
                 ('  [自动补位: %d 个属性]' % placed) if placed else ''))
        if failed:
            print('  注意：%d 个属性自动排位失败，编辑器里会显示为违规，请手工拖动' % failed)
    print('%s  %d KB  → 双击打开即可拖拽微调' % (out, os.path.getsize(out) // 1024))
    return 0


def cmd_from_ddl(argv):
    """建表脚本 → 规格 JSON（可选顺带出一张图）。"""
    ap = argparse.ArgumentParser(prog='erfigure from-ddl',
                                 description='MySQL 建表脚本 → E-R 规格（+ 可选出图）')
    ap.add_argument('sql', help='建表脚本（.sql）')
    ap.add_argument('-c', '--config', help='语义覆盖文件（.json：中文名 / 联系动词 / join 表 / 排除外键）')
    ap.add_argument('-o', '--out', required=True, help='输出的 spec.json')
    ap.add_argument('--detail', action='store_true',
                    help='写出「局部图规格」（列作属性椭圆），供 --view 出多档视图')
    ap.add_argument('--views', metavar='DIR',
                    help='直接出多档 SVG 到该目录（等价于 --detail 后再跑 erfigure views）')
    ap.add_argument('--svg', help='顺带输出一张 SVG（等价于再跑一次 erfigure gen / detail）')
    ap.add_argument('--gap', help='分层布局的列距,行距')
    ap.add_argument('--margin', type=float, help='画布边距')
    ap.add_argument('--no-route', action='store_true', help='不跑路由器，直接用直排坐标')
    ap.add_argument('--quiet', action='store_true', help='只输出路径')
    a = ap.parse_args(argv)

    import ddl_to_spec
    ddl_argv = [a.sql, '-o', a.out]
    if a.config:
        ddl_argv += ['-c', a.config]
    if a.gap:
        ddl_argv += ['--gap', a.gap]
    if a.margin is not None:
        ddl_argv += ['--margin', str(a.margin)]
    if a.no_route:
        ddl_argv.append('--no-route')
    if a.detail or a.views:
        ddl_argv.append('--detail')
    if a.quiet or a.svg or a.views:
        ddl_argv.append('--quiet')
    rc = ddl_to_spec.main(ddl_argv)
    if rc != 0:
        return rc
    if a.views:
        return cmd_views([a.out, '-d', a.views])
    if a.svg:
        return cmd_detail(['--spec', a.out, '-o', a.svg]) if a.detail \
            else cmd_gen(['--spec', a.out, '-o', a.svg])
    return 0


def cmd_route(argv):
    """问：这份规格该走哪一档引擎？为什么？证据是什么？"""
    import route_engine
    return route_engine.main(argv)


def cmd_check(argv):
    """只跑四项自检，不写任何文件 —— 适合放进 CI / 交付前把关。"""
    ap = argparse.ArgumentParser(prog='erfigure check',
                                 description='只跑四项几何自检，不落盘')
    ap.add_argument('spec', help='规格 JSON')
    ap.add_argument('--detail', action='store_true', help='按「局部图」规格解析（含属性椭圆）')
    ap.add_argument('--view', choices=('global', 'basic', 'full'),
                    help='按档位裁剪属性（配合 --detail）：global=0属性 / basic=仅主键 / full=全部')
    a = ap.parse_args(argv)

    if a.detail:
        import gen_er_detail
        spec = gen_er_detail.load_spec(a.spec)
        gen_er_detail.apply_view(spec, a.view or 'full')
        _svg, chk = gen_er_detail.build(spec)
        shape = 'view=%s attrs=%d' % (a.view or 'full', len(spec['attrs']))
        W, H = spec['W'], spec['H']
    else:
        import gen_er
        gen_er.load_spec(a.spec)
        _svg, chk = gen_er.build()
        shape = 'entities=%d relations=%d' % (len(gen_er.ENTITIES), len(gen_er.RELATIONS))
        W, H = gen_er.W, gen_er.H

    print('%s  size=%dx%d  rect_out=%d  box_overlap=%d  line_cross=%d  line_thru=%d'
          % (shape, W, H, chk['rect_out'],
             chk['box_overlap'], chk['line_cross'], chk['line_thru']))
    for k, tag in (('_overlap_list', 'OVERLAP'), ('_cross_list', 'CROSS'), ('_thru_list', 'THRU')):
        for item in chk[k]:
            print('   %s: %s' % (tag, item))
    bad = any(chk[k] for k in ('rect_out', 'box_overlap', 'line_cross', 'line_thru'))
    print('self-check %s' % ('不通过' if bad else 'OK'))
    return 0 if not bad else 1


# ----------------------------------------------------------------- 入口

COMMANDS = {
    'gen': (cmd_gen, '规格 → 总图 SVG'),
    'detail': (cmd_detail, '规格 → 局部图 SVG（属性椭圆；--view 切档位）'),
    'views': (cmd_views, '一份规格 → 多档视图（global/basic/full；--focus 取局部）'),
    'scope': (cmd_scope, '以某实体为中心切出局部子图'),
    'entities': (cmd_entities, '一份规格 → 每个节点一张单体图（单表属性图）'),
    'web': (cmd_web, '规格 → 单文件拖拽微调编辑器（离线 HTML）'),
    'from-ddl': (cmd_from_ddl, '建表脚本 → 规格 JSON（+ 可选出图 / 多档视图）'),
    'route': (cmd_route, '规格 → 该走哪一档引擎'),
    'check': (cmd_check, '只跑四项自检，不落盘'),
}


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)

    ap = argparse.ArgumentParser(
        prog='erfigure',
        description='E-R 图工具链统一入口（陈氏记号法；内容交给 LLM，几何与判定交给脚本）',
        epilog='子命令：' + ' ｜ '.join('%s = %s' % (k, v[1]) for k, v in COMMANDS.items()))
    ap.add_argument('-V', '--version', action='version', version='erfigure ' + __version__)
    ap.add_argument('command', nargs='?', choices=sorted(COMMANDS), help='子命令')
    ap.add_argument('args', nargs=argparse.REMAINDER, help='子命令参数（--help 查看）')
    a = ap.parse_args(argv)

    if not a.command:
        ap.print_help()
        return 0
    return COMMANDS[a.command][0](a.args)


if __name__ == '__main__':
    sys.exit(main())
