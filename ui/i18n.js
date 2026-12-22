// UI language. The app is written in Portuguese; for "en" and "es" this swaps the text on screen (text nodes and
// title/aria-label/placeholder/alt) through the dictionaries in lang/*.js, as the app renders it. "{}" in a key
// matches any value and the value is translated too. Chat messages, scripts and inputs are never touched.
(() => {
  let lang = '';
  try {
    const x = new XMLHttpRequest(); x.open('GET', '/api/prefs', false); x.send();  // sync: the first paint is already translated
    lang = JSON.parse(x.responseText).lang || '';
  } catch {}
  const nav = navigator.language || '';
  lang = lang || (/^pt/i.test(nav) ? 'pt' : /^es/i.test(nav) ? 'es' : 'en');
  const locale = { pt: 'pt-BR', en: 'en-US', es: 'es' }[lang] || 'pt-BR';
  window.I18N = { lang, locale, t: s => s };
  document.documentElement.lang = locale;
  const D = (window.I18N_DICT || {})[lang];
  if (!D) return;

  const exact = new Map(), pats = [];
  const reEsc = s => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  for (const [k, v] of Object.entries(D)) {
    if (!k.includes('{}')) { exact.set(k, v); continue; }
    const parts = k.split('{}');
    pats.push({ re: new RegExp('^' + parts.map(reEsc).join('(.*?)') + '$', 's'), v, lit: parts.reduce((a, b) => b.length > a.length ? b : a), len: parts.join('').length,
                loose: parts.every(x => x.trim().length <= 3) });  // "{} de {}": its " de " alone does not prove a match
  }
  pats.sort((a, b) => b.len - a.len);  // the most specific pattern wins: a short one never half-translates a longer sentence that has its own
  const one = (t, deep) => {  // whole-string match: exact, then a "{}" pattern
    let out = exact.get(t);
    if (out === undefined && /[:.]$/.test(t) && exact.has(t.slice(0, -1))) out = exact.get(t.slice(0, -1)) + t.slice(-1);  // "Análise.", "Roteiro:"
    if (out === undefined && deep < 2) for (const p of pats) {
      if (!t.includes(p.lit)) continue;
      const m = t.match(p.re);
      if (!m) continue;
      const g = m.slice(1).map(x => [x, tr(x, deep + 1)?.trim()]);
      // a loose pattern takes only numbers or translated parts, so a Portuguese sentence with a " de " is not half-translated
      if (p.loose && g.some(([x, y]) => y == null && /[A-Za-zÀ-ú]/.test(x))) continue;
      let i = 0; out = p.v.replace(/\{\}/g, () => { const [x, y] = g[i++] || ['']; return y ?? x; }); break;
    }
    return out;
  };
  // composed text ("Roteiro: <desc> Você aprova.", "Meu Canal · Etapa 4 de 5"): translate the longest runs of
  // sentences / "·" parts that have a translation, keep the rest
  const split = (t, deep) => {
    const p = t.split(/((?<=[.:!?…])\s+|\s+·\s+)/);
    if (p.length < 3) return undefined;
    const out = []; let hit = false;
    for (let i = 0; i < p.length;) {
      let j = p.length, o;
      for (; j > i; j -= 2) if ((o = one(p.slice(i, j).join(''), deep + 1)) !== undefined) break;
      if (j > i) { out.push(o); hit = true; i = j; } else { out.push(p[i]); i += 1; }
      if (i < p.length) { out.push(p[i]); i += 1; }
    }
    return hit ? out.join('') : undefined;
  };
  function tr(s, deep = 0) {
    const t = s.replace(/\s+/g, ' ').trim().replace(/^,\s*/, '');
    if (!t || !/[A-Za-zÀ-ú]/.test(t)) return null;
    let out = one(t, deep);
    if (out === undefined && deep < 1) out = split(t, deep);
    return out === undefined ? null : s.match(/^[\s,]*/)[0] + out + s.match(/\s*$/)[0];
  }

  const ATTRS = ['title', 'aria-label', 'placeholder', 'alt'];
  const SKIP = '.msgs, .msg, textarea, input, pre, code, script, style, [contenteditable="true"], .no-i18n';
  const text = n => {
    const p = n.parentElement;
    if (!p || p.closest(SKIP)) return;
    const o = tr(n.nodeValue);
    if (o != null && o !== n.nodeValue) n.nodeValue = o;
  };
  const attrs = e => {  // inputs keep their value but their placeholder/title are translated
    if (e.closest('.msgs, .msg, .no-i18n')) return;
    for (const a of ATTRS) {
      const v = e.getAttribute(a), o = v && tr(v);
      if (o != null && o !== v) e.setAttribute(a, o);
    }
  };
  const walk = root => {
    if (root.nodeType === 3) return text(root);
    if (root.nodeType !== 1) return;
    attrs(root);
    if (root.closest(SKIP)) return;
    const w = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT);
    while (w.nextNode()) { const n = w.currentNode; n.nodeType === 3 ? text(n) : attrs(n); }
  };
  walk(document.body);
  new MutationObserver(ms => {
    for (const m of ms) {
      if (m.type === 'childList') m.addedNodes.forEach(walk);
      else if (m.type === 'characterData') text(m.target);
      else attrs(m.target);
    }
  }).observe(document.body, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ATTRS });
  window.I18N.t = s => tr(s) ?? s;  // for strings that never reach the DOM (confirm(), alert())
})();
