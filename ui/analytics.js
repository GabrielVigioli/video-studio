// ---------- Analytics: the channel's YouTube numbers as a dashboard, one page per video; Análises: Claude's reports ----------
// The app fetches the numbers in a thread into <cwd>/_analytics (youtube.json/.md); Claude writes ANALISE.md there and
// earlier ones go to _analytics/analises/. The chat beside the dashboard is the "<id>:_analytics" conversation.
const AN = {};      // channel id -> {report, analysis, history, job} from /api/yt/report
const AN_UI = {};   // channel id -> what the dashboard shows: range, chart metric, table order, open video, old analysis
const AN_VID = {};  // "ch:video id" -> one video's numbers ({error} when YouTube refused)
const AN_OLD = {};  // "ch:file" -> an earlier analysis
const AN_POLL = {}; // channel id (or "ch:video id") -> a poll is scheduled
const AV = {};      // "ch:video id" -> one video's analyses {analysis, analysis_at, history, job} from /api/an/video
const TL = {};      // "ch:slug" -> the episode's timeline lanes (shots and lines on the retention curve)
const EPAN = {};    // "ch:slug" -> the episode's checklist and its video's analysis (episode overview)
const anUi = ch => AN_UI[ch] ||= { days: 28, metric: 'views', sort: ['published', -1], old: '', sel: [] };  // sel: videos ticked to compare, in click order
const AN_CMP_COL = ['#338ced', '#e76624', '#00a888', '#d28e05', '#e24d8b', '#0aac23', '#9887ef', '#eb6263'];  // categorical slots 1-8, dark steps; pass the dataviz validator on --bg #121316
const AN_CMP_MAX = AN_CMP_COL.length, AN_CMP_MINV = 300;  // under 300 views a rate per 1.000 views is noise
const anCmpKey = ch => `${ch}:_cmp_${anUi(ch).sel.join('.')}`;
const AN_DAYS = [7, 28, 90, 365];
const TRAFFIC = {
  SHORTS: 'Feed do Shorts', YT_SEARCH: 'Busca do YouTube', YT_OTHER_PAGE: 'Outras páginas do YouTube', YT_CHANNEL: 'Página do canal',
  SUBSCRIBER: 'Feed de inscritos', RELATED_VIDEO: 'Vídeos sugeridos', EXT_URL: 'Sites externos', PLAYLIST: 'Playlists', NO_LINK_OTHER: 'Direto ou desconhecido',
  HASHTAGS: 'Hashtags', SHORTS_CONTENT_LINKS: 'Links em Shorts', SOUND_PAGE: 'Página do áudio', NOTIFICATION: 'Notificações', BROWSE: 'Início do YouTube',
  END_SCREEN: 'Telas finais', ADVERTISING: 'Anúncios', YT_PLAYLIST_PAGE: 'Página de playlist', CAMPAIGN_CARD: 'Cards', ANNOTATION: 'Anotações',
};
const DEVICE = { MOBILE: 'Celular', TV: 'TV', DESKTOP: 'Computador', TABLET: 'Tablet', GAME_CONSOLE: 'Console' };
const GENDER = { male: 'Homens', female: 'Mulheres', user_specified: 'Outro', genderUserSpecified: 'Outro' };  // the API sends genderUserSpecified
const METRIC = { views: 'Views', engagedViews: 'Views engajadas', estimatedMinutesWatched: 'Minutos assistidos', subs: 'Inscritos líquidos', revenue: 'Receita' };
const REGION = (() => { try { return new Intl.DisplayNames([I18N.locale], { type: 'region' }); } catch { return null; } })();
const anName = (map, k) => map[k] || String(k).replace(/_/g, ' ').toLowerCase();
const anUsd = n => Intl.NumberFormat(I18N.locale, { style: 'currency', currency: 'USD', maximumFractionDigits: n >= 1000 ? 0 : 2 }).format(n || 0);
const anNum = n => Math.abs(n) >= 10000 ? Intl.NumberFormat(I18N.locale, { notation: 'compact', maximumFractionDigits: 1 }).format(n) : fmtN(Math.round(n || 0));
const anSecs = s => s >= 60 ? `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, '0')}` : `${Math.round(s || 0)} s`;
const anDay = d => new Date(d + 'T12:00').toLocaleDateString(I18N.locale, { day: 'numeric', month: 'short' });

// ---------- data: the saved report, a fetch running in the app, Claude writing a new analysis ----------
async function anLoad(ch) {
  const j = await fetch(`/api/yt/report?ch=${ch}`).then(r => r.json()).catch(() => null);
  if (!j) return;
  const was = AN[ch], same = was && JSON.stringify(was.analysis) === JSON.stringify(j.analysis) && was.analysis_at === j.analysis_at && was.report?.at === j.report?.at && JSON.stringify(was.job) === JSON.stringify(j.job);
  AN[ch] = j;
  const st = cs();
  if (!same && anEp(st?.ep) && st.ch.id === ch) renderPage(true);
}
const anWhen = s => { const d = s && new Date(String(s).replace(' ', 'T')); return d && !isNaN(d) ? hm(d / 1000) : s || ''; };  // "2026-11-30 10:48" -> "hoje, 10:48"
const avEp = vid => (vid.includes('.') ? '_cmp_' : '_an_') + vid;  // the tab of a video's (id) or a comparison's (id.id...) analyses
async function avLoad(ch, vid) {
  const j = await fetch(`/api/an/video?ch=${ch}&v=${vid}`).then(r => r.json()).catch(() => null);
  if (!j) return;
  const k = `${ch}:${vid}`, same = JSON.stringify(AV[k]) === JSON.stringify(j);
  AV[k] = j;
  if (!same && cs()?.ep === avEp(vid) && cs().ch.id === ch) renderPage(true);
}
// while the app fetches (every 1.5 s) or Claude writes the analysis (every 5 s); stops when the page is not on screen
function anPoll(ch, vid) {
  const k = vid ? `${ch}:${vid}` : ch, ep = vid ? avEp(vid) : '_analytics';
  if (AN_POLL[k]) return;
  AN_POLL[k] = true;
  const tick = async () => {
    await (vid ? avLoad(ch, vid) : anLoad(ch));
    const st = S[`${ch}:${ep}`], c = cs(), on = c?.ch.id === ch && (vid ? c.ep === ep : c.ep === '_analytics' || c.ep === '_numbers');
    const run = (vid ? AV[k] : AN[ch])?.job?.running, writing = st && busy(st) === 'running';
    if (on && (run || writing)) setTimeout(tick, run ? 1500 : 5000); else AN_POLL[k] = false;
  };
  tick();
}
// one video's "Nova análise": fresh numbers, then a new chat in that video's own conversation
async function anAskV(ch, vid) {
  const r = await post('/api/an/video', { ch, v: vid }).catch(() => null), j = r && await r.json().catch(() => ({}));
  if (!r?.ok) return tell(I18N.t(`Não pediu a análise: ${j?.error || 'sem resposta do app'}.`));
  const k = `${ch}:${vid}`;
  AV[k] = { ...(AV[k] || {}), job: j }; anUi(k).old = ''; vid.split('.').forEach(i => delete AN_VID[`${ch}:${i}`]);
  if (cs()?.ep === avEp(vid)) renderPage(true);
  anPoll(ch, vid);
}
const anTab = (ch, ep) => { const k = `${ch}:${ep}`; TP[k] = { p: 'ov', ed: false }; openTab(k); };
const anOpenV = (ch, vid) => anTab(ch, '_an_' + vid);
window.anVTitle = st => AN[st.ch.id]?.report?.videos.find(x => '_an_' + x.id === st.ep)?.title || '';
window.anTitle = st => { const t = window.anVTitle(st); return t ? `${I18N.t('Vídeo')} · ${t}` : ''; };
// the episode's timeline: when each shot starts and what is said, to place them on the retention curve
function anTl(c, s) {
  const k = `${c}:${s}`;
  if (TL[k] === undefined) {
    TL[k] = null;
    fetch(`/api/timeline?ch=${c}&slug=${encodeURIComponent(s)}`).then(r => r.ok ? r.json() : {}).catch(() => ({})).then(j => { TL[k] = j?.lanes || {}; renderPage(true); });
  }
  return TL[k];
}
// which videos a "Nova análise" reads: "" all, "d<days>" published in the last days, "n<count>" the newest ones
const AN_SCOPES = [['', 'Todos os vídeos'], ['d30', 'Últimos 30 dias'], ['d90', 'Últimos 90 dias'], ['d180', 'Últimos 6 meses'], ['d365', 'Último ano'],
  ['n10', 'Últimos 10 vídeos'], ['n25', 'Últimos 25 vídeos'], ['n50', 'Últimos 50 vídeos']];
const anScope = ch => store.get('ss.anscope.' + ch, '');
async function anFetch(ch, analyze) {
  const r = await post('/api/yt/report', { ch, analyze, scope: analyze ? anScope(ch) : '' }).catch(() => null), j = r && await r.json().catch(() => ({}));
  if (!r?.ok) return tell(I18N.t(`Não buscou os números: ${j?.error || 'sem resposta do app'}.`));
  AN[ch] = { ...(AN[ch] || {}), job: j };
  if (analyze) anUi(ch).old = '';
  for (const k in AN_VID) if (k.startsWith(ch + ':')) delete AN_VID[k];
  renderPage(true); anPoll(ch);
}

// ---------- marks: one line chart (crosshair + tooltip, arrows on focus) and bar lists ----------
const CHARTS = {};  // chart id -> {pts, fmt, x(i), y(v)}
const niceMax = v => { const e = 10 ** Math.floor(Math.log10(v || 1)), m = v / e; return (m <= 1 ? 1 : m <= 2 ? 2 : m <= 2.5 ? 2.5 : m <= 5 ? 5 : 10) * e; };
// pts: [{x: label, y}]; one series, so the card title names it and there is no legend
// the inner width of a full-width card on this tab (page padding 2x24, card padding 2x18; the page stops at 1800 px)
const anW = () => Math.max(480, Math.min(1800, ($('#page')?.clientWidth || 1100) - 48) - 36);
function anLine(id, pts, fmt, label, W = 600, H = 220, marks = []) {
  if (pts.length < 2) return '<p class="none">Sem dados ainda: o YouTube leva uns 2 dias para mostrar os números.</p>';
  const L = 46, R = 56, T = 14, B = 24, max = niceMax(Math.max(...pts.map(p => p.y), 0) * 1.05);
  const x = i => L + i * (W - L - R) / (pts.length - 1), y = v => T + (1 - Math.max(0, v) / max) * (H - T - B);
  CHARTS[id] = { pts, fmt, x, y, label };
  const line = pts.map((p, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(p.y).toFixed(1)}`).join('');
  const n = pts.length - 1, last = pts[n], mid = Math.round(n / 2);
  const grid = [0, max / 2, max].map(v => `<line class="g" x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}"/><text class="t" x="${L - 8}" y="${y(v) + 4}" text-anchor="end">${esc(fmt(v, true))}</text>`).join('');
  const mk = marks.filter(m => m.i >= 0 && m.i <= n).map(m => m.n ? `<g class="mo"><line x1="${x(m.i)}" x2="${x(m.i)}" y1="${T + 9}" y2="${H - B}"/><circle cx="${x(m.i)}" cy="${T}" r="9"/><text x="${x(m.i)}" y="${T + 4}" text-anchor="middle">${m.n}</text><title>${esc(m.label || '')}</title></g>`
    : `<line class="sh" x1="${x(m.i)}" x2="${x(m.i)}" y1="${T}" y2="${H - B}"/>`).join('');
  const xs = [[0, 'start'], [mid, 'middle'], [n, 'end']].map(([i, a]) => `<text class="t" x="${x(i)}" y="${H - 6}" text-anchor="${a}">${esc(pts[i].x)}</text>`).join('');
  return `<div class="an-chart"><svg viewBox="0 0 ${W} ${H}" data-chart="${id}" tabindex="0" role="img" aria-label="${esc(label)}: ${esc(pts[0].x)} ${esc(fmt(pts[0].y))}, ${esc(last.x)} ${esc(fmt(last.y))}">
    ${grid}${mk}${xs}<path class="a" d="${line}L${x(n)},${y(0)}L${x(0)},${y(0)}Z"/><path class="l" d="${line}"/>
    <circle class="d" cx="${x(n)}" cy="${y(last.y)}" r="4"/><text class="v" x="${x(n) + 8}" y="${y(last.y) + 4}">${esc(fmt(last.y, true))}</text>
    <line class="xh" y1="${T}" y2="${H - B}" visibility="hidden"/><circle class="xd" r="4" visibility="hidden"/></svg><div class="an-tip" hidden></div></div>`;
}
function anPoint(svg, i) {
  const c = CHARTS[svg.dataset.chart], tip = svg.nextElementSibling;
  if (!c) return;
  if (c.multi) {
    i = Math.max(0, Math.min(c.xmax, i)); svg.dataset.i = i;
    const px = c.x(i), r = svg.getBoundingClientRect(), k = r.width / svg.viewBox.baseVal.width, el = (t, cls, txt) => Object.assign(document.createElement(t), { className: cls, textContent: txt });
    for (const a of ['x1', 'x2']) svg.querySelector('.xh').setAttribute(a, px);
    svg.querySelector('.xh').setAttribute('visibility', 'visible');
    const rows = c.multi.map((s, j) => {
      const p = s.pts.length && s.pts.reduce((a, q) => Math.abs(q[0] - i) < Math.abs(a[0] - i) ? q : a), dot = svg.querySelector(`.xd[data-s="${j}"]`), near = p && Math.abs(p[0] - i) <= c.tol;
      if (near) { dot.setAttribute('cx', c.x(p[0])); dot.setAttribute('cy', c.y(p[1])); }
      dot.setAttribute('visibility', near ? 'visible' : 'hidden');
      if (!near) return null;
      const row = el('span', 'an-tr', ''), sub = s.sub?.(p), sw = el('i', 'an-sw', '');
      sw.style.setProperty('--c', s.col);
      row.append(sw, el('b', '', String(s.n)), el('span', '', ` ${s.f ? s.f(s.raw[p[0]]) : c.yf(p[1])}${sub ? ' · ' + sub : ''}`));
      return row;
    }).filter(Boolean);
    tip.replaceChildren(el('strong', '', c.xf(i)), ...rows);
    tip.hidden = false;
    tip.style.left = Math.min(r.width - tip.offsetWidth, Math.max(0, px * k - tip.offsetWidth / 2)) + 'px';
    tip.style.top = Math.max(0, c.T * k - tip.offsetHeight - 6) + 'px';
    return;
  }
  i = Math.max(0, Math.min(c.pts.length - 1, i)); svg.dataset.i = i;
  const p = c.pts[i], px = c.x(i), py = c.y(p.y), r = svg.getBoundingClientRect(), k = r.width / svg.viewBox.baseVal.width;
  svg.querySelector('.xh').setAttribute('x1', px); svg.querySelector('.xh').setAttribute('x2', px); svg.querySelector('.xh').setAttribute('visibility', 'visible');
  Object.entries({ cx: px, cy: py, visibility: 'visible' }).forEach(([a, v]) => svg.querySelector('.xd').setAttribute(a, v));
  tip.replaceChildren(Object.assign(document.createElement('strong'), { textContent: c.fmt(p.y) }), Object.assign(document.createElement('span'), { textContent: p.tip || p.x }));
  tip.hidden = false;
  tip.style.left = Math.min(r.width - tip.offsetWidth, Math.max(0, px * k - tip.offsetWidth / 2)) + 'px';
  tip.style.top = Math.max(0, py * k - tip.offsetHeight - 12) + 'px';
}
function anHide(svg) {
  svg.querySelectorAll('.xh, .xd').forEach(e => e.setAttribute('visibility', 'hidden')); svg.nextElementSibling.hidden = true;
}
// a click on the chart: the players of that chart (video[data-play=<chart id>]) go to that point, paused; a line marks it
function anPin(svg) {
  const c = CHARTS[svg.dataset.chart], vids = $('#page').querySelectorAll(`video[data-play="${svg.dataset.chart}"]`);
  if (!c || !vids.length || svg.dataset.i == null) return false;
  const i = +svg.dataset.i, f = c.secs ? null : c.multi ? i / c.xmax : c.pts[i]?.f;
  if (f == null && !c.secs) return false;
  svg.querySelector('.pinl')?.remove();
  const l = svg.querySelector('.xh').cloneNode(); l.setAttribute('class', 'pinl'); l.setAttribute('visibility', 'visible'); svg.append(l);
  for (const v of vids) {
    const go = () => { v.pause(); v.currentTime = Math.min(v.duration - 0.05, Math.max(0, c.secs ? i : f * v.duration)); };
    v.duration ? go() : v.addEventListener('loadedmetadata', go, { once: true });
  }
  return true;
}
const AN_PV = 170;  // the player's width beside one video's retention chart
const anPv = (id, url, title, ctl) => `<video class="an-pv" data-play="${id}" src="${esc(url)}#t=0.1" preload="metadata" muted playsinline${ctl ? ' controls' : ''} aria-label="${esc(title)}"></video>`;
const anIndex = (svg, e) => {
  const c = CHARTS[svg.dataset.chart], r = svg.getBoundingClientRect(), px = (e.clientX - r.left) * svg.viewBox.baseVal.width / r.width;
  return Math.round((px - c.x(0)) / (c.x(1) - c.x(0)));
};
for (const root of [$('#page'), $('#overview')]) {
  root.addEventListener('pointermove', e => { const s = e.target.closest('svg[data-chart]'); if (s && CHARTS[s.dataset.chart]) anPoint(s, anIndex(s, e)); });
  root.addEventListener('pointerout', e => { const s = e.target.closest('svg[data-chart]'); if (s && !s.contains(e.relatedTarget)) anHide(s); });
  root.addEventListener('focusin', e => { const s = e.target.closest?.('svg[data-chart]'), c = s && CHARTS[s.dataset.chart]; if (c && s.matches(':focus-visible')) anPoint(s, c.multi ? c.xmax : c.pts.length - 1); });
  root.addEventListener('focusout', e => { const s = e.target.closest?.('svg[data-chart]'); if (s) anHide(s); });
  root.addEventListener('keydown', e => {
    const s = e.target.closest?.('svg[data-chart]'), d = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
    if (s && d) { e.preventDefault(); anPoint(s, +s.dataset.i + d); }
    else if (s && (e.key === 'Enter' || e.key === ' ') && anPin(s)) e.preventDefault();
  });
  root.addEventListener('click', e => { const s = e.target.closest?.('svg[data-chart]'); if (s) anPin(s); });
}
// [[label, value]] biggest first; the share is printed at the tip, so no hover is needed
function anBars(rows, fmt = v => `${Math.round(v)}%`, n = 8) {
  const tot = rows.reduce((a, [, v]) => a + v, 0) || 1, top = rows.slice(0, n), max = Math.max(...top.map(([, v]) => v), 1);
  if (!top.length) return '<p class="none">Sem dados.</p>';
  return `<ul class="an-bars">${top.map(([l, v]) => `<li title="${esc(l)}: ${esc(anNum(v))}"><span class="l">${esc(l)}</span>
    <span class="b"><i style="width:${(v / max * 100).toFixed(1)}%"></i></span><span class="v">${esc(fmt(v / tot * 100, v))}</span></li>`).join('')}</ul>`;
}
const anDelta = (v, was, opt = {}) => {
  if (was == null || was === 0 || v == null) return '';
  const p = (v - was) / Math.abs(was) * 100, up = p >= 0, good = up === !opt.downGood;
  return `<em class="${Math.abs(p) < 0.5 ? '' : good ? 'up' : 'down'}"${opt.tip ? ` title="${opt.tip}"` : ''}><span aria-hidden="true">${up ? '▲' : '▼'}</span> ${up ? '+' : ''}${Math.round(p)}%</em>`;
};
const anTile = (label, v, was, opt = {}) => `<div class="an-tile"><span>${label}</span><strong>${v == null ? '–' : esc((opt.fmt || anNum)(v))}</strong>${anDelta(v, was, opt)}</div>`;
const anAge = v => (Date.now() - new Date(v.published + 'T12:00')) / 864e5;  // days since it came out
const AN_TOT = ['views', 'engaged', 'likes', 'comments', 'shares', 'subs'], AN_YOUNG = 28;  // totals keep growing the first weeks
const anMed = xs => { xs = xs.filter(x => x != null).map(Number).sort((a, b) => a - b); return xs.length ? (xs[(xs.length - 1) >> 1] + xs[xs.length >> 1]) / 2 : null; };
// videos that count: 100+ views and pushed to the feed (skip = YouTube never showed it there, see youtube.flag_skipped)
const anOk = v => v.views >= 100 && !v.skip;
const AN_SKIP_TIP = 'O YouTube não mostrou no feed de Shorts: menos de 2% das views medianas do canal depois de 3+ dias. Fica fora das médias, do ranking e das análises.';
// the list at the end of the page: videos left out of every comparison
function anSkipped(vids) {
  const xs = vids.filter(v => v.skip);
  return xs.length ? `<section class="an-card"><h3>Vídeos não considerados <span class="an-note">${I18N.t(AN_SKIP_TIP)}</span></h3>
    <ul class="an-rk">${xs.map(v => `<li><button data-an-open="${esc(v.id)}"><i class="an-th"><img src="https://i.ytimg.com/vi/${esc(v.id)}/mqdefault.jpg" alt="" loading="lazy"></i>
    <span class="t no-i18n">${esc(v.title)}</span><span class="v no-i18n">${esc(v.published)} · ${fmtN(v.views)} views</span></button></li>`).join('')}</ul></section>` : '';
}
const anPer = v => v.a_views ? (v.subs || 0) / v.a_views * 1000 : null;  // subs are Analytics (2 days late): over Analytics' views
// the channel's typical video: medians of its videos with 100+ views (one viral video does not move it);
// totals only from videos 28+ days old, so a new video is not measured against finished ones
function anChAvg(vids) {
  const ok = vids.filter(anOk);
  if (ok.length < 3) return {};
  const old = ok.filter(v => anAge(v) >= AN_YOUNG);
  return { n: ok.length, ok, ...Object.fromEntries(AN_TOT.map(k => [k, old.length >= 3 ? anMed(old.map(v => v[k])) : null])),
    avg_pct: anMed(ok.map(v => v.avg_pct)), avg_s: anMed(ok.map(v => v.avg_s)), hook: anMed(ok.map(anHook)), per: anMed(ok.map(anPer)) };
}
// the median put beside one video: no totals while it is young; % and time watched only against videos of about its length
function anFor(avg, v) {
  if (!avg.n) return avg;
  const near = avg.ok.filter(o => o.id !== v.id && v.duration_s && Math.abs(o.duration_s - v.duration_s) <= v.duration_s * 0.25), m = k => near.length >= 3 ? anMed(near.map(o => o[k])) : null;
  const out = { ...avg, avg_pct: m('avg_pct'), avg_s: m('avg_s') };
  if (anAge(v) < AN_YOUNG) for (const k of AN_TOT) out[k] = null;
  return out;
}

const anSum = (rows, k) => rows.reduce((n, r) => n + (r[k] || 0), 0);
const anAvg = (rows, k) => { const w = anSum(rows, 'views'); return w ? rows.reduce((n, r) => n + (r[k] || 0) * (r.views || 0), 0) / w : null; };
const anNet = rows => anSum(rows, 'subscribersGained') - anSum(rows, 'subscribersLost');

// ---------- the page ----------
window.anHtml = st => {
  const ch = st.ch.id, d = AN[ch], u = anUi(ch), vid = st.ep.startsWith('_an_') ? st.ep.slice(4) : null, rep = st.ep === '_analytics';
  const cmp = st.ep.startsWith('_cmp_') ? st.ep.slice(5).split('.') : null;
  if (!d) { anPoll(ch); return '<p class="none loading">Carregando números…</p>'; }
  const run = d.job?.running, on = ytName(ch);
  if (run || st.status === 'running') anPoll(ch);
  const job = run ? `<p class="an-job" role="status"><span class="an-spin" aria-hidden="true"></span>Buscando números no YouTube…<span class="no-i18n">${esc(d.job.step || '')}</span></p>`
    : d.job?.error ? `<p class="an-err" role="alert">Não buscou os números: <span class="no-i18n">${esc(d.job.error)}</span></p>` : '';
  const acts = !on ? `<div class="acts"><button class="primary small" data-an="connect">Conectar YouTube</button></div>`
    : rep ? `<div class="acts"><select class="small" aria-label="Vídeos da análise" title="Quais vídeos o Claude analisa: vídeos antigos podem não servir mais de referência"
        onchange="store.set('ss.anscope.${ch}', this.value)">${AN_SCOPES.map(([v, l]) => `<option value="${v}"${v === anScope(ch) ? ' selected' : ''}>${l}</option>`).join('')}</select><button class="primary small" data-an="ask"${run || st.status === 'running' ? ' disabled' : ''} title="Busca os números de novo e pede ao Claude uma análise com sugestões">Nova análise</button></div>`
    : `<div class="acts"><button class="ghost small" data-an="refresh"${run ? ' disabled' : ''}>Atualizar números</button></div>`;
  if (vid) {
    const v = d.report?.videos.find(x => x.id === vid);
    return v ? anVideo(st, d, v, job) : `<div class="ov-empty"><h2>Vídeo</h2><p>Este vídeo ainda não está nos números do canal. Abra Analytics e clique em Atualizar números.</p></div>`;
  }
  if (cmp) return d.report ? anCompare(st, d, cmp, job) : `<div class="ov-empty"><h2>Comparar vídeos</h2><p>Ainda não há números deste canal. Abra Analytics e clique em Atualizar números.</p></div>`;
  if (rep) return anReports(st, d, u, acts, job);
  if (!d.report) return `<div class="ov-empty"><h2>Analytics</h2><p>${on ? 'Ainda não há números deste canal. Clique em Atualizar números.' : 'Conecte o canal do YouTube deste canal para ver os números.'}</p>${acts}${job}</div>`;
  return anChannel(st, d, u, acts, job);
};

function anChannel(st, d, u, acts, job) {
  const rep = d.report, c = rep.channel, ch = st.ch.id, dl = rep.daily || [], days = u.days;
  const a = dl.slice(-days), b = dl.slice(-2 * days, -days), from = a[0]?.day || '';
  const sum = anSum, avg = anAvg, net = anNet;
  const hasB = b.length === a.length, pb = (f) => hasB ? f(b) : null;
  const rv = rep.revenue_daily || [], rvs = xs => xs.reduce((n, x) => n + x[1], 0);
  const tiles = dl.length ? `<div class="an-tiles">
    ${anTile('Views', sum(a, 'views'), pb(r => sum(r, 'views')))}
    ${dl.some(r => 'engagedViews' in r) ? anTile('Views engajadas', sum(a, 'engagedViews'), pb(r => sum(r, 'engagedViews'))) : ''}
    ${anTile('Horas assistidas', sum(a, 'estimatedMinutesWatched') / 60, pb(r => sum(r, 'estimatedMinutesWatched') / 60))}
    ${anTile('Duração média assistida', avg(a, 'averageViewDuration'), pb(r => avg(r, 'averageViewDuration')), { fmt: anSecs })}
    ${anTile('% médio assistido', avg(a, 'averageViewPercentage'), pb(r => avg(r, 'averageViewPercentage')), { fmt: x => Math.round(x) + '%' })}
    ${anTile('Inscritos líquidos', net(a), pb(net))}
    ${anTile('Likes', sum(a, 'likes'), pb(r => sum(r, 'likes')))}
    ${anTile('Compartilhamentos', sum(a, 'shares'), pb(r => sum(r, 'shares')))}
    ${rv.length ? anTile('Receita estimada', rvs(rv.slice(-days)), rv.length >= 2 * days ? rvs(rv.slice(-2 * days, -days)) : null, { fmt: anUsd }) : ''}</div>` : '';
  const rvd = Object.fromEntries(rv), mv = (r, k) => k === 'subs' ? (r.subscribersGained || 0) - (r.subscribersLost || 0) : k === 'revenue' ? rvd[r.day] || 0 : r[k] || 0;
  const mf = k => k === 'revenue' ? y => anUsd(y) : (y, ax) => ax ? anNum(y) : fmtN(Math.round(y));
  const metrics = Object.entries(METRIC).filter(([k]) => k === 'subs' || (k === 'revenue' ? rv.length : dl.some(r => k in r)));
  const over = u.over?.filter(k => metrics.some(([m]) => m === k)) || [], col = k => AN_CMP_COL[over.indexOf(k)];
  const one = over.length === 1 ? over[0] : u.metric, pts = a.map(r => ({ x: anDay(r.day), y: mv(r, one) }));
  const chart = over.length > 1
    ? anMulti('an-daily', over.map(k => { const raw = a.map(r => mv(r, k)), mx = Math.max(...raw, 0) || 1; return { n: I18N.t(METRIC[k]), col: col(k), raw, f: mf(k), pts: raw.map((v, i) => [i, v / mx * 100]) }; }),
      { xmax: Math.max(1, a.length - 1), xf: i => anDay(a[Math.round(i)]?.day || from), yf: v => Math.round(v) + '%', label: over.map(k => METRIC[k]).join(' × '), W: anW(), H: 260, tol: 0.5, R: 16, ends: false, ymax: 100 })
      + '<p class="an-note">Cada linha na própria escala: 100% é o maior dia dela no período. Passe o mouse para ver os números.</p>'
    : anLine('an-daily', pts, mf(one), METRIC[one], anW(), 260);
  const tr = {};
  for (const [day, src, n] of rep.traffic_daily || []) if (day >= from) tr[src] = (tr[src] || 0) + n;
  const au = rep.audience?.[days] || {}, ent = (o, f) => Object.entries(o || {}).map(([k, n]) => [f(k), n]).sort((x, y) => y[1] - x[1]);
  return `<div class="pg an an-full">
    <div class="an-head"><div><p class="eyebrow">YouTube · atualizado <span class="no-i18n">${esc(anWhen(rep.at))}</span></p><h2 class="no-i18n">${esc(c.title)}</h2>
      <p class="an-sub"><span><strong>${fmtN(c.subscribers)}</strong> inscritos</span><span><strong>${anNum(c.views)}</strong> views no total</span><span><strong>${c.videos}</strong> vídeos</span></p></div>${acts}</div>
    ${job}
    <div class="an-filters" role="group" aria-label="Período">${AN_DAYS.map(n => `<button class="an-chip" data-an-days="${n}" aria-pressed="${n === days}">${n} dias</button>`).join('')}
      <span class="an-note">${hasB ? `Comparado com os ${days} dias anteriores` : ''}</span></div>
    ${tiles}
    <section class="an-card"><div class="an-card-h"><h3>${over.length > 1 ? over.map(k => I18N.t(METRIC[k])).join(' × ') : I18N.t(METRIC[one])} ${I18N.t('por dia')}</h3><div class="an-seg" role="group" aria-label="Métrica do gráfico">
      ${metrics.map(([k, l]) => `<button class="an-chip" data-an-metric="${k}" aria-pressed="${u.over ? over.includes(k) : k === u.metric}">${u.over && over.includes(k) ? `<i class="an-sw" style="--c:${col(k)}"></i>` : ''}${l}</button>`).join('')}
      <button class="an-chip an-over" data-an-over aria-pressed="${!!u.over}" title="Várias métricas no mesmo gráfico">Sobrepor</button></div></div>
      ${chart}</section>
    <div class="an-cols">
      <section class="an-card"><h3>De onde vêm as views</h3>${anBars(ent(tr, k => I18N.t(anName(TRAFFIC, k))))}</section>
      <section class="an-card"><h3>Países</h3>${anBars(ent(au.country, k => REGION?.of(k) || k))}</section>
      <section class="an-card"><h3>Dispositivos</h3>${anBars(ent(au.device, k => I18N.t(anName(DEVICE, k))))}</section>
      <section class="an-card"><h3>Idade e gênero</h3>${anBars(ent(au.age, k => k.replace('age', '').replace('-', '–')))}<div class="an-gap"></div>${anBars(ent(au.gender, k => I18N.t(anName(GENDER, k))))}</section>
    </div>
    <section class="an-card"><h3>Vídeos <span class="an-note">números desde a publicação · clique para abrir a análise do vídeo</span></h3>${anCmpBar(u)}${anTable(rep.videos, u)}</section>
    ${anSkipped(rep.videos)}
    ${Object.keys(rep.errors || {}).length ? `<p class="nf-help">Sem dados de: <span class="no-i18n">${esc(Object.keys(rep.errors).join(', '))}</span>. Ative a "YouTube Analytics API" no Google Cloud.</p>` : ''}
  </div>`;
}

const AN_COLS = [
  ['published', 'Data', v => v.published], ['title', 'Título'], ['duration_s', 'Duração', v => anSecs(v.duration_s)], ['views', 'Views', v => fmtN(v.views)],
  ['engaged', 'Engajadas', v => v.engaged != null ? fmtN(v.engaged) : ''], ['avg_pct', '% médio', v => v.avg_pct != null ? v.avg_pct + '%' : ''],
  ['avg_s', 'Média assistida', v => v.avg_s != null ? anSecs(v.avg_s) : ''], ['hook', 'Ficaram', v => anHook(v) == null ? '' : anPct(anHook(v))],
  ['likes', 'Likes', v => fmtN(v.likes)], ['comments', 'Coment.', v => fmtN(v.comments)], ['shares', 'Compart.', v => v.shares != null ? fmtN(v.shares) : ''],
  ['subs', '+Inscr.', v => v.subs != null ? fmtN(v.subs) : ''], ['revenue', 'Receita', v => v.revenue != null ? anUsd(v.revenue) : '–'],
];
const anVal = (v, k) => k === 'hook' ? anHook(v) : v[k];
function anTable(vids, u) {
  const [k, dir] = u.sort;
  const rows = [...vids].sort((a, b) => { const x = anVal(a, k), y = anVal(b, k); return x == null ? 1 : y == null ? -1 : (x > y ? 1 : x < y ? -1 : 0) * dir; });
  const sel = u.sel, full = sel.length >= AN_CMP_MAX, cols = AN_COLS.filter(([c]) => c !== 'revenue' || vids.some(v => v.revenue != null));  // Receita: only with the money scope
  return `<div class="an-scroll"><table class="an-tbl"><thead><tr><th class="an-sel"><span class="sr">Comparar</span></th>${cols.map(([c, l]) => `<th aria-sort="${c === k ? (dir > 0 ? 'ascending' : 'descending') : 'none'}">
    <button data-an-sort="${c}"${c === 'hook' ? ` title="${esc(I18N.t(AN_HOOK_TIP))}"` : ''}>${l}${c === k ? `<span aria-hidden="true">${dir > 0 ? ' ↑' : ' ↓'}</span>` : ''}</button></th>`).join('')}</tr></thead>
    <tbody>${rows.slice(0, 300).map(v => `<tr data-an-v="${esc(v.id)}" tabindex="0"><td class="an-sel"><input type="checkbox" data-an-sel="${esc(v.id)}"${sel.includes(v.id) ? ' checked' : full ? ' disabled' : ''} aria-label="${esc(I18N.t('Comparar'))}: ${esc(v.title)}"></td>${cols.map(([c, , f]) => c === 'title'
      ? `<td class="an-t no-i18n"><div class="an-tw"><i class="an-th"><img src="https://i.ytimg.com/vi/${esc(v.id)}/mqdefault.jpg" alt="" loading="lazy"></i><span>${esc(v.title)}${v.episode ? `<small>${esc(v.episode)}</small>` : ''}</span></div></td>` : `<td>${esc(f(v))}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
}

// a video's or a comparison's own analyses: the current one or the one picked from the history, and the list of them
function anOwn(st, key) {
  const ch = st.ch.id, k = `${ch}:${key}`, a = AV[k], ui = anUi(k), n = ui.old, run = a?.job?.running, writing = st.status === 'running';
  if (a === undefined || run || writing) anPoll(ch, key);
  if (n && AN_OLD[`${k}:${n}`] === undefined) {
    AN_OLD[`${k}:${n}`] = null;
    fetch(`/api/yt/analysis?ch=${ch}&v=${key}&n=${encodeURIComponent(n)}`).then(r => r.json()).then(j => { AN_OLD[`${k}:${n}`] = j.text || ''; renderPage(true); });
  }
  const cur = a?.analysis ? anHeadOf(a.analysis) : null;
  return { a, ui, run, writing, doc: n ? AN_OLD[`${k}:${n}`] : a?.analysis,
    list: (cur ? anItem('', a.analysis_at || '', cur, true, n) : '') + (a?.history || []).map(h => anItem(h.n, anStamp(h.n), h, false, n)).join('') };
}
function anVideo(st, d, v, job) {
  const ch = st.ch.id, x = anVidNums(ch, v), { a, ui, run, writing, doc, list } = anOwn(st, v.id);
  const byDate = [...d.report.videos].sort((p, q) => q.published.localeCompare(p.published)), prev = byDate[byDate.findIndex(o => o.id === v.id) + 1];  // the one posted before
  const ep = v.episode && (v.episode.includes(':') ? v.episode.split(':') : [ch, v.episode]);
  const tl = ep ? anTl(ep[0], ep[1]) : {}, avg = anFor(anChAvg(d.report.videos.filter(o => o.id !== v.id)), v), tip = I18N.t(AN_AVG_TIP);
  // the curve: 100 points; each one's second, the line said there, the shot cuts and the analysis' moments
  const ret = x?.retention || [], rel = ret.length ? ret.reduce((s, r) => s + r[2], 0) / ret.length : null, dur = v.duration_s;
  const beat = t => (tl?.beats || []).find(b => t >= b.t0 && t < b.t1), clip = t => t.length > 80 ? t.slice(0, 78) + '…' : t;
  const rpts = ret.map(([f, w]) => { const b = dur && beat(f * dur); return { f, x: dur ? anSecs(f * dur) : Math.round(f * 100) + '%', y: w * 100,
    tip: `${dur ? anSecs(f * dur) + ' · ' : ''}${Math.round(f * 100)}% ${I18N.t('do vídeo')}${b ? ' · “' + clip(b.text) + '”' : ''}` }; });
  const f0 = ret[0]?.[0], f1 = ret.at(-1)?.[0], at = t => dur && f1 > f0 ? (t / dur - f0) / (f1 - f0) * (ret.length - 1) : -1;
  const moments = (doc && typeof doc === 'object' ? doc.moments || [] : []).filter(m => m && isFinite(+m.at));
  const marks = [...(tl?.shots || []).slice(1).map(s => ({ i: at(s.t0) })), ...moments.map((m, j) => ({ i: at(+m.at), n: j + 1, label: `${anSecs(+m.at)} · ${m.what || ''}` }))];
  const dpts = (x?.daily || []).map(r => ({ x: anDay(r.day), y: r.views || 0 }));
  const vjob = run ? `<p class="an-job" role="status"><span class="an-spin" aria-hidden="true"></span>Buscando os números deste vídeo…<span class="no-i18n">${esc(a.job.step || '')}</span></p>`
    : a?.job?.error ? `<p class="an-err" role="alert">Não pediu a análise: <span class="no-i18n">${esc(a.job.error)}</span></p>`
    : writing ? '<p class="an-job" role="status"><span class="an-spin" aria-hidden="true"></span>O Claude está analisando este vídeo no chat ao lado. A análise aparece aqui quando ele gravar.</p>' : '';
  return `<div class="pg an an-full">
    <div class="an-head"><div><nav class="an-crumbs" aria-label="Onde você está"><button data-an-back>Analytics</button><span aria-hidden="true">›</span><span>Vídeo</span></nav>
      <p class="eyebrow">Publicado <span class="no-i18n">${esc(v.published)}</span> · ${anSecs(dur)}</p><h2 class="no-i18n">${esc(v.title)}</h2>
      <p class="an-sub"><a href="https://youtu.be/${esc(v.id)}" target="_blank" rel="noopener">Abrir no YouTube</a>
      ${ep ? `<button class="ghost small" data-an-ep="${esc(ep.join(':'))}">Abrir episódio <span class="no-i18n">${esc(ep[1].replace(/_/g, ' '))}</span></button>` : ''}</p></div>
      <div class="acts">${prev ? `<button class="ghost small" data-an-prev="${esc(prev.id)}" title="${esc(prev.title)}">Comparar com o anterior</button>` : ''}
        <button class="primary small" data-av="ask"${run || writing ? ' disabled' : ''} title="Busca os números deste vídeo e abre um chat novo para a análise">Nova análise deste vídeo</button></div></div>
    ${job}${vjob}
    ${v.skip ? `<p class="an-err" role="note"><strong>Vídeo não considerado</strong> <span>${I18N.t(AN_SKIP_TIP)}</span></p>` : ''}
    ${avg.n ? `<p class="an-note">▲▼ comparado com a mediana do canal (${avg.n} vídeos com 100+ views)</p>` : ''}
    <div class="an-tiles">
      ${anTile('Views', v.views, avg.views, { tip })}${v.engaged != null ? anTile('Views engajadas', v.engaged, avg.engaged, { tip }) + anTile('Ficaram para ver', anHook(v), avg.hook, { tip, fmt: anPct }) : ''}
      ${anTile('% médio assistido', v.avg_pct, avg.avg_pct, { fmt: n => n + '%', tip })}${anTile('Duração média assistida', v.avg_s, avg.avg_s, { fmt: anSecs, tip })}
      ${anTile('Likes', v.likes, avg.likes, { tip })}${anTile('Comentários', v.comments, avg.comments, { tip })}${anTile('Compartilhamentos', v.shares, avg.shares, { tip })}${anTile('Inscritos ganhos', v.subs, avg.subs, { tip })}
      ${v.revenue != null ? anTile('Receita estimada', v.revenue, null, { fmt: anUsd }) : ''}
      ${rel != null ? `<div class="an-tile"><span>Retenção vs. vídeos do mesmo tamanho</span><strong>${Math.round(rel * 100)}</strong><em>0 a 100; 50 = típico no YouTube</em></div>` : ''}
    </div>
    ${x === null || x === undefined ? '<p class="none loading">Buscando os números deste vídeo…</p>' : x.error ? `<p class="an-err" role="alert">Não buscou os números do vídeo: <span class="no-i18n">${esc(x.error)}</span></p>` : `
    <section class="an-card"><h3>Retenção do público <span class="an-note">% de quem começou que ainda assiste; acima de 100% = gente revendo</span></h3>
      <div class="an-retv"><div>${anLine('an-ret', rpts, (y, ax) => Math.round(y) + '%', 'Retenção', anW() - (x.file ? AN_PV + 16 : 0), 260, marks)}
      ${(marks.length || x.file) && rpts.length > 1 ? `<p class="an-legend">${tl?.shots?.length > 1 ? '<span><i class="sh" aria-hidden="true"></i>corte de plano</span>' : ''}${moments.length ? '<span><i class="mo" aria-hidden="true"></i>momento da análise</span>' : ''}${x.file ? '<span>passe o mouse: a fala daquele segundo, e o vídeo toca dali; clique fixa o ponto</span>' : '<span>passe o mouse: a fala daquele segundo</span>'}</p>` : ''}</div>
      ${x.file ? anPv('an-ret', x.file, v.title, true) : ''}</div></section>`}
    <section class="an-card an-vrep"><h3>Análise do Claude</h3>
    ${list ? `<div class="an-rep"><nav aria-label="Análises"><ul class="an-list">${list}</ul></nav>
      <div>${doc ? `<div class="an-doc-bar">${moreMenu('a-' + ch + st.ep, mItem(`data-keep data-an-del="${esc(ui.old || '')}"`, 'Excluir análise', 'danger'))}</div>${anVDoc(doc)}` : doc === null ? '<p class="none loading">Carregando…</p>' : '<p class="none">Não abriu esta análise.</p>'}
      <p class="nf-help">Faça outras perguntas no chat ao lado: é a conversa só deste vídeo.</p></div></div>`
      : `<p class="none">Ainda sem análise deste vídeo. A primeira roda sozinha 48 h depois de publicar; depois, só quando você clica em Nova análise deste vídeo.</p>`}</section>
    ${x && !x.error ? `<div class="an-cols">
      <section class="an-card an-wide"><h3>Views por dia</h3>${anLine('an-vdaily', dpts, (y, ax) => ax ? anNum(y) : fmtN(Math.round(y)), 'Views por dia')}</section>
      <section class="an-card"><h3>De onde vêm as views</h3>${anBars(Object.entries(x.traffic || {}).filter(([, n]) => n).map(([s, n]) => [I18N.t(anName(TRAFFIC, s)), n]))}</section>
    </div>` : ''}
  </div>`;
}
// one video's numbers (daily views, traffic, the 100-point retention curve), fetched once: null while loading, {error} when YouTube refused
function anVidNums(ch, v) {
  const k = `${ch}:${v.id}`;
  if (AN_VID[k] === undefined) {
    AN_VID[k] = null;
    fetch(`/api/yt/video?ch=${ch}&id=${v.id}&pub=${v.published}`).then(async r => { const j = await r.json().catch(() => ({})); AN_VID[k] = r.ok ? j : { error: j.error || r.status }; })
      .catch(e => { AN_VID[k] = { error: String(e) }; }).then(() => renderPage(true));
  }
  return AN_VID[k];
}

// ---------- Comparar: 2 to 8 videos side by side, each with its number and color in the order they were ticked ----------
function anCmpBar(u) {
  const n = u.sel.length;
  return `<div class="an-cmpbar">${n ? `<span role="status">${n} de ${AN_CMP_MAX} marcados</span>` : `<span class="an-note">Marque de 2 a ${AN_CMP_MAX} vídeos para comparar.</span>`}
    <button class="primary small" data-an-cmp${n < 2 ? ' disabled' : ''} title="Abre a comparação numa aba nova. Botão do meio: em segundo plano.">Comparar</button>
    ${n ? '<button class="ghost small" data-an-clear>Limpar</button>' : ''}</div>`;
}
// several series on one x scale (0..xmax); series: [{n, col, pts: [[x, y]], sub(p)}]
function anMulti(id, series, { xmax, xf, yf, label, W = 600, H = 260, tol = 1, secs = false, R = 28, ends = true, ymax = null }) {
  const all = series.flatMap(s => s.pts);
  if (all.length < 2) return '<p class="none">Sem dados ainda.</p>';
  const L = 46, T = 14, B = 24, max = ymax ?? niceMax(Math.max(...all.map(p => p[1]), 0) * 1.05);
  const x = v => L + v / xmax * (W - L - R), y = v => T + (1 - Math.max(0, v) / max) * (H - T - B);
  CHARTS[id] = { multi: series, x, y, xmax, xf, yf, label, tol, T, secs };
  const grid = [0, max / 2, max].map(v => `<line class="g" x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}"/><text class="t" x="${L - 8}" y="${y(v) + 4}" text-anchor="end">${esc(yf(v, true))}</text>`).join('');
  const xs = [[0, 'start'], [xmax / 2, 'middle'], [xmax, 'end']].map(([v, a]) => `<text class="t" x="${x(v)}" y="${H - 6}" text-anchor="${a}">${esc(xf(v))}</text>`).join('');
  const lines = series.filter(s => s.pts.length > 1).map(s => {
    const d = s.pts.map((p, i) => `${i ? 'L' : 'M'}${x(p[0]).toFixed(1)},${y(p[1]).toFixed(1)}`).join(''), e = s.pts.at(-1);
    return `<path class="l" style="stroke:${s.col}" d="${d}"/>${ends ? `<text class="cl" x="${x(e[0]) + 6}" y="${y(e[1]) + 4}">${s.n}</text>` : ''}`;
  }).join('');
  const dots = series.map((s, j) => `<circle class="xd" data-s="${j}" r="4" style="fill:${s.col}" visibility="hidden"/>`).join('');
  return `<div class="an-chart"><svg viewBox="0 0 ${W} ${H}" data-chart="${id}" tabindex="0" role="img" aria-label="${esc(label)}">
    ${grid}${xs}${lines}<line class="xh" y1="${T}" y2="${H - B}" visibility="hidden"/>${dots}</svg><div class="an-tip" hidden></div></div>`;
}
function anCompare(st, d, ids, job) {
  const ch = st.ch.id, by = Object.fromEntries(d.report.videos.map(v => [v.id, v]));
  const vs = ids.map((id, i) => by[id] && { v: by[id], n: i + 1, col: AN_CMP_COL[i] }).filter(Boolean);
  if (vs.length < 2) return '<div class="ov-empty"><h2>Comparar vídeos</h2><p>Algum destes vídeos não está mais nos números do canal. Abra Analytics e clique em Atualizar números.</p></div>';
  for (const s of vs) s.x = anVidNums(ch, s.v);
  const sw = s => `<i class="an-sw" style="--c:${s.col}" aria-hidden="true"></i><b class="an-cn">${s.n}</b>`;
  const per = (v, k) => { const n = ['shares', 'subs'].includes(k) ? v.a_views : v.views; return n >= AN_CMP_MINV && v[k] != null ? v[k] / n * 1000 : null; }, rel = x => x?.retention?.length ? x.retention.reduce((a, r) => a + r[2], 0) / x.retention.length * 100 : null;
  const f1 = n => n.toFixed(1), pct = n => Math.round(n) + '%';
  // the channel's median (videos with 100+ views), a reference column that never wins the ▲
  const base = d.report.videos.filter(anOk), med = xs => { xs = xs.filter(x => x != null).map(Number).sort((a, b) => a - b); return xs.length ? (xs[(xs.length - 1) >> 1] + xs[xs.length >> 1]) / 2 : null; };
  const avgTd = (f, b = base) => base.length < 3 ? '' : (m => `<td class="avg">${m == null ? '–' : esc(f[1](m))}</td>`)(b.length >= 3 ? med(b.map(o => f[0]({ v: o }))) : null);
  const ages = vs.map(s => anAge(s.v)), durs = vs.map(s => +s.v.duration_s || 0), baseOld = base.filter(o => anAge(o) >= AN_YOUNG);
  const ageOk = Math.max(...ages) <= Math.min(...ages) * 1.5, lenOk = Math.min(...durs) > 0 && Math.max(...durs) <= Math.min(...durs) * 1.25;
  const d7 = s => {  // views from the day it came out (day 1) to day 7; the days come ~2 days late, so 9+ days old
    if (anAge(s.v) < 9 || !s.x?.daily) return null;
    const t0 = new Date(s.v.published.slice(0, 10) + 'T12:00').getTime();
    return s.x.daily.reduce((a, r) => { const k = Math.round((new Date(r.day + 'T12:00') - t0) / 864e5) + 1; return k >= 1 && k <= 7 ? a + (r.views || 0) : a; }, 0);
  };
  const avgTh = base.length < 3 ? '' : `<th class="avg" title="${esc(I18N.t(`mediana de ${base.length} vídeos do canal com 100+ views`))}">Média do canal</th>`;
  // [label, value, format, higher is better, tooltip, kind]: "age" = a total that grows with time, "len" = depends on the video's length
  const ROWS = [
    ['Views', s => s.v.views, fmtN, 1, '', 'age'], ['Views nos 7 primeiros dias', d7, fmtN, 1, 'do dia em que saiu até o 7º dia: justo entre vídeos de idades diferentes', 'd7'],
    ['Views engajadas', s => s.v.engaged, fmtN, 1, '', 'age'], ['Ficaram para ver', s => anHook(s.v), anPct, 1, AN_HOOK_TIP],
    ['% médio assistido', s => s.v.avg_pct, pct, 1, 'vídeos mais curtos têm % maior', 'len'], ['Duração média assistida', s => s.v.avg_s, anSecs, 1, 'vídeos mais longos têm duração maior', 'len'],
    ['Retenção vs. vídeos do mesmo tamanho', s => rel(s.x), n => String(Math.round(n)), 1, '0 a 100; 50 = típico no YouTube'],
    ['Likes por 1.000 views', s => per(s.v, 'likes'), f1, 1], ['Comentários por 1.000 views', s => per(s.v, 'comments'), f1, 1],
    ['Compartilhamentos por 1.000 views', s => per(s.v, 'shares'), f1, 1], ['Inscritos por 1.000 views', s => per(s.v, 'subs'), f1, 1],
    ['Likes', s => s.v.likes, fmtN, 1, '', 'age'], ['Inscritos ganhos', s => s.v.subs, fmtN, 1, '', 'age'], ['Duração do vídeo', s => s.v.duration_s, anSecs, 0],
    ...(vs.some(s => s.v.revenue != null) ? [['Receita estimada', s => s.v.revenue, anUsd, 1, '', 'age']] : []),
  ];
  const body = ROWS.map(([l, f, fmt, hi, tip, kind]) => {
    const fair = kind === 'age' ? ageOk : kind === 'len' ? lenOk : true;
    const xs = vs.map(f), ok = xs.filter(x => x != null), best = hi && fair && ok.length > 1 && new Set(ok).size > 1 ? Math.max(...ok) : null;
    return `<tr><th scope="row"${tip ? ` title="${esc(I18N.t(tip))}"` : ''}>${l}</th>${xs.map(x => x == null ? '<td>–</td>' : x === best
      ? `<td class="best"><span class="sr">melhor: </span><span aria-hidden="true">▲ </span>${esc(fmt(x))}</td>` : `<td>${esc(fmt(x))}</td>`).join('')}${avgTd([f, fmt], kind === 'age' ? baseOld : kind === 'd7' ? [] : base)}</tr>`;
  }).join('');
  const head = `<tr><th></th>${vs.map(s => `<th title="${esc(s.v.title)}">${sw(s)}</th>`).join('')}</tr>`;
  const wait = vs.some(s => s.x == null), errs = vs.filter(s => s.x?.error);
  // retention on the % of each video (lengths differ); views summed from the day each one came out
  const ret = vs.map(s => { const du = +s.v.duration_s || 0;
    return { n: s.n, col: s.col, pts: du ? (s.x?.retention || []).map(([f, w]) => [f * du, w * 100]) : [], sub: p => `${Math.round(p[0] / du * 100)}% do vídeo` }; }), rmax = Math.max(1, ...ret.flatMap(r => r.pts.map(p => p[0])));
  const day0 = s => new Date(s.v.published.slice(0, 10) + 'T12:00').getTime();
  const cum = vs.map(s => {
    let t = 0; const pts = (s.x?.daily || []).map(r => [Math.round((new Date(r.day + 'T12:00') - day0(s)) / 864e5) + 1, t += r.views || 0]).filter(p => p[0] >= 1 && p[0] <= 90);
    return { n: s.n, col: s.col, pts: pts.length ? [[0, 0], ...pts] : [] };  // from 0 views the day before, so a 1-day-old video still draws a line
  });
  const dmax = Math.max(2, ...cum.flatMap(s => s.pts.map(p => p[0])));
  const src = {};
  for (const s of vs) { const tot = Object.values(s.x?.traffic || {}).reduce((a, n) => a + n, 0) || 1; s.tr = {}; for (const [k, n] of Object.entries(s.x?.traffic || {})) { s.tr[k] = n / tot * 100; src[k] = (src[k] || 0) + s.tr[k]; } }
  const top = Object.entries(src).sort((a, b) => b[1] - a[1]).slice(0, 7).map(([k]) => k);
  const share = n => n ? (n < 0.5 ? '&lt;1%' : Math.round(n) + '%') : '–', ct = d.report.traffic || {}, ctot = Object.values(ct).reduce((a, n) => a + n, 0);
  const trBody = top.map(k => `<tr><th scope="row">${esc(I18N.t(anName(TRAFFIC, k)))}</th>${vs.map(s => `<td>${share(s.tr?.[k])}</td>`).join('')}${ctot ? `<td class="avg">${share((ct[k] || 0) / ctot * 100)}</td>` : ''}</tr>`).join('');
  // the hook: frames at 0-5 s, the share who did not swipe away and the curve at 3 and 5 s; ▲ = the best of the videos
  const atS = (s, sec) => { const r = s.x?.retention, du = +s.v.duration_s; return r?.length && du ? r.reduce((a, q) => Math.abs(q[0] * du - sec) < Math.abs(a[0] * du - sec) ? q : a)[1] : null; };
  const frames = (u, du) => [0, 1, 2, 3, 4, 5].filter(t => !(t >= du)).map(t => `<figure><img src="${esc(u.replace('/file?', '/thumb?'))}&amp;at=${t}" alt="" loading="lazy"><figcaption>${t} s</figcaption></figure>`).join('');
  const HK = [['Ficaram para ver', s => anHook(s.v)], ['Retenção em 3 s', s => atS(s, 3)], ['Retenção em 5 s', s => atS(s, 5)]].map(([l, f]) => {
    const xs = vs.map(f), ok = xs.filter(x => x != null);
    return { l, xs, best: ok.length > 1 && new Set(ok).size > 1 ? Math.max(...ok) : null };
  });
  const hook = vs.map((s, j) => `<li style="--c:${s.col}">${sw(s)}<div class="an-hf">${s.x?.file ? frames(s.x.file, +s.v.duration_s) : `<span class="an-note">${s.x == null ? I18N.t('Carregando…') : I18N.t('Sem o vídeo do episódio no app.')}</span>`}</div>
    <dl class="an-hn">${HK.map(h => { const x = h.xs[j]; return `<div><dt>${h.l}</dt>${x == null ? '<dd>–</dd>' : x === h.best
      ? `<dd class="best"><span class="sr">melhor: </span><span aria-hidden="true">▲ </span>${esc(anPct(x))}</dd>` : `<dd>${esc(anPct(x))}</dd>`}</div>`; }).join('')}</dl></li>`).join('');
  const key = ids.join('.'), { a, ui, run, writing, doc, list } = anOwn(st, key);
  const cjob = run ? `<p class="an-job" role="status"><span class="an-spin" aria-hidden="true"></span>Buscando os números dos vídeos…<span class="no-i18n">${esc(a.job.step || '')}</span></p>`
    : a?.job?.error ? `<p class="an-err" role="alert">Não pediu a análise: <span class="no-i18n">${esc(a.job.error)}</span></p>`
    : writing ? '<p class="an-job" role="status"><span class="an-spin" aria-hidden="true"></span>O Claude está analisando a comparação no chat ao lado. A análise aparece aqui quando ele gravar.</p>' : '';
  return `<div class="pg an an-full">
    <div class="an-head"><div><nav class="an-crumbs" aria-label="Onde você está"><button data-an-back>Analytics</button><span aria-hidden="true">›</span><span>Comparar</span></nav>
      <h2>Comparando ${vs.length} vídeos</h2><p class="an-sub">Cada vídeo tem um número e uma cor, nesta ordem, em todos os gráficos e tabelas.</p></div>
      <div class="acts"><button class="primary small" data-av="ask"${run || writing ? ' disabled' : ''} title="Busca os números dos vídeos e abre um chat novo: o Claude diz o que o melhor fez de diferente e o que repetir">Análise da comparação</button></div></div>
    ${job}${cjob}
    <ol class="an-cmp-vids">${vs.map(s => `<li style="--c:${s.col}">${sw(s)}${anVidRow(s.v)}</li>`).join('')}</ol>
    ${wait ? '<p class="none loading">Buscando os números dos vídeos…</p>' : ''}${errs.length ? `<p class="an-err" role="alert">Não buscou os números de: <span class="no-i18n">${errs.map(s => s.n).join(', ')}</span></p>` : ''}
    <section class="an-card"><h3>Números <span class="an-note"><span>▲ = melhor entre os ${vs.length}; "por 1.000 views" tira a vantagem de quem teve mais views (– abaixo de ${AN_CMP_MINV} views)</span>${ageOk ? '' : ' · <span>sem ▲ nos totais: os vídeos têm idades diferentes (compare Views nos 7 primeiros dias)</span>'}${lenOk ? '' : ' · <span>sem ▲ em % e duração assistida: as durações diferem (compare Retenção vs. vídeos do mesmo tamanho)</span>'}</span></h3>
      <div class="an-scroll"><table class="an-tbl an-ctbl"><thead>${head.replace(/<\/tr>$/, avgTh + '</tr>')}</thead><tbody>${body}</tbody></table></div></section>
    <section class="an-card"><h3>Gancho: os 5 primeiros segundos <span class="an-note">um quadro por segundo · Ficaram para ver = quem não passou para o próximo Short · ▲ = melhor entre os ${vs.length}</span></h3>
      <ol class="an-hook">${hook}</ol></section>
    <section class="an-card"><h3>Retenção do público <span class="an-note">no mesmo segundo de cada vídeo: o mais curto termina antes · passe o mouse para ver os ${vs.length}${vs.some(s => s.x?.file) ? '; clique leva os vídeos para aquele segundo' : ''}</span></h3>
      ${vs.some(s => s.x?.file) ? `<ol class="an-cplay">${vs.map(s => `<li style="--c:${s.col}">${sw(s)}${s.x?.file ? anPv('an-cret', s.x.file, s.v.title) : `<span class="an-note">${I18N.t('sem vídeo')}</span>`}</li>`).join('')}</ol>` : ''}
      ${anMulti('an-cret', ret, { xmax: Math.ceil(rmax), xf: v => anSecs(v), yf: v => Math.round(v) + '%', label: I18N.t('Retenção'), W: anW(), tol: 1, secs: true })}</section>
    <div class="an-cols">
      <section class="an-card an-wide"><h3>Views acumuladas desde a publicação <span class="an-note">dia 0 = antes de sair; dia 1 = o dia em que saiu</span></h3>
        ${anMulti('an-ccum', cum, { xmax: dmax, xf: v => `${I18N.t('dia')} ${Math.round(v)}`, yf: (v, ax) => ax ? anNum(v) : fmtN(Math.round(v)), label: I18N.t('Views acumuladas'), tol: 0.5 })}</section>
      <section class="an-card"><h3>De onde vêm as views <span class="an-note">% das views de cada vídeo</span></h3>
        ${top.length ? `<div class="an-scroll"><table class="an-tbl an-ctbl"><thead>${ctot ? head.replace(/<\/tr>$/, `<th class="avg">${I18N.t('Canal')}</th></tr>`) : head}</thead><tbody>${trBody}</tbody></table></div>` : '<p class="none">Sem dados.</p>'}</section>
    </div>
    <section class="an-card an-vrep"><h3>Análise do Claude</h3>
    ${list ? `<div class="an-rep"><nav aria-label="Análises"><ul class="an-list">${list}</ul></nav>
      <div>${doc ? `<div class="an-doc-bar">${moreMenu('a-' + ch + st.ep, mItem(`data-keep data-an-del="${esc(ui.old || '')}"`, 'Excluir análise', 'danger'))}</div>${anCDoc(doc, vs, sw)}` : doc === null ? '<p class="none loading">Carregando…</p>' : '<p class="none">Não abriu esta análise.</p>'}</div></div>`
      : '<p class="none">Ainda sem análise desta comparação. Clique em Análise da comparação: o Claude diz o que o melhor fez de diferente e o que repetir.</p>'}</section>
    <p class="nf-help">Pergunte no chat ao lado: é a conversa só desta comparação, e o Claude sabe quais são os vídeos 1 a ${vs.length}.</p>
  </div>`;
}

// a comparison's analysis (CMP_SCHEMA in app.py) as cards
function anCDoc(doc, vs, sw) {
  if (typeof doc !== 'object') return anVDoc(doc);
  const ls = xs => (Array.isArray(xs) ? xs : []).filter(Boolean), nx = ls(doc.next).filter(x => x.do), w = vs.find(s => s.n === +doc.best);
  const box = (tone, label, xs) => xs.length ? `<section class="an-c ${tone}"><span class="an-badge"><i aria-hidden="true"></i>${label}</span>${anList(xs, 'an-why no-i18n')}</section>` : '';
  return `<article class="an-doc">
    <header class="an-doc-h"><h3 class="no-i18n">${md(doc.headline || '')}</h3>${doc.summary ? `<p class="no-i18n">${md(doc.summary)}</p>` : ''}
      ${w ? `<p class="an-win">${sw(w)}<span>Foi melhor: <span class="no-i18n">${esc(w.v.title)}</span></span></p>` : ''}</header>
    <div class="an-grid">${box('info', 'O que o melhor fez de diferente', ls(doc.why))}${box('good', 'Repetir', ls(doc.repeat))}${box('bad', 'Evitar', ls(doc.avoid))}</div>
    ${nx.length ? `<section class="an-c next an-nextbox"><span class="an-badge"><i aria-hidden="true"></i>Próximo vídeo</span><ol class="an-steps no-i18n">${nx.map(x => `<li><strong>${md(x.do)}</strong>${x.why ? `<span>${md(x.why)}</span>` : ''}</li>`).join('')}</ol></section>` : ''}
  </article>`;
}
// one video's analysis (VID_SCHEMA in app.py) as cards
const AN_YN = { yes: ['✓', 'sim', 'good'], no: ['✕', 'não', 'bad'], partly: ['~', 'em parte', ''], unclear: ['?', 'incerto', ''] };
const anFollow = xs => `<ul class="an-fu">${xs.map(x => {
  const d = AN_YN[x.done] || AN_YN.unclear, w = AN_YN[x.worked] || AN_YN.unclear;
  return `<li><strong class="no-i18n">${md(String(x.do))}</strong><span class="an-fu-t"><span class="${d[2]}"><span>Feito</span> <b aria-hidden="true">${d[0]}</b> <span>${d[1]}</span></span>
    <span class="${w[2]}"><span>Funcionou</span> <b aria-hidden="true">${w[0]}</b> <span>${w[1]}</span></span></span>${x.why ? `<small class="no-i18n">${md(String(x.why))}</small>` : ''}</li>`;
}).join('')}</ul>`;
function anVDoc(doc) {
  if (typeof doc !== 'object') return `<article class="an-card an-doc"><div class="study-doc no-i18n">${mdDoc(String(doc))}</div></article>`;
  const ls = xs => (Array.isArray(xs) ? xs : []).filter(Boolean), fu = ls(doc.followup).filter(x => x.do), nx = ls(doc.next).filter(x => x.do), mo = ls(doc.moments);
  const box = (tone, label, body) => `<section class="an-c ${tone}"><span class="an-badge"><i aria-hidden="true"></i>${label}</span>${body}</section>`;
  return `<article class="an-doc">
    <header class="an-doc-h"><h3 class="no-i18n">${md(doc.headline || '')}</h3>${doc.summary ? `<p class="no-i18n">${md(doc.summary)}</p>` : ''}</header>
    <div class="an-grid">
      ${ls(doc.worked).length ? box('good', 'O que segurou', anList(ls(doc.worked), 'an-why no-i18n')) : ''}
      ${ls(doc.hurt).length ? box('bad', 'O que fez sair', anList(ls(doc.hurt), 'an-why no-i18n')) : ''}
      ${mo.length ? box('info', 'Momentos na curva', `<ol class="an-mo no-i18n">${mo.map((m, j) => `<li><b>${j + 1}</b><time>${anSecs(+m.at)}</time><span>${md(String(m.what || ''))}</span></li>`).join('')}</ol>`) : ''}
      ${fu.length ? box('info', 'Funcionou?', anFollow(fu)) : ''}
    </div>
    ${nx.length ? `<section class="an-c next an-nextbox"><span class="an-badge"><i aria-hidden="true"></i>Próximo vídeo</span><ol class="an-steps no-i18n">${nx.map(x => `<li><strong>${md(x.do)}</strong>${x.why ? `<span>${md(x.why)}</span>` : ''}</li>`).join('')}</ol></section>` : ''}
  </article>`;
}

// ---------- Análises: the list of Claude's reports and the one picked, drawn as cards ----------
const anStamp = n => `${n.slice(0, 10)} ${n.slice(11, 13)}:${n.slice(13, 15)}`;
const anItem = (n, at, h, now, picked) => `<li><button data-an-pick="${esc(n)}" aria-current="${n === picked}"><small>${now ? '<b>Atual</b> · ' : ''}<time class="no-i18n">${esc(at)}</time></small>
    ${h.title ? `<strong class="no-i18n">${esc(h.title)}</strong>` : '<strong>Análise</strong>'}${h.summary ? `<span class="no-i18n">${esc(h.summary)}</span>` : ''}</button></li>`;
const anHeadOf = doc => typeof doc === 'object' ? { title: doc.headline || '', summary: doc.summary || '' } : anHeadJs(doc);
const AN_KIND = [['kpi', ''], ['good', '✓'], ['bad', '✕'], ['next', '→'], ['eng', '⚙']];
// ANALISE.md in the format analysis_msg asks for: # title, > summary, then 5 sections in a fixed order. Anything else: plain text.
function anDoc(text) {
  const head = { title: '', sum: '' }, secs = [];
  for (const l of String(text).split('\n')) {
    let m;
    if (!secs.length && !head.title && (m = l.match(/^#\s+(.*)/))) head.title = m[1];
    else if (!secs.length && (m = l.match(/^>\s?(.*)/))) head.sum += (head.sum ? ' ' : '') + m[1];
    else if ((m = l.match(/^##\s+(.*)/))) secs.push({ h: m[1], body: [] });
    else if (secs.length) secs.at(-1).body.push(l);
  }
  if (secs.length !== 5 || !head.title) return `<article class="an-card an-doc"><div class="study-doc no-i18n">${mdDoc(text)}</div></article>`;
  const card = (s, [k, icon]) => {
    if (k === 'kpi') {
      const items = s.body.map(l => l.match(/^\s*[-*]\s+\*\*(.+?):?\*\*:?\s*(.*)/)).filter(Boolean);
      if (items.length) return `<section class="an-kpis" aria-label="${esc(s.h)}">${items.map(([, l, v]) => `<div class="an-kpi"><span>${md(l)}</span><strong>${md(v)}</strong></div>`).join('')}</section>`;
    }
    return `<section class="an-card an-sec an-${k}"><h3><span class="an-ic" aria-hidden="true">${icon}</span>${md(s.h)}</h3><div class="study-doc">${mdDoc(s.body.join('\n'))}</div></section>`;
  };
  return `<article class="an-doc no-i18n"><header class="an-doc-h"><h3>${md(head.title)}</h3>${head.sum ? `<p>${md(head.sum)}</p>` : ''}</header>
    ${card(secs[0], AN_KIND[0])}<div class="an-pair">${card(secs[1], AN_KIND[1])}${card(secs[2], AN_KIND[2])}</div>${card(secs[3], AN_KIND[3])}${card(secs[4], AN_KIND[4])}</article>`;
}
function anReports(st, d, u, acts, job) {
  const ch = st.ch.id, hist = d.history || [], old = u.old && AN_OLD[`${ch}:${u.old}`];
  if (u.old && old === undefined) {
    AN_OLD[`${ch}:${u.old}`] = null;
    fetch(`/api/yt/analysis?ch=${ch}&n=${encodeURIComponent(u.old)}`).then(r => r.json()).then(j => { AN_OLD[`${ch}:${u.old}`] = j.text || ''; renderPage(true); });
  }
  const doc = u.old ? old : d.analysis, writing = st.status === 'running';
  const cur = d.analysis ? anHeadOf(d.analysis) : null;
  const list = (cur ? anItem('', d.analysis_at || '', cur, true, u.old) : '') + hist.map(h => anItem(h.n, anStamp(h.n), h, false, u.old)).join('');
  return `<div class="pg an an-full">
    <div class="an-head"><div><p class="eyebrow">Análises do Claude</p><h2 class="no-i18n">${esc(st.ch.name)}</h2>
      <p class="an-sub">O Claude lê os números do YouTube e os roteiros dos episódios e diz o que manter e o que mudar.</p></div>${acts}</div>
    ${job}${writing ? '<p class="an-job" role="status"><span class="an-spin" aria-hidden="true"></span>O Claude está trabalhando no chat ao lado. A análise aparece aqui quando ele gravar.</p>' : ''}
    ${list ? `<div class="an-rep"><nav aria-label="Análises"><ul class="an-list">${list}</ul></nav>
      <div>${doc ? `<div class="an-doc-bar">${moreMenu('a-' + ch + st.ep, mItem(`data-keep data-an-del="${esc(u.old || '')}"`, 'Excluir análise', 'danger'))}</div>` : ''}${doc ? (typeof doc === 'object' ? anCards(doc, d.report, u) : anDoc(doc)) : doc === null ? '<p class="none loading">Carregando…</p>' : '<p class="none">Não abriu esta análise.</p>'}<p class="nf-help">Faça outras perguntas no chat ao lado: é a conversa da análise geral do canal. Cada Nova análise começa um chat novo.</p></div></div>`
      : `<div class="ov-empty"><p>Ainda sem análise. Clique em Nova análise: o Claude lê os números, compara com os roteiros dos episódios e grava as conclusões aqui.</p></div>`}
  </div>`;
}
// ---------- the analysis as cards: Claude picks the videos and says why; the picture, curve and numbers come from the report ----------
const AN_CARD = {
  best_retention: ['Melhor retenção', 'good', 'Por que funcionou'], worst_retention: ['Pior retenção', 'bad', 'Por que caiu'],
  most_views: ['Mais views', 'info', 'Por que foi longe'], best_subs: ['Mais inscritos por view', 'info', 'Por que converteu'],
  hook: ['Gancho: melhor e pior', 'info', 'Por quê'], pattern: ['Padrão', 'info', 'Evidência'], followup: ['Funcionou?', 'info', 'Por quê'],
};
const AN_RET = ['0.05', '0.1', '0.25', '0.5', '0.75', '1.0'];
const anPct = x => x == null ? '–' : Math.round(x * 100) + '%';
// "ficaram para ver": engaged views / views. YouTube Studio's "Stayed to watch" is not in the API; this is the closest it gives
// (the old 5 % retention point read 120%+ because rewatches count)
function anHook(v) { const n = v.a_views ?? v.views; return n && v.engaged != null ? Math.min(1, v.engaged / n) : null; }  // engaged is Analytics (2 days late): over Analytics' views
const AN_HOOK_TIP = 'Views engajadas ÷ views: quantos ficaram em vez de passar o vídeo. É o mais perto do "Stayed to watch" do Studio que a API dá.';
const anList = (xs, cls) => (xs || []).length ? `<ul class="${cls}">${xs.map(x => `<li>${md(String(x))}</li>`).join('')}</ul>` : '';
// the biggest fall between two retention points: [from, to] as fractions of the video
function anDrop(v) {
  const r = v.retention; if (!r) return null;
  let best = null;
  for (let i = 1; i < AN_RET.length; i++) { const d = r[AN_RET[i - 1]] - r[AN_RET[i]]; if (r[AN_RET[i]] != null && (!best || d > best.d)) best = { d, a: +AN_RET[i - 1], b: +AN_RET[i] }; }
  return best;
}
// a small retention curve from the 6 saved points; the worst card marks where most people leave
function anSpark(v, drop) {
  const r = v.retention; if (!r) return '';
  const pts = AN_RET.filter(k => r[k] != null).map(k => [+k, r[k]]), W = 280, H = 70, P = 6, max = Math.max(1.2, ...pts.map(p => p[1]));
  const x = f => P + f * (W - 2 * P), y = w => P + (1 - w / max) * (H - 2 * P), line = pts.map(([f, w], i) => `${i ? 'L' : 'M'}${x(f).toFixed(1)},${y(w).toFixed(1)}`).join('');
  const dur = v.duration_s, at = f => dur ? anSecs(f * dur) : Math.round(f * 100) + '%';
  const mark = drop ? `<line class="dr" x1="${x(drop.a)}" x2="${x(drop.b)}" y1="${y(r[String(drop.a)])}" y2="${y(r[drop.b === 1 ? '1.0' : String(drop.b)])}"/>` : '';
  return `<figure class="an-spark"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(I18N.t('Retenção'))}: ${pts.map(([f, w]) => `${at(f)} ${anPct(w)}`).join(', ')}">
    <line class="g" x1="${P}" x2="${W - P}" y1="${y(1)}" y2="${y(1)}"/><path class="a" d="${line}L${x(pts.at(-1)[0])},${H - P}L${x(pts[0][0])},${H - P}Z"/><path class="l" d="${line}"/>${mark}
    ${pts.map(([f, w]) => `<circle class="${drop && f === drop.b ? 'dd' : 'd'}" cx="${x(f)}" cy="${y(w)}" r="${drop && f === drop.b ? 4 : 2.5}"><title>${at(f)} · ${anPct(w)}</title></circle>`).join('')}</svg>
    <figcaption>${drop ? `<span class="an-dropnote">Maior queda: <span class="no-i18n">${at(drop.a)}–${at(drop.b)} (−${Math.round(drop.d * 100)} pts)</span></span>` : `<span>Retenção do início ao fim</span>`}</figcaption></figure>`;
}
const anVidRow = v => `<button class="an-cv" data-an-open="${esc(v.id)}"><i class="an-th big"><img src="https://i.ytimg.com/vi/${esc(v.id)}/mqdefault.jpg" alt="" loading="lazy"></i>
  <span><strong class="no-i18n">${esc(v.title)}</strong><small><span class="no-i18n">${esc(v.published)}</span> · ${anSecs(v.duration_s)}</small></span></button>`;
const anStat = (l, x) => `<div><dt>${l}</dt><dd>${x}</dd></div>`;
const AN_AVG_TIP = 'comparado com a mediana do canal: totais só com vídeos de 28+ dias (e nada para um vídeo mais novo); % e duração assistida só com vídeos de duração parecida';
function anStats(v, kind, avg = {}) {
  avg = anFor(avg, v);
  const per = anPer(v), hook = anHook(v);
  const pct = ['% assistido', v.avg_pct != null ? v.avg_pct + '%' : '–', v.avg_pct, avg.avg_pct], hk = ['Ficaram para ver', anPct(hook), hook, avg.hook], vw = ['Views', anNum(v.views), v.views, avg.views];
  const s = {
    most_views: [vw, ['Views engajadas', v.engaged != null ? anNum(v.engaged) : '–', v.engaged, avg.engaged], ['Compartilhamentos', fmtN(v.shares || 0), v.shares, avg.shares]],
    best_subs: [['Inscritos ganhos', fmtN(v.subs || 0), v.subs, avg.subs], ['Por 1.000 views', per == null ? '–' : per.toFixed(1), per, avg.per], vw],
  }[kind] || [pct, hk, vw];
  const tip = I18N.t(AN_AVG_TIP);
  return `<dl class="an-cstats">${s.map(([l, x, n, a]) => anStat(l, esc(x) + anDelta(n, a, { tip }))).join('')}</dl>`;
}
function anCard(c, by, avg) {
  const [label, tone, whyH] = AN_CARD[c.kind] || [c.title || 'Card', 'info', 'Por quê'], v = by[c.video], vs = by[c.vs];
  let body = '';
  if (c.kind === 'hook' && v && vs) body = `<div class="an-hk">${[v, vs].map((x, i) => `<div>${anVidRow(x)}<p class="an-big ${i ? 'bad' : 'good'}"><small>${i ? 'pior gancho' : 'melhor gancho'}</small><span><b aria-hidden="true">${i ? '▼' : '▲'}</b> ${anPct(anHook(x))}</span></p></div>`).join('')}</div>`;
  else if (c.kind === 'followup') body = (v ? anVidRow(v) : '') + anFollow((c.items || []).filter(x => x?.do));
  else if (v) body = anVidRow(v) + anStats(v, c.kind, avg) + (['best_retention', 'worst_retention'].includes(c.kind) ? anSpark(v, c.kind === 'worst_retention' && anDrop(v)) : '');
  const title = c.kind === 'pattern' && c.title ? `<h4 class="no-i18n">${md(c.title)}</h4>` : '';
  return `<article class="an-c ${tone}"><span class="an-badge"><i aria-hidden="true"></i>${label}</span>${title}${body}
    ${(c.why || []).length ? `<h5>${whyH}</h5>${anList(c.why, 'an-why no-i18n')}` : ''}
    ${(c.fix || []).length ? `<div class="an-fixbox"><h5 class="fix">Como melhorar</h5>${anList(c.fix, 'an-fix no-i18n')}</div>` : ''}</article>`;
}
// the 3 best and 3 worst by retention against YouTube videos of the same length (% viewed favours short videos), 100+ views
function anRank(vids) {
  const ok = vids.filter(v => anOk(v) && v.rel != null).sort((a, b) => b.rel - a.rel);
  if (ok.length < 2) return vids.some(v => anOk(v) && v.avg_pct != null) ? '<p class="an-note">Ranking por retenção: clique em Atualizar números.</p>' : '';
  const k = Math.min(3, Math.floor(ok.length / 2)), max = 100;
  const row = v => `<li><button data-an-open="${esc(v.id)}"><i class="an-th"><img src="https://i.ytimg.com/vi/${esc(v.id)}/mqdefault.jpg" alt="" loading="lazy"></i>
    <span class="t no-i18n">${esc(v.title)}</span><span class="b"><i style="width:${Math.min(100, v.rel / max * 100).toFixed(1)}%"></i></span><span class="v">${v.rel}</span></button></li>`;
  return `<section class="an-sec2 an-rank"><h4 class="an-sh">Ranking por retenção <span class="an-note">contra vídeos do YouTube do mesmo tamanho: 0 a 100, 50 = típico</span></h4><div class="an-vs">
    <div><h5>Melhores</h5><ol class="an-rk">${ok.slice(0, k).map(row).join('')}</ol></div>
    <div><h5 class="fix">Piores</h5><ol class="an-rk">${ok.slice(-k).reverse().map(row).join('')}</ol></div></div></section>`;
}
function anCards(doc, rep, u) {
  const vids = rep?.videos || [], by = Object.fromEntries(vids.map(v => [v.id, v])), dl = rep?.daily || [], avg = anChAvg(vids);
  const a = dl.slice(-28), b = dl.slice(-56, -28), pb = f => b.length === a.length ? f(b) : null;
  const kpi = dl.length ? `<div class="an-tiles">${anTile('Views (28 dias)', anSum(a, 'views'), pb(r => anSum(r, 'views')))}
    ${anTile('% médio assistido', anAvg(a, 'averageViewPercentage'), pb(r => anAvg(r, 'averageViewPercentage')), { fmt: x => Math.round(x) + '%' })}
    ${anTile('Inscritos líquidos', anNet(a), pb(anNet))}</div>` : '';
  const next = (doc.next || []).filter(x => x?.do), eng = (doc.engine || []).filter(x => x?.do);
  return `<article class="an-doc">
    <div class="an-top"><header class="an-doc-h"><h3 class="no-i18n">${md(doc.headline || '')}</h3>${doc.summary ? `<p class="no-i18n">${md(doc.summary)}</p>` : ''}</header>
    ${kpi}</div>
    <div class="an-grid">${(doc.cards || []).filter(c => c && AN_CARD[c.kind] || c?.title).map(c => anCard(c, by, avg)).join('')}</div>
    ${avg.n ? '<p class="an-note">▲▼ nos cards: comparado com a mediana do canal (vídeos com 100+ views; totais só com vídeos de 28+ dias; % assistido só com vídeos de duração parecida)</p>' : ''}
    <div class="an-foot">${anRank(vids)}
    ${next.length ? `<section class="an-c next an-nextbox"><span class="an-badge"><i aria-hidden="true"></i>Próximo vídeo</span><ol class="an-steps no-i18n">${next.map(x => `<li><strong>${md(x.do)}</strong>${x.why ? `<span>${md(x.why)}</span>` : ''}</li>`).join('')}</ol></section>` : ''}</div>
    ${anSkipped(vids)}
    ${eng.length ? `<section class="an-sec2 an-eng"><h4 class="an-sh">Skill e engine · precisam do seu OK</h4>${anList(eng.map(x => `**${x.do}**${x.why ? ' — ' + x.why : ''}`), 'an-why no-i18n')}</section>` : ''}
  </article>`;
}
const anHeadJs = t => ({ title: (t.match(/^#\s+(.*)/m) || [])[1] || '', summary: (t.match(/^>\s?(.*)/m) || [])[1] || '' });

// ---------- clicks ----------
$('#page').addEventListener('click', e => {
  const st = cs();
  if (!st || !anEp(st.ep)) return;
  const ch = st.ch.id, vid = st.ep.startsWith('_an_') ? st.ep.slice(4) : st.ep.startsWith('_cmp_') ? st.ep.slice(5) : null, u = anUi(ch), uo = vid ? anUi(`${ch}:${vid}`) : u, t = e.target, b = sel => t.closest(sel);
  const ok = vid ? `${ch}:${vid}` : ch;  // AN_OLD prefix
  let x;
  if ((x = b('[data-an]'))) {
    if (x.dataset.an === 'connect') return setupDlg(st.ch);
    return anFetch(ch, x.dataset.an === 'ask');
  }
  if ((x = b('[data-an-days]'))) u.days = +x.dataset.anDays;
  else if ((x = b('[data-an-metric]'))) {
    const k = x.dataset.anMetric;
    if (!u.over) u.metric = k;
    else if (!u.over.includes(k)) u.over = [...u.over, k].slice(-AN_CMP_MAX);
    else if (u.over.length > 1) u.over = u.over.filter(y => y !== k);
  }
  else if (b('[data-an-over]')) {  // on: the picked metric plus views, revenue and subs; off: back to the first one
    if (u.over) { u.metric = u.over[0] || u.metric; u.over = null; }
    else u.over = [...new Set([u.metric, 'views', 'revenue', 'subs'])];
  }
  else if ((x = b('[data-an-sort]'))) { const k = x.dataset.anSort; u.sort = [k, u.sort[0] === k ? -u.sort[1] : k === 'title' ? 1 : -1]; }
  else if ((x = b('[data-an-sel]'))) { const id = x.dataset.anSel; u.sel = x.checked ? [...u.sel.filter(y => y !== id), id].slice(0, AN_CMP_MAX) : u.sel.filter(y => y !== id); }
  else if (b('[data-an-cmp]')) return u.sel.length > 1 && anTab(ch, anCmpKey(ch).split(':')[1]);
  else if (b('[data-an-clear]')) u.sel = [];
  else if ((x = b('[data-an-v]'))) return anOpenV(ch, x.dataset.anV);
  else if ((x = b('[data-an-prev]'))) return anTab(ch, `_cmp_${vid}.${x.dataset.anPrev}`);
  else if (b('[data-an-back]')) return anTab(ch, '_numbers');
  else if (b('[data-av]')) return anAskV(ch, vid);
  else if ((x = b('[data-an-pick]'))) uo.old = x.dataset.anPick;
  else if ((x = b('[data-an-del]'))) {  // two clicks: the first arms the button for 3 s (webview confirm() dialogs are unreliable)
    if (!x.dataset.armed) { x.dataset.armed = 1; x.textContent = I18N.t('Confirmar: excluir'); setTimeout(() => { if (!x.isConnected) return; delete x.dataset.armed; x.textContent = I18N.t('Excluir análise'); }, 3000); return; }
    const n = x.dataset.anDel;
    return post('/api/yt/analysis_delete', { ch, n, v: vid }).then(r => r.ok ? r.json() : Promise.reject()).then(async () => {
      delete AN_OLD[`${ok}:${n}`]; uo.old = ''; await (vid ? avLoad(ch, vid) : anLoad(ch)); renderPage(true);
    }, () => tell(I18N.t('Não consegui apagar a análise.')));
  }
  else if ((x = b('[data-an-open]'))) return anOpenV(ch, x.dataset.anOpen);
  else if ((x = b('[data-an-ep]'))) { const [c, s] = x.dataset.anEp.split(':'); return openEpisode(s, c); }
  else return;
  renderPage(true);
});
let anWidth = 0, anRT;
new ResizeObserver(([e]) => {
  const w = Math.round(e.contentRect.width);
  if (Math.abs(w - anWidth) < 24) return;
  anWidth = w; clearTimeout(anRT);
  anRT = setTimeout(() => { if (anEp(cs()?.ep) && tab === 'studio') renderPage(true); }, 150);
}).observe($('#page'));
$('#page').addEventListener('keydown', e => { if (e.key === 'Enter' && e.target.matches?.('tr[data-an-v]')) e.target.click(); });
// a video with no public picture gets YouTube's 120 px grey placeholder: leave the square empty instead
$('#page').addEventListener('load', e => { if (e.target.matches?.('.an-th img') && e.target.naturalWidth === 120) e.target.style.visibility = 'hidden'; }, true);

// ---------- the episode overview: its video's analysis and the checklist from the channel analysis ----------
window.anEpPaint = async st => {
  if (!st?.ep || anEp(st.ep) || st.ep === '_style') return;
  const k = `${st.ch.id}:${st.ep}`, draw = () => { const el = $('#ov-an'); if (el && cs() === st) anEpDraw(el, st, EPAN[k]); };
  draw();
  const j = await fetch(`/api/an/episode?ch=${st.ch.id}&slug=${encodeURIComponent(st.ep)}`).then(r => r.ok ? r.json() : null).catch(() => null);
  if (!j) return;
  if (j.vid) j.an = await fetch(`/api/an/video?ch=${st.ch.id}&v=${j.vid}`).then(r => r.json()).catch(() => null);
  EPAN[k] = j; draw();
};
function anEpDraw(el, st, d) {
  const items = d?.todo?.items || [];
  if (!d || (!d.vid && !items.length)) { el.hidden = true; return; }
  const doc = d.an?.analysis, h = doc ? anHeadOf(doc) : null, run = d.an?.job?.running || S[`${st.ch.id}:_an_${d.vid}`]?.status === 'running';
  el.hidden = false;
  el.innerHTML = `${d.vid ? `<h3>Análise do vídeo</h3>
    ${h ? `<p class="ov-an-h no-i18n"><strong>${esc(h.title)}</strong>${h.summary ? `<span>${esc(h.summary)}</span>` : ''}</p>`
      : `<p class="none">${run ? 'O Claude está analisando…' : 'Ainda sem análise. A primeira roda sozinha 48 h depois de publicar.'}</p>`}
    <div class="acts"><button class="ghost small" data-oa="open">${h ? 'Abrir análise completa' : 'Abrir números do vídeo'}</button><button class="ghost small" data-oa="ask"${run ? ' disabled' : ''}>Nova análise</button></div>` : ''}
    ${items.length ? `<h3>O que a análise do canal pediu</h3><p class="ov-todo-help">Marque o que este episódio segue; a próxima análise confere se funcionou.</p>
    <ul class="ov-todo">${items.map((x, i) => `<li><label><input type="checkbox" data-oa-todo="${i}"${x.done ? ' checked' : ''}><strong class="no-i18n">${esc(x.do)}</strong></label>
      ${x.why ? `<details><summary>Ver dados</summary><small class="no-i18n">${esc(x.why)}</small></details>` : ''}</li>`).join('')}</ul>` : ''}`;
}
$('#page').addEventListener('change', e => {
  const i = e.target.dataset?.oaTodo, st = cs();
  if (i == null || !st) return;
  const d = EPAN[`${st.ch.id}:${st.ep}`];
  if (!d?.todo) return;
  d.todo.items[+i].done = e.target.checked; d.saved = true;
  post('/api/an/todo', { ch: st.ch.id, slug: st.ep, from: d.todo.from, items: d.todo.items });
});
$('#page').addEventListener('click', e => {
  const x = e.target.closest('[data-oa]'), st = cs();
  if (!x || !st) return;
  const d = EPAN[`${st.ch.id}:${st.ep}`];
  if (!d?.vid) return;
  if (x.dataset.oa === 'ask') anAskV(st.ch.id, d.vid);
  anOpenV(st.ch.id, d.vid);
});

// ---------- Canais: every connected channel side by side ----------
window.ovAllPaint = async () => {
  const el = $('#ovall');
  if (!el.innerHTML) el.innerHTML = '<p class="none loading">Carregando canais…</p>';
  const j = await fetch('/api/yt/overview').then(r => r.json()).catch(() => null);
  if (!j || cur !== 'overview') return;
  const rv = j.filter(o => o.channel.revenue_28 != null), tot = rv.reduce((n, o) => n + o.channel.revenue_28, 0);
  // every channel added up, same 28 days against the 28 before (only when every channel has both)
  const w = (o, old) => (o.daily || []).slice(old ? -56 : -28, old ? -28 : undefined);
  const sum = f => j.reduce((n, o) => n + f(w(o)), 0), sumB = f => j.every(o => (o.daily || []).length >= 56) ? j.reduce((n, o) => n + f(w(o, 1)), 0) : null;
  const rp = rv.every(o => o.channel.revenue_prev_28 != null) ? rv.reduce((n, o) => n + o.channel.revenue_prev_28, 0) : null;
  el.innerHTML = j.length ? `${j.length > 1 ? `<header class="ovall-head"><div><h2>Todos os canais</h2><p>últimos 28 dias</p></div><div class="an-tiles ovall-tot">${anTile('Views', sum(r => anSum(r, 'views')), sumB(r => anSum(r, 'views')))}
      ${anTile('Inscritos líquidos', sum(anNet), sumB(anNet))}${rv.length ? anTile('Receita estimada', tot, rp, { fmt: anUsd }) : ''}</div></header>` : ''}
    <p class="ovall-help" title="Dos números salvos de cada canal (Analytics › Atualizar números). ▲▼: últimos 28 dias contra os 28 anteriores. Receita: reconecte o YouTube do canal uma vez para o app poder ler.">Números somados de todos os canais conectados ao YouTube.</p><div class="ovall-grid">${j.map(ovCard).join('')}</div>`
    : '<div class="ov-empty"><h2>Canais</h2><p>Nenhum canal com números ainda. Conecte o YouTube de um canal e clique em Atualizar números na aba Analytics.</p>' + openChannel() + '</div>';
};
function ovCard(o) {
  const dl = o.daily || [], a = dl.slice(-28), b = dl.slice(-56, -28), pb = f => b.length && b.length === a.length ? f(b) : null;
  const best = o.videos.filter(v => anOk(v) && v.rel != null).slice(0, 10).sort((x, y) => y.rel - x.rel)[0];
  const pts = a.map(r => ({ x: anDay(r.day), y: r.views || 0 }));
  return `<article class="an-card ovall-c" data-ch="${esc(o.ch)}">
    <header class="ovall-h"><div><h3 class="no-i18n">${esc(o.names.join(' · '))}</h3>
      <p class="an-note"><span class="no-i18n">${esc(o.channel.title)}</span> · <strong class="no-i18n">${fmtN(o.channel.subscribers)}</strong> <span>inscritos</span> · <span>atualizado</span> <span class="no-i18n">${esc(anWhen(o.at))}</span></p></div>
      <div class="acts"><button class="ghost small" data-ov-go="an">Analytics</button><button class="ghost small" data-ov-go="rep">Análises</button></div></header>
    <div class="an-tiles">${anTile('Views (28 dias)', anSum(a, 'views'), pb(r => anSum(r, 'views')))}
      ${anTile('% médio assistido', anAvg(a, 'averageViewPercentage'), pb(r => anAvg(r, 'averageViewPercentage')), { fmt: x => Math.round(x) + '%' })}
      ${anTile('Inscritos líquidos', anNet(a), pb(anNet))}
      ${o.channel.revenue_28 != null ? anTile('Receita (28 dias)', o.channel.revenue_28, o.channel.revenue_prev_28, { fmt: anUsd }) : ''}</div>
    ${o.money ? `<p class="ovall-money"><span>Receita: o login do YouTube deste canal é de antes da permissão de receita.</span> <button class="link" data-ov-go="yt">Reconectar YouTube</button> <span>e depois Atualizar números.</span></p>` : ''}
    <section><h4 class="an-sh">Views por dia</h4>${anLine('ov-' + o.ch, pts, (y, ax) => ax ? anNum(y) : fmtN(Math.round(y)), 'Views por dia', 560, 150)}</section>
    ${best ? `<section class="ovall-best"><h4 class="an-sh" title="${esc(I18N.t('retenção contra vídeos do YouTube do mesmo tamanho: 0 a 100, 50 = típico'))}">${I18N.t('Melhor retenção dos 10 últimos')}</h4>${anVidRow(best)}<span class="ovall-pct">${best.rel}/100</span></section>` : ''}
    ${o.analysis ? `<section><h4 class="an-sh">Última análise</h4><p class="ovall-an no-i18n">${esc(o.analysis.title)}</p></section>` : ''}
  </article>`;
}
$('#overview').addEventListener('click', e => {
  const x = e.target.closest('[data-ov-go], [data-an-open]');
  if (!x) return;
  const ch = x.closest('[data-ch]').dataset.ch;
  if (x.dataset.anOpen) return anOpenV(ch, x.dataset.anOpen);
  if (x.dataset.ovGo === 'yt') return setupDlg(DATA.channels.find(c => c.id === ch));
  anTab(ch, x.dataset.ovGo === 'rep' ? '_analytics' : '_numbers');
});
