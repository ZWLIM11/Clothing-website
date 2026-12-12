(() => {
  const $ = (sel, el = document) => el.querySelector(sel);
  const $$ = (sel, el = document) => [...el.querySelectorAll(sel)];
  const strings = JSON.parse($('#store-language')?.textContent || '{}');
  const t = window.shopTranslate = key => Object.hasOwn(strings,key) ? strings[key] : key;
  const rm = sen => 'RM ' + (sen / 100).toLocaleString('en-MY',{minimumFractionDigits:sen%100?2:0,maximumFractionDigits:2});
  const price = (item,n) => {
    const threshold = Object.keys(item.tiers).map(Number).filter(i => i<=n).sort((a,b)=>b-a)[0];
    return Number(item.tiers[threshold] ?? item.price);
  };
  $('.shop-language select')?.addEventListener('change', event => event.target.form.requestSubmit());

  // No connection to Google until a public ID exists AND the visitor opts in.
  const consent = $('.measure');
  if (consent) {
    const id = consent.dataset.ga, key = 'store-analytics-' + id;
    let active = false;
    function decide(choice,remember) {
      if (remember) try { localStorage.setItem(key,choice); } catch {}
      consent.hidden = Boolean(choice);
      $('#ga-edit').hidden = !choice;
      window['ga-disable-'+id] = choice !== 'yes';
      if (choice !== 'yes' || active) return;
      active = true;
      const script = document.createElement('script');
      script.src = 'https://www.googletagmanager.com/gtag/js?id='+id;
      script.referrerPolicy = 'no-referrer';
      window.dataLayer = window.dataLayer || [];
      function gtag(){ window.dataLayer.push(arguments); }
      gtag('js',new Date());
      gtag('config',id,{page_location:location.origin+location.pathname,page_referrer:'',
        allow_google_signals:false,allow_ad_personalization_signals:false,send_page_view:false});
      gtag('event','page_view');
      document.head.append(script);
      document.addEventListener('click',e=>{
        const link=e.target.closest('[data-chat],#configure-item,#brief-export,.try-3d');
        if(link && !window['ga-disable-'+id]) gtag('event',link.matches('[data-chat]')?'contact_click':
          link.matches('.try-3d')?'preview_3d':link.id.replace('-','_'),{store:document.body.dataset.shop});
      });
    }
    $('#ga-edit').onclick = () => { consent.hidden=false; $('#ga-no').focus(); };
    $('#ga-yes').onclick = () => decide('yes',true);
    $('#ga-no').onclick = () => decide('no',true);
    try { decide(localStorage.getItem(key)); } catch { decide(null); }
  }

  const kit=$('.kit-build');
  if (kit) {
    const cards=$$('.kit-card').map(card => ({
      card,check:$('input',card),price:+card.dataset.price,min:+card.dataset.min,
      tiers:Object.fromEntries($$('[data-level]',card).map(el=>[el.dataset.level,el.dataset.tierPrice]))
    }));
    function calculate(){
      const n=+kit.elements.qty.value, limit=+kit.elements.budget.value * 100;
      const selected=cards.filter(item=>item.check.checked);
      const total=selected.reduce((sum,item)=>sum+price(item,n),0);
      const min=Math.max(1,...selected.map(i=>i.min));
      for(const item of cards) {
        item.card.classList.toggle('picked',item.check.checked);
        $$('select',item.card).forEach(s=>s.disabled=!item.check.checked);
      }
      const reason=selected.length===0 || selected.length>6 ? t('Choose one to six items') :
        n<min ? t('Minimum')+' '+min : limit<total ? t('Over budget by')+' '+rm(total-limit) : '';
      $('.kit-box').replaceChildren(...selected.map(i=>$('img',i.card).cloneNode()));
      $('.kit-amount').textContent=[rm(total)+' '+t('each'),rm(total*n)+' '+t('total'),reason].filter(Boolean).join(' · ');
      $('progress',kit).value=Math.min(100,100*total/Math.max(limit,1));
      kit.classList.toggle('over',limit<total);
      $('button.primary',kit).disabled=!!reason;
    }
    kit.addEventListener('input',calculate);
    window.addEventListener('pageshow',calculate);
    calculate();
  }
  const studio=$('[data-studio]');
  if(!studio) return;
  const items=JSON.parse($('#studio-items').textContent);
  const board=$('.artboard'), layer=$('.brand-overlay'), compare=$('.try-compare input');
  const qty=$('#preview-units') || $('#configure [name=qty]'), name=$('#imprint');
  const finish=$('#configure [name=finish]'), colour=$('#configure [name=colour]');
  const upload=$('#try-logo'), button=$('.upload-logo'), status=$('#logo-status');
  const label=button.textContent, hint=status.textContent;
  const next=$('#configure-item'), thumbs=$$('.try-models button');
  const turn=$('.try-3d'), stage=$('.rotate-stage'), tools=$('.model-tools'), angle=$('input',tools);
  const zoom=$('.try-zoom'), note=$('.art-note'), noteDefault=note.textContent;
  const reduce=matchMedia('(prefers-reduced-motion: reduce)');
  const points=[[[299,348,98,-2],[501,285,55,-3]],[[390,202,103,-2]],[[396,173,88,1]],[[421,145,95,1]],
    [[312,331,127,0]],[[313,426,176,-2]],[[283,345,152,-1]],[[397,216,164,12],[224,390,59,13],[370,437,113,13]]];
  let index=0, item=items[0], logo=null, model=null, spin=0, lid=0, open=false;
  const plain=()=>finish?.value==='Plain';
  const controls=Object.fromEntries($$('.placement input').map(el=>[el.name,el]));
  const settings=()=>Object.fromEntries(Object.entries(controls).map(([key,el])=>[key,+el.value]));
  const tailor=()=>Object.fromEntries($$('.tailor-options select').map(el=>[el.name,el.value]));
  const restore=values=>{for(const [key,field] of Object.entries(controls))field.value=values?.[key]??(key==='scale'?100:0);};
  const move=$('.move-mark'),panel=$('.placement'),lift=$('.inspect-kit');
  let lifted=0, liftFrame;
  function adjust(enable){
    panel.hidden=!enable;
    move.setAttribute('aria-pressed',String(enable));
    board.classList.toggle('drag-mark',enable);
    if(enable){
      board.classList.remove('zoomed');zoom.setAttribute('aria-pressed','false');
      compare.value=100;reveal();
    }
  }
  move.onclick=()=>adjust(panel.hidden);
  $('.reset-mark').onclick=()=>{restore();draw();};
  panel.oninput=()=>draw();
  let drag;
  board.onpointerdown=e=>{
    if(panel.hidden)return;
    board.setPointerCapture(e.pointerId);
    drag={x:e.clientX,y:e.clientY,...settings()};
  };
  board.onpointermove=e=>{
    if(!board.hasPointerCapture(e.pointerId)||!drag)return;
    const scale=623/board.getBoundingClientRect().width;
    controls.dx.value=drag.dx+(e.clientX-drag.x)*scale;
    controls.dy.value=drag.dy+(e.clientY-drag.y)*scale;
    draw();
  };
  function placement(){
    const id=Number(item.model.slice(4));
    const {dx,dy,angle,scale}=settings();
    const base=item.model?points[id]:[[311,311,154,0]];
    return base.map(([x,y,w,a])=>[x+dx*w/base[0][2],y+dy*w/base[0][2],w*scale/100,a+angle]);
  }
  async function snapshot(){
      const canvas=document.createElement('canvas');
      canvas.width=1246;canvas.height=1330;
      const ctx=canvas.getContext('2d');ctx.scale(2,2);
      ctx.fillStyle='#142b42';ctx.fillRect(0,0,623,665);
      if(model){
        render();ctx.drawImage($('canvas',stage),0,0,623,623);
      }else{
        const photo=new Image();photo.src=shot();await photo.decode();
        const factor=623/Math.max(photo.width,photo.height);
        ctx.drawImage(photo,(623-photo.width*factor)/2,(623-photo.height*factor)/2,photo.width*factor,photo.height*factor);
        if(art())for(const [x,y,w,deg] of placement()){
          ctx.save();ctx.translate(x,y);ctx.rotate(deg*Math.PI/180);
          if(logo){
            const ratio=Math.min(w/logo.width,w*.48/logo.height);
            ctx.drawImage(logo,-logo.width*ratio/2,-logo.height*ratio/2,logo.width*ratio,logo.height*ratio);
          }else{
            ctx.textAlign='center';ctx.textBaseline='middle';
            ctx.font='bold '+Math.min(w*.24,w/(Array.from(art()).length*.73))+'px "DM Sans", sans-serif';
            ctx.fillStyle=$('text',layer).getAttribute('fill');ctx.fillText(art(),0,0,w);
          }
          ctx.restore();
        }
      }
      ctx.fillStyle='white';ctx.font='bold 14px sans-serif';
      ctx.fillText((item.brand==='cy'?'CY Uniform':'Memoire Gift')+'   /   '+item.sku+'   ·   '+t('Illustrative sample'),16,649,590);
      return canvas;
  }
  $('.save-mock').onclick=async()=>{
    try{
      const canvas=await snapshot();
      const anchor=document.createElement('a');
      anchor.download=item.sku+'-preview.png';anchor.href=canvas.toDataURL();anchor.click();
    }catch{note.textContent=t('Preview unavailable. Try again.');}
  };
  const compareRoom=$('.compare-room'), compareGrid=$('.compare-grid');
  const designKey='compare-designs-'+item.brand;
  let library=[];
  try{
    const data=JSON.parse(sessionStorage.getItem(designKey));
    if(Array.isArray(data))library=data.filter(d=>d && Number.isSafeInteger(d.id) &&
      typeof d.preview==='string' && d.preview.startsWith('data:image/jpeg;base64,')).slice(0,3);
  }catch{}
  function paintLibrary(){
    compareGrid.replaceChildren();
    $('[data-design-total]').textContent=library.length?'('+library.length+')':'';
    $('.keep-design').disabled=library.length>=3;
    $('.compare-status').textContent=library.length===3?t('Remove a design to make space.'):'';
    library.forEach((d,i)=>{
      const card=document.createElement('article'), image=new Image();
      image.src=d.preview;image.alt=d.title;
      const title=document.createElement('strong'),spec=document.createElement('small');
      title.textContent=t(d.title);
      spec.textContent=[d.qty+' × '+rm(d.price), ...Object.values(d.options||{}).filter(s=>s!=='Original').map(t)].join(' · ');
      const use=document.createElement('a'),remove=document.createElement('button');
      use.href='/product/'+d.id+'/?qty='+encodeURIComponent(d.qty)+'&design='+i;
      use.textContent=t('Customise')+' →';
      remove.type='button';remove.textContent=t('Remove');remove.onclick=()=>{
        library.splice(i,1);storeDesigns();
      };
      card.append(image,title,spec,use,remove);compareGrid.append(card);
    });
  }
  function storeDesigns(){
    paintLibrary();
    try{sessionStorage.setItem(designKey,JSON.stringify(library));}
    catch{$('.compare-status').textContent=t('Browser storage unavailable.');}
  }
  $('.design-save').onclick=()=>{paintLibrary();compareRoom.showModal();};
  $$('.room-close').forEach(btn=>btn.onclick=()=>compareRoom.close());
  $('.keep-design').onclick=async e=>{
    if(library.length>=3)return;
    if(!qty.checkValidity()){compareRoom.close();qty.reportValidity();return;}
    const save=e.currentTarget;
    save.disabled=true;
    try{
      const canvas=await snapshot(),thumb=document.createElement('canvas');
      thumb.width=470;thumb.height=502;
      thumb.getContext('2d').drawImage(canvas,0,0,470,502);
      const options=next?{}:Object.fromEntries($$('#configure select').map(el=>[el.name,el.value]));
      library.push({id:item.id,title:item.name,qty:+qty.value,price:price(item,+qty.value),options,
        mark:logo?'':name.value,position:settings(),preview:thumb.toDataURL('image/jpeg',.9)});
      storeDesigns();
    }catch{$('.compare-status').textContent=t('Preview unavailable. Try again.');}
    finally{save.disabled=library.length>=3;}
  };
  paintLibrary();
  const art=()=> plain() ? '' : logo || name.value.trim() || 'LUMERA';
  const shot=()=>item.model==='item0'?'/static/cy.jpg':item.model==='item7'?'/static/mg.jpg':item.photo;

  function reveal(){
    const right=100-Number(compare.value);
    layer.style.clipPath='inset(0 '+right+'% 0 0)';
    $('.try-photo').style.setProperty('--reveal',compare.value+'%');
    $('.try-photo').classList.toggle('comparing',right>0 && right<100);
  }
  function draw(){
    layer.replaceChildren();
    const id=Number(item.model.slice(4));
    const placements=placement();
    const mark=art();
    if(mark) for (const [x,y,w,rotate] of placements){
      const el=document.createElementNS(board.namespaceURI,logo?'image':'text');
      el.setAttribute('transform','translate('+x+' '+y+') rotate('+rotate+')');
      if(logo){
        Object.entries({href:logo.src,x:-w/2,y:-w*.24,width:w,height:w*.48}).forEach(([k,v])=>el.setAttribute(k,v));
      }else{
        el.setAttribute('text-anchor','middle');
        el.setAttribute('dominant-baseline','central');
        el.setAttribute('font-size',Math.min(w*.24,w/(Array.from(mark).length*.73)));
        el.setAttribute('fill',[2,4,5].includes(id)?'#162b40':'#fff0c9');
        el.textContent=mark;
      }
      layer.append(el);
    }
    const [x,y]=placements[0];
    board.style.transformOrigin=x/6.23+'% '+y/6.23+'%';
    compare.disabled=!mark;
    name.disabled=plain() || !!logo;
    button.disabled=plain();
    status.textContent=plain()?t('Select a branding finish to preview your design.'):logo?t('Preview only. Attach your logo with your quote.'):hint;
    button.textContent=logo?t('Remove logo'):label;
    move.disabled=!mark;
    if(!mark)adjust(false);
    model?.decorate(mark,colour?.value,{...settings(),...tailor()});
    if(model)render();
    reveal();
  }
  function quote(){
    const n=Number(qty.value), unit=price(item,n);
    const valid=qty.validity.valid;
    if(next) {
      next.href='/product/'+item.id+'/?qty='+n;
      $('#try-unit').textContent=valid?rm(unit)+' '+t('each'):t('Minimum')+' '+item.minimum;
      $('#try-total').textContent=valid?rm(unit*n):'—';
      $('#brief-export').disabled=!valid;
    }
    $$('.quantity-choices button').forEach(btn=>btn.setAttribute('aria-pressed',String(+btn.value===n)));
    const message=[document.body.dataset.greeting+t('Please quote for')+' '+(valid?n+' × ':'')+item.name+' ('+item.sku+')',
      colour?.value,finish?.value].filter(Boolean).join(' · ');
    $('[data-chat]').href='https://wa.me/'+document.body.dataset.whatsapp+'?text='+encodeURIComponent(message);
  }
  function showPhoto(){
    cancelAnimationFrame(spin);
    cancelAnimationFrame(liftFrame);lifted=0;lift.hidden=true;move.hidden=false;
    turn.setAttribute('aria-pressed','false');
    zoom.hidden=false;
    stage.hidden=tools.hidden=true;
    board.hidden=false;
    board.style.visibility='visible';
    $('.try-compare').hidden=false;
    model?.dispose();
    model=null;
    note.textContent=noteDefault;
  }
  function select(i){
    showPhoto();
    if(index!==i)restore();
    index=(i+items.length)%items.length; item=items[index];
    turn.hidden=!item.model;
    board.classList.remove('zoomed');
    zoom.setAttribute('aria-pressed','false');
    board.setAttribute('aria-label',t(item.name));
    $('image',board).setAttribute('href',shot());
    if(!reduce.matches) board.animate([{opacity:.45},{opacity:1}],{duration:330});
    $('.try-photo strong').textContent=t(item.name);
    $('.shot-number').textContent=items.length>1?[index+1,items.length].map(n=>String(n).padStart(2,'0')).join(' / '):item.sku;
    thumbs.forEach((btn,k)=>btn.setAttribute('aria-pressed',String(index===k)));
    qty.min=item.minimum;
    if(next && +qty.value<item.minimum) qty.value=item.minimum;
    compare.value=100;
    draw(); quote();
  }
  thumbs.forEach((btn,k)=>btn.onclick=()=>select(k));
  $$('.try-turn button').forEach((btn,k)=>btn.onclick=()=>select(index+(k?1:-1)));
  zoom.onclick=()=>{
    adjust(false);
    zoom.setAttribute('aria-pressed',String(board.classList.toggle('zoomed')));
    compare.value=100; reveal();
  };
  compare.oninput=()=>{ board.classList.remove('zoomed');zoom.setAttribute('aria-pressed','false');reveal(); };
  qty.addEventListener('input',quote);
  name.addEventListener('input',()=>{compare.value=100;draw();});
  for(const field of [colour,finish]) field?.addEventListener('change',()=>{draw();quote();});
  button.onclick=()=>{
    if(!logo) return upload.click();
    URL.revokeObjectURL(logo.src);logo=null;draw();
  };
  upload.onchange=async()=>{
    const file=upload.files[0]; upload.value='';
    if(!file) return;
    if(!['image/png','image/jpeg'].includes(file.type)||file.size>6000000) {
      status.textContent=t('Choose a PNG or JPEG up to 6 MB.');return;
    }
    const img=new Image(); img.src=URL.createObjectURL(file);
    try{
      await img.decode();
      if(!img.naturalWidth || img.naturalWidth*img.naturalHeight>16000000) throw Error();
      logo=img;compare.value=100;draw();
    }catch{URL.revokeObjectURL(img.src);status.textContent=t('Choose a smaller PNG or JPEG.');}
  };
  if(next){
    next.onclick=e=>{
      if(!qty.reportValidity()) {e.preventDefault();return;}
      try{sessionStorage.setItem('preview-'+item.id,JSON.stringify({name:logo?'':name.value,...settings()}));}catch{}
    };
    $('#brief-export').onclick=()=>{
      const n=+qty.value;
      const lines=[t(item.name)+' · '+item.sku, t('Quantity')+' '+n, rm(price(item,n))+' '+t('each'),
        rm(n*price(item,n))+' '+t('total'),t('Sample prices exclude branding, delivery and tax.'),
        logo?t('Attach your logo with your quote.'):name.value,location.origin+'/product/'+item.id+'/'];
      const file=document.createElement('a');
      file.href=URL.createObjectURL(new Blob([lines.join('\n')],{type:'text/plain;charset=utf-8'}));
      file.download='brief-'+item.sku+'.txt'; file.click();setTimeout(()=>URL.revokeObjectURL(file.href),3000);
    };
  }else if(new URLSearchParams(location.search).has('qty')) {
    const key='preview-'+item.id;
    try {
      const data=JSON.parse(sessionStorage.getItem(key));sessionStorage.removeItem(key);
      if(data&&!name.value){name.value=data.name||'';restore(data);}
    } catch {}
  }

  // Load WebGL and geometry only on demand. The photo is always available.
  const render=()=>model?.pose(Number(angle.value),lid,1,lifted);
  function rotate(degrees){angle.value=((degrees+540)%360)-180;render();}
  turn.onclick=async()=>{
    if(model) return showPhoto();
    const selected=item;
    turn.disabled=true;
    try{
      const {create}=await import('./models3d.js?v=cloth');
      if(selected!==item) return;
      model=create(stage,item.model);
      adjust(false);move.hidden=true;
      stage.hidden=tools.hidden=false;
      zoom.hidden=$('.try-compare').hidden=true;
      board.style.visibility='hidden';
      $('.try-photo').classList.remove('comparing');
      turn.setAttribute('aria-pressed','true');
      note.textContent=t('Illustrative 3D model. Drag to rotate.');
      angle.value=-18;lid=0;open=false;
      $('.open-lid').hidden=item.model!=='item7';
      $('.open-lid').textContent=t('Open box');
      draw();render();
    }catch{
      showPhoto();note.textContent=t('3D unavailable on this device. Use the photo preview.');
    }finally{turn.disabled=false;}
  };
  angle.oninput=()=>{cancelAnimationFrame(spin);render();};
  let px;
  stage.onpointerdown=e=>{cancelAnimationFrame(spin);stage.setPointerCapture(e.pointerId);px=e.clientX;};
  stage.onpointermove=e=>{
    if(!stage.hasPointerCapture(e.pointerId))return;
    rotate(+angle.value+(e.clientX-px)*.8);px=e.clientX;
  };
  function animate(degrees,target){
    cancelAnimationFrame(spin);
    const start=performance.now(),from=+angle.value,initial=lid;
    function frame(now){
      const f=reduce.matches?1:Math.min(1,(now-start)/(degrees?1450:840));
      const s=f*f*(3-2*f);
      lid=initial+(target-initial)*s;
      rotate(from+degrees*s);
      if(f<1) spin=requestAnimationFrame(frame);
    }
    spin=requestAnimationFrame(frame);
  }
  $('.turn-model').onclick=()=>animate(reduce.matches?45:360,+open);
  $('.open-lid').onclick=e=>{
    open=!open;lift.hidden=!open;cancelAnimationFrame(liftFrame);lifted=0;
    lift.textContent=t('Lift contents');
    e.target.textContent=t(open?'Close box':'Open box');animate(0,+open);
  };
  lift.onclick=()=>{
    cancelAnimationFrame(liftFrame);
    const initial=lifted,target=lifted>.5?0:1,start=performance.now();
    lift.textContent=t(target?'Pack contents':'Lift contents');
    function frame(now){
      const f=reduce.matches?1:Math.min(1,(now-start)/690);
      lifted=initial+(target-initial)*f*f*(3-2*f);render();
      if(f<1)liftFrame=requestAnimationFrame(frame);
    }
    liftFrame=requestAnimationFrame(frame);
  };
  for(const field of $$('.tailor-options select:not([name=weave]), #configure select[name=colour]')){
    field.addEventListener('change',()=>{
      if(!model && !turn.hidden)turn.click();
      else draw();
    });
  }
  if(!next){
    const presets=new Set([Math.max(item.minimum,25),...Object.keys(item.tiers).map(Number),50,100,250,500]);
    for(const n of [...presets].filter(n=>n>=item.minimum && n<=100000).slice(0,3).sort((a,b)=>a-b)){
      const preset=document.createElement('button'), amount=document.createElement('small');
      preset.type='button';preset.value=n;preset.textContent=n+' '+t('units');
      amount.textContent=rm(n*price(item,n));preset.append(amount);
      preset.onclick=()=>{qty.value=n;qty.dispatchEvent(new Event('input',{bubbles:true}));};
      $('.quantity-choices').append(preset);
    }
  }
  if(!next && $('#collect-team')){
    const form=$('#configure');
    const team=new URLSearchParams(location.search).get('team');
    if(team && !form.querySelector('.errorlist') && !$('.notice.error')){
      try{
        const draft=JSON.parse(sessionStorage.getItem('round-'+team));
        if(draft && draft.id===item.id){
          for(const field of $$('select',form)){
            if([...field.options].some(o=>o.value===draft[field.name]))field.value=draft[field.name];
          }
          name.value=draft.name||'';
          form.elements.sample_request.checked=!!draft.sample;
          restore(draft);
        }
      }catch{}
    }
    $('#collect-team form[action]').addEventListener('submit',()=>{
      const draft={id:item.id,name:logo?'':name.value,...settings(),sample:form.elements.sample_request.checked};
      for(const field of $$('select',form))draft[field.name]=field.value;
      try{sessionStorage.setItem('new-size-round',JSON.stringify(draft));}catch{}
    });
  }
  const designIndex=new URLSearchParams(location.search).get('design');
  if(!next && designIndex!==null && !$('.notice.error')){
    const design=library[designIndex];
    if(design?.id===item.id){
      for(const field of $$('#configure select')){
        const value=design.options?.[field.name];
        if([...field.options].some(o=>o.value===value))field.value=value;
      }
      name.value=design.mark||'';
      restore(design.position);
    }
  }
  select(0);
  if(!next){
    const costs=JSON.parse($('#budget-plan').textContent);
    function scenario(){
      const n=Number(qty.value), per=price(item,n);
      const packing=n*costs.pack[$('select[name=pack]').value];
      const delivery=costs.ship[$('select[name=ship]').value];
      const rate=costs.rates[finish.value],branding=n*rate;
      const days=costs.wait+Math.ceil(n/costs.capacity)+(plain()?2:5)+(delivery?3:0);
      const date=new Date(costs.today+'T12:00:00');
      if(qty.validity.valid)for(let i=0;i<days;){date.setDate(date.getDate()+1);if(date.getDay()%6)i++;}
      const result={packing,delivery,branding,budget:n*per+packing+delivery+branding};
      for(const [key,value] of Object.entries(result)){
        $('[data-sub='+key+']').textContent=!qty.validity.valid?'—':Number.isFinite(value)?rm(value):t('Confirm with Sales');
      }
      $('[data-sub=eta]').textContent=qty.validity.valid?date.toLocaleDateString(document.documentElement.lang,{day:'numeric',month:'short',year:'numeric'}):'—';
    }
    $('#configure').addEventListener('input',scenario);scenario();
  }
})();
