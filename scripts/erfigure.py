#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""erfigure —— E-R 图工具链的统一入口。

一条命令覆盖「建表脚本 / 规格 JSON → 矢量 E-R 图」的全过程：

    erfigure gen      spec.json -o fig.svg        总图（实体 + 联系 + 基数）
    erfigure detail   spec.json -o detail.svg     局部图（属性椭圆，主键带下划线）
    erfigure detail   spec.json --view basic      同一份规格换成「基本图」口径
    erfigure views    spec.json -d figs/          一份规格 → 三档视图各出一张
    erfigure web      spec.json -o editor.html    单文件拖拽微调编辑器（离线 HTML）
    erfigure from-ddl schema.sql -c cfg.json -o spec.json [--detail] [--views DIR]
    erfigure route    spec.json                   该走哪一档引擎（结论 + 证据）
    erfigure check    spec.json                   只跑四项自检，不落盘

三种视图档位（--view）—— 范围由规格决定，档位只决定属性画到多深：
    global  0 属性    全局（总）E-R 图
    basic   只剩主键   基本 E-R 图
    full    全部属性   局部（详）E-R 图   ← 默认

分工（这是本工具的架构前提，不是建议）：
  · 语义（哪些表是实体、联系动词、中文名、哪些外键是审计字段）→ 由 LLM 或人给。
  · 几何（坐标、避让、布局）与判定（自检、选档）→ 全部由脚本算。
  · LLM **不得覆盖**自检结论 —— 档位与合格判定是纯函数，见 route_engine.py。
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

__version__ = '0.5.0'


# ----------------------------------------------------------------- 子命令实现

def _leading_spec(argv):
    """把首个位置参数解释为「输入规格」。

    gen_er.py / gen_er_detail.py 的旧式位置参数是**输出路径**（为兼容老命令），
    而统一 CLI 里 `erfigure gen spec.json -o out.svg` 的直觉读法是「输入规格 +
    输出路径」。两种含义都合法，所以在这里显式翻译成 --spec，避免 argparse
    把 spec.json 吃成 out_pos（那样会静默画出内置示例图，是个很难发现的坑）。
    """
    argv = list(argv)
    if argv and not argv[0].startswith('-'):
        return ['--spec', argv[0]] + argv[1:]
    return argv


def cmd_gen(argv):
    """总图：实体矩形 + 联系菱形 + 基数标注。"""
    import gen_er
    return gen_er.main(_leading_spec(argv))


def cmd_detail(argv):
    """局部图：含属性椭圆（主键下划线）与联系自身属性。--view 可切档位。"""
    import gen_er_detail
    return gen_er_detail.main(_leading_spec(argv))


def cmd_views(argv):
    """一份规格 → 多档视图各出一张（总图 / 基本图 / 详图），共用同一套骨架坐标。

    加 --focus 可先切出「局部子图」再出图 —— 范围（多大）与档位（多深）两轴正交。
    """
    ap = argparse.ArgumentParser(prog='erfigure views',
                                 description='一份规格 → 多档属性视图（global/basic/full）')
    ap.add_argument('spec', help='规格 JSON（局部图格式：nodes + attrs + relations）')
    ap.add_argument('-d', '--outdir', required=True, help='输出目录')
    ap.add_argument('--stem', help='文件名主干（默认取规格文件名）')
    ap.add_argument('--views', default='global,basic,full',
                    help='要出哪几档，逗号分隔（默认 global,basic,full）')
    ap.add_argument('--focus', help='先切局部：以该实体为中心取子图')
    ap.add_argument('--depth', type=int, default=1,
                    help='取局部时往外扩几跳（实体到实体算一跳，默认 1）')
    a = ap.parse_args(argv)

    import gen_er_detail as D
    views = [v.strip() for v in a.views.split(',') if v.strip()]
    bad = [v for v in views if v not in D.VIEW_MODES]
    if bad:
        ap.error('未知档位 %s，可选 %s' % (','.join(bad), '/'.join(D.VIEW_MODES)))
    stem = a.stem or os.path.splitext(os.path.basename(a.spec))[0]
    if a.focus:
        stem += '-' + a.focus
    outdir = os.path.abspath(a.outdir)
    os.makedirs(outdir, exist_ok=True)
    rc = 0
    for v in views:
        spec = D.load_spec(a.spec)
        if a.focus:
            import scope
            spec = scope.extract(spec, a.focus, a.depth)
        D.apply_view(spec, v)
        _placed, _failed = D.layout_attrs(spec)
        svg, chk = D.build(spec)
        out = os.path.join(outdir, '%s-%s.svg' % (stem, v))
        with open(out, 'w', encoding='utf-8', newline='\n') as f:
            f.write(svg)
        hard = any(chk[k] for k in ('rect_out', 'box_overlap', 'line_cross', 'line_thru'))
        rc = rc or (1 if hard else 0)
        print('%-32s view=%-6s attrs=%2d size=%dx%d  rect_out=%d  box_overlap=%d  '
              'line_cross=%d  line_thru=%d'
              % (os.path.basename(out), v, len(spec['attrs']), spec['W'], spec['H'],
                 chk['rect_out'], chk['box_overlap'], chk['line_cross'], chk['line_thru']))
    return rc


def cmd_scope(argv):
    """以某个实体为中心切出局部子图（大 schema 拆图那一档的机械化实现）。"""
    import scope
    return scope.main(argv)


def cmd_web(argv):
    """规格 → 单文件拖拽编辑器（离线 HTML，双击即用，无服务端）。

    引擎先把坐标全部算好（坐标留空的属性在这里补齐），再把结果注入一份自包含的
    HTML：浏览器里用**同一套几何与四项自检**做实时渲染，因此拖动是零延迟的。

    编辑器里改完有三条出路：
      · 导出 SVG —— 渲染规则与命令行一致，可直接插 Word；
      · 导出 PNG —— 浏览器端栅格化（零依赖、离线、不联网），白底，倍率 1×~4×；
      · 导出坐标 JSON —— 回灌 `erfigure detail` 重跑，得到与命令行逐字节一致的产物。
    正式交付建议走后一条：命令行才是唯一渲染源。
    """
    ap = argparse.ArgumentParser(prog='erfigure web',
                                 description='规格 → 单文件拖拽微调编辑器（离线 HTML）')
    ap.add_argument('spec', help='规格 JSON（nodes / attrs / relations 格式）')
    ap.add_argument('-o', '--out', required=True, help='输出的 .html')
    ap.add_argument('--view', choices=('global', 'basic', 'full'), default='full',
                    help='打开时的默认档位（默认 full）')
    ap.add_argument('--title', help='页面标题（默认取规格文件名）')
    ap.add_argument('--stem', help='导出文件名主干（默认取 --title，否则规格文件名）')
    ap.add_argument('--quiet', action='store_true', help='只输出路径')
    a = ap.parse_args(argv)

    import gen_er_detail as D
    spec = D.load_spec(a.spec)
    placed, failed = D.layout_attrs(spec)      # 编辑器需要完整坐标，留空的在这里补齐

    n_ent = sum(1 for n in spec['nodes'].values() if n['kind'] == 'rect')
    n_rel = len(spec['relations'])

    here = os.path.dirname(os.path.abspath(__file__))
    ui_dir = os.path.normpath(os.path.join(here, '..', 'webui'))
    tpl_path = os.path.join(ui_dir, 'editor.template.html')
    core_path = os.path.join(ui_dir, 'erfigure-core.js')
    for p in (tpl_path, core_path):
        if not os.path.exists(p):
            sys.stderr.write('找不到编辑器资源：%s\n' % p)
            return 2
    with open(tpl_path, encoding='utf-8') as f:
        tpl = f.read()
    with open(core_path, encoding='utf-8') as f:
        core = f.read()

    # 导出文件名主干：--stem > --title > 规格文件名。
    # 光靠规格文件名会得到 `spec.svg` / `spec.png` 这种交付时说不清是什么的名字。
    stem = a.stem or a.title or os.path.splitext(os.path.basename(a.spec))[0]

    payload = {
        'W': spec['W'], 'H': spec['H'],
        'nodes': spec['nodes'],
        'attrs': [list(x) for x in spec['attrs']],
        'relations': [list(r) for r in spec['relations']],
        'view': a.view,
        'stem': stem,
    }
    # 内联 JSON 里的 `</` 必须打断，否则会提前闭合 <script>
    blob = json.dumps(payload, ensure_ascii=False).replace('</', '<\\/')

    def esc_html(s):
        return (s.replace('&', '&amp;').replace('<', '&lt;')
                 .replace('>', '&gt;').replace('"', '&quot;'))

    title = esc_html(a.title or ('E-R 图拖拽编辑器 — %s' % stem))
    sub = esc_html('%d 实体 · %d 联系 · %d 属性' % (n_ent, n_rel, len(spec['attrs'])))

    html = (tpl.replace('/*__ERFIGURE_CORE__*/', core)
               .replace('__ERFIGURE_PAYLOAD__', blob)
               .replace('__ERFIGURE_TITLE__', title)
               .replace('__ERFIGURE_SUB__', sub))

    out = os.path.abspath(a.out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        f.write(html)

    if not a.quiet:
        print('entities=%d  relations=%d  attrs=%d  view=%s%s'
              % (n_ent, n_rel, len(spec['attrs']), a.view,
                 ('  [自动补位: %d 个属性]' % placed) if placed else ''))
        if failed:
            print('  注意：%d 个属性自动排位失败，编辑器里会显示为违规，请手工拖动' % failed)
    print('%s  %d KB  → 双击打开即可拖拽微调' % (out, os.path.getsize(out) // 1024))
    return 0


def cmd_from_ddl(argv):
    """建表脚本 → 规格 JSON（可选顺带出一张图）。"""
    ap = argparse.ArgumentParser(prog='erfigure from-ddl',
                                 description='MySQL 建表脚本 → E-R 规格（+ 可选出图）')
    ap.add_argument('sql', help='建表脚本（.sql）')
    ap.add_argument('-c', '--config', help='语义覆盖文件（.json：中文名 / 联系动词 / join 表 / 排除外键）')
    ap.add_argument('-o', '--out', required=True, help='输出的 spec.json')
    ap.add_argument('--detail', action='store_true',
                    help='写出「局部图规格」（列作属性椭圆），供 --view 出多档视图')
    ap.add_argument('--views', metavar='DIR',
                    help='直接出多档 SVG 到该目录（等价于 --detail 后再跑 erfigure views）')
    ap.add_argument('--svg', help='顺带输出一张 SVG（等价于再跑一次 erfigure gen / detail）')
    ap.add_argument('--gap', help='分层布局的列距,行距')
    ap.add_argument('--margin', type=float, help='画布边距')
    ap.add_argument('--no-route', action='store_true', help='不跑路由器，直接用直排坐标')
    ap.add_argument('--quiet', action='store_true', help='只输出路径')
    a = ap.parse_args(argv)

    import ddl_to_spec
    ddl_argv = [a.sql, '-o', a.out]
    if a.config:
        ddl_argv += ['-c', a.config]
    if a.gap:
        ddl_argv += ['--gap', a.gap]
    if a.margin is not None:
        ddl_argv += ['--margin', str(a.margin)]
    if a.no_route:
        ddl_argv.append('--no-route')
    if a.detail or a.views:
        ddl_argv.append('--detail')
    if a.quiet or a.svg or a.views:
        ddl_argv.append('--quiet')
    rc = ddl_to_spec.main(ddl_argv)
    if rc != 0:
        return rc
    if a.views:
        return cmd_views([a.out, '-d', a.views])
    if a.svg:
        return cmd_detail(['--spec', a.out, '-o', a.svg]) if a.detail \
            else cmd_gen(['--spec', a.out, '-o', a.svg])
    return 0


def cmd_route(argv):
    """问：这份规格该走哪一档引擎？为什么？证据是什么？"""
    import route_engine
    return route_engine.main(argv)


def cmd_check(argv):
    """只跑四项自检，不写任何文件 —— 适合放进 CI / 交付前把关。"""
    ap = argparse.ArgumentParser(prog='erfigure check',
                                 description='只跑四项几何自检，不落盘')
    ap.add_argument('spec', help='规格 JSON')
    ap.add_argument('--detail', action='store_true', help='按「局部图」规格解析（含属性椭圆）')
    ap.add_argument('--view', choices=('global', 'basic', 'full'),
                    help='按档位裁剪属性（配合 --detail）：global=0属性 / basic=仅主键 / full=全部')
    a = ap.parse_args(argv)

    if a.detail:
        import gen_er_detail
        spec = gen_er_detail.load_spec(a.spec)
        gen_er_detail.apply_view(spec, a.view or 'full')
        _svg, chk = gen_er_detail.build(spec)
        shape = 'view=%s attrs=%d' % (a.view or 'full', len(spec['attrs']))
        W, H = spec['W'], spec['H']
    else:
        import gen_er
        gen_er.load_spec(a.spec)
        _svg, chk = gen_er.build()
        shape = 'entities=%d relations=%d' % (len(gen_er.ENTITIES), len(gen_er.RELATIONS))
        W, H = gen_er.W, gen_er.H

    print('%s  size=%dx%d  rect_out=%d  box_overlap=%d  line_cross=%d  line_thru=%d'
          % (shape, W, H, chk['rect_out'],
             chk['box_overlap'], chk['line_cross'], chk['line_thru']))
    for k, tag in (('_overlap_list', 'OVERLAP'), ('_cross_list', 'CROSS'), ('_thru_list', 'THRU')):
        for item in chk[k]:
            print('   %s: %s' % (tag, item))
    bad = any(chk[k] for k in ('rect_out', 'box_overlap', 'line_cross', 'line_thru'))
    print('self-check %s' % ('不通过' if bad else 'OK'))
    return 0 if not bad else 1


# ----------------------------------------------------------------- 入口

COMMANDS = {
    'gen': (cmd_gen, '规格 → 总图 SVG'),
    'detail': (cmd_detail, '规格 → 局部图 SVG（属性椭圆；--view 切档位）'),
    'views': (cmd_views, '一份规格 → 多档视图（global/basic/full；--focus 取局部）'),
    'scope': (cmd_scope, '以某实体为中心切出局部子图'),
    'web': (cmd_web, '规格 → 单文件拖拽微调编辑器（离线 HTML）'),
    'from-ddl': (cmd_from_ddl, '建表脚本 → 规格 JSON（+ 可选出图 / 多档视图）'),
    'route': (cmd_route, '规格 → 该走哪一档引擎'),
    'check': (cmd_check, '只跑四项自检，不落盘'),
}


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)

    ap = argparse.ArgumentParser(
        prog='erfigure',
        description='E-R 图工具链统一入口（陈氏记号法；内容交给 LLM，几何与判定交给脚本）',
        epilog='子命令：' + ' ｜ '.join('%s = %s' % (k, v[1]) for k, v in COMMANDS.items()))
    ap.add_argument('-V', '--version', action='version', version='erfigure ' + __version__)
    ap.add_argument('command', nargs='?', choices=sorted(COMMANDS), help='子命令')
    ap.add_argument('args', nargs=argparse.REMAINDER, help='子命令参数（--help 查看）')
    a = ap.parse_args(argv)

    if not a.command:
        ap.print_help()
        return 0
    return COMMANDS[a.command][0](a.args)


if __name__ == '__main__':
    sys.exit(main())
