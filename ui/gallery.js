// Visual directions for a new channel: a brief to customize, or its ready engine pack (gallery_packs.py) to install as is.
(() => {
  const looks = [
    ['lowpoly', 'Floresta', 'Mundo low-poly', 'Construa cenários 3D com formas facetadas. Acompanhe a montagem de cada objeto com movimentos suaves de câmera.'],
    ['comic', 'Quadrinhos', 'Quadrinhos', 'Conte histórias com personagens originais em 2D, contornos grossos e retículas. Marque as reações com cortes rápidos.'],
    ['orbit', 'Noite', 'Ciência 3D', 'Explique um fenômeno por episódio. Alterne detalhes e planos abertos em 3D para revelar a escala e destaque os números na tela.'],
    ['routes', 'Papel', 'Mapas', 'Trace rotas sobre mapas verificados com textura de papel. Revele cada parada no ritmo da narração.'],
    ['data', 'Menta', 'Dados em ação', 'Anime gráficos em sincronia com a fala. Compare valores com a mesma escala e mostre a fonte dos dados.']
  ];
  const note = $('#look-note'), clear = $('#look-clear'), grid = $('#new-looks'), install = $('#look-install');
  const hint = I18N.t(note.textContent);
  let chosen = null, saved = null;
  const snapshot = () => [null, ...STY_F.map(styGet)];
  window.channelLook = () => chosen === null ? '' : I18N.t(looks[chosen][3]);
  const installed = () => chosen === null ? undefined : DATA.channels.find(c => c.skill === `vs-${looks[chosen][0]}-video`);

  function paint() {
    [...grid.children].forEach((b, i) => b.setAttribute('aria-pressed', i === chosen));
    clear.hidden = chosen === null;
    note.textContent = window.channelLook() || hint;
    $('#look-engine').hidden = chosen === null;
    const here = installed();
    install.textContent = I18N.t(here ? 'Abrir o canal' : 'Instalar engine');
    $('#look-engine-d').textContent = I18N.t(here ? 'O canal já está neste PC, com o exemplo incluído.'
      : 'Vira um canal agora, sem preencher nome. Ele usa a IA escolhida em "IA deste canal".');
  }
  function select(i) {
    // Restore a custom look on clear, unless the user edited it after applying the suggestion.
    const same = chosen === i;
    const now = snapshot(), enabled = styEl().sty_on.checked;
    const unchanged = enabled && saved?.applied.every((v, j) => v === now[j]);
    if (same) {
      if (unchanged) {
        stySet(saved.values);
        styEl().sty_on.checked = saved.enabled;
        styPaint(); styTick();
      }
      chosen = saved = null;
    } else {
      if (!unchanged) saved = { values: now, enabled };
      chosen = i;
      applyStylePreset(STY_PRE.findIndex(p => p[0] === looks[i][1]));
      saved.applied = snapshot();
    }
    paint();
  }
  function addTile([art, , title], i) {
    for (const gallery of [grid, $('#wel-looks')]) {
      const b = document.createElement('button');
      b.type = 'button';
      b.innerHTML = `<span class="look-art"><img src="gallery/${art}.svg" alt=""></span><strong>${esc(I18N.t(title))}</strong>`;
      b.onclick = () => {
        if (gallery !== grid) $('#new-ch').click();
        select(i);
        if (gallery !== grid) styEl().name.focus({ preventScroll: true });
      };
      gallery.append(b);
    }
  }
  looks.forEach(addTile);
  clear.onclick = () => {
    const button = grid.children[chosen];
    select(chosen);
    button.focus({ preventScroll: true });
  };
  install.onclick = async () => {
    const ch = installed();
    if (ch) { $('#newch').close(); return show(ch.id); }
    install.textContent = I18N.t('Instalando…');
    await installPack(null, 'look=' + looks[chosen][0]);
    paint();
    const err = $('#newch .nf-err');  // at the end of the dialog, out of sight from here
    if (!$('#newch').open) return;
    install.focus({ preventScroll: true });  // it lost the focus while disabled
    if (err.textContent) err.scrollIntoView({ block: 'nearest' });
  };
  $('#newch-form').addEventListener('reset', () => { chosen = saved = null; paint(); });
  paint();
})();

// The example videos (Starter 3D's, or the one a channel pack brings): local files, loaded only when the user asks for them.
// Watching needs no login and creates nothing.
// The store's copies of these packs carry a smaller example video (720p), to fit the free hosting; market.js says so too.
const REDUCED_EXAMPLES = ['vs-explained3d-video', 'vs-tooncomedy-video', 'vs-whyitworks-video'];
(() => {
  const box = $('#starter-preview'), video = $('#starter-video'), err = $('#starter-err');
  const starterSrc = video.getAttribute('src');
  function watch(src, title, note) {
    if (video.getAttribute('src') !== src) video.src = src;  // preload="none": no request before play()
    $('#starter-title').textContent = title;
    box.querySelector('.dlg-note').textContent = I18N.t(note);
    err.textContent = '';
    box.showModal();
    video.play().catch(() => {});  // autoplay refused: the controls are there; a missing file reports below
  }
  $('#wel-preview').onclick = () => watch(starterSrc, I18N.t('Exemplo do Starter 3D'), 'Narração e legendas em inglês. Assistir não usa sua conta nem cria nada.');

  // the current channel's own example, above its episodes; painted from DATA on each state and each channel switch
  const card = $('#engine-preview'), own = () => DATA.channels?.find(c => c.id === cur && c.preview);
  window.paintPreview = () => {
    const ch = own();
    card.hidden = !ch;
    if (!ch) return;
    $('#engine-preview-name').textContent = ch.name;
    if (card.dataset.thumb === ch.preview.thumb) return;  // same file: keep the picture, no new request
    card.dataset.thumb = ch.preview.thumb;
    card.querySelector('img')?.remove();  // a new element: the other channel's picture never stays while this one loads
    const img = new Image();
    img.alt = '';
    img.onerror = () => img.remove();  // the play icon stays
    img.src = ch.preview.thumb;
    card.querySelector('.starter-art').prepend(img);
  };
  card.onclick = () => {
    const ch = own();
    if (ch) watch(ch.preview.url, I18N.t('Exemplo de {}').replace('{}', () => ch.name), 'Assistir não usa sua conta nem cria um episódio.');
  };
  window.addEventListener('studio-state', window.paintPreview);
  window.paintPreview();
  $('#starter-close').onclick = () => box.close();
  box.addEventListener('close', () => { video.pause(); video.load(); });  // load() drops the download and goes back to the start
  video.addEventListener('loadedmetadata', () => {  // the original packs bring the same example in 1080p: no notice there
    const ch = own();
    if (video.getAttribute('src') !== ch?.preview.url || !REDUCED_EXAMPLES.includes(ch.skill) || video.videoWidth >= 1080) return;
    box.querySelector('.dlg-note').textContent = I18N.t('Este exemplo foi reduzido para 720p, para o download ficar menor. Os vídeos que você criar não mudam.');
  });
  video.addEventListener('play', () => { if (!box.open) video.pause(); });  // a keyboard media key must not resume it out of sight
  video.addEventListener('error', () => { if (box.open) err.textContent = I18N.t('Não deu para abrir o vídeo de exemplo.'); });
})();
