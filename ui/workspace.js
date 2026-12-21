// A single searchable list on desktop and on the compact, icon-only rail.
(() => {
  const dialog = $('#jump'), query = $('#jump-q'), list = $('#jump-list');
  const normal = s => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  const t = I18N.t;
  const mac = navigator.platform.startsWith('Mac');
  if (mac) $('#jump-open kbd').textContent = '⌘ K';

  function draw() {
    const terms = normal(query.value.trim()).split(/\s+/);
    const projects = DATA.channels.map(c => ({
      label: c.name, badge: c.mono, brand: c.kind === 'brand', go: () => show(c.id), current: c.id === cur
    }));
    const pages = Object.entries(VIEWS).map(([id, [title]]) => ({
      label: t(title), go: () => show(id), current: id === cur
    }));
    const actions = ['#new-ch', '#new-brand'].map(id => ({
      label: $(id).querySelector('strong').textContent, go: () => $(id).click()
    }));
    // An exact name comes first, with its group: "Canais" is a page and also the heading of every channel.
    const wanted = terms.join(' ');
    const exact = row => !!wanted && normal(row.label.trim()).replace(/\s+/g, ' ') === wanted;
    const groups = [['Marcas', projects.filter(c => c.brand)], ['Canais', projects.filter(c => !c.brand)], ['Páginas', pages], ['Criar', actions]];
    groups.sort((a, b) => b[1].some(exact) - a[1].some(exact));
    list.replaceChildren();
    for (const [heading, entries] of groups) {
      const matches = entries.filter(row => {
        const haystack = normal(t(heading) + ' ' + row.label);
        return terms.every(word => haystack.includes(word));
      }).sort((a, b) => exact(b) - exact(a));
      if (!matches.length) continue;
      const h = document.createElement('h3');
      h.textContent = t(heading); list.append(h);
      for (const row of matches) {
        const b = document.createElement('button');
        b.type = 'button';
        b.innerHTML = `${row.badge ? '<span class="tile" aria-hidden="true">' + esc(row.badge) + '</span>' : ''}
          <span class="no-i18n">${esc(row.label)}</span><svg class="ic" aria-hidden="true" viewBox="0 0 24 24"><path d="M5 12h14m-6-6 6 6-6 6"/></svg>`;
        if (row.current) b.setAttribute('aria-current', 'page');
        b.onclick = () => { dialog.close(); row.go(); };
        list.append(b);
      }
    }
    if (!list.childElementCount) list.innerHTML = '<p class="none" role="status">Nenhum resultado. Tente outro nome.</p>';
  }
  $('#jump-open').onclick = () => {
    query.value = ''; draw(); dialog.showModal(); list.scrollTop = 0; query.focus();
  };
  $('#jump-close').onclick = () => dialog.close();
  query.oninput = draw;
  dialog.onkeydown = e => {
    if (e.isComposing) return;
    const buttons = [...list.querySelectorAll('button')];
    if (e.key === 'Enter' && e.target === query) { e.preventDefault(); buttons[0]?.click(); }
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      const group = [query, ...buttons], dir = e.key === 'ArrowDown' ? 1 : -1;
      group[(Math.max(0, group.indexOf(e.target)) + dir + group.length) % group.length].focus();
    }
  };
  addEventListener('keydown', e => {
    if (!(e.metaKey || e.ctrlKey) || e.altKey || e.shiftKey || e.key.toLowerCase() !== 'k' || e.isComposing) return;
    if (document.querySelector('dialog[open]') || e.target.isContentEditable) return;
    e.preventDefault(); $('#jump-open').click();
  });
})();
