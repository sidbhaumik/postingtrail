window.hosted=true
const governance={
 async open(){
  view.innerHTML='<h1>Workspace access</h1><p>Checking Databricks identity…</p>'
  try{
   const response=await fetch('/api/whoami')
   if(!response.ok)throw Error()
   const user=await response.json()
   if(page!==13)return
   view.innerHTML=`<section><h1>Workspace access</h1>${tag(user.operations==='reader'?'Read only':'Case '+user.operations,'good')}</section>
    <div class=box><h2>Signed in through Databricks</h2><p>${esc(user.name)}</p>
    <p>Queries use your workspace permissions. Warehouse availability and table grants are checked when you open a report.</p>
    <button class=primary onclick="go(12)">Explore 90-day history</button> <button onclick="go(0)">Open issuer replay</button></div>
    <div class=box><h2>Available workflows</h2><p>Inspect clearing and posting evidence, run matching simulations and ask Copilot about synthetic transactions.</p>
    ${user.operations==='reader'?'<p>Your role does not include case management.</p>':`<p>${user.operations==='checker'?'Assign cases, review evidence and approve or return submissions.':'Investigate assigned cases, record evidence and submit resolutions for independent review.'}</p><button class=primary onclick="go(9)">Open case queue</button> <button onclick="aiQuality.open()">AI governance</button>`}
    <p>Reconciliation matching rules and document uploads remain read-only here. Case teams manage SLA and assignment policies in Cases.</p></div>`
   if(user.activity){
    const section=document.createElement('div')
    section.className='box'
    section.innerHTML='<h2>My recent activity</h2><p role=status>Reading Lakebase…</p>'
    view.append(section)
    try{
     const response=await fetch('/api/activity')
     if(!response.ok)throw Error()
     const {events}=await response.json()
     section.innerHTML=`<section><h2>My recent activity</h2>${tag('Lakebase','good')}</section>
      <p>Latest 20 data requests · Local time · HTTP status reflects the request outcome. Pending means no completion was recorded.</p>
      ${events.length?`<table><tr><th>Time</th><th>Resource</th><th>Action</th><th>Status</th></tr>
      ${events.map(e=>`<tr><td>${new Date(e.time).toLocaleString()}</td><td>${esc(e.resource)}</td><td>${esc(e.operation)}</td><td>${tag(e.status||'Pending',!e.status?'warn':e.status>=400?'bad':'good')}</td></tr>`).join('')}</table>`:'<p>No activity yet. Open a report to record your first request.</p>'}`
    }catch{
     section.innerHTML='<h2>My recent activity</h2><p>Lakebase unavailable. Data requests are paused.</p><button onclick="governance.open()">Retry</button>'
    }
   }
  }catch{
   if(page===13)view.innerHTML='<h1>Workspace access unavailable</h1><p>Sign in through Databricks Apps and grant the requested user scopes.</p><button onclick="governance.open()">Retry</button>'
  }
 }
}
