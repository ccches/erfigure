# -*- coding: utf-8 -*-
"""总体 E-R 图生成器（陈氏 / Chen 记号法）—— 内置示例为「在线课程学习平台」

纯 Python 标准库，输出矢量 SVG，可直接插入 Word。
规范：矩形 = 实体，菱形 = 联系，连线上数字 = 基数（1 / n / m），
      全部无填充、无箭头、黑色细线。

自检项（非零即有问题）：
  rect_out    —— 图元越出画布
  box_overlap —— 实体框 / 联系菱形互相重叠
  line_cross  —— 两条连线真交叉（不含共享端点）
  line_thru   —— 连线穿过非端点的框

用法：
    python gen_er.py                                  # 内置示例规格（5 实体 / 4 联系）
    python gen_er.py --spec spec.json -o out/fig.svg  # 规格驱动
    python gen_er.py out/fig.svg                      # 旧写法：第一个位置参数当输出路径
"""
import argparse
import os
import sys

FONT = "SimSun, 宋体, serif"
W, H = 1150, 545           # 画布（内置示例：在线课程学习平台，见 examples/case1-from-ddl）
EW, EH = 150, 54           # 实体矩形
DW, DH = 140, 60           # 联系菱形
SW = 1.2                   # 线宽

# id: (中文名, 数据库表名, 中心 x, 中心 y)
ENTITIES = [
    ('teacher',  '教师',     'teacher',   995,  390),
    ('category', '课程分类', 'category',  155,  390),
    ('course',   '课程',     'course',    575,  155),
    ('lesson',   '课时',     'lesson',    435,  390),
    ('student',  '学生',     'student',   715,  390),
]

# (联系名, 实体A, 实体B, 菱形中心 x, 菱形中心 y, A 端基数, B 端基数)
RELATIONS = [
    ('归属', 'category', 'course',  365.0,               272.5,               '1', 'n'),
    ('包含', 'course',   'lesson',  534.2094524928978,   289.9013759532157,   '1', 'n'),
    ('选修', 'student',  'course',  703.4189049857954,   237.6972480935687,   'm', 'n'),
    ('授课', 'teacher',  'course',  851.40702958258,     153.8150960651762,   '1', 'n'),
]


# ---------------------------------------------------------------- 几何工具

def rect_edge(cx, cy, w, h, tx, ty):
    """从矩形中心朝 (tx, ty) 求边框交点。"""
    dx, dy = tx - cx, ty - cy
    if abs(dx) < 1e-9 and abs(dy) < 1e-9:
        return cx, cy
    sx = (w / 2.0) / abs(dx) if abs(dx) > 1e-9 else float('inf')
    sy = (h / 2.0) / abs(dy) if abs(dy) > 1e-9 else float('inf')
    s = min(sx, sy)
    return cx + dx * s, cy + dy * s


def diamond_edge(cx, cy, w, h, tx, ty):
    """从菱形中心朝 (tx, ty) 求边框交点（L1 范数）。"""
    dx, dy = tx - cx, ty - cy
    if abs(dx) < 1e-9 and abs(dy) < 1e-9:
        return cx, cy
    s = 1.0 / (abs(dx) / (w / 2.0) + abs(dy) / (h / 2.0))
    return cx + dx * s, cy + dy * s


def card_pos(p0, p1, near=30.0, off=15.0):
    """基数标注落点：距 p0 端 near 像素，再沿法线外移 off。

    用「离本端固定距离」而不是「线段固定比例」—— 按比例算时，长线上的
    数字会跑到远离实体的地方，同一实体伸出的几条线就会把数字堆在一起
    （设备框周围 6 条线全挤在中段）。固定 30px 让每个数字都贴着自己那端。
    """
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    L = (dx * dx + dy * dy) ** 0.5 or 1.0
    t = min(0.46, near / L)
    return p0[0] + dx * t + dy / L * off, p0[1] + dy * t - dx / L * off


def seg_cross(p1, p2, p3, p4, eps=1e-6):
    """两线段是否真交叉（共线擦触不算）。"""
    def ori(a, b, c):
        v = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        return 0 if abs(v) < eps else (1 if v > 0 else -1)
    o1, o2 = ori(p1, p2, p3), ori(p1, p2, p4)
    o3, o4 = ori(p3, p4, p1), ori(p3, p4, p2)
    return o1 != o2 and o3 != o4


def shrink(p, q, d=2.0):
    """线段两端各缩 d，避免贴边接触被误判成穿过。"""
    dx, dy = q[0] - p[0], q[1] - p[1]
    L = (dx * dx + dy * dy) ** 0.5 or 1.0
    if L <= 2 * d:
        return p, q
    ux, uy = dx / L, dy / L
    return (p[0] + ux * d, p[1] + uy * d), (q[0] - ux * d, q[1] - uy * d)


def poly_cross(p1, p2, poly):
    n = len(poly)
    for i in range(n):
        if seg_cross(p1, p2, poly[i], poly[(i + 1) % n]):
            return True
    return False


# ---------------------------------------------------------------- 构建 SVG

def build():
    ent = {e[0]: e for e in ENTITIES}
    lines, boxes = [], []
    labels = []

    def rect_box(cx, cy, w, h):
        return [(cx - w / 2.0, cy - h / 2.0), (cx + w / 2.0, cy - h / 2.0),
                (cx + w / 2.0, cy + h / 2.0), (cx - w / 2.0, cy + h / 2.0)]

    def diamond_box(cx, cy, w, h):
        return [(cx, cy - h / 2.0), (cx + w / 2.0, cy), (cx, cy + h / 2.0), (cx - w / 2.0, cy)]

    # 1) 连线 + 基数
    for name, a, b, rx, ry, ca, cb in RELATIONS:
        ax, ay = ent[a][3], ent[a][4]
        bx, by = ent[b][3], ent[b][4]
        pa = rect_edge(ax, ay, EW, EH, rx, ry)
        pb = rect_edge(bx, by, EW, EH, rx, ry)
        da = diamond_edge(rx, ry, DW, DH, ax, ay)
        db = diamond_edge(rx, ry, DW, DH, bx, by)
        for p, q in ((pa, da), (db, pb)):
            lines.append((p, q, name))
        labels.append((ca,) + card_pos(pa, da))
        labels.append((cb,) + card_pos(pb, db))

    # 2) 框
    for eid, cn, tbl, cx, cy in ENTITIES:
        boxes.append(('rect', rect_box(cx, cy, EW, EH), cn))
    for name, a, b, rx, ry, ca, cb in RELATIONS:
        boxes.append(('diamond', diamond_box(rx, ry, DW, DH), name))

    # ---------------- 自检 ----------------
    out_of = []
    for kind, poly, _ in boxes:
        for x, y in poly:
            if x < 0 or y < 0 or x > W or y > H:
                out_of.append((kind, round(x, 1), round(y, 1)))

    overlap = []
    for i in range(len(boxes)):
        xi = [p[0] for p in boxes[i][1]]
        yi = [p[1] for p in boxes[i][1]]
        for j in range(i + 1, len(boxes)):
            xj = [p[0] for p in boxes[j][1]]
            yj = [p[1] for p in boxes[j][1]]
            if min(xi) < max(xj) and min(xj) < max(xi) and min(yi) < max(yj) and min(yj) < max(yi):
                overlap.append((boxes[i][2], boxes[j][2]))

    cross = []
    for i in range(len(lines)):
        for j in range(i + 1, len(lines)):
            p1, p2 = lines[i][0], lines[i][1]
            p3, p4 = lines[j][0], lines[j][1]
            if min((p1[0] - p3[0]) ** 2 + (p1[1] - p3[1]) ** 2,
                   (p1[0] - p4[0]) ** 2 + (p1[1] - p4[1]) ** 2,
                   (p2[0] - p3[0]) ** 2 + (p2[1] - p3[1]) ** 2,
                   (p2[0] - p4[0]) ** 2 + (p2[1] - p4[1]) ** 2) < 0.25:
                continue                      # 共享端点不算交叉
            if seg_cross(p1, p2, p3, p4):
                cross.append((lines[i][2], lines[j][2]))

    thru = []
    for p, q, name in lines:
        s, t = shrink(p, q, 2.0)
        for kind, poly, label in boxes:
            if label == name:
                continue
            if poly_cross(s, t, poly):
                thru.append((name, kind, label))

    # ---------------- 输出 ----------------
    L = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
         'viewBox="0 0 %d %d">' % (W, H, W, H),
         '<rect width="%d" height="%d" fill="#ffffff"/>' % (W, H)]

    for (x1, y1), (x2, y2), _ in lines:
        L.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#000000" '
                 'stroke-width="%.1f"/>' % (x1, y1, x2, y2, SW))

    for name, a, b, rx, ry, ca, cb in RELATIONS:
        pts = diamond_box(rx, ry, DW, DH)
        L.append('<polygon points="%s" fill="none" stroke="#000000" stroke-width="%.1f"/>'
                 % (' '.join('%.1f,%.1f' % p for p in pts), SW))

    for eid, cn, tbl, cx, cy in ENTITIES:
        L.append('<rect x="%.1f" y="%.1f" width="%d" height="%d" fill="none" '
                 'stroke="#000000" stroke-width="%.1f"/>'
                 % (cx - EW / 2.0, cy - EH / 2.0, EW, EH, SW))

    F = 'font-family="%s" text-anchor="middle"' % FONT
    for eid, cn, tbl, cx, cy in ENTITIES:
        L.append('<text x="%.1f" y="%.1f" %s font-size="17" fill="#000000">%s</text>'
                 % (cx, cy - 2, F, cn))
        L.append('<text x="%.1f" y="%.1f" %s font-size="10" fill="#666666">%s</text>'
                 % (cx, cy + 16, F, tbl))

    for name, a, b, rx, ry, ca, cb in RELATIONS:
        L.append('<text x="%.1f" y="%.1f" %s font-size="15" fill="#000000">%s</text>'
                 % (rx, ry + 5, F, name))

    for txt, x, y in labels:
        L.append('<text x="%.1f" y="%.1f" %s font-size="16" fill="#000000">%s</text>'
                 % (x, y + 5, F, txt))

    L.append('</svg>')
    return '\n'.join(L), {
        'rect_out': len(out_of), 'box_overlap': len(overlap),
        'line_cross': len(cross), 'line_thru': len(thru),
        '_overlap_list': overlap, '_cross_list': cross, '_thru_list': thru,
    }


def load_spec(path):
    """用规格文件的坐标覆盖内置常量。

    规格格式与 route_engine / ddl_to_spec 一致：
        {"entities": [["id","中文名","表名",x,y], ...],
         "relations": [["联系名","A","B",x,y,"1","n"], ...], "W": , "H": }
    带 --spec 时本模块的内置常量（内置示例那张图）不参与绘制。

    喂错规格种类时给出明确提示，而不是抛一个裸 KeyError：
    「局部图规格」（顶层 nodes / attrs）不是本模块的输入，该走 detail。
    """
    import json
    global ENTITIES, RELATIONS, W, H
    with open(path, encoding='utf-8') as f:
        spec = json.load(f)
    if 'entities' not in spec:
        if 'nodes' in spec:
            raise SystemExit(
                '规格种类不对：%s 是「局部图规格」（顶层 nodes / attrs / relations），'
                '本命令要的是「总图规格」（顶层 entities / relations）。\n'
                '  → 改用：python scripts/erfigure.py detail %s -o out.svg'
                % (path, path))
        raise SystemExit(
            '规格缺 "entities" 键：%s 不是可用的总图规格。\n'
            '  总图规格形如 {"entities": [[id, 中文名, 表名, x, y], ...], '
            '"relations": [[联系名, A, B, x, y, "1", "n"], ...], "W": , "H": }\n'
            '  → 从建表脚本生成：python scripts/erfigure.py from-ddl schema.sql '
            '-o spec.json' % path)
    ENTITIES = [tuple(e) for e in spec['entities']]
    RELATIONS = [tuple(r) for r in spec['relations']]
    W = spec.get('W', W)
    H = spec.get('H', H)
    return path


def main(argv=None):
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser(
        description='总体 E-R 图生成器（陈氏记号法：矩形=实体 / 菱形=联系 / 线上数字=基数）')
    ap.add_argument('--spec', help='规格 JSON；省略则用内置示例规格（在线课程平台，5 实体 / 4 联系）')
    ap.add_argument('-o', '--out', help='输出 SVG 路径')
    ap.add_argument('--quiet', action='store_true', help='只打印自检行')
    # 兼容旧用法：第一个位置参数当输出路径
    ap.add_argument('out_pos', nargs='?', help=argparse.SUPPRESS)
    a = ap.parse_args(argv)

    if a.spec:
        load_spec(a.spec)
    out = a.out or a.out_pos or os.path.join(here, '..', 'output', 'er-diagram.svg')
    svg, chk = build()
    out = os.path.abspath(out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        f.write(svg)

    if not a.quiet:
        print('entities=%d  relations=%d' % (len(ENTITIES), len(RELATIONS)))
    print('%-34s size=%dx%d  rect_out=%d  box_overlap=%d  line_cross=%d  line_thru=%d'
          % (os.path.basename(out), W, H, chk['rect_out'], chk['box_overlap'],
             chk['line_cross'], chk['line_thru']))
    for k, tag in (('_overlap_list', 'OVERLAP'), ('_cross_list', 'CROSS'), ('_thru_list', 'THRU')):
        for item in chk[k]:
            print('   %s: %s' % (tag, item))
    bad = any(chk[k] for k in ('rect_out', 'box_overlap', 'line_cross', 'line_thru'))
    if not a.quiet:
        print('SVG -> %s | %s' % (out, '自检不通过' if bad else 'self-check OK'))
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
