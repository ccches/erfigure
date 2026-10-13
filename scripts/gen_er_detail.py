# -*- coding: utf-8 -*-
"""局部 E-R 图 —— 完整陈氏（Chen）记号法，含属性椭圆

演示三个要点：
  1. 实体的属性用椭圆挂在实体上，主键属性加下划线
  2. 联系自己也可以有属性（菱形挂椭圆），对应 m:n 中间表里除两个外键之外的列
  3. m:n 的基数标 m / n，1:n 的基数标 1 / n

规格驱动：图形内容由 spec 描述（节点 / 属性 / 联系），不再写死在绘制逻辑里。
  python gen_er_detail.py                      # 用内置示例规格（学生 ─选修─ 课程）
  python gen_er_detail.py --spec x.json        # 用外部规格
  python gen_er_detail.py --spec x.json -o y.svg

纯 Python 标准库，输出矢量 SVG。
"""
import argparse
import json
import os
import sys

FONT = "SimSun, 宋体, serif"
EW, EH = 150, 54           # 实体矩形
DW, DH = 140, 60           # 联系菱形
AW, AH = 120, 40           # 属性椭圆
SW = 1.2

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


def load_spec(path=None):
    """读规格：给了 path 就用外部 JSON，否则用内置规格。"""
    if not path:
        return DEFAULT_SPEC
    with open(path, encoding='utf-8') as f:
        raw = json.load(f)
    spec = {
        'W': raw['W'], 'H': raw['H'],
        'nodes': {k: dict(v) for k, v in raw['nodes'].items()},
        'attrs': [tuple(a) for a in raw.get('attrs', [])],
        'relations': [tuple(r) for r in raw.get('relations', [])],
    }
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


# ---------------------------------------------------------------- 构建

def build(spec=None):
    spec = spec or DEFAULT_SPEC
    NODES, ATTRS, RELATIONS = spec['nodes'], spec['attrs'], spec['relations']
    W, H = spec['W'], spec['H']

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
        import math
        return [(cx + w / 2.0 * math.cos(2 * math.pi * i / n),
                 cy + h / 2.0 * math.sin(2 * math.pi * i / n)) for i in range(n)]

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
        ap = ellipse_edge(cx, cy, AW, AH, o['cx'], o['cy'])
        lines.append((op, ap, owner))

    # 3) 框集合（自检 + 绘制）
    for nid, n in NODES.items():
        poly = rect_box(n['cx'], n['cy'], EW, EH) if n['kind'] == 'rect' \
            else diamond_box(n['cx'], n['cy'], DW, DH)
        boxes.append((nid, poly))
    for owner, name, cx, cy, key in ATTRS:
        boxes.append(('attr:' + name, ellipse_box(cx, cy, AW, AH)))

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
                 'stroke="#000000" stroke-width="%.1f"/>' % (cx, cy, AW / 2.0, AH / 2.0, SW))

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


def main(argv=None):
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser(description='局部 E-R 图生成器（陈氏记号法，含属性椭圆）')
    ap.add_argument('--spec', help='规格 JSON；省略则用内置示例规格（学生 ─选修─ 课程）')
    ap.add_argument('-o', '--out', help='输出 SVG 路径')
    ap.add_argument('--quiet', action='store_true', help='只打印自检行')
    # 兼容旧用法：第一个位置参数当输出路径
    ap.add_argument('out_pos', nargs='?', help=argparse.SUPPRESS)
    args = ap.parse_args(argv)

    out = args.out or args.out_pos or os.path.join(
        here, '..', 'output', 'detail-er.svg')
    spec = load_spec(args.spec)
    svg, chk = build(spec)
    out = os.path.abspath(out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        f.write(svg)

    if not args.quiet:
        print('entities=%d  relations=%d  attrs=%d'
              % (sum(1 for n in spec['nodes'].values() if n['kind'] == 'rect'),
                 len(spec['relations']), len(spec['attrs'])))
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
