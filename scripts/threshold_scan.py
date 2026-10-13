# -*- coding: utf-8 -*-
"""阈值精扫：找「求解器档」到底在几个实体断掉。

上一轮只测了 16（优化后全 0）与 25（优化后仍有交叉）两个点，中间 17~24 是空的。
分级策略要写死阈值，就必须把这段空档补测出来，不能猜。

两个通过口径，分开报：
  合格 hard  = rect_out / box_overlap / line_thru 全 0（这三项是任何情况都不该有的硬伤）
  完美 strict = 再加 line_cross = 0（交叉在规范里不算错，只伤可读性）

策略：
  base  = BFS 分层 + 菱形法向避让（人肉排版的机械版，就是上一轮的压力测试口径）
  optA  = 求解器：只挪菱形，w_cross=6（优先清硬伤）
  optC  = 求解器：菱形 + 实体微调，w_cross=30（连交叉一起压，代价最高）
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

HARD = ('rect_out', 'box_overlap', 'line_thru')


def check(ents, rels, W, H):
    G.ENTITIES, G.RELATIONS, G.W, G.H = ents, rels, W, H
    _svg, chk = G.build()
    return chk


def scan(sizes, seeds, ratio=1.1):
    rows = []
    for n in sizes:
        m = max(n - 1, int(round(ratio * n)))
        row = {'n': n, 'm': m, 'base': [], 'optA': [], 'optC': [], 'secA': [], 'secC': []}
        for s in seeds:
            ents, rels, W, H, _cant = S.build_graph(n, m, s, 'layered')

            c = check(ents, rels, W, H)
            row['base'].append((all(c[k] == 0 for k in HARD), all(c[k] == 0 for k in HARD + ('line_cross',))))

            t0 = time.time()
            e2, r2 = OL.optimize(ents, rels, W, H, rounds=8, w_cross=6)
            a = check(e2, r2, W, H)
            row['secA'].append(time.time() - t0)
            row['optA'].append((all(a[k] == 0 for k in HARD), all(a[k] == 0 for k in HARD + ('line_cross',))))

            t0 = time.time()
            e3, r3 = OL.optimize(ents, rels, W, H, rounds=8, w_cross=30, move_entities=True)
            cc = check(e3, r3, W, H)
            row['secC'].append(time.time() - t0)
            row['optC'].append((all(cc[k] == 0 for k in HARD), all(cc[k] == 0 for k in HARD + ('line_cross',))))

        rows.append(row)
    return rows


def rate(lst, idx):
    return 100.0 * sum(1 for x in lst if x[idx]) / len(lst)


def main(argv=None):
    ap = argparse.ArgumentParser(
        description='求解器（optA）与「菱形+实体」档（optC）的真实能力边界扫描')
    ap.add_argument('--sizes', type=int, nargs='+', default=[12, 14, 16, 18, 20, 22, 25],
                    help='实体数档位')
    ap.add_argument('--seeds', type=int, nargs='+', default=[1, 2, 3, 4, 5], help='随机种子')
    a = ap.parse_args(argv)
    sizes, seeds = a.sizes, a.seeds
    rows = scan(sizes, seeds)

    print('分层布局｜联系数 = 1.1 x 实体｜每档 %d 个随机拓扑' % len(seeds))
    print('合格 = rect_out/box_overlap/line_thru 全 0　｜　完美 = 再加 line_cross 全 0')
    print()
    hdr = '%-5s %-5s | %-13s | %-13s | %-13s | %s' % (
        '实体', '联系', 'base 机械排', 'optA 只挪菱形', 'optC 菱形+实体', 'optC 耗时')
    print(hdr)
    print('-' * 96)
    for r in rows:
        print('%-5d %-5d | %4.0f%% / %4.0f%% | %4.0f%% / %4.0f%% | %4.0f%% / %4.0f%% | %4.0fs'
              % (r['n'], r['m'],
                 rate(r['base'], 0), rate(r['base'], 1),
                 rate(r['optA'], 0), rate(r['optA'], 1),
                 rate(r['optC'], 0), rate(r['optC'], 1),
                 sum(r['secC']) / len(r['secC'])))
    print()
    print('格式：合格% / 完美%')
    print()
    print('阈值判定（合格口径，需 100% 才算「该档稳」）：')
    for tag, key in (('optA', 'optA'), ('optC', 'optC')):
        last = None
        for r in rows:
            if rate(r[key], 0) == 100.0:
                last = r['n']
        print('  %s：稳定通过到 %s 个实体' % (tag, last if last else '无'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
