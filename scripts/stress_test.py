# -*- coding: utf-8 -*-
"""E-R 图生成器的「复杂度压力测试」—— 测量能力边界，不是加功能。

背景：gen_er.py 的布局是**手工写死坐标**的（ENTITIES / RELATIONS 两张常量表），
生成器自身不会自动排版。所以「复杂度提升后还行不行」这个问题，本质是问：
**当实体与联系成倍增加、而排版者（人或脚本）只能按规则尽力摆时，四项自检还扛得住吗？**

做法：保持与现有真实图相同的实体密度（1500x1060 / 10 实体），按平方根铺网格；
联系数按 1.1x 实体数生成（与真实图的 11/10 一致）；菱形优先放连线中点，
被实体或已放菱形挡住时沿连线法向往两侧试探推离 —— 这是人肉排版的自然动作。
然后调用 gen_er 自己的四项自检。

口径说明：框重叠用 AABB 判定，与 gen_er 自检完全同口径。AABB 比菱形真实形状偏严，
所以本测试的失败数是**偏悲观的下限**（真实视觉可能略好），结论不会夸大问题。
"""
import argparse
import os
import sys
import math
import random

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen_er as G

EW, EH, DW, DH = G.EW, G.EH, G.DW, G.DH
CELL = math.sqrt(1500.0 * 1060.0 / 10.0)     # 与真实图同密度：398.7 px/实体
CARD_MIN_D = 22.0                            # 两个基数数字靠得比这更近，视觉上就粘连了
DIAMOND_STEP = 34.0                          # 菱形避让的试探步长
DIAMOND_TRIES = 14                           # 每侧最多试探步数


def rect_poly(cx, cy, w=EW, h=EH):
    return [(cx - w / 2.0, cy - h / 2.0), (cx + w / 2.0, cy - h / 2.0),
            (cx + w / 2.0, cy + h / 2.0), (cx - w / 2.0, cy + h / 2.0)]


def dia_poly(cx, cy, w=DW, h=DH):
    return [(cx, cy - h / 2.0), (cx + w / 2.0, cy), (cx, cy + h / 2.0), (cx - w / 2.0, cy)]


def aabb(poly):
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    return min(xs), min(ys), max(xs), max(ys)


def hit(a, b, pad=6.0):
    """AABB 相交（口径同 gen_er 自检），pad 为额外呼吸间距。"""
    ax0, ay0, ax1, ay1 = aabb(a)
    bx0, by0, bx1, by1 = aabb(b)
    return (ax0 - pad < bx1 and bx0 - pad < ax1 and
            ay0 - pad < by1 and by0 - pad < ay1)


def layout_grid(n):
    """均匀平铺 —— 机械排法（不需要脑子，但也不利用任何拓扑信息）。"""
    cols = max(2, int(math.ceil(math.sqrt(n))))
    rows = int(math.ceil(n / float(cols)))
    pos = {}
    for k in range(n):
        i, j = k % cols, k // cols
        pos[k] = (170.0 + i * CELL, 150.0 + j * CELL)
    W = 170.0 + (cols - 1) * CELL + 170.0
    H = 150.0 + (rows - 1) * CELL + 170.0
    return pos, W, H


def layout_layered(n, pairs):
    """按 BFS 层次分行 —— 模拟真实图那种「主干在上、细节逐层下沉」的手工排法。"""
    adj = {k: set() for k in range(n)}
    for i, j in pairs:
        adj[i].add(j)
        adj[j].add(i)
    root = max(range(n), key=lambda k: len(adj[k]))      # 从度数最大的实体起
    lv = {root: 0}
    q = [root]
    while q:
        u = q.pop(0)
        for v in sorted(adj[u]):
            if v not in lv:
                lv[v] = lv[u] + 1
                q.append(v)
    for k in range(n):                                    # 极端孤立节点的兜底
        lv.setdefault(k, 0)
    layers = {}
    for k, l in lv.items():
        layers.setdefault(l, []).append(k)

    gx, gy = CELL * 0.95, CELL * 0.9
    widest = max(len(v) for v in layers.values())
    W = 170.0 + (widest - 1) * gx + 170.0
    H = 150.0 + (len(layers) - 1) * gy + 170.0
    pos = {}
    for l in sorted(layers):
        row = sorted(layers[l])
        x0 = (W - (len(row) - 1) * gx) / 2.0
        for i, k in enumerate(row):
            pos[k] = (x0 + i * gx, 150.0 + l * gy)
    return pos, W, H


def build_graph(n, m, seed, layout='grid'):
    """生成 n 实体 / m 联系的规格；菱形按「中点 + 法向避让」尽力摆放。"""
    random.seed(seed)

    # 联系拓扑：先生成一棵生成树保证连通（真实 E-R 图不会是孤岛），再随机补边
    pairs = set()
    for k in range(1, n):
        a = random.randrange(k)
        pairs.add((min(a, k), max(a, k)))
    pool = [(i, j) for i in range(n) for j in range(i + 1, n)]
    random.shuffle(pool)
    for (i, j) in pool:
        if len(pairs) >= m:
            break
        pairs.add((i, j))

    pos, W, H = (layout_grid(n) if layout == 'grid'
                 else layout_layered(n, pairs))
    ents = [('e%d' % k, '实体%d' % k, 'table_%d' % k, pos[k][0], pos[k][1])
            for k in range(n)]

    placed = []
    rels = []
    cant_place = 0
    for (i, j) in sorted(pairs):
        ax, ay = ents[i][3], ents[i][4]
        bx, by = ents[j][3], ents[j][4]
        mx, my = (ax + bx) / 2.0, (ay + by) / 2.0
        dx, dy = bx - ax, by - ay
        L = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / L, dx / L                       # 连线法向
        pos = None
        for step in range(DIAMOND_TRIES):
            cand = [(mx, my)] if step == 0 else [
                (mx + nx * step * DIAMOND_STEP, my + ny * step * DIAMOND_STEP),
                (mx - nx * step * DIAMOND_STEP, my - ny * step * DIAMOND_STEP)]
            for (px, py) in cand:
                p = dia_poly(px, py)
                if any(hit(p, rect_poly(e[3], e[4])) for e in ents):
                    continue
                if any(hit(p, q) for q in placed):
                    continue
                pos = (px, py)
                break
            if pos:
                break
        if not pos:
            pos = (mx, my)                              # 实在摆不下，退回中点（必出问题）
            cant_place += 1
        placed.append(dia_poly(*pos))
        rels.append(('联系%d' % len(rels), ents[i][0], ents[j][0],
                     pos[0], pos[1], '1', 'n'))
    return ents, rels, W, H, cant_place


def count_card_clash(ents, rels):
    """基数文字落点两两过近的计数 —— 这一项 gen_er 的四项自检查不出来。"""
    ent = {e[0]: e for e in ents}
    pts = []
    for name, a, b, rx, ry, ca, cb in rels:
        ax, ay = ent[a][3], ent[a][4]
        bx, by = ent[b][3], ent[b][4]
        pa = G.rect_edge(ax, ay, EW, EH, rx, ry)
        pb = G.rect_edge(bx, by, EW, EH, rx, ry)
        da = G.diamond_edge(rx, ry, DW, DH, ax, ay)
        db = G.diamond_edge(rx, ry, DW, DH, bx, by)
        pts.append(G.card_pos(pa, da))
        pts.append(G.card_pos(pb, db))
    n = 0
    for i in range(len(pts)):
        for j in range(i + 1, len(pts)):
            if ((pts[i][0] - pts[j][0]) ** 2 + (pts[i][1] - pts[j][1]) ** 2
                    < CARD_MIN_D ** 2):
                n += 1
    return n


def run_case(n, m, seed, layout='grid'):
    ents, rels, W, H, cant = build_graph(n, m, seed, layout)
    G.ENTITIES, G.RELATIONS, G.W, G.H = ents, rels, W, H
    _svg, chk = G.build()
    clash = count_card_clash(ents, rels)
    ok = not any(chk[k] for k in ('rect_out', 'box_overlap', 'line_cross', 'line_thru'))
    return {
        'n': n, 'm': len(rels), 'canvas': '%dx%d' % (int(W), int(H)),
        'cant_place': cant, 'rect_out': chk['rect_out'],
        'box_overlap': chk['box_overlap'], 'line_cross': chk['line_cross'],
        'line_thru': chk['line_thru'], 'card_clash': clash, 'ok': ok,
    }


def sweep(sizes, seeds, ratio, layout):
    rows = []
    for n in sizes:
        m = max(n - 1, int(round(ratio * n)))
        rs = [run_case(n, m, s, layout) for s in seeds]
        med = lambda k: sorted(r[k] for r in rs)[len(rs) // 2]
        rows.append({
            'n': n, 'm': med('m'), 'canvas': rs[0]['canvas'],
            'cant_place': med('cant_place'), 'rect_out': med('rect_out'),
            'box_overlap': med('box_overlap'), 'line_cross': med('line_cross'),
            'line_thru': med('line_thru'), 'card_clash': med('card_clash'),
            'pass_rate': sum(1 for r in rs if r['ok']) / float(len(rs)),
        })
    return rows


def print_rows(title, rows):
    print('== %s ==' % title)
    hdr = ('%-6s %-6s %-12s %-7s %-9s %-11s %-10s %-9s %-9s %-6s'
           % ('实体', '联系', '画布', '摆不下', 'rect_out', 'box_overlap',
              'line_cross', 'line_thru', '基数粘连', '全0'))
    print(hdr)
    print('-' * 100)
    for r in rows:
        print('%-6d %-6d %-12s %-7d %-9d %-11d %-10d %-9d %-9d %-6s'
              % (r['n'], r['m'], r['canvas'], r['cant_place'], r['rect_out'],
                 r['box_overlap'], r['line_cross'], r['line_thru'],
                 r['card_clash'], '%.0f%%' % (r['pass_rate'] * 100)))
    print()


def main(argv=None):
    ap = argparse.ArgumentParser(
        description='E-R 图规模退化曲线：均匀平铺（grid）vs BFS 分层（layered）')
    ap.add_argument('--sizes', type=int, nargs='+', default=[10, 16, 25, 36, 49, 64, 100],
                    help='实体数档位')
    ap.add_argument('--seeds', type=int, nargs='+', default=[1, 2, 3, 4, 5],
                    help='每档随机种子')
    ap.add_argument('--ratio', type=float, default=1.1, help='联系数 / 实体数（默认 1.1）')
    ap.add_argument('--rows', choices=['grid', 'layered', 'both'], default='both',
                    help='只跑某一种排法（默认两种都跑）')
    a = ap.parse_args(argv)
    sizes, seeds, ratio = a.sizes, a.seeds, a.ratio

    print('实体密度与真实图一致（%.0f px/实体）｜联系数 = %.1f x 实体数｜每档 %d 次随机取中位数'
          % (CELL, ratio, len(seeds)))
    print('两种排法对比：grid = 均匀平铺（机械排）；layered = BFS 分层（模拟真实图的手工风格）')
    print()

    grid = sweep(sizes, seeds, ratio, 'grid') if a.rows in ('grid', 'both') else None
    layered = sweep(sizes, seeds, ratio, 'layered') if a.rows in ('layered', 'both') else None
    if grid:
        print_rows('均匀平铺 grid', grid)
    if layered:
        print_rows('BFS 分层 layered', layered)

    print('「全0」= 该规模下 N 次随机里四项自检全 0 的比例')
    print('注：line_cross（交叉）在 E-R 图里不算规范错误，但显著影响可读性；')
    print('    基数粘连 是四项自检的盲区 —— 数字挤在一起时自检照样报全 0。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
