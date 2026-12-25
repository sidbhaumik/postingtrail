const caseAgent=(()=>{
 let active=null,initialized=false
 const goals=['Investigate the payment and recommend the next policy step.',
  'Explain the posting discrepancy and identify missing evidence.',
  'Review customer and merchant activity and explain what needs independent review.']
 const matches=(x,a=active)=>a&&a.ref===x.purchase_ref&&a.run===x.run_id&&a.revision===revisionId
 async function start(form){
  if(active?.pending)return
  const x=records(run)[selected]
  const job=active={ref:x.purchase_ref,run:x.run_id,revision:revisionId,question:form.elements.goal.value.trim(),
    simulate:form.elements.simulate.checked,pending:true}
  render()
  try{
   const response=await fetch('/api/investigate',{signal:AbortSignal.timeout(240000),method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({agent:true,run:job.run,ref:job.ref,revision:job.revision,question:job.question,simulate:job.simulate})})
   if(!response.ok)throw Error(response.status===409?'Snapshot changed. Refresh before running again.':
     response.status===403?'Analyst or checker access required.':'Investigation unavailable. Check Databricks access and retry.')
   const data=await response.json()
   if(data.packet.ref!==job.ref||data.packet.run!==job.run)throw Error('Evidence mismatch. Refresh and retry.')
   job.data=data
  }catch(e){job.error=e.name==='TimeoutError'?'The investigation timed out. Check the source records before retrying.':e.message}
  job.pending=false
  if(page===16)render()
 }
 function report(data){
  const p=data.packet
  const detail=(k,v)=>`<details><summary>${esc(k)}</summary><p>${esc(v)}</p></details>`
  return `<section><div><h2>Investigation report · ${esc(p.ref)}</h2><small>${esc(p.id)} · ${esc(p.asOf)}</small></div>
   <button onclick="caseAgent.download()">Export evidence JSON</button></section>
   <div class=grid><div class=box><h2>Investigation steps</h2>
   ${p.steps.map(([k,v])=>`<section class=line><span>${esc(k)}</span><b>${esc(v)}</b></section>`).join('')}
   <small>Policy index · ${esc(p.revision?.slice(0,12)||'Unavailable')}</small></div>
   <div class=box><h2>Relationship evidence</h2>
   <p>${p.flags.map(f=>tag(f,'warn')).join(' ')||'No configured indicators triggered.'}</p>
   <p>${esc(p.device||'No device evidence used.')} Device simulations are excluded from the AI draft.</p>
   ${Object.entries(p.links).map(([k,v])=>`<details><summary>${esc(k)} · ${v.length} linked purchases</summary>
    ${v.map(r=>`<p>${esc(r.ref)} · ${esc(r.at)} · ${money(r.cents)}</p>`).join('')}</details>`).join('')}
   <small>${esc(p.rule)}. These signals alone cannot establish fraud.</small></div></div>
   <div class=box><section><h2>AI draft</h2>${tag(p.ready?'Analyst review required':'Held · evidence review only',p.ready?'good':'warn')}</section>
   <p>${esc(p.goal)}</p>
   ${p.ready?'':'<p>Transfer disabled. Check source completeness, posting status, model availability and policy citations. All claims require support from both judges.</p>'}
   ${data.claims.map((c,i)=>`<div class=line><p>${esc(c.text)}</p>${aiQuality.verdict(data.semantic,i)}${c.sources.map(k=>detail(k,data.evidence[k])).join('')}</div>`).join('')}
   ${p.ready&&window.demo?'<p>In the full app, an analyst reviews this draft, then a separate checker approves the case.</p>':p.ready?`<label><input type=checkbox onchange="caseAgent.ack(this.checked)" ${active.reviewed?'checked':''}> I reviewed the evidence and draft</label>
   <button id=agentHandoff class=primary ${active.reviewed?'':'disabled'} onclick="caseAgent.handoff()">Review in Cases →</button>
   <p>Only an owned open case on the same run can accept the draft. Submission and checker approval remain separate.</p>`:''}
   <details><summary>All source records and policies</summary>${Object.entries(data.evidence).map(([k,v])=>detail(k,v)).join('')}</details></div>`
 }
 function render(){
  initialized=true
  const rows=records(run),x=rows[selected],a=matches(x)?active:null
  view.innerHTML=`<section><div><h1>Investigation agent</h1><p>${window.demo?'Recorded AI runs':'Databricks Gold'} · Synthetic issuer replay · Read only</p></div>
    <button onclick="go(4,selected)">Transaction 360°</button></section>
   <div class=box><div class=row><select aria-label="Agent purchase" onchange="go(16,+this.value)">
   ${rows.map((r,i)=>`<option value="${i}" ${i===selected?'selected':''}>${esc(r.purchase_ref)} · ${esc(r.merchant_name)} · ${money(r.cents)}</option>`).join('')}</select>
   <select aria-label="Agent run" onchange="change(this.value)">${times.map((t,i)=>`<option value="${i}" ${i===run?'selected':''}>Run 0${i+1} · ${t} CT</option>`).join('')}</select>
   <button onclick="load()">Refresh snapshot</button></div>
   <form style="display:block" onsubmit="event.preventDefault();caseAgent.start(this)">
   <p><select name=goal aria-label="Investigation objective" style="width:100%">${(window.demo?[demo.goal]:goals).map(g=>`<option ${g===a?.question?'selected':''}>${esc(g)}</option>`).join('')}</select></p>
   <label><input type=checkbox name=simulate ${a?.simulate?'checked':''}> Include simulated device evidence</label>
   <button class=primary ${active?.pending||window.demo&&!demo.has(x)?'disabled':''}>${window.demo?'Replay investigation':'Run investigation'}</button></form>
   <small>${window.demo?'Checks issuer records, related activity, matching and policy, using recorded model replies.':'Checks issuer records, related activity, matching and policy. Sends selected evidence to Databricks models with two additional judgments per claim.'}</small></div>${window.demo?demo.runs(x):''}
   ${active?.pending?`<div class=box role=status>Investigating ${esc(active.ref)} · Run ${active.run} · Collecting records and checking citations…</div>`:''}
   ${a?.error?`<p role=alert>${esc(a.error)}</p>`:''}${a?.data?report(a.data):''}`
 }
 function eligible(c){
  return active?.reviewed&&active.data?.packet.ready&&active.revision===revisionId&&active.ref===c.ref&&active.run===c.run&&c.status==='Open'
 }
 function offer(c){
  return eligible(c)?`<button type=button onclick="caseAgent.fill(this.form)">Use reviewed investigation draft</button>`:''
 }
 function fill(form){
  const a=active
  if(!a?.reviewed||!a.data?.packet.ready||a.revision!==revisionId)return
  const note=a.data.claims.map(c=>c.text).join(' ')
  if(form.elements.note.value||form.elements.evidence.value||note.length>1000){
   document.getElementById('caseNotice').textContent='Existing fields or a long draft require manual entry. No fields changed.'
   return
  }
  form.elements.note.value=note
  form.elements.evidence.value=a.ref+' · Run '+a.run+' · '+a.data.packet.id+' · '+a.data.evidence.policy.split(' · ')[0]
 }
 function download(){
  const link=document.createElement('a')
  link.href=URL.createObjectURL(new Blob([JSON.stringify(active.data,null,2)],{type:'application/json'}))
  link.download=active.ref+'-run-'+active.run+'-investigation.json'
  link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000)
 }
 return {initialized:()=>initialized,start,render,offer,fill,download,
  ack(v){active.reviewed=v;document.getElementById('agentHandoff').disabled=!v},
  handoff(){if(active?.reviewed&&active.data?.packet.ready&&matches(records(run)[selected]))ops.jump(active.ref,active.run)}}
})()
