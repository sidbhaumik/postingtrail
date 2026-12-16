const governance=(()=>{
 let serial=0
 const rights={
  reader:'View synthetic data',
  jordan:'Work assigned cases and import replay exceptions',
  maya:'Work assigned cases and import replay exceptions',
  checker:'Assign and review cases, publish historical rules and inspect audit events',
  author:'Preview and submit policy revisions',
  reviewer:'Review policy revisions and run evaluations'
 }
 async function open(before=null){
  const ticket=++serial
  const headers={'X-Ops-Key':sessionStorage.getItem('rq-ops')||'','X-Reconiq-Key':sessionStorage.getItem('rq-role')||''}
  const active=()=>ticket===serial&&page===13
  view.innerHTML='<h1>Access & audit</h1><p role=status>Checking access…</p>'
  try{
   const res=await fetch('/api/whoami',{headers})
   if(!res.ok)throw Error()
   const user=await res.json()
   if(!active())return
   view.innerHTML=`<section><div><h1>Access & audit</h1><p>Local sandbox · Session roles</p></div>
   <div><button onclick="governance.open()">Refresh</button> <button onclick="governance.clear()">Clear session roles</button></div></section>
   <div class=box><h2>Effective access</h2><table><tr><th>Workspace</th><th>Role</th><th>Permissions</th></tr>
   ${[['Operations',user.operations],['Knowledge',user.knowledge]].map(([name,r])=>`<tr><td>${name}</td><td>${tag(r)}</td><td>${esc(rights[r])}</td></tr>`).join('')}</table></div>
   <div class=box><section><h2>API activity</h2>${user.audit?tag('PostgreSQL enabled','good'):tag('Disabled','warn')}</section>
   <p>Records the acting role and HTTP outcome. A pending entry has no recorded completion. Request contents are excluded.</p>
   <div id=activity role=status>${!user.audit?'Start with --cases to enable the audit log.':user.canReview?'Loading events…':'Only the operations checker can view events.'}</div></div>`
   if(!user.canReview)return
   const result=await fetch('/api/audit',{method:'POST',headers:{...headers,'Content-Type':'application/json'},body:JSON.stringify({before})})
   if(!result.ok)throw Error()
   const {events,cursor}=await result.json()
   if(!active())return
   document.getElementById('activity').innerHTML=events.length?`<table><tr><th>Local time</th><th>Acting role</th><th>Resource</th><th>Action</th><th>HTTP</th></tr>
   ${events.map(e=>`<tr><td>${new Date(e.time).toLocaleString()}</td><td>${esc(e.actor)}</td><td>${esc(e.resource)}</td><td>${esc(e.action)}</td><td>${tag(e.status||'Pending',!e.status?'warn':e.status>=400?'bad':'good')}</td></tr>`).join('')}</table>
   ${cursor?`<button onclick="governance.open(${cursor})">Older events</button>`:''}`:'No events recorded.'
  }catch{
   if(active())view.innerHTML='<h1>Access & audit</h1><p>Access information unavailable.</p><button onclick="governance.open()">Retry</button>'
  }
 }
 return {open,clear:()=>{sessionStorage.removeItem('rq-ops');sessionStorage.removeItem('rq-role');location.reload()}}
})()
