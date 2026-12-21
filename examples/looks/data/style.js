// "data" look: an editorial horizontal bar chart that keeps building from beat to beat, drawn on a 2D canvas.
// Every bar uses the same linear scale from zero, and no bar ever overshoots its value. Options: GUIDE.md.
export default function ({ THREE, P, ease, clamp01 }) {
  const W = 1080, H = 1920, X0 = 95, X1 = 860, BW = X1 - X0, TOP = 462, ROWS = 430, AXIS = 900;
  const FONT = '"Segoe UI", "Helvetica Neue", Arial, sans-serif', HEAVY = '"Segoe UI Black", "Arial Black", sans-serif';
  const lerp = (a, b, k) => a + (b - a) * k, out = (x) => 1 - (1 - clamp01(x)) ** 3;
  const sec = (v, d) => typeof v === 'string' && v.endsWith('%') ? parseFloat(v) / 100 * d : Number(v) || 0;  // 1.2 = seconds, "40%" = share of the beat
  const list = (v) => v == null ? [] : Array.isArray(v) ? v : [v];

  P.data = (s, ctx) => {
    const canvas = ctx.canvas(), g = canvas.getContext('2d');
    const C = { paper: '#d3f9e8', paper2: '#8be6c4', ink: '#0a2228', dim: '#4fb396', light: '#f4fffa', ...s.colors };
    const items = list(s.items).map((i) => ({ ...i, id: i.id || i.name, value: Math.max(0, Number(i.value) || 0) })), by = Object.fromEntries(items.map((i) => [i.id, i]));
    const max = Math.max(Number(s.max) || 0, ...items.map((i) => i.value)) || 1, px = (v) => v / max * BW;  // the one scale: zero at X0, never clipped
    const p10 = 10 ** Math.floor(Math.log10(max / 3)), step = Number(s.ticks) > 0 ? Number(s.ticks) : [1, 2, 5, 10].map((m) => m * p10).find((v) => v >= max / 3 * .999);
    const unit = s.unit || '', dec = s.decimals || 0, num = (v) => v.toLocaleString('en-US', { minimumFractionDigits: dec, maximumFractionDigits: dec });
    const shown = list(s.shown).filter((id) => by[id]);
    const reveal = (s.reveal ? list(s.reveal).map((r) => typeof r === 'string' ? { id: r } : r) : items.map((i, k) => ({ id: i.id, at: .1 + k * .4 }))).filter((r) => by[r.id] && !shown.includes(r.id));
    const marks = s.highlight == null ? [{ ids: items.map((i) => i.id) }] : list(s.highlight).map((h) => typeof h === 'string' ? null : h).filter(Boolean);
    const plain = list(s.highlight).filter((h) => typeof h === 'string'); if (plain.length) marks.unshift({ ids: plain });

    const type = (size, font = FONT, weight = 700) => { g.font = `${weight} ${size}px ${font}`; };
    function fit(text, width, size, font, weight) { type(size, font, weight); const w = g.measureText(text).width; if (w > width) { size *= width / w; type(size, font, weight); } return size; }
    const write = (text, x, y, color, align = 'left') => { g.fillStyle = color; g.textAlign = align; g.textBaseline = 'alphabetic'; g.fillText(text, x, y); };
    const blend = (a, b, k) => '#' + new THREE.Color(a).lerp(new THREE.Color(b), clamp01(k)).getHexString();

    function backdrop(t) {
      const sky = g.createLinearGradient(0, 0, 0, 1180); sky.addColorStop(0, C.paper); sky.addColorStop(1, C.paper2); g.fillStyle = sky; g.fillRect(0, 0, W, H);
      g.fillStyle = C.light; g.globalAlpha = .34; g.beginPath(); g.arc(930 + Math.sin(t * .35) * 26, 250 + Math.cos(t * .3) * 18, 470, 0, 7); g.fill(); g.globalAlpha = .22; g.beginPath(); g.arc(930 + Math.sin(t * .35) * 26, 250, 660, 0, 7); g.fill();
      g.strokeStyle = C.ink;  // the scale runs through the whole page: tick lines, with four finer ones between
      for (let i = 0, x; (x = X0 + px(step * i / 5)) < W; i++) { g.globalAlpha = i % 5 ? .055 : .2; g.lineWidth = i % 5 ? 2 : 3; g.beginPath(); g.moveTo(x, 0); g.lineTo(x, i % 5 ? AXIS : AXIS + 12); g.stroke(); }
      g.globalAlpha = 1;
      const cy = 1136 + 2700; g.fillStyle = C.ink; g.beginPath(); g.arc(510, cy, 2700, 0, 7); g.fill();  // ink horizon under the captions
      g.save(); g.clip(); g.strokeStyle = C.paper2; g.lineWidth = 3;
      for (let k = 0; k < 11; k++) { const q = k * 84 + (t * 16) % 84; g.globalAlpha = .26 * clamp01(q / 160) * clamp01((900 - q) / 500); g.beginPath(); g.arc(510, cy, 2700 - q, 0, 7); g.stroke(); }
      g.restore(); g.globalAlpha = 1;
    }

    function heading(t) {
      const k = out(t / .4), dx = (1 - k) * -30;
      if (s.kicker) { g.fillStyle = C.ink; g.fillRect(X0, 264, 46, 30); fit(String(s.kicker).toUpperCase(), BW - 64, 33, FONT, 800); write(String(s.kicker).toUpperCase(), X0 + 62, 291, C.ink); }
      const lines = String(s.title || '').split('\n').slice(0, 2), size = lines.length > 1 ? 68 : 94;
      lines.forEach((q, i) => { fit(q, BW, size, HEAVY, 900); write(q, X0 - 3 + dx, lines.length > 1 ? 358 + i * 70 : 398, C.ink); });
    }

    return {
      group: new THREE.Group(), bg: C.paper, labels: [], cam: () => [[0, 0, 5], [0, 0, 0]],
      update(t, d) {
        d = Math.max(d, .1); canvas.style.display = 'block'; g.setTransform(1, 0, 0, 1, 0, 0); g.globalAlpha = 1; g.setLineDash([]); g.lineCap = 'butt'; g.lineJoin = 'round'; g.clearRect(0, 0, W, H);
        backdrop(t); heading(t);

        // layout: rows share the chart height; they glide to make room before a reveal, so a new row never lands on another one
        let cur = [...shown]; const grow = Object.fromEntries(shown.map((id) => [id, 1])), steps = [], GLIDE = .45, textA = {};
        for (const r of reveal.map((q) => ({ id: q.id, at: sec(q.at, d) })).sort((a, b) => a.at - b.at)) {
          const at = cur.length ? Math.max(r.at, GLIDE) : r.at;  // an early reveal waits for the glide; the first row has nothing to move
          cur = [...cur, r.id]; steps.push({ at: at - GLIDE, dur: GLIDE, ids: cur }); grow[r.id] = out((t - at) / .95);
        }
        if (s.order) {
          const want = list(s.order.ids).filter((id) => cur.includes(id)), rest = cur.filter((id) => !want.includes(id)).sort((a, b) => by[b].value - by[a].value), ids = [...want, ...rest], at = sec(s.order.at, d);
          steps.push({ at, dur: .7, ids });
          const x = clamp01((t - at) / .7), a = clamp01(Math.max(1 - x / .2, (x - .8) / .2));  // text is hidden while rows cross
          for (const id of ids) if (ids.some((o) => (ids.indexOf(id) - ids.indexOf(o)) * (cur.indexOf(id) - cur.indexOf(o)) < 0)) textA[id] = a;
        }
        const first = shown.length ? shown : steps[0]?.ids || [], pos = {}; let pitch = ROWS / Math.max(1, first.length);
        for (const { at, dur, ids } of [{ at: -9, dur: .7, ids: first }, ...steps]) {
          const k = ease((t - at) / dur), p = ROWS / ids.length; pitch = lerp(pitch, p, k);
          ids.forEach((id, i) => { const y = TOP + p * (i + .5); pos[id] = pos[id] == null ? y : lerp(pos[id], y, k); });
        }
        const lit = (id) => marks.reduce((w, m, i) => lerp(w, list(m.ids).includes(id) ? 1 : 0, i ? ease((t - sec(m.at, d)) / .35) : 1), 0);

        // axis
        g.fillStyle = C.ink; g.fillRect(X0 - 3, AXIS - 2, BW + 3, 5); g.fillRect(X0 - 4, TOP - 6, 6, AXIS - TOP + 8);
        for (let v = 0; v <= max * 1.0001; v += step) { type(27, FONT, 700); const q = num(v) + (v && v + step > max && unit ? ' ' + unit : ''), w = g.measureText(q).width; write(q, v ? Math.min(X0 + px(v) - w / 2, X1 - w) : X0, AXIS + 33, C.ink); }

        // rows
        const barH = Math.min(116, pitch * .4), fs = Math.min(86, pitch * .4), top = {};
        for (const id of cur) {
          const it = by[id], k = grow[id]; if (k <= 0) continue;
          const w = lit(id), y = pos[id] + (fs * .72 + 13 - barH) / 2, len = px(it.value) * k, a = clamp01(k * 4) * (textA[id] ?? 1); top[id] = y;
          const label = num(it.value), us = fs * .56; g.globalAlpha = a; type(us, FONT, 800); const uw = unit ? g.measureText(unit).width + us * .3 : 0;
          const xr = X1 - 14;  // leaves room for the comparison guide
          if (unit) write(unit, xr, y - 13, C.ink, 'right'); type(fs, HEAVY, 900); const nw = g.measureText(label).width; write(label, xr - uw, y - 13, C.ink, 'right');
          fit(it.name || it.id, BW - nw - uw - 42, fs * .84, FONT, 800); write(it.name || it.id, X0, y - 13, C.ink); g.globalAlpha = 1;
          g.fillStyle = blend(it.dim || C.dim, it.color || C.ink, w); g.fillRect(X0, y, len, barH);
          g.save(); g.beginPath(); g.rect(X0, y, len, barH); g.clip();  // texture stays inside the bar, so its length is untouched
          g.strokeStyle = C.light; g.globalAlpha = .09; g.lineWidth = 7; for (let x = X0 - barH; x < X0 + len; x += 26) { g.beginPath(); g.moveTo(x, y + barH); g.lineTo(x + barH, y); g.stroke(); }
          const sx = X0 + ((t * .42 + .15) % 1.5) * BW, sheen = g.createLinearGradient(sx - 150, 0, sx, 0); sheen.addColorStop(0, 'rgba(255,255,255,0)'); sheen.addColorStop(.9, 'rgba(160,255,220,.42)'); sheen.addColorStop(1, 'rgba(255,255,255,0)'); g.globalAlpha = w; g.fillStyle = sheen; g.fillRect(sx - 150, y, 150, barH); g.restore();
        }

        // comparison: the gap between two bar ends, drawn to scale, and its number computed from the same data
        const c = s.compare, A = c && by[c.a], B = c && by[c.b], at = c ? sec(c.at, d) : 0;
        if (A && B && t >= at && top[A.id] != null && top[B.id] != null) {
          const k = out((t - at) / .5), lo = A.value < B.value ? A : B, hi = lo === A ? B : A, x0 = X0 + px(lo.value), x1 = X0 + px(hi.value), y = top[lo.id], xk = lerp(x1, x0, k);
          g.strokeStyle = C.ink; g.lineWidth = 4; g.setLineDash([11, 8]); g.lineDashOffset = -t * 22; g.beginPath(); g.moveTo(x1 - 2, top[hi.id] + (y > top[hi.id] ? barH : 0)); g.lineTo(x1 - 2, y > top[hi.id] ? y + barH : y); g.stroke();
          if (x1 - xk > 1) { g.save(); g.beginPath(); g.rect(xk, y, x1 - xk, barH); g.fillStyle = C.light; g.globalAlpha = .62; g.fill(); g.clip(); g.globalAlpha = .5; g.setLineDash([]); g.lineWidth = 4; for (let x = x0 - barH - 20 + (t * 14) % 18; x < x1; x += 18) { g.beginPath(); g.moveTo(x, y + barH); g.lineTo(x + barH, y); g.stroke(); } g.restore(); g.strokeRect(xk + 2, y + 2, Math.max(1, x1 - xk - 4), barH - 4); }
          g.setLineDash([]);
          const pct = c.mode !== 'difference', v = pct ? B.value ? A.value / B.value * 100 : 0 : hi.value - lo.value, suffix = pct ? '%' : unit, full = pct ? Math.round(v).toLocaleString('en-US') : num(v);
          g.globalAlpha = k; const base = 1054 + (1 - k) * 22, size = fit(full, 330, 124, HEAVY, 900), nw = g.measureText(full).width; write(full, X0 - 4, base, C.ink);
          fit(suffix, 110, pct ? size * .72 : 56, HEAVY, 900); write(suffix, X0 + nw + 6, base, C.ink); const tx = X0 + nw + 34 + g.measureText(suffix).width;
          const lines = String(c.text || (pct ? `of ${B.name}` : 'difference')).split('\n').slice(0, 2); lines.forEach((q, i) => { fit(q, X1 - tx, 42, FONT, 800); write(q, tx, base - (lines.length - 1 - i) * 47 - 3, C.ink); }); g.globalAlpha = 1;
        }
        if (s.source) { fit('Source: ' + s.source, BW, 27, FONT, 600); write('Source: ' + s.source, X0, 1101, C.ink); }
      },
    };
  };
}
