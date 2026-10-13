#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""erfigure —— E-R 图工具链的统一入口。

一条命令覆盖「建表脚本 / 规格 JSON → 矢量 E-R 图」的全过程：

    erfigure gen      spec.json -o fig.svg        总图（实体 + 联系 + 基数）
    erfigure detail   spec.json -o detail.svg     局部图（属性椭圆，主键带下划线）
    erfigure from-ddl schema.sql -c cfg.json -o spec.json [--svg fig.svg]
    erfigure route    spec.json                   该走哪一档引擎（结论 + 证据）
    erfigure check    spec.json                   只跑四项自检，不落盘

分工（这是本工具的架构前提，不是建议）：
  · 语义（哪些表是实体、联系动词、中文名、哪些外键是审计字段）→ 由 LLM 或人给。
  · 几何（坐标、避让、布局）与判定（自检、选档）→ 全部由脚本算。
  · LLM **不得覆盖**自检结论 —— 档位与合格判定是纯函数，见 route_engine.py。
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

__version__ = '0.1.0'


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
    """局部图：含属性椭圆（主键下划线）与联系自身属性。"""
    import gen_er_detail
    return gen_er_detail.main(_leading_spec(argv))


def cmd_from_ddl(argv):
    """建表脚本 → 规格 JSON（可选顺带出一张图）。"""
    ap = argparse.ArgumentParser(prog='erfigure from-ddl',
                                 description='MySQL 建表脚本 → E-R 规格（+ 可选出图）')
    ap.add_argument('sql', help='建表脚本（.sql）')
    ap.add_argument('-c', '--config', help='语义覆盖文件（.json：中文名 / 联系动词 / join 表 / 排除外键）')
    ap.add_argument('-o', '--out', required=True, help='输出的 spec.json')
    ap.add_argument('--svg', help='顺带输出一张 SVG（等价于再跑一次 erfigure gen）')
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
    if a.quiet or a.svg:
        ddl_argv.append('--quiet')
    rc = ddl_to_spec.main(ddl_argv)
    if rc != 0:
        return rc
    if a.svg:
        return cmd_gen(['--spec', a.out, '-o', a.svg])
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
    a = ap.parse_args(argv)

    if a.detail:
        import gen_er_detail
        spec = gen_er_detail.load_spec(a.spec)
        _svg, chk = gen_er_detail.build(spec)
        shape = 'attrs=%d' % len(spec['attrs'])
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
    'detail': (cmd_detail, '规格 → 局部图 SVG（属性椭圆）'),
    'from-ddl': (cmd_from_ddl, '建表脚本 → 规格 JSON（+ 可选出图）'),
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
