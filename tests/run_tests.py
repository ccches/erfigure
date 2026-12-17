#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""erfigure 回归测试 —— 一条命令校验「仓库里的产物仍与仓库里的输入对应」。

跑法：
    python tests/run_tests.py            # 校验（CI / 交付前把关）
    python tests/run_tests.py --write    # 确认改动是有意的，重写 golden.json

校验内容（全部为确定性、无需网络的纯计算）：
  1. 确定性      —— 同一输入跑两次，字节一致
  2. 产物一致    —— 由 schema.sql + config.json 重新生成的规格与 SVG，与仓库里
                    已提交的产物逐字节一致（sha256 对齐 golden.json）
  3. 自检        —— 两个示例的四项几何自检全 0
  4. 导入器通用性 —— 合成 schema 夹具：显式外键（含非约定列名）、复合主键中间表、
                    注释转义单引号；实体 / m:n / 联系集合与 golden 一致
  5. 路由器      —— 12 表示例应判「无需拆图」，25 表枢纽拓扑应判「档 3 拆图」
  6. 反向测试    —— 故意把两个实体摆重叠，自检必须报错并以非 0 退出（证明自检是活的）
  7. 自动属性布局 —— case3 坐标留空 → layout_attrs 排位：自检全 0、可复现、与已提交产物
                    一致；并验证它「确实重排了坐标」以及 6x6 规模不退化

PNG 不纳入基线：它由 resvg 的版本决定，不是本仓库的确定性产物。
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCRIPTS = os.path.join(ROOT, 'scripts')
sys.path.insert(0, SCRIPTS)

CLI = os.path.join(SCRIPTS, 'erfigure.py')
GOLDEN = os.path.join(HERE, 'golden.json')

PASS, FAIL = [], []


def sha256(path):
    with open(path, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def check(name, cond, detail=''):
    (PASS if cond else FAIL).append(name)
    print('  %s %s%s' % ('PASS' if cond else 'FAIL', name,
                         ('  <- ' + detail) if (detail and not cond) else ''))


def rel(path):
    return os.path.relpath(path, ROOT).replace('\\', '/')


def canon_rel(r):
    """联系的无序规范化：两端 + 基数，端点调序时基数跟着换，便于用集合比对。"""
    _label, a, b, _rx, _ry, ca, cb = r
    return (a, b, ca, cb) if a <= b else (b, a, cb, ca)


def run_cli(args):
    r = subprocess.run([sys.executable, CLI] + args, capture_output=True,
                       text=True, encoding='utf-8', errors='replace', cwd=ROOT)
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def load_spec_check(spec_path, detail=None):
    """用生成器自己的纯函数跑一遍自检（不落盘）。

    detail 留空时按规格内容判断：有 'nodes' 键就是局部图（gen_er_detail），
    有 'entities' 的是总图（gen_er）—— 别按路径名猜。
    """
    if detail is None:
        with open(spec_path, encoding='utf-8') as f:
            detail = 'nodes' in json.load(f)
    if detail:
        import gen_er_detail
        spec = gen_er_detail.load_spec(spec_path)
        _svg, chk = gen_er_detail.build(spec)
    else:
        import gen_er
        gen_er.load_spec(spec_path)
        _svg, chk = gen_er.build()
    return {k: chk[k] for k in ('rect_out', 'box_overlap', 'line_cross', 'line_thru')}


# --------------------------------------------------------------------- 各项

def t_artifacts(golden, tmp):
    print('\n[1/9] 产物一致性与确定性（重新生成 → 逐字节比对）')
    case1 = os.path.join(ROOT, 'examples', 'case1-from-ddl')
    case2 = os.path.join(ROOT, 'examples', 'case2-detail')

    spec_a = os.path.join(tmp, 'spec_a.json')
    spec_b = os.path.join(tmp, 'spec_b.json')
    for out in (spec_a, spec_b):
        rc, log = run_cli(['from-ddl', os.path.join(case1, 'schema.sql'),
                           '-c', os.path.join(case1, 'config.json'),
                           '-o', out, '--quiet'])
        check('from-ddl 成功 (%s)' % os.path.basename(out), rc == 0, log.strip()[-300:])

    committed_spec = os.path.join(case1, 'spec.json')
    check('规格可复现（同一输入跑两次字节一致）', sha256(spec_a) == sha256(spec_b))
    check('规格与已提交版本一致', sha256(spec_a) == sha256(committed_spec),
          '%s != %s' % (sha256(spec_a)[:12], sha256(committed_spec)[:12]))
    check('规格符合 golden 基线',
          sha256(spec_a) == golden['artifacts'][rel(committed_spec)]['sha256'])

    svg_a = os.path.join(tmp, 'c1_a.svg')
    svg_b = os.path.join(tmp, 'c1_b.svg')
    rc, log = run_cli(['gen', spec_a, '-o', svg_a, '--quiet'])
    check('erfigure gen 成功（case1）', rc == 0, log.strip()[-300:])
    run_cli(['gen', spec_b, '-o', svg_b, '--quiet'])
    committed_svg1 = os.path.join(case1, 'output', 'course-platform-er.svg')
    check('case1 出图可复现', sha256(svg_a) == sha256(svg_b))
    check('case1 图与已提交版本一致', sha256(svg_a) == sha256(committed_svg1))
    check('case1 图符合 golden 基线',
          sha256(svg_a) == golden['artifacts'][rel(committed_svg1)]['sha256'])

    committed_spec2 = os.path.join(case2, 'spec.json')
    svg_c = os.path.join(tmp, 'c2.svg')
    rc, log = run_cli(['detail', committed_spec2, '-o', svg_c, '--quiet'])
    check('erfigure detail 成功（case2）', rc == 0, log.strip()[-300:])
    committed_svg2 = os.path.join(case2, 'output', 'enroll-detail-er.svg')
    if os.path.exists(svg_c):
        check('case2 图与已提交版本一致', sha256(svg_c) == sha256(committed_svg2))
        check('case2 图符合 golden 基线',
              sha256(svg_c) == golden['artifacts'][rel(committed_svg2)]['sha256'])
    else:
        check('case2 图与已提交版本一致', False, '本次未产出 %s' % svg_c)
    check('case2 规格符合 golden 基线',
          sha256(committed_spec2) == golden['artifacts'][rel(committed_spec2)]['sha256'])
    return spec_a


def t_selfcheck(golden):
    print('\n[2/9] 四项几何自检（示例应为全 0）')
    for r, want in golden['self_checks'].items():
        got = load_spec_check(os.path.join(ROOT, r.replace('/', os.sep)))
        check('%s → %s' % (r, got), got == want, '期望 %s' % want)


def t_ddl_importer(golden):
    print('\n[3/9] 导入器通用性（合成 schema 夹具）')
    import ddl_to_spec as D
    exp = golden['ddl_importer']
    fixture = os.path.join(ROOT, exp['_fixture'].replace('/', os.sep))
    with open(fixture, encoding='utf-8') as f:
        spec = D.convert(f.read(), {}, do_route=True)

    ents = sorted(e[0] for e in spec['entities'])
    check('实体集合 = %s' % exp['entities'], ents == sorted(exp['entities']), str(ents))

    joins = sorted(j['table'] for j in spec['_meta'].get('join_tables', []))
    check('m:n 中间表 = %s' % exp['join_tables'], joins == sorted(exp['join_tables']), str(joins))

    got_rel = sorted(map(canon_rel, spec['relations']))
    want_rel = sorted(canon_rel(['', r[0], r[1], 0, 0, r[2], r[3]]) for r in exp['relations'])
    check('联系集合（无序两端 + 基数）一致', got_rel == want_rel,
          '\n       got  %s\n       want %s' % (got_rel, want_rel))

    # 三个历史 bug 的直接断言
    pairs = {frozenset((r[1], r[2])) for r in spec['relations']}
    n_teacher_class = sum(1 for r in spec['relations']
                          if frozenset((r[1], r[2])) == frozenset(('teacher', 'class')))
    # class.teacher_id 与 class.head 两条显式外键都指向 teacher；
    # 若 head 那条被误当成 INDEX 丢掉，这里就只剩 2 条（1:n + m:n 各一）
    check('bug①：显式外键的非约定列名 class.head 未被丢掉',
          n_teacher_class == 3, 'teacher-class 联系条数 = %d（期望 3）' % n_teacher_class)
    check('bug①（附）：出现了非约定列名带来的额外联系而非只有命名约定的两条',
          frozenset(('class', 'student')) in pairs, str(sorted(map(sorted, pairs))))

    mn = [r for r in spec['relations'] if r[5] == 'm' and r[6] == 'n']
    check("bug②：复合主键中间表被认成 m:n 联系（两端 = teacher / class）",
          len(mn) == 1 and {mn[0][1], mn[0][2]} == {'teacher', 'class'}, str(mn))

    names = [e[1] for e in spec['entities']]
    check("bug③：注释里转义过的单引号 g''rade 仍解析出中文名", '班级' in names, str(names))

    # bug④：同一对实体之间「m:n 中间表」与「普通 1:n 外键」共存时
    #（如 家庭 ─加入─ 用户 与 家庭.creator_id → 用户），中间表的列只能挂在
    # m:n 那颗菱形上。早先按 frozenset(a,b) 配对，两条菱形都会命中中间表。
    fj = os.path.join(ROOT, 'tests', 'fixtures', 'join-with-sibling-fk.sql')
    with open(fj, encoding='utf-8') as f:
        d = D.convert(f.read(), {}, do_route=False, detail=True)
    multi = [r for r in d['relations'] if r[3] == 'm']
    plain = [r for r in d['relations'] if r[3] != 'm']
    owners = sorted(set(a[0] for a in d['attrs']))
    check('bug④：同一对实体间 m:n 与 1:n 并存，各自只生成一条联系',
          len(multi) == 1 and len(plain) == 1,
          'm:n=%d 1:n=%d rels=%s' % (len(multi), len(plain), d['relations']))
    check('bug④（附）：中间表的列只挂在 m:n 菱形上，1:n 菱形不带任何属性',
          bool(multi) and all(r[0] in owners for r in multi)
          and all(r[0] not in owners for r in plain),
          'attrs 宿主=%s  m:n 菱形=%s' % (owners, [r[0] for r in multi]))


def t_router(golden):
    print('\n[4/9] 路由器（分档判定）')
    import route_engine as R
    for r, want in golden['router'].items():
        res = R.route_file(os.path.join(ROOT, r.replace('/', os.sep)), rounds=8)
        check('%s → tier %s passed=%s' % (r, res['tier'], res['passed']),
              res['tier'] == want['tier'] and res['passed'] == want['passed'],
              '实得 tier %s passed %s' % (res['tier'], res['passed']))
        if want['tier'] == 3:
            check('档 3 结论标注了「档 2 未实现」', res.get('unimplemented_tier2') is True)


def t_negative(tmp):
    print('\n[5/9] 反向测试（自检必须真的是活的）')
    case1 = os.path.join(ROOT, 'examples', 'case1-from-ddl')
    with open(os.path.join(case1, 'spec.json'), encoding='utf-8') as f:
        spec = json.load(f)
    # 把 lesson 搬到与 course 完全重叠 —— 必然框重叠
    ents = [list(e) for e in spec['entities']]
    src = {e[0]: e for e in ents}
    src['lesson'][3], src['lesson'][4] = src['course'][3], src['course'][4]
    bad = os.path.join(tmp, 'overlap.json')
    with open(bad, 'w', encoding='utf-8') as f:
        json.dump({'entities': ents, 'relations': spec['relations'],
                   'W': spec['W'], 'H': spec['H']}, f, ensure_ascii=False)

    got = load_spec_check(bad)
    check('重叠被检出（box_overlap > 0）', got['box_overlap'] > 0, str(got))
    rc, log = run_cli(['check', bad])
    check('erfigure check 以非 0 退出', rc != 0, 'rc=%s' % rc)
    check('失败原因被打印出来', 'box_overlap' in log, log.strip()[-200:])


def t_attr_layout(golden, tmp):
    print('\n[6/9] 自动属性布局（坐标留空 → layout_attrs 排位）')
    import gen_er_detail as D
    case3 = os.path.join(ROOT, 'examples', 'case3-auto-attrs')
    spec_path = os.path.join(case3, 'spec.json')
    exp = golden['attr_layout']

    with open(spec_path, encoding='utf-8') as f:
        raw = json.load(f)
    check('case3 输入的属性坐标确实全部留空',
          all(len(a) == 3 for a in raw['attrs']), str(raw['attrs'][:2]))

    spec = D.load_spec(spec_path)
    placed, failed = D.layout_attrs(spec)
    check('放置 %d / 失败 %d' % (placed, failed),
          placed == exp['placed'] and failed == exp['failed'],
          '期望 %d/%d' % (exp['placed'], exp['failed']))
    _svg, chk = D.build(spec)
    got = {k: chk[k] for k in ('rect_out', 'box_overlap', 'line_cross', 'line_thru')}
    check('自动排完四项自检全 0', all(v == 0 for v in got.values()), str(got))

    out_a = os.path.join(tmp, 'c3_a.svg')
    out_b = os.path.join(tmp, 'c3_b.svg')
    for out in (out_a, out_b):
        rc, log = run_cli(['detail', spec_path, '-o', out, '--quiet'])
        check('erfigure detail 成功（%s）' % os.path.basename(out), rc == 0,
              log.strip()[-200:])
    committed = os.path.join(case3, 'output', 'course-platform-detail-er.svg')
    check('自动布局可复现（两次字节一致）', sha256(out_a) == sha256(out_b))
    check('case3 图与已提交版本一致', sha256(out_a) == sha256(committed),
          '%s != %s' % (sha256(out_a)[:12], sha256(committed)[:12]))
    check('case3 图符合 golden 基线',
          sha256(out_a) == golden['artifacts'][rel(committed)]['sha256'])

    # 不经 load_spec 也能直接吃 3 元素写法
    tiny = {'W': 400, 'H': 400, 'relations': [],
            'nodes': {'x': dict(kind='rect', label='X', sub='x', cx=200, cy=200)},
            'attrs': [['x', 'k', True], ['x', 'v', False]]}
    p2, f2 = D.layout_attrs(tiny)
    check('layout_attrs 直接吃 3 元素写法', p2 == 2 and f2 == 0, '%d/%d' % (p2, f2))

    # 自动布局确实在排：同规格开 auto_attrs 后坐标与手写版不同，但仍要合格
    man = D.load_spec(os.path.join(ROOT, 'examples', 'case2-detail', 'spec.json'))
    aut = D.load_spec(os.path.join(ROOT, 'examples', 'case2-detail', 'spec.json'))
    aut['auto_attrs'] = True
    D.layout_attrs(aut)
    moved = any(abs(a[2] - b[2]) > 1e-9 or abs(a[3] - b[3]) > 1e-9
                for a, b in zip(man['attrs'], aut['attrs']))
    check('自动布局确实重排了坐标（不是照抄）', moved)
    _s2, chk2 = D.build(aut)
    got2 = {k: chk2[k] for k in ('rect_out', 'box_overlap', 'line_cross', 'line_thru')}
    check('case2 手写规格改走自动布局后仍全 0', all(v == 0 for v in got2.values()), str(got2))

    # 规模能力不退化
    import attr_layout_bench as B
    big = B.make_spec(6, 6)
    D.layout_attrs(big)
    _s3, chk3 = D.build(big)
    got3 = {k: chk3[k] for k in ('rect_out', 'box_overlap', 'line_cross', 'line_thru')}
    check('6 实体 x 6 属性 全 0（规模能力不退化）',
          all(v == 0 for v in got3.values()), str(got3))

    # case4：全局结构（5 实体 / 4 联系）上只挂主键属性 —— 即教材里的「基本 E-R 图」。
    # 属性坐标留空，全部交给 layout_attrs；用来验证自动布局能扛住「实体 + 菱形 + 属性」
    # 三者在同一张图上共存的密集场景（比对 case3 只有两个节点）。
    case4 = os.path.join(ROOT, 'examples', 'case4-global-pk')
    s4p = os.path.join(case4, 'spec.json')
    s4 = D.load_spec(s4p)
    p4, f4 = D.layout_attrs(s4)
    check('case4 主键属性全部放下（放置 %d / 失败 %d）' % (p4, f4), (p4, f4) == (5, 0),
          '期望 5/0')
    _s4, chk4 = D.build(s4)
    got4 = {k: chk4[k] for k in ('rect_out', 'box_overlap', 'line_cross', 'line_thru')}
    check('case4 全局+主键 四项自检全 0', all(v == 0 for v in got4.values()), str(got4))
    out4 = os.path.join(tmp, 'c4.svg')
    rc, log = run_cli(['detail', s4p, '-o', out4, '--quiet'])
    check('erfigure detail 生成全局+主键图成功', rc == 0, log.strip()[-200:])
    committed4 = os.path.join(case4, 'output', 'course-platform-global-pk-er.svg')
    check('case4 图与已提交版本一致', sha256(out4) == sha256(committed4),
          '%s != %s' % (sha256(out4)[:12], sha256(committed4)[:12]))


def t_views(golden, tmp):
    print('\n[7/9] 多档视图与局部取图（--view / --focus）')
    case1 = os.path.join(ROOT, 'examples', 'case1-from-ddl')
    case5 = os.path.join(ROOT, 'examples', 'case5-views')
    spec5 = os.path.join(case5, 'spec.json')
    import gen_er_detail as D

    gen = os.path.join(tmp, 'c5_spec.json')
    rc, log = run_cli(['from-ddl', os.path.join(case1, 'schema.sql'),
                       '-c', os.path.join(case1, 'config.json'),
                       '-o', gen, '--detail', '--quiet'])
    check('from-ddl --detail 成功（建表脚本 → 局部图规格）', rc == 0, log.strip()[-200:])
    check('case5 局部图规格与已提交版本一致', sha256(gen) == sha256(spec5),
          '%s != %s' % (sha256(gen)[:12], sha256(spec5)[:12]))
    check('case5 规格符合 golden 基线',
          sha256(spec5) == golden['artifacts'][rel(spec5)]['sha256'])

    raw = D.load_spec(spec5)
    shape = (sum(1 for n in raw['nodes'].values() if n['kind'] == 'rect'),
             len(raw['relations']), len(raw['attrs']),
             sum(1 for a in raw['attrs'] if a[4]))
    check('case5 规格 = 5 实体 / 4 联系 / 11 属性（含 5 主键）', shape == (5, 4, 11, 5), str(shape))

    outdir = os.path.join(tmp, 'v5')
    rc, log = run_cli(['views', spec5, '-d', outdir, '--stem', 'course-platform'])
    check('erfigure views 三档全成功', rc == 0, log.strip()[-300:])
    for v, want in (('global', (0, 1150, 545)), ('basic', (5, 1178, 412)),
                    ('full', (11, 1294, 478))):
        spec = D.load_spec(spec5)
        D.apply_view(spec, v)
        D.layout_attrs(spec)
        _svg, chk = D.build(spec)
        got = {k: chk[k] for k in ('rect_out', 'box_overlap', 'line_cross', 'line_thru')}
        got_shape = (len(spec['attrs']), spec['W'], spec['H'])
        check('view=%s → 属性 %d / %dx%d / 自检全 0' % ((v,) + want),
              got_shape == want and all(x == 0 for x in got.values()),
              str(got_shape) + ' ' + str(got))
        committed = os.path.join(case5, 'output', 'course-platform-%s.svg' % v)
        produced = os.path.join(outdir, 'course-platform-%s.svg' % v)
        check('view=%s 图与已提交版本一致' % v, sha256(produced) == sha256(committed))
        check('view=%s 图符合 golden 基线' % v,
              sha256(committed) == golden['artifacts'][rel(committed)]['sha256'])

    # 局部取图：范围由 --focus/--depth 决定，深度应单调铺开
    import scope
    base = D.load_spec(spec5)
    counts = []
    for d in (0, 1, 2):
        sub = scope.extract(base, 'student', d)
        counts.append((sum(1 for n in sub['nodes'].values() if n['kind'] == 'rect'),
                       len(sub['relations'])))
    check('局部深度单调 0→(1,0) 1→(2,1) 2→(5,4)', counts == [(1, 0), (2, 1), (5, 4)],
          str(counts))

    local_json = os.path.join(case5, 'local-student.json')
    gen_local = os.path.join(tmp, 'local-student.json')
    local_svg = os.path.join(case5, 'output', 'course-platform-local-student.svg')
    gen_svg = os.path.join(tmp, 'local-student.svg')
    rc, log = run_cli(['scope', spec5, '--focus', 'student', '--depth', '1',
                       '-o', gen_local, '--view', 'full', '--svg', gen_svg, '--quiet'])
    check('erfigure scope 成功', rc == 0, log.strip()[-200:])
    check('局部子图规格与已提交版本一致', sha256(gen_local) == sha256(local_json))
    check('局部图与已提交版本一致', sha256(gen_svg) == sha256(local_svg))

    # 两轴正交：范围（--focus）与深度（--view）可以叠加
    rc, log = run_cli(['views', spec5, '-d', os.path.join(tmp, 'both'), '--stem', 'x',
                       '--focus', 'lesson', '--depth', '1', '--views', 'global,full'])
    check('--focus 与 --views 叠加可用', rc == 0, log.strip()[-300:])

    # gen（总图渲染器）与 detail --view global（通用引擎 0 属性档）是两套独立实现，
    # 但**同一套坐标下必须逐字节一致** —— 此前没有任何断言守着这条，两边各自演化
    # 就会悄悄分叉（表现为「总图走 gen、图册走 detail」交出去的两张图差几个像素）。
    # 注意：这里刻意用 case1 的全精度坐标升格，而不是直接拿 case5（它的坐标被
    # ddl_to_spec 的 round(x, 1) 截过一位小数，比全精度差 0.1px，那是规格精度差异
    # 而非渲染分叉，别把它误当成 bug）。
    import gen_er as G
    with open(os.path.join(case1, 'spec.json'), encoding='utf-8') as f:
        tot = json.load(f)
    lifted = {'W': tot['W'], 'H': tot['H'], 'nodes': {}, 'attrs': [], 'relations': []}
    for eid, label, table, cx, cy in tot['entities']:
        lifted['nodes'][eid] = dict(kind='rect', label=label, sub=table, cx=cx, cy=cy)
    for i, (label, a, b, rx, ry, ca, cb) in enumerate(tot['relations']):
        rid = 'rel%d' % i
        lifted['nodes'][rid] = dict(kind='diamond', label=label, cx=rx, cy=ry)
        lifted['relations'].append((rid, a, b, ca, cb))
    D.apply_view(lifted, 'global')
    svg_detail, chk_detail = D.build(lifted)
    G.load_spec(os.path.join(case1, 'spec.json'))
    svg_gen, chk_gen = G.build()
    check('gen 与 detail --view global 在同一坐标下 SVG 逐字节一致',
          svg_gen == svg_detail,
          'gen %dB vs detail %dB' % (len(svg_gen.encode()), len(svg_detail.encode())))
    check('gen 与 detail --view global 四项自检结论一致',
          all(chk_gen[k] == chk_detail[k]
              for k in ('rect_out', 'box_overlap', 'line_cross', 'line_thru')),
          '%s vs %s' % ({k: chk_gen[k] for k in ('rect_out', 'box_overlap', 'line_cross', 'line_thru')},
                        {k: chk_detail[k] for k in ('rect_out', 'box_overlap', 'line_cross', 'line_thru')}))


JS_RUNNER = os.path.join(HERE, 'js-core-runner.js')

# 覆盖三种输入形态：坐标手写 / 属性坐标全留空（走自动排位）/ 从大图切出的子图
JS_CASES = [
    'examples/case2-detail/spec.json',
    'examples/case3-auto-attrs/spec.json',
    'examples/case4-global-pk/spec.json',
    'examples/case5-views/spec.json',
    'examples/case5-views/local-student.json',
]


def find_node():
    """找一个可用的 node。

    找不到就跳过交叉验证 —— 编辑器本身零依赖，node 只用来做「两份几何实现
    没有漂」这层额外证明，不该因此让整个回归失败。
    """
    exe = shutil.which('node')
    if exe:
        return exe
    import glob as _glob
    pats = [os.path.expanduser('~/.workbuddy/binaries/node/versions/*/node.exe'),
            os.path.expanduser('~/.workbuddy/binaries/node/versions/*/bin/node'),
            '/usr/local/bin/node', '/usr/bin/node',
            'C:/Program Files/nodejs/node.exe']
    for pat in pats:
        for hit in sorted(_glob.glob(pat), reverse=True):
            if os.path.exists(hit):
                return hit
    return None


def t_entities(tmp):
    print('\n[8/10] 单体图批量出口（erfigure entities）')
    case5 = os.path.join(ROOT, 'examples', 'case5-views', 'spec.json')
    src = json.load(open(case5, encoding='utf-8'))
    ents = [k for k, v in src['nodes'].items() if v['kind'] == 'rect']
    n_attr = {}
    for a in src['attrs']:
        n_attr[a[0]] = n_attr.get(a[0], 0) + 1

    d1 = os.path.join(tmp, 'ent1')
    rc, log = run_cli(['entities', case5, '-o', d1, '--spec-out'])
    check('erfigure entities 成功', rc == 0, log.strip()[-300:])
    got = sorted(f[:-4] for f in os.listdir(d1) if f.endswith('.svg'))
    check('每个实体一张图（%d 张）' % len(ents), got == sorted(ents), str(got))

    lone, bad, counts = [], [], {}
    for eid in sorted(ents):
        sub = json.load(open(os.path.join(d1, eid + '.spec.json'), encoding='utf-8'))
        if list(sub['nodes']) != [eid]:
            lone.append(eid)
        counts[eid] = len(sub['attrs'])
        if sub.get('relations'):
            lone.append(eid + '(relations 非空)')
        got_chk = load_spec_check(os.path.join(d1, eid + '.spec.json'))
        if any(got_chk[k] for k in ('rect_out', 'box_overlap', 'line_cross', 'line_thru')):
            bad.append(eid)
    check('每张图只含那一个节点、且不带任何联系', not lone, str(lone))
    check('每张图的属性数与该节点自有的属性数一致',
          counts == {e: n_attr.get(e, 0) for e in ents}, str(counts))
    check('每张图四项自检全 0', not bad, str(bad))

    # 从「规格 → 图」这条路回到「图 → 规格 → 图」应当是同一个字节
    eid = sorted(ents)[0]
    again = os.path.join(tmp, 're-' + eid + '.svg')
    rc2, _ = run_cli(['detail', os.path.join(d1, eid + '.spec.json'), '-o', again])
    check('%s 规格回灌 detail 得到逐字节一致的产物' % eid,
          rc2 == 0 and sha256(again) == sha256(os.path.join(d1, eid + '.svg')))

    d2 = os.path.join(tmp, 'ent2')
    run_cli(['entities', case5, '-o', d2, '--quiet'])
    same = all(sha256(os.path.join(d1, f)) == sha256(os.path.join(d2, f))
               for f in os.listdir(d2) if f.endswith('.svg'))
    check('批量出图可复现（两次逐字节一致）', same)

    # 无属性的节点出的是空框 —— 必须跳过并如实报出来，而不是悄悄给一张白图
    mini = {
        'W': 800.0, 'H': 600.0,
        'nodes': {
            'alpha': {'kind': 'rect', 'label': '甲表', 'sub': 'alpha',
                      'cx': 400.0, 'cy': 300.0},
            'beta': {'kind': 'rect', 'label': '乙表', 'sub': 'beta',
                     'cx': 400.0, 'cy': 300.0},
            'relx': {'kind': 'diamond', 'label': '关联', 'cx': 400.0, 'cy': 300.0},
        },
        'attrs': [['alpha', '主键', None, None, True],
                  ['alpha', '字段一', None, None, False],
                  ['relx', '联系字段', None, None, False]],
        'relations': [],
    }
    mp = os.path.join(tmp, 'mini.json')
    with open(mp, 'w', encoding='utf-8') as f:
        json.dump(mini, f, ensure_ascii=False)
    d3 = os.path.join(tmp, 'ent3')
    rc3, log3 = run_cli(['entities', mp, '-o', d3, '--kind', 'all'])
    made3 = sorted(f[:-4] for f in os.listdir(d3) if f.endswith('.svg'))
    check('菱形（联系）也能出单体图', rc3 == 0 and 'relx' in made3, str(made3))
    check('无属性节点被跳过（乙表不出）', 'beta' not in made3, str(made3))
    check('跳过项被如实报告', 'beta' in log3, log3.strip()[-200:])

    d4 = os.path.join(tmp, 'ent4')
    run_cli(['entities', mp, '-o', d4, '--name', 'label', '--kind', 'rect', '--quiet'])
    check('--name label 用中文名做文件名', os.path.exists(os.path.join(d4, '甲表.svg')),
          str(os.listdir(d4)))

    # ---- 图册（--html）：左侧目录 + 右侧大图，单文件离线 ----
    d5 = os.path.join(tmp, 'ent5')
    alb = os.path.join(tmp, 'album.html')
    rc5, log5 = run_cli(['entities', case5, '-o', d5, '--html', alb,
                         '--kind', 'all', '--name', 'label', '--title', '测试图册'])
    check('erfigure entities --html 成功', rc5 == 0 and os.path.exists(alb),
          log5.strip()[-200:])
    html = open(alb, encoding='utf-8').read()

    # 内联 JSON 用字符串切分取，不引 re：payload 里的 `</` 已被打断成 `<\/`，
    # 所以第一个 `</script>` 就是数据块的收尾。
    tag = '<script id="album-data" type="application/json">'
    data = {}
    if tag in html:
        i = html.index(tag) + len(tag)
        data = json.loads(html[i:html.index('</script>', i)])
    items = data.get('items', [])
    files = sorted(f[:-4] for f in os.listdir(d5) if f.endswith('.svg'))
    check('图册内联了页面数据', bool(items))
    check('图册收录了全部 %d 张' % len(files), len(items) == len(files),
          '%d vs %d' % (len(items), len(files)))
    check('图册条目带类型 / 标签 / 属性数',
          all(('kind' in it and 'label' in it and 'nattrs' in it) for it in items))

    # 关键：页面里的 spec 必须能用内联的 core 重画出与磁盘 .svg 逐字节相同的产物。
    # payload 不再内嵌 svg 全文（实测占 69% 体积，纯冗余）—— 未改动时导出走的就是
    # 这条重建路径，所以这条断言同时是「导出即原文件」的依据。
    node = find_node()
    drift = []
    if node:
        for it in items:
            p = os.path.join(d5, it['file'] + '.svg')
            if not os.path.exists(p):
                drift.append(it.get('file'))
                continue
            sp = os.path.join(tmp, 'album-%s.json' % it.get('file', 'x'))
            with open(sp, 'w', encoding='utf-8', newline='\n') as f:
                json.dump({'nodes': it['spec']['nodes'], 'attrs': it['spec']['attrs'],
                           'relations': it['spec'].get('relations', []),
                           'W': it['W'], 'H': it['H']}, f, ensure_ascii=False)
            r = subprocess.run([node, JS_RUNNER, sp, 'svg', it.get('view', 'full')],
                               capture_output=True, cwd=ROOT)
            got_svg = r.stdout.decode('utf-8') if r.returncode == 0 else ''
            if got_svg != open(p, encoding='utf-8').read():
                drift.append(it.get('file'))
        check('页面 spec 经 core 重建的 SVG 与磁盘产物逐字节一致', not drift, str(drift))
    else:
        print('  SKIP 未找到 node —— 跳过图册重建一致性校验')
    check('payload 不再内嵌 svg 全文（改为按 spec 重建）',
          all('svg' not in it for it in items),
          str([it.get('file') for it in items if 'svg' in it]))

    # ---- 整体图与逐表图**融合在同一份图册**里（v0.8.0）----
    check('图册最前是「整体图」', bool(items) and items[0].get('kind') == 'whole',
          str(items[0].get('kind')) if items else 'no items')
    whole = items[0] if items else {}
    wf = whole.get('file', '')
    check('整体图也落盘（00- 前缀，排在逐表图前面）',
          wf.startswith('00-') and os.path.exists(os.path.join(d5, wf + '.svg')), wf)
    check('整体图默认取 global 档（无属性）', whole.get('nattrs') == 0,
          str(whole.get('nattrs')))
    check('整体图条目带说明（实体 / 联系 / 档位）',
          '整库' in (whole.get('note') or ''), str(whole.get('note')))
    # 最强的一条：整体图不是另画的，就是 `detail --view global` 那一张
    dw = os.path.join(tmp, 'whole-global.svg')
    run_cli(['detail', case5, '--view', 'global', '-o', dw, '--quiet'])
    check('整体图与 detail --view global 逐字节一致',
          os.path.exists(dw)
          and open(dw, encoding='utf-8').read()
              == open(os.path.join(d5, wf + '.svg'), encoding='utf-8').read())

    d6 = os.path.join(tmp, 'ent6')
    alb6 = os.path.join(tmp, 'album6.html')
    run_cli(['entities', case5, '-o', d6, '--html', alb6, '--kind', 'rect',
             '--whole', 'off', '--quiet'])
    h6 = open(alb6, encoding='utf-8').read()
    i6 = h6.index(tag) + len(tag)
    items6 = json.loads(h6[i6:h6.index('</script>', i6)])['items']
    check('--whole off：图册里没有整体图，也不落盘',
          all(x['kind'] != 'whole' for x in items6)
          and not any(f.startswith('00-') for f in os.listdir(d6)),
          str(sorted(os.listdir(d6))))

    d7 = os.path.join(tmp, 'ent7')
    run_cli(['entities', case5, '-o', d7, '--kind', 'rect', '--whole', 'basic',
             '--quiet'])
    bw = os.path.join(d7, '00-整体基本图.svg')
    db = os.path.join(tmp, 'whole-basic.svg')
    run_cli(['detail', case5, '--view', 'basic', '-o', db, '--quiet'])
    check('--whole basic 不配 --html 也出整体图，且与 detail 同源',
          os.path.exists(bw) and open(bw, encoding='utf-8').read()
          == open(db, encoding='utf-8').read(), str(sorted(os.listdir(d7))))
    d8 = os.path.join(tmp, 'ent8')
    run_cli(['entities', case5, '-o', d8, '--kind', 'rect', '--whole', 'full',
             '--quiet'])
    check('--whole full 出「整体全属性图」',
          os.path.exists(os.path.join(d8, '00-整体全属性图.svg')),
          str(sorted(os.listdir(d8))))
    # 纯出图集（不带 --html、--whole 走 auto）时不该多出文件
    check('默认 auto：不出图册就不带整体图',
          not any(f.startswith('00-') for f in os.listdir(d4)),
          str(sorted(os.listdir(d4))))

    check('图册自包含（无外链脚本 / 样式）',
          not any(('src="http' in html, "src='http" in html, 'href="http' in html,
                   'src="//' in html)))
    for token, desc in (('id="q"', '筛选框'), ('zFit', '适应窗口'),
                        ('ArrowDown', '键盘翻页'), ('album-data', '内联数据'),
                        ('id="canvas"', '图册画布'), ("'whole'", '整体分组'),
                        ('ErfigureCore', '内联几何实现'), ('data-t="node"', '节点命中层'),
                        ('bUndo', '撤销'), ('cFollow', '画布跟随'),
                        ('bPng', '导出 PNG'), ('pngScale', 'PNG 倍率'),
                        ('bJson', '导出坐标')):
        check('图册含%s' % desc, token in html)

    # ---- v0.9.3：导出不能只在「脚本自动点 <a download>」这一条路上走 ----
    # 页面被嵌在预览面板 / iframe 里时，浏览器不认脚本发起的 download，那次点击会
    # 退化成「跳转到 blob: 链接」并被宿主丢给系统（Windows 弹「获取打开此 blob:
    # 链接的应用」）。所以必须有「嵌在框里 → 走保存面板」这条分支。
    check('图册含保存面板（嵌在预览面板里时的兜底）',
          ('id="save"' in html) and ('id="bSaveFile"' in html)
          and ('id="bSaveCopy"' in html))
    check('图册导出先判环境再决定自动下载还是弹面板',
          ('function framed()' in html) and ('canAutoDownload()' in html)
          and ('openSavePanel(' in html))

    # ---- v0.9.0：图册里的每一张都能拖 ----
    # 页面用内联的几何实现（webui/erfigure-core.js）+ 每项自己的 spec 把同一张图
    # 重画一遍 —— 拖动改的就是 spec 里的坐标。所以「core 用 spec 画出来的」必须与
    # 「磁盘上那份 svg」逐字节相同，否则初始画面、导出产物与命令行三者口径会漂。
    check('图册每一项都带几何数据（spec + view）',
          all(('spec' in it and 'view' in it) for it in items),
          str([it.get('file') for it in items if 'spec' not in it or 'view' not in it]))
    check('spec 里带节点与属性坐标（拖得动的前提）',
          all(('nodes' in it['spec'] and 'attrs' in it['spec'])
              for it in items if 'spec' in it))

    # 「core 用 spec 重画 == 磁盘 SVG」这条断言已上移到本组前面（与「payload 不再
    # 内嵌 svg 全文」一起），这里不再重复跑一遍 —— 26 张图各起一次 node 不便宜。


def t_js_parity(tmp):
    """浏览器里的几何（webui/erfigure-core.js）必须与 Python 引擎判定一致。

    这是「编辑器可以拖」这件事成立的前提：拖拽是浏览器算的，若两边判据不同，
    页面上看着合格、命令行一跑却报错，工具就废了。所以同一份规格要两边各跑一遍，
    四项自检与 SVG 输出都必须完全相同。
    """
    print('\n[9/10] 浏览器几何 ↔ Python 几何 一致性')
    node = find_node()
    if not node:
        print('  SKIP 未找到 node —— 跳过本组（编辑器仍可用，只是少了这层证明）')
        return

    import gen_er_detail as D

    def js_run(path, cmd, view):
        r = subprocess.run([node, JS_RUNNER, path, cmd, view],
                           capture_output=True, cwd=ROOT)
        if r.returncode != 0:
            return None, (r.stderr or b'').decode('utf-8', 'replace')[-220:]
        return r.stdout.decode('utf-8'), ''

    keys = ('rect_out', 'box_overlap', 'line_cross', 'line_thru')
    n_ok = 0
    for relp in JS_CASES:
        path = os.path.join(ROOT, relp)
        if not os.path.exists(path):
            continue
        name = '/'.join(relp.split('/')[-2:])
        for view in ('global', 'basic', 'full'):
            spec = D.load_spec(path)
            D.apply_view(spec, view)
            py_svg, py_chk = D.build(spec)

            js_chk_s, err = js_run(path, 'check', view)
            js_svg, err2 = js_run(path, 'svg', view)
            if js_chk_s is None or js_svg is None:
                check('%s %s：JS 侧可运行' % (name, view), False, err or err2)
                continue

            j = json.loads(js_chk_s)
            ok_chk = all(py_chk[k] == j[k] for k in keys)
            ok_attr = len(spec['attrs']) == j['n_attrs']
            ok_svg = js_svg == py_svg
            good = ok_chk and ok_attr and ok_svg
            n_ok += 1 if good else 0
            check('%s %-7s 自检 + SVG 与 Python 一致' % (name, view), good,
                  'py=%s js=%s attrs %d/%d svg %d/%d' % (
                      [py_chk[k] for k in keys], [j[k] for k in keys],
                      len(spec['attrs']), j['n_attrs'], len(py_svg), len(js_svg)))

    # 反向：故意重叠，两边都必须报出来 —— 证明 JS 自检不是恒真
    bad = {'W': 900, 'H': 600,
           'nodes': {'a': {'kind': 'rect', 'label': '甲', 'sub': 'a', 'cx': 300, 'cy': 300},
                     'b': {'kind': 'rect', 'label': '乙', 'sub': 'b', 'cx': 340, 'cy': 320}},
           'attrs': [], 'relations': []}
    bad_path = os.path.join(tmp, 'js-bad.json')
    with open(bad_path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(bad, f, ensure_ascii=False)
    js_chk_s, err = js_run(bad_path, 'check', 'full')
    ok_bad = js_chk_s is not None and json.loads(js_chk_s)['box_overlap'] > 0
    check('反向：故意重叠时 JS 自检报 box_overlap > 0', ok_bad, err)

    # web 子命令：产出必须是单文件、自包含（离线双击可用，页面里就该有几何实现）
    out = os.path.join(tmp, 'editor.html')
    rc, log = run_cli(['web', 'examples/case5-views/spec.json', '-o', out, '--quiet'])
    ok_rc = rc == 0 and os.path.exists(out)
    check('erfigure web 产出编辑器 HTML', ok_rc, log.strip()[-200:])
    if ok_rc:
        with open(out, encoding='utf-8') as f:
            html = f.read()
        check('编辑器是单文件（无外部 script / link 引用）',
              ('<script src=' not in html) and ('<link' not in html))
        check('几何实现已内联进页面', 'ErfigureCore' in html)
        check('规格数据已内联进页面', 'erfigure-payload' in html)
        check('页面里含四项自检字段',
              all(k in html for k in keys))
        # PNG 出口必须是纯浏览器端栅格化（canvas → toBlob），不能依赖任何外部库；
        # 真正的像素级验证在无头浏览器里做（见 webui/ 的说明），这里只静态把关。
        check('编辑器含 PNG 导出（canvas 栅格化 + 倍率选择）',
              ("getContext('2d')" in html) and ('toBlob' in html) and ('pngScale' in html))
        check('编辑器含 PNG 导出按钮', 'id="bPng"' in html)
        # 同图册：编辑器也会被嵌进预览面板，导出必须有保存面板这条兜底分支
        check('编辑器含保存面板（嵌在预览面板里时的兜底）',
              ('id="save"' in html) and ('id="bSaveFile"' in html)
              and ('function framed()' in html) and ('openSavePanel(' in html))


def t_cli(tmp):
    print('\n[10/10] CLI 可用性')
    rc, log = run_cli(['--version'])
    check('erfigure --version 可用', rc == 0 and 'erfigure' in log, log.strip())
    rc, log = run_cli(['--help'])
    for sub in ('gen', 'detail', 'views', 'scope', 'entities', 'web', 'from-ddl',
                'route', 'check'):
        check('帮助里列出子命令 %s' % sub, sub in log)
    rc, _ = run_cli(['check', os.path.join(ROOT, 'examples', 'case1-from-ddl', 'spec.json')])
    check('erfigure check 对合格图返回 0', rc == 0)


# --------------------------------------------------------------------- 主流程

def main(argv=None):
    ap = argparse.ArgumentParser(description='erfigure 回归测试')
    ap.add_argument('--write', action='store_true', help='重写 golden.json（确认改动有意时使用）')
    a = ap.parse_args(argv)

    with open(GOLDEN, encoding='utf-8') as f:
        golden = json.load(f)

    print('erfigure 回归测试  根目录: %s' % ROOT)
    with tempfile.TemporaryDirectory(prefix='erfigure_test_') as tmp:
        t_artifacts(golden, tmp)
        t_selfcheck(golden)
        t_ddl_importer(golden)
        t_router(golden)
        t_negative(tmp)
        t_attr_layout(golden, tmp)
        t_views(golden, tmp)
        t_entities(tmp)
        t_js_parity(tmp)
        t_cli(tmp)

    print('\n%s' % ('-' * 68))
    print('通过 %d 项，失败 %d 项' % (len(PASS), len(FAIL)))
    if FAIL:
        print('失败项：')
        for f in FAIL:
            print('  -', f)
    if a.write:
        return write_golden()
    return 1 if FAIL else 0


def write_golden():
    """把当前实际产物回写进 golden.json（仅在确认改动是有意的时候用）。"""
    with open(GOLDEN, encoding='utf-8') as f:
        golden = json.load(f)
    case1 = os.path.join(ROOT, 'examples', 'case1-from-ddl')
    case2 = os.path.join(ROOT, 'examples', 'case2-detail')
    case3 = os.path.join(ROOT, 'examples', 'case3-auto-attrs')
    case5 = os.path.join(ROOT, 'examples', 'case5-views')
    paths = [os.path.join(case1, 'spec.json'),
             os.path.join(case1, 'output', 'course-platform-er.svg'),
             os.path.join(case2, 'spec.json'),
             os.path.join(case2, 'output', 'enroll-detail-er.svg'),
             os.path.join(case3, 'spec.json'),
             os.path.join(case3, 'output', 'course-platform-detail-er.svg'),
             os.path.join(case5, 'spec.json'),
             os.path.join(case5, 'local-student.json'),
             os.path.join(case5, 'output', 'course-platform-global.svg'),
             os.path.join(case5, 'output', 'course-platform-basic.svg'),
             os.path.join(case5, 'output', 'course-platform-full.svg'),
             os.path.join(case5, 'output', 'course-platform-local-student.svg')]
    for p in paths:
        golden['artifacts'].setdefault(rel(p), {})['sha256'] = sha256(p)
    golden['self_checks'][rel(os.path.join(case1, 'spec.json'))] = load_spec_check(
        os.path.join(case1, 'spec.json'))
    golden['self_checks'][rel(os.path.join(case2, 'spec.json'))] = load_spec_check(
        os.path.join(case2, 'spec.json'), detail=True)
    for p in (os.path.join(case5, 'spec.json'), os.path.join(case5, 'local-student.json')):
        golden['self_checks'][rel(p)] = load_spec_check(p)
    import gen_er_detail as D
    s3 = D.load_spec(os.path.join(case3, 'spec.json'))
    placed, failed = D.layout_attrs(s3)
    golden['attr_layout']['placed'] = placed
    golden['attr_layout']['failed'] = failed
    golden['self_checks'][rel(os.path.join(case3, 'spec.json'))] = {
        k: v for k, v in D.build(s3)[1].items()
        if k in ('rect_out', 'box_overlap', 'line_cross', 'line_thru')}
    with open(GOLDEN, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(golden, f, ensure_ascii=False, indent=2)
        f.write('\n')
    print('\n已重写 %s' % rel(GOLDEN))
    return 0


if __name__ == '__main__':
    sys.exit(main())
