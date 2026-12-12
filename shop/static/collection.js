(() => {
  const $=s=>document.querySelector(s);
  const tr=window.shopTranslate||((text)=>text);
  function setupBoard(){
    const check=$('.load-check');
    if(check){
      check.oninput=()=>{
        const [qty,days,rate]=[...check.querySelectorAll('input')].map(el=>el.validity.valid?el.valueAsNumber:NaN);
        const remaining=days*rate-qty-Number(check.dataset.workload);
        check.querySelector('output').textContent=Number.isFinite(remaining)?
          (remaining<0?(-remaining)+' units over capacity · allow '+Math.ceil(-remaining/rate)+' more working days':remaining+' units of spare capacity'):'Enter whole numbers within range.';
      };
      check.oninput();
    }
    const dialog=$('#reschedule');
    if(!dialog)return;
    function schedule(card,date){
      const form=dialog.querySelector('form');
      dialog.querySelector('[data-title]').textContent=card.querySelector('a').textContent;
      form.setAttribute('action','/order/'+card.dataset.plan+'/update/');
      for(const field of ['slot','version','sample'])form.elements[field].value=card.dataset[field];
      form.elements.promised.value=date||card.dataset.date;
      dialog.showModal();
    }
    dialog.querySelector('[data-cancel]').onclick=()=>dialog.close();
    let current;
    for(const card of document.querySelectorAll('[data-plan]')){
      card.querySelector('[data-book]').onclick=()=>schedule(card);
      card.ondragstart=e=>{current=card;e.dataTransfer.setData('text/plain',card.dataset.plan);};
      card.ondragend=()=>{current=null;document.querySelectorAll('.drop-day').forEach(el=>el.classList.remove('drop-day'));};
    }
    for(const day of document.querySelectorAll('[data-day]')){
      day.ondragover=e=>{if(current){e.preventDefault();day.classList.add('drop-day');}};
      day.ondragleave=()=>day.classList.remove('drop-day');
      day.ondrop=e=>{if(current){e.preventDefault();schedule(current,day.dataset.day);}};
    }
  }
  setupBoard();document.addEventListener('desk-updated',setupBoard);
  const calm=matchMedia('(prefers-reduced-motion:reduce)');
  document.addEventListener('submit',e=>{
    if(e.target.getAttribute('action')!=='/logout/')return;
    try{
      Object.keys(sessionStorage).filter(key=>/^(compare-designs-|preview-|round-|new-size-round|practice-v1-)/.test(key))
        .forEach(key=>sessionStorage.removeItem(key));
    }catch{}
  });
  const copy=$('.live-copy');
  if(copy){
    const form=$('#id_headline').form;
    const preview=()=>{
      const cy=document.body.classList.contains('cy');
      copy.dataset.accent=form.elements.accent.value;
      copy.querySelector('span').textContent=form.elements.headline.value||(cy?'Your team,':'A gift');
      copy.querySelector('em').textContent=form.elements.subheading.value||(cy?'in uniform.':'with your mark.');
      copy.querySelector('.intro').textContent=form.elements.introduction.value||'Default introduction';
    };
    form.oninput=preview;preview();
  }
  const elapsed=$('.elapsed');
  if(elapsed){
    const start=Date.parse(elapsed.dataset.started);
    function tick(){
      const secs=Math.max(0,Math.floor((Date.now()-start)/1000));
      elapsed.textContent=[Math.floor(secs/3600),Math.floor(secs%3600/60),secs%60].map(n=>String(n).padStart(2,'0')).join(' : ');
    }
    tick();setInterval(tick,1000);
  }
  const photo=$('.campaign .try-photo');
  if(photo && matchMedia('(hover:hover) and (pointer:fine)').matches){
    const clear=()=>photo.style.transform='';
    photo.addEventListener('pointerleave',clear);
    photo.addEventListener('pointermove',e=>{
      if(calm.matches || photo.querySelector('.drag-mark,.zoomed,.rotate-stage:not([hidden])'))return clear();
      const b=photo.getBoundingClientRect();
      const x=(e.clientX-b.left)/b.width-.5,y=(e.clientY-b.top)/b.height-.5;
      photo.style.transform='perspective(1150px) rotateY('+x*5+'deg) rotateX('+(-y*5)+'deg)';
    });
  }
  const chest=$('#flat-chest');
  if(chest){
    const widths={S:48,M:51,L:54,XL:57,'2XL':60};
    const chart=[];
    for(const size of document.querySelectorAll('.size-panel input.size')){
      const key=size.name.slice(5);
      if(!Object.hasOwn(widths,key))continue;
      const el=document.createElement('span');
      el.textContent=key+' · '+widths[key]+' cm';$('.fit-samples').append(el);
      chart.push({key,width:widths[key],el});
    }
    chart.sort((a,b)=>a.width-b.width);
    if(!chart.length)chest.closest('details').hidden=true;
    else chest.oninput=()=>{
      const n=chest.valueAsNumber;
      const suggestion=chart.find(row=>n<=row.width);
      const valid=!!suggestion&&n>=chart[0].width-3;
      chart.forEach(row=>row.el.classList.toggle('pick',valid&&suggestion===row));
      $('#fit-advice').textContent=!chest.value?'':valid?tr('Suggested sample size')+' · '+suggestion.key:tr('Ask Sales for a fitting sample.');
    };
  }
  const ribbon=$('#ribbon');
  if(ribbon){
    const box=$('.sleeve-sample'),toggle=$('.unwrap');
    const set=open=>{
      box.classList.toggle('untied',open);
      toggle.setAttribute('aria-pressed',String(open));
      toggle.textContent=open?tr('Wrap again'):tr('Unwrap');
    };
    ribbon.onchange=()=>{
      set(false);box.dataset.ribbon=ribbon.value;
      toggle.disabled=ribbon.selectedIndex===0;
    };
    toggle.onclick=()=>set(!box.classList.contains('untied'));
    ribbon.onchange();
  }
  const live=$('.quote-page .quote-item');
  if(live&&!calm.matches)live.animate([{transform:'translateY(-12px)',opacity:.35},{transform:'none',opacity:1}],{duration:340,easing:'ease-out'});
  const pick=$('.smart-pick');
  if(pick){
    const data=JSON.parse($('#studio-items').textContent);
    function suggest(){
      const {use,qty,budget}=pick.elements;
      const count=qty.valueAsNumber,limit=budget.value?budget.valueAsNumber*100:Infinity;
      const matches=[];
      if(qty.validity.valid&&budget.validity.valid)for(const item of data){
        if(count<item.minimum||use.value&&!item.uses.includes(use.value))continue;
        const tier=Object.keys(item.tiers).map(Number).filter(n=>n<=count).sort((a,b)=>b-a)[0];
        const price=item.tiers[tier]??item.price;
        if(price<=limit)matches.push({item,price});
      }
      const result=$('.smart-result');
      result.replaceChildren();
      if(!matches.length){result.textContent=tr('Try a different finish, use case or budget.');return;}
      const {item,price}=matches.sort((a,b)=>a.price-b.price)[0];
      const link=document.createElement('a'),img=new Image(),copy=document.createElement('span');
      img.alt='';img.src=item.photo;
      link.href='/product/'+item.id+'/?qty='+count;
      copy.textContent=tr(item.name)+' · RM '+(price/100).toFixed(2)+' '+tr('each')+' ↗';
      link.append(img,copy);result.append(link);
    }
    pick.addEventListener('input',suggest);suggest();
  }
})();
