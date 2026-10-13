# -*- coding: utf-8 -*-
"""E-R 图布局求解器 —— 复杂度提升后的正解（两阶段：菱形避让 + 实体微调）。

背景：gen_er.py 的布局是手工写死坐标的。规模上去以后（实测 16 个实体、
17 条联系）就开始互相打架：新增实体挡在原有连线上、菱形挤在一起、两条
同源连线绕出一个交叉。手工腾挪在第 3 轮还没收敛 —— 这就是人肉排版的天花板。

本模块把「怎么摆」变成**搜索问题**，用与 gen_er 自检完全同口径的代价函数
做贪心迭代下降：

  阶段 1  菱形避让：实体不动，逐条联系在中点附近环形采样候选位置
  阶段 2  实体微调（可选）：每个实体试 8 个方向的小步长位移

代价权重（越影响「读得懂」的越重，均可调）：
  rect_out     1000   图元跑出画布 —— 直接废图
  box_overlap    60   框压框 —— 看不清是什么
  line_thru      25   线穿框 —— 会让人误判连线归属
  line_cross      6   线交叉 —— UML/E-R 规范都不禁止，多了才难看

注意 w_cross 默认很小是有意的：交叉在规范里不算错，先把「框重叠 / 线穿框」
这类硬伤清掉更重要。要连交叉一起压，把 w_cross 提到 25~30 再跑。

用法：
    python optimize_layout.py spec.json -o spec.opt.json     # 优化并写出新规格
    python optimize_layout.py spec.json                      # 只打印优化前后的自检对比
"""
import argparse
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen_er as G

W_RECT, W_OVERLAP, W_THRU, W_CROSS = 1000, 60, 25, 6
RADII = (0.0, 80.0, 180.0, 300.0)
STEPS = 8                                   # 每个半径采样的方向数
DRIFT = 0.02                                # 轻微偏好靠近中点，避免菱形飞太远


def rect_poly(cx, cy, w, h):
    return [(cx - w / 2.0, cy - h / 2.0), (cx + w / 2.0, cy - h / 2.0),
            (cx + w / 2.0, cy + h / 2.0), (cx - w / 2.0, cy + h / 2.0)]


def dia_poly(cx, cy, w, h):
    return [(cx, cy - h / 2.0), (cx + w / 2.0, cy), (cx, cy + h / 2.0), (cx - w / 2.0, cy)]


def aabb(poly):
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    return min(xs), min(ys), max(xs), max(ys)


def aabb_hit(a, b):
    ax0, ay0, ax1, ay1 = aabb(a)
    bx0, by0, bx1, by1 = aabb(b)
    return ax0 < bx1 and bx0 < ax1 and ay0 < by1 and by0 < ay1


def _near(p, q, eps2=0.25):
    return (p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 < eps2


def optimize(entities, relations, W, H, rounds=8, verbose=False,
             w_cross=W_CROSS, w_thru=W_THRU, w_overlap=W_OVERLAP,
             move_entities=False, ent_step=45.0, ent_rounds=2):
    """返回 (entities, relations)，坐标经过优化，其余字段原样保留。"""
    EW, EH, DW, DH = G.EW, G.EH, G.DW, G.DH
    ents = [list(e) for e in entities]
    rels = [list(r) for r in relations]
    n = len(rels)
    st = {}

    def segs_of(i, ent):
        _nm, a, b, rx, ry, _ca, _cb = rels[i]
        ax, ay = ent[a][3], ent[a][4]
        bx, by = ent[b][3], ent[b][4]
        return [(G.rect_edge(ax, ay, EW, EH, rx, ry), G.diamond_edge(rx, ry, DW, DH, ax, ay)),
                (G.diamond_edge(rx, ry, DW, DH, bx, by), G.rect_edge(bx, by, EW, EH, rx, ry))]

    def rebuild():
        ent = {e[0]: e for e in ents}
        st['ent'] = ent
        st['ent_boxes'] = [(e[1], rect_poly(e[3], e[4], EW, EH)) for e in ents]
        st['segs'] = [segs_of(i, ent) for i in range(n)]
        st['shrunk'] = [[G.shrink(p, q, 2.0) for (p, q) in st['segs'][i]] for i in range(n)]
        st['dias'] = [dia_poly(r[3], r[4], DW, DH) for r in rels]

    def cost_i(i):
        ent_boxes, segs, dias = st['ent_boxes'], st['segs'], st['dias']
        c = 0.0
        mybox = dias[i]
        for (x, y) in mybox:
            if x < 0 or y < 0 or x > W or y > H:
                c += W_RECT
        for _cn, poly in ent_boxes:
            if aabb_hit(mybox, poly):
                c += w_overlap
        for j in range(n):
            if j != i and aabb_hit(mybox, dias[j]):
                c += w_overlap
        # 我的菱形挡住别人的线段 —— 与自检 line_thru 对称的那一向。
        # 缺了这一向，贪心会把菱形挪到「自己很顺、横挡别人」的位置：
        # 自身代价不涨，真实自检却 line_thru +1（实测 optA 把 thru 从 1 抬到 5）。
        for j in range(n):
            if j == i:
                continue
            for (s3, t3) in st['shrunk'][j]:
                if G.poly_cross(s3, t3, mybox):
                    c += w_thru
        for (p, q) in segs[i]:
            s, t = G.shrink(p, q, 2.0)
            for _cn, poly in ent_boxes:
                if G.poly_cross(s, t, poly):
                    c += w_thru
            for j in range(n):
                if j != i and G.poly_cross(s, t, dias[j]):
                    c += w_thru
            for j in range(n):
                if j == i:
                    continue
                for (p3, p4) in segs[j]:
                    if (_near(p, p3) or _near(p, p4) or
                            _near(q, p3) or _near(q, p4)):
                        continue
                    if G.seg_cross(p, q, p3, p4):
                        c += w_cross
        _nm, a, b, rx, ry, _ca, _cb = rels[i]
        mx = (st['ent'][a][3] + st['ent'][b][3]) / 2.0
        my = (st['ent'][a][4] + st['ent'][b][4]) / 2.0
        c += DRIFT * math.hypot(rx - mx, ry - my)
        return c

    def total():
        return sum(cost_i(i) for i in range(n)) / 2.0

    def candidates(i):
        _nm, a, b, _rx, _ry, _ca, _cb = rels[i]
        mx = (st['ent'][a][3] + st['ent'][b][3]) / 2.0
        my = (st['ent'][a][4] + st['ent'][b][4]) / 2.0
        out = []
        for r in RADII:
            if r == 0:
                out.append((mx, my))
                continue
            for k in range(STEPS):
                th = 2.0 * math.pi * k / STEPS
                out.append((mx + r * math.cos(th), my + r * math.sin(th)))
        return out

    rebuild()

    # ---- 阶段 1：菱形避让 ----
    for rnd in range(rounds):
        moved = 0
        for i in range(n):
            base = cost_i(i)
            best_c, best_pos = base, (rels[i][3], rels[i][4])
            for (px, py) in candidates(i):
                rels[i][3], rels[i][4] = px, py
                st['dias'][i] = dia_poly(px, py, DW, DH)
                st['segs'][i] = segs_of(i, st['ent'])
                c = cost_i(i)
                if c < best_c - 1e-9:
                    best_c, best_pos = c, (px, py)
            rels[i][3], rels[i][4] = best_pos
            st['dias'][i] = dia_poly(best_pos[0], best_pos[1], DW, DH)
            st['segs'][i] = segs_of(i, st['ent'])
            st['shrunk'][i] = [G.shrink(p, q, 2.0) for (p, q) in st['segs'][i]]
            if best_c < base - 1e-9:
                moved += 1
        if verbose:
            print('    菱形轮 %d: 改进了 %d/%d 条' % (rnd + 1, moved, n))
        if moved == 0:
            break

    # ---- 阶段 2：实体微调（可选）----
    if move_entities:
        deltas = [(0, 0), (ent_step, 0), (-ent_step, 0), (0, ent_step), (0, -ent_step),
                  (ent_step, ent_step), (-ent_step, ent_step),
                  (ent_step, -ent_step), (-ent_step, -ent_step)]
        for rnd in range(ent_rounds):
            moved = 0
            for k in range(len(ents)):
                base = total()
                bx, by = ents[k][3], ents[k][4]
                best = (base, bx, by)
                for (dx, dy) in deltas:
                    ents[k][3], ents[k][4] = bx + dx, by + dy
                    rebuild()
                    c = total()
                    if c < best[0] - 1e-9:
                        best = (c, ents[k][3], ents[k][4])
                ents[k][3], ents[k][4] = best[1], best[2]
                rebuild()
                if best[0] < base - 1e-9:
                    moved += 1
            if verbose:
                print('    实体轮 %d: 移动了 %d/%d 个实体' % (rnd + 1, moved, len(ents)))
            if moved == 0:
                break

    return [tuple(e) for e in ents], [tuple(r) for r in rels]


def _selfcheck(entities, relations, W, H):
    """用 gen_er 的原始自检口径量一遍（与优化器内部代价同口径，但独立计算）。"""
    G.ENTITIES, G.RELATIONS, G.W, G.H = entities, relations, W, H
    _svg, chk = G.build()
    return chk


def main(argv=None):
    ap = argparse.ArgumentParser(
        description='E-R 图布局求解器：只挪菱形（可选再微调实体），输出优化后的规格')
    ap.add_argument('spec', help='输入规格 JSON')
    ap.add_argument('-o', '--out', help='优化后的规格 JSON（省略则只打印前后对比）')
    ap.add_argument('--rounds', type=int, default=8, help='菱形避让轮数（默认 8）')
    ap.add_argument('--w-cross', type=float, default=W_CROSS, help='交叉权重（默认 %.0f）' % W_CROSS)
    ap.add_argument('--w-thru', type=float, default=W_THRU, help='穿框权重（默认 %.0f）' % W_THRU)
    ap.add_argument('--w-overlap', type=float, default=W_OVERLAP, help='重叠权重（默认 %.0f）' % W_OVERLAP)
    ap.add_argument('--move-entities', action='store_true',
                    help='额外微调实体位置（更慢，实测收益有限）')
    ap.add_argument('--verbose', action='store_true', help='打印每轮改进数')
    a = ap.parse_args(argv)

    with open(a.spec, encoding='utf-8') as f:
        spec = json.load(f)
    entities, relations = spec['entities'], spec['relations']
    W, H = spec.get('W', G.W), spec.get('H', G.H)

    c0 = _selfcheck(entities, relations, W, H)
    e2, r2 = optimize(entities, relations, W, H, rounds=a.rounds,
                      w_cross=a.w_cross, w_thru=a.w_thru, w_overlap=a.w_overlap,
                      move_entities=a.move_entities, verbose=a.verbose)
    c1 = _selfcheck(e2, r2, W, H)

    fmt = 'rect_out=%d  box_overlap=%d  line_cross=%d  line_thru=%d'
    print('优化前: ' + fmt % (c0['rect_out'], c0['box_overlap'], c0['line_cross'], c0['line_thru']))
    print('优化后: ' + fmt % (c1['rect_out'], c1['box_overlap'], c1['line_cross'], c1['line_thru']))

    if a.out:
        payload = {'entities': [list(x) for x in e2], 'relations': [list(x) for x in r2],
                   'W': W, 'H': H}
        if '_meta' in spec:
            payload['_meta'] = spec['_meta']
        out = os.path.abspath(a.out)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, 'w', encoding='utf-8', newline='\n') as f:
            json.dump(payload, f, ensure_ascii=False, indent=1)
        print('SPEC -> %s' % out)

    hard0 = c0['rect_out'] or c0['box_overlap'] or c0['line_thru']
    hard1 = c1['rect_out'] or c1['box_overlap'] or c1['line_thru']
    return 0 if (not hard1 or hard0) else 1


if __name__ == '__main__':
    sys.exit(main())
