# -*- coding: utf-8 -*-
"""布局求解器能力基准：三档策略 × 四个规模，看哪种才救得动复杂度。

用法：
    python optimize_bench.py                     # 默认 16/25/36/49
    python optimize_bench.py --sizes 16 25 --seed 2
"""
import argparse
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen_er as G
import stress_test as S
import optimize_layout as OL


def check(ents, rels, W, H):
    G.ENTITIES, G.RELATIONS, G.W, G.H = ents, rels, W, H
    _svg, chk = G.build()
    return chk


CONFIGS = [
    ('A 只优化菱形  w_cross=6 ', dict(w_cross=6)),
    ('B 只优化菱形  w_cross=30', dict(w_cross=30)),
    ('C 菱形+实体微调 w_cross=30', dict(w_cross=30, move_entities=True)),
]


def main(argv=None):
    ap = argparse.ArgumentParser(description='布局求解器三档策略基准（优化前 -> 优化后）')
    ap.add_argument('--sizes', type=int, nargs='+', default=[16, 25, 36, 49], help='实体数档位')
    ap.add_argument('--ratio', type=float, default=1.1, help='联系数 / 实体数')
    ap.add_argument('--seed', type=int, default=1, help='随机种子')
    a = ap.parse_args(argv)
    sizes, ratio, seed = a.sizes, a.ratio, a.seed

    print('布局 = BFS 分层（layered）｜seed=%d｜联系数 = %.1f x 实体数'
          % (seed, ratio))
    print('每组：优化前 -> 优化后（交叉 / 穿框 / 重叠）')
    print()

    for n in sizes:
        m = max(n - 1, int(round(ratio * n)))
        base_ents, base_rels, W, H, _cant = S.build_graph(n, m, seed, 'layered')
        c0 = check(base_ents, base_rels, W, H)
        print('实体 %-3d 联系 %-3d  优化前: 交叉 %-3d 穿框 %-3d 重叠 %-3d'
              % (n, len(base_rels), c0['line_cross'], c0['line_thru'], c0['box_overlap']))
        for name, kw in CONFIGS:
            t0 = time.time()
            e2, r2 = OL.optimize(base_ents, base_rels, W, H, rounds=8, **kw)
            dt = time.time() - t0
            c1 = check(e2, r2, W, H)
            print('    %-26s 交叉 %-3d 穿框 %-3d 重叠 %-3d   (%4.1fs)'
                  % (name, c1['line_cross'], c1['line_thru'], c1['box_overlap'], dt))
        print()

    print('注：交叉（line_cross）在 UML/E-R 规范里都不算错误，只在多的时候伤害可读性；')
    print('    A 档故意压低交叉权重，优先清掉「穿框/重叠」这类硬伤。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
