# -*- coding: utf-8 -*-
"""取局部 —— 以某个实体为中心切出邻居子图，并重新布局。

「视图档位」（--view）管的是**属性画到多深**；本模块管的是**画多大范围**。
两轴正交：整库 × 0 属性 = 全局总图；某个实体周围 × 全部属性 = 局部详图。

这也是路由规则里「大 schema 走拆图」那一档（tier 3）的机械化实现 ——
此前工具只会*建议*拆图，现在能直接把图拆出来。

    erfigure scope spec.json --focus course --depth 2 -o local.json
    erfigure scope spec.json --focus course --depth 2 -o local.json --view full

--depth 以「实体到实体」算跳数（菱形折叠掉不计数）：
    depth=0  只有该实体
    depth=1  该实体 + 直接相连的实体与它们之间的联系   ← 常用
    depth=2  再往外扩一圈
菱形只在两端实体都落在范围内时才保留 —— 否则会留下一堆悬空菱形。
"""
import argparse
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen_er_detail as D                    # noqa: E402
import stress_test as S                      # noqa: E402
from ddl_to_spec import layered_layout       # noqa: E402

MARGIN = 90.0


def entity_graph(spec):
    """实体投影图：两个实体共享一条联系则相邻（菱形折叠掉）。"""
    adj = {k: set() for k, v in spec['nodes'].items() if v['kind'] == 'rect'}
    for rid, a, b, _ca, _cb in spec['relations']:
        adj.setdefault(a, set()).add(b)
        adj.setdefault(b, set()).add(a)
    return adj


def extract(spec, focus, depth=1):
    """以 focus 实体为中心取子图，并重新布局。

    返回一份新的局部图规格（nodes + attrs + relations + W/H），
    属性坐标一律留空 —— 交给 gen_er_detail.layout_attrs 按 --view 排位。
    """
    nodes = spec['nodes']
    adj = entity_graph(spec)
    if focus not in adj:
        ents = ', '.join(sorted(adj))
        if focus in nodes:
            raise KeyError('--focus 要的是实体（矩形节点），%r 是联系菱形；可选实体：%s'
                           % (focus, ents))
        raise KeyError('规格里没有实体 %r；可选：%s' % (focus, ents))
    dist = {focus: 0}
    q = [focus]
    while q:
        u = q.pop(0)
        if dist[u] >= depth:
            continue
        for v in sorted(adj.get(u, ())):
            if v not in dist:
                dist[v] = dist[u] + 1
                q.append(v)
    keep_ent = set(dist)
    keep_rel = [list(r) for r in spec['relations']
                if r[1] in keep_ent and r[2] in keep_ent]
    keep = keep_ent | set(r[0] for r in keep_rel)

    sub_nodes = {k: dict(v) for k, v in nodes.items() if k in keep}
    sub_attrs = []
    for a in spec['attrs']:
        owner, name = a[0], a[1]
        key = bool(a[4]) if len(a) >= 5 else bool(a[2])
        if owner in keep:
            sub_attrs.append([owner, name, None, None, key])   # 坐标全部重算
    return _relayout(sub_nodes, keep_rel, sub_attrs)


def _relayout(nodes, rels, attrs):
    """实体走 BFS 分层，菱形沿连线找空位（与 ddl_to_spec 同一套思路）。"""
    ents = [(k, v['label'], v.get('sub', '')) for k, v in nodes.items()
            if v['kind'] == 'rect']
    eids = [e[0] for e in ents]
    pairs = set((r[1], r[2]) for r in rels)
    pos, _W, _H = layered_layout(eids, pairs)

    boxes, spots = [], {}
    for eid in eids:
        x, y = pos[eid]
        boxes.append(S.rect_poly(x, y))
    for r in sorted(rels, key=lambda r: (r[1], r[2], r[3])):
        rid, a, b = r[0], r[1], r[2]
        ax, ay = pos[a]
        bx, by = pos[b]
        mx, my = (ax + bx) / 2.0, (ay + by) / 2.0
        dx, dy = bx - ax, by - ay
        L = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / L, dx / L
        spot = None
        for step in range(S.DIAMOND_TRIES):
            cand = [(mx, my)] if step == 0 else [
                (mx + nx * step * S.DIAMOND_STEP, my + ny * step * S.DIAMOND_STEP),
                (mx - nx * step * S.DIAMOND_STEP, my - ny * step * S.DIAMOND_STEP)]
            for px, py in cand:
                p = S.dia_poly(px, py)
                if any(S.hit(p, q) for q in boxes):
                    continue
                spot = (px, py)
                break
            if spot:
                break
        if not spot:
            spot = (mx, my)
        boxes.append(S.dia_poly(*spot))
        spots[rid] = spot

    coord = {}
    for k, v in nodes.items():
        coord[k] = pos[k] if v['kind'] == 'rect' else spots.get(k, (v['cx'], v['cy']))

    polys = [S.rect_poly(*coord[k]) if v['kind'] == 'rect' else S.dia_poly(*coord[k])
             for k, v in nodes.items()]
    x0 = min(p[0] for poly in polys for p in poly)
    y0 = min(p[1] for poly in polys for p in poly)
    x1 = max(p[0] for poly in polys for p in poly)
    y1 = max(p[1] for poly in polys for p in poly)
    dx, dy = MARGIN - x0, MARGIN - y0

    out_nodes = {}
    for k, v in nodes.items():
        nv = dict(v)
        nv['cx'] = round(coord[k][0] + dx, 1)
        nv['cy'] = round(coord[k][1] + dy, 1)
        out_nodes[k] = nv
    return {
        'nodes': out_nodes,
        'attrs': attrs,
        'relations': rels,
        'W': int(round(x1 - x0 + 2 * MARGIN)),
        'H': int(round(y1 - y0 + 2 * MARGIN)),
    }


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog='erfigure scope',
        description='以某个实体为中心切出局部子图并重新布局')
    ap.add_argument('spec', help='规格 JSON（局部图格式：nodes + attrs + relations）')
    ap.add_argument('--focus', required=True, help='中心实体 id')
    ap.add_argument('--depth', type=int, default=1,
                    help='往外扩几跳（实体到实体算一跳），默认 1')
    ap.add_argument('-o', '--out', required=True, help='输出的局部规格 JSON')
    ap.add_argument('--view', choices=D.VIEW_MODES,
                    help='顺带出一张图（按该属性档位）')
    ap.add_argument('--svg', help='顺带出图时的 SVG 路径（需配 --view）')
    ap.add_argument('--quiet', action='store_true', help='只输出路径')
    a = ap.parse_args(argv)

    spec = D.load_spec(a.spec)
    sub = extract(spec, a.focus, a.depth)
    out = os.path.abspath(a.out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        json.dump({k: sub[k] for k in ('nodes', 'attrs', 'relations', 'W', 'H')},
                  f, ensure_ascii=False, indent=1)

    if not a.quiet:
        print('focus=%s depth=%d  实体 %d / 联系 %d / 属性 %d'
              % (a.focus, a.depth,
                 sum(1 for n in sub['nodes'].values() if n['kind'] == 'rect'),
                 len(sub['relations']), len(sub['attrs'])))
        print('SPEC -> %s' % out)

    if a.view:
        D.apply_view(sub, a.view)
        D.layout_attrs(sub)
        svg, chk = D.build(sub)
        target = os.path.abspath(a.svg or os.path.splitext(out)[0]
                                 + '-' + a.view + '.svg')
        with open(target, 'w', encoding='utf-8', newline='\n') as f:
            f.write(svg)
        hard = any(chk[k] for k in ('rect_out', 'box_overlap', 'line_cross', 'line_thru'))
        print('%-28s view=%-6s size=%dx%d  rect_out=%d  box_overlap=%d  line_cross=%d  line_thru=%d'
              % (os.path.basename(target), a.view, sub['W'], sub['H'],
                 chk['rect_out'], chk['box_overlap'], chk['line_cross'], chk['line_thru']))
        return 0 if not hard else 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
