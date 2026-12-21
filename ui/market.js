// Marketplace: the engines sold on the store's site. The app only shows them and opens the site in the browser.
// The account, the free claim and the download are there. The site delivers a signed pack, installed here.
// Each cover is a frame of the engine's example video: ui/gallery/<id>.jpg, 480x600. The video is local too: /gallery/market/<id>.mp4.
(() => {
  const engines = [
    ['in_this_town', 'In This Town', 'vs-in-this-town', 'Blender, FFmpeg', 'Histórias 3D de Noa e Teo em uma cidade pequena.'],
    ['explained3d', '3D Explained', 'vs-explained3d-video', 'Blender, FFmpeg', 'Explicações com cenas 3D em corte, que mostram o interior das coisas.'],
    ['tooncapers', 'Toon Capers', 'vs-tooncapers-video', 'Python, FFmpeg', 'Desenho animado curto: um plano esperto, uma virada e um final.'],
    ['tooncomedy', '3D Toon Comedy', 'vs-tooncomedy-video', 'Edge, FFmpeg', 'Um problema absurdo puxa o próximo, em 3D com contorno de tinta.'],
    ['whyitworks', 'Why It Works', 'vs-whyitworks-video', 'Edge, FFmpeg', 'Como as coisas funcionam, um problema por vez.']
  ];
  const site = (id = '') => `href="${esc(DATA.store)}/${id && '#' + id}" target="_blank" rel="noopener"`;

  const example = id => `/gallery/market/${id}.mp4`;
  const channelOf = skill => DATA.channels.find(c => c.skill === skill);

  // the store's own prices, asked by the server once the page opens; offline the cards just show none
  let prices = null;
  async function loadPrices() {
    if (prices || !DATA.store) return;
    prices = {};
    const found = await fetch('/api/store_prices').then(r => r.ok ? r.json() : {}).catch(() => ({}));
    if (!Object.keys(found).length) return prices = null;  // asked again the next time the page opens
    prices = found;
    if (cur === 'market') window.marketPaint();
  }

  function card([id, name, skill, needs, about]) {
    const mine = channelOf(skill);
    const action = mine ? `<button type="button" data-open="${esc(mine.id)}" aria-label="${esc(I18N.t('Abrir o canal'))}: ${name}">Abrir o canal</button>`
      : DATA.store ? `<a class="btn" ${site(id)} aria-label="${esc(I18N.t('Ver no site'))}: ${name}">Ver no site</a>` : '';
    return `<li class="mk-card" data-engine="${id}">
      <div class="mk-media"><img class="mk-cover" src="/gallery/${id}.jpg" alt="" width="480" height="600">
        <button type="button" class="mk-play" data-watch="${id}" aria-haspopup="dialog" aria-label="${esc(I18N.t('Ver exemplo'))}: ${name}">
          <span class="starter-play" aria-hidden="true"><svg viewBox="0 0 24 24"><path d="M8 5l11 7-11 7z"/></svg></span><span class="mk-play-t">Ver exemplo</span></button></div>
      <div class="mk-body"><div class="mk-name"><h3 class="no-i18n">${name}</h3>${!mine && prices?.[id] ? `<span class="mk-price no-i18n">${esc(prices[id])}</span>` : ''}</div><p>${about}</p>
        <div class="mk-ready"><p class="mk-need">Requer: ${needs}</p></div>${action}</div></li>`;
  }

  window.marketPaint = () => {
    stop();
    loadPrices();
    const here = engines.filter(e => channelOf(e[2])).length, all = here === engines.length;
    const lead = all ? 'Todos os estilos já estão neste PC. Abra um canal para criar um vídeo.'
      : !DATA.store ? 'A loja ainda não foi publicada. Quando ela abrir, os botões daqui levam ao site.'
      : here ? 'Baixe os outros no site e instale aqui.'
      : 'Um estilo é grátis por conta. Escolha no site, baixe e instale aqui.';
    $('#market').innerHTML = `<div class="mk-head">
        <p>${here && !all ? `<strong>${here} de ${engines.length} estilos instalados neste PC</strong><br>` : ''}${lead}${!all && prices?.bundle ? `<br><span class="no-i18n">${esc(I18N.t('Os {} juntos:').replace('{}', engines.length))} <strong>${esc(prices.bundle)}</strong></span>` : ''}</p>
        <div class="mk-acts">${DATA.store ? `<a class="btn${all ? '' : ' primary'}" ${site()}>Abrir a loja no site</a>` : ''}
          <button type="button" data-install>Instalar estilo baixado</button></div>
      </div>
      <ul class="mk-list">${engines.map(card).join('')}</ul>`;
    for (const [id, , skill] of engines) {  // the live check of this PC takes the place of the plain "Requer" line
      const ready = window.engineReadiness?.(channelOf(skill) ?? null, id);
      if (ready) $(`#market [data-engine="${id}"] .mk-ready`).replaceChildren(ready);
    }
  };
  $('#market').onclick = e => {
    const b = e.target.closest('button');
    if (b?.dataset.open) show(b.dataset.open);
    else if (b?.dataset.watch) watch(b.dataset.watch);
    else if (b && 'install' in b.dataset) { $('#new-ch').click(); $('#newch-import').click(); }  // the import lives in the new-channel dialog, where its errors show
  };

  // The full example, in the app's example dialog: gallery.js closes and stops it there, and reports a missing file.
  function watch(id) {
    stop();
    const box = $('#starter-preview'), video = $('#starter-video');
    if (video.getAttribute('src') !== example(id)) video.src = example(id);
    $('#starter-title').textContent = I18N.t('Exemplo de {}').replace('{}', () => engines.find(e => e[0] === id)[1]);
    box.querySelector('.dlg-note').textContent = I18N.t('Assistir não usa sua conta nem cria um episódio.')
      + (REDUCED_EXAMPLES.includes(engines.find(e => e[0] === id)[2]) ? ' ' + I18N.t('Vídeo de exemplo reduzido para 720p.') : '');
    $('#starter-err').textContent = '';
    box.showModal();
    video.play().catch(() => {});  // autoplay refused: the controls are there
  }

  // The silent preview: the first seconds of the example over the cover, while the mouse is on the card.
  // One <video> at a time, made on hover and dropped on leave, so the page itself loads no video.
  const PREVIEW_S = 6, calm = matchMedia('(prefers-reduced-motion: reduce)');
  let over = null, clip = null, timer = 0;
  const visible = el => el.offsetParent && !document.hidden && !document.querySelector('dialog[open]');
  function stop() {
    clearTimeout(timer);
    over = null;
    if (!clip) return;
    const c = clip;
    clip = c.ontimeupdate = null;
    c.pause(); c.removeAttribute('src'); c.load();  // load() drops the download
    c.remove();
  }
  function preview(card) {
    const media = card.querySelector('.mk-media');
    if (!visible(media)) return;
    const c = clip = document.createElement('video');
    c.className = 'mk-clip';
    c.muted = c.loop = c.playsInline = c.disablePictureInPicture = c.disableRemotePlayback = true;
    c.setAttribute('aria-hidden', 'true');
    c.onplaying = () => c.classList.add('on');  // the cover stays until there is a picture, and for good if the file is missing
    c.ontimeupdate = () => {
      if (!visible(c)) stop();  // the page changed from the keyboard, with the mouse still here
      else if (c.currentTime > PREVIEW_S) c.currentTime = 0;
    };
    c.src = example(card.dataset.engine);
    media.querySelector('.mk-cover').after(c);
    c.play().catch(() => {});
  }
  $('#market').addEventListener('pointerover', e => {
    const card = e.pointerType === 'mouse' ? e.target.closest('.mk-card') : null;
    if (card === over) return;
    stop();
    if (!card || calm.matches) return;
    over = card;
    timer = setTimeout(preview, 180, card);  // not for a mouse that only passes by
  });
  $('#market').addEventListener('pointerleave', stop);
  document.addEventListener('visibilitychange', stop);
  calm.addEventListener('change', stop);
})();
