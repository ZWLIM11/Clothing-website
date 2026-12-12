const zoom = document.querySelector('.sample-zoom');
if (zoom?.showModal) {
  document.querySelectorAll('.technique-card').forEach(card => {
    const button = card.querySelector('.magnify');
    button.hidden = false;
    button.addEventListener('click', () => {
      zoom.querySelector('.sample').className = card.querySelector('.sample').className;
      zoom.querySelector('h3').textContent = card.querySelector('h3').textContent;
      zoom.querySelector('p').textContent = card.querySelector('p').textContent;
      zoom.querySelector('a').href = card.querySelector('a').href;
      zoom.showModal();
    });
  });
  zoom.addEventListener('click', e => {
    if (e.target === zoom) zoom.close();
  });
}

const brief = document.querySelector('.brief-form');
if (brief) {
  const sample = document.querySelector('.brief-view .sample');
  const caption = document.querySelector('#brief-choice');
  const name = caption.textContent;
  const defaults = {
    'Corporate shirt':'item0.jpg', 'Collared T-shirt':'item1.jpg',
    'Round-neck T-shirt':'crew-shirt.webp', 'Worker jacket':'item3.jpg',
    'Drinkware':'item4.jpg','Bags':'item5.jpg','Stationery':'item6.jpg','Gift sets':'item7.jpg'
  };
  const photo = document.querySelector('.brief-view img');
  const original = photo.src;
  function reflect() {
    const {item, quantity, finish} = brief.elements;
    const selected = brief.querySelector('input:checked + .sample');
    sample.hidden = !selected || document.body.classList.contains('mg');
    if (selected) sample.className = selected.className;
    const src = defaults[item.value] ? '/static/' + defaults[item.value] : original;
    if (photo.getAttribute('src') !== src) photo.src = src;
    caption.textContent = [window.shopTranslate(item.value), finish.value === 'Discuss options' ? '' : window.shopTranslate(finish.value)]
      .filter(Boolean).join(' · ') || name;
    document.querySelector('#brief-quantity').textContent = quantity.value && quantity.validity.valid
      ? Number(quantity.value).toLocaleString('en-MY') + ' ' + window.shopTranslate(quantity.value === '1' ? 'unit' : 'units') : '';
  }
  brief.addEventListener('input', reflect);
  window.addEventListener('pageshow', reflect);
  reflect();
}
