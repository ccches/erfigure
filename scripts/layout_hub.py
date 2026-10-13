# -*- coding: utf-8 -*-
"""枢纽型拓扑的径向布局 —— 针对「一张表挂十几条连线」这个被实测出来的弱点。

实测（topology_scan.py，n=25 / m=28 锁死）：
  mesh（最大度 4）  求解器 3/3 通过
  hub3（最大度 11） 求解器 0/3
  hub5（最大度 8）  求解器 0/3
枢纽型失败的原因不是线多，是**线全挤在同一个框上**：BFS 分层把 22 个卫星排成
一行，所有边都要跨过同一个层间隙，菱形必然堆成一圈。

径向布局直接把卫星摊在中心表四周的圆周上，让每条边各走一个方向 —— 从源头
消掉拥挤，而不是事后让求解器去避让。

用法：
    python layout_hub.py                      # 复现实测：n=25 的 hub3 / hub5，分层 vs 径向
    python layout_hub.py --n 30 --hubs 2 4    # 换参数
"""
import argparse
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

HERE_FALLBACK = 170.0
HUB_RATIO = 0.25            # 度数 ≥ 0.25n 视为中心表
R_SAT = 210.0               # 卫星到中心表的半径
PAD = 200.0                 # 画布留白


def degrees(pairs):
    d = {}
    for a, b in pairs:
        d[a] = d.get(a, 0) + 1
        d[b] = d.get(b, 0) + 1
    return d


def layout_hub_radial(n, pairs, hub_ratio=HUB_RATIO):
    """返回 (pos, W, H)；拓扑不适合径向时返回 None，交给原分层逻辑。"""
    deg = degrees(pairs)
    hubs = sorted([k for k in range(n) if deg.get(k, 0) >= hub_ratio * n],
                  key=lambda k: -deg.get(k, 0))
    if not hubs:
        return None

    pset = set(pairs)
    hset = set(hubs)
    sats = [k for k in range(n) if k not in hset]

    # 每个卫星归给「相连的、度数最大的」中心表；不相连的给最近的（按序号均分）
    prim = {}
    for s in sats:
        linked = [h for h in hubs if (min(s, h), max(s, h)) in pset]
        prim[s] = max(linked, key=lambda h: deg.get(h, 0)) if linked else hubs[s % len(hubs)]

    hub_gap = 2 * R_SAT + 200.0
    row_y = PAD + R_SAT
    pos = {}
    for i, h in enumerate(hubs):
        pos[h] = (PAD + R_SAT + i * hub_gap, row_y)

    # 每个中心表的卫星铺在该中心的圆周上（从 -90° 起，均匀铺满 360°）
    for i, h in enumerate(hubs):
        mine = sorted([s for s in sats if prim[s] == h])
        if not mine:
            continue
        hx, hy = pos[h]
        k = len(mine)
        for j, s in enumerate(mine):
            th = -math.pi / 2.0 + 2.0 * math.pi * (j + 0.5) / k
            pos[s] = (hx + R_SAT * math.cos(th), hy + R_SAT * math.sin(th))

    # 极端孤立点兜底
    for k in range(n):
        if k not in pos:
            pos[k] = (PAD, row_y)

    xs = [p[0] for p in pos.values()]
    ys = [p[1] for p in pos.values()]
    W = max(xs) - min(xs) + 2 * PAD
    H = max(ys) - min(ys) + 2 * PAD
    x0, y0 = min(xs) - PAD, min(ys) - PAD
    return {k: (v[0] - x0, v[1] - y0) for k, v in pos.items()}, W, H


def main(argv=None):
    ap = argparse.ArgumentParser(
        description='枢纽型拓扑的径向布局 spike：与 BFS 分层对比通过率（菱形安置逻辑相同）')
    ap.add_argument('--n', type=int, default=25, help='实体数（默认 25）')
    ap.add_argument('--hubs', type=int, nargs='+', default=[3, 5], help='中心表个数（默认 3 5）')
    ap.add_argument('--seeds', type=int, nargs='+', default=[1, 2, 3], help='随机种子')
    a = ap.parse_args(argv)

    import boundary_scan as B

    print('实体 %d ｜ 同一拓扑、同一菱形安置逻辑，只换实体布局' % a.n)
    print('%-8s %-8s %-16s %-16s %s'
          % ('中心表', '联系数', '分层 直排/求解器', '径向 直排/求解器', '径向 交叉/穿框'))
    print('-' * 90)
    for h in a.hubs:
        k = len(a.seeds)
        lay_raw = lay_opt = rad_raw = rad_opt = 0
        cross = thru = 0.0
        radial_runs = 0
        m = 0
        for s in a.seeds:
            pairs = B.hub_pairs(a.n, h, s)
            m = len(pairs)

            e, r, W, H, _ = B.build_from_pairs(pairs, a.n)
            lay_raw += B.run(e, r, W, H, False)[0]
            lay_opt += B.run(e, r, W, H, True)[0]

            res = layout_hub_radial(a.n, pairs)
            if res is None:
                continue
            pos, rW, rH = res
            pos = dict(pos)
            pos['_W'], pos['_H'] = rW, rH
            e2, r2, W2, H2, _ = B.build_from_pos(pos, pairs, a.n)
            ok0, c0 = B.run(e2, r2, W2, H2, False)
            ok1, _ = B.run(e2, r2, W2, H2, True)
            rad_raw += ok0
            rad_opt += ok1
            cross += c0['line_cross']
            thru += c0['line_thru']
            radial_runs += 1

        rc = '%4.0f/%4.0f' % (cross / radial_runs if radial_runs else 0,
                              thru / radial_runs if radial_runs else 0)
        print('%-8d %-8d %-16s %-16s %s'
              % (h, m, '%d/%d / %d/%d' % (lay_raw, k, lay_opt, k),
                 '%d/%d / %d/%d' % (rad_raw, k, rad_opt, k), rc))
    print()
    print('读法：径向能把交叉从数十降到十位数，但「求解器合格」仍是 0 —— ')
    print('      根因是几何过定：一个实体框周长挂不下十几条 140px 宽的菱形。')
    print('      所以档 2 必须换范式（正交走线 / 不把每条外键都画成菱形），调参无解。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
