window.hosted=true
const governance={
 async open(){
  view.innerHTML='<h1>Workspace access</h1><p>Checking Databricks identity…</p>'
  try{
   const response=await fetch('/api/whoami')
   if(!response.ok)throw Error()
   const user=await response.json()
   if(page!==13)return
   view.innerHTML=`<section><h1>Workspace access</h1>${tag('Read only','good')}</section>
    <div class=box><h2>Signed in through Databricks</h2><p>${esc(user.name)}</p>
    <p>Queries use your workspace permissions. Warehouse availability and table grants are checked when you open a report.</p>
    <button class=primary onclick="go(12)">Explore 90-day history</button> <button onclick="go(0)">Open issuer replay</button></div>
    <div class=box><h2>Available workflows</h2><p>Inspect clearing and posting evidence, run matching simulations and ask Copilot about synthetic transactions.</p>
    <p>Case management, rule publication, policy uploads and the local audit ledger are disabled here.</p></div>`
  }catch{
   if(page===13)view.innerHTML='<h1>Workspace access unavailable</h1><p>Sign in through Databricks Apps and grant the requested user scopes.</p><button onclick="governance.open()">Retry</button>'
  }
 }
}
