const ops=(()=>{
 const token='rq-ops'
 if(!window.hosted&&location.hash.startsWith('#ops=')){
  sessionStorage.setItem(token,location.hash.slice(5))
  history.replaceState(null,'','#cases')
 }
 let pending,term='',offset=0,scale=false,state,ref='',filter='Active',selectedRun=1,timer,serial=0
 const local=t=>new Date(t).toLocaleString()
 const due=c=>Math.ceil((Date.parse(c.due)-Date.now())/60000)
 const time=c=>c.status==='Closed'?'Closed':due(c)<=0?tag(-due(c)+'m overdue','bad'):tag(due(c)+'m left',due(c)<30?'warn':'good')
 async function api(body){
  const res=await fetch('/api/cases',{method:'POST',headers:{'Content-Type':'application/json',...(window.hosted?{}:{'X-Ops-Key':sessionStorage.getItem(token)||''})},body:JSON.stringify({...body,source:scale?"scale":"demo"})})
  const data=await res.json()
  if(!res.ok)throw Error(data.error)
  return data
 }
 async function open(target='',r=run+1){
  if(pending){[target,r]=pending;pending=null}
  ref=target;selectedRun=r;clearTimeout(timer)
  const ticket=++serial
  view.innerHTML='<h1>Case operations</h1><p>Loading PostgreSQL queue…</p>'
  try{
   const next=await api({op:'list',ref:target})
   if(page!==9||ticket!==serial)return
   state=next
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
   state=result
   render()
   document.getElementById('caseNotice').textContent=op==='import'?'Queue synchronized. Older snapshots and closed cases were skipped.':'Event recorded.'
  }catch(e){msg.textContent=e.message}
 }
 function detail(c){
  const own=state.user===c.owner,checker=state.checker
  const available=c.status!=='Closed'&&(own||checker)
  const button=(op,label)=>`<button class="${['submit','approve'].includes(op)?'primary':''}" value="${op}">${label}</button>`
  return `<div class=box><section><h2>${esc(c.ref)} · ${esc(c.result)}</h2><button onclick="ops.open()">Back to queue</button></section>
   <p>${scale?'Historical':'Run 0'+c.run} · ${esc(c.batch)} · Rule ${esc(c.rules)} · ${tag(c.status)} ${c.escalated?tag('Escalated','bad'):''}</p>
   <p>Cleared ${money(c.cleared)} · Posted ${money(c.posted)} · Owner ${esc(c.owner)} · Due ${local(c.due)} ${time(c)}</p>
   <p>${esc(c.records.join(' · '))}</p><button onclick="ops.evidence()">Transaction 360° →</button>
   ${c.reason?'<p>Submitted by '+esc(c.maker)+' · '+esc(c.reason)+'</p>':''}
   ${available?`<form style="display:block" onsubmit="event.preventDefault();if(event.submitter)ops.act(event.submitter.value,this)">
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
 function render(){
  clearTimeout(timer)
  const rows=state.cases
  const active=rows.filter(c=>c.status!=='Closed'),closed=rows.filter(c=>c.closed)
  const late=active.filter(c=>due(c)<=0)
  const escalated=active.filter(c=>c.escalated)
  const selected=rows.find(c=>c.ref===ref)
  const sets={Active:active,Mine:active.filter(c=>c.owner===state.user),Review:active.filter(c=>c.status==='Review'),Escalated:escalated,Overdue:late,Closed:closed}
  const metrics=[['Active cases',active.length,'Assigned automatically'],['Awaiting review',sets.Review.length,'Independent checker'],['Overdue',late.length,escalated.length+' escalated'],['Closed',closed.length,closed.filter(c=>c.closed<=c.due).length+' within SLA']]
  const analyst=state.analyst
  const visible=sets[filter].filter(c=>c.ref.toUpperCase().includes(term))
  if(offset>=visible.length)offset=0
  view.innerHTML=`<section><div><h1>Case operations</h1><p>${window.cloudCases?'Lakebase':'PostgreSQL'} · ${esc(state.user)} · ${analyst?'Analyst':state.checker?'Checker':'Reader'} · ${scale?'90-day history':'Issuer replay'}</p></div>
   <div class=row><button onclick="ops.toggle()">${scale?"Show replay":"Show history"}</button><button onclick="ops.refresh()">Refresh</button>${window.hosted||state.user==='reader'?'':`<button onclick="sessionStorage.removeItem('rq-ops');location.reload()">Sign out</button>`}</div></section>
   <div class=stats>${metrics.map(([k,n,sub])=>`<div class=box>${k}<b>${n}</b><small>${sub}</small></div>`).join('')}</div>
   <div class=box><section><b>Active workload　${Object.entries(state.workload).map(([n,v])=>esc(n)+' · '+v).join('　')}</b>
   ${scale?'<b>90-day history</b>':analyst?`<div class=row><select aria-label="Import run" onchange="ops.choose(+this.value)">${[1,2,3].map(i=>`<option value="${i}" ${i===selectedRun?'selected':''}>Run 0${i}</option>`).join('')}</select><button class=primary onclick="ops.act('import')">Sync exceptions</button></div>`:'<small>Analysts sync new exceptions.</small>'}</section>
   <small>${scale?(window.cloudCases?'Historical exceptions synchronize when an analyst opens this queue.':'History syncs on workbench load. Changed decisions reopen active reviews.'):'Default rules only · Sync updates all active cases. Newer evidence returns pending reviews to the analyst.'}</small><p role=status id=caseNotice></p></div>
   ${selected?detail(selected):`<div class=box>${ref?'<p>No case for '+esc(ref)+' yet.</p>':''}
    <section><h2>Work queue</h2><form onsubmit="event.preventDefault();ops.find(this.elements.reference.value)">
    <input type=search name=reference maxlength=55 aria-label="Case reference" placeholder="Find reference"><button>Search</button>
    ${term?'<button type=button onclick="ops.clear()">Clear</button>':''}</form><select aria-label="Case filter" onchange="ops.filter(this.value)">${Object.keys(sets).map(s=>`<option ${filter===s?'selected':''}>${s}</option>`).join('')}</select></section>
    ${visible.length>25?`<section><small>${offset+1}–${Math.min(offset+25,visible.length)} of ${visible.length}</small><div><button onclick="ops.move(-25)" ${offset?'':'disabled'}>Previous</button><button onclick="ops.move(25)" ${offset+25>=visible.length?'disabled':''}>Next</button></div></section>`:''}
    <table><tr><th>Reference</th><th>Exception</th><th>Owner</th><th>Status</th><th>SLA</th></tr>
    ${visible.slice(offset,offset+25).map(c=>`<tr onclick="ops.select(${rows.indexOf(c)})"><td><button>${esc(c.ref)}</button></td><td>P${c.priority} · ${esc(c.result)}</td><td>${esc(c.owner)}</td><td>${tag(c.status)} ${c.escalated?tag('Escalated','bad'):''}</td><td>${time(c)}</td></tr>`).join('')}</table>
    ${visible.length?'':'<p>No cases in this queue.</p>'}</div>`}`
  if(!selected)document.querySelector('[name=reference]').value=term
  if(!selected)timer=setTimeout(()=>{if(page===9&&!document.querySelector('[name=reference]:focus'))open(ref,selectedRun)},60000)
 }
 async function evidence(){
  const c=state.cases.find(c=>c.ref===ref)
  if(scale)return archiveDesk.jump(ref.slice(4))
  run=c.run-1
  if(!snapshots){page=0;await load()}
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
 return {find:q=>{term=q.trim().toUpperCase();offset=0;render()},clear:()=>{term='';offset=0;render()},toggle:()=>{scale=!scale;term='';offset=0;filter='Active';open()},open,act,evidence,jump,refresh:()=>open(ref,selectedRun),choose:r=>selectedRun=r,
  move:n=>{offset+=n;render()},select:i=>{ref=state.cases[i].ref;if(window.cloudCases)open(ref,selectedRun);else render()},filter:s=>{filter=s;offset=0;render()}}
})()
