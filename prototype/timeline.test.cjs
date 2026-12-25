const {test}=require('node:test')
const assert=require('node:assert/strict')
const fs=require('node:fs')
const vm=require('node:vm')
const at=(d,h,m=0)=>Date.UTC(2026,11,d,h,m)
const posting=(cents,revision=1,id='POST-1')=>({id,revision,cents})
const late=[
 {outcome:'Blocked',cause:'New or corrected record',account_id:'6000',cleared:84999,posted:0,postings:[],known_from:at(12,14),known_to:at(12,16)},
 {outcome:'Missing posting',cause:'Batch verified',account_id:'6000',cleared:84999,posted:0,postings:[],known_from:at(12,16),known_to:at(12,17,30)},
 {outcome:'Exact',cause:'New or corrected record',account_id:'6000',cleared:84999,posted:84999,postings:[posting(84999)],known_from:at(12,17,30)}]
const row=(run_id,status,h,m=0)=>({purchase_ref:'TXN-104829',run_id,status,cents:84999,account_id:6000,as_of:new Date(at(12,h,m)).toISOString()})
function desk(reply){
 const node={dataset:{ref:'TXN-104829'},innerHTML:''}
 const ctx=vm.createContext({AbortSignal,document:{getElementById:()=>node},money:n=>'$'+(n/100).toFixed(2),
  esc:s=>String(s).replaceAll('<','&lt;'),tag:(s,c='')=>`[${s}|${c}]`,
  reasons:['Matched','Data blocked','Missing posting','Amount mismatch','Ambiguous link','Pending'],fetch:reply})
 return {node,ctx,desk:vm.runInContext(fs.readFileSync(__dirname+'/timeline.js','utf8')+'\ndecisionTimeline',ctx)}
}
const ok=versions=>async()=>({ok:true,json:async()=>({ready:true,versions})})
const settle=()=>new Promise(r=>setTimeout(r,5))
test('each run highlights only what was known then',async()=>{
 const {desk:d}=desk(ok(late))
 d.panel(row(1,1,14));await settle()
 for(const [run,status,h,m,text,later] of [[1,1,14,0,'Data blocked',2],[2,2,16,0,'Missing posting',1],[3,0,17,30,'Matched',0]]){
  const html=d.panel(row(run,status,h,m))
  const now=html.match(/<li class=now[\s\S]*?<\/li>/g)
  assert.equal(now.length,1)
  assert.match(now[0],new RegExp(text+'\\|'))
  assert.equal((html.match(/class=later/g)||[]).length,later)
  assert.doesNotMatch(html,/disagrees/)
 }
})
test('corrections and withdrawals are explained',async()=>{
 const base={account_id:'6000',cleared:84999,cause:'New or corrected record'}
 const {desk:d}=desk(ok([
  {...base,outcome:'Possible duplicate',posted:1,postings:[posting(100),posting(100,1,'POST-2')],known_from:at(12,14),known_to:at(14,15)},
  {...base,outcome:'Exact',posted:1,postings:[posting(200,2)],known_from:at(14,15)}]))
 d.panel(row(1,4,14));await settle()
 const html=d.panel(row(1,4,14))
 assert.match(html,/POST-1 corrected from \$1.00 to \$2.00/)
 assert.match(html,/POST-2 was withdrawn/)
})
test('a history that contradicts the snapshot is flagged',async()=>{
 const {desk:d}=desk(ok(late))
 d.panel(row(1,1,14));await settle()
 assert.match(d.panel(row(1,0,14)),/disagrees/)
 assert.match(d.panel({...row(1,1,14),cents:5}),/disagrees/)
})
test('failure can be retried and a late reply never fills another purchase',async()=>{
 let fail=true
 const {desk:d,node}=desk(async()=>fail?{ok:false,status:503}:ok(late)())
 d.panel(row(1,1,14));await settle()
 assert.match(node.innerHTML,/Retry/)
 fail=false
 d.retry();await settle()
 assert.match(node.innerHTML,/Matched/)
 node.innerHTML='other';node.dataset.ref='TXN-2';d.clear()
 d.panel(row(1,1,14));await settle()
 assert.equal(node.innerHTML,'other')
})
