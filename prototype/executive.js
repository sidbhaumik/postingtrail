const executive=(()=>{
 let data,serial=0
 const rate=(n,d)=>d?(100*n/d).toFixed(2)+'%':'—'
 const age=m=>m<60?m+'m':m<1440?Math.floor(m/60)+'h '+m%60+'m':Math.floor(m/1440)+'d '+Math.floor(m%1440/60)+'h'
 const card=(title,val,detail,action)=>`<button class="box metric" onclick="${action}">${title}<b>${val}</b><small>${detail} ↗</small></button>`
 async function open(n=3,brief=false){
  const ticket=++serial
  if(brief)document.getElementById('brief').innerHTML='<p role=status>Generating a briefing from aggregate metrics…</p>'
  else view.innerHTML='<h1>Executive analytics</h1><p role=status>Reading Databricks snapshots and the case queue…</p>'
  try{
   const res=await fetch('/api/executive',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({run:n,brief}),signal:AbortSignal.timeout(240000)})
   if(!res.ok)throw Error()
   const result=await res.json()
   if(ticket!==serial||page!==10)return
   data=result
   render()
  }catch{
   if(ticket===serial&&page===10)view.innerHTML=`<p>Could not load the executive report. Check warehouse access.</p><button onclick="executive.open(${n})">Retry</button>`
  }
 }
 function brief(){
  const b=data.brief
  return `<div id=brief class=box><section><b>Daily operations briefing</b><button class=primary onclick="executive.open(${data.run},true)">${window.demo?'Show recorded AI brief':b?'Regenerate':'Generate AI brief'}</button></section>
  ${!b?window.demo?'<small>Shows a recorded model reply. Validation runs again now.</small>':'<small>On demand · Sends aggregate replay and queue metrics to Databricks Model Serving.</small>':b.model?
   '<small>AI-generated · Verify against sources · '+esc(b.model)+'</small>'+b.claims.map(c=>`<p>${esc(c.text)}</p><details><summary>Sources · ${esc(c.sources.join(', '))}</summary>${c.sources.map(s=>'<p>'+esc(b.facts[s])+'</p>').join('')}</details>`).join('')+(window.aiQuality?.feedback(b)||''):
   '<p>AI unavailable or validation failed. Calculated facts only.</p>'+Object.values(b.facts).map(t=>'<p>'+esc(t)+'</p>').join('')}</div>`
 }
 function render(){
  const {run:n,trend,items,operations:o,merchants}=data
  const s=trend[n-1],prev=trend[n-2]
  const reasons=[...new Set(items.map(x=>x.reason))]
  const trendRows=trend.map(t=>`<button aria-pressed="${n===t.run}" class="runline" onclick="executive.open(${t.run})"><b>${t.time} CT</b><span class=bar><span style="display:block;height:100%;background:#118377;width:${100*t.value/Math.max(1,...trend.map(x=>x.value))}%"></span></span><b>${money(t.value)}</b><small>${rate(t.matched,t.count)}</small></button>`).join('')
  view.innerHTML=`<section><div><h1>Executive analytics</h1><p>${esc(s.day)} · Synthetic issuer replay · USD</p></div>
  <div class=row><select aria-label="Executive snapshot" onchange="executive.open(+this.value)">${trend.map(t=>`<option value="${t.run}" ${n===t.run?'selected':''}>Run 0${t.run} · ${t.time} CT</option>`).join('')}</select><button onclick="executive.open(${n})">Refresh</button></div></section>
  <small>Databricks Gold · Fetched ${new Date(data.fetched*1000).toLocaleTimeString()}</small>
  ${s.blocked?tag(s.blocked+' blocked by incomplete data','warn'):''}
  <div class=stats>${card('Match rate',rate(s.matched,s.count),s.matched+' of '+s.count+' matched','executive.matched()')}
  ${card('Review value',money(s.value),s.review+' ready for review',"executive.drill('review')")}
  ${card('Open items',items.length,money(s.outstanding)+' total clearing',"executive.drill('all')")}
  ${card('Blocked or pending',items.length-s.review,money(s.outstanding-s.value)+' excluded',"executive.drill('held')")}</div>
  <div class=grid><div class=box><h2>Review value by run</h2>${trendRows}
  <small>${prev?'Change vs previous run · '+money(s.value-prev.value):'First snapshot'} · Runs overlap. Values are not additive.</small></div>
  <div class=box><h2>Why items remain open</h2>${reasons.map((reason,i)=>`<button class=reason onclick="executive.drill('reason',${i})">${esc(reason)}<b>${items.filter(x=>x.reason===reason).length} ›</b></button>`).join('')||'All matched'}<small>Observed exceptions, not confirmed causes.</small></div></div>
  <p>Review value counts each eligible clearing once. It excludes pending and blocked records and does not measure loss.</p>
  ${brief()}
  <div class=box><h2>Merchant exceptions</h2><table><tr><th>Merchant</th><th>Open / total</th><th>Exception rate</th><th>Review value</th></tr>
  ${merchants.map((m,i)=>`<tr><td><button onclick="executive.drill('merchant',${i})">${esc(m.name)} ↗</button></td><td>${m.issues} / ${m.count}</td><td>${rate(m.issues,m.count)}</td><td>${money(m.value)}</td></tr>`).join('')}</table></div>
  ${window.demo?'':`<h2 style="margin:26px 0 0">Current operations</h2><small>${window.cloudCases?'Lakebase · Replay and 90-day queues':'PostgreSQL'} · ${new Date(data.at).toLocaleString()} · Independent of the replay selector</small>
  ${o?operations(o):window.cloudCases?'<div class=box>Case access required.</div>':window.hosted?'<div class=box>Case metrics are available in the local sandbox.</div>':'<div class=box>Case metrics unavailable. Check PostgreSQL and the --cases option.</div>'}`}
  <div id=breakdown></div>`
 }
 function operations(o){
  const active=o.cases.filter(c=>!c.closed&&c.status!=='Closed')
  const bins=['Under 1 hour','1–4 hours','4–24 hours','24+ hours']
  const resolved=o.cases.filter(c=>c.status==='Closed')
  const codes=Object.entries(Object.groupBy(resolved,c=>c.reason||'Unspecified'))
  return `<div class=stats>${card('Active cases',o.active,'Current workload',"executive.drill('active')")}
   ${card('Overdue',o.overdue,'Active beyond SLA',"executive.drill('overdue')")}
   ${card('In review',o.review,'Awaiting checker',"executive.drill('reviewing')")}
   ${card('On-time closure',rate(o.on_time,o.closed),o.closed?o.on_time+' of '+o.closed+' closed':'No closed cases',"executive.drill('closed')")}</div>
   <div class=grid><div class=box><h2>Analyst workload</h2><table><tr><th>Owner</th><th>Active</th><th>Late</th><th>Submissions</th><th>Closed</th></tr>
    ${o.team.map((t,i)=>`<tr><td><button onclick="executive.drill('team',${i})">${esc(t.owner)} ↗</button></td><td>${t.active}</td><td>${t.overdue}</td><td>${t.submissions}</td><td>${t.closed}</td></tr>`).join('')}</table>
    <small>All-time submissions count attempts. Closures count by final owner.</small></div>
    <div class=box><h2>Active case age</h2>${bins.map((label,i)=>`<button class=reason onclick="executive.drill('age',${i})">${label}<b>${active.filter(c=>bucket(c)===i).length} ›</b></button>`).join('')}</div></div>
   <div class=box><h2>Resolution reasons</h2>${codes.map(([code,rows])=>`<p>${esc(code)} · ${rows.length}</p>`).join('')||'<p>No approved resolutions yet.</p>'}</div>`
 }
 function bucket(c){return c.age<60?0:c.age<240?1:c.age<1440?2:3}
 function drill(type,i){
  const {items,operations:o,merchants}=data
  let html
  if(['merchant','reason','review','held','all'].includes(type)){
   const reasons=[...new Set(items.map(x=>x.reason))]
   const list=items.filter(x=>type==='all'||type==='review'&&x.review||type==='held'&&!x.review||type==='merchant'&&x.mid===merchants[i].mid||type==='reason'&&x.reason===reasons[i])
   html='<h2>Open clearing items · '+list.length+'</h2>'+list.map(x=>`<section><button onclick="executive.transaction(${items.indexOf(x)})">${esc(x.ref)} ↗</button><p>${esc(x.merchant)} · ${esc(x.reason)} · ${age(x.minutes)} past cutoff</p><b>${money(x.cents)}</b></section>`).join('')
  }else{
   const list=o.cases.filter(c=>type==='team'?c.owner===o.team[i].owner:type==='closed'?c.status==='Closed':c.status!=='Closed'&&(type==='active'||type==='overdue'&&c.late||type==='reviewing'&&c.status==='Review'||type==='age'&&bucket(c)===i))
   html='<h2>Case records · '+list.length+'</h2>'+list.map(c=>`<section><button onclick="executive.caseAt(${o.cases.indexOf(c)})">${esc(c.ref)} ↗</button><p>${esc(c.owner)} · ${esc(c.status)} · Run 0${c.run}</p><b>${age(c.age)}</b></section>`).join('')
  }
  const dest=document.getElementById('breakdown')
  dest.innerHTML='<div class=box>'+html+'</div>'
  dest.scrollIntoView({block:'nearest'})
 }
 async function ensureReplay(){
  if(snapshots&&(data.revision?revisionId===data.revision:stamp===data.fetched))return true
  page=0
  if(!await load())return false
  if(data.revision&&revisionId!==data.revision){
   view.innerHTML='<p role=alert>The replay changed. Refresh the executive report before opening evidence.</p><button onclick="go(10)">Refresh report</button>'
   return false
  }
  return true
 }
 async function matched(){
  run=data.run-1
  if(!await ensureReplay())return
  if(snapshots){go(2);filter=0;draw()}
 }
 async function transaction(i){
  const ref=data.items[i].ref
  run=data.run-1
  if(!await ensureReplay())return
  const index=records(run).findIndex(r=>r.purchase_ref===ref)
  if(index>=0)go(4,index)
  else go(10)
 }
 function caseAt(i){const c=data.operations.cases[i];ops.jump(c.ref,c.run)}
 return {open,drill,transaction,caseAt,matched}
})()
