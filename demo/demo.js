// Offline demo mode. Pages that need a database, a sign-in or live AI are left out.
window.hosted=true
window.demo={
 hidden:[5,7,9,12,13,14],
 goal:'Investigate the payment and recommend the next policy step.',
 recorded:[['TXN-104831',1],['TXN-104831',3],['TXN-104829',1],['TXN-104829',2],['TXN-104829',3],['TXN-104830',3],['TXN-104832',3],['TXN-104833',1]],
 has(x){return this.recorded.some(([ref,run])=>ref===x.purchase_ref&&run===x.run_id)},
 open(ref,r,p=4){run=r-1;go(p,records(run).findIndex(x=>x.purchase_ref===ref))},
 start(){
  return `<div class=box><h2>Did the customer pay twice?</h2>
   <p>A $245 purchase cleared once, but two postings each show $245. Follow it in three steps.</p>
   <div class=row style="justify-content:flex-start"><button class=primary onclick="demo.open('TXN-104831',1)">1. See the evidence and timeline</button>
   <button onclick="demo.open('TXN-104831',1,16)">2. Ask the investigation agent</button>
   <button onclick="demo.open('TXN-104829',1)">3. Watch a late file change a decision</button></div>
   <p><small>This demo runs Reconiq’s own matching and reporting code on saved Databricks results. AI answers are recordings of real runs. All data is synthetic.</small></p></div>`
 },
 runs(x){
  return `<div class=box><p>${this.has(x)?'<b>Recorded run available.</b> The model’s and judges’ replies were saved from Databricks. Validation runs again now.':'<b>No recording for this purchase and run.</b> Live AI needs Databricks. Choose a recorded run instead.'}</p>
   <div class=row style="justify-content:flex-start">${this.recorded.map(([ref,r])=>`<button onclick="demo.open('${ref}',${r},16)" ${ref===x.purchase_ref&&r===x.run_id?'aria-pressed=true class=primary':''}>${ref} · Run 0${r}</button>`).join('')}</div></div>`
 }
}
