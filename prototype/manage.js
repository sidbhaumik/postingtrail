// Separate workspace state so switching transactions never submits an upload.
const kb = (() => {
 let state,tab=0,generation=0,draft,activeDoc=''
 if(location.hash.startsWith('#access=')){
  sessionStorage.setItem('rq-role',location.hash.slice(8))
  history.replaceState(null,'','#knowledge')
 }
 const labels=['Library','Ingestion','Semantic search','Evaluation']
 const today=()=>new Date().toLocaleDateString('sv-SE',{timeZone:'America/Chicago'})
 const groups=rows=>Object.groupBy(rows,r=>r.doc)
 function passages(parts){
  return parts.map(p=>`<details><summary>§${p.part} · ${esc(p.heading)}</summary><p>${esc(p.body)}</p></details>`).join('')
 }
 async function request(body){
  const headers={'Content-Type':'application/json','X-Reconiq-Key':sessionStorage.getItem('rq-role')||''}
  const res=await fetch('/api/knowledge',body?{method:'POST',headers,body:JSON.stringify({...body,revision:state.revision})}:{headers})
  const data=await res.json()
  if(!res.ok)throw Error(data.error||'Request failed')
  return data
 }
 function library(){
  const docs=groups(state.rows)
  const versions=new Set(state.rows.map(r=>r.doc+':'+r.version))
  return `<div class="stats">${[['Documents',Object.keys(docs).length],['Versions',versions.size],['Indexed passages',state.rows.length],['Revision',state.revision.slice(0,7)]].map(([key,val])=>`<div class=box><small>${key}</small><b>${val}</b></div>`).join('')}</div>
  <div class=box><section><h2>Policy library</h2><input type=search placeholder="Filter title or ID" aria-label="Filter documents" oninput="kb.filter(this.value)"></section>
  <p>Assigned procedures are locked. Open a document to review its versions and passages.</p>
  <table><thead><tr><th>Document</th><th>Title</th><th>Latest version</th><th>Effective</th><th>Type</th></tr></thead><tbody>
  ${Object.entries(docs).map(([id,parts])=>{
    const p=parts.at(-1)
    return `<tr onclick="kb.inspect('${id}')"><td><button>${id}</button></td><td>${esc(p.title)}</td><td>${p.version}</td><td>${p.effective} ${p.effective>today()?tag('Scheduled','warn'):''}</td><td>${state.locked.includes(id)?tag('Assigned'):tag('Supplemental','good')}</td></tr>`
  }).join('')}</tbody></table><p id=noDocs hidden>No documents match.</p></div><div id=versions></div>`
 }
 function filter(q){
  const rows=view.querySelectorAll('tbody tr')
  rows.forEach(r=>r.hidden=!r.innerText.toLowerCase().includes(q.toLowerCase())&&!r.textContent.toLowerCase().includes(q.toLowerCase()))
  document.getElementById('noDocs').hidden=[...rows].some(r=>!r.hidden)
 }
 function inspect(id){
  const box=document.getElementById('versions')
  const versions=Object.values(Object.groupBy(groups(state.rows)[id],r=>r.version)).reverse()
  box.innerHTML=`<div class=box><section><h2>${id} · Version history</h2>${state.editor&&!state.locked.includes(id)?`<button onclick="kb.upload('${id}')">Upload new version</button>`:''}</section>
  ${versions.map((parts,i)=>`${versions[i+1]?`<details><summary>Compare with ${versions[i+1][0].version}</summary>${compare(versions[i+1],parts)}</details>`: ''}<h3>${esc(parts[0].title)} · ${parts[0].version}</h3><small>From ${parts[0].effective} ${i?'until '+versions[i-1][0].effective:'onward'} · ${parts.length} passages</small>${passages(parts)}`).join('')}</div>`
  box.scrollIntoView({block:'nearest'})
 }
 function upload(id=''){
  activeDoc=id
  draft=null
  render(4)
 }
 function uploader(){
  return `<div class=box><h2>Upload supplemental guidance</h2>
  <p>Use synthetic documents only. Publishing sends passage text to Databricks for embedding and storage. Draft previews stay on this computer.</p>
  <p>Selectable-text PDF or Word (.docx) up to 2 MiB. Extracted text, Markdown and plain text up to 32 KiB. Review all extracted content before submitting.</p>
  <form class=row id=uploadForm oninput="kb.reset()" onsubmit="event.preventDefault();kb.preview(this)">
  <label>Document ID<br><input name=doc placeholder="TEAM-401" required value="${activeDoc}" ${activeDoc?'readonly':''}></label>
  <label>Effective date<br><input type=date name=effective required value="${today()}"></label>
  <label>File<br><input type=file name=file accept=".md,.txt,.pdf,.docx" required></label>
  <button class=primary>Preview passages</button></form>
  <p>New versions need a later effective date. The transaction demo uses December 12, 2026.</p>
  <div id=preview></div></div>`
 }
 function reset(){
  draft=null
  document.getElementById('preview').innerHTML=''
 }
 async function preview(form){
  reset()
  const dest=document.getElementById('preview')
  const f=form.elements.file.files[0]
  const payload={doc:form.elements.doc.value,effective:form.elements.effective.value,format:f.name.split('.').pop().toLowerCase()}
  draft=payload
  try{
   if(f.size>2097152)throw Error('File exceeds 2 MiB.')
   dest.textContent='Extracting passages…'
   if(['pdf','docx'].includes(payload.format)){
    payload.binary=await new Promise((resolve,reject)=>{
     const reader=new FileReader()
     reader.onload=()=>resolve(reader.result.split(',')[1])
     reader.onerror=()=>reject(Error('File read failed'))
     reader.readAsDataURL(f)
    })
   }else payload.text=new TextDecoder('utf-8',{fatal:true}).decode(await f.arrayBuffer())
   const {parts,digest}=await request({...payload,op:'preview'})
   if(draft!==payload)return
   payload.digest=digest
   const p=parts[0]
   dest.innerHTML=`<h3>${p.doc} · ${esc(p.title)} · ${p.version}</h3><p>${parts.length} passages · Effective ${p.effective}</p>${passages(parts)}
   <button class=primary onclick="kb.start(this,'submit')">Submit for review</button>`
  }catch(e){if(draft===payload)dest.textContent=e.message}
 }
 function compare(before,after){
  const lines=parts=>parts.flatMap((p,i)=>[...(i?[]:[p.title]),p.heading,...p.body.split(/(?<=[.!?])\s+/)])
  const old=lines(before),next=lines(after)
  const side=(label,lines,other,kind)=>`<div style="min-width:0"><h3>${label}</h3>${lines.map(t=>`<p style="overflow-wrap:anywhere;padding:4px" class="${other.includes(t)?'':kind}">${other.includes(t)?'':kind==='good'?'+ ':'− '}${esc(t)}</p>`).join('')||'New document'}</div>`
  return '<div class=grid>'+side('Previous',old,next,'bad')+side('Proposed',next,old,'good')+'</div>'
 }
 function reviews(){
  return state.reviews.map(r=>{
   const p=r.parts[0]
   const earlier=state.rows.filter(row=>row.doc===p.doc&&row.effective<p.effective)
   const previous=earlier.filter(row=>row.version===earlier.at(-1)?.version)
   return `<div class=box><section><b>${p.doc} · ${p.version} · ${esc(p.title)}</b>${tag(r.status,r.status==='Published'?'good':'warn')}</section>
    <small>Submitted by ${r.author} · ${new Date(r.submitted).toLocaleString()} · ${r.format.toUpperCase()} · Effective ${p.effective}</small>
    <details ${r.status==='Pending'?'open':''}><summary>Compare text · ${r.digest.slice(0,10)}</summary>${compare(previous,r.parts)}</details>
    ${r.events.map(e=>`<p>${e.actor} · ${e.decision} · ${new Date(e.time).toLocaleString()} · ${esc(e.reason)}</p>`).join('')}
    ${state.role==='reviewer'&&r.status==='Pending'?`<form class=row onsubmit="event.preventDefault();kb.decide(this,event.submitter,'${r.id}')"><input name=note maxlength=600 required placeholder="Decision reason"><button value=reject>Reject</button><button class=primary value=approve>Approve and publish</button></form>`:''}</div>`
  }).join('')||'<div class=box>No submissions yet.</div>'
 }
 async function decide(form,btn,id){
  btn.disabled=true
  try{
   await request({op:btn.value,id,note:form.elements.note.value})
   await open(btn.value==='approve'?1:5)
  }catch(e){btn.disabled=false;document.getElementById('notice').textContent=e.message}
 }
 function jobs(){
  return `<div class=box><h2>Job history</h2>${state.jobs.length?`<table><tr><th>Job</th><th>Started · local time</th><th>Status</th></tr>${state.jobs.map(j=>`<tr><td>${esc(j.label)}</td><td>${new Date(j.started).toLocaleString()}</td><td>${tag(j.status,!j.done?'warn':['Published','Evaluated'].includes(j.status)?'good':'bad')}</td></tr>`).join('')}</table>`:'<p>No jobs yet. This history starts with the first workspace upload or evaluation.</p>'}</div>`
 }
 async function start(btn,op){
  btn.disabled=true
  try{await request({...(op==='submit'?draft:{}),op});await open(op==='submit'?5:1)}
  catch(e){btn.disabled=false;document.getElementById('notice').textContent=e.message}
 }
 function searchForm(){
  return `<div class=box><h2>Find policy passages</h2><p>Search by meaning. Only the latest version effective on the selected date is eligible. Similarity does not establish applicability.</p>
   <form class=row onsubmit="event.preventDefault();kb.search(this)"><input name=q aria-label="Policy question" maxlength=600 placeholder="What belongs in a case handover?" required>
   <input type=date aria-label="As of" name=day required value="${today()}"><button class=primary>Search</button></form><div id=hits></div></div>`
 }
 async function search(form){
  const dest=document.getElementById('hits')
  dest.textContent='Searching Databricks embeddings…'
  const button=form.querySelector('button')
  button.disabled=true
  try{
   const {hits}=await request({op:'search',question:form.elements.q.value,day:form.elements.day.value})
   dest.innerHTML=hits.map(p=>`<div class=box><section><b>${p.doc} · ${esc(p.heading)}</b>${tag('Cosine '+p.score)}</section><small>${esc(p.title)} · ${p.version} · §${p.part} · Effective ${p.effective}</small><p>${esc(p.body)}</p></div>`).join('')||'No passages effective on this date.'
  }catch(e){dest.textContent=e.message}finally{button.disabled=false}
 }
 function evaluation(){
  const r=state.report
  let html=`<div class=box><section><h2>MLflow evaluation</h2>${state.role==='reviewer'?'<button class=primary onclick="kb.start(this, &quot;evaluate&quot;)">Run evaluation</button>':''}</section><p>12 retrieval questions · 6 live model answers · Uses Databricks quota</p>`
  if(!r)return html+'No results yet.</div>'
  const missed=r.examples.filter(e=>e.outputs.ranked[0]!==e.expectations.target)
  return html+tag('Revision '+r.revision.slice(0,8)+(r.revision===state.revision?' · Current':' · Outdated'),r.revision===state.revision?'good':'warn')+
   [['First result correct',r.retrieval['first_hit/mean']],['Expected passage in top three',r.retrieval['top_three/mean']],['Expected guide cited',r.answers['guide_cited/mean']]].map(([label,n])=>`<section><b>${label}</b><b>${(100*n).toFixed(1)}%</b></section><div class=bar><div style="width:${100*n}%;background:#138779"></div></div>`).join('')+
   `<p>Citation coverage does not measure factual accuracy.</p><h3>First-result misses · ${missed.length}</h3>${missed.map(e=>`<p>${esc(e.inputs.question)}</p><small>Expected ${esc(e.expectations.target)} · Retrieved ${esc(e.outputs.ranked[0])}</small>`).join('')}</div>`
 }
 function render(i){
  tab=i
  const busy=state.jobs[0]&&!state.jobs[0].done
  view.innerHTML=`<section><div><h1>Knowledge management</h1><p>Meridian Bank · ${state.role} · Synthetic documents</p></div>
  ${state.editor?'<button class=primary onclick="kb.upload()">Upload document</button>':tag(state.role==='reader'?'Read only':'Review access')}</section>
  <div class=row style="margin-top:22px">${labels.map((l,j)=>`<button class="${i===j?'primary':''}" onclick="kb.open(${j})">${l}</button>`).join('')}${state.role==='reader'?'':`<button class="${i===5?'primary':''}" onclick="kb.open(5)">Reviews · ${state.reviews.filter(r=>r.status==='Pending').length}</button><button onclick="sessionStorage.removeItem('rq-role');location.reload()">Sign out</button>`}</div>
  <p role=status id=notice>${busy?esc(state.jobs[0].status):''}</p>${[library,jobs,searchForm,evaluation,uploader,reviews][tab]()}`
 }
 async function open(i=0){
  const token=++generation
  try{
   const next=await request()
   if(page!==7||token!==generation)return
   state=next
   render(i)
   if(i===1&&state.jobs[0]&&!state.jobs[0].done)setTimeout(()=>{if(page===7&&tab===1&&generation===token)open(1)},1800)
  }catch(e){if(page===7&&token===generation)view.innerHTML='<p>Workspace unavailable.</p><button onclick="kb.open()">Retry</button>'}
 }
 return {decide,open,inspect,filter,upload,preview,start,search,reset}
})()
