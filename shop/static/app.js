const product=document.querySelector('#configure'),quote=document.querySelector('#pricing');
const rm=n=>new Intl.NumberFormat('en-MY',{style:'currency',currency:'MYR'}).format(n);
function refresh(){
 if(product){
  const qty=Number(product.elements.qty.value),sizes=[...product.querySelectorAll('.size')];
  const tiers=[...product.querySelectorAll('[data-tier]')].filter(x=>Number(x.dataset.tier)<=qty).sort((a,b)=>Number(b.dataset.tier)-Number(a.dataset.tier));
  document.querySelector('#estimate').textContent='Starting estimate · '+rm(qty*Number(tiers[0]?.dataset.unit||product.dataset.price)/100);
  if(sizes.length){const diff=qty-sizes.reduce((a,i)=>a+Number(i.value),0);document.querySelector('#count').textContent=diff===0?'All sizes allocated':diff>0?'Allocate '+diff+' more units':'Remove '+(-diff)+' units'}
 }
 if(quote){
  let total=0;
  for(const input of quote.querySelectorAll('input[type=number]:not([name=cost])'))total+=Math.round(Number(input.value)*100)*Number(input.dataset.qty||1)*(input.name==='discount'?-1:1);
  document.querySelector('#sum').textContent='Quotation total · '+rm(total/100);
 }
}
document.addEventListener('input',refresh);refresh();

const catalogueFilters = document.querySelector('[data-mobile-filters]');
if (catalogueFilters) {
  const narrowScreen = window.matchMedia('(max-width: 740px)');
  catalogueFilters.open = !narrowScreen.matches;
  narrowScreen.addEventListener('change', (event) => {
    catalogueFilters.open = !event.matches;
  });
}

const depthMotion = window.matchMedia('(prefers-reduced-motion: no-preference) and (hover: hover) and (pointer: fine)');
const depthSurfaces = document.querySelectorAll(
  '[data-depth], .product-card, :is(button, .btn):not(.link, :disabled)'
);
for (const surface of depthSurfaces) {
  if (surface.matches('button, .btn')) {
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
  surface.addEventListener('pointerleave', () => {
    cancelAnimationFrame(frame);
    for (const key of ['--rx', '--ry', '--ix', '--iy', '--mx', '--my']) surface.style.removeProperty(key);
  });
}
