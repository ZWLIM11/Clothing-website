const product=document.querySelector('#configure'),quote=document.querySelector('#pricing');
const rm=n=>new Intl.NumberFormat('en-MY',{style:'currency',currency:'MYR'}).format(n);
function refresh(){
 if(product){
  const tr=window.shopTranslate || (v=>v);
  const qty=Number(product.elements.qty.value),sizes=[...product.querySelectorAll('.size')];
  const tiers=[...product.querySelectorAll('[data-tier]')].filter(x=>Number(x.dataset.tier)<=qty).sort((a,b)=>Number(b.dataset.tier)-Number(a.dataset.tier));
  document.querySelector('#estimate').textContent=tr('Starting estimate')+' · '+rm(qty*Number(tiers[0]?.dataset.unit||product.dataset.price)/100);
  if(sizes.length){const diff=qty-sizes.reduce((a,i)=>a+Number(i.value),0);document.querySelector('#count').textContent=diff===0?tr('All sizes allocated'):diff>0?tr('Allocate')+' '+diff+' '+tr('more units'):tr('Remove')+' '+(-diff)+' '+tr('units')}
 }
 if(quote){
  let total=0;
  for(const input of quote.querySelectorAll('input[type=number]:not([name=cost])'))total+=Math.round(Number(input.value)*100)*Number(input.dataset.qty||1)*(input.name==='discount'?-1:1);
  document.querySelector('#sum').textContent='Quotation total · '+rm(total/100);
 }
}
document.addEventListener('input',refresh);refresh();

const followup = document.querySelector('details#followup');
if (followup && location.hash === '#followup') followup.open = true;

const catalogueFilters = document.querySelector('[data-mobile-filters]');
if (catalogueFilters) {
  const narrowScreen = window.matchMedia('(max-width: 740px)');
  catalogueFilters.open = !narrowScreen.matches;
  narrowScreen.addEventListener('change', (event) => {
    catalogueFilters.open = !event.matches;
  });
}

// Without scripting the links stay expanded. Only collapse them on compact layouts.
const menuTrigger = document.querySelector('.menu-trigger');
if (menuTrigger) {
  const panel = document.getElementById(menuTrigger.getAttribute('aria-controls'));
  const compact = matchMedia(panel.id === 'team-links' ? '(max-width: 740px)' : '(max-width: 1320px)');
  function setMenu(open) {
    menuTrigger.setAttribute('aria-expanded', String(open));
    panel.inert = compact.matches && !open;
  }
  function sizeMenu() {
    menuTrigger.hidden = !compact.matches;
    setMenu(compact.matches && panel.contains(document.activeElement));
  }
  sizeMenu();
  compact.addEventListener('change', sizeMenu);
  menuTrigger.addEventListener('click', () => setMenu(panel.inert));
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && compact.matches && !panel.inert) {
      setMenu(false);
      menuTrigger.focus();
    }
  });
  document.addEventListener('click', event => {
    if (!panel.inert && compact.matches && !menuTrigger.contains(event.target) && !panel.contains(event.target)) {
      setMenu(false);
    }
  });
}

// Reveal once on entry. Initial content, anchor destinations and keyboard focus stay ready to use.
const motion = matchMedia('(prefers-reduced-motion: no-preference)');
if ('IntersectionObserver' in window && motion.matches) {
  const offscreen = new WeakSet();
  const observer = new IntersectionObserver(entries => {
    let step = 0;
    for (const {target, isIntersecting} of entries) {
      if (!isIntersecting) {
        offscreen.add(target);
        continue;
      }
      observer.unobserve(target);
      if (offscreen.has(target) && !target.matches(':focus-within, :target')) {
        target.style.setProperty('--entry-delay', Math.min(3, step++) * 45 + 'ms');
        target.classList.add('enter-view');
      }
    }
  });
  function observeEntries(root) {
    observer.disconnect();
    if (!motion.matches) return;
    root.querySelectorAll([
      '.uniform-paths-heading', '.range-browser', '.uniform-bespoke', '.category-card',
      '.catalogue-section > .catalogue-heading', '.depth-card', '.steps > div',
      '.technique-card', '.branch-card', '.project-item', '.quote-item', '.production-load',
      '.queue-box .job', '.order-columns > div > .box', '.brief-checklist'
    ].join(',')).forEach(item => observer.observe(item));
  }
  observeEntries(document);
  document.addEventListener('desk-updated', event => observeEntries(event.target));
  function finishEntry(event) {
    const item = event.target.closest('.enter-view');
    if (!item || (event.type !== 'focusin' && event.animationName !== 'enter-view')) return;
    item.classList.remove('enter-view');
    item.style.removeProperty('--entry-delay');
  }
  document.addEventListener('animationend', finishEntry);
  document.addEventListener('animationcancel', finishEntry);
  document.addEventListener('focusin', finishEntry);
  motion.addEventListener('change', () => observer.disconnect(), { once: true });
}

const depthMotion = window.matchMedia('(prefers-reduced-motion: no-preference) and (hover: hover) and (pointer: fine)');
function bindDepth(root) {
  const depthSurfaces = root.querySelectorAll(
    '[data-depth], .depth-card, :is(button, .btn):not(.link, :disabled)'
  );
  for (const surface of depthSurfaces) {
    if (surface.matches('button, .btn, .depth-card')) {
      surface.addEventListener('pointerdown', (event) => {
        if (event.pointerType !== 'mouse') surface.dataset.pressing = '';
      });
      for (const event of ['pointerup', 'pointercancel', 'pointerleave']) {
        surface.addEventListener(event, () => { delete surface.dataset.pressing; });
      }
    }
    let frame = 0;
    surface.addEventListener('pointermove', (event) => {
      if (!depthMotion.matches || event.pointerType !== 'mouse') return;
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        const bounds = surface.getBoundingClientRect();
        const x = Math.max(0, Math.min(1, (event.clientX - bounds.left) / bounds.width));
        const y = Math.max(0, Math.min(1, (event.clientY - bounds.top) / bounds.height));
        surface.style.setProperty('--rx', (5 - 10 * y) + 'deg');
        surface.style.setProperty('--ry', (10 * x - 5) + 'deg');
        surface.style.setProperty('--ix', (5 - 10 * x) + 'px');
        surface.style.setProperty('--iy', (5 - 10 * y) + 'px');
        surface.style.setProperty('--mx', (x * 100) + '%');
        surface.style.setProperty('--my', (y * 100) + '%');
      });
    }, { passive: true });
    function clearDepth() {
      cancelAnimationFrame(frame);
      for (const key of ['--rx', '--ry', '--ix', '--iy', '--mx', '--my']) surface.style.removeProperty(key);
    }
    surface.addEventListener('pointerleave', clearDepth);
    surface.addEventListener('pointercancel', clearDepth);
  }

}
bindDepth(document);
document.addEventListener('desk-updated', event => bindDepth(event.target));
