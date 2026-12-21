// "Ajustes" of one channel or brand: which AI answers the app's chat, the AI accounts on this PC (Codex and Gemini CLI also answer
// the chat; they and Antigravity open in terminal windows too), the connectors (MCP servers) and the extra skills. Opened from the chat
// menu, the channel bar or a brand's home; every change is saved at once. open('') shows only the AI accounts (Configuração page).
'use strict';
window.ChannelSettings = (() => {
  let ch = '', seq = 0;  // seq: bumped on open and close, so a late answer never paints another channel or a closed dialog
  const d = () => $('#chset'), q = s => d().querySelector(s);
  const NO_ANSWER = 'O app não respondeu.';
  async function json(r) { const j = await r.json().catch(() => ({})); if (!r.ok) throw new Error(j.error || NO_ANSWER); return j; }
  const down = () => { throw new Error(NO_ANSWER); };
  const get = (u, opt) => fetch(u, opt).then(json, down);
  const send = (u, b) => post(u, { ch, ...b }).then(json, down);

  async function open(id) {
    const c = DATA.channels.find(x => x.id === id);
    ch = c ? c.id : ''; seq++; acc = null;
    let dlg = d();
    if (!dlg) {
      dlg = document.createElement('dialog'); dlg.id = 'chset'; dlg.setAttribute('aria-labelledby', 'cs-title'); document.body.append(dlg);
      dlg.addEventListener('change', e => change(e.target));
      dlg.addEventListener('click', e => click(e.target));
      dlg.addEventListener('submit', e => { e.preventDefault(); saveKey(e.target); });
      dlg.addEventListener('close', () => { if (!dlg.open) { seq++; dlg.innerHTML = ''; } });  // a typed key does not stay in the page
    }
    dlg.innerHTML = `<div class="dlg-head"><strong id="cs-title">${c ? `Ajustes de ${esc(c.name)}` : 'Contas de IA'}</strong><button class="ghost icon small" data-close aria-label="Fechar">✕</button></div>
      <div class="cs-body">${c ? '<div class="cs-top"><p class="none loading">Carregando…</p></div>' : ''}${accountsBox()}${c ? '<div class="cs-rest"></div>' : ''}</div>`;
    if (!dlg.open) dlg.showModal();
    accounts();  // on its own: a slow status never holds the settings
    if (c) await load();
  }

  async function load() {
    const n = seq, at = '?ch=' + encodeURIComponent(ch);
    try {
      const [p, k, s] = await Promise.all([get('/api/providers'), get('/api/connectors' + at), get('/api/store' + at)]);
      if (n !== seq) return;
      setProviders(p);  // the chat (app.js) keeps the same list
      paint(p, k.connectors, s);
    } catch (e) {
      if (n !== seq) return;
      q('.cs-top').innerHTML = `<p class="cs-err" role="alert">${esc(e.message)}</p>`; q('.cs-rest').innerHTML = '';
    }
  }

  // ---------- the app's own chat, connectors and skills ----------
  const viaRouter = (id, x) => x.key === 'OPENROUTER_API_KEY' && id !== 'openrouter';
  const keyForm = P => `<form class="cs-key" data-key="${esc(P.key)}">
      <label for="cs-key">${P.key === 'DEEPSEEK_API_KEY' ? 'Chave da DeepSeek' : 'Chave do OpenRouter'}</label>
      <input id="cs-key" name="key" type="password" autocomplete="off" spellcheck="false" required placeholder="Cole a chave" aria-describedby="cs-key-note">
      <button class="primary small">Salvar</button>
      <small id="cs-key-note">Fica guardada neste PC, em keys.json. O app não mostra a chave de novo.</small>
      <p class="cs-err" role="alert"></p></form>`;

  // what each choice runs on: the user's own account on this PC, or an API key
  const ABOUT = {
    claude: 'Usa o seu login do Claude neste PC.',
    codex: 'Usa direto a sua conta do ChatGPT, pelo Codex instalado neste PC. Não precisa de chave do OpenRouter nem de login no Claude. Limites e cobrança são os da sua conta na OpenAI.',
    gemini_cli: 'Usa direto a sua conta do Google, pelo Gemini CLI instalado neste PC. Não precisa de chave do OpenRouter nem de login no Claude. Limites e cobrança são os da sua conta no Google.',
    deepseek: 'A DeepSeek cobra à parte, pelo uso da chave.',
  };
  const ROUTER = 'Funciona pelo OpenRouter, que cobra à parte, pelo uso da chave. Para usar a sua conta, sem chave, escolha ChatGPT · Codex ou Gemini CLI.';

  function paint(p, conns, store) {
    const mine = p.providers[p.channels[ch]?.provider] ? p.channels[ch] : { provider: 'claude' }, P = p.providers[mine.provider];
    const native = isNative(mine.provider), models = mine.provider === 'claude' || native ? [] : [...P.models];
    if (models.length && mine.model && !models.includes(mine.model)) models.unshift(mine.model);  // an id typed elsewhere stays the one shown
    // the accounts of this PC first, then what needs an API key; a group's label is not reached by the page translator
    const group = (label, want) => `<optgroup label="${esc(I18N.t(label))}">${Object.entries(p.providers).filter(([, x]) => !x.key === want).map(([id, x]) =>
      `<option value="${esc(id)}" ${id === mine.provider ? 'selected' : ''}>${esc(x.label)}${viaRouter(id, x) ? ' via OpenRouter' : ''}${x.experimental ? ' (experimental)' : ''}</option>`).join('')}</optgroup>`;
    q('.cs-top').innerHTML = `
      <section><h3>Chat dentro do app</h3>
        <p class="cs-note">A IA que conversa com você aqui e faz os vídeos.</p>
        <div class="cs-row"><select data-cs="provider" aria-label="Serviço de IA">${group('Com a sua conta, neste PC', true)}${group('Com uma chave de API', false)}</select>
          ${models.length ? `<select data-cs="model" aria-label="Modelo">${models.map(m => `<option ${m === mine.model ? 'selected' : ''}>${esc(m)}</option>`).join('')}</select>` : ''}</div>
        <p class="cs-note">${ABOUT[mine.provider] || ROUTER}</p>
        <p class="cs-warn" data-ai-warn hidden></p>
        <p class="cs-note">Entrar ou sair do ChatGPT · Codex e do Gemini CLI começa uma conversa separada. Os arquivos do projeto continuam os mesmos.</p>
        ${P.key && !P.key_set ? `<p class="cs-warn">Falta a chave ${esc(P.key)}. Sem ela, a conversa não começa.</p>${keyForm(P)}` : ''}
        ${P.key && P.key_set ? `<details class="cs-swap"><summary>Trocar a chave</summary>${keyForm(P)}</details>` : ''}
        ${P.experimental ? '<p class="cs-note">Experimental: ferramentas e permissões podem falhar em alguns passos.</p>' : ''}</section>`;
    // connectors are MCP servers given to Claude Code: the native programs never get them. The skills reach both
    q('.cs-rest').innerHTML = `${native ? '' : `
      <section><h3>Conectores</h3>
        <p class="cs-note">${esc(aiT('Dão ao Claude acesso a outros programas. Cada um ligado deixa a conversa um pouco mais lenta e cara: ligue só o que usa.', ch))}</p>
        ${Object.entries(conns).map(([id, x]) => `<label class="cs-item"><input type="checkbox" data-conn="${id}" ${x.on ? 'checked' : ''}>
          <span><strong>${esc(x.label)}</strong><small>Precisa de ${esc(x.needs)}${x.key ? `, chave ${esc(x.key)}${x.key_set ? '' : ' (não colocada)'}` : ''}</small></span></label>`).join('')}</section>`}
      <section><h3>Skills extras</h3>
        <p class="cs-note">${esc(aiT('Receitas que ensinam o Claude a fazer tipos de vídeo. Vêm de projetos abertos, numa versão fixa que conferimos.', ch))}</p>
        ${store.catalog.map(x => { const on = store.installed[x.id]; return `<div class="cs-item">
          <span><strong>${esc(x.name)}</strong><small>${esc(x.why)}</small><small class="cs-lic">${esc(x.license)}, ${esc(x.repo)}${x.needs?.length ? `. Precisa de ${esc(x.needs.join(', '))}` : ''}</small></span>
          <button class="small${on ? ' ghost' : ''}" data-skill="${x.id}" data-on="${on ? 1 : 0}">${on ? 'Remover' : 'Instalar'}</button></div>`; }).join('')}</section>`;
    paintRows();
  }

  // one change at a time: while a request runs, the other controls wait
  const lock = on => d().querySelectorAll(':is(.cs-top, .cs-rest) :is(select, input, button)').forEach(x => { x.disabled = on; });
  const refocus = sel => { const a = document.activeElement; if (!a || a === d() || !d().contains(a)) q(sel)?.focus({ preventScroll: true }); };  // disabling the control dropped the focus
  const fail = msg => {
    q('.cs-top').insertAdjacentHTML('afterbegin', `<p class="cs-err" role="alert">${esc(msg)}</p>`);
    q('.cs-top .cs-err').scrollIntoView({ block: 'nearest' });
  };
  async function save(url, body, sel, repaint = true) {
    const n = seq, at = ch, was = provOf(at); let err = '', r;
    lock(true);
    try { r = await send(url, body); } catch (e) { err = e.message; }
    if (!err && url === '/api/provider') setProvider(at, r.provider || body.provider, r.model ?? null);  // the chat follows even if the dialog was closed meanwhile
    if (n !== seq) return;
    if (repaint || err) await load(); else lock(false);
    if (n !== seq) return;
    if (err) fail(err);
    else if (provOf(at) !== was && (isNative(was) || isNative(provOf(at)))) {
      q('.cs-top').insertAdjacentHTML('afterbegin', `<p class="cs-done" role="status">${esc(I18N.t('Agora {} responde neste chat, numa conversa separada. Os arquivos do projeto continuam os mesmos.').replace('{}', () => aiName(at)))}</p>`);
      q('.cs-done').scrollIntoView({ block: 'nearest' });
    }
    refocus(sel);
  }
  function change(el) {
    if (el.dataset.cs === 'provider') return save('/api/provider', { provider: el.value }, '[data-cs=provider]');
    if (el.dataset.cs === 'model') return save('/api/provider', { provider: q('[data-cs=provider]').value, model: el.value }, '[data-cs=model]');
    if (el.dataset.conn) return save('/api/connectors', { id: el.dataset.conn, on: el.checked }, `[data-conn="${el.dataset.conn}"]`, false);
  }
  async function saveKey(f) {
    const n = seq, input = f.elements.key, value = input.value.trim(), err = f.querySelector('.cs-err');
    if (!value) return input.focus();
    err.textContent = ''; lock(true);
    let ok = false;
    try { await post('/api/setup/key', { name: f.dataset.key, value }).then(json); ok = true; } catch {}  // the reason is not shown or logged: it could carry the key
    if (n !== seq) return;
    if (!ok) { lock(false); err.textContent = 'Não salvou a chave.'; return input.focus(); }
    input.value = '';
    await load();
    if (n === seq) refocus('[data-cs=provider]');
  }

  // ---------- AI accounts: the login of Codex, Gemini CLI and Antigravity, and each in its own terminal window ----------
  // auth: the login is picked inside the program and cannot be checked from here, so its row says how, with this help page
  // use: the provider this account is in the app's chat (Antigravity has none)
  const AGENTS = {
    codex: { name: 'ChatGPT', via: 'Pelo Codex, da OpenAI', tool: 'Codex', use: 'codex', url: 'https://developers.openai.com/codex/cli/' },
    gemini: { name: 'Gemini', via: 'Pelo Gemini CLI, o programa oficial do Google', tool: 'Gemini CLI', use: 'gemini_cli', url: 'https://geminicli.com/',
      npm: 'npm install -g @google/gemini-cli', auth: 'https://geminicli.com/docs/get-started/authentication/' },
    agy: { name: 'Google Antigravity', via: 'Outra opção com a conta Google, separada do Gemini CLI', tool: 'Antigravity', url: 'https://antigravity.google/docs/install/?tab=cli' },
  };
  const ST = { connected: 'Conectado', signed_out: 'Não conectado', unknown: 'Login não confirmado', missing: 'Não instalado', wait: 'Verificando…' };
  const aiRow = (id, st) => {
    const a = AGENTS[id], by = `aria-describedby="ai-${id}"`, on = st === 'connected';
    // signed out: log in first (the selector above still takes it); unknown: the app cannot check it, so it is offered
    const use = !ch || !PROV.providers[a.use]?.native ? '' : provOf(ch) === a.use ? '<span class="ai-use">Em uso neste chat</span>'
      : st === 'signed_out' ? '' : `<button class="small${on ? ' primary' : ''}" data-use-ai="${a.use}" ${by}>Usar neste chat</button>`;
    const acts = st === 'wait' ? '' : st === 'missing'
      ? `<a class="btn small" href="${a.url}" target="_blank" rel="noopener" ${by}>Como instalar</a>`
      : `<button class="small${on ? ' ghost' : ' primary'}" data-ai-login="${id}" ${by}>${on ? 'Entrar de novo' : 'Conectar'}</button>
         ${use}
         ${DATA.channels.length ? `<button class="small" data-ai-open="${id}">Abrir ${a.tool}</button>` : ''}`;
    const tip = st === 'missing' && a.npm ? `<small data-ai-tip>No terminal: <code>${a.npm}</code></small>`
      : st === 'unknown' && a.auth ? `<small data-ai-tip>Na janela, escolha “Login with Google” ou digite /auth. <a href="${a.auth}" target="_blank" rel="noopener">Ajuda com o login</a></small>` : '';
    return `<li data-ai="${id}" data-status="${st}"><span class="ai-txt"><strong id="ai-${id}">${a.name}</strong><small>${a.via}</small>${tip}</span>
      <span class="ai-st">${ST[st]}</span>${acts ? `<span class="ai-acts">${acts}</span>` : ''}</li>`;
  };
  const aiRows = of => Object.keys(AGENTS).map(id => aiRow(id, of(id))).join('');
  let acc = null;  // the last answer of /api/ai_accounts; null while it is being asked
  const statusOf = id => {
    const a = acc?.accounts?.[id];
    return !a ? 'unknown' : !a.installed ? 'missing' : ST[a.status] && a.status !== 'wait' ? a.status : 'unknown';
  };
  // the rows, and under the selector what is missing for the native account this chat uses
  function paintRows() {
    if (!acc || acc.local === false) return;
    q('.ai-list').innerHTML = aiRows(statusOf);
    const w = q('[data-ai-warn]'), id = Object.keys(AGENTS).find(x => AGENTS[x].use && AGENTS[x].use === provOf(ch));
    if (!w) return;
    const st = id && acc.accounts ? statusOf(id) : '';
    w.textContent = st === 'missing' ? `O ${AGENTS[id].tool} não está instalado neste PC. Veja como instalar nas contas, abaixo.`
      : st === 'signed_out' ? 'Falta entrar nesta conta. Clique em Conectar nas contas, abaixo.'
      : st === 'unknown' ? 'O app não consegue confirmar este login. Se a conversa não começar, clique em Conectar nas contas, abaixo.' : '';
    w.hidden = !w.textContent;
  }

  function accountsBox() {
    const none = !DATA.channels.length;
    return `<section class="ai-box" aria-labelledby="ai-h"><h3 id="ai-h">Contas de IA neste PC</h3>
      <p class="cs-note">Conecte a sua conta para usar o ChatGPT · Codex ou o Gemini CLI no chat do app. Se preferir, abra cada programa numa janela própria do terminal, na pasta do canal ou da marca: é uma conversa à parte.</p>
      <ul class="ai-list" aria-busy="true">${aiRows(() => 'wait')}</ul>
      <div class="ai-foot">${ch || none ? '' : `<label>Abrir na pasta de <select class="no-i18n" data-ai-ch>${DATA.channels.map(c => `<option value="${esc(c.id)}">${esc(c.name)}</option>`).join('')}</select></label>`}
        <button class="small" data-ai-refresh>Atualizar status</button></div>
      <p class="ai-msg" role="status"></p>
      ${none ? '<p class="cs-note">Para abrir um deles, crie antes um canal ou uma marca.</p>' : ''}
      ${ch ? '' : '<p class="cs-note">A IA do chat do app se escolhe nos Ajustes de cada canal ou marca.</p>'}</section>`;
  }
  const aiMsg = (t, bad = false) => { const m = q('.ai-msg'); m.textContent = t; m.classList.toggle('bad', bad); };
  const aiLock = on => d().querySelectorAll('.ai-box :is(button, select)').forEach(x => { x.disabled = on; });

  async function accounts() {
    const n = seq, list = q('.ai-list');
    let j = null;
    acc = null; aiLock(true); aiMsg(''); list.setAttribute('aria-busy', 'true');
    list.querySelectorAll('.ai-st').forEach(x => { x.textContent = ST.wait; });
    try { j = await get('/api/ai_accounts', { signal: AbortSignal.timeout?.(45000) }); } catch {}
    if (n !== seq) return;
    list.setAttribute('aria-busy', 'false');
    acc = j || {};
    window.dispatchEvent(new CustomEvent('studio-accounts', {detail: j?.accounts}));
    if (j?.local === false) {
      list.innerHTML = '<li class="ai-none">Disponível só no próprio PC com Windows onde o app está instalado.</li>';
      q('.ai-foot').hidden = true;
      return;
    }
    const ok = !!j?.accounts;
    paintRows();
    aiLock(false);
    if (!ok) aiMsg('Não deu para verificar as contas. Tente atualizar o status.', true);
  }

  // ok only says the window was opened: the user finishes there and refreshes the status here
  async function launch(b) {
    const n = seq, agent = b.dataset.aiLogin || b.dataset.aiOpen, action = b.dataset.aiLogin ? 'login' : 'open';
    const id = ch || (action === 'open' ? q('[data-ai-ch]')?.value : '');
    let err = '';
    aiLock(true); aiMsg('Abrindo a janela…');
    try {
      const j = await post('/api/ai_account', { agent, action, ...(id ? { ch: id } : {}) }).then(json, down);
      if (!j.ok) err = j.error || NO_ANSWER;
    } catch (e) { err = e.message; }
    if (n !== seq) return;
    aiLock(false);
    aiMsg(err || (action === 'login' && AGENTS[agent].auth ? 'Janela aberta neste PC. Termine o login nela; o app não consegue confirmar esse login.'
      : action === 'login' ? 'Janela aberta neste PC. Termine o login nela e depois clique em Atualizar status.' : 'Janela aberta neste PC. Continue por ela.'), !!err);
    refocus(`[data-ai-${action}=${agent}]`);
  }

  async function click(el) {
    if (el.closest('[data-close]')) return d().close();
    const ai = el.closest('[data-ai-login], [data-ai-open]');
    if (ai) return launch(ai);
    const use = el.closest('[data-use-ai]');
    if (use) {
      const n = seq;
      aiLock(true);
      await save('/api/provider', { provider: use.dataset.useAi }, '[data-cs=provider]');
      if (n === seq) aiLock(false);
      return;
    }
    if (el.closest('[data-ai-refresh]')) { const n = seq; await accounts(); if (n === seq) refocus('[data-ai-refresh]'); return; }
    const b = el.closest('[data-skill]');
    if (!b) return;
    const on = b.dataset.on === '1', id = b.dataset.skill;
    b.textContent = on ? 'Removendo…' : 'Instalando…';
    await save(on ? '/api/store_remove' : '/api/store_install', { id }, `[data-skill="${id}"]`);
  }
  return { open };
})();
