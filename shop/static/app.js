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
