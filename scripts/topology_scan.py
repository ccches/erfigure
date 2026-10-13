# -*- coding: utf-8 -*-
"""拓扑对比（修正版）：实体数、联系数都锁死，只变「边怎么分布」。

上一版 boundary_scan.part2 的缺陷：枢纽型给了 37/42 条联系，随机网格 28 条 ——
两条曲线里的**联系数不同**，于是「枢纽型更难」无法归因给拓扑。本版把 m 钉死。

对照：n=25, m=28（= 1.1n）
  A mesh  边均匀撒开（生成树 + 随机补边）
  B hub   边向 3 个中心表集中（真实业务库的常见形状）
  C hub5  边向 5 个中心表集中
三者的 dmax 应显著不同，若合格率随之不同，才证明「难度由拓扑决定」。
"""
import argparse
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen_er as G
import stress_test as S
import optimize_layout as OL
import boundary_scan as B
import route_engine as R

HARD = ('rect_out', 'box_overlap', 'line_thru')


def hub_pairs_fixed(n, m, h, seed):
    """恰好 m 条边，向 h 个中心表集中。"""
    rnd = random.Random(seed)
    ids = list(range(n))
    rnd.shuffle(ids)
    hubs, sats = ids[:h], ids[h:]
    pairs = set()
    for i, s in enumerate(sats):                     # 每个卫星挂主中心
        hb = hubs[i % h]
        pairs.add((min(hb, s), max(hb, s)))
    for i in range(h):
        for j in range(i + 1, h):                    # 中心之间连全
            pairs.add((min(hubs[i], hubs[j]), max(hubs[i], hubs[j])))
    extras = [(min(hb, s), max(hb, s)) for s in sats for hb in hubs]
    rnd.shuffle(extras)
    for e in extras:                                 # 补到 m，优先中心-卫星
        if len(pairs) >= m:
            break
        pairs.add(e)
    return pairs


def run(ents, rels, W, H, opt):
    if opt:
        ents, rels = OL.optimize(ents, rels, W, H, rounds=8, w_cross=6)
    G.ENTITIES, G.RELATIONS, G.W, G.H = ents, rels, W, H
    _svg, c = G.build()
    return all(c[k] == 0 for k in HARD), c


def main(argv=None):
    ap = argparse.ArgumentParser(
        description='拓扑对比：实体数与联系数锁死，只变「边怎么分布」，看难度由谁决定')
    ap.add_argument('--n', type=int, default=25, help='实体数（默认 25）')
    ap.add_argument('--m', type=int, default=28, help='联系数（默认 28 = 1.1n）')
    ap.add_argument('--seeds', type=int, nargs='+', default=[1, 2, 3], help='随机种子')
    a = ap.parse_args(argv)
    n, m, seeds = a.n, a.m, a.seeds
    cases = [
        ('A mesh  边均匀撒开', None),
        ('B hub3  3 个中心表', 3),
        ('C hub5  5 个中心表', 5),
    ]
    print('实体 %d ｜ 联系 %d（锁死）｜ 每档 %d 个随机种子 ｜ 分层布局' % (n, m, len(seeds)))
    print()
    print('%-20s %-8s %-10s %-12s %-12s %s'
          % ('拓扑', '最大度', '30%分位', '直排合格', '求解器合格', '直排 交叉/穿框'))
    print('-' * 100)

    for tag, h in cases:
        degs, raw, opt, ms = [], [], [], []
        for s in seeds:
            if h is None:
                e, r, W, H, _ = S.build_graph(n, m, s, 'layered')
            else:
                e, r, W, H, _ = B.build_from_pairs(hub_pairs_fixed(n, m, h, s), n)
            degs.append(R.measure(e, r)['max_degree'])
            ok0, c0 = run(e, r, W, H, False)
            ok1, _ = run(e, r, W, H, True)
            raw.append(ok0)
            opt.append(ok1)
            ms.append(c0)
        print('%-20s %-8d %-10s %-12s %-12s 交叉%.0f / 穿框%.0f'
              % (tag, min(degs), '-',
                 '%d/%d' % (sum(raw), len(raw)), '%d/%d' % (sum(opt), len(opt)),
                 sum(c['line_cross'] for c in ms) / len(ms),
                 sum(c['line_thru'] for c in ms) / len(ms)))
    print()
    print('关键读法：联系数完全相同，只有「边往几个表集中」不同。')
    print('若合格率随最大度数下降而下降 → 难度由拓扑（度分布）决定，不由表数决定。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
