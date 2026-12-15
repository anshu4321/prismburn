'use strict';
// Refine three approximate clicks by fitting local edge offsets over the
// circumference. Reject outliers rather than locking on isolated highlights.
function refineRim(photo, photoData, cx, cy, r) {
  const TAU = 2 * Math.PI;
  const pixels = photoData,
    w = photo.width,
    h = photo.height;
  function sample(x, y) {
    const off = 4 * (Math.floor(y) * w + Math.floor(x));
    return 0.2126 * pixels[off] + 0.7152 * pixels[off + 1] + 0.0722 * pixels[off + 2];
  }
  let spread = Infinity;
  for (const band of [0.015, 0.007, 0.004, 0.0025]) {
    const offsets = [];
    for (let t = 0; t < 720; t++) {
      const u = Math.cos((t * TAU) / 720),
        v = Math.sin((t * TAU) / 720);
      let best = 0,
        delta = 0;
      for (let d = -Math.ceil(r * band); d <= r * band; d += 0.5) {
        const x = cx + u * (r + d),
          y = cy + v * (r + d);
        if (x < 2 || x > w - 3 || y < 2 || y > h - 3) continue;
        const magnitude = Math.abs(sample(x + u, y + v) - sample(x - u, y - v));
        const score = magnitude / (1 + 0.2 * (d / (r * band)) ** 2);
        if (score > best) {
          best = score;
          delta = d;
        }
      }
      if (best > 14) offsets.push([u, v, delta]);
    }
    if (offsets.length < 480) return null;
    const n = offsets.length;
    const dr = offsets.reduce((s, o) => s + o[2], 0) / n;
    const dx = (2 * offsets.reduce((s, o) => s + o[0] * (o[2] - dr), 0)) / n;
    const dy = (2 * offsets.reduce((s, o) => s + o[1] * (o[2] - dr), 0)) / n;
    const residuals = offsets.map(([u, v, d]) => Math.abs(d - dr - u * dx - v * dy)).sort((a, b) => a - b);
    spread = residuals[Math.floor(0.75 * n)];
    cx += dx;
    cy += dy;
    r += dr;
  }
  return spread < Math.max(1.25, r * 0.0013) ? { cx, cy, r } : null;
}
function polarScan(photo, photoData, circleFit) {
  const rad = (deg) => (deg * Math.PI) / 180;
  const data = photoData;
  const { cx, cy, r } = circleFit;
  const polar = new Uint8Array(1536 * 360);
  const lum = (i) => 0.2126 * data[i] + 0.7152 * data[i + 1] + 0.0722 * data[i + 2];
  for (let t = 0; t < 360; t++) {
    const dx = (Math.cos(rad(t)) * r) / 60,
      dy = (Math.sin(rad(t)) * r) / 60;
    for (let j = 0; j < 1536; j++) {
      const mm = 24.2 + (33.6 * j) / 1535,
        x = cx + dx * mm - 0.5,
        y = cy + dy * mm - 0.5;
      const px = Math.floor(x),
        py = Math.floor(y),
        fu = x - px,
        fv = y - py;
      const i = (py * photo.width + px) * 4,
        ii = i + photo.width * 4;
      polar[j * 360 + t] = Math.round(
        (1 - fv) * ((1 - fu) * lum(i) + fu * lum(i + 4)) + fv * ((1 - fu) * lum(ii) + fu * lum(ii + 4)),
      );
    }
  }
  let str = '';
  for (let i = 0; i < polar.length; i += 8192) str += String.fromCharCode(...polar.subarray(i, i + 8192));
  return btoa(str);
}

if (typeof module !== 'undefined') module.exports = { refineRim, polarScan };
