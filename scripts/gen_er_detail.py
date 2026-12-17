# -*- coding: utf-8 -*-
"""E-R 图通用引擎 —— 完整陈氏（Chen）记号法，矩形 / 菱形 / 属性椭圆
（本模块是通用引擎：既能画「全局不带属性」的总图，也能画带全部属性的详图。
  默认走局部图口径，所以历史名字叫 gen_er_detail；档位由 --view 切换。）

三个要点：
  1. 实体的属性用椭圆挂在实体上，主键属性加下划线
  2. 联系自己也可以有属性（菱形挂椭圆），对应 m:n 中间表里除两个外键之外的列
  3. m:n 的基数标 m / n，1:n 的基数标 1 / n

三种视图档位（--view，同一份规格即可切换；范围由规格决定，档位只决定属性深度）：
    global  0 属性    全局（总）E-R 图
    basic   只剩主键   基本 E-R 图
    full    全部属性   局部（详）E-R 图   ← 默认

规格驱动：图形内容由 spec 描述（节点 / 属性 / 联系），不再写死在绘制逻辑里。
  python gen_er_detail.py                      # 用内置示例规格（学生 ─选修─ 课程）
  python gen_er_detail.py --spec x.json        # 用外部规格
  python gen_er_detail.py --spec x.json --view global -o y.svg

纯 Python 标准库，输出矢量 SVG。
"""
import argparse
import json
import math
import os
import sys
import unicodedata

FONT = "SimSun, 宋体, serif"
EW, EH = 150, 54           # 实体矩形
DW, DH = 140, 60           # 联系菱形
AW, AH = 120, 40           # 属性椭圆（宽度下限；实际宽度见 attr_w）
SW = 1.2

# 属性文字的字号（与 build() 里 font-size="15" 同源）
ATTR_FS = 15
ATTR_PAD = 24              # 文字两侧留白（椭圆在文字半高处比整宽窄，故留足）


def text_w(s):
    """估算文字像素宽：CJK/全角按 1.0em，其余按 0.55em。

    与 SKILL.md「汉字约 0.53em」同口径；ASCII 取略大的 0.55 以免低估。
    """
    w = 0.0
    for ch in s:
        ea = unicodedata.east_asian_width(ch)
        w += ATTR_FS * (1.0 if ea in ('W', 'F') else 0.55)
    return w


def attr_w(name):
    """属性椭圆的宽度：按文字宽度自适应，但不小于原来的 AW。

    椭圆在文字半高处可用的水平宽度是 2*rx*sqrt(1-(h/ry)^2)（ry=AH/2、
    h=ATTR_FS/2 时约 0.93*W），所以 W 取 text_w + ATTR_PAD 即够。
    短名仍返回 AW —— 对既有示例是 no-op，回归基线不变。
    """
    return max(float(AW), math.ceil(text_w(name) + ATTR_PAD))

# 内置示例规格：局部图（学生 ─选修─ 课程，含「选修」这条 m:n 联系自身的属性），
# 与 examples/case2-detail/spec.json 等价
DEFAULT_SPEC = {
    'W': 1100, 'H': 900,
    'nodes': {
        'student': dict(kind='rect', label='学生', sub='student', cx=550, cy=190),
        'course':  dict(kind='rect', label='课程', sub='course',  cx=550, cy=820),
        'enroll':  dict(kind='diamond', label='选修', cx=550, cy=505),
    },
    # (所属节点, 属性名, 中心 x, 中心 y, 是否主键)
    'attrs': [
        ('student', '学号',     250,   75, True),
        ('student', '姓名',     850,   75, False),
        ('enroll',  '选课时间', 190,  430, False),
        ('enroll',  '成绩',     190,  505, False),
        ('enroll',  '学期',     190,  580, False),
        ('enroll',  '重修次数', 910,  467, False),
        ('enroll',  '备注',     910,  553, False),
        ('course',  '课程号',   250,  820, True),
        ('course',  '课程名称', 850,  820, False),
    ],
    # (菱形 id, 实体A, 实体B, A 端基数, B 端基数)
    'relations': [
        ('enroll', 'student', 'course', 'm', 'n'),
    ],
}


def norm_attr(a):
    """属性统一成 5 元组 (owner, name, cx, cy, key)。

    支持两种写法：
      [owner, name, key]              坐标留空，交给自动布局
      [owner, name, cx, cy, key]      坐标给定（cx/cy 写 null 同样交给自动布局）
    """
    if len(a) >= 5:
        return (a[0], a[1], a[2], a[3], bool(a[4]))
    if len(a) == 3:
        return (a[0], a[1], None, None, bool(a[2]))
    raise ValueError('属性项只能是 3 元素 [owner,name,key] 或 5 元素 '
                     '[owner,name,cx,cy,key]，收到 %r' % (a,))


def _builtin_spec():
    """内置规格的深拷贝 —— 自动布局会原地改坐标，不能污染常量。"""
    return {
        'W': DEFAULT_SPEC['W'], 'H': DEFAULT_SPEC['H'],
        'nodes': {k: dict(v) for k, v in DEFAULT_SPEC['nodes'].items()},
        'attrs': list(DEFAULT_SPEC['attrs']),
        'relations': list(DEFAULT_SPEC['relations']),
    }


def load_spec(path=None):
    """读规格：给了 path 就用外部 JSON，否则用内置规格。

    顶层写 `"auto_attrs": true` 表示忽略规格里的属性坐标、全部重排。

    喂错规格种类时给出明确提示，而不是抛一个裸 KeyError：
    「总图规格」（顶层 entities / relations）不是本模块的输入，该走 gen。
    """
    if not path:
        return _builtin_spec()
    with open(path, encoding='utf-8') as f:
        raw = json.load(f)
    if 'nodes' not in raw:
        if 'entities' in raw:
            raise SystemExit(
                '规格种类不对：%s 是「总图规格」（顶层 entities / relations），'
                '本命令要的是「局部图规格」（顶层 nodes / attrs / relations）。\n'
                '  → 只出总图：python scripts/erfigure.py gen %s -o out.svg\n'
                '  → 要带属性：先升格成局部图规格，再走本命令：\n'
                '      python scripts/erfigure.py from-ddl schema.sql -o spec.json --detail'
                % (path, path))
        raise SystemExit(
            '规格缺 "nodes" 键：%s 不是可用的局部图规格。\n'
            '  局部图规格形如 {"W": , "H": , "nodes": {id: {kind, label, sub, cx, cy}}, '
            '"attrs": [[宿主, 属性名, cx, cy, 是否主键]], "relations": [[菱形id, A, B, 基数A, 基数B]]}\n'
            '  → 从建表脚本生成：python scripts/erfigure.py from-ddl schema.sql '
            '-o spec.json --detail' % path)
    spec = {
        'W': raw['W'], 'H': raw['H'],
        'nodes': {k: dict(v) for k, v in raw['nodes'].items()},
        'attrs': [norm_attr(a) for a in raw.get('attrs', [])],
        'relations': [tuple(r) for r in raw.get('relations', [])],
    }
    if raw.get('auto_attrs'):
        spec['auto_attrs'] = True
    return spec


# ---------------------------------------------------------------- 视图档位
# 同一份规格可以出三种图 —— 差别只在「属性画到多深」。图的范围（整库 / 局部）
# 由规格里的节点决定，档位不改变范围，只改变属性这一层。

VIEW_MODES = ('global', 'basic', 'full')


def apply_view(spec, view):
    """按「视图档位」裁剪属性，对应教材里的三种 E-R 图：

      global  0 属性    → 全局（总）E-R 图：只讲有哪些事物、怎么关联
      basic   只剩主键  → 基本 E-R 图：骨架 + 主键（主键带下划线）
      full    全部属性  → 局部（详）E-R 图：把字段全展开

    只是把 spec['attrs'] 过滤一遍，不改节点、不碰坐标 —— 所以三种图共用
    同一套骨架，出图后可以直接叠在一起对照。
    """
    if view not in VIEW_MODES:
        raise ValueError('未知视图档位 %r，可选 %s' % (view, '/'.join(VIEW_MODES)))
    attrs = [norm_attr(a) for a in spec['attrs']]
    if view == 'global':
        attrs = []
    elif view == 'basic':
        attrs = [a for a in attrs if a[4]]        # a[4] = 是否主键
    spec['attrs'] = [tuple(a) for a in attrs]
    spec['view'] = view
    return spec


# ---------------------------------------------------------------- 几何工具

def rect_edge(cx, cy, w, h, tx, ty):
    dx, dy = tx - cx, ty - cy
    if abs(dx) < 1e-9 and abs(dy) < 1e-9:
        return cx, cy
    sx = (w / 2.0) / abs(dx) if abs(dx) > 1e-9 else float('inf')
    sy = (h / 2.0) / abs(dy) if abs(dy) > 1e-9 else float('inf')
    s = min(sx, sy)
    return cx + dx * s, cy + dy * s


def diamond_edge(cx, cy, w, h, tx, ty):
    dx, dy = tx - cx, ty - cy
    if abs(dx) < 1e-9 and abs(dy) < 1e-9:
        return cx, cy
    s = 1.0 / (abs(dx) / (w / 2.0) + abs(dy) / (h / 2.0))
    return cx + dx * s, cy + dy * s


def ellipse_edge(cx, cy, w, h, tx, ty):
    dx, dy = tx - cx, ty - cy
    if abs(dx) < 1e-9 and abs(dy) < 1e-9:
        return cx, cy
    s = 1.0 / ((dx / (w / 2.0)) ** 2 + (dy / (h / 2.0)) ** 2) ** 0.5
    return cx + dx * s, cy + dy * s


def card_pos(p0, p1, near=30.0, off=15.0):
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    L = (dx * dx + dy * dy) ** 0.5 or 1.0
    t = min(0.46, near / L)
    return p0[0] + dx * t + dy / L * off, p0[1] + dy * t - dx / L * off


def seg_cross(p1, p2, p3, p4, eps=1e-6):
    def ori(a, b, c):
        v = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        return 0 if abs(v) < eps else (1 if v > 0 else -1)
    return ori(p1, p2, p3) != ori(p1, p2, p4) and ori(p3, p4, p1) != ori(p3, p4, p2)


def shrink(p, q, d=2.0):
    dx, dy = q[0] - p[0], q[1] - p[1]
    L = (dx * dx + dy * dy) ** 0.5 or 1.0
    if L <= 2 * d:
        return p, q
    return (p[0] + dx / L * d, p[1] + dy / L * d), (q[0] - dx / L * d, q[1] - dy / L * d)


def poly_cross(p1, p2, poly):
    n = len(poly)
    for i in range(n):
        if seg_cross(p1, p2, poly[i], poly[(i + 1) % n]):
            return True
    return False


# ---------------------------------------------------------------- 图元框
# 布局器与自检必须共用同一套几何：否则会出现「布局器认为没碰到、自检报重叠」。

def rect_box(cx, cy, w, h):
    return [(cx - w / 2.0, cy - h / 2.0), (cx + w / 2.0, cy - h / 2.0),
            (cx + w / 2.0, cy + h / 2.0), (cx - w / 2.0, cy + h / 2.0)]


def diamond_box(cx, cy, w, h):
    return [(cx, cy - h / 2.0), (cx + w / 2.0, cy), (cx, cy + h / 2.0), (cx - w / 2.0, cy)]


def ellipse_box(cx, cy, w, h, n=12):
    """椭圆用 12 边形逼近。

    不能用外接矩形：连线是朝椭圆中心斜着走的，会擦过矩形的四个角，
    于是「穿过」自检会对每条属性连线都误报一次。
    """
    return [(cx + w / 2.0 * math.cos(2 * math.pi * i / n),
             cy + h / 2.0 * math.sin(2 * math.pi * i / n)) for i in range(n)]


def aabb(poly):
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    return min(xs), min(ys), max(xs), max(ys)


# ---------------------------------------------------------------- 构建

def build(spec=None):
    spec = spec or _builtin_spec()
    # 属性坐标留空的先自动排位 —— 免得调用方直接拿 None 进几何计算
    if any(len(a) < 5 or a[2] is None or a[3] is None for a in spec['attrs']):
        layout_attrs(spec)
    NODES, ATTRS, RELATIONS = spec['nodes'], spec['attrs'], spec['relations']
    W, H = spec['W'], spec['H']

    lines, labels, boxes = [], [], []

    # 1) 联系主干线
    for rid, aid, bid, ca, cb in RELATIONS:
        d = NODES[rid]
        for eid, card, is_a in ((aid, ca, True), (bid, cb, False)):
            e = NODES[eid]
            ep = rect_edge(e['cx'], e['cy'], EW, EH, d['cx'], d['cy'])
            dp = diamond_edge(d['cx'], d['cy'], DW, DH, e['cx'], e['cy'])
            if is_a:
                lines.append((ep, dp, rid))
                labels.append((card,) + card_pos(ep, dp))
            else:
                lines.append((dp, ep, rid))
                labels.append((card,) + card_pos(ep, dp))

    # 2) 属性挂线
    for owner, name, cx, cy, key in ATTRS:
        o = NODES[owner]
        if o['kind'] == 'rect':
            op = rect_edge(o['cx'], o['cy'], EW, EH, cx, cy)
        else:
            op = diamond_edge(o['cx'], o['cy'], DW, DH, cx, cy)
        ap = ellipse_edge(cx, cy, attr_w(name), AH, o['cx'], o['cy'])
        lines.append((op, ap, owner))

    # 3) 框集合（自检 + 绘制）
    for nid, n in NODES.items():
        poly = rect_box(n['cx'], n['cy'], EW, EH) if n['kind'] == 'rect' \
            else diamond_box(n['cx'], n['cy'], DW, DH)
        boxes.append((nid, poly))
    for owner, name, cx, cy, key in ATTRS:
        # 键带宿主 —— 不同实体下可以有同名属性（学生.姓名 / 教师.姓名），
        # 只按属性名当键会让两者的报错信息混在一起，分不清是哪一个
        boxes.append(('attr:%s.%s' % (owner, name),
                      ellipse_box(cx, cy, attr_w(name), AH)))

    # ---------------- 自检 ----------------
    out_of = [(b[0], x, y) for b in boxes for x, y in b[1] if x < 0 or y < 0 or x > W or y > H]

    overlap = []
    for i in range(len(boxes)):
        xi = [p[0] for p in boxes[i][1]]
        yi = [p[1] for p in boxes[i][1]]
        for j in range(i + 1, len(boxes)):
            xj = [p[0] for p in boxes[j][1]]
            yj = [p[1] for p in boxes[j][1]]
            if min(xi) < max(xj) and min(xj) < max(xi) and min(yi) < max(yj) and min(yj) < max(yi):
                overlap.append((boxes[i][0], boxes[j][0]))

    cross = []
    for i in range(len(lines)):
        for j in range(i + 1, len(lines)):
            p1, p2 = lines[i][0], lines[i][1]
            p3, p4 = lines[j][0], lines[j][1]
            if min((p1[0] - p3[0]) ** 2 + (p1[1] - p3[1]) ** 2,
                   (p1[0] - p4[0]) ** 2 + (p1[1] - p4[1]) ** 2,
                   (p2[0] - p3[0]) ** 2 + (p2[1] - p3[1]) ** 2,
                   (p2[0] - p4[0]) ** 2 + (p2[1] - p4[1]) ** 2) < 0.25:
                continue
            if seg_cross(p1, p2, p3, p4):
                cross.append((lines[i][2], lines[j][2]))

    thru = []
    for p, q, owner in lines:
        s, t = shrink(p, q, 2.0)
        for bid, poly in boxes:
            if bid == owner:
                continue
            if poly_cross(s, t, poly):
                thru.append((owner, bid))

    # ---------------- 输出 ----------------
    L = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
         'viewBox="0 0 %d %d">' % (W, H, W, H),
         '<rect width="%d" height="%d" fill="#ffffff"/>' % (W, H)]

    for (x1, y1), (x2, y2), _ in lines:
        L.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#000000" '
                 'stroke-width="%.1f"/>' % (x1, y1, x2, y2, SW))

    for nid, n in NODES.items():
        if n['kind'] == 'diamond':
            pts = diamond_box(n['cx'], n['cy'], DW, DH)
            L.append('<polygon points="%s" fill="none" stroke="#000000" stroke-width="%.1f"/>'
                     % (' '.join('%.1f,%.1f' % p for p in pts), SW))

    for nid, n in NODES.items():
        if n['kind'] == 'rect':
            L.append('<rect x="%.1f" y="%.1f" width="%d" height="%d" fill="none" '
                     'stroke="#000000" stroke-width="%.1f"/>'
                     % (n['cx'] - EW / 2.0, n['cy'] - EH / 2.0, EW, EH, SW))

    for owner, name, cx, cy, key in ATTRS:
        L.append('<ellipse cx="%.1f" cy="%.1f" rx="%.1f" ry="%.1f" fill="none" '
                 'stroke="#000000" stroke-width="%.1f"/>'
                 % (cx, cy, attr_w(name) / 2.0, AH / 2.0, SW))

    F = 'font-family="%s" text-anchor="middle"' % FONT
    for nid, n in NODES.items():
        if n['kind'] == 'rect':
            L.append('<text x="%.1f" y="%.1f" %s font-size="17" fill="#000000">%s</text>'
                     % (n['cx'], n['cy'] - 2, F, n['label']))
            L.append('<text x="%.1f" y="%.1f" %s font-size="10" fill="#666666">%s</text>'
                     % (n['cx'], n['cy'] + 16, F, n['sub']))
        else:
            L.append('<text x="%.1f" y="%.1f" %s font-size="15" fill="#000000">%s</text>'
                     % (n['cx'], n['cy'] + 5, F, n['label']))

    for owner, name, cx, cy, key in ATTRS:
        L.append('<text x="%.1f" y="%.1f" %s font-size="15" fill="#000000">%s</text>'
                 % (cx, cy + 5, F, name))
        if key:
            # 保持历史口径 len*15（ASCII 也按全角算，下划线偏宽）——
            # 改成 text_w 会动已提交的 golden，属另一件事，不在本次范围
            half = len(name) * 15 / 2.0
            L.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#000000" '
                     'stroke-width="1.0"/>' % (cx - half, cy + 11, cx + half, cy + 11))

    for txt, x, y in labels:
        L.append('<text x="%.1f" y="%.1f" %s font-size="16" fill="#000000">%s</text>'
                 % (x, y + 5, F, txt))

    L.append('</svg>')
    return '\n'.join(L), {
        'rect_out': len(out_of), 'box_overlap': len(overlap),
        'line_cross': len(cross), 'line_thru': len(thru),
        '_overlap_list': overlap, '_cross_list': cross, '_thru_list': thru,
    }


# ---------------------------------------------------------------- 自动属性布局

ATTR_PHASES = 24            # 相位扫描采样数（每个等分角内）


def _d2(p, q):
    return (p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2


def _edge_point(node, tx, ty):
    """从节点中心朝 (tx,ty) 望过去，落在节点边框上的点。"""
    if node['kind'] == 'rect':
        return rect_edge(node['cx'], node['cy'], EW, EH, tx, ty)
    return diamond_edge(node['cx'], node['cy'], DW, DH, tx, ty)


def _hit(a, b):
    """两个框的包围盒是否相交 —— 与 build() 里 overlap 的判据完全同源。"""
    ax0, ay0, ax1, ay1 = aabb(a)
    bx0, by0, bx1, by1 = aabb(b)
    return ax0 < bx1 and bx0 < ax1 and ay0 < by1 and by0 < ay1


def layout_attrs(spec, gap=20.0, margin=24.0):
    """给坐标留空的属性自动排位（原地改 spec 的 attrs / nodes / W / H）。

    规格里属性写成 `[owner, name, key]`（三元素）或坐标写 `null` 即交给这里；
    顶层置 `"auto_attrs": true` 则连已有坐标也一并忽略、全部重排。

    做法：以宿主节点为中心，把它的属性**等角**铺在一圈上，相位扫描挑朝向；
    一圈过不了就换更大的半径；仍不行退化为逐个贪心。判据与 build() 的四项
    自检同源，所以「这里通过」等于「自检为 0」。

    布局完成后按实际内容整体居中并重定画布 —— 因此只要触发过自动布局，
    节点坐标会被平移（这是该模式下唯一会动节点的地方）。

    返回 (放置数, 失败数)；失败项保底放在宿主右侧，交由自检如实报出。
    """
    nodes = spec['nodes']
    attrs = [norm_attr(a) for a in spec['attrs']]   # 直接调用也吃 3 元素写法
    auto_all = bool(spec.get('auto_attrs'))
    todo = {}
    for i, a in enumerate(attrs):
        if auto_all or a[2] is None or a[3] is None:
            todo.setdefault(a[0], []).append(i)
    if not todo:
        return 0, 0

    r0 = max(EW, DW) / 2.0 + AW / 2.0 + gap     # 内环半径（保底用 AW）
    r_step = AH + gap                            # 每往外一环的增量
    rings = 6

    boxes = [(nid, rect_box(n['cx'], n['cy'], EW, EH) if n['kind'] == 'rect'
              else diamond_box(n['cx'], n['cy'], DW, DH))
             for nid, n in nodes.items()]
    # 联系主干线：位置由节点定死、不可动，但属性椭圆与属性挂线都必须绕开它们
    # （自检的 line_thru 对主干线一样生效 —— 早先版本漏了这一条，属性椭圆压在
    #   主干线上，自检照报）
    trunks = []
    for rid, aid, bid, _ca, _cb in spec['relations']:
        dnode = nodes[rid]
        for eid in (aid, bid):
            en = nodes[eid]
            trunks.append(shrink(
                _edge_point(en, dnode['cx'], dnode['cy']),
                diamond_edge(dnode['cx'], dnode['cy'], DW, DH, en['cx'], en['cy']),
                2.0))
    lines = list(trunks)                         # 已定下的线段：主干 + 已放属性挂线
    out = [[a[0], a[1], a[2], a[3], a[4]] for a in attrs]
    failed = []

    def seg_of(owner, cx, cy, w=None):
        o = nodes[owner]
        return shrink(_edge_point(o, cx, cy),
                      ellipse_edge(cx, cy, AW if w is None else w, AH,
                                   o['cx'], o['cy']), 2.0)

    def line_clear(owner, s, t, extra=()):
        """挂线不穿别人的框、不与已定挂线真交叉。"""
        for bid, bpoly in boxes:
            if bid != owner and poly_cross(s, t, bpoly):
                return False
        for bpoly in extra:
            if poly_cross(s, t, bpoly):
                return False
        for p3, p4 in lines:
            if min(_d2(s, p3), _d2(s, p4), _d2(t, p3), _d2(t, p4)) < 0.25:
                continue
            if seg_cross(s, t, p3, p4):
                return False
        return True

    for owner, idxs in sorted(todo.items(), key=lambda kv: -len(kv[1])):
        o = nodes[owner]
        n = len(idxs)
        step = 2.0 * math.pi / n
        ws = [attr_w(attrs[i][1]) for i in idxs]      # 每个属性各自的椭圆宽
        got = None
        for ring in range(rings):                           # ① 等角均匀 + 相位扫描
            r = r0 + ring * r_step
            for ph in range(ATTR_PHASES):
                phi = step * ph / ATTR_PHASES
                spots, ok = [], True
                for m in range(n):
                    th = phi + step * m
                    cx = o['cx'] + r * math.cos(th)
                    cy = o['cy'] + r * math.sin(th)
                    poly = ellipse_box(cx, cy, ws[m], AH)
                    if any(bid != owner and _hit(poly, bpoly) for bid, bpoly in boxes):
                        ok = False
                        break
                    # 已有线段（主干 + 前面组放下的挂线）不得穿过这个新椭圆 ——
                    # 与「新线不穿旧框」必须成对，否则先后顺序会决定自检结果
                    if any(poly_cross(ts, tt, poly) for ts, tt in lines):
                        ok = False
                        break
                    if any(_hit(poly, q) for _, _, q in spots):
                        ok = False
                        break
                    spots.append((cx, cy, poly))
                if not ok:
                    continue
                trial = [(cx, cy, seg_of(owner, cx, cy, ws[m]))
                         for m, (cx, cy, _) in enumerate(spots)]
                mates = [p for _, _, p in spots]
                bad = False
                for j, (cx, cy, (s, t)) in enumerate(trial):
                    others = [q for jj, q in enumerate(mates) if jj != j]
                    if not line_clear(owner, s, t, extra=others):
                        bad = True
                        break
                if bad:
                    continue
                got = [(cx, cy, s, t) for cx, cy, (s, t) in trial]
                break
            if got:
                break

        if got:
            for k, i in enumerate(idxs):
                cx, cy, s, t = got[k]
                out[i][2], out[i][3] = cx, cy
                boxes.append(('%s.%s' % (owner, out[i][1]),
                              ellipse_box(cx, cy, ws[k], AH)))
                lines.append((s, t))
            continue

        # ② 退化：逐个贪心，围着宿主从内环往外找一个放得下的位置
        for i in idxs:                                      # ② 退化：逐个贪心
            w = attr_w(attrs[i][1])
            spot = None
            for ring in range(rings + 2):
                r = r0 + ring * r_step
                for k in range(72):
                    th = 2.0 * math.pi * k / 72
                    cx = o['cx'] + r * math.cos(th)
                    cy = o['cy'] + r * math.sin(th)
                    poly = ellipse_box(cx, cy, w, AH)
                    if any(bid != owner and _hit(poly, bpoly) for bid, bpoly in boxes):
                        continue
                    if any(poly_cross(ts, tt, poly) for ts, tt in lines):
                        continue
                    s, t = seg_of(owner, cx, cy, w)
                    if not line_clear(owner, s, t):
                        continue
                    spot = (cx, cy, s, t)
                    break
                if spot:
                    break
            if spot:
                cx, cy, s, t = spot
                out[i][2], out[i][3] = cx, cy
                boxes.append(('%s.%s' % (owner, out[i][1]),
                              ellipse_box(cx, cy, w, AH)))
                lines.append((s, t))
            else:
                failed.append(i)

    # 兜底：布局失败项也必须有坐标，否则后面解包会炸（越界/重叠交给自检报出）
    for i in failed:
        host = nodes[out[i][0]]
        out[i][2] = host['cx'] + 2.5 * r0
        out[i][3] = host['cy']

    # 按实际内容整体居中 + 重定画布
    polys = [rect_box(n['cx'], n['cy'], EW, EH) if n['kind'] == 'rect'
             else diamond_box(n['cx'], n['cy'], DW, DH) for n in nodes.values()]
    polys += [ellipse_box(a[2], a[3], attr_w(a[1]), AH)
              for a in out if a[2] is not None]
    x0 = min(aabb(p)[0] for p in polys)
    y0 = min(aabb(p)[1] for p in polys)
    x1 = max(aabb(p)[2] for p in polys)
    y1 = max(aabb(p)[3] for p in polys)
    dx, dy = margin - x0, margin - y0
    for nd in nodes.values():
        nd['cx'] += dx
        nd['cy'] += dy
    for a in out:
        a[2] += dx
        a[3] += dy

    spec['attrs'] = [tuple(a) for a in out]
    spec['W'] = int(round(x1 - x0 + 2 * margin))
    spec['H'] = int(round(y1 - y0 + 2 * margin))
    return len(out) - len(failed), len(failed)


def main(argv=None):
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser(description='局部 E-R 图生成器（陈氏记号法，含属性椭圆）')
    ap.add_argument('--spec', help='规格 JSON；省略则用内置示例规格（学生 ─选修─ 课程）')
    ap.add_argument('-o', '--out', help='输出 SVG 路径')
    ap.add_argument('--quiet', action='store_true', help='只打印自检行')
    ap.add_argument('--auto-layout', action='store_true',
                    help='忽略规格里给的属性坐标，全部自动排位')
    ap.add_argument('--view', choices=VIEW_MODES, default='full',
                    help='属性档位：global=总图(0属性) / basic=基本图(仅主键) / '
                         'full=详图(全部属性)；默认 full')
    # 兼容旧用法：第一个位置参数当输出路径
    ap.add_argument('out_pos', nargs='?', help=argparse.SUPPRESS)
    args = ap.parse_args(argv)

    out = args.out or args.out_pos or os.path.join(
        here, '..', 'output', 'detail-er.svg')
    spec = load_spec(args.spec)
    apply_view(spec, args.view)
    if args.auto_layout:
        spec['auto_attrs'] = True
    placed, failed = layout_attrs(spec)
    svg, chk = build(spec)
    out = os.path.abspath(out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        f.write(svg)

    if not args.quiet:
        print('view=%s  entities=%d  relations=%d  attrs=%d%s'
              % (args.view,
                 sum(1 for n in spec['nodes'].values() if n['kind'] == 'rect'),
                 len(spec['relations']), len(spec['attrs']),
                 ('  [auto-layout: 放置 %d / 失败 %d]' % (placed, failed))
                 if (placed or failed) else ''))
    print('%-40s size=%dx%d  rect_out=%d  box_overlap=%d  line_cross=%d  line_thru=%d'
          % (os.path.basename(out), spec['W'], spec['H'], chk['rect_out'],
             chk['box_overlap'], chk['line_cross'], chk['line_thru']))
    for k, tag in (('_overlap_list', 'OVERLAP'), ('_cross_list', 'CROSS'), ('_thru_list', 'THRU')):
        for item in chk[k]:
            print('   %s: %s' % (tag, item))
    bad = any(chk[k] for k in ('rect_out', 'box_overlap', 'line_cross', 'line_thru'))
    if not args.quiet:
        print('SVG -> %s | %s' % (out, '自检不通过' if bad else 'self-check OK'))
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
