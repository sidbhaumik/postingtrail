const archiveDesk=(()=>{
 let filters={},offset=0,serial=0,current,selected='',mode='list'
 const number=n=>Number(n).toLocaleString('en-US')
 const outcomes=['exceptions','missing','unlinked','mismatch','duplicate','partial','rule_review','exact','combined','split','repost']
 const label=s=>s.replace('_',' ')
 const badge=s=>tag(label(s),['exact','combined','split','repost'].includes(s)?'good':'warn')
 const bar=`<section><div><h1>90-day history</h1><p>Databricks Gold · Sep 14 – Dec 12, 2026 · USD</p></div>
 <div class=row><button onclick="archiveDesk.find('')">All transactions</button>
 <button onclick="archiveDesk.exceptions()">Exceptions</button>
 <button onclick="archiveDesk.summary()">Executive trends</button></div></section>`
 async function request(body){
  const id=++serial
  view.innerHTML=bar+'<div class=box role=status>Reading historical evidence…</div>'
  try{
   const res=await fetch('/api/archive',{method:'POST',headers:{'Content-Type':'application/json','X-Ops-Key':sessionStorage.getItem('rq-ops')||''},body:JSON.stringify(body)})
   const d=await res.json()
   if(id!==serial||page!==12)return
   if(!res.ok)throw Error(d.error)
   current=d
   view.innerHTML=bar+(d.row?detail(d):controls(d)+(d.series?summary(d.series):list(d.rows)))
   if(!d.row){
    const form=document.getElementById('archiveFilters')
    for(const [key,v] of Object.entries(filters))form.elements[key].value=v
   }
  }catch(e){
   if(id===serial&&page===12)view.innerHTML=bar+'<div class=box>'+esc(e.message)+' <button onclick="archiveDesk.open()">Reload</button></div>'
  }
 }
 function controls(d){
  return `<div class=box><form id=archiveFilters style="flex-wrap:wrap" onsubmit="event.preventDefault();archiveDesk.apply(this)">
  <input name=q aria-label="Historical search" placeholder="Reference or numeric ID" maxlength=70>
  <input type=date name=start aria-label="From"><input type=date name=end aria-label="Through">
  <select name=state aria-label="Decision"><option value="">All decisions</option>${outcomes.map(o=>`<option value="${o}">${label(o)}</option>`).join('')}</select>
  <button class=primary>Apply</button></form>
  <details><summary>Matching rules · v${d.version} · ${d.user} · ${d.hosted?'Lakebase cases · Default rules':d.queue?'Cases synchronized':'Cases offline'}</summary>
  <p>${window.hosted?'Hosted cases use the verified default matching rules.':'Unchecked patterns go to rule review across all 90 days. Only a checker can publish. Existing closed cases stay closed.'}</p>
  <form onsubmit="event.preventDefault();archiveDesk.save(this)">${Object.entries(d.settings).map(([k,v])=>`<label><input type=checkbox name="${k}" ${v?'checked':''} ${d.user==='checker'?'':'disabled'}> Accept ${k}</label>`).join(' ')}
  ${d.user==='checker'?'<button>Publish rules</button>':''}</form></details></div>`
 }
 function list(rows){
  const n=Number(rows[0]?.[6]||0)
  return `<div class=box><section><h2>${n?number(offset*25+1)+'–'+number(offset*25+rows.length)+' of '+number(n):'No results'}</h2>
  <div><button onclick="archiveDesk.move(-1)" ${offset?'':'disabled'}>Previous</button>
  <button onclick="archiveDesk.move(1)" ${(offset+1)*25<n?'':'disabled'}>Next</button></div></section>
  <table><tr><th>Reference</th><th>Business date</th><th>Merchant ID</th><th>Cleared</th><th>Posted</th><th>Decision</th></tr>
  ${rows.map(([ref,day,m,c,p,s],i)=>`<tr onclick="archiveDesk.select(${i})"><td><button>${esc(ref)}</button></td><td>${esc(day)}</td><td>${esc(m)}</td><td>${s==='unlinked'?'No record':money(c)}</td><td>${s==='missing'?'No record':money(p)}</td><td>${badge(s)}</td></tr>`).join('')}</table></div>`
 }
 function summary(rows){
  const days={}
  for(const [day,,n,c,p,gap,e] of rows){
   const a=days[day]??=[0,0,0,0,0]
   ;[n,c,p,gap,e].forEach((x,i)=>a[i]+=Number(x))
  }
  const total=i=>Object.values(days).reduce((a,b)=>a+b[i],0)
  const max=Math.max(1,...Object.values(days).map(a=>a[4]))
  return `<div class=stats>${[['Groups',number(total(0))],['Exceptions',number(total(4))],['Net cleared less posted',money(total(1)-total(2))],['Absolute differences',money(total(3))]].map(([k,v])=>`<div class=box>${k}<b>${v}</b></div>`).join('')}</div>
  <div class=box><h2>Daily controls</h2><p>Select a date to inspect the filtered groups.</p>
  <table><tr><th>Day</th><th>Groups</th><th>Cleared</th><th>Posted</th><th>Exceptions</th></tr>
  ${Object.entries(days).reverse().map(([day,[n,c,p,,e]])=>`<tr><td><button onclick="archiveDesk.day(this.textContent)">${esc(day)}</button></td><td>${number(n)}</td><td>${money(c)}</td><td>${money(p)}</td><td>${e} <meter value="${e}" max="${max}"></meter></td></tr>`).join('')}</table></div>`
 }
 function detail({row:r,version,queue,answer:a,offline}){
  return `<div class=box><section><h2>Transaction 360° · ${esc(r.purchase_ref)}</h2><button onclick="archiveDesk.back()">Back to results</button></section>
  <p>${esc(r.business_date)} · Account ${esc(r.account_id)} · Merchant ${esc(r.merchant_id)} · Gold ${badge(r.outcome)} → v${version} ${badge(r.decision)}</p>
  <section><b>Cleared ${r.outcome==="unlinked"?"—":money(r.cleared)}　 Posted ${r.outcome==="missing"?"—":money(r.posted)}　 Net difference ${money(r.cleared-r.posted)}</b>
  ${queue?'<button onclick="archiveDesk.caseView()">Find case →</button>':''}</section>
  <table><tr><th>Event</th><th>Source</th><th>Amount</th><th>Reverses</th></tr>
  ${r.evidence.map(e=>`<tr><td>${esc(e.eid)}</td><td>${e.side==='C'?'Clearing':'Posting'}</td><td>${money(e.amount)}</td><td>${esc(e.rev||'—')}</td></tr>`).join('')}</table>
  <p>Authorization and card details are unavailable in this dataset.</p></div>
  <div class=box><h2>Investigation Copilot</h2>
  ${['missing','unlinked'].includes(r.outcome)?'<p>One side is missing. Your question searches policies. The summary uses recorded events only.</p>':''}<form onsubmit="event.preventDefault();archiveDesk.ask(this.elements.q.value)">
  <input name=q style="flex:1" required maxlength=600 value="Explain this decision using the clearing and posting evidence."><button class=primary>Ask</button></form>
  ${a?`<p>${esc(a.model)} · ${esc(a.state)}</p>${a.claims.map(c=>`<p>${esc(c.text)} ${c.sources.map(k=>tag(k)).join(' ')}</p>`).join('')||'No supported answer. Review the source records.'}
  ${window.aiQuality?.feedback(a)||''}<h2>Sources</h2>${offline?'Policy search unavailable.':a.evidence.guide1?'Supplementary guidance effective on the business date.':'No relevant guidance retrieved for this date.'}
  ${Object.entries(a.evidence).map(([k,v])=>`<p style="overflow-wrap:anywhere">${tag(k)} ${esc(v)}</p>`).join('')}`:'Policy retrieval uses the transaction date.'}</div>`
 }
 function back(){selected='';return request({...filters,page:offset,op:mode})}
 function reset(f={},m='list'){filters=f;offset=0;mode=m;return back()}
 function open(){return selected?request({op:'detail',ref:selected}):back()}
 return {open,back,find:q=>reset({q}),exceptions:()=>reset({state:'exceptions'}),summary:()=>reset(filters,'summary'),
  apply:f=>reset(Object.fromEntries(new FormData(f)),mode),day:d=>reset({...filters,start:d,end:d}),
  move:n=>{offset+=n;back()},select:i=>{selected=current.rows[i][0];open()},
  jump:ref=>{selected=ref;go(12)},caseView:()=>ops.jump('S90:'+selected,1),
  ask:question=>request({op:'ask',ref:selected,question}),
  save:f=>{
   const settings=Object.fromEntries(Object.keys(current.settings).map(k=>[k,f.elements[k].checked]))
   offset=0;mode='list'
   request({...filters,op:'save',version:current.version,settings})
  }}
})()
