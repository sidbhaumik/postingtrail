window.aiQuality=(()=>{
 const sent=new Map()
 const choices={helpful:'Helpful',incorrect:'Incorrect',citation:'Citation issue',unclear:'Unclear'}
 async function post(action,body){
  const r=await fetch('/api/'+action,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
  if(!r.ok)throw Error(r.status===403?'Access denied or feedback already recorded.':'Request failed. Try again.')
  return r.json()
 }
 function feedback(answer){
  const id=answer?.responseId
  if(!id||!/^[a-f0-9-]{36}$/.test(id))return ''
  return `<div class=line role=status>${sent.has(id)?'Feedback saved · '+choices[sent.get(id)]:`<div class=row><b>Rate this answer</b>${Object.entries(choices).map(([key,label])=>`<button type=button onclick="aiQuality.rate(this,'${id}','${key}')">${label}</button>`).join('')}</div><small>One rating per answer</small>`}</div>`
 }
 async function rate(button,responseId,rating){
  const box=button.closest('[role=status]')
  const buttons=box.querySelectorAll('button')
  buttons.forEach(b=>b.disabled=true)
  try{
   await post('rating',{responseId,rating})
   sent.set(responseId,rating)
   box.textContent='Feedback saved · '+choices[rating]
  }catch(e){box.querySelector('small').textContent=e.message;buttons.forEach(b=>b.disabled=false)}
 }
 const labels={supported:'Supported',unsupported:'Insufficient support',contradicted:'Contradicted',disputed:'Judges disagree',unavailable:'Check unavailable'}
 function verdict(result,i){
  if(!result)return ''
  const decision=result.decisions[i]
  const status=decision.status
  const tone=status==='supported'?'good':status==='contradicted'?'bad':'warn'
  return `<details><summary>${tag(labels[status],tone)} · AI evidence check</summary>
    ${decision.votes.map((v,j)=>`<p>${esc(result.models[j])} · ${labels[v]}</p>`).join('')}
    <small>Rubric ${esc(result.rubric)} · Verify the cited records before acting.</small></details>`
 }
 function semanticPanel(rows){
  if(!rows.length)return '<div class=box><h2>Semantic groundedness</h2><p>No claims checked yet. Enable citation checks in Copilot.</p></div>'
  const counts=key=>rows.filter(r=>r.status===key).reduce((a,r)=>a+r.count,0)
  const total=rows.reduce((a,r)=>a+r.count,0)
  const evaluated=total-counts('unavailable')
  return `<div class=box><section><h2>Semantic groundedness</h2><b>${counts('supported')} of ${evaluated} evaluated claims supported</b></section>
   <div class=row>${Object.keys(labels).map(k=>tag(labels[k]+' · '+counts(k),counts(k)?k==='supported'?'good':k==='contradicted'?'bad':'warn':'')).join('')}</div>
   <p>Opt-in Copilot checks only. Both judges must agree for a supported verdict. Disagreements need review. Unavailable pairs are excluded from the evaluated count.</p>
   <small>${esc([...new Set(rows.map(r=>r.models.join(' + ')+' · '+r.rubric))].join(' / '))}</small></div>`
 }
 async function open(){
  view.innerHTML='<section><div><h1>AI governance</h1><p>Workspace activity · Last 30 days · Lakebase</p></div><div class=row><button onclick="go(14)">AI quality</button><button onclick="aiQuality.open()">Refresh</button><button onclick="go(13)">Workspace access</button></div></section><div id=aiMetrics role=status>Loading response metrics…</div>'
  const panel=document.getElementById('aiMetrics')
  try{
   const {rows,judgments=[]}=await post('quality',{})
   if(!rows.length){panel.innerHTML='<div class=box><h2>No responses yet</h2><p>Generate a case brief or ask Copilot, then refresh.</p></div>';return}
   const sum=k=>rows.reduce((n,r)=>n+r[k],0)
   const rate=(n,d)=>d?Math.round(n/d*100)+'%':'—'
   const cards=[['AI requests',sum('requests'),sum('calls')+' model attempts'],['Generated answers',rate(sum('generated'),sum('requests')),sum('generated')+' returned with citations'],['Rejected outputs',sum('rejected'),'Failed source, format or numeric checks'],['Helpful ratings',rate(sum('helpful'),sum('ratings')),sum('ratings')+' ratings received']]
   panel.innerHTML=`<div class=stats>${cards.map(([label,n,hint])=>`<div class=box>${label}<b>${n}</b><small>${hint}</small></div>`).join('')}</div>
   ${semanticPanel(judgments)}
   <div class=box><h2>Response quality by workflow</h2><p>Latency includes retrieval and retries. An answer can pass validation after an earlier attempt failed.</p>
   <table><tr><th>Workflow / model</th><th>Prompt hash</th><th>Requests</th><th>Generated</th><th>Fallback</th><th>Insufficient</th><th>Errors</th><th>P95</th></tr>
   ${rows.map(r=>`<tr><td><b>${esc(r.surface)}</b><br><small>${esc(r.model)}</small></td><td><code>${esc(r.prompt)}</code></td><td>${r.requests}</td><td>${r.generated}</td><td>${r.fallback}</td><td>${r.insufficient}</td><td>${r.errors}</td><td>${(r.p95/1000).toFixed(2)} s</td></tr>`).join('')}</table></div>
   <div class=grid><div class=box><h2>Investigator feedback</h2>${sum('ratings')?Object.entries(choices).map(([key,label])=>`<section class=line><span>${label}</span><b>${sum(key)}</b></section>`).join(''):'<p>No ratings yet.</p>'}</div>
   <div class=box><h2>Evidence checks</h2><p>${sum('policy')} of ${sum('claims')} claims cite a policy or guide, including case review instructions.</p><p>Checks verify source keys and numeric support. They cannot establish that every statement follows from the cited text.</p><small>Recorded requests only · No raw questions or answer text in these metrics.</small></div></div>`
  }catch(e){panel.textContent=e.message}
 }
 return {open,feedback,rate,verdict}
})()
