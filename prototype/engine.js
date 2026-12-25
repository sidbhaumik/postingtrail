// Preview rules never alter the Gold policy assignment or accounting records.
const recon=(()=>{
 const key='reconiq-v2-rule-history'
 let current,examples=false,scope='open',snapshot=1,request=0
 let history=[]
 try{history=JSON.parse(localStorage.getItem(key)||'[]')}catch{}
 const names={split:'Split postings',combined:'Combined postings',reversals:'Linked reversal + repost'}
 const limits={max_parts:['Max rows per side',2,20],grace_minutes:['Grace · minutes',0,1440],
  urgent_cents:['P1 threshold · cents',1,100000000],sla_minutes:['P1 age · minutes',1,10080]}
 function open(){
  settle=false;stress=false;batch=null
  snapshot=run+1
  examples=false
  scope='open'
  execute(current?.config||{})
 }
 async function execute(rules,refresh=false){
  const token=++request
  view.innerHTML='<h1>Reconciliation 2.0</h1><p role=status>Checking independent clearing, posting and manifest totals…</p>'
  try{
   const res=await fetch('/api/engine',{signal:AbortSignal.timeout(180000),method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({run:snapshot,scenario:examples?'examples':'warehouse',rules,refresh})})
   const data=await res.json()
   if(!res.ok)throw Error(data.error||'Unable to verify source controls.')
   if(page!==8||token!==request)return
   current=data
   render()
  }catch(e){
   if(page===8&&token===request)view.innerHTML=`<h2>Run unavailable</h2><p>${esc(e.message)}</p><button onclick="recon.retry()">Retry</button><button onclick="recon.execute({})">Default rules</button><button onclick="recon.source(true)">Local examples</button>`
  }
 }
 function source(value){
  settle=false;batch=null
  examples=value
  scope=value?'all':'open'
  execute(current?.config||{})
 }
 function apply(form){
  const config={}
  for(const k in names)config[k]=form.elements[k].checked
  for(const k in limits)config[k]=form.elements[k].valueAsNumber
  execute(config)
 }
 function save(){
  history=[{id:current.rule_id,config:current.config},...history.filter(h=>h.id!==current.rule_id)].slice(0,10)
  try{localStorage.setItem(key,JSON.stringify(history));render()}
  catch{document.getElementById('saveInfo').textContent='Browser storage unavailable'}
 }
 function rules(){
  const cfg=current.config
  return `<details class=box><summary><b>Configure rules</b> · ${current.rule_id} · Read-only simulation</summary>
   <p>Matches require the same batch, account, currency and purchase reference, with exact signed totals. Equal fragments and many-to-many groups stay open.</p>
   <form style="display:block" onsubmit="event.preventDefault();recon.apply(this)">
   <div class=row>${Object.entries(names).map(([k,v])=>`<label><input type=checkbox name="${k}" ${cfg[k]?'checked':''}> ${v}</label>`).join('')}</div>
   <div class=row style="margin:18px 0">${Object.entries(limits).map(([k,[label,min,max]])=>`<label>${label}<br><input required name="${k}" type=number min="${min}" max="${max}" value="${cfg[k]}"></label>`).join('')}</div>
   <p>P1 applies to failed controls or exceptions reaching the value or age threshold. P2 is standard review. P3 waits for the posting cutoff plus grace.</p>
   <button class=primary>Run simulation</button> <button type=button onclick="recon.execute({})">Restore defaults</button></form>
   <div class=row><button onclick="recon.save()">Save applied rules</button><span id=saveInfo></span>
   ${history.length?`<select aria-label="Saved rules" onchange="recon.restore(this.value)"><option value="">Saved in this browser</option>${history.map((h,i)=>`<option value="${i}">${esc(h.id)}</option>`).join('')}</select>`:''}</div></details>`
 }
 let stress=false,settle=false,batch=null
 function settlement(){
  const rows=current.settlement[stress?'stress':'standard']
  const sum=key=>rows.reduce((n,b)=>n+b[key],0)
  const usd=n=>n==null?'Unavailable':money(n)
  const line=(label,value)=>`<section class=line><span>${label}</span><b>${usd(value)}</b></section>`
  const cards=[['Expected payable',usd(sum('net')),'After interchange and network fees'],
    ['Absolute settlement gap',rows.some(b=>b.cash_gap==null)?'Incomplete':usd(rows.reduce((n,b)=>n+Math.abs(b.cash_gap),0)),'Statement vs expected'],
    ['Open posting exposure',usd(sum('exposure')),'Excludes pending and blocked groups'],
    ['Batches for review',rows.filter(b=>b.issues.length||b.open).length+' / '+rows.length,'Includes posting exceptions']]
  return `<div class=box><section><h2>Settlement intelligence</h2><select aria-label="Settlement scenario" onchange="recon.stress(this.value==='stress')"><option value="standard">Balanced statement</option><option value="stress" ${stress?'selected':''}>Fee and ledger breaks</option></select></section>
    <p>Databricks clearing and posting replay · Simulated network statements, adjustments and GL journals · USD</p>
    <small>Illustrative issuer terms · 1.50% interchange income on adjusted batch principal, rounded to cents, plus a $0.20 network cost per clearing. Settlement cutoff 15:00 UTC. No funds move.</small></div>
    <div class=stats>${cards.map(([k,v,h])=>`<div class=box>${k}<b>${v}</b><small>${h}</small></div>`).join('')}</div>
    ${rows.map(b=>`<details class=box ${b.issues.length||b.open?'open':''}><summary><b>Batch ${esc(b.batch)}</b> · ${tag(b.issues.length?'Control exception':'Settlement balanced',b.issues.length?'bad':'good')} · ${b.open} open posting groups</summary>
    <p>${b.issues.map(x=>tag(esc(x),'warn')).join(' ')} ${b.issues.length?b.minutes+' min past settlement cutoff':''}</p>
    <div class=grid><div><h2>Expected settlement</h2>
    ${line(b.count+' clearing records',b.gross)}
    ${b.events.map(e=>line(esc(e.kind+' · '+e.id+' / '+e.ref),e.cents)).join('')}
    ${line('Adjusted principal',b.principal)}${line('Less interchange',-b.interchange)}${line('Network cost',b.fee)}${line('Net payable',b.net)}</div>
    <div><h2>Network and ledger</h2>
    ${line('Statement payable',b.statement?.[4])}${line('Statement less expected',b.cash_gap)}
    ${line('GL payable',b.journal?.[3])}${line('GL less statement',b.ledger_gap)}${line('GL debits less credits',b.imbalance)}
    <details><summary>Inspect source entries</summary>
    ${b.statement?['Statement principal','Interchange','Network cost'].map((n,i)=>line(n,b.statement[i+1])).join(''):''}
    ${b.journal?['Dr · Receivables','Dr · Network expense','Cr · Interchange','Cr · Settlement'].map((n,i)=>line(n,b.journal[i])).join(''):''}</details></div></div>
    ${b.repeated.map(r=>`<p>${tag('Duplicate review','warn')} ${esc(r.ref)} · ${usd(r.cents)} repeated in simulated presentments. Verify before adjusting cash.</p>`).join('')}
    <section><p>Posting exposure ${usd(b.exposure)} · Oldest actionable break ${b.oldest} min</p>
    <button onclick="recon.breaks(${rows.indexOf(b)})">Inspect posting groups →</button></section></details>`).join('')}
    <small>Gaps measure separate control points. Do not add them together as loss.</small>`
 }
 function render(){
  const {groups,totals,batches,clear_ok,benchmark,as_of}=current
  const c=totals.clearing,p=totals.posting
  const blocked=!clear_ok||Object.values(batches).some(b=>!b.verified)
  const open=groups.filter(g=>!g.matched)
  const shown=groups.filter(g=>scope==='batch'&&g.batch===batch||scope==='all'||scope==='open'&&!g.matched||scope==='matched'&&g.matched||scope==='p1'&&g.priority===1)
  const metrics=[['Matched clearings',c.matched+' / '+c.count,examples?'Local examples':'Gold baseline · '+benchmark.matched],
    ['Matched value',money(c.matched_cents),'Both sides agree'],['Open groups',open.length,open.filter(g=>g.priority===1).length+' high priority'],
    ['Net difference',money(c.cents-p.cents),'Clearing less posting']]
  const header=`<section><div><h1>Reconciliation 2.0</h1><p>${examples?'Isolated examples · Separate from Databricks':'Databricks · Dec 12, 2026 · Fetched '+new Date(current.loaded*1000).toLocaleTimeString()} · USD</p></div>
   <div class=row><select aria-label="Source" onchange="recon.source(this.value==='examples')"><option>Databricks</option><option value="examples" ${examples?'selected':''}>Matching examples</option></select>
   ${examples?'':`<select aria-label="Engine run" onchange="recon.change(+this.value)">${['08:00','10:00','11:30'].map((t,i)=>`<option value="${i+1}" ${i+1===snapshot?'selected':''}>Run 0${i+1} · ${t} CT</option>`).join('')}</select><button onclick="recon.retry()">Refresh</button>`}</div></section>
   ${current.settlement?`<div class=row style="margin-bottom:16px"><button class="${settle?'':'primary'}" onclick="recon.tab(false)">Matching</button><button class="${settle?'primary':''}" onclick="recon.tab(true)">Settlement intelligence</button></div>`:''}`
  if(settle&&current.settlement){view.innerHTML=header+settlement();return}
  view.innerHTML=header+`
   <div class=stats>${metrics.map(([label,val,note])=>`<div class=box>${label}<b>${val}</b><small>${note}</small></div>`).join('')}</div>
   ${rules()}
   <div class=box><section><h2>Financial controls</h2>${tag(blocked?'Incomplete source controls':'Source checks passed',blocked?'warn':'good')}</section>
   <table><tr><th>Side</th><th>Source · rows / value</th><th>Matched</th><th>Unresolved</th></tr>
   ${[['Clearing',c],['Posting',p]].map(([label,t])=>`<tr><td>${label}</td><td>${t.count} · ${money(t.cents)}</td><td>${t.matched} · ${money(t.matched_cents)}</td><td>${t.unresolved} · ${money(t.unresolved_cents)}</td></tr>`).join('')}</table>
   <small>Each record counts once. The net difference includes timing and incomplete feeds. It does not measure loss.</small>
   <details><summary>Source checks and delivery manifests</summary><p>Clearing benchmark · ${benchmark.n} rows · ${money(benchmark.cents)} · ${clear_ok?'Verified':'Failed'}</p>
   ${Object.entries(batches).map(([id,b])=>`<p>${esc(id)} · Expected ${b.expected==null?'unknown':b.expected+' / '+money(b.expected_cents)} · Received ${b.actual} / ${money(b.actual_cents)} · ${b.verified?'Verified':'Blocked'}</p>`).join('')}</details></div>
   <div class=box><section><h2>Investigation queue · ${shown.length}</h2><select aria-label="Queue filter" onchange="recon.filter(this.value)">${Object.entries({...(batch?{batch:'Batch '+batch}:{}),open:'All open',p1:'High priority',matched:'Matched',all:'All groups'}).map(([k,l])=>`<option value="${k}" ${scope===k?'selected':''}>${esc(l)}</option>`).join('')}</select></section>
   <table><tr><th>Reference</th><th>Priority</th><th>Decision</th><th>Clearing</th><th>Posting</th><th>Difference</th></tr>
   ${shown.map(g=>`<tr><td><details><summary>${esc(g.ref)}</summary><p>Account ${esc(g.account)} · ${esc(g.batch)}</p>
    <p>${esc(g.reasons.join(' · '))} · ${g.age} min past cutoff</p>
    ${[...g.clearing,...g.posting].map(r=>`<p>${esc(r.clearing_id||r.posting_id)} · ${money(r.amount_cents)}${r.reversal_of?' ↩ '+esc(r.reversal_of):''}</p>`).join('')}
    ${examples?'':`<button onclick="recon.inspect(${groups.indexOf(g)})">Open Gold evidence</button> <button ${window.hosted&&!window.cloudCases?'hidden':''} onclick="recon.caseFor(${groups.indexOf(g)})">Case operations</button>`}</details></td>
    <td>${g.priority?tag('P'+g.priority,['','bad','warn',''][g.priority]):'—'}</td><td>${tag(g.result,g.matched?'good':'')}</td><td>${money(g.cleared)}</td><td>${money(g.posted)}</td><td>${money(g.delta)}</td></tr>`).join('')}</table>
   ${shown.length?'':'<p>No groups in this filter.</p>'}</div>`
 }
 async function inspect(i){
  const ref=current.groups[i].ref
  run=snapshot-1
  if(!snapshots){page=0;if(!await load())return}
  if(!snapshots)return
  const idx=records(run).findIndex(r=>r.purchase_ref===ref)
  if(idx>=0)go(4,idx)
  else {go(8);alert('No matching Gold record. Inspect the source rows in this queue.')}
 }
 return {tab:v=>{settle=v;render()},stress:v=>{stress=v;render()},
  breaks:i=>{batch=current.settlement[stress?'stress':'standard'][i].batch;scope='batch';settle=false;render();view.querySelector('[aria-label="Queue filter"]').scrollIntoView()},
  caseFor:i=>ops.jump(current.groups[i].ref,snapshot),open,execute,source,apply,save,inspect,retry:()=>execute(current?.config||{},true),
  change:n=>{snapshot=n;execute(current.config)},filter:value=>{scope=value;render()},
  restore:i=>{if(i!=='')execute(history[i].config)}}
})()
