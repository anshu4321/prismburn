'use strict';
const byId = (id) => document.getElementById(id);
const canvas = byId('disc');
const ctx = canvas.getContext('2d', { willReadFrequently: true });
const controls = ['sector', 'tilt', 'rotate'].map(byId);
const [sector, tilt, rotate] = controls;
const sample = new Image();
sample.src = 'daft-punk.png';
let artwork = sample,
  table,
  lighting = true,
  frame;
const radians = (degrees) => (Number(degrees) * Math.PI) / 180;

function paint() {
  for (const slider of controls) byId(slider.id + 'Value').value = slider.value + '°';
  if (!artwork.naturalWidth || !table) return;
  const n = canvas.width;
  ctx.setTransform(n / 133, 0, 0, n / 133, n / 2, n / 2);
  ctx.clearRect(-67, -67, 134, 134);
  const steel = ctx.createConicGradient(-0.7, 0, 0);
  const tints = [
    '#404671',
    '#becfff',
    '#e9afff',
    '#39507c',
    '#d1f5fa',
    '#435179',
    '#dab5ec',
    '#e5edff',
    '#404671',
  ];
  tints.forEach((color, i) => steel.addColorStop(i / (tints.length - 1), color));
  const ring = (r, fill) => {
    ctx.beginPath();
    ctx.arc(0, 0, r, 0, 2 * Math.PI);
    ctx.fillStyle = fill;
    ctx.fill();
  };
  ring(60, steel);
  ring(59.8, '#0a1120');
  ring(59.2, steel);
  ring(58.95, '#161e30');
  ring(58, 'black');
  ctx.save();
  ctx.clip();
  ctx.rotate(radians(rotate.value));
  const w = artwork.naturalWidth,
    h = artwork.naturalHeight,
    k = 58 / Math.min(w, h);
  ctx.drawImage(artwork, -w * k, -h * k, 2 * w * k, 2 * h * k);
  ctx.restore();
  if (lighting) {
    const pixels = ctx.getImageData(0, 0, n, n);
    illuminateDisc(pixels, table, radians(sector.value), Number(tilt.value));
    ctx.save();
    ctx.clip();
    ctx.drawImage(rendered(pixels), -66.5, -66.5, 133, 133);
    ctx.restore();
  }
  ring(24.1, steel);
  ring(24, '#161d28');
  ring(22.4, '#344356');
  ring(22.2, '#0d131f');
  ring(16.1, steel);
  ring(15.6, '#172235');
  ring(14.9, '#293447');
  ring(14.6, '#141c29');
  ring(10, steel);
  ring(9.4, '#16212f');
  ring(8.1, steel);
  ctx.save();
  ctx.globalCompositeOperation = 'destination-out';
  ring(7.5, 'black');
  ctx.restore();
}
const buffer = document.createElement('canvas');
buffer.width = buffer.height = canvas.width;
function rendered(image) {
  buffer.getContext('2d').putImageData(image, 0, 0);
  return buffer;
}
function schedule() {
  cancelAnimationFrame(frame);
  frame = requestAnimationFrame(paint);
}
function setMode(lit) {
  lighting = lit;
  byId('presets').hidden = artwork !== sample;
  byId('lit').setAttribute('aria-pressed', String(lit));
  byId('flat').setAttribute('aria-pressed', String(!lit));
  sector.disabled = tilt.disabled = !lit;
  byId('hint').textContent = lit
    ? 'Drag around the disc to move the light'
    : 'Drag around the disc to rotate the artwork';
  schedule();
}
for (const slider of controls) slider.oninput = schedule;
byId('lit').onclick = () => setMode(true);
byId('flat').onclick = () => setMode(false);
function showSector(degrees) {
  sector.value = degrees;
  tilt.value = tilt.defaultValue;
  rotate.value = rotate.defaultValue;
  setMode(true);
}
for (const button of document.querySelectorAll('[data-sector]')) {
  button.onclick = () => showSector(button.dataset.sector);
}
// Each image in the README opens the same example at its illustrated setting.
const settings = new URLSearchParams(location.search);
if (settings.get('view') === 'artwork') setMode(false);
else if (settings.has('sector')) {
  const angle = Number(settings.get('sector'));
  if (Number.isFinite(angle) && Math.abs(angle) <= 180) showSector(angle);
}
function drag(event) {
  const box = canvas.getBoundingClientRect();
  const x = event.clientX - box.left - box.width / 2,
    y = event.clientY - box.top - box.height / 2;
  if (x * x + y * y < 36) return;
  (lighting ? sector : rotate).value = Math.round((Math.atan2(y, x) * 180) / Math.PI);
  schedule();
}
canvas.onpointerdown = (event) => {
  canvas.setPointerCapture(event.pointerId);
  drag(event);
};
canvas.onpointermove = (event) => {
  if (canvas.hasPointerCapture(event.pointerId)) drag(event);
};
const file = byId('file');
let revision = 0;
byId('reset').onclick = () => {
  revision++;
  artwork = sample;
  byId('name').textContent = 'Twin Signals';
  byId('caption').textContent = 'Daft Punk fan artwork · 120 mm BD-R';
  for (const slider of controls) slider.value = slider.defaultValue;
  setMode(true);
};
byId('upload').onclick = () => file.click();
file.onchange = async () => {
  const selected = file.files[0];
  if (!selected) return;
  file.value = '';
  const current = ++revision;
  const url = URL.createObjectURL(selected);
  try {
    if (!['image/png', 'image/jpeg', 'image/webp'].includes(selected.type)) throw Error();
    const img = new Image();
    img.src = url;
    await img.decode();
    if (current !== revision) return;
    artwork = img;
    byId('name').textContent = selected.name.replace(/\.[^.]*$/, '').slice(0, 48);
    byId('caption').textContent = 'Your artwork · Centre crop · 120 mm BD-R';
    rotate.value = 0;
    setMode(lighting);
  } catch {
    if (current === revision) byId('hint').textContent = 'Choose a valid JPEG, PNG or WebP file.';
  } finally {
    URL.revokeObjectURL(url);
  }
};
Promise.all([sample.decode(), fetch('spectrum.json').then((r) => r.json())])
  .then(([, data]) => {
    table = new Float32Array(data);
    schedule();
  })
  .catch(() => {
    byId('hint').textContent = 'Unable to load the optical model. Reload this page over HTTP.';
  });
