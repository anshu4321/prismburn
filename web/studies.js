// Standalone canvas renderer adapted from output/disc-studies.html.
// Each study exports one still at the requested viewing position.
function drawStudy(cv, choice, step) {
  const ctx = cv.getContext('2d'),
    pi = Math.PI,
    turn = pi * 2,
    { sin, cos, sqrt } = Math;
  function draw() {
    const tilt = (step - 4.5) / 3.5;
    const dark = false;
    const metal = (n) => 'hsl(222 18% ' + (n + (dark ? 3 : 0)) + '%)',
      base = metal(6);
    const hue = (h, v = 67) => 'hsl(' + h + ' 95% ' + (v + (dark ? 1 : 0)) + '%)';
    const fill = (color, alpha = 1) => {
      ctx.globalAlpha = alpha;
      ctx.fillStyle = color;
      ctx.fill();
      ctx.globalAlpha = 1;
    };
    const stroke = (color, w = 1, alpha = 1) => {
      ctx.globalAlpha = alpha;
      ctx.strokeStyle = color;
      ctx.lineWidth = w;
      ctx.stroke();
      ctx.globalAlpha = 1;
    };
    function circ(r, x = 0, y = 0) {
      ctx.beginPath();
      ctx.arc(x, y, r, 0, turn);
    }
    function line(x, y, u, v) {
      ctx.beginPath();
      ctx.moveTo(x, y);
      ctx.lineTo(u, v);
    }
    function poly(f, n, from = 0, to = turn) {
      ctx.beginPath();
      for (let i = 0; i <= n; i++) {
        const p = f(from + ((to - from) * i) / n);
        if (i) ctx.lineTo(...p);
        else ctx.moveTo(...p);
      }
    }
    function arc(r, start, end) {
      ctx.beginPath();
      ctx.arc(0, 0, r, start, end);
    }
    function spectral(offset = 0) {
      const g = ctx.createLinearGradient(-235, 0, 235, 0);
      for (let j = 0; j <= 24; j++)
        g.addColorStop(j / 24, hue(282 + offset - j * 10.5 + tilt * 65, 68 + 7 * cos(j * 0.45)));
      return g;
    }
    function metalRing(r, shine) {
      const g = ctx.createConicGradient(tilt * 0.33 - 0.66, 0, 0);
      for (let i = 0; i <= 120; i++) {
        const a = (i / 120) * turn,
          b = 0.5 + 0.5 * cos(2 * a);
        g.addColorStop(
          i / 120,
          metal(8 + shine * (0.12 + 0.31 * b + 0.31 * Math.pow(b, 8) + 0.26 * Math.pow(cos(a * 5), 16))),
        );
      }
      circ(r);
      fill(g);
    }
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, 1080, 1080);
    ctx.translate(540, 540);
    ctx.scale(2.11 * (1 - 0.022 * tilt * tilt), 2.11);
    ctx.lineJoin = 'round';
    ctx.lineCap = 'round';
    metalRing(250, 68);
    metalRing(247, 34);
    metalRing(242, 5);
    for (let r = 101; r < 242; r += 0.86) {
      circ(r);
      stroke(metal(56), 0.26, 0.13 + 0.055 * cos(r * 1.7));
    }
    const foil = ctx.createConicGradient(0.27 * tilt, 0, 0);
    for (let i = 0; i <= 192; i++) {
      const a = (i / 192) * turn;
      foil.addColorStop(
        i / 192,
        'hsla(' +
          (160 + 112 * sin(a * 4 + tilt)) +
          ' 92% 60% / ' +
          (0.03 + 0.14 * Math.pow(sin(a), 24) + 0.08 * Math.pow(cos(a * 2 + 0.8), 18)) +
          ')',
      );
    }
    circ(241);
    fill(foil);
    metalRing(99, 22);
    metalRing(94, 10);
    metalRing(71, 53);
    metalRing(68, 20);
    metalRing(39, 72);
    circ(34);
    fill(base);
    ctx.save();
    ctx.globalCompositeOperation = 'destination-out';
    circ(31.25);
    fill(base);
    ctx.restore();
    const bright = spectral(),
      cold = spectral(30),
      warm = spectral(-44);
    ctx.save();
    circ(236);
    ctx.arc(0, 0, 106, 0, turn, true);
    ctx.clip('evenodd');
    function ticks(r, count, off = 0) {
      ctx.save();
      ctx.rotate(off);
      for (let i = 0; i < count; i++) {
        const a = (i * turn) / count,
          k = i % 6 === 0 ? 9 : i % 3 === 0 ? 5 : 2.7;
        line(r, 0, r - k, 0);
        stroke(cold, i % 6 ? 1 : 1.8, 0.23 + 0.58 * Math.pow(sin(a + off), 2));
        ctx.rotate(turn / count);
      }
      ctx.restore();
    }
    function stars() {
      let seed = 314159;
      function rand() {
        seed = (seed * 16807) % 2147483647;
        return seed / 2147483647;
      }
      for (let i = 0; i < 138; i++) {
        const a = rand() * turn,
          r = 116 + rand() * 102;
        const x = cos(a) * r + tilt * 5,
          y = sin(a) * r;
        if (Math.abs(x - tilt * 5) < 91 && Math.abs(y) > 113) continue;
        const size = rand() ** 4 * 1.4 + 0.45;
        circ(size, x, y);
        fill(bright, 0.5 + rand() * 0.5);
        if (size > 1.5) {
          line(x - size * 2, y, x + size * 2, y);
          stroke(bright, 1);
          line(x, y - size * 2, x, y + size * 2);
          stroke(bright, 1);
        }
      }
    }
    function saturn() {
      stars();
      ticks(233, 144);
      circ(111);
      stroke(cold, 0.85, 0.42);
      ctx.save();
      ctx.translate(0, -168);
      ctx.rotate(-0.26);
      const tint = spectral(14);
      function ring(near) {
        for (const [r, w, brightness] of [
          [58, 1.5, 0.68],
          [62, 3, 0.8],
          [68, 6, 1],
          [73, 1.4, 1],
          [80, 3, 0.98],
          [84, 1.3, 0.8],
          [90, 1.3, 0.73],
        ]) {
          poly(
            (t) => [r * cos(t) - tilt * 11 * sin(t), 0.32 * r * sin(t)],
            140,
            near ? 0 : pi,
            near ? pi : turn,
          );
          if (near) stroke(base, w + 3);
          stroke(tint, w, brightness);
        }
      }
      ring(false);
      circ(46);
      fill(base);
      stroke(tint, 2.7);
      ctx.save();
      circ(44);
      ctx.clip();
      const sphere = ctx.createRadialGradient(-25, -23, 2, -7, -7, 59);
      sphere.addColorStop(0, hue(191 + tilt * 60, 85));
      sphere.addColorStop(0.51, hue(174 + tilt * 60, 55));
      sphere.addColorStop(1, base);
      circ(46);
      fill(sphere, 0.52);
      for (const y of [-41, -35, -28, -24, -15, -9, 1, 9, 15, 24, 32, 38, 42]) {
        const r = sqrt(46 * 46 - y * y);
        poly((t) => [r * cos(t), y + r * 0.25 * sin(t)], 80, 0, pi);
        stroke(tint, y % 3 === 0 ? 3.6 : 1.5, 0.9);
      }
      for (let k = -3; k <= 3; k++) {
        const f = k * 0.39 - tilt * 0.23;
        poly((t) => [46 * sin(f) * cos(t), 46 * sin(t)], 64, -pi / 2, pi / 2);
        stroke(tint, 0.8, 0.58);
      }
      ctx.restore();
      ring(true);
      ctx.restore();
      for (let j = 0; j < 5; j++) {
        const r = 124 + j * 21.5;
        arc(r, 0.17 + j * 0.047, pi - 0.17 - j * 0.047);
        stroke(bright, j === 2 ? 1.9 : 1.25, 0.66);
        const a = [1.33, 1.99, 0.97, 1.62, 2.25][j],
          x = cos(a) * r + tilt * (j % 2 === 0 ? -8 : 5),
          y = sin(a) * r;
        const m = [5, 8, 6, 12, 5][j];
        circ(m + 3, x, y);
        fill(base);
        circ(m, x, y);
        fill(j % 2 ? bright : warm);
        stroke(bright, 1.2);
        ctx.save();
        ctx.clip();
        circ(m, x + m * 0.68, y - m * 0.22);
        fill(base, 0.78);
        ctx.restore();
      }
      for (let sign of [-1, 1]) {
        ctx.save();
        ctx.scale(sign, 1);
        for (let j = 0; j < 3; j++) {
          arc(146 + 24 * j, -1.19 + j * 0.11, -0.15);
          stroke(bright, 1.15, 0.55);
        }
        ctx.restore();
      }
    }
    function weave() {
      ticks(233, 144);
      for (const r of [110, 116, 220]) {
        circ(r);
        stroke(bright, r === 116 ? 2 : 1, 0.6);
      }
      const tuft = (start, end, over) => {
        function strand(offset, trim = 0) {
          poly(
            (t) => {
              const r = 168 + 40 * cos(9 * t) + offset;
              return [r * sin(2 * t) - tilt * 10 * sin(9 * t), -r * cos(2 * t)];
            },
            Math.max(50, Math.round((end - start) * 212)),
            start + trim,
            end - trim,
          );
        }
        strand(0, over ? 0.043 : 0);
        stroke(base, 28);
        strand(0);
        stroke(bright, 21, over ? 0.23 : 0.15);
        for (let k = -2; k <= 2; k++) {
          strand(4.6 * k);
          stroke(k < 0 ? cold : bright, k === 0 ? 3 : 1.6, over ? 1 : 0.84);
        }
      };
      tuft(0, turn, false);
      for (let i = 0; i < 9; i++) {
        const t = (turn * (i + 0.25)) / 9;
        tuft(t - 0.105, t + 0.105, true);
        ctx.save();
        ctx.rotate((turn * i) / 9);
        for (const r of [119, 214]) {
          circ(2.6, 0, -r);
          fill(warm);
        }
        ctx.restore();
      }
    }
    function iris() {
      ticks(233, 144);
      const aperture = 114 + 32 * (tilt + 1),
        da = turn / 12,
        corner = aperture / cos(da / 2),
        rot = tilt * 0.19;
      for (let n = 0; n < 12; n++) {
        const a = rot + n * da;
        function blade(j) {
          const u = a + da * j,
            v = u + 0.96 - 0.16 * tilt;
          ctx.beginPath();
          ctx.moveTo(corner * cos(u), corner * sin(u));
          ctx.bezierCurveTo(
            (corner + 12) * cos(u + 0.3),
            (corner + 12) * sin(u + 0.3),
            200 * cos(v - 0.24),
            200 * sin(v - 0.24),
            214 * cos(v),
            214 * sin(v),
          );
        }
        for (let k = 0; k < 9; k++) {
          blade(k / 9);
          stroke(k === 0 ? bright : cold, k === 0 ? 3 : 1.3, k === 0 ? 1 : 0.22 + k * 0.065);
        }
        line(corner * cos(a), corner * sin(a), corner * cos(a + da), corner * sin(a + da));
        stroke(bright, 3);
        circ(3.6, 218 * cos(a + 0.45), 218 * sin(a + 0.45));
        stroke(warm, 1.8);
      }
      circ(214);
      stroke(cold, 1.7, 0.92);
      circ(110);
      stroke(bright, 1.2, 0.69);
      for (let i = 0; i < 36; i++) {
        const a = (i * turn) / 36;
        arc(111 + (aperture - 111) * 0.48, a, a + 0.074);
        stroke(warm, 1.7, 0.84);
      }
    }
    [saturn, weave, iris][choice]();
    ctx.restore();
  }
  draw();
}
