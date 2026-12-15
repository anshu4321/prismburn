'use strict';
// Shared by the static simulator and Mac studio. Image spans 133 mm square.
// The table stores 3 RGB basis vectors and one dark contribution at each angle.
const linear = Float32Array.from({ length: 256 }, (_, i) =>
  i <= 10 ? i / 3294.6 : ((i / 255 + 0.055) / 1.055) ** 2.4,
);
const gamma = Uint8ClampedArray.from(
  { length: 4097 },
  (_, i) => 255 * (i < 13 ? (12.92 * i) / 4096 : 1.055 * (i / 4096) ** (1 / 2.4) - 0.055),
);
const project = (v) => gamma[Math.min(4096, Math.max(0, Math.round(v * 4096)))];
function illuminateDisc(image, m, angle, tilt) {
  const n = image.width,
    centre = n / 2,
    d = image.data;
  const cos = Math.cos(angle),
    sin = Math.sin(angle),
    k = 500 * Math.sin((tilt * Math.PI) / 180);
  for (let y = 0, off = 0; y < n; y++) {
    const dy = y - centre + 0.5;
    for (let x = 0; x < n; x++, off += 4) {
      const dx = x - centre + 0.5,
        rr = dx * dx + dy * dy;
      if (rr > n * n * 0.2 || rr < n * n * 0.029) continue;
      const i = Math.round((Math.abs(dx * cos + dy * sin) * k) / Math.sqrt(rr)) * 12;
      const r = linear[d[off]],
        g = linear[d[off + 1]],
        b = linear[d[off + 2]];
      for (let j = 0; j < 3; j++)
        d[off + j] = project(r * m[i + j] + g * m[i + 3 + j] + b * m[i + 6 + j] + m[i + 9 + j]);
    }
  }
}
