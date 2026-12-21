// Routes: a printed atlas sheet with a red itinerary that draws itself, one leg per beat.
// Projection: equirectangular, longitude scaled by cos(middle latitude). The route is an illustrative arc, not a road.
// Default outline: mainland Portugal, Natural Earth (public domain), ne_50m_admin_0_countries, simplified to 0.035 degrees.
// Default stops: Natural Earth, ne_10m_populated_places_simple. https://github.com/nvkelso/natural-earth-vector/tree/master/geojson
const PORTUGAL = [[-8.777,41.941],[-8.59,42.053],[-8.266,42.137],[-8.13,42.018],[-8.225,41.896],[-8.152,41.812],[-7.921,41.884],[-7.404,41.834],[-7.21,41.895],[-7.147,41.981],[-6.618,41.942],[-6.558,41.874],[-6.542,41.673],[-6.308,41.642],[-6.213,41.532],[-6.928,41.009],[-6.836,40.777],[-6.852,40.443],[-6.81,40.343],[-7.033,40.168],[-6.896,40.022],[-6.975,39.798],[-7.118,39.682],[-7.536,39.662],[-7.335,39.465],[-7.172,39.135],[-6.998,39.056],[-7.046,38.907],[-7.282,38.715],[-7.343,38.457],[-7.106,38.181],[-6.958,38.188],[-7.023,38.045],[-7.185,38.006],[-7.444,37.728],[-7.504,37.585],[-7.406,37.179],[-7.834,37.006],[-8.598,37.121],[-8.998,37.032],[-8.814,37.431],[-8.792,37.733],[-8.879,37.959],[-8.802,38.184],[-8.881,38.447],[-8.668,38.424],[-8.799,38.518],[-9.213,38.448],[-9.25,38.657],[-9.021,38.747],[-8.938,38.998],[-8.792,39.078],[-8.954,39.016],[-9.136,38.743],[-9.357,38.698],[-9.474,38.731],[-9.353,39.248],[-9.375,39.338],[-9.148,39.543],[-8.838,40.116],[-8.873,40.259],[-8.685,40.753],[-8.66,41.086],[-8.806,41.56],[-8.811,41.652],[-8.755,41.698],[-8.888,41.765],[-8.777,41.941]];
const DEFAULT_MAP = {
  outline: PORTUGAL, coast: [[-7.406, 37.179], [-8.777, 41.941]], beyond: [105, 352], source: 'Natural Earth', rose: [-10.05, 37.75],
  stops: [{ name: 'Porto', at: [-8.621947, 41.151952] }, { name: 'Lisbon', at: [-9.146812, 38.724669] }, { name: 'Faro', at: [-7.933273, 37.01708] }],
  texts: [{ text: 'ATLANTIC OCEAN', at: [-9.97, 40.35], rotate: -86, size: 30 }, { text: 'SPAIN', at: [-5.78, 39.75], size: 36, on: 'land' }],
};
const THEMES = {
  atlas: { sea: '#2a6670', shallow: '#78b0a9', line: '#f6ecd3', land: '#f5e9ce', band: '#dc9c50', neighbour: '#cbbd9b', ink: '#2b2620', route: '#d3272b', card: '#fdf6e6' },
  antique: { sea: '#c3cbb6', shallow: '#93b0a5', line: '#42564f', land: '#f8edd5', band: '#c98455', neighbour: '#e0d2b0', ink: '#3a2c1c', route: '#b3261e', card: '#fffaec' },
};
const W = 1080, H = 1920, BOX = { l: 95, r: 860, t: 260, b: 1110 };     // essential content stays in BOX; captions start at y 1180
const X = 960, YT = 1300, YB = 1750, S = 1.65;                           // baked sheet: map units (= px at zoom 1) around the outline centre
const TILT = -2.2 * Math.PI / 180, SERIF = 'Georgia, "Palatino Linotype", "Times New Roman", serif';
const al = (hex, a) => hex + Math.round(a * 255).toString(16).padStart(2, '0');  // #rrggbb + alpha
const smooth = (x) => { x = Math.min(1, Math.max(0, x)); return x * x * (3 - 2 * x); };
const unsmooth = (f) => .5 - Math.sin(Math.asin(1 - 2 * Math.min(1, Math.max(0, f))) / 3);
const sheet = (w, h) => { const c = document.createElement('canvas'); c.width = Math.round(w); c.height = Math.round(h); return c; };
const trace = (g, pts, close) => { g.beginPath(); pts.forEach((p, i) => (i ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1]))); if (close) g.closePath(); };
const fit = (g, text, style, size, max) => { g.font = `${style} ${size}px ${SERIF}`; const w = g.measureText(text).width; if (w > max) g.font = `${style} ${(size * max / w).toFixed(2)}px ${SERIF}`; return Math.min(w, max); };

// ---------- geography: degrees -> map units, route, coast and border ----------
function geography(o) {
  let ring = o.outline;
  if (!Array.isArray(ring) || ring.length < 3) throw new Error('routes: map.outline needs at least 3 [longitude, latitude] points');
  const end = ring[ring.length - 1]; if (end[0] === ring[0][0] && end[1] === ring[0][1]) ring = ring.slice(0, -1);
  const lon = ring.map((p) => p[0]), lat = ring.map((p) => p[1]), lo0 = Math.min(...lon), lo1 = Math.max(...lon), la0 = Math.min(...lat), la1 = Math.max(...lat);
  const clon = (lo0 + lo1) / 2, clat = (la0 + la1) / 2, cos = Math.cos(clat * Math.PI / 180), k = Math.min(700 / ((lo1 - lo0) * cos), 760 / (la1 - la0));
  const pt = ([a, b]) => [(a - clon) * cos * k, (clat - b) * k];
  let land = ring.map(pt);
  if (land.reduce((s, p, i) => { const q = land[(i + 1) % land.length]; return s + p[0] * q[1] - q[0] * p[1]; }, 0) < 0) land = land.reverse();  // clockwise on screen
  const near = (ll) => { const q = pt(ll); let best = 0; land.forEach((p, i) => { if (Math.hypot(p[0] - q[0], p[1] - q[1]) < Math.hypot(land[best][0] - q[0], land[best][1] - q[1])) best = i; }); return best; };
  const run = (a, b) => { const out = [land[a]]; for (let i = a; i !== b;) { i = (i + 1) % land.length; out.push(land[i]); } return out; };
  let coast = null, border = null, beyond = null;  // coast null + border null: an island
  if (Array.isArray(o.coast)) {
    const a = near(o.coast[0]), b = near(o.coast[1]); coast = run(a, b); border = run(b, a);
    beyond = o.beyond || [land[a], land[b]].map((p) => Math.atan2(p[0], -p[1]) * 180 / Math.PI);
  } else if (o.coast === 'none') border = [...land, land[0]];
  const stops = (o.stops || []).map((s) => ({ ...s, p: pt(s.at) })), path = [], sd = [];
  stops.forEach((s, i) => {
    if (!i) { path.push([...s.p, 0]); return sd.push(0); }
    const a = stops[i - 1].p, b = s.p, bend = (s.bend ?? .15) * 2, cx = (a[0] + b[0]) / 2 - (b[1] - a[1]) * bend, cy = (a[1] + b[1]) / 2 + (b[0] - a[0]) * bend;
    for (let j = 1; j <= 64; j++) {  // quadratic arc, with the running length on every point
      const u = j / 64, v = 1 - u, q = path[path.length - 1], x = v * v * a[0] + 2 * u * v * cx + u * u * b[0], y = v * v * a[1] + 2 * u * v * cy + u * u * b[1];
      path.push([x, y, q[2] + Math.hypot(x - q[0], y - q[1])]);
    }
    sd.push(path[path.length - 1][2]);
  });
  return { pt, land, coast, border, beyond, island: !coast && !border, stops, path, sd, k, cos, clon, clat, w: (lo1 - lo0) * cos * k, h: (la1 - la0) * k };
}

// ---------- the printed sheet, drawn once per map ----------
function bake(m, o, pal, rng) {
  const base = sheet(2 * X * S, (YT + YB) * S), g = base.getContext('2d'), layer = sheet(base.width, base.height), l = layer.getContext('2d');
  for (const c of [g, l]) { c.setTransform(S, 0, 0, S, X * S, YT * S); c.lineJoin = 'round'; }
  const all = (c) => c.fillRect(-X, -YT, 2 * X, YT + YB), shore = m.coast || m.land, closed = m.island;
  const stamp = () => { g.save(); g.setTransform(1, 0, 0, 1, 0, 0); g.drawImage(layer, 0, 0); g.restore(); };

  // sea, pale shallows, engraved water lines
  g.fillStyle = pal.sea; all(g);
  if (m.coast || m.island) {
    for (const [w, a] of [[330, .34], [130, .5]]) { g.filter = `blur(${w * .22 * S}px)`; trace(g, shore, closed); g.strokeStyle = al(pal.shallow, a); g.lineWidth = w; g.stroke(); }
    g.filter = 'none';
    [128, 98, 73, 52, 35, 21, 10].forEach((r, i) => {
      trace(l, shore, closed); l.strokeStyle = al(pal.line, .16 + i * .085); l.lineWidth = 2 * r + 1.8; l.stroke();
      l.globalCompositeOperation = 'destination-out'; l.strokeStyle = '#000'; l.lineWidth = 2 * r - 1.8; l.stroke(); l.globalCompositeOperation = 'source-over';
    });
    if (m.coast) for (const p of [shore[0], shore[shore.length - 1]]) {  // the lines fade where the mapped coast stops
      const gr = l.createRadialGradient(p[0], p[1], 20, p[0], p[1], 170); gr.addColorStop(0, '#000'); gr.addColorStop(1, 'rgba(0,0,0,0)');
      l.globalCompositeOperation = 'destination-out'; l.fillStyle = gr; l.fillRect(p[0] - 170, p[1] - 170, 340, 340); l.globalCompositeOperation = 'source-over';
    }
    stamp(); l.clearRect(-X, -YT, 2 * X, YT + YB);
  }
  // neighbouring land: plain paper. Its own shoreline is not in the data, so that edge dissolves instead of being invented
  if (m.coast) {
    const from = shore[0], to = shore[shore.length - 1], [bf, bt] = m.beyond, span = (((bf - bt) % 360) + 360) % 360, far = [];
    const dir = (b) => [Math.sin(b * Math.PI / 180), -Math.cos(b * Math.PI / 180)];
    for (let j = 0; j <= 8; j++) { const v = dir(bf - span * j / 8), f = j / 8; far.push([from[0] + (to[0] - from[0]) * f + v[0] * 4000, from[1] + (to[1] - from[1]) * f + v[1] * 4000]); }
    trace(l, [...m.border, ...far], true); l.fillStyle = pal.neighbour; l.fill();
    l.globalCompositeOperation = 'destination-out'; l.filter = `blur(${30 * S}px)`; l.strokeStyle = '#000'; l.lineWidth = 76;
    for (const [p, b] of [[from, bf], [to, bt]]) { const v = dir(b); trace(l, [[p[0] + v[0] * 24, p[1] + v[1] * 24], [p[0] + v[0] * 2600, p[1] + v[1] * 2600]]); l.stroke(); }
    stamp();
  } else if (m.border) { g.fillStyle = pal.neighbour; all(g); }

  // graticule
  const deg = (YT + YB) / m.k, step = [.1, .25, .5, 1, 2, 5, 10, 20].find((s) => m.h / m.k / s <= 7) || 30;
  const grid = () => {
    g.beginPath(); g.lineWidth = 1.3;
    const la = m.clat - YB / m.k, lo = m.clon - X / (m.k * m.cos);
    for (let v = Math.ceil(la / step) * step; v < la + deg; v += step) { const y = (m.clat - v) * m.k; g.moveTo(-X, y); g.lineTo(X, y); }
    for (let v = Math.ceil(lo / step) * step; v < lo + 2 * X / (m.k * m.cos); v += step) { const x = (v - m.clon) * m.cos * m.k; g.moveTo(x, -YT); g.lineTo(x, YB); }
    g.stroke();
  };
  g.strokeStyle = al(pal.line, .26); grid();
  g.fillStyle = al(pal.line, .72); g.font = `italic 21px ${SERIF}`; g.textAlign = 'left'; g.textBaseline = 'alphabetic';
  for (let v = Math.ceil((m.clat - 380 / m.k) / step) * step; v < m.clat + 380 / m.k; v += step) g.fillText(`${Math.abs(+v.toFixed(2))}° ${v < 0 ? 'S' : 'N'}`, -372, (m.clat - v) * m.k - 7);

  // the mapped land: a cut sheet of lighter paper with a hand-tinted edge
  g.save(); g.shadowColor = 'rgba(8,20,24,.62)'; g.shadowBlur = 30 * S; g.shadowOffsetX = 9 * S; g.shadowOffsetY = 16 * S; trace(g, m.land, true); g.fillStyle = pal.land; g.fill(); g.restore();
  g.save(); trace(g, m.land, true); g.clip();
  const sun = g.createLinearGradient(-300, -380, 300, 380); sun.addColorStop(0, 'rgba(255,255,255,.4)'); sun.addColorStop(.5, 'rgba(255,255,255,0)'); sun.addColorStop(1, 'rgba(120,80,30,.16)');
  g.fillStyle = sun; all(g); g.strokeStyle = al(pal.ink, .13); grid();
  g.filter = `blur(${9 * S}px)`; trace(g, m.land, true); g.strokeStyle = al(pal.band, .8); g.lineWidth = 46; g.stroke(); g.filter = 'none'; g.restore();
  if (m.coast || m.island) { trace(g, shore, closed); g.strokeStyle = pal.ink; g.lineWidth = 2.8; g.stroke(); }
  if (m.border) { trace(g, m.border); g.strokeStyle = al(pal.ink, .85); g.lineWidth = 2.6; g.setLineDash([13, 6, 3, 6]); g.stroke(); g.setLineDash([]); }

  // map lettering
  g.textAlign = 'center'; g.textBaseline = 'middle';
  for (const x of o.texts || []) {
    const p = m.pt(x.at), size = x.size || 34;
    g.save(); g.translate(p[0], p[1]); g.rotate((x.rotate || 0) * Math.PI / 180); g.font = `italic ${size}px ${SERIF}`; g.letterSpacing = `${size * .32}px`;
    g.fillStyle = x.on === 'land' ? al(pal.ink, .58) : al(pal.line, .88); g.fillText(x.text, 0, 0); g.restore();
  }

  // paper: mottling, grain, fibres and folds, all seeded
  const r = rng(71), tile = sheet(256, 256), tg = tile.getContext('2d'), im = tg.createImageData(256, 256);
  for (let i = 0; i < im.data.length; i += 4) { const v = 90 + r() * 150; im.data[i] = v; im.data[i + 1] = v; im.data[i + 2] = v; im.data[i + 3] = 255; }
  tg.putImageData(im, 0, 0);
  for (const [scale, a, mode] of [[19, .3, 'soft-light'], [5, .24, 'soft-light'], [.8, .2, 'multiply']]) {
    const p = g.createPattern(tile, 'repeat'); p.setTransform(new DOMMatrix().scale(scale)); g.globalAlpha = a; g.globalCompositeOperation = mode; g.fillStyle = p; all(g);
  }
  g.globalAlpha = 1; g.globalCompositeOperation = 'source-over'; g.lineWidth = .9;
  for (let i = 0; i < 900; i++) {
    const x = (r() * 2 - 1) * X, y = r() * (YT + YB) - YT, a = r() * 6.3, n = 8 + r() * 22;
    g.beginPath(); g.moveTo(x, y); g.quadraticCurveTo(x + Math.cos(a) * n, y + Math.sin(a) * n, x + Math.cos(a + .7) * n * 1.7, y + Math.sin(a + .7) * n * 1.7);
    g.strokeStyle = i % 2 ? 'rgba(255,250,232,.15)' : 'rgba(50,34,14,.12)'; g.stroke();
  }
  const fold = (x0, y0, x1, y1, rect) => {
    const gr = g.createLinearGradient(x0, y0, x1, y1);
    [[0, 'rgba(30,20,10,0)'], [.47, 'rgba(30,20,10,.17)'], [.5, 'rgba(255,250,235,.4)'], [.54, 'rgba(255,250,235,.12)'], [1, 'rgba(255,250,235,0)']].forEach((s) => gr.addColorStop(...s));
    g.fillStyle = gr; g.fillRect(...rect);
  };
  for (let x = -550; x <= X; x += 370) fold(x - 34, 0, x + 34, 0, [x - 34, -YT, 68, YT + YB]);
  for (let y = -990; y <= YB; y += 500) fold(0, y - 34, 0, y + 34, [-X, y - 34, 2 * X, 68]);
  return base;
}

// screen-space frame: graduated atlas border, vignette, a calmer ground under the captions
function border(pal) {
  const c = sheet(W, H), g = c.getContext('2d');
  const v = g.createRadialGradient(490, 760, 480, 540, 900, 1250); v.addColorStop(0, 'rgba(8,18,22,0)'); v.addColorStop(1, 'rgba(8,18,22,.52)'); g.fillStyle = v; g.fillRect(0, 0, W, H);
  const b = g.createLinearGradient(0, 1090, 0, 1500); b.addColorStop(0, 'rgba(8,18,22,0)'); b.addColorStop(1, 'rgba(8,18,22,.34)'); g.fillStyle = b; g.fillRect(0, 1090, W, H - 1090);
  g.fillStyle = pal.land; g.beginPath(); g.rect(0, 0, W, H); g.rect(36, 36, W - 72, H - 72); g.fill('evenodd');
  g.fillStyle = pal.ink;
  for (let x = 0; x < W; x += 120) { g.fillRect(x, 14, 60, 11); g.fillRect(x, H - 25, 60, 11); }
  for (let y = 0; y < H; y += 120) { g.fillRect(14, y, 11, 60); g.fillRect(W - 25, y, 11, 60); }
  g.strokeStyle = pal.ink; g.lineWidth = 1.5; g.strokeRect(14, 14, W - 28, H - 28); g.strokeRect(25, 25, W - 50, H - 50); g.lineWidth = 3; g.strokeRect(37, 37, W - 74, H - 74);
  return c;
}

function compass(g, [x, y], pal, swing) {
  const r = 82; g.save(); g.translate(x, y); g.fillStyle = al(pal.ink, .2); g.strokeStyle = pal.line;
  g.beginPath(); g.arc(0, 0, r, 0, 7); g.fill(); g.lineWidth = 2.4; g.stroke(); g.beginPath(); g.arc(0, 0, r * .88, 0, 7); g.lineWidth = 1.2; g.stroke();
  g.beginPath(); for (let i = 0; i < 72; i++) { const a = i * Math.PI / 36, q = i % 2 ? .92 : .88; g.moveTo(Math.sin(a) * r * q, Math.cos(a) * r * q); g.lineTo(Math.sin(a) * r, Math.cos(a) * r); } g.stroke();
  g.fillStyle = pal.line; g.font = `bold 30px ${SERIF}`; g.textAlign = 'center'; g.textBaseline = 'alphabetic'; g.fillText('N', 0, -r - 10);
  g.rotate(swing);
  for (const i of [1, 3, 5, 7, 2, 4, 6, 0]) {
    const a = i * Math.PI / 4, n = r * (i % 2 ? .56 : .98), q = r * .2;
    for (const side of [-1, 1]) {
      g.beginPath(); g.moveTo(0, 0); g.lineTo(Math.sin(a) * n, -Math.cos(a) * n); g.lineTo(Math.sin(a + side * Math.PI / 4) * q, -Math.cos(a + side * Math.PI / 4) * q); g.closePath();
      g.fillStyle = i === 0 ? (side < 0 ? pal.route : al(pal.route, .78)) : side < 0 ? pal.card : pal.ink; g.fill(); g.strokeStyle = al(pal.ink, .7); g.lineWidth = 1; g.stroke();
    }
  }
  g.beginPath(); g.arc(0, 0, 7, 0, 7); g.fillStyle = pal.card; g.fill(); g.stroke(); g.restore();
}

// the open water or empty land farthest from the outline and the stops
function quietSpot(m, g) {
  let best = [-290, 250], score = -1; const shape = new Path2D(); m.land.forEach((p, i) => (i ? shape.lineTo(...p) : shape.moveTo(...p))); shape.closePath();
  for (let x = -290; x <= 290; x += 58) for (let y = -270; y <= 270; y += 54) {
    if (g.isPointInPath(shape, x, y)) continue;
    const d = Math.min(...m.land.map((p) => Math.hypot(p[0] - x, p[1] - y)), ...m.path.map((p) => Math.hypot(p[0] - x, p[1] - y)));
    if (d > score) { score = d; best = [x, y]; }
  }
  return best;
}

export default function ({ THREE, P, back, rng, clamp01 }) {
  let current = null;  // { m, reached, view }: later beats go on with the same map, route and camera

  function open(o) {
    const own = !!o.outline; o = own ? o : { ...DEFAULT_MAP, ...o };
    const pal = { ...(THEMES[o.theme] || THEMES.atlas), ...o.colors }, m = geography(o), probe = sheet(1, 1).getContext('2d');
    m.pal = pal; m.base = bake(m, o, pal, rng); m.frame = border(pal);
    m.rose = o.rose === false ? null : o.rose ? m.pt(o.rose) : quietSpot(m, probe);
    m.credit = [o.source && `Map data: ${o.source}`, 'Illustrative route'].filter(Boolean).join('  ·  ');
    for (const s of m.stops) {
      const [lo, la] = s.at; s.note ??= `${Math.abs(la).toFixed(2)}° ${la < 0 ? 'S' : 'N'}, ${Math.abs(lo).toFixed(2)}° ${lo < 0 ? 'W' : 'E'}`;
      s.w = Math.max(fit(probe, s.name, 'bold', 58, 250), s.note ? fit(probe, s.note, 'italic', 27, 250) : 0) + 54;
    }
    return { m, reached: 0, view: null };
  }

  P.routes = (s, ctx) => {
    if (s.map || !current) current = open(s.map || {});
    const { m, reached } = current, pal = m.pal, canvas = ctx.canvas(), g = canvas.getContext('2d', { alpha: false });
    const top = s.title ? 410 : BOX.t, to = Math.min(m.stops.length, Math.max(reached, s.to ?? reached)), from = Math.max(1, reached), at = s.at ?? .5, opening = !current.view;

    // camera: map point (x, y) sits at screen point (ax, ay) at zoom z
    const hold = (v) => {  // never past the edge of the printed sheet
      const z = Math.min(2.2, Math.max(.8, v.z)), c = (n, a, b) => Math.min(Math.max(n, a), b);
      return { ...v, z, x: c(v.x, -X + 70 + v.ax / z, X - 70 - (W - v.ax) / z), y: c(v.y, -YT + 70 + v.ay / z, YB - 70 - (H - v.ay) / z) };
    };
    const target = (v) => {
      if (Array.isArray(v?.at)) { const p = m.pt(v.at); return hold({ x: p[0], y: p[1], z: v.zoom || 1.4, ax: 477, ay: (top + 1050) / 2 }); }
      const pts = (Array.isArray(v) ? v : []).map((i) => m.stops[i - 1]).filter(Boolean).map((q) => q.p);
      if (!pts.length) return hold({ x: 0, y: 0, z: Math.min(1.05, (1035 - top) / m.h, 740 / m.w), ax: 477, ay: (top + 1080) / 2 });
      const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]), x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
      const z = Math.min(pts.length > 1 ? 1.8 : 1.7, 385 / Math.max(1, x1 - x0), (920 - top) / Math.max(1, y1 - y0));  // room for pins above and name cards beside
      return hold({ x: (x0 + x1) / 2, y: (y0 + y1) / 2, z, ax: 367, ay: (top + 1180) / 2 });
    };
    const keys = (s.view && s.view.length ? s.view : ['all']).map(target);
    if (!opening) keys.unshift(current.view); else if (keys.length < 2) keys.unshift(hold({ ...keys[0], z: keys[0].z * 1.12 }));
    const last = keys[keys.length - 1];
    current = { m, reached: to, view: last };

    const matrix = (v) => { const c = Math.cos(TILT) * v.z, n = Math.sin(TILT) * v.z; return [c, n, -n, c, v.ax - c * v.x + n * v.y, v.ay - n * v.x - c * v.y]; };
    const put = (M, p) => [M[0] * p[0] + M[2] * p[1] + M[4], M[1] * p[0] + M[3] * p[1] + M[5]];
    const camera = (t, d) => {
      const n = keys.length - 1, u = clamp01(t / (d * .95)) * n, i = Math.min(n - 1, Math.floor(u)), f = smooth(u - i), a = keys[i], b = keys[i + 1], mix = (k) => a[k] + (b[k] - a[k]) * f;
      return { x: mix('x'), y: mix('y'), ax: mix('ax'), ay: mix('ay'), z: a.z * Math.pow(b.z / a.z, f) * (1 + .012 * Math.sin(Math.PI * clamp01(t / d))) };  // a breath that is zero at both cuts
    };
    const sides = m.stops.map((q) => q.side || (put(matrix(last), q.p)[0] + 46 + q.w > BOX.r ? 'left' : 'right'));
    const route = (M, a, b) => {  // the part of the route between two running lengths
      g.beginPath(); let on = false;
      for (let i = 1; i < m.path.length; i++) {
        const p = m.path[i - 1], q = m.path[i]; if (q[2] <= a || p[2] >= b || q[2] === p[2]) continue;
        const cut = (n) => { const f = clamp01((n - p[2]) / (q[2] - p[2])); return put(M, [p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f]); };
        if (!on) { g.moveTo(...cut(a)); on = true; } g.lineTo(...cut(b));
      }
    };
    const shadow = (blur, y, a = .45) => { g.shadowColor = `rgba(15,12,8,${a})`; g.shadowBlur = blur; g.shadowOffsetY = y; };

    function card(q, side, p, age) {
      const out = Math.max(BOX.l - p[0], p[0] - BOX.r, top - p[1], p[1] - BOX.b, 0), k = smooth((age - .12) / .4), h = q.note ? 112 : 84;
      if (k <= 0 || out >= 50) return;
      const x = Math.min(Math.max(side === 'left' ? p[0] - 46 - q.w : p[0] + 46, BOX.l), BOX.r - q.w), y = Math.min(Math.max(p[1] - 62 - h / 2, top), 1060 - h), w = q.w * k, x0 = side === 'left' ? x + q.w - w : x;
      g.save(); g.globalAlpha = 1 - out / 50; g.save(); shadow(20, 8); g.fillStyle = pal.card; g.fillRect(x0, y, w, h); g.restore();
      g.beginPath(); g.rect(x0, y, w, h); g.clip();
      g.fillStyle = pal.route; g.fillRect(side === 'left' ? x + q.w - 9 : x, y, 9, h); g.strokeStyle = al(pal.ink, .3); g.lineWidth = 1.5; g.strokeRect(x0 + 5, y + 5, w - 10, h - 10);
      const tx = x + (side === 'left' ? 22 : 30); g.textAlign = 'left'; g.textBaseline = 'alphabetic'; g.fillStyle = pal.ink; fit(g, q.name, 'bold', 58, 250); g.fillText(q.name, tx, y + 60);
      if (q.note) { g.fillStyle = al(pal.ink, .8); fit(g, q.note, 'italic', 27, 250); g.fillText(q.note, tx, y + 93); }
      g.restore();
    }
    function pin(n, p, age, live) {
      const ring = (age % 1.7) / 1.7;
      if (live) { g.beginPath(); g.ellipse(p[0], p[1], 14 + 70 * ring, (14 + 70 * ring) * .72, 0, 0, 7); g.strokeStyle = al(pal.route, .85 * (1 - ring)); g.lineWidth = 7 * (1 - ring) + 1; g.stroke(); }
      const k = Math.max(.001, back(age / .42)), lift = 80 * Math.pow(1 - clamp01(age / .26), 2);
      g.save(); g.translate(p[0], p[1]); g.save(); g.scale(k, k); g.beginPath(); g.ellipse(15, 0, 30, 9, -.2, 0, 7); g.filter = 'blur(5px)'; g.fillStyle = 'rgba(15,12,8,.5)'; g.fill(); g.restore();
      g.translate(0, -lift); g.scale(k, k); g.beginPath(); g.moveTo(0, 0); g.bezierCurveTo(-7, -24, -35, -38, -35, -64); g.arc(0, -64, 35, Math.PI, 0); g.bezierCurveTo(35, -38, 7, -24, 0, 0);
      g.fillStyle = pal.route; g.fill(); const sh = g.createLinearGradient(-35, -99, 35, -20); sh.addColorStop(0, 'rgba(255,255,255,.35)'); sh.addColorStop(.5, 'rgba(255,255,255,0)'); sh.addColorStop(1, 'rgba(40,0,0,.35)'); g.fillStyle = sh; g.fill();
      g.strokeStyle = pal.card; g.lineWidth = 3; g.stroke(); g.beginPath(); g.arc(0, -64, 23, 0, 7); g.fillStyle = pal.card; g.fill();
      g.fillStyle = pal.ink; g.font = `bold 31px ${SERIF}`; g.textAlign = 'center'; g.textBaseline = 'alphabetic'; g.fillText(String(n), 0, -54); g.restore();
    }
    function cartouche(t, d) {
      const k = Math.min(back((t - .1) / .5), smooth((d - t) / .28)); if (t <= .1 || k <= 0) return;
      const tw = fit(g, s.title, 'bold', 84, 640); g.save(); g.letterSpacing = '5px'; const kw = s.kicker ? fit(g, s.kicker, 'normal', 27, 640) : 0; g.restore();
      const w = Math.max(tw, kw) + 104, x = 477 - w / 2, y = 266 - (1 - k) * 190;
      g.save(); g.globalAlpha = clamp01(k * 1.6); g.save(); shadow(34, 14, .55); g.fillStyle = pal.card; g.fillRect(x, y, w, 136); g.restore();
      g.strokeStyle = pal.ink; g.lineWidth = 3; g.strokeRect(x + 8, y + 8, w - 16, 120); g.lineWidth = 1; g.strokeRect(x + 14, y + 14, w - 28, 108);
      g.fillStyle = pal.route; for (const q of [x + 11, x + w - 11]) { g.save(); g.translate(q, y + 68); g.rotate(Math.PI / 4); g.fillRect(-8, -8, 16, 16); g.restore(); }
      g.textAlign = 'center'; g.textBaseline = 'alphabetic';
      if (s.kicker) { g.save(); g.letterSpacing = '5px'; fit(g, s.kicker, 'normal', 27, 640); g.fillText(s.kicker, 479, y + 43); g.restore(); }
      g.fillStyle = pal.ink; fit(g, s.title, 'bold', 84, 640); g.fillText(s.title, 477, y + (s.kicker ? 111 : 96)); g.restore();
    }

    return {
      group: new THREE.Group(), bg: pal.sea, labels: [], cam: () => [[0, 0, 5], [0, 0, 0]],
      update(t, d) {
        canvas.style.display = 'block';
        const M = matrix(camera(t, d)), sd = m.sd, t0 = reached ? .25 : at + .5, t1 = Math.max(t0 + .4, d * .72), a = sd[from - 1] || 0, b = to ? sd[to - 1] : 0, span = b - a || 1;
        const now = to > from ? a + (b - a) * smooth((t - t0) / (t1 - t0)) : b;
        const born = (i) => (i < reached ? -9 : i === 0 ? at : t0 + (t1 - t0) * unsmooth((sd[i] - a) / span));
        g.setTransform(1, 0, 0, 1, 0, 0); g.fillStyle = pal.sea; g.fillRect(0, 0, W, H);
        g.setTransform(...M); g.imageSmoothingQuality = 'high'; g.drawImage(m.base, -X, -YT, 2 * X, YT + YB);
        if (m.rose) compass(g, m.rose, pal, opening ? .9 * Math.exp(-2.3 * t) * Math.cos(5.5 * t) : 0);
        g.setTransform(1, 0, 0, 1, 0, 0); g.drawImage(m.frame, 0, 0); g.lineCap = g.lineJoin = 'round';
        if (to > from && now < b && t > at) { route(M, now, b); g.setLineDash([1, 20]); g.strokeStyle = al(pal.route, .6); g.lineWidth = 6; g.stroke(); g.setLineDash([]); }
        if (now > 0) {
          g.save(); shadow(9, 6, .5); route(M, 0, now); g.strokeStyle = pal.route; g.lineWidth = 12; g.stroke(); g.restore();
          if (now < b) {  // the travelling head of the line
            const i = Math.max(1, m.path.findIndex((p) => p[2] >= now)), p = m.path[i - 1], q = m.path[i], f = clamp01((now - p[2]) / (q[2] - p[2] || 1)), h = put(M, [p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f]);
            g.save(); shadow(12, 6); g.beginPath(); g.arc(h[0], h[1], 18, 0, 7); g.fillStyle = pal.card; g.fill(); g.restore(); g.beginPath(); g.arc(h[0], h[1], 11, 0, 7); g.fillStyle = pal.route; g.fill();
          }
        }
        const shown = m.stops.slice(0, to).map((q, i) => ({ q, i, p: put(M, q.p), age: t - born(i) })).filter((o) => o.age > 0);
        for (const o of shown) card(o.q, sides[o.i], o.p, o.age);
        for (const o of shown) pin(o.i + 1, o.p, o.age, o === shown[shown.length - 1] && now >= b);
        if (s.title) cartouche(t, d);
        const cw = fit(g, m.credit, 'italic', 26, 720) + 28; g.fillStyle = al(pal.card, .93); g.fillRect(BOX.l, 1070, cw, 38); g.fillStyle = pal.ink; g.textAlign = 'left'; g.textBaseline = 'alphabetic'; g.fillText(m.credit, BOX.l + 14, 1097);
      },
    };
  };
}
