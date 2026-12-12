function initBoard(restore) {
  // Chart links work as server-side filters too. Preview in place on an ordinary click.
  const board = document.querySelector('[data-board]');
  const segments = [...board.querySelectorAll('[data-segment]')];
  const previews = [...board.querySelectorAll('[data-preview]')];
  const slices = [...board.querySelectorAll('[data-slice]')];

  function highlight(key) {
    for (const slice of slices) slice.classList.toggle('lit', slice.dataset.slice === key);
  }
  function selectedKey() {
    return segments.find(link => link.hasAttribute('aria-current'))?.dataset.segment || '';
  }
  function preview(key, scroll = true) {
    for (const link of segments) {
      if (key && link.dataset.segment === key) link.setAttribute('aria-current', 'true');
      else link.removeAttribute('aria-current');
    }
    for (const panel of previews) panel.hidden = panel.dataset.preview !== key;
    highlight(key);
    const panel = previews.find(p => !p.hidden);
    if (scroll && panel.getBoundingClientRect().top > innerHeight - 100) {
      panel.scrollIntoView({block: 'center'});
    }
  }
  for (const link of segments) {
    link.addEventListener('click', event => {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      preview(link.dataset.segment === selectedKey() ? '' : link.dataset.segment);
    });
    link.addEventListener('pointerenter', () => highlight(link.dataset.segment));
    link.addEventListener('pointerleave', () => highlight(selectedKey()));
    link.addEventListener('focus', () => highlight(link.dataset.segment));
    link.addEventListener('blur', () => highlight(selectedKey()));
  }
  for (const slice of slices) {
    const link = segments.find(a => a.dataset.segment === slice.dataset.slice);
    slice.addEventListener('click', () => link.click());
    slice.addEventListener('pointerenter', () => {
      highlight(slice.dataset.slice);
      link.classList.add('lit');
    });
    slice.addEventListener('pointerleave', () => {
      highlight(selectedKey());
      link.classList.remove('lit');
    });
  }
  if (restore !== undefined && previews.some(el => el.dataset.preview === restore)) {
    preview(restore, false);
  } else highlight(selectedKey());

  for (const search of document.querySelectorAll('[data-search]')) {
    const records = [...document.querySelectorAll(search.dataset.search)];
    if (!records.length) continue;
    search.closest('label').hidden = false;
    const result = document.createElement('small');
    result.setAttribute('role', 'status');
    search.closest('label').after(result);
    search.addEventListener('input', () => {
      const query = search.value.trim().toLowerCase();
      for (const record of records) record.hidden = !record.textContent.toLowerCase().includes(query);
      result.textContent = query ? records.filter(r => !r.hidden).length + ' matches' : '';
    });
  }
  const inventoryLink = document.querySelector('a[href="#stock-list"]');
  if (inventoryLink) inventoryLink.addEventListener('click', () => {
    document.querySelector('#stock-list').open = true;
  });

}
initBoard();
