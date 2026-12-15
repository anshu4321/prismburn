'use strict';
const $ = (id) => document.getElementById(id);
const all = (sel) => Array.from(document.querySelectorAll(sel));
const paths = {
  refresh: 'M20 5v6h-6 M4 19v-6h6 M4 9a8 8 0 0 1 15-1l1 3 M20 15a8 8 0 0 1-15 1l-1-3',
  disc: 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M14 12a2 2 0 1 1-4 0 2 2 0 1 1 4 0M7 8l2 2m6 4 2 2',
  sun: 'M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5',
  focus: 'M12 2v5m0 10v5M2 12h5m10 0h5M20 12a8 8 0 1 1-16 0 8 8 0 1 1 16 0',
  expand: 'M4 9V4h5m6 0h5v5m0 6v5h-5m-6 0H4v-5',
  chart: 'M3 19V5m5 14v-8m5 8V3m5 16V7m4 12V9',
  arrow: 'M4 12h16m-7-7 7 7-7 7',
  right: 'M9 5l7 7-7 7',
  plus: 'M12 4v16M4 12h16',
  spiral: 'M17 21c-9 4-18-5-14-13 3-6 12-8 17-1 4 6-1 13-7 12-6 0-8-8-3-11 4-2 9 3 5 6-2 2-5 0-3-2',
  upload: 'M12 16V3m-5 5 5-5 5 5M3 14v6h18v-6',
  info: 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 11v6m0-10v.1',
};
for (const i of all('[data-icon]'))
  i.innerHTML =
    '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="' +
    paths[i.dataset.icon] +
    '"/></svg>';

let state,
  selection = 5,
  lighting = false,
  guides = false,
  imported,
  timer,
  proofURL;
const names = ['After the Rain', 'Saturn', 'Torus knot', 'Iris', '', 'Daft Punk · Twin Signals'];
const koi = $('koi'), twin = $('twin');
const canvas = $('disc'),
  ctx = canvas.getContext('2d');
const TAU = Math.PI * 2,
  rad = (d) => (d * TAU) / 360;
const statusText = (el, text) => {
  el.textContent = text;
  return el;
};
const tag = (type, name, text) => {
  const el = document.createElement(type);
  el.className = name;
  return statusText(el, text ?? '');
};
function notice(text) {
  clearTimeout(timer);
  $('toast').hidden = false;
  $('toast').textContent = text;
  timer = setTimeout(() => ($('toast').hidden = true), 6000);
}
async function request(endpoint, data) {
  const r = await fetch(
    '/api/' + endpoint,
    data
      ? {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', 'X-PrismBurn': 'studio' },
          body: JSON.stringify(data),
        }
      : {},
  );
  if (!r.ok) throw Error((await r.json()).error || 'Cannot complete the request.');
  return endpoint === 'proof' ? r.blob() : r.json();
}
function message(title, body, confirm, label = 'Continue') {
  $('subject').textContent = title;
  $('body').replaceChildren(tag('p', '', body));
  if (confirm) {
    const b = tag('button', 'primary', label);
    $('body').append(b);
    b.onclick = () => {
      $('message').close();
      confirm();
    };
  }
  $('message').showModal();
}
function showImage(title, note, src) {
  $('viewerTitle').textContent = title;
  $('viewerNote').textContent = note;
  $('viewImage').src = src;
  $('viewImage').classList.remove('zoom');
  $('viewer').showModal();
}
$('viewImage').onclick = () => $('viewImage').classList.toggle('zoom');
for (const b of all('.close')) b.onclick = () => b.closest('dialog').close();
function go(p) {
  for (const section of all('main>section')) section.hidden = section.id !== p;
  for (const n of all('nav button')) {
    if (n.dataset.page === p) n.setAttribute('aria-current', 'page');
    else n.removeAttribute('aria-current');
  }
  window.scrollTo(0, 0);
  if (p !== 'studio') refresh();
}
for (const b of all('[data-page]')) b.onclick = () => go(b.dataset.page);

const study = document.createElement('canvas');
study.width = study.height = 1080;
let lastStudy = '';
function getStudy(i) {
  const key = i + '-' + $('step').value;
  if (lastStudy !== key) {
    drawStudy(study, i - 1, +$('step').value);
    lastStudy = key;
  }
  return study;
}
function thumbs() {
  for (let i = 1; i < 4; i++) {
    const src = getStudy(i);
    if (!src) continue;
    const thumb = document.querySelector('[data-design="' + i + '"] canvas');
    thumb.width = thumb.height = 150;
    thumb.getContext('2d').drawImage(src, 0, 0, 150, 150);
  }
}
function artSource() {
  if (selection === 5) return twin;
  return selection === 0 ? koi : selection === 4 ? imported : getStudy(selection);
}
function circle(r) {
  ctx.beginPath();
  ctx.arc(0, 0, r, 0, TAU);
}
function fill(r, style) {
  circle(r);
  ctx.fillStyle = style;
  ctx.fill();
}
function stroke(r, style, w = 0.12) {
  circle(r);
  ctx.lineWidth = w;
  ctx.strokeStyle = style;
  ctx.stroke();
}
function metallic(angle, colors) {
  const g = ctx.createConicGradient(angle, 0, 0);
  colors.forEach((v, i) => g.addColorStop(i / (colors.length - 1), v));
  return g;
}
// The table is the linear RGB response to each primary and the dark pattern.
// Sample at the local tangent, applying gamma only after colour mixing.
let transferTable;
const raster = document.createElement('canvas');
raster.width = raster.height = 880;
const surface = raster.getContext('2d', { willReadFrequently: true });
function applySpectrum(angle, tilt, radius) {
  const n = raster.width;
  surface.clearRect(0, 0, n, n);
  surface.drawImage(canvas, 0, 0, n, n);
  const image = surface.getImageData(0, 0, n, n);
  illuminateDisc(image, transferTable, angle, tilt);
  surface.putImageData(image, 0, 0);
  ctx.save();
  circle(radius);
  ctx.clip();
  ctx.drawImage(raster, -66.5, -66.5, 133, 133);
  ctx.restore();
}
fetch('/spectrum.json')
  .then((r) => r.json())
  .then((m) => {
    transferTable = new Float32Array(m);
    if (lighting) render();
  })
  .catch(() => notice('Spectral table unavailable. Showing sector brightness only.'));
function render() {
  for (const key of ['scale', 'rotate', 'lamp', 'tilt', 'step']) {
    const el = $(key),
      v = Number(el.value);
    el.style.setProperty('--pct', (100 * (v - el.min)) / (el.max - el.min) + '%');
    $(key + 'Val').textContent = v + (key === 'scale' ? '%' : key === 'step' ? ' / 8' : '°');
  }
  const src = artSource();
  if (!src || !src.width || (src instanceof Image && !src.naturalWidth)) return;
  const size = canvas.width,
    p = state?.profile?.profile,
    a = p?.innerRadiusMm || 24,
    b = p?.outerRadiusMm || 58;
  const fit = (b * Number($('scale').value)) / 100;
  const lamp = rad(Number($('lamp').value));
  ctx.resetTransform();
  ctx.clearRect(0, 0, size, size);
  ctx.translate(size / 2, size / 2);
  ctx.scale(size / 133, size / 133);
  ctx.imageSmoothingQuality = 'high';
  const steel = metallic(-0.19, [
    '#71829e',
    '#1b2631',
    '#c0d0e1',
    '#424863',
    '#101823',
    '#646989',
    '#dae3ed',
    '#2c3450',
    '#71829e',
  ]);
  const rim = metallic(0.2, [
    '#b8d4ea',
    '#9682c4',
    '#c9c8e6',
    '#264a6c',
    '#cde9ff',
    '#556b9a',
    '#393752',
    '#91aab8',
    '#b8d4ea',
  ]);
  // The modelled area is clipped at the physical data limits. Hub and rim
  // are stage furniture only and are never copied to the recording map.
  fill(60, rim);
  fill(59.77, '#121d31');
  stroke(59.42, steel, 0.23);
  fill(59.1, '#0d111e');
  stroke(b + 0.25, '#a7c4ff6b', 0.12);
  ctx.save();
  circle(b);
  ctx.clip();
  ctx.rotate(rad(Number($('rotate').value)));
  const w = src.naturalWidth || src.width,
    h = src.naturalHeight || src.height;
  const unit = fit / Math.min(w, h);
  ctx.drawImage(src, -unit * w, -unit * h, 2 * unit * w, 2 * unit * h);
  ctx.restore();
  if (lighting && transferTable) {
    applySpectrum(lamp, +$('tilt').value, b);
  } else if (lighting) {
    const shade = ctx.createConicGradient(lamp, 0, 0);
    for (let i = 0; i <= 180; i++) {
      const v = Math.pow(Math.abs(Math.cos((i * TAU) / 180)), 7);
      shade.addColorStop(i / 180, 'rgba(2,4,10,' + (0.955 - 0.95 * v) + ')');
    }
    fill(b, shade);
  }
  if (selection === 0 && !lighting) {
    // Keep the existing mock-up's photographed hub visible as a visual reference.
    ctx.save();
    circle(a);
    ctx.clip();
    ctx.drawImage(koi, -59.5, -59.5, 119, 119);
    ctx.restore();
  } else {
    fill(a, '#111727');
    stroke(a, '#d1dbfa33', 0.25);
    fill(21.8, '#0a0f19');
    stroke(21.8, steel, 0.2);
    fill(16, steel);
    fill(15.64, '#182132');
    stroke(15, rim, 0.25);
    fill(10.1, steel);
    fill(9.45, '#202736');
    stroke(8.4, rim, 0.28);
    stroke(7.65, steel, 0.38);
  }
  ctx.save();
  ctx.globalCompositeOperation = 'destination-out';
  fill(7.5, 'black');
  ctx.restore();
  if (guides) {
    ctx.save();
    ctx.setLineDash([0.7, 0.65]);
    stroke(a, '#9ae7f3', 0.24);
    stroke(b, '#9ae7f3', 0.24);
    ctx.restore();
  }
  for (let j = 0; j < 120; j++) {
    ctx.save();
    ctx.rotate((j * TAU) / 120);
    ctx.fillStyle = j % 30 ? '#bbc9e338' : '#a2b7ce';
    ctx.fillRect(-0.075, 62, 0.15, j % 30 ? (j % 5 ? 0.45 : 1.05) : 1.8);
    ctx.restore();
  }
  $('viewCaption').textContent = guides
    ? a.toFixed(2) + ' – ' + b.toFixed(2) + ' MM   /   RECORDING AREA'
    : lighting
      ? 'LED ' + $('tilt').value + '°  /  ESTIMATE'
      : 'DATA SIDE  /  120 MM';
}
function choose(i) {
  selection = i;
  $('title').textContent = names[i];
  for (const b of all('[data-design]')) b.setAttribute('aria-pressed', String(+b.dataset.design === i));
  $('stepWrap').hidden = i === 0 || i >= 4;
  $('scale').value = i === 0 ? '102.6' : i >= 4 ? '100' : '103.45';
  $('rotate').value = '0';
  $('step').value = '4';
  render();
}

koi.addEventListener('load', render);
twin.addEventListener('load', render);
for (const b of all('[data-design]')) b.onclick = () => choose(+b.dataset.design);
$('reset').onclick = () => {
  $('lamp').value = 0;
  $('tilt').value = 37;
  choose(selection);
};
let frame;
for (const r of all('input[type=range]'))
  r.oninput = () => {
    cancelAnimationFrame(frame);
    frame = requestAnimationFrame(render);
  };
for (const key of ['all', 'light'])
  $(key).onclick = () => {
    lighting = key === 'light';
    $('lampWrap').hidden = !lighting;
    $('all').setAttribute('aria-pressed', String(!lighting));
    $('light').setAttribute('aria-pressed', String(lighting));
    render();
  };
$('guides').onclick = () => {
  guides = !guides;
  $('guides').setAttribute('aria-pressed', String(guides));
  render();
};
$('large').onclick = () => showImage(names[selection], $('viewCaption').textContent, canvas.toDataURL());

function loadImage(file) {
  return new Promise((ok, fail) => {
    const img = new Image(),
      url = URL.createObjectURL(file);
    img.onload = () => {
      URL.revokeObjectURL(url);
      ok(img);
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      fail(Error('Choose a JPEG, PNG or WebP image.'));
    };
    img.src = url;
  });
}
$('add').onclick = () => $('upload').click();
$('upload').onchange = async (e) => {
  const file = e.target.files[0];
  e.target.value = '';
  if (!file) return;
  try {
    const img = await loadImage(file);
    if (Math.min(img.width, img.height) < 32) throw Error('Choose a larger image.');
    const k = Math.min(1, 3072 / Math.max(img.width, img.height));
    const src = document.createElement('canvas');
    src.width = Math.round(k * img.width);
    src.height = Math.round(k * img.height);
    const c = src.getContext('2d');
    c.fillRect(0, 0, src.width, src.height);
    c.drawImage(img, 0, 0, src.width, src.height);
    imported = src;
    names[4] = file.name.replace(/\.[^.]+$/, '');
    choose(4);
  } catch (e) {
    notice(e.message);
  }
};
function design() {
  return {
    name: names[selection],
    kind: 'art',
    scale: +$('scale').value / 100,
    rotate: +$('rotate').value,
    angle: +$('lamp').value,
    sample: selection === 5 ? 'twin-signals' : undefined,
    source: selection === 0 || selection === 5 ? null : artSource().toDataURL().split(',')[1],
  };
}
$('proof').onclick = async () => {
  const b = $('proof'),
    d = design();
  b.disabled = true;
  const label = b.innerHTML;
  b.textContent = 'Rendering…';
  try {
    const blob = await request('proof', d);
    if (proofURL) URL.revokeObjectURL(proofURL);
    proofURL = URL.createObjectURL(blob);
    showImage(
      d.name + ' · Optical proof',
      (state.profile ? 'Current profile' : 'Nominal geometry') +
        ' · Simulated colours at 37° incidence. Click the sheet to zoom.',
      proofURL,
    );
  } catch (e) {
    notice(e.message);
  } finally {
    b.disabled = false;
    b.innerHTML = label;
  }
};

const gb = (n) => (n / 1e9).toFixed(2) + ' GB';
function listJobs() {
  const list = $('jobList');
  list.replaceChildren();
  if (!state.jobs.length)
    list.append(tag('p', '', 'No disc images yet. Start with First light in Calibration.'));
  for (const j of state.jobs) {
    const good = !!j.hash;
    const root = '/report/' + j.id + '/';
    const card = tag('section', 'job');
    if (good) {
      const thumb = tag('img', 'art');
      thumb.src = root + 'disc.img.preview.png';
      thumb.alt = j.name;
      card.append(thumb);
    } else card.append(tag('div', 'art', j.progress + '%'));
    const info = tag('div', 'main');
    info.append(tag('h3', '', j.name));
    if (good) {
      info.append(
        tag(
          'p',
          '',
          gb(j.bytes) + '   ·   ' + j.clusters.toLocaleString() + ' clusters   ·   0 chain breaks',
        ),
      );
      info.append(tag('div', 'mono', j.id + '   /   SHA-256 ' + j.hash.slice(0, 12) + '…'));
    } else {
      info.append(tag('p', '', j.error || j.id));
      const progress = tag('progress');
      progress.max = 100;
      progress.value = j.progress;
      info.append(progress);
    }
    const actions = tag('div', 'actions');
    actions.append(tag('span', 'badge', j.readback ? 'Readback passed' : j.state));
    const link = tag('a', '', good ? 'Report' : 'Log');
    link.href = root + (good ? 'manifest.json' : 'process.log');
    link.target = '_blank';
    link.rel = 'noopener';
    actions.append(link);
    if (good) {
      const show = tag('button', 'outline', 'Preview');
      show.onclick = () =>
        showImage(
          j.name,
          'Reconstructed from the encoded sectors. ' +
            j.samples.toLocaleString() +
            ' clusters sampled across 16 drive models.',
          root + 'disc.img.preview.png',
        );
      actions.append(show);
    }
    card.append(info, actions);
    list.append(card);
  }
}

function update() {
  const prof = state.profile,
    measured = prof?.stage === 'measured';
  const rings = state.jobs.find((j) => j.kind === 'rings' && j.hash);
  const refs = state.jobs.filter((j) => j.kind === 'calibration' && j.hash);
  const cal = state.jobs.find((j) => j.kind === 'calibration');
  $('jobsCount').textContent = state.jobs.length;
  $('intro').textContent = rings
    ? 'First light is ready. Test eight colour bands on one blank BD-R.'
    : 'Start with eight colour bands on one blank disc.';
  $('space').textContent = gb(state.free) + ' free on this Mac';
  $('profileText').textContent = measured
    ? 'Measured profile'
    : prof
      ? 'Refine calibration'
      : 'Set up calibration';
  $('build').disabled = !measured || state.active || state.free < 27025314816;
  $('buildHint').textContent = !measured
    ? 'A measured spiral profile is required for artwork.'
    : state.active
      ? 'Image processing in progress.'
      : state.free < 27025314816
        ? 'Free 27.1 GB before encoding.'
        : '25.03 GB · Saves to this Mac without burning.';
  $('ringsAction').textContent = rings ? 'View ring image' : 'Build ring test';
  $('ringsAction').onclick = () => (rings ? go('library') : encode({ kind: 'rings' }));
  $('spiralAction').textContent = refs.length
    ? 'View reference'
    : cal && ['Verifying', 'Encoding', 'Hashing', 'Preparing'].includes(cal.state)
      ? cal.state + ' · ' + cal.progress + '%'
      : 'Build reference';
  $('spiralAction').onclick = () =>
    refs.length || $('spiralAction').textContent.includes('%')
      ? go('library')
      : encode({ kind: 'calibration' });
  $('photo').disabled = !refs.length;
  const prev = $('ref').value;
  $('ref').replaceChildren(...refs.map((j) => new Option(j.id, j.id)));
  if (!refs.length) $('ref').add(new Option('Waiting for reference…', ''));
  if (refs.some((j) => j.id === prev)) $('ref').value = prev;
  $('current').textContent = !prof
    ? 'No measured profile'
    : measured
      ? 'Measured spiral'
      : 'Coarse fit · refine with another reference';
  $('export').hidden = $('refine').hidden = !prof;
  $('details').textContent = prof
    ? prof.profile.innerRadiusMm.toFixed(9) +
      ' – ' +
      prof.profile.outerRadiusMm.toFixed(9) +
      ' mm · ' +
      prof.profile.totalSectors.toLocaleString() +
      ' sectors'
    : 'You can also import a matching DiscImageStudio Blu-ray preset as JSON.';
  if (state.bands && !document.querySelector('.palette').childElementCount) {
    for (const color of state.bands) {
      const block = tag('i');
      block.style.background = color;
      document.querySelector('.palette').append(block);
    }
  }
  listJobs();
}
async function refresh() {
  try {
    const next = await request('status');
    const changed = JSON.stringify(state?.profile) !== JSON.stringify(next.profile);
    const jobsChanged =
      JSON.stringify(state?.jobs) !== JSON.stringify(next.jobs) || state?.active !== next.active;
    state = next;
    if (changed || jobsChanged) {
      update();
      render();
    }
  } catch (e) {
    notice('Studio disconnected. Reopen PrismBurn.command to reconnect.');
  }
}
function encode(d) {
  const size = d.kind === 'rings' ? gb(state.ringBytes) : '25.03 GB';
  const title = d.kind === 'art' ? d.name : d.kind === 'rings' ? 'First light' : 'Spiral reference';
  message(
    'Build ' + title + '?',
    'This creates a ' +
      size +
      ' image in the runs folder and simulates its output. Keep the Mac awake while it runs. No disc will be written.',
    async () => {
      try {
        await request('encode', d);
        go('library');
      } catch (e) {
        notice(e.message);
      }
    },
    'Build image',
  );
}
$('build').onclick = () => encode(design());
$('refine').onclick = () => encode({ kind: 'calibration' });
$('how').onclick = () =>
  message(
    'Write one BD-R',
    '1. Insert a fresh 25 GB BD-R. Choose Ignore if Finder prompts you. Keep the disc unformatted.\n\n2. Open Burn.command and choose the prepared image. For optional readback, press Return to compare every sector after writing or type n to skip it. Check the drive and type the separate BURN confirmation to start.\n\n3. Stay connected through finalization and any selected readback. Even the ring test uses a whole disc. There is no mountable filesystem.',
  );
$('device').onclick = async () => {
  const b = $('device');
  b.disabled = true;
  $('driveText').textContent = 'Checking…';
  try {
    const r = await request('probe', {});
    b.classList.toggle('ready', r.ready);
    $('driveText').textContent = r.ready ? 'Blank BD-R' : 'Check writer';
    message(
      r.ready ? 'Blank disc detected' : 'Writer check',
      r.message +
        (r.ready
          ? '\n\nThe drive will be checked again in Terminal before the burn.'
          : '\n\nConnect one optical writer, insert a fresh 25 GB BD-R, and choose Ignore in Finder. Try again after it spins up.'),
    );
  } catch (e) {
    $('driveText').textContent = 'Retry';
    notice(e.message);
  } finally {
    b.disabled = false;
  }
};
$('import').onclick = () => $('profileFile').click();
$('profileFile').onchange = async (e) => {
  const f = e.target.files[0];
  e.target.value = '';
  if (!f) return;
  try {
    const obj = JSON.parse(await f.text()),
      p = obj.profile || obj;
    if (
      p.totalSectors !== state.sectors ||
      !Number.isFinite(p.innerRadiusMm) ||
      !Number.isFinite(p.outerRadiusMm)
    )
      throw Error('Select one 25 GB BD-R profile with innerRadiusMm, outerRadiusMm and totalSectors.');
    message(
      'Import spiral profile?',
      p.innerRadiusMm +
        ' – ' +
        p.outerRadiusMm +
        ' mm, ' +
        p.totalSectors.toLocaleString() +
        ' sectors. Only use measurements for the same spindle. This replaces the active profile.',
      async () => {
        try {
          await request('profile', { profile: p, stage: obj.stage || 'measured' });
          await refresh();
          notice('Profile imported.');
        } catch (e) {
          notice(e.message);
        }
      },
      'Import profile',
    );
  } catch (e) {
    notice(e.message);
  }
};
$('export').onclick = () => {
  const link = document.createElement('a');
  link.download = 'prismburn-spiral.json';
  link.href = URL.createObjectURL(
    new Blob([JSON.stringify(state.profile, null, 2)], { type: 'application/json' }),
  );
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
};

let photo,
  points = [],
  circleFit,
  fitResult,
  photoData;
const photoCanvas = $('photoCanvas');
function markRim() {
  const c = photoCanvas.getContext('2d'),
    scale = photoCanvas.width / photo.width;
  c.drawImage(photo, 0, 0, photoCanvas.width, photoCanvas.height);
  $('apply').hidden = true;
  $('plot').hidden = true;
  $('fit').disabled = true;
  circleFit = fitResult = null;
  $('photoNote').textContent = 'Rim points · ' + points.length + ' / 3';
  c.fillStyle = '#ffad73';
  c.strokeStyle = '#6af1ff';
  c.lineWidth = 2;
  for (const [x, y] of points) {
    c.beginPath();
    c.arc(x * scale, y * scale, 6, 0, TAU);
    c.fill();
  }
  if (points.length !== 3) return;
  const [[x, y], [u, v], [w, z]] = points,
    dx = u - x,
    dy = v - y,
    ex = w - x,
    ey = z - y;
  const det = 2 * (dx * ey - dy * ex);
  const a = (ey * (dx * dx + dy * dy) - dy * (ex * ex + ey * ey)) / det;
  const b = (dx * (ex * ex + ey * ey) - ex * (dx * dx + dy * dy)) / det;
  const r = Math.hypot(a, b),
    cx = x + a,
    cy = y + b;
  if (
    !Number.isFinite(r) ||
    r < 500 ||
    Math.min(cx, cy, photo.width - cx, photo.height - cy) < r * 0.98 ||
    Math.abs(det) < r * r
  ) {
    $('photoNote').textContent =
      'Choose three well-separated rim points. The disc must be at least 1,000 pixels across and fully in frame.';
    return;
  }
  const adjusted = $('autoRim').checked ? refineRim(photo, photoData, cx, cy, r) : null;
  circleFit = adjusted || { cx, cy, r };
  for (const ratio of [1, 0.125]) {
    c.beginPath();
    c.arc(circleFit.cx * scale, circleFit.cy * scale, circleFit.r * scale * ratio, 0, TAU);
    c.stroke();
  }
  $('photoNote').textContent =
    (adjusted ? 'Rim refined. ' : 'Manual rim. ') +
    'Check the rim and spindle hole. Repeat if either circle is off centre.';
  $('fit').disabled = false;
}
$('photo').onclick = () => $('photoFile').click();
$('photoFile').onchange = async (e) => {
  const file = e.target.files[0];
  e.target.value = '';
  if (!file) return;
  try {
    photo = await loadImage(file);
    if (photo.width * photo.height > 55000000) throw Error('Choose a photograph under 55 megapixels.');
    const raster = document.createElement('canvas');
    raster.width = photo.width;
    raster.height = photo.height;
    const source = raster.getContext('2d');
    source.drawImage(photo, 0, 0);
    photoData = source.getImageData(0, 0, photo.width, photo.height).data;
    raster.width = raster.height = 0;
    points = [];
    photoCanvas.width = 1400;
    photoCanvas.height = Math.round((1400 * photo.height) / photo.width);
    markRim();
    $('measure').showModal();
  } catch (e) {
    notice(e.message);
  }
};
$('autoRim').onchange = markRim;
$('measure').onclose = () => {
  photo = null;
  photoData = null;
  fitResult = null;
  points = [];
};
photoCanvas.onclick = (e) => {
  if (points.length === 3) points = [];
  const box = photoCanvas.getBoundingClientRect();
  points.push([
    ((e.clientX - box.left) * photo.width) / box.width,
    ((e.clientY - box.top) * photo.height) / box.height,
  ]);
  markRim();
};
$('clear').onclick = () => {
  points = [];
  markRim();
};
$('fit').onclick = async () => {
  $('fit').disabled = true;
  $('apply').hidden = true;
  $('photoNote').textContent = 'Measuring 1,536 radii…';
  try {
    const base = circleFit;
    const result = await request('fit', {
      samples: polarScan(photo, photoData, circleFit),
      run: $('ref').value,
    });
    if (!photo || base !== circleFit) return;
    fitResult = result;
    const c = $('plot').getContext('2d');
    c.clearRect(0, 0, 600, 330);
    for (const [pts, color] of [
      [result.observed, '#f3a968'],
      [result.predicted, '#74eef5'],
    ]) {
      c.fillStyle = color;
      for (const [r, a] of pts)
        c.fillRect(10 + (r * 580) / 1536, 10 + a * 310, color === '#74eef5' ? 3 : 6, 4);
    }
    $('plot').hidden = false;
    $('photoNote').textContent =
      'RMS error ' +
      result.rms.toFixed(2) +
      '° across ' +
      result.used +
      ' samples. Cyan predictions should follow orange measurements across the radius. ' +
      (result.rms > 2
        ? 'Use this coarse result to make another reference.'
        : 'Confirm with a second reference before detailed artwork.');
    $('apply').hidden = false;
    $('apply').textContent = result.rms > 2 ? 'Save coarse fit' : 'Use measured fit';
  } catch (e) {
    $('photoNote').textContent = e.message;
  } finally {
    $('fit').disabled = !circleFit;
  }
};
$('apply').onclick = async () => {
  try {
    await request('profile', {
      profile: fitResult.profile,
      stage: fitResult.rms > 2 ? 'coarse' : 'measured',
    });
    $('measure').close();
    await refresh();
    notice('Spiral profile saved on this Mac.');
  } catch (e) {
    $('photoNote').textContent = e.message;
  }
};
thumbs();
render();
refresh();
setInterval(() => {
  if (!document.hidden) refresh();
}, 4000);
