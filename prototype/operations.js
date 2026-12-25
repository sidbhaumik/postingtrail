const ops=(()=>{
 const token='rq-ops'
 if(!window.hosted&&location.hash.startsWith('#ops=')){
  sessionStorage.setItem(token,location.hash.slice(5))
  history.replaceState(null,'','#cases')
 }
 let fetched, pending,term='',offset=0,scale=false,state,ref='',filter='Active',selectedRun=1,timer,serial=0
 const local=t=>new Date(t).toLocaleString()
 const due=c=>Math.ceil((Date.parse(c.due)-Date.now())/60000)
 const time=c=>c.status==='Closed'?'Closed':due(c)<=0?tag(-due(c)+'m overdue','bad'):tag(due(c)+'m left',atRisk(c)?'warn':'good')
 async function api(body){
  const res=await fetch('/api/cases',{method:'POST',headers:{'Content-Type':'application/json',...(window.hosted?{}:{'X-Ops-Key':sessionStorage.getItem(token)||''})},body:JSON.stringify({...(window.demo?{user:demo.user}:{}),...body,source:scale?"scale":"demo"})})
  const data=await res.json()
  if(!res.ok)throw Error(data.error)
  return data
 }
 async function open(target='',r=run+1){
  if(pending){[target,r]=pending;pending=null}
  ref=target;selectedRun=r;clearTimeout(timer)
  const ticket=++serial
  view.innerHTML='<h1>Case operations</h1><p>Loading cases…</p>'
  try{
   const next=await api({op:'list',ref:target})
   if(page!==9||ticket!==serial)return
   fetched=Date.now();state=next
   render()
  }catch(e){if(page===9&&ticket===serial)view.innerHTML='<p>'+esc(e.message)+'</p><button onclick="ops.open()">Retry</button>'}
 }
 async function act(op,form){
  const c=state.cases.find(c=>c.ref===ref)
  const data=form?Object.fromEntries(new FormData(form)):{}
  const msg=document.getElementById('caseNotice')
  if(op==='submit'&&(!data.reason||!data.evidence.trim())){
   msg.textContent='Choose a resolution and enter a supporting record or ticket ID.'
   return
  }
  const ticket=++serial
  msg.textContent=op==='import'?'Checking warehouse evidence…':'Saving…'
  try{
   const result=await api({...data,op,ref,version:c?.version,run:selectedRun})
   if(ticket!==serial||page!==9)return
   fetched=Date.now();state=result
   render()
   document.getElementById('caseNotice').textContent=op==='import'?'Queue synchronized. Older snapshots and closed cases were skipped.':'Event recorded.'
  }catch(e){msg.textContent=e.message}
 }
 const current=()=>state.cases.find(c=>c.ref===ref)
 function download(){
  const c=current()
  const file=new Blob([JSON.stringify({reference:c.ref,version:c.version,events:c.events},null,2)],{type:'application/json'})
  const link=document.createElement('a')
  link.href=URL.createObjectURL(file)
  link.download=c.ref.replace(/[^a-z0-9-]/gi,'_')+'-audit.json'
  link.click()
  setTimeout(()=>URL.revokeObjectURL(link.href),1000)
 }
 async function brief(button){
  const c=current(),panel=document.getElementById('caseBrief')
  button.disabled=true
  panel.textContent='Checking case evidence…'
  try{
   const data=await api({op:'brief',ref:c.ref,version:c.version})
   panel.innerHTML='<small>'+esc(data.model)+' · v'+c.version+' · Verify before acting</small>'+
    (data.claims.length?data.claims.map(x=>'<p>'+esc(x.text)+'</p><small>'+x.sources.map(k=>esc(k)+' · '+esc(data.evidence[k])).join('<br>')+'</small>').join(''):'<p>No supported summary. Review the linked records.</p>')
  if(window.aiQuality)panel.innerHTML+=aiQuality.feedback(data)
  }catch(e){panel.textContent=e.message}
  finally{button.disabled=false}
 }
 function atRisk(c){
  const threshold=c.warnAt?Date.parse(c.warnAt):Date.parse(c.due)-(Date.parse(c.due)-Date.parse(c.created))/4
  return due(c)>0&&Date.now()>=threshold
 }
 function supervisor(active,closed,risk){
  const hours=c=>Math.max(0,(Date.now()-Date.parse(c.created))/3600000)
  const owners=[...new Set([...Object.keys(state.workload),...closed.map(c=>c.owner),...active.map(c=>c.owner)])]
  return `<details class=box id=supervisor><summary>Supervisor overview · ${risk.length} due soon · ${active.filter(c=>hours(c)>=24).length} open ≥ 24h</summary>
   <p>Queue fetched ${local(fetched)} · Refresh to update · Due soon follows each opening policy. Gap sums absolute posting differences.</p>
   <table><tr><th>Owner</th><th>Active</th><th>Due soon</th><th>Overdue</th><th>Oldest</th><th>Gap</th><th>Closed on time / closed</th></tr>
   ${owners.map(n=>{
    const work=active.filter(c=>c.owner===n),done=closed.filter(c=>c.owner===n)
    return `<tr><td>${esc(n)}</td><td>${work.length}</td><td>${work.filter(atRisk).length}</td><td>${work.filter(c=>due(c)<=0).length}</td><td>${work.length?Math.floor(Math.max(...work.map(hours)))+'h':'—'}</td><td>${money(work.reduce((s,c)=>s+Math.abs(c.posted-c.cleared),0))}</td><td>${done.filter(c=>Date.parse(c.closed)<=Date.parse(c.due)).length} / ${done.length}</td></tr>`
   }).join('')}</table></details>`
 }
 function detail(c){
  const own=state.user===c.owner,checker=state.checker
  const available=c.status!=='Closed'&&(own||checker)
  const button=(op,label)=>`<button class="${['submit','approve'].includes(op)?'primary':''}" value="${op}">${label}</button>`
  return `<div class=box><section><h2>${esc(c.ref)} · ${esc(c.result)}</h2><button onclick="ops.open()">Back to queue</button></section>
   <p>${scale?'Historical':'Run 0'+c.run} · ${esc(c.batch)} · Rule ${esc(c.rules)} · ${tag(c.status)} ${c.escalated?tag('Escalated','bad'):''}</p>
   <p>Cleared ${money(c.cleared)} · Posted ${money(c.posted)} · Owner ${esc(c.owner)} · Due ${local(c.due)} ${time(c)}</p>
   <p>${esc(c.records.join(' · '))}</p><button onclick="ops.evidence()">Transaction 360° →</button>
   <button onclick="ops.download()">Download audit JSON</button>
   ${window.cloudCases?'<button onclick="ops.brief(this)">AI case brief</button><div id=caseBrief role=status></div>':''}
   <p>${c.policy?esc(c.policy)+' · '+c.slaMinutes+' min · '+esc(c.routing)+' at opening · Opening gap '+money(c.openingGap):'Original SLA retained'} · ${c.status==='Closed'?'Closed':atRisk(c)?'Due soon':'Deadline '+local(c.due)}</p>
   ${c.reason?'<p>Submitted by '+esc(c.maker)+' · '+esc(c.reason)+'</p>':''}
   ${available?`<form style="display:block" onsubmit="event.preventDefault();if(event.submitter)ops.act(event.submitter.value,this)">
   ${(window.cloudCases||window.demo)&&own&&c.status==='Open'&&!scale?caseAgent.offer(c):''}
   <input style="width:100%" name=note placeholder="Investigation note or decision reason" required maxlength=1000>
   <input style="width:100%;margin:10px 0" name=evidence maxlength=200 placeholder="Supporting record or ticket ID · required for submission">
   <div class=row>${own?button('note','Add note'):''}
   ${!c.escalated?button('escalate','Escalate'):''}
   ${own&&c.status==='Open'?['Blocked','Pending'].includes(c.result)?'<small>Import a later run before submitting.</small>':`<select name=reason aria-label="Resolution code"><option value="">Choose resolution</option>${state.reasons.filter(s=>c.matched||s!=='Posting verified').map(s=>'<option>'+esc(s)+'</option>').join('')}</select>${button('submit','Submit for review')}`:''}
   ${checker&&c.status==='Review'?button('return','Return to analyst')+button('approve','Approve closure'):''}
   ${checker&&c.status==='Open'?'<select name=owner aria-label="New owner">'+Object.keys(state.workload).map(n=>'<option>'+esc(n)+'</option>').join('')+'</select>'+button('assign','Assign'):''}
   </div></form>`:''}</div>
   <div class=box><h2>Case history · ${c.version} events</h2>
   ${c.events.slice().reverse().map(e=>`<div class=line><b>${esc(e.action)} · ${esc(e.actor)}</b>　<small>${local(e.time)}</small><p>${esc(e.note)} ${esc(e.evidence)}</p>
   <details><summary>${scale?'History v'+e.state.run:'Run 0'+e.state.run} · ${esc(e.state.result)} · ${esc(e.state.owner)}</summary><p>${esc(e.state.records.join(', '))} · ${esc(e.state.reason||e.state.status)}</p></details></div>`).join('')}</div>`
 }
 const sequence=['Opened','SLA warning','SLA escalation']
 function labResult(c){
  const correctOwner=c.owner===(c.ref==='LAB-01'?'Duplicate specialist':'Generalist')
  const start=Date.parse(c.created)
  const valid=correctOwner&&Date.parse(c.warnAt)-start===180000&&Date.parse(c.due)-start===240000&&
   c.events.every((e,i)=>e.action===sequence[i]&&(!i||e.actor==='system'&&
     Math.abs(Date.parse(e.time)-Date.parse(i===1?c.warnAt:c.due))<=5000&&
     Date.parse(e.time)>=Date.parse(i===1?c.warnAt:c.due)))
  return valid&&c.events.length===3&&c.escalated
 }
 function labCard(c,now){
  const start=Date.parse(c.created),end=Date.parse(c.due)
  const pct=Math.min(100,Math.max(0,100*(now-start)/(end-start)))
  const next=Date.parse(c.warned?c.due:c.warnAt)
  const status=c.escalated?tag(labResult(c)?'Passed':'Check timing',''+(labResult(c)?'good':'bad')):
    now>=next?tag('Waiting for worker','warn'):c.warned?tag('Due soon','warn'):tag('On track','good')
  return `<div class=box><section><h2>${esc(c.ref)} · ${esc(c.result)}</h2>${status}</section>
   <p>${esc(c.owner)} · ${esc(c.routing)} · ${money(c.openingGap)} gap · ${c.ref==='LAB-01'?'Exception rule':'Gap ≥ $1,000'} · ${c.slaMinutes} min</p>
   <progress aria-label="Elapsed SLA" max=100 value="${pct}" style="width:100%"></progress>
   <table><tr><th>Event</th><th>Target</th><th>Recorded</th><th>Actor</th></tr>
   ${sequence.map((label,i)=>{
     const event=c.events.find(e=>e.action===label)
     return `<tr><td>${label}</td><td>${local([c.created,c.warnAt,c.due][i])}</td><td>${event?local(event.time):c.escalated?'Missed':'Pending'}</td><td>${event?esc(event.actor):'—'}</td></tr>`
   }).join('')}</table></div>`
 }
 async function lab(start=false){
  clearTimeout(timer)
  const ticket=++serial
  if(start||!document.getElementById('labResults'))view.innerHTML='<h1>Workflow Simulation Lab</h1><p>Loading Lakebase events…</p>'
  try{
   const data=await api({op:start?'simulate':'lab'})
   if(page!==9||ticket!==serial)return
   const running=data.cases.some(c=>!c.escalated)
   const passed=data.cases.filter(labResult).length
   view.innerHTML=`<section><div><h1>Workflow Simulation Lab</h1><p>Lakebase · Shared synthetic run · Isolated from business queues</p></div>
    <button onclick="ops.open()">Back to cases</button></section>
    <div class=box><section><h2>${running?'Monitoring two cases':data.run?passed+' of 2 passed':'Four-minute SLA test'}</h2>
    <div class=row><button onclick="ops.lab()">Refresh lab</button>
    ${data.run?'<button onclick="ops.report()">Download run JSON</button>':''}
    ${data.canStart&&!running?'<button class=primary onclick="ops.lab(true)">Start 4-minute run</button>':''}</div></section>
    <p>Two simulated analysts · P2 starts at 8 minutes. Each rule shortens it to 4 minutes. Expect one warning at 3 minutes and one escalation at 4 minutes, each within 5 seconds of its target.</p>
    <small>${data.run?'Run '+esc(data.run.slice(0,8))+' · ':''}Checked ${local(data.now)}${running?' · Refreshes every 5 seconds':''}${!data.canStart?' · Analysts start runs. Refresh to see a new run.':''}</small></div>
    <div id=labResults>${data.cases.map(c=>labCard(c,Date.parse(data.now))).join('')||'<p>No runs yet. Start a run to verify assignment and event timing.</p>'}</div>`
   lastLab=data
   if(running)timer=setTimeout(()=>{if(page===9&&ticket===serial)lab()},5000)
  }catch(e){
   if(page===9&&ticket===serial)view.innerHTML='<h1>Workflow Simulation Lab</h1><p>'+esc(e.message)+'</p><button onclick="ops.lab()">Retry</button> <button onclick="ops.open()">Back to cases</button>'
  }
 }
 let lastLab
 function report(){
  const link=document.createElement('a')
  link.href=URL.createObjectURL(new Blob([JSON.stringify(lastLab,null,2)],{type:'application/json'}))
  link.download='sla-'+lastLab.run+'.json'
  link.click()
  setTimeout(()=>URL.revokeObjectURL(link.href),1000)
 }
 function render(){
  clearTimeout(timer)
  const rows=state.cases
  const active=rows.filter(c=>c.status!=='Closed'),closed=rows.filter(c=>c.closed)
  const late=active.filter(c=>due(c)<=0)
  const escalated=active.filter(c=>c.escalated)
  const selected=rows.find(c=>c.ref===ref)
  const sets={Active:active,Mine:active.filter(c=>c.owner===state.user),'Due soon':active.filter(atRisk),Review:active.filter(c=>c.status==='Review'),Escalated:escalated,Overdue:late,Closed:closed}
  const metrics=[['Active cases',active.length,'Assigned automatically'],['Awaiting review',sets.Review.length,'Independent checker'],['Overdue',late.length,escalated.length+' escalated'],['Closed',closed.length,closed.filter(c=>c.closed<=c.due).length+' within SLA']]
  const analyst=state.analyst
  const visible=sets[filter].filter(c=>c.ref.toUpperCase().includes(term))
  if(offset>=visible.length)offset=0
  view.innerHTML=`<section><div><h1>Case operations</h1><p>${window.demo?'Kept in memory · Resets when the demo stops':window.cloudCases?'Lakebase':'PostgreSQL'} · ${esc(state.user)} · ${analyst?'Analyst':state.checker?'Checker':'Reader'} · ${scale?'90-day history':'Issuer replay'}</p></div>
   <div class=row>${window.cloudCases&&!selected?'<button onclick="ops.rules()">Workflow policies</button><button onclick="ops.lab()">Simulation lab</button>':''}${window.demo?'':`<button onclick="ops.toggle()">${scale?"Show replay":"Show history"}</button>`}<button onclick="ops.refresh()">Refresh</button>${window.hosted||state.user==='reader'?'':`<button onclick="sessionStorage.removeItem('rq-ops');location.reload()">Sign out</button>`}</div></section>
   ${selected?'<p role=status id=caseNotice></p>':`<div class=stats>${metrics.map(([k,n,sub])=>`<div class=box>${k}<b>${n}</b><small>${sub}</small></div>`).join('')}</div>`}
   ${state.checker&&!selected?supervisor(active,closed,sets['Due soon']):''}
   ${selected?'':`<div class=box><section><b>Active workload　${Object.entries(state.workload).map(([n,v])=>esc(n)+' · '+v).join('　')}</b>
   ${scale?'<b>90-day history</b>':analyst?`<div class=row><select aria-label="Import run" onchange="ops.choose(+this.value)">${[1,2,3].map(i=>`<option value="${i}" ${i===selectedRun?'selected':''}>Run 0${i}</option>`).join('')}</select><button class=primary onclick="ops.act('import')">Sync exceptions</button></div>`:'<small>Analysts sync new exceptions.</small>'}</section>
   <small>${scale?(window.cloudCases?'Historical exceptions synchronize when an analyst opens this queue.':'History syncs on workbench load. Changed decisions reopen active reviews.'):'Default rules only · Sync updates all active cases. Newer evidence returns pending reviews to the analyst.'}</small><p role=status id=caseNotice></p></div>`}
   ${window.demo?demo.roles(selected):''}
   ${selected?detail(selected):`<div class=box>${ref?'<p>No case for '+esc(ref)+' yet.</p>':''}
    <section><h2>Work queue</h2><form onsubmit="event.preventDefault();ops.find(this.elements.reference.value)">
    <input type=search name=reference maxlength=55 aria-label="Case reference" placeholder="Find reference"><button>Search</button>
    ${term?'<button type=button onclick="ops.clear()">Clear</button>':''}</form><select aria-label="Case filter" onchange="ops.filter(this.value)">${Object.keys(sets).map(s=>`<option ${filter===s?'selected':''}>${s}</option>`).join('')}</select></section>
    ${visible.length>25?`<section><small>${offset+1}–${Math.min(offset+25,visible.length)} of ${visible.length}</small><div><button onclick="ops.move(-25)" ${offset?'':'disabled'}>Previous</button><button onclick="ops.move(25)" ${offset+25>=visible.length?'disabled':''}>Next</button></div></section>`:''}
    <table><tr><th>Reference</th><th>Exception</th><th>Owner</th><th>Status</th><th>SLA</th></tr>
    ${visible.slice(offset,offset+25).map(c=>`<tr onclick="ops.select(${rows.indexOf(c)})"><td><button>${esc(c.ref)}</button></td><td>P${c.priority} · ${esc(c.result)}</td><td>${esc(c.owner)}</td><td>${tag(c.status)} ${c.escalated?tag('Escalated','bad'):''}</td><td>${time(c)}</td></tr>`).join('')}</table>
    ${visible.length?'':'<p>No cases in this queue.</p>'}</div>`}`
  if(!selected)document.querySelector('[name=reference]').value=term
  if(!selected)timer=setTimeout(()=>{if(page===9&&!document.querySelector('[name=reference]:focus')&&!document.querySelector('#supervisor[open]'))open(ref,selectedRun)},60000)
 }
 async function evidence(){
  const c=state.cases.find(c=>c.ref===ref)
  if(scale)return archiveDesk.jump(ref.slice(4))
  run=c.run-1
  if(!snapshots){page=0;if(!await load())return}
  if(!snapshots)return
  const i=records(run).findIndex(x=>x.purchase_ref===ref)
  if(i>=0)go(4,i)
  else go(9)
 }
 function jump(target,r){
  if(!target || typeof target!=='string')return
  scale=target.startsWith('S90:')
  term='';offset=0;filter='Active'
  page=9
  history.replaceState(null,'','#cases')
  pending=[target,r]
  draw()
  scrollTo(0,0)
 }
 const editor=window.cloudCases?createRuleEditor(api,local,()=>page===9):null
 function rules(version){clearTimeout(timer);serial++;return editor(version)}
 return {rules,lab,report,download,brief,find:q=>{term=q.trim().toUpperCase();offset=0;render()},clear:()=>{term='';offset=0;render()},toggle:()=>{scale=!scale;term='';offset=0;filter='Active';open()},open,act,evidence,jump,refresh:()=>open(ref,selectedRun),choose:r=>selectedRun=r,
  move:n=>{offset+=n;render()},select:i=>{ref=state.cases[i].ref;if(window.cloudCases)open(ref,selectedRun);else render()},filter:s=>{filter=s;offset=0;render()}}
})()
