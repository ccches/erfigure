# -*- coding: utf-8 -*-
"""① 重找 optA 的真实能力边界（上一轮的 25 上界被代价函数 bug 掩盖过）
   ② 验证核心猜想：难度由拓扑决定，不由表数决定 —— 同样 25 个实体，
      星形/枢纽拓扑（真实数据库的样子）与随机网格拓扑的通过率是否差很多？

如果两者差异显著，那么「按表数选引擎」这个路由输入本身就是错的。
"""
import argparse
import math
import os
import random
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen_er as G
import stress_test as S
import optimize_layout as OL

HARD = ('rect_out', 'box_overlap', 'line_thru')


def check(ents, rels, W, H):
    G.ENTITIES, G.RELATIONS, G.W, G.H = ents, rels, W, H
    _svg, chk = G.build()
    return chk


def hub_pairs(n, hubs, seed):
    """枢纽型拓扑：k 个中心表，其余表挂到 1~2 个中心 —— 真实业务库的常见形状。"""
    rnd = random.Random(seed)
    hub_ids = rnd.sample(range(n), min(hubs, n))
    pairs = set()
    for k in range(n):
        if k in hub_ids:
            continue
        k_pick = min(len(hub_ids), 1 + (k % 2))
        for h in rnd.sample(hub_ids, k_pick):
            pairs.add((min(h, k), max(h, k)))
    for i in range(len(hub_ids)):
        for j in range(i + 1, len(hub_ids)):
            pairs.add((min(hub_ids[i], hub_ids[j]), max(hub_ids[i], hub_ids[j])))
    return pairs


def build_from_pos(pos, pairs, n):
    """给定实体坐标，按 stress_test 同款菱形安置逻辑补出联系。"""
    W, H = pos['_W'], pos['_H']
    ents = [('e%d' % k, '实体%d' % k, 'table_%d' % k, pos[k][0], pos[k][1])
            for k in range(n)]
    placed, rels, cant = [], [], 0
    for (i, j) in sorted(pairs):
        ax, ay = ents[i][3], ents[i][4]
        bx, by = ents[j][3], ents[j][4]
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
        rels.append(('联系%d' % len(rels), ents[i][0], ents[j][0],
                     spot[0], spot[1], '1', 'n'))
    return ents, rels, W, H, cant


def build_from_pairs(pairs, n, layout='layered'):
    """镜像 stress_test.build_graph 的菱形安置逻辑，但接受外部给定的拓扑。"""
    pos, W, H = S.layout_layered(n, pairs)
    pos = dict(pos)
    pos['_W'], pos['_H'] = W, H
    return build_from_pos(pos, pairs, n)


def run(ents, rels, W, H, optimize):
    if optimize:
        ents, rels = OL.optimize(ents, rels, W, H, rounds=8, w_cross=6)
    c = check(ents, rels, W, H)
    return all(c[k] == 0 for k in HARD), c


def part1(sizes=(25, 30, 36, 49, 64), seeds=(1, 2, 3)):
    print('=== ① optA 真实边界（随机 BFS 分层拓扑，联系数 = 1.1n）===')
    print('%-7s %-7s %-9s %s' % ('实体', '联系', '合格率', '耗时'))
    for n in sizes:
        m = int(round(1.1 * n))
        oks, t0 = [], time.time()
        for s in seeds:
            e, r, W, H, _ = S.build_graph(n, m, s, 'layered')
            ok, _c = run(e, r, W, H, True)
            oks.append(ok)
        print('%-7d %-7d %-9s %4.0fs'
              % (n, m, '%d/%d' % (sum(oks), len(oks)), time.time() - t0))
    print()


def part2(seeds=(1, 2, 3)):
    print('=== ② 同样是 25 个实体，拓扑不同 → 难度差多少 ===')
    print('%-22s %-7s %-11s %-11s %s'
          % ('拓扑', '联系数', '直排合格率', '求解器合格率', '直排交叉/穿框'))
    n = 25
    cases = [('枢纽型（3 个中心表）', hub_pairs(n, 3, 1)),
             ('枢纽型（5 个中心表）', hub_pairs(n, 5, 1)),
             ('随机网格（生成树+补边）', None)]
    for tag, pairs in cases:
        if pairs is None:
            m = int(round(1.1 * n))
            raws, opts, msum = [], [], []
            for s in seeds:
                e, r, W, H, _ = S.build_graph(n, m, s, 'layered')
                ok0, c0 = run(e, r, W, H, False)
                ok1, _ = run(e, r, W, H, True)
                raws.append(ok0)
                opts.append(ok1)
                msum.append(c0)
            print('%-22s %-7d %-11s %-11s 交叉%.0f/穿框%.0f'
                  % (tag, len(msum), '%d/%d' % (sum(raws), len(raws)),
                     '%d/%d' % (sum(opts), len(opts)),
                     sum(c['line_cross'] for c in msum) / len(msum),
                     sum(c['line_thru'] for c in msum) / len(msum)))
        else:
            m = len(pairs)
            raws, opts, msum = [], [], []
            for s in seeds:
                e, r, W, H, _ = build_from_pairs(pairs, n)
                ok0, c0 = run(e, r, W, H, False)
                ok1, _ = run(e, r, W, H, True)
                raws.append(ok0)
                opts.append(ok1)
                msum.append(c0)
            print('%-22s %-7d %-11s %-11s 交叉%.0f/穿框%.0f'
                  % (tag, m, '%d/%d' % (sum(raws), len(raws)),
                     '%d/%d' % (sum(opts), len(opts)),
                     sum(c['line_cross'] for c in msum) / len(msum),
                     sum(c['line_thru'] for c in msum) / len(msum)))
    print()
    print('注：枢纽型的偶数编号分给 2 个中心，联系数会比随机网格少 —— ')
    print('    这正是重点：真实库「表一个不少，但联系集中」，所以更好排。')


def main(argv=None):
    ap = argparse.ArgumentParser(description='optA 真实边界 + 拓扑决定难度 的实测复现')
    ap.add_argument('--part', choices=['1', '2', 'all'], default='all',
                    help='1=边界扫描 2=拓扑对比（默认 all）')
    ap.add_argument('--sizes', type=int, nargs='+', default=[25, 30, 36, 49, 64],
                    help='part1 的实体数档位')
    ap.add_argument('--seeds', type=int, nargs='+', default=[1, 2, 3],
                    help='每档随机种子')
    a = ap.parse_args(argv)

    if a.part in ('1', 'all'):
        part1(a.sizes, a.seeds)
    if a.part in ('2', 'all'):
        part2(a.seeds)
    return 0


if __name__ == '__main__':
    sys.exit(main())
