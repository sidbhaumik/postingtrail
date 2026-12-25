window.riskDesk=(()=>{
 let report,selected=1,tab='Overview',busy=false
 const status=t=>t.result.decisions[0].status
 const mismatch=t=>status(t)!==t.example.target
 const outstanding=t=>!t.history.resolve&&(mismatch(t)||t.history.review?.label&&t.history.review.label!==status(t))
 const percent=(n,d)=>d?(100*n/d).toFixed(1)+'%':'—'
 function aggregate(rows){
  const groups=new Map()
  for(const r of rows){
   const key=JSON.stringify([r.day,r.model,r.prompt])
   if(!groups.has(key))groups.set(key,{...r,total:0,missing:0,supported:0,risk:0,split:0})
   const g=groups.get(key)
   g.total+=r.count
   if(r.status==='unavailable')g.missing+=r.count
   else if(r.status==='supported')g.supported+=r.count
   else if(r.status==='disputed')g.split+=r.count
   else g.risk+=r.count
  }
  return [...groups.values()]
 }
 async function request(body){
  const r=await fetch('/api/quality',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
  if(!r.ok)throw Error(r.status===403?'Access denied or review already recorded.':'Request failed. Refresh to verify the latest record.')
  return r.json()
 }
 async function open(body){
  if(busy){view.innerHTML="<p>Evaluation in progress…</p>";return}
  busy=true
  view.innerHTML='<div class=box role=status>'+ (['run','retest'].includes(body?.action)?'Checking the claim with two judges…':'Loading governance records…')+'</div>'
  const active=view.firstChild
  try{
   if(body){await request(body);tab=body.action==='retest'?'Calibration':'Review queue'}
   report=await request({action:'report'})
   if(active.isConnected)show(tab)
  }catch(e){if(active.isConnected)active.innerHTML=esc(e.message)+' <button onclick="go(14)">Refresh</button>'}
  finally{busy=false;if(page===14&&!active.isConnected&&!document.getElementById('riskContent'))open()}
 }
 function overview(){
  const groups=aggregate(report.trends)
  const sum=k=>groups.reduce((n,g)=>n+g[k],0)
  const checked=sum('total')-sum('missing')
  const cards=[['Evaluated claims',checked,sum('missing')+' unavailable'],['Groundedness',percent(sum('supported'),checked),'Both judges support'],['Potential hallucinations',percent(sum('risk'),checked),sum('split')+' disputed separately'],['Open findings',report.trials.filter(outstanding).length,'Synthetic tests · all time']]
  return `<div class=stats>${cards.map(([k,v,h])=>`<div class=box>${k}<b>${v}</b><small>${h}</small></div>`).join('')}</div>
   <div class=box style="overflow:auto"><h2>Claim quality by model and prompt</h2>
   <p>Last 30 days · UTC · Only opted-in claims with two valid votes enter the rates. Different question mixes can affect comparisons.</p>
   ${groups.length?`<table><tr><th>Day</th><th>Model / prompt</th><th>Evaluated</th><th>Grounded</th><th>Potential hallucinations</th><th>Disputed</th><th>Unavailable</th></tr>
   ${groups.map(g=>`<tr><td>${esc(g.day)}</td><td>${esc(g.model)}<br><code>${esc(g.prompt)}</code></td><td>${g.total-g.missing}</td><td>${percent(g.supported,g.total-g.missing)} <meter max="${g.total-g.missing||1}" value="${g.supported}" style="display:block"></meter></td><td>${percent(g.risk,g.total-g.missing)}</td><td>${g.split}</td><td>${g.missing}</td></tr>`).join('')}</table>`:'No checked claims recorded.'}</div>
   <button onclick="aiQuality.open()">Response performance & feedback →</button>`
 }
 function evidence(x){
  return `<small>${esc(x.area)} · Test ${x.id}</small><p>${esc(x.evidence)}</p><b>Candidate claim</b><p>${esc(x.claim)}</p>Expected · ${tag(x.target,'')}`
 }
 function benchmark(){
  const x=report.bank[selected-1]
  const latest=new Map(report.trials.filter(t=>t.dataset===report.dataset).reverse().map(t=>[t.example.id,t]))
  return `<div class=box><h2>Banking benchmark</h2><p>${latest.size} of ${report.bank.length} claims tested · ${[...latest.values()].filter(mismatch).length} latest mismatches · Dataset ${report.dataset}</p>
  <select aria-label="Test claim" style="max-width:100%" onchange="riskDesk.choose(+this.value)">${report.bank.map(b=>`<option value="${b.id}" ${selected===b.id?'selected':''}>${latest.has(b.id)?'✓ ':''}${b.id} · ${esc(b.area)} · ${esc(b.claim)}</option>`).join('')}</select>
  <div class=line>${evidence(x)}</div><p>Two model calls. Judges see only the claim and evidence. A different checker reviews the result.</p>
  ${report.role==='analyst'?'<button class=primary onclick="riskDesk.run()">Run paired evaluation</button>':'Analysts run tests. Open Review queue to record your verdict.'}</div>`
 }
 function queue(){
  return [...report.trials].sort((a,b)=>Number(!!outstanding(b))-Number(!!outstanding(a))).map(t=>{
   const {review,resolve}=t.history
   const step=review?'resolve':'review'
   return `<details class=box><summary>#${t.id} · ${esc(t.example.area)} · ${tag(status(t),mismatch(t)?'warn':'good')} · ${resolve?'Resolved':outstanding(t)?'Open finding':review?'Reviewed':'Awaiting review'} · ${esc(t.time.slice(0,16))}</summary>
    ${evidence(t.example)}${aiQuality.verdict(t.result,0)}
    <p>Run by ${esc(t.actor)} · Dataset ${t.dataset}</p>
    ${[review,resolve].filter(Boolean).map(h=>`<p><b>${esc(h.step)} · ${esc(h.label)}</b> · ${esc(h.actor)} · ${esc(h.created)}<br>${esc(h.reason)}</p>`).join('')}
    ${t.canReview&&(!review||outstanding(t))?`<form onsubmit="riskDesk.save(event,${t.id},'${step}')">
    <select name=label aria-label="Human verdict">${(review?[review.label]:['supported','unsupported','contradicted']).map(l=>`<option>${l}</option>`).join('')}</select>
    <input name=reason required minlength=8 maxlength=400 placeholder="${review?'Remediation and evidence':'Reason for verdict'}">
    <button class=primary>${review?'Resolve finding':'Record verdict'}</button></form>`:''}</details>`
  }).join('')||'<div class=box>No evaluations yet. Run a claim in Benchmark to start a review.</div>'
 }
 let filter='exceptions',focusId=null,candidate=1
 function calibrationPanel(study,bank,role){
  const {rows,models,retests}=study
  const target=r=>bank[r.id-1].target
  const count=(fn,items=rows)=>items.filter(fn).length
  const correct=(side,items=rows)=>count(r=>r[side].status===target(r),items)
  const score=(side,items=rows)=>percent(correct(side,items),items.length)
  const gate=correct('after')===bank.length&&rows.length===bank.length
  const measures=[
   ['Consensus accuracy',side=>score(side)],
   ['False support',side=>count(r=>r[side].status==='supported'&&target(r)!=='supported')],
   ['Disagreements',side=>count(r=>r[side].status==='disputed')],
   ['Unavailable',side=>count(r=>r[side].status==='unavailable')],
   ...models.map((m,i)=>[m,side=>percent(count(r=>r[side].votes[i]===target(r)),rows.length)])]
  const changes=['improved','regressed','unresolved','stable']
  const shown=rows.filter(r=>filter==='all'||(filter==='exceptions'?r.change!=='stable':r.change===filter))
  const votes=d=>esc(d.status)+' · '+d.votes.map(esc).join(' / ')
  return `<div class=box><section><h2>Judge calibration</h2>${tag(gate?'Benchmark passed':'Release blocked',gate?'good':'bad')}</section>
   <div class=row>${['Rewritten rubric','Focused revision'].map((name,i)=>`<button class="${candidate===i?'primary':''}" onclick="riskDesk.compare(${i})">${name}</button>`).join('')}</div>
   <p>Frozen replay · ${rows.length} claims · ${esc(study.dataset)} · Every pair must match its reference label. The baseline remains active.</p>
   <div class=stats>${changes.map(c=>`<div class=box>${esc(c)}<b>${count(r=>r.change===c)}</b></div>`).join('')}</div>
   <div style="overflow:auto"><table><tr><th>Measure</th><th>Baseline · ${esc(study.baseline)}</th><th>Candidate · ${esc(study.candidate)}</th></tr>
   ${measures.map(([name,f])=>`<tr><td>${esc(name)}</td><td>${f('before')}</td><td>${f('after')}</td></tr>`).join('')}</table></div>
   <details><summary>Compare judge instructions</summary><div class=grid>${[study.original,study.prompt].map(p=>`<p style="white-space:pre-wrap">${esc(p)}</p>`).join('')}</div></details>
   <small>Calibration uses known synthetic cases. Validate on independent examples before promotion.</small></div>
   <div class=box><h2>Claim comparison</h2><div class=row>${['exceptions',...changes,'all'].map(k=>`<button class="${filter===k?'primary':''}" onclick="riskDesk.filterBy('${k}')">${k}</button>`).join('')}</div>
   <p>Votes appear in model order. Retests use two calls and stay separate from the frozen scores and case reviews.</p>
   ${shown.map(r=>`<details class=line ${focusId===r.id?'open':''}><summary>#${r.id} · ${esc(bank[r.id-1].area)} · ${tag(r.change,r.change==='improved'?'good':r.change==='stable'?'':'warn')} · ${esc(r.before.status)} → ${esc(r.after.status)}</summary>
    ${evidence(bank[r.id-1])}<p>Baseline · ${votes(r.before)}<br>Candidate · ${votes(r.after)}</p>
    ${role==='analyst'?`<button onclick="riskDesk.retest(${r.id})">Retest candidate</button>`:''}
    ${retests.filter(t=>t.example===r.id).map(t=>`<p>Retest #${t.id} · ${esc(t.time)} · ${votes(t.result.decisions[0])}</p>`).join('')}</details>`).join('')||'<p>No claims in this group.</p>'}
   <small>Showing matching retests from the latest 100 for this configuration.</small></div>`
 }
 function show(next){
  tab=next
  const tabs={'Overview':overview,'Benchmark':benchmark,Calibration:()=>calibrationPanel(report.calibration[candidate],report.bank,report.role),'Review queue':queue}
  view.innerHTML=`<section><div><h1>AI Quality & Governance</h1><p>Model risk management · ${esc(report.role)}</p></div>
  <div class=row><button onclick="riskDesk.download()">Export audit JSON</button><button onclick="go(14)">Refresh</button></div></section>
  <div class=row style="margin-bottom:18px">${Object.keys(tabs).map(k=>`<button class="${k===tab?'primary':''}" onclick="riskDesk.show('${k}')">${k}</button>`).join('')}</div><div id=riskContent>${tabs[tab]()}</div>`
 }
 function download(){
  const a=document.createElement('a')
  a.href=URL.createObjectURL(new Blob([JSON.stringify({exported:new Date(),...report},null,2)],{type:'application/json'}))
  a.download='postingtrail-model-risk.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)
 }
 return {open,show,aggregate,download,calibrationPanel,
  compare(i){candidate=i;focusId=null;filter='exceptions';show('Calibration')},
  filterBy(k){focusId=null;filter=k;show('Calibration')},
  retest(i){focusId=i;open({action:'retest',dataset:report.dataset,rubric:report.calibration[candidate].candidate,example:i})},
  choose(i){selected=i;show(tab)},
  run(){open({action:'run',dataset:report.dataset,example:selected})},
  save(e,id,action){e.preventDefault();open({action,id,...Object.fromEntries(new FormData(e.target))})}}
})()
