// Self-contained practice. Never call a live order, notification or permission endpoint.
(() => {
  'use strict';
  const $=id=>document.getElementById(id);
  const cy=document.body.dataset.brand==='cy';
  const sample=cy?{
    project:'Lembah Mutiara Hotel', ref:'CY · 001', item:'Contrast front-desk shirt',
    qty:72, unit:5200, missing:12, art:'70 mm ivory chest embroidery', name:'MUTIARA',
    brief:'Navy with ivory piping. Bundle by size for two shifts. S 12 · M 24 · L 24 · XL 12.'
  }:{
    project:'Studio Ranting',ref:'MG · 001',item:'New-starter welcome kit',
    qty:35, unit:7800, missing:5, art:'Single-colour tumbler print', name:'RANTING',
    brief:'Forest green box, tumbler, pen and notebook. Include a welcome card in every kit.'
  };
  const {qty,missing}=sample;
  const money=n=>'RM '+(n/100).toLocaleString('en-MY',{minimumFractionDigits:2,maximumFractionDigits:2});
  const key='practice-v1-'+document.body.dataset.brand;
  const initial=()=>({at:'quote',unit:sample.unit,revision:1,repair:0,done:[]});
  let run=initial(),view;
  const save=()=>{try{sessionStorage.setItem(key,JSON.stringify(run));}catch{}};
  const total=()=>qty*run.unit,deposit=()=>Math.ceil(total()/2);
  const stages=[
    ['quote','Sales & CRM','Prepare quotation','Review the sample unit price and issue a quote. The buyer will see the total and a 50% deposit.','Issue quotation'],
    ['accept','Buyer','Review the quotation','Check the quantity, total and deposit before accepting on behalf of the sample buyer.','Accept quotation'],
    ['proof','Artwork','Prepare an artwork proof','Check the placement and colour against the brief. Send the illustrated proof to the buyer.','Send proof'],
    ['approve','Buyer','Review artwork','Approve the proof or send it back for a larger mark. Production waits for your approval.','Approve artwork'],
    ['deposit','Finance','Record the deposit','Match the simulated receipt to the deposit. Only the amount shown on the receipt should be entered.','Record deposit'],
    ['purchase','Purchasing','Cover the shortage','Subtract the available stock from the order quantity. Raise a purchase order for the difference.','Issue purchase order'],
    ['reserve','Warehouse','Receive and reserve','Check the incoming units and reserve the full quantity for this order.','Receive and reserve'],
    ['plan','Planning','Release the job','Check the approved proof, payment and material allocation. Choose an available workshop slot.','Release to production'],
    ['make','Production','Record the batch','Enter all completed units. Inspection is still required before anything can be dispatched.','Send to QC'],
    ['inspect','Quality control','Inspect the batch','Check the item and branding. Choose a clean pass or practise returning two units for rework.','Record inspection'],
    ['repair','Production','Rework two units','Two units failed the branding check. Repair these units only, keeping the rest of the batch intact.','Return to QC'],
    ['recheck','Quality control','Inspect the repairs','Compare both repaired items with the approved proof and release the two units.','Pass repaired units'],
    ['ship','Dispatch','Pack and dispatch','Confirm that the packed count equals the passed quantity. One tracking reference covers the batch.','Dispatch order'],
    ['deliver','Customer care','Confirm delivery','Check the simulated signed receipt. The outstanding balance now goes to Finance.','Confirm delivery'],
    ['balance','Finance','Settle the balance','Reconcile the remaining payment against the original total and deposit.','Close order'],
    ['finish','Management','Practice complete','You took the sample order from quotation through artwork, inspection and delivery. Revisit any role or practise again.','Practise again']
  ];
  const stage=id=>stages.find(row=>row[0]===id);
  try{
    const stored=JSON.parse(sessionStorage.getItem(key));
    if(stored && stage(stored.at) && Array.isArray(stored.done) && stored.done.every(stage) &&
      [1,2].includes(stored.revision) && [0,2].includes(stored.repair) &&
      Number.isInteger(stored.unit) && stored.unit>=1 && stored.unit<=9999999)run=stored;
  }catch{}
  const completed=id=>run.done.includes(id);
  const route=()=>stages.filter(([id])=>run.repair||!['repair','recheck'].includes(id));
  function add(parent,tag,text,cls){
    const el=document.createElement(tag);
    if(text!=null)el.textContent=text;
    if(cls)el.className=cls;
    parent.append(el);
    return el;
  }
  function row(label,value){
    const line=add($('fields'),'div',null,'line');
    add(line,'span',label);return add(line,'b',value);
  }
  function amount(label,value,kind='cash'){
    const labelEl=add($('fields'),'label',label);
    const input=add(labelEl,'input');
    input.type='number';input.required=true;input.name='value';
    input.min=input.step=kind==='cash'?'.01':'1';
    input.max=kind==='cash'?'99999.99':'5000';
    input.value=kind==='cash'?(value/100).toFixed(2):value;
    input.inputMode=kind==='cash'?'decimal':'numeric';
    return input;
  }
  function agree(label){
    const wrap=add($('fields'),'label',null,'check');
    const input=add(wrap,'input');input.type='checkbox';input.required=true;
    add(wrap,'span',label);
  }
  function choose(label,values){
    const selector=add(add($('fields'),'label',label),'select');
    selector.name='choice';
    for(const [value,text] of values)selector.add(new Option(text,value));
  }
  function art(){
    const scene=add($('fields'),'div',null,'art');
    const img=add(scene,'img');img.alt='Sample proof';img.src=cy?'/static/item0.jpg':'/static/item4.jpg';
    add(scene,'b',sample.name,run.revision===2?'larger':'');
    row('Proof v'+run.revision,run.revision===2?'Larger mark · '+sample.art:sample.art);
  }
  function content(){
    const last=total()-deposit();
    switch(view){
      case 'quote':{
        row(sample.item,qty+' units');
        const price=amount('Unit price (RM)',run.unit);
        const out=row('Quotation total',money(total()));
        price.oninput=()=>out.textContent=price.validity.valid?money(Math.round(price.valueAsNumber*100)*qty):'—';
        break;
      }
      case 'accept':
        row(qty+' units × '+money(run.unit),money(total()));row('Deposit due',money(deposit()));
        row('Remaining balance',money(last));break;
      case 'proof':case 'approve':
        art();
        if(view==='approve'&&run.revision===1){
          $('branch').hidden=false;$('branch').textContent='Request larger mark';
        }
        if(view==='proof'&&run.revision===2)row('Buyer feedback','Increase the logo size');
        break;
      case 'deposit':case 'balance':{
        const n=view==='deposit'?deposit():last;
        row('Invoice',money(total()));row('Sample receipt',money(n));amount('Amount received (RM)',n);break;
      }
      case 'purchase':case 'reserve':
        row('Required',qty);row('On hand',qty-missing);
        amount(view==='purchase'?'Quantity to buy':'Incoming quantity',missing,'qty');
        if(view==='reserve')agree('Count checked against the purchase order');
        break;
      case 'plan':
        row('Proof v'+run.revision,'Approved');row('Deposit','Received');row('Stock',qty+' reserved');
        choose('Workshop slot',[['am','Morning shift'],['pm','Afternoon shift']]);break;
      case 'make':
        row('Workshop',run.slot==='pm'?'Afternoon shift':'Morning shift');amount('Finished units',qty,'qty');break;
      case 'inspect':case 'recheck':
        row('Inspect now',view==='inspect'?qty:2);
        agree('Item, size and count match the job ticket');
        agree('Branding and finish inspected');agree('Condition and packing inspected');
        if(view==='inspect')choose('Result',[['pass','Pass all units'],['return','Return 2 for uneven branding']]);
        break;
      case 'repair':
        row('Already passed',qty-2);row('Cause','Uneven branding');amount('Units repaired',2,'qty');break;
      case 'ship':
        row('Passed inspection',qty);row('Tracking','DEMO-001');amount('Packed count',qty,'qty');break;
      case 'deliver':
        row('Tracking','DEMO-001');row('Received by','Front desk · '+qty+' units');agree('Signed receipt matches the dispatch record');break;
      case 'finish':
        row('Delivered',qty+' units');row('Artwork revisions',run.revision);row('Reworked',run.repair);
        row('Paid in full',money(total()));row('Outstanding',money(0));break;
    }
  }
  function render(id=run.at,focus=true){
    view=id;
    const active=view===run.at, steps=route(),current=steps.findIndex(([k])=>k===run.at);
    const percent=Math.round(100*current/(steps.length-1));
    $('pct').textContent=percent+'% complete';$('step').textContent=current+' / '+(steps.length-1)+' tasks';
    document.querySelector('progress').value=percent;
    $('stages').replaceChildren();
    steps.forEach(([k,role,title],i)=>{
      const button=add(add($('stages'),'li'),'button');
      button.type='button';button.dataset.step=k;
      if(k===view)button.setAttribute('aria-current','step');
      button.classList.toggle('done',completed(k));button.classList.toggle('now',k===run.at);
      add(button,'b',completed(k)?'✓':String(i+1).padStart(2,'0'));
      const text=add(button,'span',role);add(text,'small',title);
      button.onclick=()=>render(k);
    });
    const [,role,title,help,action]=stage(view);
    $('team').textContent=role;$('task').textContent=title;$('guide').textContent=help;
    $('state').textContent=active?(view==='finish'?'Complete':'Your turn'):completed(id)?'Completed':'Preview';
    $('warning').hidden=$('branch').hidden=true;
    $('fields').replaceChildren();
    $('act').textContent=active?action+' →':'Return to '+stage(run.at)[1]+' →';
    $('act').disabled=false;$('act').type=active?'submit':'button';
    $('act').onclick=active?null:e=>{e.preventDefault();render();};
    if(active||completed(view))content();
    if(!active){
      $('fields').querySelectorAll('input,select').forEach(el=>el.disabled=true);
      $('branch').hidden=true;
      if(!completed(view))row('Waiting for',stage(run.at)[2]);
    }
    $('metrics').replaceChildren();
    for(const [label,value] of [['Quantity',qty],['Order total',money(total())],['Approved proof',completed('approve')?'v'+run.revision:'Pending'],
      ['Paid',money(completed('balance')?total():completed('deposit')?deposit():0)],
      ['QC passed',completed('recheck')?qty:completed('inspect')?qty-run.repair:0],['Delivered',completed('deliver')?qty:0]]){
      add($('metrics'),'dt',label);add($('metrics'),'dd',value);
    }
    const from=run.done.at(-1);
    $('handoff').textContent=!active?'Viewing '+role+' · Practice paused':from?
      stage(from)[1]+'  →  '+role+'  ·  '+(id==='finish'?'Order closed':'Handoff received'):
      (run.revision===2?'Buyer → Artwork · Changes requested':'New enquiry  →  Sales & CRM');
    if(run.revision===2 && id==='proof' && active)$('handoff').textContent='Buyer → Artwork · Changes requested';
    if(focus){
      $('task').focus({preventScroll:true});
      if(!matchMedia('(prefers-reduced-motion:reduce)').matches)$('screen').animate([{opacity:.36,transform:'translateX(12px)'},{opacity:1,transform:'none'}],{duration:300});
      $('desk').scrollIntoView({block:'nearest'});
      const rail=$('stages'),sel=rail.querySelector('[aria-current]');
      if(rail.scrollWidth>rail.clientWidth)rail.scrollLeft=sel.offsetLeft-rail.offsetLeft-12;
      if(rail.scrollHeight>rail.clientHeight)rail.scrollTop=sel.offsetTop-rail.offsetTop-72;
    }
  }
  $('exercise').onsubmit=e=>{
    e.preventDefault();
    if(view!==run.at)return;
    if(view==='finish')return $('confirm').showModal();
    const fields=new FormData(e.currentTarget),value=Number(fields.get('value'));
    const cents=Math.round(value*100);
    const expected={deposit:deposit(),balance:total()-deposit(),purchase:missing,reserve:missing,make:qty,repair:2,ship:qty};
    const cash=['deposit','balance'].includes(view);
    if(view in expected && (cash?cents:value)!==expected[view]){
      $('warning').textContent='Check the '+(cash?'receipt amount. Enter '+money(expected[view]):'unit count. Enter '+expected[view])+'.';
      $('warning').hidden=false;return;
    }
    if(view==='quote')run.unit=cents;
    if(view==='plan')run.slot=fields.get('choice');
    if(view==='inspect')run.repair=fields.get('choice')==='return'?2:0;
    run.done.push(view);
    const path=route();run.at=path[path.findIndex(([id])=>id===view)+1][0];
    save();render();
  };
  $('branch').onclick=()=>{
    if(run.at!=='approve'||view!==run.at||run.revision!==1)return;
    run.revision=2;run.done=run.done.filter(k=>k!=='proof');run.at='proof';save();render();
  };
  $('reset').onclick=()=>$('confirm').showModal();
  $('confirm').onclose=()=>{
    if($('confirm').returnValue==='reset'){run=initial();save();render();}
    $('confirm').returnValue='';
  };
  for(const key of ['project','ref','brief'])$(key).textContent=sample[key];
  $('product').textContent=sample.item;
  render(run.at,false);
})();
