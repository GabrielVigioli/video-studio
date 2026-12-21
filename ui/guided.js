// The first video of a channel installed from the Marketplace: watch the example, start from its script, or remix one of
// three themes. It only prepares a draft in the chat (newEpisode in app.js): nothing is sent, spent or rendered here.
(() => {
  const VOICE = { free: 'Voz grátis do PC', ai: 'Voz de IA (paga)', own: 'Minha gravação', none: 'Sem voz' };
  // skill: art, question, seconds, voices, themes [chip, text]. The seconds and voices are the ones each engine's skill documents.
  const G = {
    'vs-in-this-town': { art: 'in_this_town', q: 'Qual é a regra estranha da cidade?', secs: [15, 30, 45, 60], voices: ['ai', 'own', 'none'], themes: [
      ['Proibido assobiar', 'É proibido assobiar depois das seis. Teo esquece, e todas as portas da rua se abrem ao mesmo tempo.'],
      ['A fila invisível', 'Todos respeitam uma fila que ninguém vê. Noa passa na frente sem querer, e a cidade inteira para.'],
      ['Sapatos trocados', 'Às quartas, cada morador usa um sapato do vizinho. Teo recebe uma bota enorme e precisa atravessar a praça.']] },
    'vs-explained3d-video': { art: 'explained3d', q: 'Qual situação você quer explicar?', secs: [20, 30, 40], voices: ['ai', 'own'], themes: [
      ['O freio do elevador', 'Uma pessoa está em um elevador quando o cabo falha. Mostre em corte o freio de segurança que segura a cabine.'],
      ['Areia movediça', 'Uma pessoa afunda na areia movediça até a cintura. Mostre por baixo da areia por que ela para de afundar e como sai.'],
      ['O avião e o raio', 'Um raio atinge um avião com passageiros. Mostre em corte como a corrente passa por fora da cabine.']] },
    'vs-tooncapers-video': { art: 'tooncapers', q: 'O que acontece na história?', secs: [25, 30, 35], voices: ['free', 'ai'], themes: [
      ['O mágico', 'Um mágico tenta esconder um soluço no palco. A cada soluço, outro coelho aparece na cartola.'],
      ['O ladrão de biscoitos', 'Um ladrão de biscoitos se disfarça de padeiro para entrar na cozinha. Só que todos começam a fazer pedidos a ele.'],
      ['O robô babá', 'Um menino convence o robô babá de que já é hora do recreio. O robô acredita e quer brincar a noite inteira.']] },
    'vs-tooncomedy-video': { art: 'tooncomedy', q: 'Que problema absurdo aparece em casa?', secs: [30, 40, 50], voices: ['free', 'ai', 'own'], themes: [
      ['O sofá faminto', 'O sofá da sala começa a engolir tudo o que cai entre as almofadas. Cada conserto deixa o sofá com mais fome.'],
      ['A sombra preguiçosa', 'A sombra dele se recusa a levantar de manhã. Cada tentativa de acordar a sombra cria um problema maior.'],
      ['A torneira de peixes', 'A torneira da cozinha solta peixes em vez de água. Ele tenta fechar, e os peixes acham outra saída.']] },
    'vs-whyitworks-video': { art: 'whyitworks', q: 'O que você quer explicar?', secs: [45, 60, 75, 90], voices: ['ai', 'own'], themes: [
      ['O zíper', 'Como um zíper prende duas fileiras de dentes com um só movimento? Comece pela ideia mais simples e mostre o que dá errado.'],
      ['A fechadura', 'Como uma fechadura reconhece a chave certa? Comece com um pino só e mostre por que ele não basta.'],
      ['A garrafa térmica', 'Como uma garrafa térmica mantém o café quente por horas? Mostre um caminho do calor por vez e o que bloqueia cada um.']] },
  };
  const T = I18N.t, box = $('#guided');
  const RULES = 'Siga a skill do canal. Antes de continuar, me mostre o roteiro e espere a minha aprovação. Não gere voz paga sem eu aprovar o texto e o custo.';
  const SAMPLE = 'Quero começar pelo roteiro de exemplo deste canal, _engine/sample/script_v1.md. Leia o arquivo sem mudar nada em _engine e crie o episódio em uma pasta nova, com um nome que ainda não existe. Sugira o que adaptar na história.';
  let ch = null, painted = '';
  window.isGuided = c => !!c && Object.hasOwn(G, c.skill);

  // the choices of each channel stay on this PC: {idea, secs, voice, sent}; sent = the last draft made here
  const key = () => 'ss.guided.' + ch.id;
  const saved = () => store.get(key(), null) || {};
  const save = o => store.set(key(), { ...saved(), ...o });
  const field = id => $('#gd-' + id);

  function build() {
    const g = G[ch.skill], s = saved(), has = ch.preview || ch.sampleScript;
    const art = `<img src="${esc(ch.preview?.thumb || `gallery/${g.art}.jpg`)}" alt="">`;
    const pick = (list, v) => list.includes(v) ? v : list[0];
    box.innerHTML = `<div class="gd${has ? '' : ' alone'}">
      ${has ? `<div class="gd-demo">
        ${ch.preview ? `<button type="button" class="gd-poster" id="gd-watch" aria-haspopup="dialog">${art}<span class="gd-play"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5l11 7-11 7z"/></svg><span>Assistir ao exemplo</span></span></button>`
          : `<div class="gd-poster">${art}</div>`}
        ${ch.sampleScript ? '<button type="button" id="gd-sample">Usar roteiro do exemplo</button>' : ''}
      </div>` : ''}
      <form id="guided-form" aria-labelledby="gd-title">
        <p class="gd-name no-i18n">${esc(ch.name)}</p>
        <h2 id="gd-title">Crie seu primeiro vídeo</h2>
        <p class="gd-sub">Comece com uma ideia. Você poderá revisar o roteiro antes de gravar a voz.</p>
        <label class="gd-q" for="gd-idea">${g.q}</label>
        <textarea id="gd-idea" rows="3" required maxlength="2000"></textarea>
        <div id="gd-themes" class="gd-themes" role="group" aria-label="Temas prontos">${g.themes.map(([t], i) => `<button type="button" class="small" data-theme="${i}">${t}</button>`).join('')}</div>
        <div class="gd-opts">
          <div><label for="gd-lang">Idioma</label><output id="gd-lang" aria-describedby="gd-lang-note">Inglês</output></div>
          <div><label for="gd-secs">Duração</label><select id="gd-secs">${g.secs.map(n => `<option value="${n}">${n} s</option>`).join('')}</select></div>
          <div><label for="gd-voice">Narração</label><select id="gd-voice">${g.voices.map(v => `<option value="${v}">${VOICE[v]}</option>`).join('')}</select></div>
        </div>
        <p id="gd-lang-note" class="gd-note">Este estilo cria vídeos em inglês. No chat, você conversa no seu idioma.</p>
        <div id="gd-ready"></div>
        <p id="gd-draft" class="gd-note" role="status" hidden><span>Já existe um rascunho no chat. Se você mudou o texto dele, ele será mantido.</span> <button type="button" class="link" id="gd-open">Abrir o rascunho</button></p>
        <div class="gd-end"><button class="primary" id="gd-review">Revisar no chat</button>
          <p class="gd-note">Você decide quando enviar para a IA.<br>Preparar o rascunho não usa créditos.</p></div>
      </form></div>`;
    box.querySelector('img')?.addEventListener('error', e => e.target.remove());  // the dark poster and its label stay
    field('idea').value = g.themes[s.theme] ? T(g.themes[s.theme][1]) : s.idea ?? T(g.themes[0][1]);
    field('secs').value = pick(g.secs, s.secs ?? 30);
    field('voice').value = pick(g.voices, s.voice);
    chips();
  }
  const themeOf = () => G[ch.skill].themes.findIndex(([, t]) => T(t) === field('idea').value.trim());
  const chips = () => { const on = themeOf(); field('themes').querySelectorAll('button').forEach((b, i) => b.setAttribute('aria-pressed', String(i === on))); };

  // called on each state and each channel switch; the form is rebuilt only when the channel or its example changes
  window.paintGuided = () => {
    const c = DATA.channels?.find(c => c.id === cur);
    const on = window.isGuided(c) && !c.study && !c.episodes.length && !DATA.fresh?.includes(c.id);
    box.hidden = !on;
    if (c && tab === 'episodes' && c.kind !== 'brand') $('#new-ep').hidden = on;  // the form is the way in; + Novo episódio returns with the first episode
    if (!on) return;
    ch = c;
    const now = JSON.stringify([c.id, c.skill, c.name, c.preview?.thumb, !!c.sampleScript]);
    if (now !== painted) { painted = now; build(); }
    const ready = field('ready');
    if (!ready.contains(document.activeElement)) ready.replaceChildren(window.engineReadiness?.(c) ?? '');  // never takes the focus away
    const draft = store.get(`ss.draft.${c.id}:new`, '');
    field('draft').hidden = !draft.trim();
  };

  async function draft(text) {
    const k = key(), at = `ss.draft.${ch.id}:new`, before = saved();
    await newEpisode(text, before.sent);
    if (store.get(at, '') === text) store.set(k, { ...(store.get(k, null) || {}), sent: text });  // still untouched next time: a new choice may replace it
  }
  box.addEventListener('input', () => { save({ idea: field('idea').value, theme: themeOf(), secs: +field('secs').value, voice: field('voice').value }); chips(); });
  box.addEventListener('click', async e => {
    const b = e.target.closest('button');
    if (!b) return;
    if (b.id === 'gd-watch') return $('#engine-preview').click();  // the same player as the channel's card (gallery.js)
    if (b.id === 'gd-open') return newEpisode();
    if (b.id === 'gd-sample') return draft(`${T(SAMPLE)}\n\n${T(RULES)}`);
    if (!b.dataset.theme) return;
    const idea = field('idea'), text = T(G[ch.skill].themes[b.dataset.theme][1]);
    if (idea.value.trim() && themeOf() < 0 && !await ask(T('Trocar o texto que você escreveu por este tema?'), { yes: T('Trocar') })) return;
    idea.value = text; save({ idea: text, theme: +b.dataset.theme }); chips();
  });
  box.addEventListener('submit', e => {
    e.preventDefault();
    if (e.submitter && e.submitter.id !== 'gd-review') return;  // a button of the readiness block, which sits inside the form
    const idea = field('idea'), text = idea.value.trim();
    if (!text) { idea.value = ''; return idea.reportValidity(); }  // only spaces
    const line = (label, v) => `${T(label)}: ${v}`;
    draft([T('Vamos fazer um vídeo novo neste canal.'), '', line('Ideia', text), line('Duração', field('secs').value + ' s'),
      line('Idioma', T('Inglês')), line('Narração', T(VOICE[field('voice').value])), '', T(RULES)].join('\n'));
  });
  window.addEventListener('studio-state', window.paintGuided);
  window.paintGuided();
})();
