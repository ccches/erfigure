/* =====================================================================
   js-core-runner —— 把 webui/erfigure-core.js 跑到命令行上，供交叉验证用。

   用途：tests/run_tests.py 会用同一份规格分别跑 Python 的 build() 与本模块，
   比对四项自检与 SVG 输出。两边任何一处漂了，测试就会红。

   用法：
     node tests/js-core-runner.js <spec.json> check  [view]   # 四项自检 + 画布
     node tests/js-core-runner.js <spec.json> svg    [view]   # 完整 SVG 到 stdout
     node tests/js-core-runner.js <spec.json> layout [view]   # 自动排位后的坐标
   ===================================================================== */
'use strict';

var fs = require('fs');
var path = require('path');
var C = require(path.join(__dirname, '..', 'webui', 'erfigure-core.js'));

var args = process.argv.slice(2);
var specPath = args[0], cmd = args[1] || 'check', view = args[2] || 'full';

if (!specPath) {
  console.error('用法: node tests/js-core-runner.js <spec.json> check|svg|layout [view]');
  process.exit(2);
}

var raw = JSON.parse(fs.readFileSync(specPath, 'utf8'));
var state = {
  nodes: JSON.parse(JSON.stringify(raw.nodes)),
  attrs: raw.attrs.map(function (a) { return a.slice(); }),
  relations: raw.relations.map(function (r) { return r.slice(); })
};
var W = raw.W, H = raw.H;

if (cmd === 'check') {
  var m = C.computeModel(state, view, { W: W, H: H, follow: false });
  process.stdout.write(JSON.stringify({
    rect_out: m.chk.rect_out,
    box_overlap: m.chk.box_overlap,
    line_cross: m.chk.line_cross,
    line_thru: m.chk.line_thru,
    n_attrs: m.attrs.length,
    W: m.W, H: m.H
  }));
} else if (cmd === 'svg') {
  var m2 = C.computeModel(state, view, { W: W, H: H, follow: false });
  process.stdout.write(C.buildSvgDoc(m2, m2.W, m2.H));   // 用实际画布，不是入参
} else if (cmd === 'layout') {
  // ensureCoords 与 Python 的 build() 兜底同义：有留空坐标就排位 + 居中 + 重定画布
  var sz = C.ensureCoords(state, view);
  process.stdout.write(JSON.stringify({
    canvas: sz || [W, H],
    attrs: state.attrs.map(function (a) {
      return [a[0], a[1], Math.round(a[2] * 1e6) / 1e6, Math.round(a[3] * 1e6) / 1e6, !!a[4]];
    }),
    nodes: Object.keys(state.nodes).map(function (k) {
      return [k, Math.round(state.nodes[k].cx * 1e6) / 1e6, Math.round(state.nodes[k].cy * 1e6) / 1e6];
    })
  }));
} else {
  console.error('未知命令 ' + cmd);
  process.exit(2);
}
