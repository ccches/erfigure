# -*- coding: utf-8 -*-
"""自动属性布局的能力边界：多大规模还能把属性排齐。

gen_er_detail 在属性坐标留空时会自动排位（等角铺环 + 相位扫描 + 避让）。
这个脚本用合成的网格图把规模扫一遍，看四项自检全 0 的区间到哪。

用法:
  python attr_layout_bench.py                        # 默认矩阵 1~12 实体 x 2~12 属性
  python attr_layout_bench.py --attrs 2,4,6,8        # 只看这几档属性数
  python attr_layout_bench.py --gap 620              # 实体间距同时改大
  python attr_layout_bench.py --ents 4 --attrs 12    # 单点

纯 Python 标准库。
"""
import argparse
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen_er_detail as D

CHECKS = ('rect_out', 'box_overlap', 'line_cross', 'line_thru')


def make_spec(n_ent, per_attr, cols=3, gapx=480.0, gapy=380.0, margin=200.0):
    """网格排开 n_ent 个实体 + 邻接联系，每个实体挂 per_attr 个属性（坐标留空）。"""
    nodes, rels = {}, []
    for i in range(n_ent):
        r, c = divmod(i, cols)
        nodes['e%d' % i] = dict(kind='rect', label='实体%d' % i, sub='t%d' % i,
                                cx=margin + c * gapx, cy=margin + r * gapy)
    for i in range(n_ent):
        r, c = divmod(i, cols)
        nbrs = []
        if c + 1 < cols and i + 1 < n_ent:
            nbrs.append(i + 1)
        if i + cols < n_ent:
            nbrs.append(i + cols)
        for j in nbrs:
            a, b = nodes['e%d' % i], nodes['e%d' % j]
            rid = 'R%d_%d' % (i, j)
            nodes[rid] = dict(kind='diamond', label='联',
                              cx=(a['cx'] + b['cx']) / 2.0,
                              cy=(a['cy'] + b['cy']) / 2.0)
            rels.append((rid, 'e%d' % i, 'e%d' % j, '1', 'n'))
    attrs = [['e%d' % i, 'a%d' % k, k == 0]
             for i in range(n_ent) for k in range(per_attr)]
    return {'W': 2400, 'H': 2400, 'nodes': nodes, 'attrs': attrs, 'relations': rels}


def run_case(n_ent, per_attr, cols, gapx, gapy):
    spec = make_spec(n_ent, per_attr, cols=cols, gapx=gapx, gapy=gapy)
    t0 = time.time()
    placed, failed = D.layout_attrs(spec)
    _svg, chk = D.build(spec)
    dt = time.time() - t0
    bad = [k for k in CHECKS if chk[k]]
    return placed, failed, chk, dt, bad


def main(argv=None):
    ap = argparse.ArgumentParser(description='自动属性布局：规模基准')
    ap.add_argument('--ents', default='1,2,3,4,5,6,8,10,12', help='实体数，逗号分隔')
    ap.add_argument('--attrs', default='2,3,4,5,6,8,10,12', help='每实体属性数，逗号分隔')
    ap.add_argument('--cols', type=int, default=3, help='实体网格的列数（默认 3）')
    ap.add_argument('--gap', type=float, default=None, help='实体间距，横竖同时改')
    ap.add_argument('--gapx', type=float, default=480.0, help='横向间距（默认 480）')
    ap.add_argument('--gapy', type=float, default=380.0, help='纵向间距（默认 380）')
    a = ap.parse_args(argv)

    ents = [int(x) for x in a.ents.split(',')]
    ks = [int(x) for x in a.attrs.split(',')]
    gapx = a.gap if a.gap else a.gapx
    gapy = a.gap if a.gap else a.gapy

    print('自动属性布局规模基准 ｜ 行 = 实体数，列 = 每实体属性数')
    print('实体间距 %.0f x %.0f ｜ 网格 %d 列 ｜ 四项自检全 0 才算通过'
          % (gapx, gapy, a.cols))
    print()
    print('%6s' % '', ''.join('%18s' % ('k=%d' % k) for k in ks))
    ok_n = tot = 0
    for n in ents:
        cells = []
        for k in ks:
            placed, failed, chk, dt, bad = run_case(n, k, a.cols, gapx, gapy)
            tot += 1
            if not bad:
                ok_n += 1
                cells.append('%18s' % ('OK %.1fs' % dt))
            else:
                cells.append('%18s' % ('x[%s]' % '/'.join(str(chk[c]) for c in CHECKS)))
        print('%6d' % n, ''.join(cells))
    print()
    print('通过 %d/%d' % (ok_n, tot))
    print()
    print('读法：四项自检顺序 rect_out / box_overlap / line_cross / line_thru。')
    print('每实体属性数上到 10 个以上时，得同步加大实体间距 —— 12 个 120x40 的椭圆')
    print('绕一圈直径约 550px，间距不足的话相邻实体的属性环必然重叠，那不是排法问题。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
