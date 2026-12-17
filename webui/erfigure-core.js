/* =====================================================================
   erfigure-core —— E-R 图的几何与四项自检（浏览器 / Node 双用）
   ---------------------------------------------------------------------
   本文件是 scripts/gen_er_detail.py 里几何部分的 **逐行对照实现**：
     rect_edge / diamond_edge / ellipse_edge / card_pos / seg_cross /
     shrink / poly_cross / rect_box / diamond_box / ellipse_box / aabb
     以及 build() 的线-框装配顺序与四项自检判据。

   为什么要有这份 JS：拖拽是连续高频事件，判定必须在浏览器里实时做，
   否则每次移动都要往返 Python。代价是几何有了两份实现 —— 所以：

     ⚠ 改这里必须同步改 gen_er_detail.py，反之亦然。
       tests/run_tests.py 里有交叉验证：同一份坐标下，本模块的四项自检
       结论必须与 Python 的 build() 完全一致。任何一边漂了，测试就会红。

   纯函数、不碰 DOM（画布尺寸等一律由调用方传入），因此可以在 Node 里
   直接 require 来做验证。
   ===================================================================== */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.ErfigureCore = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  // ---------------------------------------------------------- 几何常量
  var EW = 150, EH = 54;      // 实体矩形
  var DW = 140, DH = 60;      // 联系菱形
  var AW = 120, AH = 40;      // 属性椭圆（宽度下限；实际宽度见 attrW）
  var SW = 1.2;               // 线宽
  var FONT = 'SimSun, 宋体, serif';
  var ATTR_PHASES = 24;       // 自动排位的相位采样数
  var MARGIN = 24;            // 画布留白（与 layout_attrs 的 margin 同值）
  var ATTR_FS = 15;           // 属性文字字号（与渲染里 font-size="15" 同源）
  var ATTR_PAD = 24;          // 文字两侧留白

  function f1(n) { return (+n).toFixed(1); }

  // 与 gen_er_detail.py 的 text_w / attr_w 逐行对照 —— 改一处必须改两处，
  // 回归第 9 组（浏览器几何 ↔ Python 几何一致性）会抓出不一致。
  function textW(s) {
    var w = 0;
    String(s).split('').forEach(function (ch) {
      var c = ch.charCodeAt(0);
      // CJK / 全角按 1.0em，其余按 0.55em（与 Python 的 east_asian_width 同口径）
      var wide = (c >= 0x1100 && c <= 0x115F) || (c >= 0x2E80 && c <= 0xA4CF) ||
                 (c >= 0xAC00 && c <= 0xD7A3) || (c >= 0xF900 && c <= 0xFAFF) ||
                 (c >= 0xFE30 && c <= 0xFE6F) || (c >= 0xFF00 && c <= 0xFF60) ||
                 (c >= 0xFFE0 && c <= 0xFFE6);
      w += ATTR_FS * (wide ? 1.0 : 0.55);
    });
    return w;
  }

  function attrW(name) {
    return Math.max(AW, Math.ceil(textW(name) + ATTR_PAD));
  }

  function esc(s) {
    return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  }

  // ---------------------------------------------------------- 几何工具
  function rectEdge(cx, cy, w, h, tx, ty) {
    var dx = tx - cx, dy = ty - cy;
    if (Math.abs(dx) < 1e-9 && Math.abs(dy) < 1e-9) return [cx, cy];
    var sx = Math.abs(dx) > 1e-9 ? (w / 2) / Math.abs(dx) : Infinity;
    var sy = Math.abs(dy) > 1e-9 ? (h / 2) / Math.abs(dy) : Infinity;
    var s = Math.min(sx, sy);
    return [cx + dx * s, cy + dy * s];
  }

  function diamondEdge(cx, cy, w, h, tx, ty) {
    var dx = tx - cx, dy = ty - cy;
    if (Math.abs(dx) < 1e-9 && Math.abs(dy) < 1e-9) return [cx, cy];
    var s = 1 / (Math.abs(dx) / (w / 2) + Math.abs(dy) / (h / 2));
    return [cx + dx * s, cy + dy * s];
  }

  function ellipseEdge(cx, cy, w, h, tx, ty) {
    var dx = tx - cx, dy = ty - cy;
    if (Math.abs(dx) < 1e-9 && Math.abs(dy) < 1e-9) return [cx, cy];
    var s = 1 / Math.sqrt(Math.pow(dx / (w / 2), 2) + Math.pow(dy / (h / 2), 2));
    return [cx + dx * s, cy + dy * s];
  }

  function cardPos(p0, p1, near, off) {
    near = near === undefined ? 30 : near;
    off = off === undefined ? 15 : off;
    var dx = p1[0] - p0[0], dy = p1[1] - p0[1];
    var L = Math.sqrt(dx * dx + dy * dy) || 1;
    var t = Math.min(0.46, near / L);
    return [p0[0] + dx * t + dy / L * off, p0[1] + dy * t - dx / L * off];
  }

  function segCross(p1, p2, p3, p4, eps) {
    eps = eps === undefined ? 1e-6 : eps;
    function ori(a, b, c) {
      var v = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
      return Math.abs(v) < eps ? 0 : (v > 0 ? 1 : -1);
    }
    return ori(p1, p2, p3) !== ori(p1, p2, p4) && ori(p3, p4, p1) !== ori(p3, p4, p2);
  }

  function shrink(p, q, d) {
    d = d === undefined ? 2 : d;
    var dx = q[0] - p[0], dy = q[1] - p[1];
    var L = Math.sqrt(dx * dx + dy * dy) || 1;
    if (L <= 2 * d) return [p, q];
    return [[p[0] + dx / L * d, p[1] + dy / L * d],
            [q[0] - dx / L * d, q[1] - dy / L * d]];
  }

  function polyCross(p1, p2, poly) {
    var n = poly.length;
    for (var i = 0; i < n; i++) {
      if (segCross(p1, p2, poly[i], poly[(i + 1) % n])) return true;
    }
    return false;
  }

  function rectBox(cx, cy, w, h) {
    return [[cx - w / 2, cy - h / 2], [cx + w / 2, cy - h / 2],
            [cx + w / 2, cy + h / 2], [cx - w / 2, cy + h / 2]];
  }

  function diamondBox(cx, cy, w, h) {
    return [[cx, cy - h / 2], [cx + w / 2, cy], [cx, cy + h / 2], [cx - w / 2, cy]];
  }

  function ellipseBox(cx, cy, w, h, n) {
    n = n || 12;
    var out = [];
    for (var i = 0; i < n; i++) {
      var t = 2 * Math.PI * i / n;
      out.push([cx + w / 2 * Math.cos(t), cy + h / 2 * Math.sin(t)]);
    }
    return out;
  }

  function aabb(poly) {
    var xs = [], ys = [];
    for (var i = 0; i < poly.length; i++) { xs.push(poly[i][0]); ys.push(poly[i][1]); }
    return [Math.min.apply(null, xs), Math.min.apply(null, ys),
            Math.max.apply(null, xs), Math.max.apply(null, ys)];
  }

  // 与 build() 里 overlap 的判据同源（AABB 相交）
  function hit(a, b) {
    var A = aabb(a), B = aabb(b);
    return A[0] < B[2] && B[0] < A[2] && A[1] < B[3] && B[1] < A[3];
  }

  function edgePoint(node, tx, ty) {
    return node.kind === 'rect'
      ? rectEdge(node.cx, node.cy, EW, EH, tx, ty)
      : diamondEdge(node.cx, node.cy, DW, DH, tx, ty);
  }

  function nodeBox(node) {
    return node.kind === 'rect'
      ? rectBox(node.cx, node.cy, EW, EH)
      : diamondBox(node.cx, node.cy, DW, DH);
  }

  /* 属性框的键：必须带宿主 —— 不同实体下可以有同名属性（学生.姓名 / 教师.姓名），
     只按属性名当键会让两者的违规标记串到一起。 */
  function attrKey(owner, name) { return 'attr:' + owner + '\u0000' + name; }

  // ---------------------------------------------------------- 属性归一化
  /* 与 norm_attr 同义，把两种写法统一成 5 元组 [owner, name, cx, cy, key]：
       [owner, name, key]              坐标留空，交给自动布局
       [owner, name, cx, cy, key]      坐标给定（cx/cy 为 null 同样交给自动布局）
     原地扩充数组 —— 保持元素引用不变，否则编辑器里按引用改坐标会失效。 */
  function normalize(state) {
    for (var i = 0; i < state.attrs.length; i++) {
      var a = state.attrs[i];
      if (a.length === 3) {
        var key = !!a[2];
        a[2] = null; a[3] = null; a[4] = key;      // 原地扩展到 5 位
      } else if (a.length < 5) {
        throw new Error('属性项只能是 3 元素或 5 元素，收到 ' + JSON.stringify(a));
      } else {
        a[4] = !!a[4];
      }
    }
    return state;
  }

  // ---------------------------------------------------------- 视图档位
  // 与 apply_view 同义：global 0 属性 / basic 只留主键 / full 全部
  function activeAttrs(state, view) {
    if (view === 'global') return [];
    if (view === 'basic') return state.attrs.filter(function (a) { return !!a[4]; });
    return state.attrs;
  }

  /* 与 build() 的兜底一致：坐标留空的属性先自动排位，免得调用方直接拿 null
     进几何计算。编辑器注入的规格已经补过位，这里是给「直接拿规格跑」的场景兜底。

     排位后按实际内容整体居中并重定画布 —— 对应 layout_attrs 末尾那段，也是
     Python 侧唯一会移动节点的地方。返回 [W, H]，未触发排位则返回 null。 */
  function ensureCoords(state, view) {
    normalize(state);
    var vis = activeAttrs(state, view);
    var need = false;
    for (var i = 0; i < vis.length; i++) {
      if (vis[i][2] === null || vis[i][2] === undefined ||
          vis[i][3] === null || vis[i][3] === undefined) { need = true; break; }
    }
    if (!need) return null;
    layoutAttrs(state, view, null);
    return recenter(state, view);
  }

  /* 把全部节点与属性整体平移到 (MARGIN, MARGIN)，并按包围盒重定画布。
     对应 layout_attrs 末尾：平移的是**全部**节点与属性，而包围盒只看可见的。 */
  function recenter(state, view) {
    var b = contentBBox(state, view);
    var dx = MARGIN - b[0], dy = MARGIN - b[1];
    Object.keys(state.nodes).forEach(function (nid) {
      state.nodes[nid].cx += dx; state.nodes[nid].cy += dy;
    });
    state.attrs.forEach(function (a) { a[2] += dx; a[3] += dy; });
    return [Math.round(b[2] - b[0] + 2 * MARGIN), Math.round(b[3] - b[1] + 2 * MARGIN)];
  }

  // ---------------------------------------------------------- 画布尺寸
  function contentBBox(state, view) {
    normalize(state);
    var polys = [];
    Object.keys(state.nodes).forEach(function (nid) { polys.push(nodeBox(state.nodes[nid])); });
    activeAttrs(state, view).forEach(function (a) { polys.push(ellipseBox(a[2], a[3], attrW(a[1]), AH)); });
    var xs = [], ys = [];
    polys.forEach(function (p) { var b = aabb(p); xs.push(b[0], b[2]); ys.push(b[1], b[3]); });
    return [Math.min.apply(null, xs), Math.min.apply(null, ys),
            Math.max.apply(null, xs), Math.max.apply(null, ys)];
  }

  function canvasSize(state, view, follow, fixedW, fixedH) {
    if (!follow) return [fixedW, fixedH];
    var b = contentBBox(state, view);
    return [Math.max(1, Math.round(b[2] - b[0] + 2 * MARGIN)),
            Math.max(1, Math.round(b[3] - b[1] + 2 * MARGIN))];
  }

  // ---------------------------------------------------------- 装配 + 自检
  /* 对应 gen_er_detail.build() 的 1) 2) 3) 与自检段。
     opt = {W, H, follow} —— 所有外部依赖都显式传入，本函数不碰 DOM。   */
  function computeModel(state, view, opt) {
    opt = opt || {};
    // 坐标留空的先补位（与 build() 的兜底一致）；补位会连带重定画布
    var auto = ensureCoords(state, view);
    var W = auto ? auto[0] : opt.W;
    var H = auto ? auto[1] : opt.H;
    var follow = !!opt.follow;
    var nodes = state.nodes, relations = state.relations;
    var attrs = activeAttrs(state, view);
    var lines = [], labels = [], boxes = [];

    // 1) 联系主干线（A 端：实体边 → 菱形边；B 端：菱形边 → 实体边）
    relations.forEach(function (r) {
      var rid = r[0], aid = r[1], bid = r[2], ca = r[3], cb = r[4];
      var d = nodes[rid], e1 = nodes[aid], e2 = nodes[bid];
      var epA = rectEdge(e1.cx, e1.cy, EW, EH, d.cx, d.cy);
      var dpA = diamondEdge(d.cx, d.cy, DW, DH, e1.cx, e1.cy);
      lines.push({ p: epA, q: dpA, owner: rid, kind: 'trunk' });
      labels.push({ t: ca, xy: cardPos(epA, dpA) });
      var epB = rectEdge(e2.cx, e2.cy, EW, EH, d.cx, d.cy);
      var dpB = diamondEdge(d.cx, d.cy, DW, DH, e2.cx, e2.cy);
      lines.push({ p: dpB, q: epB, owner: rid, kind: 'trunk' });
      labels.push({ t: cb, xy: cardPos(epB, dpB) });
    });

    // 2) 属性挂线
    attrs.forEach(function (a) {
      var owner = a[0], cx = a[2], cy = a[3];
      var o = nodes[owner];
      var op = edgePoint(o, cx, cy);
      var ap = ellipseEdge(cx, cy, attrW(a[1]), AH, o.cx, o.cy);
      lines.push({ p: op, q: ap, owner: owner, kind: 'attr' });
    });

    // 3) 框集合
    Object.keys(nodes).forEach(function (nid) {
      boxes.push({ id: nid, kind: 'node', poly: nodeBox(nodes[nid]) });
    });
    attrs.forEach(function (a) {
      boxes.push({
        // 键必须带宿主：不同实体下可以有同名属性（学生.姓名 / 教师.姓名），
        // 只按属性名当键会让两者的违规标记串到一起
        id: attrKey(a[0], a[1]), kind: 'attr', owner: a[0], name: a[1],
        poly: ellipseBox(a[2], a[3], attrW(a[1]), AH)
      });
    });

    // ---------------- 自检 ----------------
    // 违规标记记在独立的 badIds 里，不写回节点/属性对象（否则导出 JSON 会带脏字段）
    var outBad = [], ovl = [], crs = [], thr = [], badIds = {};

    boxes.forEach(function (b) {
      // 画布跟随时画布恒包住内容，越界项无意义（导出另有归一化）→ 判 0
      b.out = !follow && b.poly.some(function (p) {
        return p[0] < 0 || p[1] < 0 || p[0] > W || p[1] > H;
      });
      if (b.out) { outBad.push(b.id); badIds[b.id] = true; }
    });

    for (var i = 0; i < boxes.length; i++) {
      for (var j = i + 1; j < boxes.length; j++) {
        if (hit(boxes[i].poly, boxes[j].poly)) {
          ovl.push([boxes[i].id, boxes[j].id]);
          badIds[boxes[i].id] = true; badIds[boxes[j].id] = true;
        }
      }
    }

    for (i = 0; i < lines.length; i++) {
      for (j = i + 1; j < lines.length; j++) {
        var p1 = lines[i].p, p2 = lines[i].q, p3 = lines[j].p, p4 = lines[j].q;
        var near = Math.min(
          Math.pow(p1[0] - p3[0], 2) + Math.pow(p1[1] - p3[1], 2),
          Math.pow(p1[0] - p4[0], 2) + Math.pow(p1[1] - p4[1], 2),
          Math.pow(p2[0] - p3[0], 2) + Math.pow(p2[1] - p3[1], 2),
          Math.pow(p2[0] - p4[0], 2) + Math.pow(p2[1] - p4[1], 2));
        if (near < 0.25) continue;                       // 共享端点不算交叉
        if (segCross(p1, p2, p3, p4)) {
          crs.push([lines[i].owner, lines[j].owner]);
          lines[i].cross = true; lines[j].cross = true;
        }
      }
    }

    lines.forEach(function (L) {
      var st = shrink(L.p, L.q, 2);
      for (var k = 0; k < boxes.length; k++) {
        var b = boxes[k];
        if (b.id === L.owner) continue;
        if (polyCross(st[0], st[1], b.poly)) { thr.push([L.owner, b.id]); L.thru = true; }
      }
    });

    return {
      nodes: nodes, attrs: attrs, relations: relations,
      lines: lines, labels: labels, boxes: boxes, badIds: badIds,
      W: W, H: H,                    // 实际使用的画布（可能因兜底排位被重定）
      chk: {
        rect_out: outBad.length, box_overlap: ovl.length,
        line_cross: crs.length, line_thru: thr.length,
        _overlap: ovl, _cross: crs, _thru: thr, _out: outBad
      }
    };
  }

  // ---------------------------------------------------------- SVG 渲染
  /* 与 build() 的输出拼接逐行对齐；hl=true 时给违规图元上色（导出传 false）。 */
  function renderInner(m, opt) {
    opt = opt || {};
    var hl = !!opt.hl;
    var L = [];

    // 固定画布模式下画出边界，让「越界」这件事看得见
    if (hl && opt.showCanvasFrame) {
      L.push('<rect x="0" y="0" width="' + opt.W + '" height="' + opt.H + '" fill="none" ' +
             'stroke="#94a3b8" stroke-width="1" stroke-dasharray="6 4"/>');
    }

    m.lines.forEach(function (ln) {
      var col = '#000000', w = SW;
      if (hl && ln.thru) { col = '#dc2626'; w = 2.2; }
      else if (hl && ln.cross) { col = '#ea580c'; w = 2.0; }
      L.push('<line x1="' + f1(ln.p[0]) + '" y1="' + f1(ln.p[1]) + '" x2="' + f1(ln.q[0]) +
             '" y2="' + f1(ln.q[1]) + '" stroke="' + col + '" stroke-width="' + f1(w) + '"/>');
    });

    Object.keys(m.nodes).forEach(function (nid) {
      var n = m.nodes[nid];
      if (n.kind !== 'diamond') return;
      var pts = diamondBox(n.cx, n.cy, DW, DH);
      var col = (hl && m.badIds[nid]) ? '#dc2626' : '#000000';
      L.push('<polygon points="' + pts.map(function (p) { return f1(p[0]) + ',' + f1(p[1]); }).join(' ') +
             '" fill="none" stroke="' + col + '" stroke-width="' + f1(SW) + '"/>');
    });

    Object.keys(m.nodes).forEach(function (nid) {
      var n = m.nodes[nid];
      if (n.kind !== 'rect') return;
      var col = (hl && m.badIds[nid]) ? '#dc2626' : '#000000';
      L.push('<rect x="' + f1(n.cx - EW / 2) + '" y="' + f1(n.cy - EH / 2) + '" width="' + EW +
             '" height="' + EH + '" fill="none" stroke="' + col + '" stroke-width="' + f1(SW) + '"/>');
    });

    m.attrs.forEach(function (a) {
      var col = (hl && m.badIds[attrKey(a[0], a[1])]) ? '#dc2626' : '#000000';
      L.push('<ellipse cx="' + f1(a[2]) + '" cy="' + f1(a[3]) + '" rx="' + f1(attrW(a[1]) / 2) +
             '" ry="' + f1(AH / 2) + '" fill="none" stroke="' + col +
             '" stroke-width="' + f1(SW) + '"/>');
    });

    var F = 'font-family="' + FONT + '" text-anchor="middle"';
    Object.keys(m.nodes).forEach(function (nid) {
      var n = m.nodes[nid];
      if (n.kind !== 'rect') return;
      L.push('<text x="' + f1(n.cx) + '" y="' + f1(n.cy - 2) + '" ' + F +
             ' font-size="17" fill="#000000">' + esc(n.label) + '</text>');
      L.push('<text x="' + f1(n.cx) + '" y="' + f1(n.cy + 16) + '" ' + F +
             ' font-size="10" fill="#666666">' + esc(n.sub || '') + '</text>');
    });
    Object.keys(m.nodes).forEach(function (nid) {
      var n = m.nodes[nid];
      if (n.kind === 'rect') return;
      L.push('<text x="' + f1(n.cx) + '" y="' + f1(n.cy + 5) + '" ' + F +
             ' font-size="15" fill="#000000">' + esc(n.label) + '</text>');
    });

    m.attrs.forEach(function (a) {
      var name = a[1];
      L.push('<text x="' + f1(a[2]) + '" y="' + f1(a[3] + 5) + '" ' + F +
             ' font-size="15" fill="#000000">' + esc(name) + '</text>');
      if (a[4]) {
        // 保持历史口径 len*15（ASCII 也按全角算，下划线偏宽）——
      // 改成 textW 会动已提交的 golden，属另一件事，不在本次范围
      var half = name.length * 15 / 2;
        L.push('<line x1="' + f1(a[2] - half) + '" y1="' + f1(a[3] + 11) + '" x2="' +
               f1(a[2] + half) + '" y2="' + f1(a[3] + 11) +
               '" stroke="#000000" stroke-width="1.0"/>');
      }
    });

    m.labels.forEach(function (lb) {
      L.push('<text x="' + f1(lb.xy[0]) + '" y="' + f1(lb.xy[1] + 5) + '" ' + F +
             ' font-size="16" fill="#000000">' + esc(lb.t) + '</text>');
    });

    return L.join('\n');
  }

  function buildSvgDoc(m, W, H) {
    return '<svg xmlns="http://www.w3.org/2000/svg" width="' + W + '" height="' + H +
           '" viewBox="0 0 ' + W + ' ' + H + '">\n' +
           '<rect width="' + W + '" height="' + H + '" fill="#ffffff"/>\n' +
           renderInner(m, { hl: false }) + '\n</svg>';
  }

  // ---------------------------------------------------------- 自动属性排位
  /* layout_attrs 的对照实现：以宿主节点为中心等角铺环 + 相位扫描 + 避让；
     一圈过不了换更大半径，仍不行退化为逐个贪心。判据与四项自检同源。

     只重排 owners（数组）里列出的节点；owners 省略/为空则重排全部节点。
     原地修改 state.attrs 的坐标。返回 {placed, failed}。                     */
  function layoutAttrs(state, view, owners, opt) {
    opt = opt || {};
    normalize(state);
    var gap = opt.gap === undefined ? 20 : opt.gap;
    var r0 = Math.max(EW, DW) / 2 + AW / 2 + gap;
    var rStep = AH + gap;
    var rings = 6;

    var nodes = state.nodes;
    var boxes = Object.keys(nodes).map(function (nid) {
      return { id: nid, poly: nodeBox(nodes[nid]) };
    });

    var lines = [];
    state.relations.forEach(function (r) {
      var d = nodes[r[0]];
      [r[1], r[2]].forEach(function (eid) {
        var en = nodes[eid];
        lines.push(shrink(edgePoint(en, d.cx, d.cy),
                          diamondEdge(d.cx, d.cy, DW, DH, en.cx, en.cy), 2));
      });
    });

    var want = owners && owners.length ? owners : null;
    var visible = activeAttrs(state, view);
    var byOwner = {};
    visible.forEach(function (a) {
      if (want && want.indexOf(a[0]) < 0) return;
      (byOwner[a[0]] = byOwner[a[0]] || []).push(a);
    });

    var order = Object.keys(byOwner).sort(function (x, y) {
      return byOwner[y].length - byOwner[x].length;      // 属性多的先放，成功率更高
    });

    function d2(p, q) { return Math.pow(p[0] - q[0], 2) + Math.pow(p[1] - q[1], 2); }

    function segOf(owner, cx, cy, w) {
      var o = nodes[owner];
      return shrink(edgePoint(o, cx, cy),
                    ellipseEdge(cx, cy, w === undefined ? AW : w, AH, o.cx, o.cy), 2);
    }

    function lineClear(owner, s, t, extra) {
      for (var i = 0; i < boxes.length; i++) {
        if (boxes[i].id !== owner && polyCross(s, t, boxes[i].poly)) return false;
      }
      if (extra) {
        for (i = 0; i < extra.length; i++) if (polyCross(s, t, extra[i])) return false;
      }
      for (i = 0; i < lines.length; i++) {
        var p3 = lines[i][0], p4 = lines[i][1];
        if (Math.min(d2(s, p3), d2(s, p4), d2(t, p3), d2(t, p4)) < 0.25) continue;
        if (segCross(s, t, p3, p4)) return false;
      }
      return true;
    }

    var placed = 0, failed = 0;

    order.forEach(function (owner) {
      var o = nodes[owner];
      var items = byOwner[owner];
      var n = items.length;
      var step = 2 * Math.PI / n;
      var ws = items.map(function (a) { return attrW(a[1]); });   // 各自的椭圆宽
      var got = null;

      for (var ring = 0; ring < rings && !got; ring++) {
        var r = r0 + ring * rStep;
        for (var ph = 0; ph < ATTR_PHASES && !got; ph++) {
          var phi = step * ph / ATTR_PHASES;
          var spots = [], ok = true;
          for (var m = 0; m < n; m++) {
            var th = phi + step * m;
            var cx = o.cx + r * Math.cos(th), cy = o.cy + r * Math.sin(th);
            var poly = ellipseBox(cx, cy, ws[m], AH);
            if (boxes.some(function (b) { return b.id !== owner && hit(poly, b.poly); })) { ok = false; break; }
            if (lines.some(function (sg) { return polyCross(sg[0], sg[1], poly); })) { ok = false; break; }
            if (spots.some(function (sp) { return hit(poly, sp[2]); })) { ok = false; break; }
            spots.push([cx, cy, poly]);
          }
          if (!ok) continue;
          var trial = spots.map(function (sp, mm) { return [sp[0], sp[1], segOf(owner, sp[0], sp[1], ws[mm])]; });
          var mates = spots.map(function (sp) { return sp[2]; });
          var bad = false;
          for (var j = 0; j < trial.length; j++) {
            var others = mates.filter(function (_, jj) { return jj !== j; });
            if (!lineClear(owner, trial[j][2][0], trial[j][2][1], others)) { bad = true; break; }
          }
          if (bad) continue;
          got = trial;
        }
      }

      if (got) {
        items.forEach(function (a, k) {
          a[2] = got[k][0]; a[3] = got[k][1];
          boxes.push({ id: owner + '.' + a[1], poly: ellipseBox(got[k][0], got[k][1], ws[k], AH) });
          lines.push(got[k][2]);
          placed++;
        });
        return;
      }

      // 退化：逐个贪心，围着宿主从内环往外找一个放得下的位置
      items.forEach(function (a) {
        var w = attrW(a[1]);
        var spot = null;
        for (var ring = 0; ring < rings + 2 && !spot; ring++) {
          var r = r0 + ring * rStep;
          for (var k = 0; k < 72; k++) {
            var th = 2 * Math.PI * k / 72;
            var cx = o.cx + r * Math.cos(th), cy = o.cy + r * Math.sin(th);
            var poly = ellipseBox(cx, cy, w, AH);
            if (boxes.some(function (b) { return b.id !== owner && hit(poly, b.poly); })) continue;
            if (lines.some(function (sg) { return polyCross(sg[0], sg[1], poly); })) continue;
            var seg = segOf(owner, cx, cy, w);
            if (!lineClear(owner, seg[0], seg[1], null)) continue;
            spot = [cx, cy, seg];
            break;
          }
        }
        if (spot) {
          a[2] = spot[0]; a[3] = spot[1];
          boxes.push({ id: owner + '.' + a[1], poly: ellipseBox(spot[0], spot[1], w, AH) });
          lines.push(spot[2]);
          placed++;
        } else {
          // 失败则原地不动，交给自检如实报出（与命令行行为一致：不静默藏起来）
          failed++;
        }
      });
    });

    return { placed: placed, failed: failed };
  }

  return {
    // 常量
    EW: EW, EH: EH, DW: DW, DH: DH, AW: AW, AH: AH, SW: SW,
    FONT: FONT, MARGIN: MARGIN, ATTR_PHASES: ATTR_PHASES,
    // 几何
    rectEdge: rectEdge, diamondEdge: diamondEdge, ellipseEdge: ellipseEdge,
    cardPos: cardPos, segCross: segCross, shrink: shrink, polyCross: polyCross,
    rectBox: rectBox, diamondBox: diamondBox, ellipseBox: ellipseBox,
    aabb: aabb, hit: hit, edgePoint: edgePoint, nodeBox: nodeBox, attrKey: attrKey,
    // 模型
    normalize: normalize, activeAttrs: activeAttrs, ensureCoords: ensureCoords,
    recenter: recenter, contentBBox: contentBBox, canvasSize: canvasSize,
    computeModel: computeModel, renderInner: renderInner, buildSvgDoc: buildSvgDoc,
    layoutAttrs: layoutAttrs
  };
});
