// Offline demo mode. Pages that need a database, a sign-in or live AI are left out.
window.hosted=true
window.demo={
 user:'maya',
 hidden:[5,7,12,13,14],
 goal:'Investigate the payment and recommend the next policy step.',
 recorded:[['TXN-104831',1],['TXN-104831',3],['TXN-104829',1],['TXN-104829',2],['TXN-104829',3],['TXN-104830',3],['TXN-104832',3],['TXN-104833',1]],
 has(x){return this.recorded.some(([ref,run])=>ref===x.purchase_ref&&run===x.run_id)},
 open(ref,r,p=4){run=r-1;go(p,records(run).findIndex(x=>x.purchase_ref===ref))},
 start(){
  return `<div class=box><h2>Did the customer pay twice?</h2>
   <p>A $245 purchase cleared once, but two postings each show $245. Follow it from the evidence to an independent review.</p>
   <div class=row style="justify-content:flex-start"><button class=primary onclick="demo.open('TXN-104831',1)">1. See the evidence and timeline</button>
   <button onclick="demo.open('TXN-104831',1,16)">2. Ask the investigation agent</button>
   <button onclick="ops.jump('TXN-104831',1)">3. Resolve the case</button></div>
   <p><button onclick="demo.open('TXN-104829',1)">Also see a late file change a decision</button></p>
   <p><small>This demo runs PostingTrail’s own matching and reporting code on saved Databricks results. AI answers are recordings of real runs. All data is synthetic.</small></p></div>`
 },
 act(user){this.user=user;ops.refresh()},
 roles(c){
  const names={jordan:'Jordan · Analyst',maya:'Maya · Analyst',checker:'Independent reviewer'}
  const next=!c?'Open a case to work on it.':c.status==='Closed'?'This case is closed. Its history cannot be edited.':
   c.status==='Review'?'Next: the independent reviewer approves or returns it.':
   ['Blocked','Pending'].includes(c.result)?'This case needs later evidence. Go back to the queue, choose a later run and sync exceptions.':
   'Next: '+names[c.owner].split(' ')[0]+', the assigned analyst, records evidence and submits it.'
  return `<div class=box><h2>Try each role</h2><p>${next}</p><div class=row style="justify-content:flex-start">${Object.entries(names).map(([id,name])=>`<button onclick="demo.act('${id}')" ${id===this.user?'class=primary aria-pressed=true':'aria-pressed=false'}>${name}</button>`).join('')}</div>
   <p><small>The full app ties each role to a separate sign-in. The rules below are the same: nobody can approve their own submission.</small></p></div>`
 },
 runs(x){
  return `<div class=box><p>${this.has(x)?'<b>Recorded run available.</b> The model’s and judges’ replies were saved from Databricks. Validation runs again now.':'<b>No recording for this purchase and run.</b> Live AI needs Databricks. Choose a recorded run instead.'}</p>
   <div class=row style="justify-content:flex-start">${this.recorded.map(([ref,r])=>`<button onclick="demo.open('${ref}',${r},16)" ${ref===x.purchase_ref&&r===x.run_id?'aria-pressed=true class=primary':''}>${ref} · Run 0${r}</button>`).join('')}</div></div>`
 }
}
