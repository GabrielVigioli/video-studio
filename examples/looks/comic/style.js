// "comic" look: one live comic panel per beat, drawn on a 2D canvas (ink, halftone, balloons, sound words).
// The picture is a pure function of (t, d), so seeking is exact. Options: GUIDE.md.
export default function ({ THREE, P, ease, back, rng, clamp01 }) {
  const W = 1080, H = 1920, CX = 478, CY = 685, INK = '#15101f', PAPER = '#fff6e3';
  const SAFE = { l: 95, r: 860, t: 260, b: 1110 };
  const FONT = '"Segoe UI Black", "Arial Black", Impact, sans-serif';
  const lerp = (a, b, k) => a + (b - a) * k;
  const clamp = (x, a, b) => a > b ? (a + b) / 2 : Math.min(b, Math.max(a, x));
  const mix = (a, b, k) => { const o = {}; for (const n in a) o[n] = lerp(a[n], b[n], k); return o; };
  const sec = (v, d) => typeof v === 'string' && v.endsWith('%') ? parseFloat(v) / 100 * d : Number(v) || 0;  // 1.2 = seconds, "40%" = share of the beat
  const sheet = (w, h) => { const c = document.createElement('canvas'); c.width = w; c.height = h; return [c, c.getContext('2d')]; };

  const SETS = {
    day: { wall: '#ffd02e', stripe: '#ffdc5e', dots: '#ff9f1c', trim: '#ff5a3c', floorA: '#ff6f4d', floorB: '#ffe8c4', sky: '#59d0ff', frame: '#fffaf0' },
    night: { wall: '#4a35b0', stripe: '#523dbd', dots: '#2a1a75', trim: '#2c1f7a', floorA: '#2b2275', floorB: '#5a46c4', sky: '#151048', frame: '#8f7cf0' },
    burst: { wall: '#ff2f4f', stripe: '#ff7a1a', dots: '#ffd23a', trim: '#7d1147', floorA: '#8d1550', floorB: '#b01f5c', sky: '', frame: '' },
  };

  // ---------- acting: a mood is a face, a pose is two hand targets (from the hips) plus the body ----------
  const mood = (o) => ({ brow: 0, raise: 4, open: 1, squint: 0, pupil: 1, mw: 50, curve: .4, gape: 0, teeth: 0, skew: 0, blush: .35, sweat: 0, drool: 0, rumble: 0, ...o });
  const MOODS = {
    happy: mood({ curve: 1, gape: .45, squint: .2, blush: .8 }),
    proud: mood({ brow: .16, raise: 10, open: .74, squint: .28, mw: 62, curve: 1, gape: .4, blush: .9 }),
    sneaky: mood({ brow: .34, raise: -4, open: .6, squint: .32, mw: 60, curve: .9, skew: 14 }),
    stern: mood({ brow: .42, raise: -12, open: .66, squint: .16, pupil: .85, mw: 36, curve: -.7, blush: 0 }),
    angry: mood({ brow: .62, raise: -18, open: .8, squint: .2, pupil: .65, mw: 58, curve: -.9, gape: .5, teeth: .5, blush: .9 }),
    hungry: mood({ brow: -.34, raise: 16, open: 1.08, pupil: 1.55, mw: 46, curve: .7, gape: .35, drool: 1, rumble: 1 }),
    shock: mood({ brow: -.4, raise: 30, open: 1.18, pupil: .45, mw: 42, curve: -.3, gape: 1, sweat: 1, blush: 0 }),
    sheepish: mood({ brow: -.48, raise: 12, open: .86, squint: .26, pupil: .85, mw: 64, curve: .75, gape: .34, teeth: 1, blush: 1, sweat: 1 }),
    sad: mood({ brow: -.55, raise: 6, open: .72, pupil: 1.2, mw: 40, curve: -1 }),
    sleepy: mood({ brow: -.12, raise: -2, open: .26, mw: 30, curve: -.2, gape: .12 }),
  };
  const pose = (lx, ly, rx, ry, crouch = 0, lean = 0) => ({ lx, ly, rx, ry, crouch, lean });
  const POSES = {
    rest: pose(-172, -72, 172, -72), hips: pose(-124, -70, 124, -70, 0, -.02), present: pose(-124, -70, 238, -262, 0, -.05),
    cheer: pose(-186, -392, 186, -392, -14), belly: pose(-52, -82, 58, -78, 14, .04), reach: pose(-52, -82, 272, -226, 10, .12),
    shrug: pose(-206, -232, 206, -232, 8), think: pose(-60, -70, 66, -168, 4, .05), duck: pose(-92, -330, 92, -330, 46, .02),
  };

  // ---------- ink helpers ----------
  const inked = (g, path, fill, lw = 9) => { g.fillStyle = fill; g.fill(path); g.strokeStyle = INK; g.lineWidth = lw; g.stroke(path); };
  const path = (f) => { const p = new Path2D(); f(p); return p; };
  const oval = (x, y, rx, ry = rx, rot = 0) => path((p) => p.ellipse(x, y, rx, Math.max(.1, ry), rot, 0, Math.PI * 2));
  const box = (x, y, w, h, r = 0) => path((p) => p.roundRect(x, y, w, h, r));
  const poly = (pts) => path((p) => { pts.forEach(([x, y], i) => i ? p.lineTo(x, y) : p.moveTo(x, y)); p.closePath(); });
  const star = (n, rx, ry, inner, rot = -Math.PI / 2, jag = 0) => poly(Array.from({ length: n * 2 }, (_, i) => {
    const k = i % 2 ? inner : 1 + jag * Math.sin(i * 2.7), a = rot + i * Math.PI / n; return [Math.cos(a) * rx * k, Math.sin(a) * ry * k];
  }));
  function dots(color, s = 16, r = 4) {  // repeating 45 degree halftone tile
    const [c, g] = sheet(s, s); g.fillStyle = color;
    for (const [x, y] of [[0, 0], [s, 0], [0, s], [s, s], [s / 2, s / 2]]) { g.beginPath(); g.arc(x, y, r, 0, 7); g.fill(); }
    return c;
  }
  function halftone(g, color, w, h, f, step = 28) {  // dots whose size follows f(u, v) in 0..1
    g.fillStyle = color; g.beginPath();
    for (let y = 0, j = 0; y < h + step; y += step / 2, j++) for (let x = (j % 2) * step / 2; x < w + step; x += step) {
      const r = clamp01(f(x / w, y / h)) * step * .5; if (r > .7) { g.moveTo(x + r, y); g.arc(x, y, r, 0, 7); }
    }
    g.fill();
  }
  function limb(g, pts, w, color) {
    const p = path((q) => { q.moveTo(pts[0], pts[1]); q.quadraticCurveTo(...pts.slice(2)); });
    g.strokeStyle = INK; g.lineWidth = w + 16; g.stroke(p); g.strokeStyle = color; g.lineWidth = w; g.stroke(p);
  }
  const drop = (x, y, s) => path((p) => { p.moveTo(x, y - s * 1.7); p.bezierCurveTo(x + s * .3, y - s * .7, x + s, y - s * .3, x + s, y + s * .2); p.arc(x, y + s * .2, s, 0, Math.PI); p.bezierCurveTo(x - s, y - s * .3, x - s * .3, y - s * .7, x, y - s * 1.7); });

  // ---------- backdrop, painted once per beat with a 40 px bleed for shakes ----------
  function backdrop(kind, c) {
    const [cv, g] = sheet(W + 80, H + 80), w = W + 80, h = H + 80, fy = 1010;
    g.lineJoin = g.lineCap = 'round';
    if (kind === 'burst') halftone(g, c.dots, w, fy + 40, (x, y) => Math.hypot((x - .46) * 1.1, (y - .62) * 1.3) * 1.15 - .2);  // dots grow towards the edges
    g.translate(40, 40);
    if (kind !== 'burst') {
      g.fillStyle = c.wall; g.fillRect(-40, -40, w, h); g.fillStyle = c.stripe; for (let x = -40; x < w; x += 116) g.fillRect(x, -40, 58, fy + 40);
      g.save(); g.translate(-40, -40); halftone(g, c.dots, w, fy + 40, (x, y) => Math.max(.92 - y * 1.9, (y - .62) * 1.5 - x * .25)); g.restore();
      // window
      inked(g, box(512, 292, 352, 500, 18), c.frame, 11); inked(g, box(542, 322, 292, 440, 8), c.sky, 8);
      g.save(); g.clip(box(542, 322, 292, 440, 8));
      if (kind === 'night') {
        inked(g, oval(706, 470, 104), '#fff3b0', 8); g.fillStyle = '#f0d98a'; for (const [x, y, r] of [[670, 440, 20], [738, 500, 28], [722, 420, 11], [676, 520, 13]]) { g.beginPath(); g.arc(x, y, r, 0, 7); g.fill(); }
        const r = rng(7); g.fillStyle = '#fff'; for (let i = 0; i < 26; i++) { g.beginPath(); g.arc(550 + r() * 280, 330 + r() * 420, 1.5 + r() * 3, 0, 7); g.fill(); }
      } else {
        inked(g, oval(600, 372, 46), '#fff08a', 7);
        for (const [x, y, k] of [[720, 420, 1], [610, 610, .8], [800, 560, .7]]) { const cl = path((p) => { for (const [a, b, r] of [[-44, 0, 30], [0, -16, 42], [46, 0, 32]]) p.addPath(oval(x + a * k, y + b * k, r * k)); }); g.strokeStyle = INK; g.lineWidth = 12; g.stroke(cl); g.fillStyle = '#fff'; g.fill(cl); }
      }
      g.restore();
      // shelf and jars, in the part of the frame the Shorts title covers
      const jar = ['#ff5a7a', '#31c6b4', '#fff0c9', '#8f6bff', '#ff9a3d'];
      for (let i = 0, x = -10; x < W; i++, x += 132) { const jh = 92 + (i * 37) % 52; inked(g, box(x, 196 - jh, 92, jh, 20), jar[i % 5], 8); inked(g, box(x + 8, 180 - jh, 76, 24, 8), PAPER, 7); g.fillStyle = 'rgba(255,255,255,.5)'; g.fill(box(x + 14, 216 - jh, 12, jh - 46, 6)); }
      inked(g, box(-60, 196, w + 60, 32), c.trim, 9);
    }
    // floor: checker tiles in true perspective
    g.save(); g.beginPath(); g.rect(-40, fy, w, h); g.clip(); g.fillStyle = c.floorB; g.fillRect(-40, fy, w, h); g.fillStyle = c.floorA;
    const at = (X, z) => [CX + X / z, 700 + 1260 / z];
    for (let i = 0; i < 10; i++) for (let j = -12; j < 12; j++) if ((i + j) & 1) { const z0 = .9 + i * .42, z1 = z0 + .42; g.fill(poly([at(j * 270, z0), at(j * 270 + 270, z0), at(j * 270 + 270, z1), at(j * 270, z1)])); }
    g.translate(-40, fy); halftone(g, 'rgba(21,16,31,.20)', w, h - fy, (x, y) => y * 1.15 - .1, 24); g.restore();
    inked(g, box(-60, fy - 34, w + 60, 38), c.trim, 9);
    return cv;
  }

  // ---------- props: origin at the middle of the base, 1 unit = 1 px at size 1 ----------
  const label = (g, text, w, size, color) => { g.font = `italic 900 ${size}px ${FONT}`; const m = g.measureText(text).width; if (m > w) g.font = `italic 900 ${size * w / m}px ${FONT}`; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillStyle = color; g.fillText(text, 0, 0); };
  function cookie(g, p, t) {  // centred on the origin
    const R = 74, n = p.bites || 0, body = poly(Array.from({ length: 96 }, (_, i) => {
      const a = i / 96 * Math.PI * 2; let r = R + Math.sin(a * 7) * 1.5;
      for (let b = 0; b < n; b++) { let q = a - (5.5 - b * .95); q = Math.atan2(Math.sin(q), Math.cos(q)); if (Math.abs(q) < .5) r = Math.min(r, R * (1 - .46 * Math.cos(q * Math.PI)) + Math.abs(Math.sin(q * 11)) * 5); }
      return [Math.cos(a) * r, Math.sin(a) * r];
    }));
    g.fillStyle = '#e9a44c'; g.fill(body); g.save(); g.clip(body); g.fillStyle = '#c47a2c'; g.fill(path((q) => { q.rect(-99, -99, 198, 198); q.addPath(oval(-11, -12, R)); }), 'evenodd');
    for (const [x, y, r] of [[-34, -26, 14], [16, -38, 11], [34, 6, 15], [-8, 8, 12], [-38, 28, 11], [12, 42, 13]]) { g.fillStyle = '#4a2113'; g.fill(oval(x, y, r, r * .85, x)); g.fillStyle = 'rgba(255,255,255,.35)'; g.fill(oval(x - 3, y - 4, r * .3)); }
    g.restore(); g.strokeStyle = INK; g.lineWidth = 9; g.stroke(body);
    if (p.shine) for (let i = 0; i < 4; i++) { const k = Math.max(0, Math.sin(t * 3.4 + i * 1.9)), a = i * 1.7 - 2.3; g.save(); g.translate(Math.cos(a) * 106, Math.sin(a) * 88); g.scale(k, k); inked(g, star(4, 25, 25, .3), '#fff9c9', 6); g.restore(); }
  }
  const PROPS = {
    table(g) {
      for (const s of [-1, 1]) inked(g, poly([[s * 74, -170], [s * 100, -170], [s * 112, 0], [s * 88, 0]]), '#b8602c');
      inked(g, path((p) => { p.moveTo(-116, -186); p.lineTo(116, -186); p.lineTo(120, -128); for (let i = 0; i < 4; i++) p.quadraticCurveTo(90 - i * 60, -84, 60 - i * 60, -128); p.closePath(); }), '#fff');
      inked(g, box(-130, -204, 260, 34, 12), '#ff4f6a');
    },
    cookie(g, p, t) { g.translate(0, -72); g.rotate(Math.sin(t * 2.2) * .03 - .1); cookie(g, p, t); },
    box(g, p) {
      inked(g, box(-100, -160, 200, 160, 8), p.color || '#ff5a7a'); inked(g, box(-22, -160, 44, 160), p.color2 || '#ffe14d', 7); inked(g, box(-114, -196, 228, 48, 10), p.color || '#ff5a7a');
      for (const s of [-1, 1]) inked(g, oval(s * 34, -214, 34, 20, s * -.4), p.color2 || '#ffe14d', 7);
    },
    sign(g, p) { inked(g, box(-12, -200, 24, 200), '#b8602c'); g.translate(0, -230); g.rotate(-.03); inked(g, box(-150, -62, 300, 124, 14), p.color || '#fff0c9', 10); label(g, p.text || '', 262, 66, INK); },
    clock(g, p, t, d) {  // origin at its centre
      const [a, b] = p.hours || [9, 10], h = lerp(a, b, ease(t / d * 1.25));
      inked(g, oval(0, 0, 72), p.color || '#ff5a7a', 10); inked(g, oval(0, 0, 56), PAPER, 6); g.strokeStyle = INK;
      for (let i = 0; i < 12; i++) { const q = i * Math.PI / 6; g.lineWidth = i % 3 ? 4 : 8; g.beginPath(); g.moveTo(Math.sin(q) * 44, Math.cos(q) * 44); g.lineTo(Math.sin(q) * 49, Math.cos(q) * 49); g.stroke(); }
      for (const [q, l, w] of [[h / 12, 27, 11], [h, 40, 7]]) { g.lineWidth = w; g.beginPath(); g.moveTo(0, 0); g.lineTo(Math.sin(q * Math.PI * 2) * l, -Math.cos(q * Math.PI * 2) * l); g.stroke(); }
    },
    cage(g, p, t, d, front) {
      const w = (p.w || 240) / 2, h = p.h || 260, ry = w * .17, sh = -h * .55, steel = front ? '#e9f0fb' : '#9fb0cf';
      const line = (q, lw) => { g.strokeStyle = INK; g.lineWidth = lw + 12; g.stroke(q); g.strokeStyle = steel; g.lineWidth = lw; g.stroke(q); };
      if (!front && p.rope) { const q = path((r) => { r.moveTo(0, -h); r.lineTo(0, -2200); }); g.strokeStyle = INK; g.lineWidth = 20; g.stroke(q); g.strokeStyle = '#f2c27a'; g.lineWidth = 9; g.stroke(q); }
      const n = w > 200 ? 7 : 5;
      for (let i = 0; i < n; i++) { const a = front ? Math.PI * i / (n - 1) : Math.PI * (1 + (i + .5) / n), x = Math.cos(a) * w, y = Math.sin(a) * ry; line(path((q) => { q.moveTo(x, y); q.lineTo(x, sh + y); q.quadraticCurveTo(x, -h * .95, 0, -h); }), 9); }
      for (const y of [sh, 0]) line(path((q) => q.ellipse(0, y, w, ry, 0, front ? 0 : Math.PI, front ? Math.PI : Math.PI * 2)), y ? 10 : 17);
      if (front) { inked(g, oval(0, -h, 26, 18), '#ffcf33', 8); inked(g, oval(0, -h - 30, 16), '#ffcf33', 8); }
    },
  };
  function withProp(g, p, t, d, front) {
    const u = t - sec(p.at, d); let k = 1, dy = 0;
    if (p.enter === 'pop') k = back(u / .4);
    if (p.enter === 'lower') dy = -700 * (1 - ease(u / .9));
    if (p.enter === 'drop') dy = u < .16 ? -1300 * (1 - clamp01(u / .16) ** 2) : -Math.abs(Math.sin((u - .16) * 15)) * 36 * Math.exp((.16 - u) * 7);
    if (k < .01) return;
    const x = p.x ?? CX, y = p.y ?? 1085, s = (p.size || 1) * k;
    g.save(); g.translate(x, y + dy); if (p.rope) { g.translate(0, -y - 60); g.rotate(Math.sin(t * 2) * .016); g.translate(0, y + 60); }
    g.rotate((p.rot || 0) * Math.PI / 180); g.scale(s, s); PROPS[p.kind](g, p, t, d, front); g.restore();
  }

  // ---------- the hero: a pear-shaped critter with rubber-hose limbs; origin on the ground between the shoes ----------
  const PEAR = path((p) => { p.moveTo(0, -400); p.bezierCurveTo(96, -400, 120, -312, 128, -236); p.bezierCurveTo(176, -140, 166, 0, 0, 0); p.bezierCurveTo(-166, 0, -176, -140, -128, -236); p.bezierCurveTo(-120, -312, -96, -400, 0, -400); });
  const shifted = (x, y) => path((p) => { p.rect(-300, -600, 600, 800); p.addPath(PEAR, new DOMMatrix([1, 0, 0, 1, x, y])); });
  const SHADE = shifted(-24, -14), TONE = shifted(-58, -30);
  function drawHero(g, h, st, t, tone, held) {  // returns the head top in canvas pixels, for balloon tails
    const C = { body: '#19c8b6', belly: '#e2ffe9', accent: '#ff8d2b', shoes: '#ff3558', ...h.colors }, hip = -100 + st.crouch;
    g.save(); g.translate(st.x, h.y); g.scale(h.flip ? -h.size : h.size, h.size);
    g.fillStyle = 'rgba(21,16,31,.34)'; g.fill(oval(0, 2, 170 * (1 - st.hop / 260), 20)); g.translate(0, -st.hop);
    const wag = Math.sin(t * 5.2);  // tail, legs, shoes
    limb(g, [-92, hip - 40, -176, hip + 6, -178 + wag * 8, hip - 84 - wag * 14], 25, C.body); inked(g, oval(-178 + wag * 8, hip - 100 - wag * 14, 25, 30, wag * .2), C.accent, 8);
    for (const s of [-1, 1]) {
      limb(g, [s * 50, hip - 20, s * (72 + Math.max(0, st.crouch)), hip / 2 - 8, s * 64, -26], 27, C.body);
      inked(g, path((p) => { p.moveTo(s * 40, -6); p.lineTo(s * 40, -44); p.quadraticCurveTo(s * 70, -60, s * 86, -40); p.quadraticCurveTo(s * 126, -38, s * 124, -6); p.closePath(); }), C.shoes, 8); inked(g, box(s > 0 ? 34 : -128, -12, 94, 16, 8), '#fff', 7);
    }
    const sq = st.kick * -.07 + Math.sin(t * 3.2) * .012;
    g.translate(0, hip); g.rotate(st.lean + Math.sin(t * 1.7) * .012); g.scale(1 + sq, 1 - sq);
    for (const s of [-1, 1]) { inked(g, path((p) => { p.moveTo(s * 34, -380); p.quadraticCurveTo(s * 54, -446, s * 104, -452); p.quadraticCurveTo(s * 118, -396, s * 88, -344); p.closePath(); }), C.accent, 9); }
    g.fillStyle = C.body; g.fill(PEAR); g.save(); g.clip(PEAR);
    g.fillStyle = tone; g.fill(TONE, 'evenodd'); g.fillStyle = 'rgba(24,16,92,.26)'; g.fill(SHADE, 'evenodd'); g.fillStyle = 'rgba(255,255,255,.4)'; g.fill(oval(-74, -346, 15, 30, .7)); g.restore();
    g.strokeStyle = INK; g.lineWidth = 10; g.stroke(PEAR);
    const rum = clamp01(st.rumble), bx = Math.sin(t * 47) * 7 * rum; inked(g, oval(8 + bx, -92, 94 + Math.cos(t * 39) * 5 * rum, 72), C.belly, 6);
    if (rum > .05) { g.globalAlpha = rum; g.strokeStyle = INK; g.lineWidth = 6; for (const [s, r] of [[-1, 112], [1, 112], [-1, 130], [1, 130]]) { const a = s > 0 ? 0 : Math.PI, q = r + Math.sin(t * 30 + r) * 5; g.beginPath(); g.ellipse(8, -92, q, q * .8, 0, a - .3, a + .3); g.stroke(); } g.globalAlpha = 1; }
    if (h.badge) { g.save(); g.translate(-72, -172); g.rotate(-.15); inked(g, star(5, 30, 30, .48), '#ffd92e', 7); g.restore(); }
    // face: it slides with the look, so the head seems to turn
    const fx = st.lookX * 24, fy = st.lookY * 10, blinkT = (t + 1.1) % 2.6, blink = blinkT < .13 ? Math.abs(blinkT / .065 - 1) : 1;
    g.globalAlpha = clamp01(st.blush); g.fillStyle = '#ff6f8d'; for (const s of [-1, 1]) g.fill(oval(s * 92 + fx * .7, -222 + fy, 22, 14)); g.globalAlpha = 1;
    for (const [s, ex, rx, ry0] of [[-1, -40, 46, 54], [1, 50, 41, 47]]) {
      const x = ex + fx, y = -296 + fy, op = st.open * blink, ry = ry0 * Math.max(1, st.open), eye = oval(x, y, rx, ry);
      g.fillStyle = '#fff'; g.fill(eye); g.save(); g.clip(eye);
      const px = x + st.lookX * rx * .44, py = y + st.lookY * ry * .4 + 3, pr = Math.max(4, 17 * st.pupil);
      g.fillStyle = INK; g.fill(oval(px, py, pr, pr * 1.12)); g.fillStyle = '#fff'; g.fill(oval(px - pr * .3, py - pr * .4, pr * .34));
      const up = y - ry + 2 * ry * (1 - op), lo = y + ry - 1.5 * ry * Math.max(0, st.squint), sl = st.brow * -s * 34;
      for (const [on, lid] of [[op < .99, poly([[x - rx - 9, y - ry - 30], [x + rx + 9, y - ry - 30], [x + rx + 9, up + sl], [x - rx - 9, up - sl]])], [st.squint > .02, path((p) => { p.moveTo(x - rx - 9, lo + 12); p.quadraticCurveTo(x, lo - 14, x + rx + 9, lo + 12); p.lineTo(x + rx + 9, y + ry + 30); p.lineTo(x - rx - 9, y + ry + 30); p.closePath(); })]]) if (on) { g.fillStyle = C.body; g.fill(lid); g.fillStyle = 'rgba(24,16,92,.2)'; g.fill(lid); g.strokeStyle = INK; g.lineWidth = 7; g.stroke(lid); }
      g.restore(); g.strokeStyle = INK; g.lineWidth = 8; g.stroke(eye);
      g.save(); g.translate(x, y - ry0 - 14 - st.raise); g.rotate(-s * st.brow); g.lineWidth = 18; g.beginPath(); g.moveTo(-32, 4); g.quadraticCurveTo(0, -11, 32, 4); g.stroke(); g.restore();
    }
    g.save(); g.translate(fx * 1.15 + 6, -212 + fy);
    const mw = Math.max(12, st.mw), gape = Math.max(0, st.gape + (st.gape > .25 ? Math.sin(t * 13) * .05 : 0)), yl = -st.curve * 14 + st.skew * .5, yr = -st.curve * 14 - st.skew, mid = st.curve * 32;
    const lip = path((p) => { p.moveTo(-mw, yl); p.quadraticCurveTo(0, mid, mw, yr); });
    if (gape > .04) {
      const m = path((p) => { p.moveTo(-mw, yl); p.quadraticCurveTo(0, mid, mw, yr); p.bezierCurveTo(mw * 1.06, mid + gape * 100, -mw * 1.06, mid + gape * 100, -mw, yl); p.closePath(); });
      g.fillStyle = '#6a0d2f'; g.fill(m); g.save(); g.clip(m); g.fillStyle = '#ff6d86'; g.fill(oval(4, mid * .75 + gape * 78, mw * .62, 24 * gape + 8)); g.strokeStyle = '#fff'; g.lineWidth = 20 + Math.max(0, st.teeth) * 90; g.stroke(lip);
      if (st.teeth > .5) { g.strokeStyle = INK; g.lineWidth = 4; for (let i = -2; i < 3; i++) { g.beginPath(); g.moveTo(i * mw * .34, -30); g.lineTo(i * mw * .34, 80); g.stroke(); } }
      g.restore(); g.strokeStyle = INK; g.lineWidth = 8; g.stroke(m);
    } else { g.strokeStyle = INK; g.lineWidth = 9; g.stroke(lip); inked(g, poly([[mw * .22, mid * .46], [mw * .58, mid * .3 - st.skew * .3], [mw * .42, mid * .4 + 21]]), '#fff', 6); }
    if (st.drool > .05) { const q = (t * .8) % 1; g.globalAlpha = clamp01(st.drool); inked(g, drop(mw * .72, 14 + q * 52, 7 + q * 6), '#9fe8ff', 5); g.globalAlpha = 1; }
    g.restore();
    if (st.sweat > .05) for (let i = 0; i < 3; i++) { const q = (t * 1.2 + i / 3) % 1, s = i % 2 ? 1 : -1; g.globalAlpha = clamp01(st.sweat) * (1 - q); inked(g, drop(s * (132 + q * 46), -350 - Math.sin(q * Math.PI) * 44 + q * 40, 12), '#9fe8ff', 6); } g.globalAlpha = 1;
    // arms: rubber hoses that bow outwards when the hand is close to the shoulder
    for (const s of [-1, 1]) {
      const sx = s * 106, sy = -196, hx = (s < 0 ? st.lx : st.rx) + Math.sin(t * 2.7 + s) * 4, hy = (s < 0 ? st.ly : st.ry) + Math.cos(t * 3.3 + s) * 5, len = Math.hypot(hx - sx, hy - sy);
      const ox = (sx + hx) / 2 + s * Math.max(0, 1 - len / 215) * 170, oy = (sy + hy) / 2 + 26, a = Math.atan2(hy - oy, hx - ox);
      limb(g, [sx, sy, ox, oy, hx, hy], 25, C.body); g.fillStyle = C.body; g.fill(oval(s * 98, sy, 19));
      g.save(); g.translate(hx, hy); g.rotate(a);
      if (held && (held.hold === 'L') === (s < 0)) { g.save(); g.translate(44, 0); g.rotate(-a); g.scale(held.size || 1, held.size || 1); cookie(g, held, t); g.restore(); }
      const fingers = path((p) => { for (const q of [-.62, 0, .62]) { p.moveTo(0, 0); p.lineTo(Math.cos(q) * 34, Math.sin(q) * 34); } p.moveTo(0, 0); p.lineTo(2, -s * 34); });
      g.strokeStyle = INK; g.lineWidth = 34; g.stroke(fingers); g.fillStyle = INK; g.fill(oval(0, 0, 32)); g.strokeStyle = C.body; g.lineWidth = 19; g.stroke(fingers); g.fillStyle = C.body; g.fill(oval(0, 0, 24));
      g.restore();
    }
    const m = new DOMPoint(0, -418).matrixTransform(g.getTransform()); g.restore(); return m;
  }

  // ---------- lettering: always fitted and clamped to the safe box ----------
  function life(o, t, d) { const u = t - sec(o.at, d), left = o.until == null ? 1 : (sec(o.until, d) - t) / .12; return u < 0 || left <= 0 ? null : [u, clamp01(left)]; }
  function balloon(g, b, t, d, head) {
    const l = life(b, t, d); if (!l) return;
    const lines = String(b.text).split('\n'); let fs = b.size || 56; const font = () => { g.font = `italic 900 ${fs}px ${FONT}`; return Math.max(...lines.map((q) => g.measureText(q).width)); };
    let w = font(); const cap = 620; if (w > cap) { fs *= cap / w; w = font(); }
    const shout = b.kind === 'shout', rx = (w / 2 + 42) * (shout ? 1.22 : 1), ry = (lines.length * fs * .54 + 30) * (shout ? 1.45 : 1);
    const x = clamp(b.x ?? CX, SAFE.l + rx, SAFE.r - rx), y = clamp(b.y ?? 360, SAFE.t + ry, SAFE.b - ry), to = b.to ? { x: b.to[0], y: b.to[1] } : head, k = back(l[0] / .3) * l[1];
    g.save(); g.translate(x, y); g.scale(k, k); g.rotate(Math.sin(t * 2.4) * .008);
    const tx = to.x - x, ty = to.y - y, down = ty > 0 ? 1 : -1, sx = clamp(tx, -rx * .5, rx * .5), sy = down * ry * .6, far = Math.hypot(tx - sx, ty - sy) || 1, reach = Math.min(far * .86, ry * .4 + 120) / far;
    const shape = path((p) => {
      p.addPath(shout ? star(13, rx, ry, .8, 0, .07) : box(-rx, -ry, rx * 2, ry * 2, Math.min(ry, 58)));
      if (b.kind === 'thought') for (const q of [.5, .75, .95]) p.addPath(oval(sx + (tx - sx) * reach * q, sy + (ty - sy) * reach * q, 26 - q * 18));
      else if (b.tail !== false) p.addPath(poly([[sx - 26 * down, sy], [sx + 26 * down, sy],[sx + (tx - sx) * reach, sy + (ty - sy) * reach]]));
    });
    g.translate(9, 11); g.fillStyle = INK; g.fill(shape); g.translate(-9, -11); g.strokeStyle = INK; g.lineWidth = 18; g.stroke(shape); g.fillStyle = b.color || '#fff'; g.fill(shape);
    g.fillStyle = INK; g.textAlign = 'center'; g.textBaseline = 'middle'; lines.forEach((q, i) => g.fillText(q, 0, (i - (lines.length - 1) / 2) * fs * 1.08 + fs * .04)); g.restore();
  }
  function sound(g, f, t, d) {
    const l = life(f, t, d); if (!l) return;
    const chars = [...String(f.text)]; let fs = f.size || 170; const measure = () => { g.font = `italic 900 ${fs}px ${FONT}`; return chars.map((c) => g.measureText(c).width * .93); };
    let ws = measure(), tot = ws.reduce((a, b) => a + b, 0); if (tot > 690) { fs *= 690 / tot; ws = measure(); tot = ws.reduce((a, b) => a + b, 0); }
    const wave = f.anim === 'wave', k = (wave ? 1 : 1 + 1.4 * (1 - ease(l[0] / .16))) * l[1];
    g.save(); g.translate(clamp(f.x ?? CX, SAFE.l + tot / 2 + 12, SAFE.r - tot / 2 - 12), clamp(f.y ?? 380, SAFE.t + fs * .6, SAFE.b - fs * .6)); g.rotate((f.rot ?? -6) * Math.PI / 180); g.scale(k, k);
    if (f.burst) { g.save(); g.rotate(Math.sin(t * 9) * .02); const b = star(14, tot * .62, fs * 1.02, .72, 0, .1); g.translate(12, 14); g.fillStyle = INK; g.fill(b); g.translate(-12, -14); inked(g, b, f.burst === true ? '#fff' : f.burst, 12); g.restore(); }
    const fill = g.createLinearGradient(0, -fs * .5, 0, fs * .45); fill.addColorStop(0, f.color || '#ffe73d'); fill.addColorStop(1, f.color2 || '#ff8a1f');
    g.textAlign = 'center'; g.textBaseline = 'middle';
    for (const pass of ['shadow', 'ink', 'fill']) for (let i = 0, x = -tot / 2; i < chars.length; x += ws[i++]) {
      const s = wave ? back((l[0] - i * .05) / .26) : 1; if (s < .01) continue;
      g.save(); g.translate(x + ws[i] / 2, (i % 2 ? -1 : 1) * fs * .045 + (wave ? Math.sin(t * 21 - i * .9) * fs * .06 : 0)); g.rotate((i % 2 ? 1 : -1) * .05); g.scale(s, s);
      if (pass === 'fill') { g.strokeStyle = '#fff'; g.lineWidth = fs * .07; g.strokeText(chars[i], 0, 0); g.fillStyle = fill; g.fillText(chars[i], 0, 0); }
      else { if (pass === 'shadow') g.translate(fs * .06, fs * .07); g.strokeStyle = INK; g.lineWidth = fs * .2; g.strokeText(chars[i], 0, 0); }
      g.restore();
    }
    g.restore();
  }

  P.comic = (s, ctx) => {
    const canvas = ctx.canvas(), g = canvas.getContext('2d'), kind = SETS[s.setting] ? s.setting : 'day', C = { ...SETS[kind], ...s.colors };
    const back0 = backdrop(kind, C), tone = g.createPattern(dots('rgba(24,16,92,.42)'), 'repeat'), props = (s.props || []).filter((p) => PROPS[p.kind]);
    const h = s.hero === false ? null : { x: 300, y: 1085, size: 1, ...s.hero }, zoom = (s.zoom || [1, 1.04]).map((z) => Math.max(1, z));
    const held = props.find((p) => p.hold), free = props.filter((p) => !p.hold);
    let goals = [];
    if (h) {
      let x = h.x; const room = 205 * h.size;
      goals = (h.keys?.length ? h.keys : [{ mood: 'happy', pose: 'rest' }]).map((k) => { x = k.x ?? x; return { at: k.at, st: { ...(MOODS[k.mood] || MOODS.happy), ...(POSES[k.pose] || POSES.rest), lookX: k.look?.[0] ?? 0, lookY: k.look?.[1] ?? 0, x: clamp(x, SAFE.l + room, SAFE.r - room) } }; });
    }
    function acting(t, d) {
      let st = goals[0].st, kick = 0, hop = 0;
      for (const k of goals.slice(1)) {
        const u = t - sec(k.at, d); if (u <= 0) break;
        const x = lerp(st.x, k.st.x, ease(u / .5)); hop = Math.abs(k.st.x - st.x) > 4 ? Math.sin(Math.PI * clamp01(u / .5)) * 90 : 0; kick = Math.sin(Math.PI * clamp01(u / .3));
        st = { ...mix(st, k.st, back(u / .34)), x };
      }
      return { ...st, kick, hop };
    }
    return {
      group: new THREE.Group(), bg: C.wall, labels: [], cam: () => [[0, 0, 5], [0, 0, 0]],
      update(t, d) {
        d = Math.max(d, .1); canvas.style.display = 'block'; g.setTransform(1, 0, 0, 1, 0, 0); g.globalAlpha = 1; g.clearRect(0, 0, W, H); g.lineJoin = g.lineCap = 'round';
        let dx = 0, dy = 0; const hits = free.filter((p) => p.enter === 'drop').map((p) => ({ p, u: t - sec(p.at, d) - .16 })).filter((q) => q.u >= 0);
        for (const { u } of hits) { const a = 24 * Math.exp(-7 * u); dx += Math.sin(u * 71) * a; dy += Math.cos(u * 59) * a; }
        const inn = 1 - ease(t / .24), z = lerp(zoom[0], zoom[1], ease(t / d)) + inn * .1;  // each panel is slapped onto the page
        g.save(); g.translate(CX + dx, CY + dy); g.rotate(inn * -.02); g.scale(z, z); g.translate(-CX, -CY);
        if (kind === 'burst') {
          g.fillStyle = C.wall; g.fillRect(-60, -60, W + 120, H + 120); g.fillStyle = C.stripe; g.beginPath();
          for (let i = 0; i < 18; i++) { const a = t * .14 + i * Math.PI / 9; g.moveTo(CX, 700); g.lineTo(CX + Math.cos(a) * 1900, 700 + Math.sin(a) * 1900); g.lineTo(CX + Math.cos(a + .17) * 1900, 700 + Math.sin(a + .17) * 1900); g.closePath(); }
          g.fill();
        }
        g.drawImage(back0, -40, -40);
        for (const p of free) if (!p.front) withProp(g, p, t, d, false);
        let head = { x: CX, y: 700 }; if (h) head = drawHero(g, h, acting(t, d), t, tone, held);
        for (const p of free) if (p.front || p.kind === 'cage') withProp(g, p, t, d, true);
        for (const { p, u } of hits) if (u < .7) for (const s1 of [-1, 1]) for (let i = 0; i < 5; i++) {  // dust kicked out by a drop
          const k = u / .7, w = (p.w || 220) / 2 * (p.size || 1), r = (40 - i * 4) * Math.sin(Math.PI * Math.min(1, k * .8 + .2)); if (r > 1) inked(g, oval((p.x ?? CX) + s1 * (w * .75 + i * 22 + ease(k + .3) * 70), (p.y ?? 1085) - i * 12 * k - (i % 2) * 20, r), PAPER, 7);
        }
        if (kind === 'night') {
          g.globalCompositeOperation = 'multiply'; g.fillStyle = '#c3bdff'; g.fillRect(-60, -60, W + 120, H + 120); g.globalCompositeOperation = 'screen';
          const beam = g.createLinearGradient(640, 400, 300, 1300); beam.addColorStop(0, 'rgba(190,205,255,.34)'); beam.addColorStop(1, 'rgba(120,140,255,.04)'); g.fillStyle = beam; g.fill(poly([[542, 322], [834, 322], [640, 1500], [40, 1500]])); g.globalCompositeOperation = 'source-over';
        }
        if (s.focus && life(s.focus === true ? {} : s.focus, t, d)) {  // focus lines, redrawn 12 times a second like inked frames
          const r = rng(31 + Math.floor(t * 12) * 977); g.fillStyle = INK; g.beginPath();
          for (let i = 0; i < 64; i++) { const a = (i + r()) / 64 * Math.PI * 2, b = .008 + r() * .016, q = 1 + r() * .3; g.moveTo(CX + Math.cos(a) * 470 * q, 730 + Math.sin(a) * 640 * q); g.lineTo(CX + Math.cos(a - b) * 2000, 730 + Math.sin(a - b) * 2000); g.lineTo(CX + Math.cos(a + b) * 2000, 730 + Math.sin(a + b) * 2000); g.closePath(); }
          g.fill();
        }
        g.restore();
        for (const f of s.sfx || []) sound(g, f, t, d);
        for (const b of s.balloons || []) balloon(g, b, t, d, head);
        // the page: paper gutter and a hand-cut ink border
        const frame = poly([[26, 32], [1056, 22], [1050, 1898], [32, 1888]]); g.fillStyle = PAPER; g.fill(path((p) => { p.rect(0, 0, W, H); p.addPath(frame); }), 'evenodd'); g.strokeStyle = INK; g.lineWidth = 12; g.stroke(frame);
      },
    };
  };
}
