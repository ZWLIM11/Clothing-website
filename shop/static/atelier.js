(() => {
  const one=(selector,parent=document)=>parent.querySelector(selector);
  const all=(selector,parent=document)=>[...parent.querySelectorAll(selector)];
  const translate=window.shopTranslate || (text=>text);
  const read=key=>{try{return localStorage.getItem(key);}catch{return null;}};
  const save=(key,value)=>{try{localStorage.setItem(key,value);}catch{}};
  const theme=one('#theme-switch');
  const sleeve=one('#sleeve-style');
  if(sleeve){
    const sample=one('.sleeve-sample'),message=one('input[name=message]');
    const preview=()=>{
      sample.dataset.sleeve=sleeve.value;
      one('span',sample).textContent=sleeve.selectedOptions[0].textContent;
      one('strong',sample).textContent=message.value.slice(0,65)||'Memoire Gift';
    };
    sleeve.onchange=()=>{
      preview();
      if(!matchMedia('(prefers-reduced-motion:reduce)').matches)sample.animate(
        [{transform:'perspective(580px) rotateY(-18deg) scale(.94)'},{transform:'none'}],{duration:460});
    };
    message.addEventListener('input',preview);preview();
  }
  const swatch=one('.swatch');
  if(swatch){
    const canvas=one('canvas',swatch),ctx=canvas.getContext('2d'),size=one('#thread-size');
    const palette={Navy:[36,55,89],Black:[42,44,48],Forest:[24,87,69],Sky:[131,172,205],White:[226,223,216],Charcoal:[80,82,86]};
    const weave=one('select[name=weave]'),colour=one('select[name=colour]');
    const angles={Piqué:.19,Twill:-.31,Oxford:.04};
    let pending;
    function paint(){
      const kind=weave.value==='Original'?'Oxford':weave.value;
      const base=palette[colour.value]||palette.Navy,period=Number(size.value);
      const {width:w,height:h}=canvas,img=ctx.createImageData(w,h);
      const a=angles[kind]||0,sine=Math.sin(a),cosine=Math.cos(a);
      // Shade crossing warp and weft bundles. No product photos are sampled.
      for(let y=0,i=0;y<h;y++)for(let x=0;x<w;x++,i+=4){
        const u=(x*cosine+y*sine)/period+50,v=(y*cosine-x*sine)/period+50;
        const row=Math.floor(v),col=Math.floor(u);
        const warp=kind==='Twill'?(row+col)%3===0:kind==='Piqué'?(col%2===0)!==(row%4<2):(row+col)%2===0;
        const across=warp?u:v,along=warp?v:u,q=across%1-.5;
        const height=Math.sqrt(Math.max(0,1-4*q*q));
        const fibre=.087*Math.cos(34*across+1.9*along)+.043*Math.sin(x*34+y*49);
        const shadow=kind==='Piqué'?.29*Math.cos(u*Math.PI)*Math.sin(v*Math.PI/2):.09*Math.cos(along*6.28);
        const light=(.56+.51*height-.39*q+fibre+shadow+(warp?.1:-.06))*(.83+.17*Math.cos(x*.014+y*.008));
        for(let c=0;c<3;c++)img.data[i+c]=base[c]*light+12*height;
        img.data[i+3]=255;
      }
      ctx.putImageData(img,0,0);
      all('[data-weave]').forEach(btn=>btn.setAttribute('aria-pressed',String(btn.dataset.weave===weave.value)));
    }
    const redraw=()=>{if(swatch.open){cancelAnimationFrame(pending);pending=requestAnimationFrame(paint);}};
    all('[data-weave]').forEach(btn=>btn.onclick=()=>{weave.value=btn.dataset.weave;redraw();});
    swatch.ontoggle=redraw;size.oninput=redraw;colour.addEventListener('change',redraw);
    weave.addEventListener('change',()=>{swatch.open=true;redraw();});
  }
  if(theme){
    const set=dark=>{
      document.body.classList.toggle('midnight',dark);
      theme.setAttribute('aria-pressed',String(dark));theme.textContent=dark?'☀':'☾';
    };
    set(read('appearance')==='dark');
    theme.onclick=()=>{const dark=!document.body.classList.contains('midnight');set(dark);save('appearance',dark?'dark':'day');};
  }
  const reminder=one('[data-reminder]'),resume=one('.resume-quote');
  if(reminder){
    const key='resume-'+reminder.dataset.reminder;
    reminder.checked=read(key)==='yes';
    reminder.onchange=()=>save(key,reminder.checked?'yes':'no');
  }
  if(resume){
    const key='resume-'+document.body.dataset.shop;
    resume.hidden=read(key)!=='yes';
    one('button',resume).onclick=()=>{save(key,'no');resume.hidden=true;};
  }
  all('[data-dialog]').forEach(el=>el.onclick=()=>{
    const modal=document.getElementById(el.dataset.dialog);
    const qty=one('#configure [name=qty]');
    if(qty)one('[name=target]',modal).value=Math.max(1,Math.min(+qty.value,5000));
    modal.showModal();
  });
  all('[data-copy]').forEach(el=>el.onclick=async()=>{
    const field=document.getElementById(el.dataset.copy);field.select();
    try{await navigator.clipboard.writeText(field.value);el.textContent=translate('Copied');}
    catch{el.textContent=translate('Select and copy');}
  });
  const responses=one('#responses');
  const watch=one('[data-watch]');
  if(watch){
    const status=one('[role=status]',watch);
    let changed=false;
    async function refreshProgress(){
      try{
        if(document.hidden)return;
        const req=await fetch(location.pathname,{headers:{'X-Progress-Version':watch.dataset.watch},cache:'no-store'});
        if(req.status===204){
          status.textContent=changed?'Order updated':'Progress checked · '+new Date().toLocaleTimeString();
          return;
        }
        if(!req.ok||req.redirected)throw new Error();
        const data=await req.json();
        watch.dataset.watch=data.version;
        one('h2',watch).textContent=data.status;
        one('.spread span',watch).textContent=(data.promised?'Promised ':'Requested ')+data.deadline;
        all('.tracking-steps>div',watch).forEach((step,i)=>{
          const [,n,total,pct]=data.checkpoints[i];
          one('strong',step).textContent=pct+'%';
          one('progress',step).value=n;
          one('small',step).textContent=n+' / '+total+' units';
        });
        status.textContent='Order updated';changed=true;
        one('[data-reload]',watch).hidden=false;
      }catch{status.textContent='Unable to check progress. Retrying shortly.';}
      finally{setTimeout(refreshProgress,20000);}
    }
    setTimeout(refreshProgress,20000);
  }
  if(responses){
    try{
      const draft=sessionStorage.getItem('new-size-round');
      if(draft && String(JSON.parse(draft).id)===responses.dataset.product){
        sessionStorage.setItem('round-'+responses.dataset.round,draft);
        sessionStorage.removeItem('new-size-round');
      }
    }catch{}
    async function refresh(){
      try{
        if(!document.hidden){
          const req=await fetch('?summary=1',{cache:'no-store'});
          if(!req.ok){if(req.status===404)location.reload();return;}
          const data=await req.json();
          if(data.closed!==Boolean(one('button[value=reopen]'))){location.reload();return;}
          responses.value=data.received;
          one('[data-received]').textContent=data.received;
          all('[data-count]').forEach(n=>n.textContent=data.counts[n.dataset.count]||0);
        }
      }catch{}finally{setTimeout(refresh,15000);}
    }
    setTimeout(refresh,15000);
  }
  for(const viewer of all('.proof-viewer')){
    const chooser=one('.choose-proof',viewer),comparison=one('.compare-proof',viewer);
    if(chooser)chooser.onchange=()=>{
      comparison.hidden=!chooser.value;
      if(chooser.value)comparison.src=chooser.value;
      viewer.classList.toggle('comparing-proofs',Boolean(chooser.value));
    };
    const figure=one('figure',viewer),pin=one('[data-pin-x]',viewer);
    function mark(x,y){
      let point=one('i',figure);
      if(!point){point=document.createElement('i');figure.append(point);}
      point.style.left=x+'%';point.style.top=y+'%';
    }
    if(pin)mark(pin.dataset.pinX,pin.dataset.pinY);
    const toggle=one('.pin-mode',viewer);
    if(toggle){
      const form=viewer.closest('section').querySelector('form:has(input[name=pin_x])');
      const set=(x,y)=>{
        mark(x,y); form.elements.pin_x.value=x; form.elements.pin_y.value=y;
        one('.pin-status',viewer).textContent='Position '+x+'%, '+y+'%. Add feedback and submit your decision.';
      };
      toggle.onclick=()=>{
        const enabled=figure.classList.toggle('pinning');
        toggle.setAttribute('aria-pressed',String(enabled));
        toggle.textContent=enabled?'Remove pin':'Pin feedback on artwork';
        if(enabled){
          figure.tabIndex=0;set(50,50);figure.focus();
          one('.pin-status',viewer).textContent='Tap the artwork or use the arrow keys to move the pin.';
        }else{
          figure.removeAttribute('tabindex');one('i',figure)?.remove();
          form.elements.pin_x.value=form.elements.pin_y.value='';
          one('.pin-status',viewer).textContent='';
        }
      };
      const clamp=value=>Math.min(100,Math.max(0,Math.round(value)));
      figure.onclick=e=>{
        if(!figure.classList.contains('pinning'))return;
        const rect=figure.getBoundingClientRect();
        set(clamp((e.clientX-rect.left)*100/rect.width),clamp((e.clientY-rect.top)*100/rect.height));
      };
      figure.onkeydown=e=>{
        if(!e.key.startsWith('Arrow'))return;
        e.preventDefault();
        set(clamp(+form.elements.pin_x.value+(e.key==='ArrowLeft'?-1:e.key==='ArrowRight'?1:0)),
            clamp(+form.elements.pin_y.value+(e.key==='ArrowUp'?-1:e.key==='ArrowDown'?1:0)));
      };
    }
  }
  document.addEventListener('click',event=>{
    const print=event.target.closest('[data-print]');
    if(!print)return;
    document.body.classList.toggle('print-labels',!!print.closest('.bench'));
    window.print();
  });
  let lead;
  document.addEventListener('dragstart',e=>{
    lead=e.target.closest('.lanes article');
    if(lead)e.dataTransfer.setData('text/plain',lead.id);
  });
  document.addEventListener('dragover',e=>{
    const lane=e.target.closest('[data-lane]');
    if(lane&&lead){e.preventDefault();lane.classList.add('drop-zone');}
  });
  document.addEventListener('dragleave',e=>e.target.closest('[data-lane]')?.classList.remove('drop-zone'));
  document.addEventListener('dragend',()=>{lead=null;all('.drop-zone').forEach(el=>el.classList.remove('drop-zone'));});
  document.addEventListener('drop',e=>{
    const lane=e.target.closest('[data-lane]');
    if(!lane||!lead?.isConnected)return;
    e.preventDefault();
    const form=one('form',lead);
    if(form.elements.lane.value===lane.dataset.lane)return;
    form.elements.lane.value=lane.dataset.lane;form.requestSubmit();
  });
  let stream;
  const stop=()=>{stream?.getTracks().forEach(track=>track.stop());stream=null;};
  window.addEventListener('pagehide',stop);
  document.addEventListener('visibilitychange',()=>{if(document.hidden)stop();});
  function scanner(){
    stop();
    const box=one('.scanner');if(!box)return;
    const input=one('[data-scan]',box),video=one('video',box),camera=one('[data-camera]',box);
    const info=one('small',box);
    const tickets=all('[data-ticket]');
    input.oninput=()=>{
      const value=input.value.toLowerCase().trim();
      let matches=0;
      for(const card of tickets){
        card.hidden=value?!card.dataset.ticket.toLowerCase().includes(value):card.dataset.low==='';
        if(!card.hidden)matches++;
      }
      info.textContent=matches+' matching records';
    };
    if(input.value)input.oninput();
    if('BarcodeDetector' in window && navigator.mediaDevices?.getUserMedia){
      camera.hidden=false;
      const finish=()=>{stop();video.hidden=true;camera.textContent='Use camera';};
      camera.onclick=async()=>{
        if(stream){finish();return;}
        try{
          camera.disabled=true;
          const reader=new BarcodeDetector();
          stream=await navigator.mediaDevices.getUserMedia({video:{facingMode:'environment'},audio:false});
          video.srcObject=stream;video.hidden=false;await video.play();
          camera.disabled=false;camera.textContent='Stop camera';
          while(stream&&box.isConnected&&box.closest('details').open){
            const [code]=await reader.detect(video);
            if(code){input.value=code.rawValue;input.oninput();break;}
            await new Promise(r=>setTimeout(r,240));
          }
        }catch{info.textContent='Camera unavailable. Type the code or use a USB scanner.';}
        finally{camera.disabled=false;finish();}
      };
    }
  }
  scanner();document.addEventListener('desk-updated',scanner);
  if(location.hash==='#bench'&&one('#bench'))one('#bench').open=true;
  // Respect reduced motion and render all content in the absence of scripting.
  if('IntersectionObserver' in window&&!matchMedia('(prefers-reduced-motion: reduce)').matches){
    const reveal=new IntersectionObserver(entries=>{
      for(const entry of entries)if(entry.isIntersecting){
        entry.target.animate([{opacity:.3,transform:'translateY(18px)'},{opacity:1,transform:'translateY(0)'}],
          {duration:560,easing:'cubic-bezier(.2,.7,.2,1)'});
        reveal.unobserve(entry.target);
      }
    });
    all('.book-grid article,.find-strip,.craft,.use-grid a').forEach(el=>reveal.observe(el));
  }
})();
