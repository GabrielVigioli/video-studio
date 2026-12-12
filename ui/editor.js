// Editor tab: watch one episode video against its shots, beats, words, SFX and stems; leave drawn notes on frames
// or ranges and send them to the episode's Claude conversation. Nothing here writes pipeline files.
// Backend: editor.py (/api/timeline, /api/peaks, /api/notes, /api/note, /api/note_frame, /api/notes_send).
// Stills: the user's ✓ (Bom) or ✗ (Refazer, with reasons) on each loose frame, shared by the Teste page and Revisar.
// Backend: /api/stills, /api/still_rate, /api/stills_send (editor.py, <episode>/editor/stills.json). Fires 'stills' on document.
window.Stills = (() => {
  const WHY = ['Enquadramento', 'Luz', 'Personagem', 'Objeto', 'Cor', 'Zona segura'];
  const R = {}, k = (ch, slug) => ch + ':' + slug;
  const changed = () => document.dispatchEvent(new Event('stills'));
  async function load(ch, slug) {
    const r = await fetch(`/api/stills?ch=${ch}&slug=${encodeURIComponent(slug)}`).catch(() => null);
    R[k(ch, slug)] = r?.ok ? await r.json() : {};
    changed(); return R[k(ch, slug)];
  }
  const get = (ch, slug) => R[k(ch, slug)] || {};
  async function rate(ch, slug, name, r, why = [], text = '') {
    const res = await post('/api/still_rate', { ch, slug, name, r, why, text }).catch(() => null);
    if (res?.ok) { R[k(ch, slug)] = await res.json(); changed(); }
    return !!res?.ok;
  }
  const fresh = (f, v) => v && f.at > v.at;  // re-rendered after it was rated
  const cls = (f, v) => v ? ` ${v.r}${fresh(f, v) ? ' new' : ''}` : '';
  const badge = (f, v) => !v ? '' : `<span class="st-badge ${v.r}" title="${v.r === 'ok' ? 'Bom' : 'Refazer'}${v.sent ? ', enviado ao Claude' : ''}">${v.r === 'ok' ? '✓' : '✗'}</span>`
    + (fresh(f, v) ? '<span class="st-new" title="O Claude renderizou de novo depois da sua nota">quadro novo</span>' : '');
  // ✓ ✗ and, for ✗, the reason chips and one line of text
  const controls = (f, v) => `<div class="st-rate" role="group" aria-label="Avaliar ${esc(f.name)}">
      <button type="button" class="st-ok" data-rate="ok" aria-pressed="${v?.r === 'ok'}" title="Bom">✓ <span>Bom</span></button>
      <button type="button" class="st-bad" data-rate="bad" aria-pressed="${v?.r === 'bad'}" title="Refazer">✗ <span>Refazer</span></button></div>`
    + (v?.r !== 'bad' ? '' : `<div class="st-why"><div class="st-chips" role="group" aria-label="O que refazer">${WHY.map(w =>
      `<button type="button" class="st-chip" data-why="${w}" aria-pressed="${v.why.includes(w)}">${w}</button>`).join('')}</div>
      <input class="st-text" data-why-text maxlength="300" value="${esc(v.text)}" placeholder="Detalhe (opcional)" aria-label="Detalhe para refazer ${esc(f.name)}"></div>`);
  function summary(files, ch, slug) {
    const v = files.map(f => get(ch, slug)[f.name]), ok = v.filter(x => x?.r === 'ok').length, bad = v.filter(x => x?.r === 'bad').length;
    return { ok, bad, none: files.length - ok - bad, unsent: v.filter(x => x && !x.sent).length };
  }
  // one listener per root: el.dataset.name on the card (or the root) says which still; ctx() = {ch, slug}
  function bind(root, ctx) {
    const at = e => { const el = e.target.closest('[data-name]'), c = ctx(); return el && c && { ...c, name: el.dataset.name, v: get(c.ch, c.slug)[el.dataset.name] }; };
    root.addEventListener('click', e => {
      const b = e.target.closest('[data-rate], [data-why]'), s = b && at(e); if (!s) return;
      if (b.dataset.rate) return rate(s.ch, s.slug, s.name, s.v?.r === b.dataset.rate ? null : b.dataset.rate, s.v?.r === 'bad' ? s.v.why : [], s.v?.r === 'bad' ? s.v.text : '');
      const why = s.v.why.includes(b.dataset.why) ? s.v.why.filter(w => w !== b.dataset.why) : [...s.v.why, b.dataset.why];
      rate(s.ch, s.slug, s.name, 'bad', why, s.v.text);
    });
    root.addEventListener('change', e => { const s = e.target.matches('[data-why-text]') && at(e); if (s) rate(s.ch, s.slug, s.name, 'bad', s.v.why, e.target.value); });
    root.addEventListener('keydown', e => { if (e.key === 'Enter' && e.target.matches('[data-why-text]')) e.target.blur(); });
  }
  // a repaint keeps the focus on the same control of the same still
  function keepFocus(root, paint) {
    const a = document.activeElement, card = root.contains(a) && a.closest('[data-name]');
    const sel = card && ['data-rate', 'data-why', 'data-why-text'].map(n => a.hasAttribute(n) && `[${n}${a.getAttribute(n) ? `="${a.getAttribute(n)}"` : ''}]`).find(Boolean);
    paint();
    if (sel) root.querySelector(`[data-name="${CSS.escape(card.dataset.name)}"] ${sel}, [data-name="${CSS.escape(card.dataset.name)}"]${sel}`)?.focus();
  }
  return { WHY, load, get, rate, send: (ch, slug) => post('/api/stills_send', { ch, slug }), cls, badge, controls, summary, bind, keepFocus };
})();

window.Editor = (() => {
  const q = s => document.querySelector(s);
  const video = q('#ed-video'), tlc = q('#ed-tl'), safeC = q('#ed-safe-c'), drawC = q('#ed-draw');
  const E = { ch: null, slug: null, tl: null, notes: [], inT: null, outT: null, view: { a: 0, b: 1 }, rate: 1,
    peaks: {}, nudges: {}, nudgeNote: {}, editing: null, pending: 0, pen: 'pen', loading: 0, ioHist: [] };
  const v2 = q('#ed-video2'), cmp = { tl: null, mode: 'side' };  // compare: the other version, side by side or under a wipe
  const STEM = { voice: 'Voz', sfx: 'SFX', music: 'Música', mix: 'Mix' };
  const BLOCK = 'rgba(10, 12, 16, .55)';
  const fps = () => E.tl?.video.fps || 30;
  const dur = () => E.tl?.video.duration || 1;
  const now = () => E.still ? 0 : video.currentTime || 0;  // a still is frame 0
  const isStill = n => /\.png$/i.test(n.video);  // a note on a loose frame (its "video" is the still's file name)
  const curName = () => E.still ? E.still.name : E.tl?.video.name;
  const frameAt = t => Math.max(0, Math.min(Math.floor(t * fps() + 1e-3), Math.round(dur() * fps()) - 1));  // the frame on screen
  const fmt = t => `${String(Math.floor(t / 60)).padStart(2, '0')}:${(t % 60).toFixed(2).padStart(5, '0')}`;
  const pathOf = url => new URLSearchParams(url.split('?')[1]).get('p') || '';  // /file?p=<path>&v=<mtime>
  const msg = t => { q('#ed-msg').textContent = t; clearTimeout(msg.t); if (t) msg.t = setTimeout(() => q('#ed-msg').textContent = '', 6000); };
  const visible = () => !q('#editor').hidden;

  // ---------- anchors: a time as "this word of this beat", so a note (or a compare) follows a re-timed version ----------
  const norm = w => String(w).toLowerCase().replace(/’/g, "'").replace(/[^\p{L}\p{N}']/gu, '');
  const beatWords = (L, b) => (L.words || []).filter(w => w.beat != null ? w.beat === b.n : w.t0 >= b.t0 - 1e-3 && w.t0 < b.t1);
  function anchorOf(L, t) {  // {b, w, k, off}: the word starting nearest t (k-th of that word in the beat), or {b, frac}; null without beats
    const b = (L?.beats || []).find(b => b.t0 <= t && t <= b.t1) || (L?.beats || []).at(t <= 0 ? 0 : -1);
    if (!b) return null;
    const ws = beatWords(L, b), w = ws.reduce((m, w) => !m || Math.abs(w.t0 - t) < Math.abs(m.t0 - t) ? w : m, null);
    if (w) return { b: b.n, w: norm(w.w), k: ws.filter(x => norm(x.w) === norm(w.w)).indexOf(w), off: +(t - w.t0).toFixed(3) };
    return { b: b.n, frac: +((t - b.t0) / ((b.t1 - b.t0) || 1)).toFixed(4) };
  }
  function placeAt(L, a) {  // anchor -> seconds in these lanes; null when the beat is gone
    const b = a && (L?.beats || []).find(b => b.n === a.b);
    if (!b) return null;
    const w = a.w != null && beatWords(L, b).filter(x => norm(x.w) === a.w)[a.k];
    return w ? w.t0 + a.off : b.t0 + (a.frac ?? 0) * (b.t1 - b.t0);
  }
  const anchorSpan = (t0, t1) => E.tl?.lanes.beats?.length ? { a0: anchorOf(E.tl.lanes, t0), a1: anchorOf(E.tl.lanes, t1) } : undefined;
  function nt(n) {  // [t0, t1] of a note on the video on screen: its own seconds, or moved by its anchor on another version
    if (n.video === curName() || !n.anchor || !E.tl) return [n.t0, n.t1];
    const a = placeAt(E.tl.lanes, n.anchor.a0), b = placeAt(E.tl.lanes, n.anchor.a1);
    return a == null ? [n.t0, n.t1] : [a, Math.max(a, b ?? a)];
  }

  // ---------- loading ----------
  async function show(ch, slug, video_ = null, fresh = false) {  // fresh: reload the newest version even on the same episode
    if (!ch || !slug) { empty(true); return; }
    if (/\.png$/i.test(video_ || '')) return showStill(ch, slug, video_);
    if (ch === E.ch && slug === E.slug && (E.tl || E.still) && !video_ && !fresh) { layout(); return; }
    const keepT = ch === E.ch && slug === E.slug ? now() : 0;
    const my = ++E.loading;
    const r = await fetch(`/api/timeline?ch=${ch}&slug=${encodeURIComponent(slug)}${video_ ? '&video=' + encodeURIComponent(video_) : ''}`);
    if (my !== E.loading) return;
    if (!r.ok) { E.ch = ch; E.slug = slug; E.tl = null; setStill(null); empty(true); return; }
    const sameEp = ch === E.ch && slug === E.slug && E.tl;
    Object.assign(E, { ch, slug, tl: await r.json() });
    setStill(null);
    if (!sameEp) {
      if (E.editing) closeForm();
      Object.assign(E, { inT: null, outT: null, ioHist: [], nudges: {}, nudgeNote: {}, peaks: {}, notes: [], view: { a: 0, b: E.tl.video.duration } });
      Object.assign(live, { on: false, buf: null, K: null });
    }
    empty(false);
    video.src = E.tl.video.url;
    if (keepT) video.addEventListener('loadedmetadata', () => { video.currentTime = Math.min(keepT, dur()); }, { once: true });  // version switch keeps the playhead
    q('#ed-ver').innerHTML = E.tl.videos.map(v => `<option value="${esc(v.path)}"${v.path === E.tl.video.path ? ' selected' : ''}>${esc(v.name)}</option>`).join('');
    q('#ed-stale').hidden = !E.tl.stale;
    q('#ed-fq').hidden = !E.tl.commands?.includes('frame');
    E.iss = null; E.ret = null;
    if (E.tl.lanes.stills?.length) Stills.load(ch, slug);  // their ✓/✗ colour the marks on the Cenas lane
    cmpFill();
    mixer();
    loadNotes();
    loadPeaks().then(loadIssues);  // one ffmpeg job at a time: the checks decode after the waveforms
    loadRet();
    layout();
  }
  async function loadIssues() {
    const still = mine(), p = E.tl?.video.path; if (!p) return;
    const r = await fetch('/api/issues?p=' + encodeURIComponent(p)), d = r.ok && await r.json();
    if (still() && d) { E.iss = d; draw(); }
  }
  async function loadRet() {  // the retention curve, on a posted episode's final cut only
    if (!E.tl.yt || /^test/i.test(E.tl.video.name)) return;
    const still = mine(), r = await fetch(`/api/yt/retention?ch=${E.ch}&slug=${encodeURIComponent(E.slug)}`), d = r.ok && await r.json();
    if (still() && d?.curve?.length) { E.ret = d.curve; draw(); }
  }
  // ---------- a loose frame (still) on the stage: notes and drawings like a video frame, ✓/✗ like the Teste page ----------
  async function showStill(ch, slug, want) {  // want: the still's path or file name
    const my = ++E.loading, r = await fetch(`/api/assets?ch=${ch}&slug=${encodeURIComponent(slug)}`), a = r.ok && await r.json();
    if (my !== E.loading) return;
    const list = a ? epFiles(a).stills : [], f = list.find(x => x.path === want || x.name === want) || list[0];  // newest first, as on the Teste page
    if (ch !== E.ch || slug !== E.slug) {
      if (E.editing) closeForm();
      Object.assign(E, { ch, slug, tl: null, notes: [], inT: null, outT: null, ioHist: [], nudges: {}, nudgeNote: {}, peaks: {}, musicNote: null });
      mix.db = {};  // volumes are per episode: the music note goes with them
      Object.assign(live, { on: false, buf: null, K: null });
      video.removeAttribute('src'); video.load();
    }
    video.pause();
    E.stills = list;
    if (!f) { setStill(null); empty(true); return; }
    empty(false); setStill(f);
    Stills.load(ch, slug); loadNotes();
  }
  function setStill(f) {
    if (E.editing && E.still !== f) closeForm();
    E.still = f; q('#editor').classList.toggle('still-mode', !!f); q('#ed-zoom').disabled = !!f;
    if (f) { q('#ed-img').src = f.url; tab('ed-pane-notes'); paintStill(); }
    else if (video.videoWidth) video.dispatchEvent(new Event('loadedmetadata'));  // back to the video: the frame takes its shape again (app.js)
    layout(); renderNotes();
  }
  function paintStill() {
    const f = E.still; if (!f) return;
    const R = Stills.get(E.ch, E.slug), v = R[f.name], box = q('#ed-srate'), unsent = Stills.summary(E.stills, E.ch, E.slug).unsent;
    q('#ed-sstrip').innerHTML = `<button type="button" class="ghost small" data-tovideo title="Volta para o vídeo do episódio">← Vídeo</button>` +
      E.stills.map(s => `<button type="button" class="ed-sth${Stills.cls(s, R[s.name])}${s === f ? ' cur' : ''}" data-still="${esc(s.name)}" title="${esc(s.name)}" aria-label="${esc(s.name)}"${s === f ? ' aria-current="true"' : ''}>
        <img src="/thumb?p=${encodeURIComponent(s.path)}&t=${s.at}" alt="" loading="lazy">${Stills.badge(s, R[s.name])}</button>`).join('');
    q('#ed-sstrip .cur').scrollIntoView({ block: 'nearest', inline: 'nearest' });
    box.dataset.name = f.name;
    Stills.keepFocus(box, () => { box.innerHTML = `<div class="ed-srate-h"><strong title="${esc(f.path)}">${esc(tf('Quadro {} de {}', E.stills.indexOf(f) + 1, E.stills.length))}</strong>${v && f.at > v.at ? '<span class="new">quadro novo</span>' : ''}</div>${Stills.controls(f, v)}
      ${stillInVideo(f) ? `<button type="button" class="ghost small" data-stillgo title="Abre o vídeo no instante deste quadro">Ver no vídeo (${esc(stillInVideo(f).shot || '')} ${fmt(stillInVideo(f).t)})</button>` : ''}
      ${unsent ? `<button type="button" class="ghost small" data-stsend title="Uma mensagem na conversa deste episódio: o que refazer e o que está aprovado">Mandar avaliação ao Claude (${unsent})</button>` : ''}`; });
  }
  function goStill(f) {
    if (!f || f === E.still) return;
    if (E.editing) { msg('Salve ou cancele a nota antes de trocar de quadro.'); return; }
    setStill(f);
  }
  const toVideo = () => { setStill(null); return E.tl ? Promise.resolve() : show(E.ch, E.slug); };
  q('#ed-sstrip').addEventListener('click', e => {
    if (e.target.closest('[data-tovideo]')) return toVideo();
    const b = e.target.closest('[data-still]'); if (b) goStill(E.stills.find(s => s.name === b.dataset.still));
  });
  Stills.bind(q('#ed-srate'), () => E.still && { ch: E.ch, slug: E.slug });
  const stillInVideo = f => (E.tl?.lanes.stills || []).find(s => s.name === f.name);
  async function stillGo(st) {  // from a still to its moment in the video
    if (E.editing) return msg('Salve ou cancele a nota antes de trocar de quadro.');
    await toVideo(); video.pause(); video.currentTime = st.t; draw();
  }
  q('#ed-srate').addEventListener('click', async e => {
    if (e.target.closest('[data-stillgo]')) return stillGo(stillInVideo(E.still));
    if (!e.target.closest('[data-stsend]')) return;
    e.target.disabled = true;
    const r = await Stills.send(E.ch, E.slug);
    msg(r.ok ? `${(await r.json()).sent} avaliação(ões) enviada(s) para a conversa deste episódio.` : 'O envio falhou. As avaliações continuam guardadas.');
    Stills.load(E.ch, E.slug);
  });
  document.addEventListener('stills', () => { paintStill(); draw(); });

  function empty(on) {
    q('#ed-empty').hidden = !on;
    for (const s of ['.ed-top', '.ed-split', '.ed-tl']) q('#editor ' + s).hidden = on;
    q('#ed-tipbar').hidden = on || tipOff();
    if (on) { video.removeAttribute('src'); video.load(); }
  }
  const mine = () => { const my = E.loading; return () => my === E.loading; };  // false once another episode/version loads
  async function loadNotes() {
    const still = mine(), r = await fetch(`/api/notes?ch=${E.ch}&slug=${encodeURIComponent(E.slug)}`), notes = r.ok ? await r.json() : [];
    if (!still()) return;
    E.notes = notes;
    renderNotes(); draw();
  }
  async function loadPeaks() {
    const stems = E.tl.lanes.stems || {}, still = mine();
    const want = Object.keys(stems).length ? Object.entries(stems).map(([k, u]) => [k, pathOf(u)]) : [['video', E.tl.video.path]];
    for (const [k, p] of want) {
      if (E.peaks[k]?.p === p) continue;
      const r = await fetch('/api/peaks?p=' + encodeURIComponent(p));
      const d = r.ok && await r.json();
      if (!still()) return;
      if (d) { E.peaks[k] = { p, d }; draw(); }
    }
  }

  // ---------- lanes on one canvas ----------
  const GUT = 84, RULER = 20;
  let W = 0, H = 0, rows = [];
  function lanes() {
    const L = E.tl?.lanes || {}, out = [['ruler', RULER]];
    if (L.shots?.length) out.push(['shots', 28]);
    if (L.beats?.length) out.push(['beats', 28]);
    if (L.words?.length) out.push(['words', 26]);
    if (L.words?.length && L.beats?.length) out.push(['pace', 22]);
    if (L.sfx?.length || L.beds?.length) out.push(['sfx', 44]);
    for (const k of Object.keys(E.peaks)) out.push(['wave:' + k, 34]);
    if (E.ret) out.push(['ret', 40]);
    if (checks().length || E.iss) out.push(['issues', 26]);
    out.push(['notes', 30]);
    const base = out.reduce((s, [, h]) => s + h, 0), room = q('.ed-tl').clientHeight;  // a taller panel stretches the lanes (up to 3x)
    const f = room > base ? Math.min(3, (room - RULER) / (base - RULER)) : 1;
    let y = 0; rows = out.map(([id, h]) => { const r = { id, y, h: id === 'ruler' ? h : Math.floor(h * f) }; y += r.h; return r; });
    return y;
  }
  function layout() {
    const h = lanes(), dpr = devicePixelRatio || 1;
    W = tlc.clientWidth; H = h;
    tlc.style.height = h + 'px'; tlc.width = W * dpr; tlc.height = h * dpr;
    tlc.getContext('2d').setTransform(dpr, 0, 0, dpr, 0, 0);
    const fr = q('#ed-frame');
    for (const c of [safeC, drawC]) { c.width = fr.clientWidth * dpr; c.height = fr.clientHeight * dpr; c.getContext('2d').setTransform(dpr, 0, 0, dpr, 0, 0); c._w = fr.clientWidth; c._h = fr.clientHeight; }
    safe(); strokes(); draw();
  }
  const ro = new ResizeObserver(() => visible() && layout());
  ro.observe(q('#editor')); ro.observe(q('.ed-tl')); ro.observe(q('#ed-frame'));  // the frame resizes with the side panel
  const X = t => GUT + (t - E.view.a) / (E.view.b - E.view.a) * (W - GUT);
  const T = x => E.view.a + (x - GUT) / (W - GUT) * (E.view.b - E.view.a);
  const LABEL = { ruler: '', shots: 'Cenas', beats: 'Beats', words: 'Fala', sfx: 'Efeitos', notes: 'Notas', pace: 'Ritmo', ret: 'Retenção', issues: 'Checagem' };

  // ---------- checks: ffmpeg's (black, frozen, silent, loudness), the engine's own, and pace rules from the lanes ----------
  const LONG_SHOT = 4, FAST = 3.8, HOOK = 3;  // seconds a shot may hold, words per second, seconds before the first cut
  const pace = () => { const L = E.tl?.lanes || {}; return (L.beats || []).map(b => ({ ...b, wps: beatWords(L, b).length / Math.max(0.3, b.t1 - b.t0) })); };
  const KIND = { black: 'Tela preta', freeze: 'Imagem parada', silence: 'Silêncio', loud: 'Volume', hook: 'Gancho', fast: 'Fala rápida', long: 'Cena longa' };
  const tf = (tpl, ...a) => { let i = 0; return I18N.t(tpl.replace(/\{\}/g, () => a[i++])); };  // fill, then translate the whole line
  function checks() {
    const L = E.tl?.lanes || {}, out = [], s = n => n.toFixed(1);
    if (!E.tl) return out;
    for (const i of E.iss?.items || []) out.push({ ...i, text: `${I18N.t(KIND[i.kind] || i.kind)} · ${s(i.t1 - i.t)} s` });
    const lu = E.iss?.lufs, pk = E.iss?.peak;
    if (lu != null && (lu > -9 || lu < -18)) out.push({ t: 0, t1: 0, kind: 'loud', text: tf('Volume {} LUFS: o YouTube pede perto de -14', s(lu)) });
    if (pk != null && pk > -0.5) out.push({ t: 0, t1: 0, kind: 'loud', text: tf('Pico de {} dBFS: pode distorcer', s(pk)) });
    for (const c of L.checks || []) out.push({ t: c.t, t1: c.t1 ?? c.t, kind: c.kind, text: c.text || c.kind, engine: true });
    const s0 = (L.shots || [])[0], w0 = (L.words || [])[0];
    if (s0 && s0.t1 - s0.t0 > HOOK) out.push({ t: 0, t1: s0.t1, kind: 'hook', text: tf('Primeira cena dura {} s: um corte antes de 3 s prende mais', s(s0.t1 - s0.t0)) });
    if (w0 && w0.t0 > 0.6) out.push({ t: 0, t1: w0.t0, kind: 'hook', text: tf('A fala começa só em {} s', s(w0.t0)) });
    for (const b of pace()) if (b.wps > FAST) out.push({ t: b.t0, t1: b.t1, kind: 'fast', text: tf('Beat {}: {} palavras por segundo', b.n, s(b.wps)) });
    for (const sh of L.shots || []) if (sh.t1 - sh.t0 > LONG_SHOT) out.push({ t: sh.t0, t1: sh.t1, kind: 'long', text: tf('Cena {} parada por {} s', sh.id, s(sh.t1 - sh.t0)) });
    return out.sort((a, b) => a.t - b.t);
  }
  const checkAt = (x, y) => rowAt(y)?.id === 'issues' && checks().find(c => x >= X(c.t) - 5 && x <= Math.max(X(c.t) + 5, X(c.t1)));
  const stillAt = (x, y) => rowAt(y)?.id === 'shots' && (E.tl.lanes.stills || []).find(s => Math.abs(X(s.t) - x) < 6);

  const short = f => f.split(/[\\/]/).pop().replace(/\.\w+$/, '');  // C:\...\pop_plop.wav -> pop_plop (the tooltip keeps the path)
  function draw() {
    if (!E.tl || !W) return;
    if (lanes() !== H) return layout();  // a waveform arrived: grow the canvas first
    const g = tlc.getContext('2d'), L = E.tl.lanes, css = getComputedStyle(q('#editor'));
    const c = n => css.getPropertyValue(n).trim();
    const BAR = { shots: c('--info'), beats: c('--warn'), words: c('--ok'), sfx: c('--accent'), notes: c('--text-dim'), pace: c('--warn'), ret: c('--info'), issues: c('--danger'),
      'wave:voice': c('--info'), 'wave:sfx': c('--ok'), 'wave:music': c('--ed-music'), 'wave:mix': c('--ok'), 'wave:video': c('--ok') };
    g.clearRect(0, 0, W, H);
    g.textBaseline = 'middle';
    const box = (t0, t1, r, fill, text, alpha = 1) => {
      const x0 = Math.max(GUT, X(t0)), x1 = Math.min(W, X(t1));
      if (x1 <= x0) return;
      g.globalAlpha = alpha; g.fillStyle = fill; g.beginPath(); g.roundRect(x0, r.y + 3, Math.max(1, x1 - x0 - 1), r.h - 6, 3); g.fill(); g.globalAlpha = 1;
      if (text && x1 - x0 > 18) { g.save(); g.beginPath(); g.rect(x0, r.y, x1 - x0 - 4, r.h); g.clip(); g.fillStyle = c('--text'); g.fillText(text, x0 + 5, r.y + r.h / 2); g.restore(); }
    };
    g.fillStyle = c('--bg'); g.fillRect(GUT, 0, W - GUT, H);
    for (const r of rows) {
      if (r.id === 'ruler') { g.fillStyle = c('--surface'); g.fillRect(GUT, r.y, W - GUT, r.h); }
      else if (rows.indexOf(r) % 2) { g.fillStyle = c('--surface'); g.globalAlpha = 0.45; g.fillRect(GUT, r.y, W - GUT, r.h); g.globalAlpha = 1; }
      g.font = '600 11.5px "Instrument Sans", sans-serif';
      if (r.id === 'ruler') {
        g.font = '10.5px "IBM Plex Mono", monospace';
        const span = E.view.b - E.view.a, step = [0.1, 0.5, 1, 2, 5, 10, 30].find(s => span / s < (W - GUT) / 70) || 60;
        for (let t = Math.ceil(E.view.a / step) * step; t <= E.view.b; t += step) {
          g.fillStyle = c('--border'); g.fillRect(X(t), r.y + 13, 1, 7);
          g.fillStyle = c('--text-faint'); g.fillText(fmt(t).replace(/^00:/, ''), X(t) + 3, r.y + 8);
        }
      }
      if (r.id === 'shots') {
        L.shots.forEach((s, i) => box(s.t0, s.t1, r, s.t1 - s.t0 > LONG_SHOT ? c('--danger') : i % 2 ? c('--info') : c('--ed-music'), [s.id, s.set, `${(s.t1 - s.t0).toFixed(1)} s`].filter(Boolean).join(' · '), 0.38));
        const R = L.stills?.length ? Stills.get(E.ch, E.slug) || {} : {};
        for (const st of L.stills || []) {  // the engine's stills on their shot, coloured by the user's ✓/✗
          const x = X(st.t), v = R[st.name]?.r; if (x < GUT || x > W) continue;
          g.fillStyle = v === 'ok' ? c('--ok') : v === 'bad' ? c('--danger') : c('--text'); g.strokeStyle = c('--bg'); g.lineWidth = 1.5;
          g.beginPath(); g.roundRect(x - 5, r.y + r.h - 13, 10, 10, 2); g.fill(); g.stroke();
        }
      }
      if (r.id === 'pace') pace().forEach(b => {
        const col = b.wps > FAST ? c('--danger') : b.wps > 3 ? c('--warn') : c('--ok'), hh = Math.min(1, b.wps / 5) * (r.h - 6);
        const x0 = Math.max(GUT, X(b.t0)), x1 = Math.min(W, X(b.t1)); if (x1 <= x0) return;
        g.globalAlpha = 0.5; g.fillStyle = col; g.fillRect(x0, r.y + r.h - 3 - hh, Math.max(1, x1 - x0 - 1), hh); g.globalAlpha = 1;
        if (x1 - x0 > 50) { g.fillStyle = c('--text-dim'); g.fillText(`${b.wps.toFixed(1)} w/s`, x0 + 4, r.y + r.h / 2); }
      });
      if (r.id === 'ret') {  // share of viewers still watching (1 = all of them), over the video's length
        const top = Math.max(1, ...E.ret.map(p => p[1])), yv = v => r.y + r.h - 3 - v / top * (r.h - 6);
        g.strokeStyle = c('--text-faint'); g.setLineDash([3, 3]); g.beginPath(); g.moveTo(GUT, yv(1)); g.lineTo(W, yv(1)); g.stroke(); g.setLineDash([]);
        g.strokeStyle = c('--info'); g.lineWidth = 1.5; g.beginPath();
        E.ret.forEach(([f, v], i) => { const x = X(f * dur()); i ? g.lineTo(x, yv(v)) : g.moveTo(x, yv(v)); }); g.stroke();
      }
      if (r.id === 'issues') {
        let free = 0;  // a label only where the previous one ended: overlapping checks keep their box, the tooltip has the text
        for (const k of checks().sort((a, b) => a.t - b.t)) {
          const lab = X(k.t) >= free ? k.text : '';
          if (lab) free = X(k.t) + Math.min(g.measureText(lab).width, Math.max(0, X(k.t1) - X(k.t))) + 12;
          box(k.t, Math.max(k.t1, k.t + (E.view.b - E.view.a) / (W - GUT) * 4), r, k.engine ? c('--warn') : c('--danger'), lab, 0.3);
          g.fillStyle = k.engine ? c('--warn') : c('--danger'); g.fillRect(Math.max(GUT, X(k.t)) - 0.5, r.y + 3, 2, r.h - 6);
        }
        if (E.iss?.lufs != null) {  // on a backing so a check at the very end stays readable
          const t = `${E.iss.lufs.toFixed(1)} LUFS`, w = g.measureText(t).width;
          g.fillStyle = c('--bg'); g.fillRect(W - w - 12, r.y + 3, w + 12, r.h - 6); g.fillStyle = c('--text-dim'); g.fillText(t, W - w - 6, r.y + r.h / 2);
        }
      }
      if (r.id === 'beats') L.beats.forEach((b, i) => box(b.t0, b.t1, r, c('--warn'), `${b.n} ${b.text}`, i % 2 ? 0.2 : 0.28));
      if (r.id === 'words') L.words.forEach(w => box(w.t0, w.t1, r, c('--ok'), w.w, 0.16));
      g.font = '500 11.5px "Instrument Sans", sans-serif';
      if (r.id === 'sfx') {
        const band = (L.beds || []).length ? 16 : 0, top = r.h - band;
        (L.beds || []).forEach(b => box(b.t0, b.t1, { y: r.y + top - 2, h: band + 2 }, c('--info'), short(b.file), 0.22));
        const free = [0, 0], labels = [];  // where each label tier is free again; labels go on top of every marker
        L.sfx.filter(s => s.t != null).map(s => ({ s, n: E.nudges[s.i] })).map(o => ({ ...o, x: X(o.s.t + (o.n?.dt || 0)) }))
          .sort((a, b) => a.x - b.x).forEach(({ s, n, x }) => {
            if (x < GUT || x > W) return;
            if (n?.dt) { g.fillStyle = c('--text-faint'); g.fillRect(X(s.t), r.y + 4, 1, top - 8); }
            g.fillStyle = n ? c('--warn') : c('--accent');
            g.beginPath(); g.moveTo(x, r.y + 2); g.lineTo(x + 5, r.y + 9); g.lineTo(x - 5, r.y + 9); g.fill();
            g.fillRect(x - 0.5, r.y + 9, 1, top - 11);
            const name = short(s.file), w = g.measureText(name).width, tier = free.findIndex(f => x + 7 >= f);
            if (tier < 0 || top < 22) return;
            labels.push([name, x + 7, r.y + 9 + tier * Math.min(14, (top - 9) / 2) + 3, w]);
            free[tier] = x + 7 + w + 8;
          });
        for (const [name, x, y, w] of labels) { g.fillStyle = c('--bg'); g.fillRect(x - 3, y - 7, w + 6, 14); g.fillStyle = c('--text'); g.fillText(name, x, y); }
      }
      if (r.id.startsWith('wave:')) {
        const d = E.peaks[r.id.slice(5)]?.d || [], mid = r.y + r.h / 2, k = (r.h - 6) / 256;
        g.fillStyle = BAR[r.id] || c('--ok');
        const per = (E.view.b - E.view.a) * 100 / (W - GUT);
        for (let x = GUT; x < W; x++) {
          const i0 = Math.floor((T(x)) * 100), i1 = Math.max(i0 + 1, Math.floor(i0 + per));
          let mn = 0, mx = 0;
          for (let i = Math.max(0, i0); i < Math.min(d.length, i1); i++) { if (d[i][0] < mn) mn = d[i][0]; if (d[i][1] > mx) mx = d[i][1]; }
          if (mx - mn > 0) g.fillRect(x, mid - mx * k, 1, (mx - mn) * k || 1);
        }
      }
      if (r.id === 'notes') {
        let free = 0;
        const sorted = E.notes.filter(n => !isStill(n)).map(n => ({ ...n, _t: nt(n) })).sort((a, b) => a._t[0] - b._t[0]);
        const alphaOf = n => (n.video === E.tl.video.name ? 1 : n.anchor ? 0.6 : 0.35) * (shows(n) ? 1 : 0.25);
        sorted.forEach(n => {  // marks first, then the labels on top of them
          const alpha = alphaOf(n), col = n.status === 'resolvida' ? c('--ok') : n.status === 'enviada' ? c('--info') : c('--warn'), [t0, t1] = n._t;
          if (t1 - t0 > 1e-6) box(t0, t1, r, col, '', alpha * 0.45);
          g.globalAlpha = alpha; g.fillStyle = col; g.beginPath(); g.arc(X(t0), r.y + r.h / 2, 4.5, 0, 7); g.fill(); g.globalAlpha = 1;
        });
        sorted.forEach(n => {
          const alpha = alphaOf(n), x = Math.max(GUT, X(n._t[0])) + 9, text = n.text.length > 34 ? n.text.slice(0, 33) + '…' : n.text;
          if (x < free || X(n._t[0]) > W) return;
          const w = g.measureText(text).width;
          g.fillStyle = c('--bg'); g.fillRect(x - 3, r.y + r.h / 2 - 8, w + 6, 16);  // later notes' dots stay under the text
          g.globalAlpha = alpha; g.fillStyle = c('--text'); g.fillText(text, x, r.y + r.h / 2); g.globalAlpha = 1;
          free = x + w + 10;
        });
      }
    }
    // the label column: a thin coloured bar per lane, like a mixing desk
    g.fillStyle = c('--surface'); g.fillRect(0, 0, GUT, H);
    g.fillStyle = c('--border'); g.fillRect(GUT - 1, 0, 1, H);
    g.font = '500 12px "Instrument Sans", sans-serif';
    for (const r of rows) {
      if (r.id === 'ruler') continue;
      g.fillStyle = c('--border'); g.fillRect(0, r.y, W, 1);
      g.fillStyle = BAR[r.id] || c('--text-dim'); g.beginPath(); g.roundRect(8, r.y + 6, 3, r.h - 12, 1.5); g.fill();
      g.fillStyle = c('--text-dim'); g.fillText(I18N.t(r.id.startsWith('wave:') ? STEM[r.id.slice(5)] || 'Áudio' : LABEL[r.id]), 18, r.y + r.h / 2);
    }
    g.font = '600 11px "IBM Plex Mono", monospace';
    if (E.inT != null || E.outT != null) {
      const a = Math.min(E.inT ?? E.outT, E.outT ?? E.inT), b = Math.max(E.inT ?? E.outT, E.outT ?? E.inT), xa = Math.max(GUT, X(a));
      g.fillStyle = c('--warn'); g.globalAlpha = 0.12; g.fillRect(xa, 0, Math.max(2, Math.min(W, X(b)) - xa), H); g.globalAlpha = 1;
      for (const [t, l] of [[E.inT, 'I'], [E.outT, 'O']]) {
        if (t == null || X(t) < GUT || X(t) > W) continue;
        const x = X(t), fx = l === 'I' ? x : x - 14;
        g.fillStyle = c('--warn'); g.fillRect(x - 0.5, 0, 1.5, H); g.beginPath(); g.roundRect(fx, 1, 14, 15, 2); g.fill();
        g.fillStyle = c('--accent-text'); g.fillText(l, fx + 4, 9);
      }
    }
    const io = q('#ed-io'); io.hidden = E.inT == null && E.outT == null;
    if (!io.hidden) q('#ed-io-t').textContent = [E.inT != null && `I ${fmt(E.inT)}`, E.outT != null && `O ${fmt(E.outT)}`,
      range() && `${(range()[1] - range()[0]).toFixed(2)} s`].filter(Boolean).join(' · ');
    q('#ed-zoom').setAttribute('aria-pressed', String(E.view.a > 0 || E.view.b < dur()));
    const px = X(now());
    if (px >= GUT && px <= W) {  // the playhead, with a handle on the ruler
      g.fillStyle = c('--accent'); g.fillRect(px - 0.75, 0, 1.5, H);
      g.beginPath(); g.moveTo(px - 6, 1); g.lineTo(px + 6, 1); g.lineTo(px + 6, 10); g.lineTo(px, 16); g.lineTo(px - 6, 10); g.closePath(); g.fill();
    }
    q('#ed-time').textContent = `${fmt(now())} · f ${frameAt(now())}`;
    if (cmp.tl) sync();
    if (E.editing && E.editing.at !== frameAt(now())) { E.editing.at = frameAt(now()); strokes(); strip(); }  // each frame shows its own drawing
  }
  (function loop() { if (visible() && !video.paused) draw(); requestAnimationFrame(loop); })();

  // ---------- safe zone: YouTube Shorts on 1080x1920, YouTube's player on 1920x1080 (a horizontal video) ----------
  // horizontal: the title bar (top 100 px, on pause and in embeds), the controls and progress bar (bottom 140 px, captions sit just above)
  // and 5 % title-safe sides (TVs crop them); vertical: the Shorts app's title, buttons and description
  const SAFE = {
    tall: { u: 1080, block: [[0, 0, 1080, 240], [0, 1540, 1080, 380], [0, 240, 60, 1300], [960, 240, 120, 1300], [880, 720, 80, 820]],
            edge: [[60, 240], [960, 240], [960, 720], [880, 720], [880, 1540], [60, 1540]] },
    wide: { u: 1920, block: [[0, 0, 1920, 100], [0, 940, 1920, 140], [0, 100, 96, 840], [1824, 100, 96, 840]],
            edge: [[96, 100], [1824, 100], [1824, 940], [96, 940]] },
  };
  let tipsWide = null;
  function tips(wide) {  // the two buttons say which player they draw
    if (tipsWide === wide) return; tipsWide = wide;
    q('#ed-safe').title = I18N.t(wide ? 'Mostra a área livre do player do YouTube: título, controles e bordas' : 'Mostra a zona segura do YouTube Shorts');
    q('#ed-phone').setAttribute('aria-label', I18N.t(wide ? 'Prévia no player' : 'Prévia no celular'));
    q('#ed-phone').title = I18N.t(wide ? 'Mostra o título e os controles do player do YouTube por cima do vídeo' : 'Mostra os botões e textos do app do YouTube por cima do vídeo, como no celular');
  }
  function safe() {
    const g = safeC.getContext('2d'), w = safeC._w, h = safeC._h, wide = w > h, Z = SAFE[wide ? 'wide' : 'tall'], k = w / Z.u;
    g.clearRect(0, 0, w, h); tips(wide);
    if (q('#ed-phone').getAttribute('aria-pressed') === 'true') (wide ? desk : phone)(g, k);
    if (q('#ed-safe').getAttribute('aria-pressed') !== 'true') return;
    g.fillStyle = BLOCK;
    for (const [x, y, ww, hh] of Z.block) g.fillRect(x * k, y * k, ww * k, hh * k);
    g.strokeStyle = getComputedStyle(safeC).getPropertyValue('--danger').trim(); g.lineWidth = 1.5; g.setLineDash([5, 4]);  // the safe area's own outline
    g.beginPath(); Z.edge.forEach(([x, y], i) => g[i ? 'lineTo' : 'moveTo'](x * k, y * k)); g.closePath(); g.stroke(); g.setLineDash([]);
  }
  function desk(g, k) {  // a sketch of YouTube's player on a horizontal video (1920x1080 units), paused: title on top, controls below
    g.save(); g.scale(k, k);
    for (const [y0, y1, a, b] of [[0, 160, .6, 0], [860, 1080, 0, .7]]) {
      const gr = g.createLinearGradient(0, y0, 0, y1); gr.addColorStop(0, `rgba(0,0,0,${a})`); gr.addColorStop(1, `rgba(0,0,0,${b})`);
      g.fillStyle = gr; g.fillRect(0, y0, 1920, y1 - y0);
    }
    g.fillStyle = g.strokeStyle = 'rgba(255,255,255,.95)'; g.lineWidth = 6; g.textBaseline = 'middle'; g.lineCap = 'round';
    g.beginPath(); g.arc(70, 60, 34, 0, 7); g.fill();  // channel avatar and the video's title
    g.font = '500 40px "Instrument Sans", sans-serif'; g.textAlign = 'left'; g.fillText(I18N.t('Título do vídeo'), 124, 60);
    g.fillStyle = 'rgba(255,255,255,.3)'; g.fillRect(24, 990, 1872, 8);  // progress bar, a third played
    g.fillStyle = '#f03'; g.fillRect(24, 990, 624, 8); g.beginPath(); g.arc(648, 994, 14, 0, 7); g.fill();
    g.fillStyle = 'rgba(255,255,255,.95)';
    g.beginPath(); g.moveTo(52, 1022); g.lineTo(52, 1062); g.lineTo(86, 1042); g.closePath(); g.fill();  // play, next, volume
    g.beginPath(); g.moveTo(124, 1026); g.lineTo(124, 1058); g.lineTo(150, 1042); g.closePath(); g.fill(); g.fillRect(152, 1026, 6, 32);
    g.beginPath(); g.moveTo(196, 1034); g.lineTo(208, 1034); g.lineTo(224, 1022); g.lineTo(224, 1062); g.lineTo(208, 1050); g.lineTo(196, 1050); g.closePath(); g.fill();
    g.font = '500 30px "Instrument Sans", sans-serif'; g.fillText(`${fmt(now()).replace(/\.\d+$/, '')} / ${fmt(dur()).replace(/\.\d+$/, '')}`, 260, 1043);
    g.strokeRect(1600, 1026, 44, 32); g.font = '700 18px sans-serif'; g.textAlign = 'center'; g.fillText('CC', 1622, 1043);  // captions, settings, theater, full screen
    g.beginPath(); g.arc(1700, 1042, 15, 0, 7); g.stroke();
    g.strokeRect(1752, 1028, 50, 30);
    g.beginPath(); for (const [x, y, dx, dy] of [[1840, 1024, 1, 1], [1880, 1024, -1, 1], [1840, 1060, 1, -1], [1880, 1060, -1, -1]]) { g.moveTo(x, y + dy * 12); g.lineTo(x, y); g.lineTo(x + dx * 12, y); } g.stroke();
    g.restore();
  }
  function phone(g, k) {  // a sketch of the Shorts player on top of the video (1080x1920 units): what covers the picture on a phone
    g.save(); g.scale(k, k);
    g.fillStyle = g.strokeStyle = 'rgba(255,255,255,.92)'; g.shadowColor = 'rgba(0,0,0,.6)'; g.shadowBlur = 8; g.lineWidth = 7; g.textBaseline = 'middle';
    const grad = g.createLinearGradient(0, 1480, 0, 1920); grad.addColorStop(0, 'rgba(0,0,0,0)'); grad.addColorStop(1, 'rgba(0,0,0,.55)');
    g.save(); g.shadowBlur = 0; g.fillStyle = grad; g.fillRect(0, 1480, 1080, 440); g.restore();
    g.beginPath(); g.arc(880, 110, 26, 0, 7); g.moveTo(899, 129); g.lineTo(925, 155); g.stroke();  // search
    for (const y of [92, 110, 128]) { g.beginPath(); g.arc(1000, y, 5, 0, 7); g.fill(); }  // menu
    g.font = '600 30px "Instrument Sans", sans-serif'; g.textAlign = 'center';
    [['♥', '12K'], ['✖', I18N.t('Não gostei')], ['💬', '345'], ['➦', I18N.t('Compartilhar')], ['↻', 'Remix']].forEach(([ic, l], i) => {
      const y = 960 + i * 165;
      g.save(); g.shadowBlur = 0; g.fillStyle = 'rgba(0,0,0,.35)'; g.beginPath(); g.arc(1000, y, 50, 0, 7); g.fill(); g.restore();
      g.font = '44px sans-serif'; g.fillText(ic, 1000, y + 2); g.font = '600 26px "Instrument Sans", sans-serif'; g.fillText(l, 1000, y + 78);
    });
    g.beginPath(); g.roundRect(964, 1790, 72, 72, 12); g.stroke();  // the sound's cover
    g.textAlign = 'left'; g.beginPath(); g.arc(96, 1640, 38, 0, 7); g.fill();
    const name = '@' + (E.ch || 'canal'); g.font = '600 34px "Instrument Sans", sans-serif'; g.fillText(name, 150, 1640);
    const sx = 150 + g.measureText(name).width + 24, sub = I18N.t('Inscrever-se');
    g.shadowBlur = 0; g.font = '600 28px "Instrument Sans", sans-serif';
    g.fillStyle = '#fff'; g.beginPath(); g.roundRect(sx, 1612, g.measureText(sub).width + 48, 56, 28); g.fill();
    g.fillStyle = '#000'; g.fillText(sub, sx + 24, 1640);
    g.shadowBlur = 8; g.fillStyle = 'rgba(255,255,255,.92)'; g.font = '32px "Instrument Sans", sans-serif';
    g.fillText(I18N.t('Título do vídeo e descrição #shorts'), 60, 1730); g.fillText('♪ ' + I18N.t('Som original'), 60, 1810);
    g.shadowBlur = 0; g.fillStyle = 'rgba(255,255,255,.35)'; g.fillRect(0, 1912, 1080, 8);
    g.restore();
  }
  q('#ed-safe').onclick = q('#ed-phone').onclick = e => { e.currentTarget.setAttribute('aria-pressed', String(e.currentTarget.getAttribute('aria-pressed') !== 'true')); safe(); };

  // ---------- drawing: each frame of the note has its own strokes ----------
  let cur = null;
  const cs = (make = false) => {  // the strokes of the frame on screen, while a note is open
    const d = E.editing?.draws, f = frameAt(now());
    if (d && make && !d[f]) d[f] = [];
    return d?.[f] || [];
  };
  function strokes(g = drawC.getContext('2d'), w = drawC._w, h = drawC._h, lw = 4, list = [...cs(), ...(cur ? [cur] : [])]) {
    g.clearRect(0, 0, w, h);
    g.strokeStyle = g.fillStyle = '#ff3b30'; g.lineWidth = lw; g.lineCap = g.lineJoin = 'round';
    for (const s of list) {
      const p = s.pts.map(([x, y]) => [x * w, y * h]);
      if (p.length < 2) continue;
      g.beginPath(); g.moveTo(...p[0]); p.slice(1).forEach(q => g.lineTo(...q)); g.stroke();
      if (s.kind === 'arrow') {
        const [x0, y0] = p[0], [x1, y1] = p[p.length - 1], a = Math.atan2(y1 - y0, x1 - x0), L = lw * 4;
        g.beginPath(); g.moveTo(x1, y1);
        g.lineTo(x1 - L * Math.cos(a - 0.5), y1 - L * Math.sin(a - 0.5)); g.lineTo(x1 - L * Math.cos(a + 0.5), y1 - L * Math.sin(a + 0.5)); g.fill();
      }
    }
  }
  const rel = e => { const b = drawC.getBoundingClientRect(); return [(e.clientX - b.left) / b.width, (e.clientY - b.top) / b.height]; };
  drawC.addEventListener('pointerdown', e => {
    if (!E.editing) return;
    video.pause(); drawC.setPointerCapture(e.pointerId); cur = { kind: E.pen, pts: [rel(e)] };
  });
  drawC.addEventListener('pointermove', e => {
    if (!cur) return;
    if (cur.kind === 'arrow') cur.pts = [cur.pts[0], rel(e)]; else cur.pts.push(rel(e));
    strokes();
  });
  drawC.addEventListener('pointerup', () => {
    if (!cur) return;
    const ed = E.editing, f = frameAt(now());
    cs(true).push(cur); cur = null; ed.dirty.add(f);
    if (!ed.cands.includes(f)) ed.cands = [...ed.cands, f].sort((a, b) => a - b);
    ed.pick.add(f);  // drawing on a frame sends it
    strokes(); strip();
  });
  document.querySelectorAll('[data-pen]').forEach(b => b.onclick = () => {
    E.pen = b.dataset.pen; document.querySelectorAll('[data-pen]').forEach(x => x.setAttribute('aria-pressed', String(x === b)));
    if (!E.editing && (E.tl || E.still)) openForm();  // no note open: the tool starts one on this frame, like N
  });
  const rail = on => { q('#ed-undo').disabled = !on; };
  q('#ed-frame').addEventListener('click', () => { if ((E.tl || E.still) && !E.editing) openForm(); });  // click the picture: a note on this frame
  const unstroke = () => { if (cs().pop()) { E.editing.dirty.add(frameAt(now())); strokes(); strip(); } };
  q('#ed-undo').onclick = unstroke;
  function drawingURL(list) {
    const c = document.createElement('canvas'), im = q('#ed-img');
    c.width = (E.still ? im.naturalWidth : E.tl.video.w) || 1080; c.height = (E.still ? im.naturalHeight : E.tl.video.h) || 1920;
    strokes(c.getContext('2d'), c.width, c.height, Math.max(4, c.width / 160), list);
    return c.toDataURL('image/png');
  }

  // ---------- frame strip: the user picks which frames go with the note ----------
  const tv = Object.assign(document.createElement('video'), { muted: true, preload: 'auto' }), thC = document.createElement('canvas');
  thC.width = 72; thC.height = 128;
  const once = (el, ev) => new Promise(r => { el.addEventListener(ev, r, { once: true }); setTimeout(r, 4000); });
  let thQ = Promise.resolve();
  function thumb(ed, f) {  // a small picture of frame f, cut from a hidden second player
    if (f in ed.th) return;
    ed.th[f] = null;
    thQ = thQ.then(async () => {
      if (E.editing !== ed) return;
      if (tv.dataset.src !== E.tl.video.url) { tv.dataset.src = tv.src = E.tl.video.url; await once(tv, 'loadeddata');
        const s = 128 / Math.max(tv.videoWidth, tv.videoHeight, 1); thC.width = Math.round(tv.videoWidth * s) || 72; thC.height = Math.round(tv.videoHeight * s) || 128; }
      const seen = once(tv, 'seeked'); tv.currentTime = (f + 0.5) / fps(); await seen;
      thC.getContext('2d').drawImage(tv, 0, 0, thC.width, thC.height);
      ed.th[f] = thC.toDataURL('image/jpeg', 0.8); strip();
    }).catch(() => {});
  }
  function candidates(t0, t1) {  // in, out and evenly between, about every half second (10 at most)
    const a = frameAt(t0), b = frameAt(t1);
    if (b <= a) return [a];
    const n = Math.min(10, Math.max(2, Math.round((t1 - t0) / 0.5) + 1));
    return [...new Set(Array.from({ length: n }, (_, i) => Math.round(a + (b - a) * i / (n - 1))))];
  }
  function strip() {
    const ed = E.editing; if (!ed || E.still) return;  // a still has one picture: no strip
    const at = frameAt(now());
    q('#ed-strip').innerHTML = ed.cands.map(f => {
      const src = ed.had[f] && !ed.dirty.has(f) ? `/file?p=${encodeURIComponent(ed.had[f])}` : ed.th[f];
      if (!src) thumb(ed, f);
      return `<div class="ed-fr${ed.pick.has(f) ? ' on' : ''}${f === at ? ' cur' : ''}" data-f="${f}" title="Frame ${f} (${fmt(f / fps())}). Clique para ver e desenhar nele.">
        ${src ? `<img src="${src}" alt="">` : '<span class="ed-fr-blank"></span>'}
        <button type="button" class="ed-pick" aria-pressed="${ed.pick.has(f)}" title="${ed.pick.has(f) ? 'Vai com a nota. Clique para tirar.' : 'Clique para mandar este frame com a nota'}">✓</button>
        <span class="ed-fr-n">${f}${ed.draws[f]?.length ? ' ✎' : ''}</span></div>`;
    }).join('');
    const n = ed.pick.size;
    q('#ed-pickn').textContent = n ? `${n} ${n > 1 ? 'fotos vão' : 'foto vai'} com a nota` : 'Nenhuma foto: só o texto vai';
    q('#ed-addf').disabled = ed.cands.includes(at);
    q('#ed-useio').hidden = !ed.id || !range();
  }
  q('#ed-strip').addEventListener('click', e => {
    const fr = e.target.closest('.ed-fr'), ed = E.editing; if (!fr || !ed) return;
    const f = +fr.dataset.f;
    if (e.target.closest('.ed-pick')) { ed.pick.has(f) ? ed.pick.delete(f) : ed.pick.add(f); strip(); return; }
    video.pause(); video.currentTime = (f + 0.5) / fps(); draw();
  });
  q('#ed-addf').onclick = () => {
    const ed = E.editing, f = frameAt(now());
    if (!ed.cands.includes(f)) ed.cands = [...ed.cands, f].sort((a, b) => a - b);
    ed.pick.add(f); strip();
  };
  q('#ed-useio').onclick = () => {  // move an existing note to the range marked now
    const ed = E.editing, [t0, t1] = range();
    Object.assign(ed, { t0, t1 });
    ed.cands = [...new Set([...ed.pick, ...candidates(t0, t1)])].sort((a, b) => a - b);
    formAt(); strip();
  };

  // ---------- notes ----------
  function ctx(t0, t1 = t0) {
    const L = E.tl?.lanes || {};
    const s = (L.shots || []).find(s => s.t0 <= t0 && t0 < s.t1), b = (L.beats || []).find(b => b.t0 <= t0 && t0 <= b.t1);
    const w = (L.words || []).filter(w => w.t1 >= t0 - 1 && w.t0 <= t1 + 1).map(w => w.w).join(' ');
    return [s && (s.set ? `${s.id} set ${s.set}` : s.id), b && `beat ${b.n}`, w && `“${w}”`].filter(Boolean).join(' · ');
  }
  const when = n => n.t1 - n.t0 > 1e-6 ? `${fmt(n.t0)}–${fmt(n.t1)}` : fmt(n.t0);
  const range = () => E.inT != null && E.outT != null && Math.abs(E.outT - E.inT) > 1e-6 ? [Math.min(E.inT, E.outT), Math.max(E.inT, E.outT)] : null;
  function shotsOf(t0, t1) {  // the frames picked by default for a range: in, out, and one about every second between (5 at most)
    const a = frameAt(t0), b = frameAt(t1);
    if (b <= a) return [a];
    const n = Math.min(5, Math.max(2, Math.round(t1 - t0) + 1));
    return [...new Set(Array.from({ length: n }, (_, i) => Math.round(a + (b - a) * i / (n - 1))))];
  }
  const imgsOf = n => n.imgs || (n.img ? [{ f: n.frame, img: n.img }] : []);
  const formAt = () => { const ed = E.editing, c = ctx(ed.t0, ed.t1); q('#ed-form-at').textContent = E.still ? E.still.name : when(ed) + (c ? ' · ' + c : ''); };
  function openForm(note = null) {
    video.pause();
    const a = (!E.still && range()) || [now(), now()], had = Object.fromEntries((note ? imgsOf(note) : []).map(i => [i.f, i.img]));
    const pick = note ? Object.keys(had).map(Number) : shotsOf(a[0], a[1]);
    const t0 = note?.t0 ?? a[0], t1 = note?.t1 ?? a[1];
    E.editing = { id: note?.id, t0, t1, had, th: {}, dirty: new Set(), pick: new Set(pick), at: null,
      cands: [...new Set([...pick, ...candidates(t0, t1)])].sort((x, y) => x - y),
      draws: Object.fromEntries(Object.entries(note?.strokes || {}).map(([f, v]) => [+f, structuredClone(v)])) };
    if (!E.still) video.currentTime = ((pick[0] ?? frameAt(t0)) + 0.5) / fps();
    drawC.classList.add('on'); rail(true); tab('ed-pane-notes');
    q('#ed-save').textContent = note ? 'Salvar' : 'Salvar nota';
    q('#ed-text').value = note?.text || '';
    formAt(); renderNotes(); strip(); strokes();
    q('#ed-text').focus();
  }
  function closeForm() {
    E.editing = null; strokes();
    drawC.classList.remove('on'); rail(false);
    renderNotes();
  }
  q('#ed-add').onclick = () => openForm();
  q('#ed-cancel').onclick = closeForm;
  q('#ed-text').addEventListener('keydown', e => {
    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); q('#ed-form').requestSubmit(); }
    else if (e.key === 'Escape') { e.preventDefault(); closeForm(); }
  });
  q('#ed-form').onsubmit = async e => {
    e.preventDefault();
    const text = q('#ed-text').value.trim(), ed = E.editing;
    if (!text) { q('#ed-text').focus(); return; }
    const picks = [...ed.pick].sort((a, b) => a - b), ch = E.ch, slug = E.slug, F = fps();
    const t0 = picks.length ? Math.min(ed.t0, picks[0] / F) : ed.t0, t1 = picks.length ? Math.max(ed.t1, picks.at(-1) / F) : ed.t1;
    const drawings = Object.fromEntries(picks.filter(f => ed.draws[f]?.length && (ed.dirty.has(f) || !ed.had[f])).map(f => [f, drawingURL(ed.draws[f])]));
    const strokesOut = Object.fromEntries(picks.filter(f => ed.draws[f]?.length).map(f => [f, ed.draws[f]]));
    const changed = !ed.id || picks.join() !== Object.keys(ed.had).map(Number).sort((a, b) => a - b).join() || ed.dirty.size;
    closeForm(); if (!ed.id) markIO(null, null); draw();
    const anchor = !E.still && (!ed.id || E.notes.find(n => n.id === ed.id)?.video === curName()) ? anchorSpan(t0, t1) : undefined;  // the words under it
    const r = await post('/api/note', { ch, slug, note: ed.id ? { id: ed.id, text, t0, t1, anchor } : { video: curName(), t0, t1, frame: picks[0] ?? frameAt(t0), text, anchor } });
    if (!r.ok) { msg('Não consegui salvar a nota.'); return; }
    const n = await r.json();
    if (changed && (picks.length || ed.id)) {  // "Mandar" waits for the pictures, so no note reaches Claude without them
      E.pending++; renderNotes();
      try {
        const rf = await post('/api/note_frame', { ch, slug, id: n.id, video: E.still ? E.still.path : E.tl.video.path, frames: picks, drawings, strokes: strokesOut, keep: !!ed.id, redo: [...ed.dirty] });
        if (!rf.ok) msg('A nota foi salva, mas as fotos falharam.');
      } finally { E.pending--; }
    }
    loadNotes();
  };
  // ---------- status filter: the list shows only one status, the timeline fades the others ----------
  const FILT = { todas: 'Todas', aberta: 'Abertas', enviada: 'Enviadas', resolvida: 'Resolvidas' };
  try { E.filter = FILT[localStorage.getItem('ss.ed.filter')] ? localStorage.getItem('ss.ed.filter') : 'todas'; } catch { E.filter = 'todas'; }
  const shows = n => E.filter === 'todas' || n.status === E.filter || n.id === E.editing?.id;  // the note being edited stays
  const filt = document.createElement('div');
  filt.className = 'ed-filter'; filt.setAttribute('role', 'group'); filt.setAttribute('aria-label', 'Filtrar notas por situação');
  filt.innerHTML = Object.entries(FILT).map(([f, l]) => `<button type="button" data-filter="${f}" aria-pressed="false">${f === 'todas' ? '' : `<i class="ed-dot ${f}"></i>`}<span class="n">0</span><span class="l">${l}</span></button>`).join('');
  q('#ed-pane-notes').prepend(filt);
  filt.onclick = e => {
    const b = e.target.closest('[data-filter]'); if (!b) return;
    E.filter = b.dataset.filter; try { localStorage.setItem('ss.ed.filter', E.filter); } catch {}
    renderNotes(); draw();
  };
  const calm = matchMedia('(prefers-reduced-motion: reduce)');
  function renderNotes(fade = true) {
    const form = q('#ed-form'), list = q('#ed-notes'), ed = E.editing;
    const open = E.notes.filter(n => n.status === 'aberta').length;
    q('#ed-nc').textContent = E.notes.length;
    q('#ed-send').innerHTML = E.pending ? 'Salvando fotos…' : `Mandar ao Claude <span class="count">${open}</span>`; q('#ed-send').disabled = !open || E.pending > 0;  // all open notes, whatever the filter
    const why = q('#ed-send-why');  // a grey button says why it is grey
    why.textContent = open || E.pending ? '' : E.notes.length ? 'Nenhuma nota aberta. As outras já foram enviadas ou resolvidas.'
      : E.still ? 'Nenhuma nota aberta. Clique no quadro para criar a primeira.' : 'Nenhuma nota aberta. Clique no vídeo para criar a primeira.';
    why.hidden = !why.textContent || !!ed; q('#ed-send').hidden = !!ed;  // an open form gets the room; Salvar comes first
    filt.querySelectorAll('[data-filter]').forEach(b => {
      const f = b.dataset.filter, k = f === 'todas' ? E.notes.length : E.notes.filter(n => n.status === f).length;
      b.setAttribute('aria-pressed', String(f === E.filter)); b.title = b.ariaLabel = `${FILT[f]}: ${k}`; b.querySelector('.n').textContent = k; b.classList.toggle('zero', !k);
    });
    if (fade && E.filter === E.shownFilter && !calm.matches) {  // a card whose status left the filter fades out instead of jumping
      const gone = [...list.querySelectorAll(':scope > .ed-note[data-id]:not(.editing):not([data-leaving])')]
        .filter(li => { const n = E.notes.find(n => n.id === li.dataset.id); return n && !shows(n); });
      if (gone.length) {
        Promise.all(gone.map(li => { li.dataset.leaving = 1; return li.animate([{ opacity: getComputedStyle(li).opacity, height: li.offsetHeight + 'px' },
          { opacity: 0, height: 0, paddingTop: 0, paddingBottom: 0, borderWidth: 0 }], { duration: 200, easing: 'ease-out', fill: 'forwards' }).finished; }))
          .then(() => renderNotes(false));
        return;
      }
    }
    E.shownFilter = E.filter;
    list.before(form);  // out of the list before it is rebuilt
    const older = n => !isStill(n) && E.tl && n.video !== curName() && n.status !== 'resolvida';  // asked about on a newer version
    list.innerHTML = E.notes.filter(shows).sort((a, b) => nt(a)[0] - nt(b)[0]).map(n => `
      <li class="ed-note ${n.status}${n.video === curName() ? '' : ' other'}" data-id="${n.id}">
        <div class="ed-note-head"><button type="button" class="ed-when" title="${isStill(n) ? 'Abre o quadro solto' : 'Vai para a nota'}">${isStill(n) ? esc(n.video) : when({ t0: nt(n)[0], t1: nt(n)[1] }).replace(/(^|–)00:/g, '$1')}</button>
          <span class="spacer"></span>
          <select data-status class="ed-badge ${n.status}" aria-label="Situação da nota" title="Situação da nota">${['aberta', 'enviada', 'resolvida'].map(s => `<option${s === n.status ? ' selected' : ''}>${s}</option>`).join('')}</select></div>
        <p class="ed-note-text no-i18n">${esc(n.text)}</p>
        ${isStill(n) ? '' : `<p class="ed-ctx">${esc(ctx(...nt(n)))}${n.video === curName() ? '' : ` · ${esc(n.video)}`}</p>`}
        ${older(n) ? `<div class="ed-resolve"><span>Resolvido nesta versão?</span><button type="button" class="ed-link" data-fix="1" title="Marca a nota como resolvida nesta versão">✓ Sim</button><button type="button" class="ed-link" data-fix="0" title="Continua aberta para o Claude">✗ Não</button></div>` : ''}
        ${n.fixed_in && !isStill(n) && n.video !== n.fixed_in && E.tl?.videos.some(v => v.name === n.fixed_in) && E.tl.videos.some(v => v.name === n.video)
          ? `<div class="ed-resolve"><span>${esc(tf('Corrigido em {}', n.fixed_in))}</span><button type="button" class="ed-link" data-cmpnote title="Abre as duas versões lado a lado neste trecho">Comparar</button></div>` : ''}
        ${imgsOf(n).length ? `<div class="ed-shots"${imgsOf(n).length > 2 ? ` data-more="+${imgsOf(n).length - 2}"` : ''}>${imgsOf(n).map(i => `<img src="/file?p=${encodeURIComponent(i.img)}" alt="frame ${i.f}" title="frame ${i.f}" data-f="${i.f}" loading="lazy">`).join('')}</div>` : ''}
        <div class="ed-note-act"><button type="button" class="ed-link" data-edit title="Editar texto, fotos e desenhos (ou duplo clique no texto)">Editar</button>
          <button type="button" class="ed-link" data-del title="Apaga a nota e as fotos dela">Apagar</button></div>
      </li>`).join('') || (E.notes.length ? `<li class="none filtered">Nenhuma nota ${E.filter}</li>` : `<li class="none ed-first">
        <strong>Nenhuma nota ainda</strong>
        <button type="button" class="small" data-new>+ Nota neste quadro</button><span class="ed-kbd"><span><kbd>N</kbd> nova nota</span><span><kbd>?</kbd> atalhos</span></span></li>`);
    form.hidden = !ed;
    if (!ed) return;
    const li = ed.id ? list.querySelector(`[data-id="${ed.id}"]`) : list.insertBefore(document.createElement('li'), list.firstChild);
    if (!li) return;
    li.className = 'ed-note editing'; li.replaceChildren(form);  // a new note opens on top of the list, an edit in place of its card
    list.querySelector(':scope > .none')?.remove();
    li.scrollIntoView({ block: 'nearest' });
  }
  q('#ed-notes').addEventListener('click', async e => {
    if (e.target.closest('[data-new]')) return E.editing || openForm();
    const li = e.target.closest('.ed-note'); if (!li || li.classList.contains('editing')) return;
    const n = E.notes.find(n => n.id === li.dataset.id);
    if (e.target.closest('[data-edit]')) return (await onStage(n)) && openForm(n);
    const del = e.target.closest('[data-del]');
    if (del) {  // two clicks: the first arms the button for 3 s (webview confirm() dialogs are unreliable)
      if (!del.dataset.armed) { del.dataset.armed = 1; del.textContent = 'Confirmar'; setTimeout(() => { delete del.dataset.armed; del.textContent = 'Apagar'; }, 3000); return; }
      const r = await post('/api/note_delete', { ch: E.ch, slug: E.slug, id: n.id });
      for (const [i, id] of Object.entries(E.nudgeNote)) if (id === n.id) { delete E.nudgeNote[i]; delete E.nudges[i]; relive(); }  // its effect goes back
      msg(r.ok ? 'Nota apagada.' : 'Não consegui apagar a nota.'); loadNotes(); return;
    }
    const fix = e.target.closest('[data-fix]');
    if (fix) {  // the user's answer on a newer version: fixed here, or still open
      const yes = fix.dataset.fix === '1';
      await post('/api/note', { ch: E.ch, slug: E.slug, note: { id: n.id, status: yes ? 'resolvida' : 'aberta', ...(yes ? { fixed_in: curName() } : {}) } });
      msg(yes ? 'Nota resolvida nesta versão.' : 'A nota continua aberta.'); loadNotes(); return;
    }
    if (e.target.closest('[data-cmpnote]')) return compareNote(n);
    if (e.target.closest('select') || !await onStage(n) || isStill(n)) return;
    const f = e.target.closest('[data-f]');
    video.pause(); video.currentTime = f && n.video === curName() ? (+f.dataset.f + 0.5) / fps() : nt(n)[0]; draw();
  });
  q('#ed-notes').addEventListener('dblclick', async e => {
    const li = e.target.closest('.ed-note:not(.editing)'), n = li && E.notes.find(n => n.id === li.dataset.id);
    if (n && e.target.closest('.ed-note-text') && await onStage(n)) openForm(n);
  });
  async function onStage(n) {  // put the note's still (or the video, for a video note) on the stage; false if it did not get there
    const busy = () => { msg('Salve ou cancele a nota antes de trocar de quadro.'); return false; };
    if (isStill(n)) {
      if (E.still?.name !== n.video) { if (E.editing) return busy(); await showStill(E.ch, E.slug, n.video); }
      return E.still?.name === n.video;
    }
    if (E.still) { if (E.editing) return busy(); await toVideo(); }
    return !!E.tl;
  }
  q('#ed-notes').addEventListener('change', async e => {
    const li = e.target.closest('.ed-note');
    if (li && e.target.matches('[data-status]')) { await post('/api/note', { ch: E.ch, slug: E.slug, note: { id: li.dataset.id, status: e.target.value } }); loadNotes(); }
  });
  q('#ed-send').onclick = async () => {
    q('#ed-send').disabled = true;
    const r = await post('/api/notes_send', { ch: E.ch, slug: E.slug });
    msg(r.ok ? `${(await r.json()).sent} nota(s) enviada(s) para a conversa deste episódio.` : `${I18N.t('O envio falhou. As notas continuam abertas.')} ${(await r.json().catch(() => ({}))).error || r.status}`);
    loadNotes();
  };

  // ---------- SFX nudges: directions for Claude, never written to shots.json ----------
  const db = v => (v > 0 ? '+' : '') + v.toFixed(0).replace('-', '−');
  function nudgeText(s, n) {
    const a = s.anchor || {};
    const where = a.word != null ? `beat ${a.beat} '${a.word}'${a.nth ? ` nth ${a.nth}` : ''}` : JSON.stringify(a);
    const parts = [];
    const off = v => (v < 0 ? '−' : '+') + Math.abs(v).toFixed(2), o = a.offset || 0;
    if (Math.abs(n.dt || 0) >= 0.5 / fps()) parts.push(`offset ${off(o)} → ${off(o + n.dt)} s`);
    if (n.dg) parts.push(`gain ${db(s.gain_db)} → ${db(s.gain_db + n.dg)} dB`);
    return parts.length ? `${s.file} em ${where}: ${parts.join(', ')}` : null;
  }
  async function saveNudge(s) {
    const text = nudgeText(s, E.nudges[s.i] || {});
    const id = E.notes.find(n => n.id === E.nudgeNote[s.i] && n.status === 'aberta')?.id;  // once sent, a new change is a new note
    relive();
    if (!text) {  // back where it was: its open note goes too
      if (id) { await post('/api/note_delete', { ch: E.ch, slug: E.slug, id }); delete E.nudgeNote[s.i]; loadNotes(); msg('Efeito de volta ao lugar. A nota dele saiu.'); }
      return;
    }
    const r = await post('/api/note', { ch: E.ch, slug: E.slug, note: id ? { id, text } : { video: E.tl.video.name, t0: s.t, t1: s.t, frame: frameAt(s.t), text } });
    if (r.ok) { E.nudgeNote[s.i] = (await r.json()).id; loadNotes(); msg(live.on ? 'Você ouve o ajuste agora. Ele virou uma nota: mande ao Claude para fixar no vídeo.' : 'Ajuste de efeito virou uma nota para o Claude.'); }
  }
  const rowAt = y => rows.find(r => y >= r.y && y < r.y + r.h);
  const sfxAt = (x, y) => rowAt(y)?.id === 'sfx' && (E.tl.lanes.sfx || []).find(s => s.t != null && Math.abs(X(s.t + (E.nudges[s.i]?.dt || 0)) - x) < 6);

  // ---------- timeline mouse ----------
  let drag = null;
  tlc.addEventListener('pointerdown', e => {
    if (!E.tl) return;
    const x = e.offsetX, y = e.offsetY, s = sfxAt(x, y);
    tlc.setPointerCapture(e.pointerId);
    clearTimeout(audition.t);
    if (s) { drag = { s, x0: x, dt0: E.nudges[s.i]?.dt || 0 }; return; }
    const st = stillAt(x, y);
    if (st) { if (!E.editing) showStill(E.ch, E.slug, st.path); return; }
    const k = checkAt(x, y);
    if (k) { checkNote(k); return; }
    if (rowAt(y)?.id === 'notes') {
      const n = noteAt(x);
      if (n) { video.currentTime = nt(n)[0]; draw(); return; }
    }
    drag = { scrub: true, x0: x }; video.currentTime = Math.max(0, Math.min(dur(), T(x))); draw();
  });
  const noteAt = x => E.notes.filter(n => !isStill(n)).find(n => { const [a, b] = nt(n); return Math.abs(X(a) - x) < 7 || (x >= X(a) && x <= X(b)); });
  function checkNote(k) {  // a clicked check becomes a note on its span, text filled in
    if (E.editing) return msg('Salve ou cancele a nota antes.');
    video.pause(); video.currentTime = k.t;
    if (k.t1 - k.t > 1e-3) markIO(k.t, k.t1);
    openForm(); q('#ed-text').value = k.text;
  }
  // ---------- right-click on any lane: a note on what sits there (the scene, beat, word, effect...) or on that instant ----------
  function ctxAt(x, y) {
    const r = rowAt(y)?.id, t = Math.max(0, Math.min(dur(), T(x))), L = E.tl.lanes, inn = a => t >= a.t0 && t <= a.t1;
    const name = I18N.t(r?.startsWith('wave:') ? STEM[r.slice(5)] || r.slice(5) : LABEL[r] || '');
    const one = (span, text, what) => ({ t, span, text, what, name });
    if (r === 'shots') { const s = (L.shots || []).find(inn); if (s) return one([s.t0, s.t1], `Cena ${s.id}: `, tf('Nota na cena {}', s.id)); }
    if (r === 'beats' || r === 'pace') { const b = (L.beats || []).find(inn); if (b) return one([b.t0, b.t1], `Beat ${b.n}: `, tf('Nota no beat {}', b.n)); }
    if (r === 'words') { const w = (L.words || []).find(inn); if (w) return one([w.t0, w.t1], `Fala "${w.w}": `, tf('Nota na palavra "{}"', w.w)); }
    if (r === 'sfx') {
      const s = sfxAt(x, y); if (s) return { ...one(null, `Efeito ${short(s.file)}: `, tf('Nota no efeito {}', short(s.file))), t: s.t + (E.nudges[s.i]?.dt || 0) };
      const b = (L.beds || []).find(inn); if (b) return one([b.t0, b.t1], `${short(b.file)}: `, tf('Nota em {}', short(b.file)));
    }
    if (r === 'issues') { const k = checkAt(x, y); if (k) return { ...one(k.t1 - k.t > 1e-3 ? [k.t, k.t1] : null, k.text, I18N.t('Virar nota')), t: k.t }; }
    if (r === 'notes') { const n = noteAt(x); if (n) return { t, note: n, what: I18N.t('Abrir esta nota'), name }; }
    return one(null, name && r !== 'ruler' && r !== 'notes' ? `${name}: ` : '', null);
  }
  function noteFrom(c, whole) {
    if (E.editing) return msg('Salve ou cancele a nota antes.');
    video.pause();
    if (c.note) { video.currentTime = nt(c.note)[0]; return openForm(c.note); }
    video.currentTime = whole && c.span ? c.span[0] : c.t;
    if (whole && c.span) markIO(c.span[0], c.span[1]); else markIO(null, null);
    openForm();
    const ta = q('#ed-text'); ta.value = c.text; ta.focus(); ta.setSelectionRange(ta.value.length, ta.value.length);
  }
  const ctxM = document.createElement('div');
  ctxM.className = 'pop menu ed-rmenu'; ctxM.popover = 'auto'; document.body.append(ctxM);
  tlc.addEventListener('contextmenu', e => {
    if (!E.tl) return;
    e.preventDefault();
    const c = ctxAt(e.offsetX, e.offsetY);
    ctxM.innerHTML = `<p class="pop-title">${esc(c.name || I18N.t('Linha do tempo'))} · ${fmt(c.t)}</p>`
      + (c.what ? `<button class="menu-item" data-ctx="whole">${esc(c.what)}</button>` : '')
      + (c.note ? '' : `<button class="menu-item" data-ctx="here">${esc(tf('Nota neste ponto ({})', fmt(c.t)))}</button>`);
    ctxM._c = c;
    ctxM.style.left = Math.min(e.clientX, innerWidth - 260) + 'px'; ctxM.style.top = Math.min(e.clientY, innerHeight - 140) + 'px';
    ctxM.style.right = ctxM.style.bottom = 'auto';
    ctxM.showPopover();
  });
  ctxM.addEventListener('click', e => {
    const b = e.target.closest('[data-ctx]'); if (!b) return;
    ctxM.hidePopover(); noteFrom(ctxM._c, b.dataset.ctx === 'whole');
  });
  function tip(x, y) {
    const s = sfxAt(x, y), row = rowAt(y)?.id;
    if (s) { const n = E.nudges[s.i] || {}; return `${s.file} · ${fmt(s.t + (n.dt || 0))} · ${db(s.gain_db + (n.dg || 0))} dB${n.dt || n.dg ? ' ' + I18N.t('(ajustado)') : ''}\n${I18N.t('Arraste: muda a hora · Alt+roda: volume · duplo clique: desfaz')}`; }
    const st = stillAt(x, y); if (st) return `${st.name} · ${fmt(st.t)}\n${I18N.t('Clique para abrir o quadro solto')}`;
    const k = checkAt(x, y); if (k) return `${k.text}\n${I18N.t('Clique para virar nota')}`;
    if (row === 'pace') { const b = pace().find(b => T(x) >= b.t0 && T(x) <= b.t1); return b ? tf('Beat {}: {} palavras por segundo', b.n, b.wps.toFixed(1)) : ''; }
    if (row === 'ret' && E.ret) { const f = T(x) / dur(), p = E.ret.reduce((m, p) => Math.abs(p[0] - f) < Math.abs(m[0] - f) ? p : m); return tf('{}% ainda assistindo aqui', Math.round(p[1] * 100)); }
    if (row === 'notes') return noteAt(x)?.text || '';
    if (row === 'wave:music') return I18N.t('Clique: nota ou volume da música');
    if (row === 'sfx') return (E.tl.lanes.beds || []).find(b => T(x) >= b.t0 && T(x) <= b.t1)?.file || '';
    return '';
  }
  tlc.addEventListener('pointermove', e => {
    tlc.style.cursor = sfxAt(e.offsetX, e.offsetY) ? 'ew-resize' : stillAt(e.offsetX, e.offsetY) || checkAt(e.offsetX, e.offsetY) || rowAt(e.offsetY)?.id === 'wave:music' ? 'pointer' : '';
    const t = tip(e.offsetX, e.offsetY); if (tlc.title !== t) tlc.title = t;
    if (!drag) return;
    if (drag.scrub) { drag.moved ||= Math.abs(e.offsetX - drag.x0) > 3; video.currentTime = Math.max(0, Math.min(dur(), T(e.offsetX))); draw(); return; }
    const n = E.nudges[drag.s.i] ||= { dt: 0, dg: 0 };
    const dt = Math.round((drag.dt0 + T(e.offsetX) - T(drag.x0)) * fps()) / fps();
    if (dt !== n.dt) { n.dt = dt; drag.moved = true; draw(); }
  });
  let lastDrag = null;
  tlc.addEventListener('pointerup', () => {
    const d = lastDrag = drag; drag = null;
    if (d?.s && d.moved) { saveNudge(d.s); audition(d.s.t + E.nudges[d.s.i].dt); }
  });
  tlc.addEventListener('dblclick', async e => {
    const s = sfxAt(e.offsetX, e.offsetY);
    if (s && E.nudges[s.i]) { delete E.nudges[s.i]; saveNudge(s); draw(); return; }
    if (rowAt(e.offsetY)?.id !== 'words') return;
    const t = T(e.offsetX), w = (E.tl.lanes.words || []).find(w => t >= w.t0 && t <= w.t1);  // a caption fix: double-click the word
    if (!w) return;
    const nw = prompt(I18N.t('Corrigir a palavra da legenda:'), w.w)?.trim();
    if (!nw || nw === w.w) return;
    const r = await post('/api/word', { ch: E.ch, slug: E.slug, video: E.tl.video.name, path: E.tl.video.path, t0: w.t0, frame: frameAt(w.t0), old: w.w, w: nw });
    if (!r.ok) return msg('A correção não salvou.');
    const j = await r.json();
    if (j.fixed) w.w = nw;
    draw(); loadNotes();
    msg(j.fixed ? 'Legenda corrigida no timeline. Uma nota pede ao Claude para refazer o vídeo.' : 'A correção virou uma nota para o Claude.');
    if (j.fixed && E.tl.commands?.includes('test')) offerRun('test', 'O engine pode refazer o teste com a legenda nova, sem o Claude.');
  });

  // ---------- engine commands (engine.json "commands"): the app runs them itself, no Claude needed ----------
  function offerRun(cmd, text) {
    const p = q('#ed-run'); p.hidden = false; p.querySelector('span').textContent = I18N.t(text); p.querySelector('button').dataset.run = cmd;
  }
  async function runCmd(cmd, t = 0) {
    const ch = E.ch, slug = E.slug, r = await post('/api/engine_cmd', { ch, slug, cmd, t }), j = await r.json().catch(() => ({}));
    if (!r.ok) { msg(r.status === 409 ? 'O engine já está rodando um comando. Espere ele acabar.' : tf('O engine falhou: {}', String(j.error || r.status).slice(-160))); return null; }
    msg(cmd === 'frame' ? 'Renderizando o quadro…' : 'O engine está renderizando. A versão nova aparece aqui quando acabar.');
    for (;;) {  // every command runs in the background: wait for it, then open what it made
      await new Promise(res => setTimeout(res, cmd === 'frame' ? 1500 : 3000));
      const s = await (await fetch(`/api/engine_cmd?ch=${ch}`)).json().catch(() => ({}));
      if (s.code == null && s.cmd) continue;
      if (!s.cmd) { q('#ed-msg').textContent = I18N.t('O app reiniciou e o comando parou. Rode de novo.'); return null; }
      if (s.code) { msg(''); q('#ed-msg').textContent = tf('O engine falhou: {}', (s.tail || '').trim().split('\n').pop()); }  // stays: renders are long, the user may be away
      else if (E.ch === ch && E.slug === slug && cmd !== 'frame') { msg('Pronto: versão nova do engine.'); show(ch, slug, null, true); }
      return s;
    }
  }
  q('#ed-run button').onclick = e => { q('#ed-run').hidden = true; runCmd(e.currentTarget.dataset.run); };
  q('#ed-fq').onclick = async () => {  // the engine renders this instant, opened as a loose frame
    const b = q('#ed-fq'), t = now(), ch = E.ch, slug = E.slug; b.disabled = true; video.pause();
    try { const j = await runCmd('frame', t); if (j?.png && E.ch === ch && E.slug === slug) { msg(''); await showStill(ch, slug, j.png.split(/[\\/]/).pop()); } } finally { b.disabled = false; }
  };
  let gainT = null;
  tlc.addEventListener('wheel', e => {
    if (!E.tl) return;
    e.preventDefault();
    const s = e.altKey && sfxAt(e.offsetX, e.offsetY);
    if (s) {
      const n = E.nudges[s.i] ||= { dt: 0, dg: 0 }; n.dg += e.deltaY < 0 ? 1 : -1; draw();
      msg(`${s.file}: ${db(s.gain_db)} → ${db(s.gain_db + n.dg)} dB`);
      relive(); clearTimeout(gainT); gainT = setTimeout(() => saveNudge(s), 700); return;
    }
    const t = T(e.offsetX), k = e.deltaY > 0 ? 1.25 : 0.8, span = Math.min(dur(), Math.max(0.5, (E.view.b - E.view.a) * k));
    let a = t - (t - E.view.a) * span / (E.view.b - E.view.a); a = Math.max(0, Math.min(dur() - span, a));
    E.view = { a, b: a + span }; draw();
  }, { passive: false });

  // ---------- stems: mute / solo / volume, played with the video (preview only) ----------
  const AC = window.AudioContext && new AudioContext();
  const mix = { bufs: {}, gain: {}, db: {}, mute: {}, solo: {}, src: [] };
  function mixer() {
    const stems = E.tl.lanes.stems || {};
    const keys = Object.keys(stems);
    q('#ed-mixer').innerHTML = keys.length && E.tl.play_stems ? `<p class="ed-mix-head">Só para ouvir: nada muda no arquivo.</p>` + keys.map(k => `
      <div class="ed-stem" data-k="${k}"><span>${STEM[k]}</span>
        <button type="button" class="ed-ib" data-m aria-pressed="${!!mix.mute[k]}" aria-label="Mudo ${STEM[k]}" title="Mudo">M</button>
        <button type="button" class="ed-ib" data-s aria-pressed="${!!mix.solo[k]}" aria-label="Solo ${STEM[k]}" title="Solo">S</button>
        <input type="range" min="-24" max="12" step="1" value="${mix.db[k] || 0}" aria-label="Volume ${STEM[k]}">
        <output>${db(mix.db[k] || 0)} dB</output>${k === 'sfx' && canLive() ? `
        <button type="button" class="ghost small" data-live aria-pressed="${live.on}" title="Ao vivo: os efeitos montados aqui com seus ajustes (aproximado: sem pan e sem ducking). Desligado: o arquivo do vídeo.">Ao vivo</button>` : ''}</div>`).join('') + `
      <button type="button" class="ghost small" id="ed-mix-send">Mandar ajuste ao Claude</button>`
      : '<p class="none">Este corte não tem faixas separadas (voz, efeitos, música) para mixar.</p>';
    video.muted = false;
    if (!AC || !keys.length || !E.tl.play_stems) return;
    keys.forEach(async k => {
      const url = stems[k];
      if (mix.bufs[k]?.url === url) return;
      try { mix.bufs[k] = { url, b: await AC.decodeAudioData(await (await fetch(url)).arrayBuffer()) }; } catch { delete mix.bufs[k]; }
      if (video.paused) restart();
    });
  }
  const ready = () => { const ks = Object.keys(E.tl?.lanes.stems || {}); return AC && E.tl.play_stems && ks.length && ks.every(k => mix.bufs[k]?.url === E.tl.lanes.stems[k]); };
  function levels() {
    const solo = Object.keys(E.tl?.lanes.stems || {}).some(k => mix.solo[k]);
    for (const [k, g] of Object.entries(mix.gain)) g.gain.value = (solo ? mix.solo[k] : !mix.mute[k]) ? 10 ** ((mix.db[k] || 0) / 20) : 0;
  }
  function stop() { mix.src.forEach(s => { try { s.stop(); } catch {} }); mix.src = []; }
  function restart() {
    stop();
    if (!ready()) { video.muted = false; return; }
    video.muted = true;
    if (video.paused) return;
    AC.resume();
    for (const k of Object.keys(E.tl.lanes.stems)) {
      const s = AC.createBufferSource(), g = mix.gain[k] ||= AC.createGain();
      g.connect(AC.destination); s.buffer = k === 'sfx' && live.on && live.buf ? live.buf : mix.bufs[k].b; s.playbackRate.value = video.playbackRate; s.connect(g);
      s.start(0, Math.min(now(), s.buffer.duration)); mix.src.push(s);
    }
    levels();
  }
  for (const ev of ['playing', 'pause', 'seeked', 'ratechange']) video.addEventListener(ev, restart);
  for (const ev of ['waiting', 'emptied']) video.addEventListener(ev, stop);
  const playIcon = on => { const b = q('#ed-play'); b.setAttribute('aria-label', on ? 'Pausar' : 'Tocar');
    b.firstElementChild.innerHTML = on ? '<path class="f" d="M7 5h3.5v14H7zM13.5 5H17v14h-3.5z"/>' : '<path class="f" d="M8 5l11 7-11 7z"/>'; };
  video.addEventListener('play', () => playIcon(true));
  video.addEventListener('pause', () => { playIcon(false); draw(); });
  video.addEventListener('ratechange', () => { const o = q(`#ed-rate option[value="${video.playbackRate}"]`); if (o) o.selected = true; });
  q('#ed-rate').onchange = e => { video.playbackRate = E.rate = +e.target.value; };
  video.addEventListener('seeked', draw);
  q('#ed-mixer').addEventListener('click', e => {
    const row = e.target.closest('.ed-stem'), k = row?.dataset.k;
    if (e.target.closest('#ed-mix-send')) return mixNote();
    if (e.target.closest('[data-live]')) return setLive(!live.on);
    if (!k) return;
    if (e.target.closest('[data-m]')) mix.mute[k] = !mix.mute[k];
    else if (e.target.closest('[data-s]')) mix.solo[k] = !mix.solo[k];
    else return;
    row.querySelector('[data-m]').setAttribute('aria-pressed', String(!!mix.mute[k]));
    row.querySelector('[data-s]').setAttribute('aria-pressed', String(!!mix.solo[k]));
    levels();
  });
  q('#ed-mixer').addEventListener('input', e => {
    const row = e.target.closest('.ed-stem'); if (!row) return;
    mix.db[row.dataset.k] = +e.target.value; row.querySelector('output').textContent = db(+e.target.value) + ' dB'; levels();
  });
  // ---------- music lane: a click opens volume (heard at once through the mixer) and a note at that instant ----------
  const mus = q('#ed-mus'), musOut = () => { mus.querySelector('output').textContent = db(mix.db.music || 0) + ' dB'; };
  let musT = null;
  tlc.addEventListener('click', e => {
    if (!E.tl || E.still || rowAt(e.offsetY)?.id !== 'wave:music' || lastDrag?.moved) return;
    mus.dataset.t = T(e.offsetX); mus.querySelector('span').textContent = fmt(+mus.dataset.t); musOut();
    mus.showPopover();
    const b = mus.getBoundingClientRect();
    mus.style.left = Math.max(8, Math.min(innerWidth - b.width - 8, e.clientX + 8)) + 'px';
    mus.style.top = Math.max(8, e.clientY - b.height - 8) + 'px';
  });
  mus.addEventListener('click', e => {
    const v = e.target.closest('[data-mv]')?.dataset.mv;
    if (v) {
      mix.db.music = Math.max(-24, Math.min(12, (mix.db.music || 0) + +v)); musOut(); levels();
      const row = q('#ed-mixer .ed-stem[data-k="music"]');  // the Mixer slider says the same
      if (row) { row.querySelector('input').value = mix.db.music; row.querySelector('output').textContent = db(mix.db.music) + ' dB'; }
      clearTimeout(musT); musT = setTimeout(musicNote, 700); return;
    }
    if (!e.target.closest('[data-mnote]')) return;
    mus.hidePopover();
    if (E.editing) return msg('Salve ou cancele a nota antes.');
    video.currentTime = +mus.dataset.t; openForm(); q('#ed-text').value = I18N.t('Música: '); q('#ed-text').focus();
  });
  async function musicNote() {  // one open note follows the music volume; back to 0 dB removes it
    const v = mix.db.music || 0, rg = range(), id = E.notes.find(n => n.id === E.musicNote && n.status === 'aberta')?.id;
    if (!v) { if (id) { await post('/api/note_delete', { ch: E.ch, slug: E.slug, id }); E.musicNote = null; loadNotes(); msg('Música de volta ao volume original. A nota dela saiu.'); } return; }
    const at = rg ? { pt: `de ${fmt(rg[0])} a ${fmt(rg[1])}`, en: `from ${fmt(rg[0])} to ${fmt(rg[1])}`, es: `de ${fmt(rg[0])} a ${fmt(rg[1])}` }
      : { pt: 'no vídeo todo', en: 'in the whole video', es: 'en todo el video' };
    const text = `${{ en: 'Music', es: 'Música' }[I18N.lang] || 'Música'} ${db(v)} dB ${at[I18N.lang] || at.pt}`;  // a note is data (never re-translated): in the UI language
    const r = await post('/api/note', { ch: E.ch, slug: E.slug, note: id ? { id, text } : { video: E.tl.video.name, t0: rg?.[0] ?? 0, t1: rg?.[1] ?? 0, frame: frameAt(rg?.[0] ?? 0), text } });
    if (r.ok) { E.musicNote = (await r.json()).id; loadNotes(); msg(ready() ? 'Você ouve a música nesse volume agora. Virou uma nota para o Claude.' : 'Volume da música virou uma nota para o Claude.'); }
  }
  async function mixNote() {
    const ch = Object.entries(mix.db).filter(([, v]) => v).map(([k, v]) => `${STEM[k].toLowerCase()} ${db(v)} dB`);
    if (!ch.length) { msg('Mude o volume de alguma faixa antes.'); return; }
    await post('/api/note', { ch: E.ch, slug: E.slug, note: { video: E.tl.video.name, t0: 0, t1: 0, frame: 0, text: `Mix: ${ch.join(', ')}` } });
    msg('Ajuste do mix virou uma nota. Mande ao Claude quando quiser.'); loadNotes();
  }

  // ---------- live SFX: the cues rebuilt in the browser, so a moved or louder effect is heard at once ----------
  // Follows the episode's post/audio.py: 4 s max, lead trimmed (3 % of peak, 3 ms fade-in), non-whoosh cut to 1.6 s with
  // a 0.3 s fade-out, loudest 300 ms window = the level gain_db is relative to, k-th play of a file pitched REPEAT_SEMI[k]
  // (tape, like asetrate), whoosh loudest 20 ms on the anchor (<= 0.8 s early), beds looped at gain + 7 dB with their fade.
  // ponytail: no whoosh pan, hit choke or bed ducking; one level K (stem RMS / rebuild RMS) matches it to the real stem.
  const REPEAT_SEMI = [0, 3, -3, 2, -2, 4, -4];
  const live = { on: false, clips: {}, buf: null, K: null, n: 0 };
  const canLive = () => AC && E.tl?.play_stems && (E.tl.lanes.sfx || []).some(s => s.t != null);
  function peakWin(sq, w) {  // [mean of the loudest w-sample window, its centre]
    let s = 0, best = 0, at = 0;
    for (let i = 0; i < sq.length; i++) { s += sq[i]; if (i >= w) s -= sq[i - w]; if (s > best) { best = s; at = i - (w >> 1); } }
    return [best / w, Math.max(0, at)];
  }
  async function clip(url, { cut = false, len = 4 } = {}) {
    const key = `${url}|${cut}|${len.toFixed(2)}`;
    if (live.clips[key]) return live.clips[key];
    const b = await AC.decodeAudioData(await (await fetch(url)).arrayBuffer()), sr = b.sampleRate;
    const src = [0, 1].map(c => b.getChannelData(Math.min(c, b.numberOfChannels - 1)));
    const end = Math.min(b.length, Math.round(len * sr)), amp = i => Math.max(Math.abs(src[0][i]), Math.abs(src[1][i]));
    let peak = 0; for (let i = 0; i < end; i++) peak = Math.max(peak, amp(i));
    let s0 = 0; while (s0 < end - 1 && amp(s0) <= 0.03 * peak) s0++;
    const long = cut && end - s0 > 1.6 * sr, m = Math.max(1, long ? Math.round(1.6 * sr) : end - s0);
    const out = new AudioBuffer({ length: m, numberOfChannels: 2, sampleRate: sr }), d = [out.getChannelData(0), out.getChannelData(1)];
    for (let c = 0; c < 2; c++) d[c].set(src[c].subarray(s0, s0 + m));
    const ramp = (n, f) => { for (let i = 0; i < n; i++) for (let c = 0; c < 2; c++) f(c, i, n); };
    ramp(Math.min(m, Math.round(0.003 * sr)), (c, i, n) => d[c][i] *= i / n);
    if (long) ramp(Math.min(m, Math.round(0.3 * sr)), (c, i, n) => d[c][m - n + i] *= 1 - i / (n - 1 || 1));
    const sq = new Float32Array(m); for (let i = 0; i < m; i++) sq[i] = (d[0][i] ** 2 + d[1][i] ** 2) / 2;
    const loud = Math.sqrt(peakWin(sq, Math.round(0.3 * sr))[0]) + 1e-9;
    const lead = /oosh/.test(url) ? Math.min(0.8, peakWin(sq, Math.round(0.02 * sr))[1] / sr) : 0;
    return live.clips[key] = { buf: out, loud, lead };
  }
  async function render(nudged) {
    const L = E.tl.lanes, sr = AC.sampleRate, ctx = new OfflineAudioContext(2, Math.ceil(dur() * sr), sr), plays = {};
    for (const s of L.sfx.filter(s => s.t != null).sort((a, b) => a.t - b.t)) {
      const c = await clip(s.url, { cut: !s.whoosh }), k = plays[s.file] = (plays[s.file] ?? -1) + 1, n = nudged && E.nudges[s.i] || {};
      const rate = 2 ** ((REPEAT_SEMI[k % REPEAT_SEMI.length] + (s.semi || 0)) / 12), at = s.t + (n.dt || 0) - c.lead / rate;
      const src = ctx.createBufferSource(), g = ctx.createGain();
      src.buffer = c.buf; src.playbackRate.value = rate; g.gain.value = 10 ** ((s.gain_db + (n.dg || 0)) / 20) / c.loud;
      src.connect(g).connect(ctx.destination); src.start(Math.max(0, at), Math.max(0, -at) * rate);
    }
    for (const b of L.beds || []) {
      const c = await clip(b.url, { len: b.t1 - b.t0 + 1 }), G = 10 ** ((b.gain_db + 7) / 20) / c.loud, f = Math.max(0.01, b.fade || 0.01);
      const src = ctx.createBufferSource(), g = ctx.createGain();
      src.buffer = c.buf; src.loop = true; src.connect(g).connect(ctx.destination);
      g.gain.setValueAtTime(0, b.t0); g.gain.linearRampToValueAtTime(G, b.t0 + f); g.gain.setValueAtTime(G, b.t1 - f); g.gain.linearRampToValueAtTime(0, b.t1);
      src.start(b.t0); src.stop(b.t1);
    }
    return ctx.startRendering();
  }
  const rms = b => { let s = 0; for (let c = 0; c < 2; c++) for (const v of b.getChannelData(Math.min(c, b.numberOfChannels - 1))) s += v * v; return Math.sqrt(s / (2 * b.length)) + 1e-12; };
  async function build() {
    const my = ++live.n, still = mine();
    if (live.K == null) live.K = rms(mix.bufs.sfx.b) / rms(await render(false));
    const b = await render(true);
    if (my !== live.n || !still()) return;
    for (let c = 0; c < 2; c++) { const d = b.getChannelData(c); for (let i = 0; i < d.length; i++) d[i] *= live.K; }
    live.buf = b;
    if (live.on && !video.paused) restart();
  }
  let liveT = null;
  function relive() { if (live.on && canLive() && ready()) { clearTimeout(liveT); liveT = setTimeout(build, 120); } }
  async function setLive(on) {
    if (on && !canLive()) { msg('Ao vivo precisa das faixas de voz, efeitos e música deste corte.'); return; }
    if (on && !ready()) { msg('Ainda carregando as faixas. Tente de novo em alguns segundos.'); return; }
    live.on = on;
    q('#ed-mixer [data-live]')?.setAttribute('aria-pressed', String(on));
    if (on) { msg('Montando os efeitos ao vivo…'); try { await build(); msg('Efeitos ao vivo: arraste ou mude o volume de um efeito e ouça na hora.'); } catch { live.on = false; msg('Não consegui montar os efeitos ao vivo.'); } }
    restart();
  }
  function audition(t) {  // after a drag: play 1.2 s before the effect to 1.4 s after, then stop
    if (!video.paused) return;
    const go = () => { video.currentTime = Math.max(0, t - 1.2); video.play(); clearTimeout(audition.t); audition.t = setTimeout(() => video.pause(), 2600); };
    if (canLive() && ready() && !live.on) setLive(true).then(go); else setTimeout(go, live.on ? 250 : 0);
  }

  // ---------- compare: another version beside (or under a wipe on) the one on screen, synced by the words ----------
  function cmpFill() {
    const s = q('#ed-cmp'), others = E.tl.videos.filter(v => v.path !== E.tl.video.path);
    s.innerHTML = `<option value="">Comparar…</option>` + others.map(v => `<option value="${esc(v.path)}"${v.path === cmp.tl?.video.path ? ' selected' : ''}>${esc(v.name)}</option>`).join('');
    s.closest('label').hidden = !others.length;
    if (cmp.tl && !others.some(v => v.path === cmp.tl.video.path)) setCmp(null);
  }
  async function setCmp(path) {
    cmp.tl = null; v2.pause();
    if (path) {
      const r = await fetch(`/api/timeline?ch=${E.ch}&slug=${encodeURIComponent(E.slug)}&video=${encodeURIComponent(path)}`);
      if (!r.ok) { msg('Não consegui abrir a outra versão.'); path = null; }
      else { cmp.tl = await r.json(); v2.src = cmp.tl.video.url; q('#ed-cmp-l').textContent = cmp.tl.video.name; }
    }
    if (!path) { v2.removeAttribute('src'); v2.load(); }
    q('#ed-cmp').value = path || '';
    cmpView();
  }
  function cmpView() {
    const on = !!cmp.tl, wipe = on && cmp.mode === 'wipe';
    q('#ed-cmpm').hidden = !on; q('#ed-cmpm').setAttribute('aria-pressed', String(wipe));
    q('.ed-screen').classList.toggle('cmp-side', on && !wipe);
    q('#ed-frame2').hidden = !on || wipe; q('#ed-wipe').hidden = !wipe;
    if (wipe) { q('#ed-frame').insertBefore(v2, safeC); v2.classList.add('wipe'); wipeAt(); }
    else { q('#ed-frame2').prepend(v2); v2.classList.remove('wipe'); v2.style.clipPath = ''; }
    layout(); sync(true);
  }
  const wipeAt = () => { v2.style.clipPath = `inset(0 0 0 ${q('#ed-wipe').value}%)`; };
  function mapT(t) {  // the same words on the other version; the same second when either has no beats
    const a = anchorOf(E.tl.lanes, t), m = a && cmp.tl.lanes.beats?.length ? placeAt(cmp.tl.lanes, a) : null;
    return Math.max(0, Math.min(cmp.tl.video.duration, m ?? t));
  }
  function sync(hard = false) {
    if (!cmp.tl || !E.tl || E.still) return;
    const t = mapT(now());
    if (video.paused) { if (!v2.paused) v2.pause(); if (hard || Math.abs(v2.currentTime - t) > 0.5 / fps()) v2.currentTime = t; return; }
    v2.playbackRate = video.playbackRate;
    if (v2.paused) v2.play().catch(() => {});
    if (hard || Math.abs(v2.currentTime - t) > 0.15) v2.currentTime = t;  // drift between two players: re-seek past 150 ms
  }
  async function compareNote(n) {  // a note Claude fixed: the fixed version here, the note's own version beside it, at the note
    const nw = E.tl.videos.find(v => v.name === n.fixed_in), od = E.tl.videos.find(v => v.name === n.video);
    if (!nw || !od) return;
    if (E.tl.video.path !== nw.path) { await show(E.ch, E.slug, nw.path); if (video.readyState < 1) await once(video, 'loadedmetadata'); }
    cmp.mode = 'side'; await setCmp(od.path);
    video.pause(); video.currentTime = nt(n)[0]; draw(); sync(true);
  }
  q('#ed-cmp').onchange = e => setCmp(e.target.value || null);
  q('#ed-cmpm').onclick = () => { cmp.mode = cmp.mode === 'wipe' ? 'side' : 'wipe'; cmpView(); };
  q('#ed-wipe').addEventListener('input', wipeAt);
  for (const ev of ['click', 'pointerdown']) q('#ed-wipe').addEventListener(ev, e => e.stopPropagation());  // not a click on the picture

  // ---------- keys (DaVinci-like) ----------
  const step = d => { video.pause(); video.currentTime = Math.max(0, Math.min(dur(), Math.round((now() + d) * fps()) / fps())); };
  function key(k, e = {}) {
    if (E.still && (k === 'ArrowLeft' || k === 'ArrowRight')) { if (!E.editing) goStill(E.stills[E.stills.indexOf(E.still) + (k === 'ArrowLeft' ? -1 : 1)]); return true; }
    if (E.still && !['n', '?', 'Escape'].includes(k)) return false;
    if (k === ' ') { if (video.paused) { video.playbackRate = E.rate = +q('#ed-rate').value; video.play().catch(() => {}); } else video.pause(); }
    else if (k === 'k') video.pause();
    else if (k === 'l') { E.rate = video.paused ? 1 : Math.min(4, E.rate * 2); video.playbackRate = E.rate; video.play().catch(() => {}); }
    else if (k === 'j') step(-1);
    else if (k === 'ArrowLeft') step(e.shiftKey ? -1 : -1 / fps());
    else if (k === 'ArrowRight') step(e.shiftKey ? 1 : 1 / fps());
    else if (k === 'Home') step(-dur());
    else if (k === 'End') step(dur());
    else if (k === 'i') markIO(now(), E.outT);
    else if (k === 'o') markIO(E.inT, now());
    else if (k === 'x') markIO(null, null);
    else if (k === 'n') { if (!E.editing) openForm(); }
    else if (k === 'z') {
      const a = E.inT ?? 0, b = E.outT ?? dur();
      E.view = E.view.a === 0 && E.view.b === dur() && b > a ? { a, b } : { a: 0, b: dur() };
    }
    else if (k === '?') q('#ed-keys').togglePopover();
    else if (k === 'Escape' && q('#ed-keys').matches(':popover-open')) return false;
    else if (k === 'Escape') { if (E.editing) closeForm(); else markIO(null, null); }
    else return false;
    draw(); return true;
  }
  function markIO(a, b) {  // every change to the range can be undone with Ctrl+Z
    if (a === E.inT && b === E.outT) return;
    E.ioHist.push([E.inT, E.outT]); if (E.ioHist.length > 50) E.ioHist.shift();
    E.inT = a; E.outT = b;
  }
  addEventListener('keydown', e => {
    if (!visible() || !(E.tl || E.still)) return;
    clearTimeout(audition.t);
    if (e.ctrlKey && e.key.toLowerCase() === 'z' && E.editing && !e.target.closest?.('input, textarea')) { e.preventDefault(); unstroke(); return; }
    if (e.ctrlKey && e.key.toLowerCase() === 'z' && E.ioHist.length && !e.target.closest?.('input, textarea')) { e.preventDefault(); [E.inT, E.outT] = E.ioHist.pop(); draw(); return; }
    if (e.altKey && e.key.toLowerCase() === 'x') { e.preventDefault(); markIO(null, null); draw(); return; }
    if (e.target.closest('input, textarea, select') || e.ctrlKey || e.metaKey || e.altKey) return;
    const k = e.key.length === 1 ? e.key.toLowerCase() : e.key;
    if (key(k, e)) e.preventDefault();
  });
  document.querySelectorAll('#editor [data-k]').forEach(b => b.onclick = () => key(b.dataset.k));
  q('#ed-ver').onchange = e => show(E.ch, E.slug, e.target.value);
  const split = q('#ed-split'), edEl = q('#editor');
  function tlHeight(h) {
    if (h == null) { edEl.style.removeProperty('--tlh'); try { localStorage.removeItem('ss.ed.tlh'); } catch {} return; }
    h = Math.round(Math.max(110, Math.min(edEl.clientHeight - 240, h)));
    edEl.style.setProperty('--tlh', h + 'px'); try { localStorage.setItem('ss.ed.tlh', h); } catch {}
  }
  try { const h = +localStorage.getItem('ss.ed.tlh'); if (h) edEl.style.setProperty('--tlh', h + 'px'); } catch {}
  split.addEventListener('pointerdown', e => {
    split.setPointerCapture(e.pointerId);
    const y0 = e.clientY, h0 = q('.ed-tl').offsetHeight;
    split.onpointermove = m => tlHeight(h0 + y0 - m.clientY);
  });
  split.addEventListener('pointerup', () => { split.onpointermove = null; });
  split.addEventListener('dblclick', () => tlHeight(null));
  split.addEventListener('keydown', e => {
    if (e.key !== 'ArrowUp' && e.key !== 'ArrowDown') return;
    e.preventDefault(); e.stopPropagation(); tlHeight(q('.ed-tl').offsetHeight + (e.key === 'ArrowUp' ? 24 : -24));
  });
  // the border between the stage and the Notas/Mixer panel: same gestures, sideways
  const vsplit = q('#ed-vsplit'), side = q('.ed-side');
  function sideW(w) {
    if (w == null) { edEl.style.removeProperty('--sidew'); try { localStorage.removeItem('ss.ed.sidew'); } catch {} }
    else {
      w = Math.round(Math.max(240, Math.min(edEl.clientWidth * 0.6, w)));
      edEl.style.setProperty('--sidew', w + 'px'); try { localStorage.setItem('ss.ed.sidew', w); } catch {}
    }
    requestAnimationFrame(sideAria);
  }
  function sideAria() { vsplit.setAttribute('aria-valuenow', side.offsetWidth); vsplit.setAttribute('aria-valuemax', Math.round(edEl.clientWidth * 0.6)); }
  try { const w = +localStorage.getItem('ss.ed.sidew'); if (w) edEl.style.setProperty('--sidew', w + 'px'); } catch {}
  vsplit.addEventListener('pointerdown', e => {
    vsplit.setPointerCapture(e.pointerId);
    const x0 = e.clientX, w0 = side.offsetWidth;
    vsplit.onpointermove = m => sideW(w0 + x0 - m.clientX);
  });
  vsplit.addEventListener('pointerup', () => { vsplit.onpointermove = null; });
  vsplit.addEventListener('dblclick', () => sideW(null));
  vsplit.addEventListener('keydown', e => {
    if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
    e.preventDefault(); e.stopPropagation(); sideW(side.offsetWidth + (e.key === 'ArrowLeft' ? 24 : -24));
  });
  new ResizeObserver(sideAria).observe(side);

  // ---------- side tabs, tip ----------
  function tab(id) {
    document.querySelectorAll('.ed-tab').forEach(t => { const on = t.dataset.pane === id; t.setAttribute('aria-selected', String(on)); q('#' + t.dataset.pane).hidden = !on; });
  }
  document.querySelectorAll('.ed-tab').forEach(t => t.onclick = () => tab(t.dataset.pane));
  function tipOff() { try { return localStorage.getItem('ss.ed.tip') === 'off'; } catch { return false; } }
  q('#ed-keys-btn').onclick = () => q('#ed-keys').togglePopover();  // no popovertarget: app.js anchors those under their button
  q('#ed-keys-x').onclick = () => q('#ed-keys').hidePopover();
  q('#ed-tip-x').onclick = () => { q('#ed-tipbar').hidden = true; try { localStorage.setItem('ss.ed.tip', 'off'); } catch {} };

  return {
    show: (ch, slug) => show(ch, slug, E.want || null).finally(() => { E.want = null; }),
    open(path) { E.want = path; },
    hide() { video.pause(); },
    seek(t) { video.currentTime = t; draw(); },
    state: E, live,
  };
})();
