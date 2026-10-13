# -*- coding: utf-8 -*-
"""E-R 图引擎路由器 —— 确定性纯函数，供 LLM 调用后「服从」。

职责边界（本模块只做这一件事）：
    给定「实体 + 联系」规格 → 输出该走哪一档引擎、为什么、证据是什么。

它**不做**：
  · 语义判断（哪些表是实体、哪些 m:n 中间表是菱形、哪些外键是审计字段该排除）
    —— 那是 LLM 的活（文本 → 结构化规格）。
  · 出图 —— 那是 gen_er.py / optimize_layout.py 的活。

为什么必须是一个脚本，而不是让 LLM 直接「看着表数选」：
    因为「表数 → 难度」不是可靠映射。实测同样 25 个实体、同样 28 条联系：
    边撒得匀（最大度 4）求解器 3/3 通过；边向 3 个中心表集中（最大度 11）0/3。
    真正的判据不是表数，而是**跑一次生成器读自检**（毫秒级、确定性、不会猜错）。
    表数 + 最大度数只用来给「先试哪一档」的先验 + 给 LLM 一个工作量预期。

返回结构（JSON 可序列化）：
    {tier, engine, action, passed, metrics, prior, evidence, reason, optimized}
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen_er as G
import optimize_layout as OL

HARD = ('rect_out', 'box_overlap', 'line_thru')       # 任何情况都不该有的硬伤
SOFT = ('line_cross',)                                # 规范不禁止，只伤可读性

# 先验阈值：只决定「先试哪一档」的预期，不决定最终结论（最终结论由自检兜底）
PRIOR_DIRECT_MAX = 12          # ≤ 此值且低度数 → 直排通常就过
PRIOR_SOLVER_MAX = 25          # ≤ 此值且度数不高 → 求解器档通常够（随机分层拓扑实测 100%）
HUB_DEGREE_RATIO = 0.25        # 最大度数 ≥ 0.25n 视为枢纽型拓扑
DMAX_SAFE = 8                  # 最大度数 ≤ 此值，求解器档通常吃得下（实测 8 过 / 11 不过）


def _degrees(relations):
    d = {}
    for _nm, a, b, _rx, _ry, _ca, _cb in relations:
        d[a] = d.get(a, 0) + 1
        d[b] = d.get(b, 0) + 1
    return d


def measure(entities, relations):
    n, m = len(entities), len(relations)
    deg = _degrees(relations)
    ds = sorted(deg.values(), reverse=True) or [0]
    dmax = ds[0]
    top3 = sum(ds[:3])
    return {
        'entities': n,
        'relations': m,
        'max_degree': dmax,
        'mean_degree': round(sum(ds) / float(n), 2) if n else 0.0,
        'm_over_n': round(m / float(n), 2) if n else 0.0,
        'top3_degree_share': round(top3 / float(2 * m), 3) if m else 0.0,
        'dmax_over_n': round(dmax / float(n), 2) if n else 0.0,
        'topology': 'hub' if (n and dmax >= HUB_DEGREE_RATIO * n) else 'mesh',
        # 实测最难的不是表多，是「一张表挂十几条线」——这个指标才是难度主因
        'degree_band': 'high' if dmax > DMAX_SAFE else ('mid' if dmax > 4 else 'low'),
    }


def selfcheck(entities, relations, W, H):
    G.ENTITIES, G.RELATIONS, G.W, G.H = entities, relations, W, H
    _svg, chk = G.build()
    return chk


def _counts(chk):
    return {k: chk[k] for k in HARD + SOFT}


def _hard_ok(chk):
    return all(chk[k] == 0 for k in HARD)


def prior_tier(metrics):
    """预期档位 —— 只是给 LLM 的工作量先验（省时间的猜测），不是结论。

    刻意不看「表数」单独决策：实测同样 25 个实体、同样 28 条联系，边撒得匀
    （最大度 4）时求解器 3/3 通过，边向中心表集中（最大度 11）时 0/3。
    所以这里同时看 max_degree，且最终是否通过仍由自带自检判定。
    """
    n, dmax = metrics['entities'], metrics['max_degree']
    if metrics['degree_band'] == 'high':          # 有中心表挂一堆线 → 预计救不动
        return 2
    if n <= PRIOR_DIRECT_MAX and dmax <= 4:
        return 0
    if n <= PRIOR_SOLVER_MAX:
        return 1
    return 2


def route(entities, relations, W=None, H=None, rounds=8, w_cross=6):
    W = W or G.W
    H = H or G.H
    metrics = measure(entities, relations)
    prior = prior_tier(metrics)
    ev = {}

    # ---- 档 0：直排（规格给的坐标直接用）----
    c0 = selfcheck(entities, relations, W, H)
    ev['tier0'] = _counts(c0)
    if _hard_ok(c0):
        return {
            'tier': 0, 'engine': 'gen_er', 'passed': True, 'optimized': None,
            'action': '直接用给定坐标出图（gen_er.build）',
            'metrics': metrics, 'prior': prior, 'evidence': ev,
            'reason': '给定坐标已经通过全部硬性自检，无需求解器',
        }

    # ---- 档 1：求解器（只挪菱形，低交叉权重优先清硬伤）----
    e1, r1 = OL.optimize(entities, relations, W, H, rounds=rounds, w_cross=w_cross)
    c1 = selfcheck(e1, r1, W, H)
    ev['tier1'] = _counts(c1)
    if _hard_ok(c1):
        return {
            'tier': 1, 'engine': 'optimize_layout', 'passed': True,
            'optimized': {'entities': [list(x) for x in e1],
                          'relations': [list(x) for x in r1], 'W': W, 'H': H},
            'action': 'gen_er + optimize_layout.optimize(rounds=%d, w_cross=%s)' % (rounds, w_cross),
            'metrics': metrics, 'prior': prior, 'evidence': ev,
            'reason': '直排有硬伤，求解器只挪菱形（不动实体）后全部清零',
        }

    # ---- 档 2：整体布局引擎 —— 未实现；直接给出等价替代 ----
    deg = _degrees(relations)
    worst = sorted(deg.items(), key=lambda kv: -kv[1])[:1]
    cause = ('最可能的原因：中心表「%s」挂了 %d 条联系，一个框周围摆不下这么多'
             '菱形（实测最大度 8 能过、11 过不了）' % (worst[0][0], worst[0][1])
             if worst else '')
    return {
        'tier': 3, 'engine': None, 'passed': False, 'optimized': None,
        'action': '拆图：LLM 按语义把规格切成「总体图 + 若干局部图」，各自回到档 0/1',
        'metrics': metrics, 'prior': prior, 'evidence': ev,
        'reason': ('求解器（档 1）仍未能清零硬伤。%s。档 2「整体布局引擎」尚未实现，'
                   '因此升到档 3 拆图 —— 这也是大 schema 论文图的标准做法' % cause),
        'unimplemented_tier2': True,
    }


def route_file(path, **kw):
    with open(path, encoding='utf-8') as f:
        spec = json.load(f)
    return route(spec['entities'], spec['relations'],
                 W=spec.get('W'), H=spec.get('H'), **kw)


def main(argv=None):
    ap = argparse.ArgumentParser(
        description='E-R 图引擎路由器：给定规格 → 该走哪一档引擎、为什么、证据是什么')
    ap.add_argument('spec', help='规格 JSON：{"entities": [...], "relations": [...], "W": , "H": }')
    ap.add_argument('-o', '--out', help='把结论 JSON 写到此路径（省略则只打印）')
    ap.add_argument('--rounds', type=int, default=8, help='求解器迭代轮数（默认 8）')
    ap.add_argument('--w-cross', type=float, default=6.0, help='求解器交叉权重（默认 6）')
    ap.add_argument('--quiet', action='store_true', help='只打印档位与是否通过')
    a = ap.parse_args(argv)

    res = route_file(a.spec, rounds=a.rounds, w_cross=a.w_cross)
    if a.quiet:
        print('tier=%d engine=%s passed=%s' % (res['tier'], res['engine'], res['passed']))
    else:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    if a.out:
        out = os.path.abspath(a.out)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, 'w', encoding='utf-8', newline='\n') as f:
            json.dump(res, f, ensure_ascii=False, indent=1)
        print('ROUTE -> %s' % out)
    return 0 if res['passed'] or res['tier'] == 3 else 1


if __name__ == '__main__':
    sys.exit(main())
