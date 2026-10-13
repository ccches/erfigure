/**
 * render_svg2png.js —— optional helper: SVG -> PNG at 2x, with working CJK glyphs.
 *
 * This is OPTIONAL. The primary deliverable is the SVG (Word 2016+, LibreOffice
 * and most LaTeX toolchains accept it). PNG exists only for quick preview.
 *
 * Setup (once):
 *   npm install @resvg/resvg-js --no-audit --no-fund
 * If @resvg/resvg-js is not installed, this script exits with a clear message
 * instead of crashing with a stack trace.
 *
 * Usage:
 *   node render_svg2png.js a.svg b.svg ...
 *   node render_svg2png.js ./examples      // a directory renders every *.svg inside
 *
 * Each input writes to a sibling png/ directory next to its own SVG, so paths
 * from different folders never collide.
 */
const fs = require('fs');
const path = require('path');

let Resvg;
try {
  ({ Resvg } = require('@resvg/resvg-js'));
} catch (e) {
  console.error(
    'Optional dependency @resvg/resvg-js is not installed.\n' +
    'PNG output was skipped - the SVG is fully usable on its own.\n' +
    'To enable it:  npm install @resvg/resvg-js --no-audit --no-fund'
  );
  process.exit(0);
}

const args = process.argv.slice(2);
if (!args.length) {
  console.error('usage: node render_svg2png.js <svg... | dir>');
  process.exit(1);
}

let inputs = [];
for (const a of args) {
  if (fs.statSync(a).isDirectory()) {
    fs.readdirSync(a)
      .filter((f) => f.toLowerCase().endsWith('.svg'))
      .forEach((f) => inputs.push(path.join(a, f)));
  } else {
    inputs.push(a);
  }
}

for (const src of inputs) {
  const outdir = path.join(path.dirname(src), 'png');
  if (!fs.existsSync(outdir)) fs.mkdirSync(outdir, { recursive: true });

  const svg = fs.readFileSync(src, 'utf8');
  const r = new Resvg(svg, {
    background: 'white',
    fitTo: { mode: 'zoom', value: 2 },
    font: { loadSystemFonts: true, defaultFontFamily: 'SimSun' },
  });
  const png = r.render().asPng();
  const dst = path.join(outdir, path.basename(src, '.svg') + '.png');
  fs.writeFileSync(dst, png);
  console.log('PNG ->', path.basename(dst), Math.round(png.length / 1024) + 'KB');
}
console.log('all done');
