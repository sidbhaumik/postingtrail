const {test}=require('node:test')
const assert=require('node:assert/strict')
const fs=require('node:fs')
const vm=require('node:vm')
const app={money:String,esc:s=>String(s).replaceAll('<','&lt;'),tag:String,view:{},run:0}
const desk=vm.runInNewContext(fs.readFileSync(__dirname+'/fraud.js','utf8')+'\nfraudDesk',app)
const rows=['104900','104918','104917','104831','104938'].map((id,i)=>({
 i,purchase_ref:'TXN-'+id,customer_id:i,account_id:i,card_id:i,suffix:'1234',
 merchant_id:12,merchant_name:'<demo>',display_alias:'same',amount_cents:100,
 run_id:1,event_at:new Date(Date.UTC(2026,11,10,20,10*i)).toISOString()
}))
test('exact identifiers and as-of times isolate repeated suffixes, future purchases and runs',()=>{
 const a=desk.analyze([...rows,{...rows[0],run_id:2}],rows[3],true,30)
 assert.equal(a.links.customer.length,1)
 assert.equal(a.links.card.length,1)
 assert.equal(a.links.merchant.length,4)
 assert.equal(a.people,4)
 assert.equal(a.recent.device.length,4)
 assert.equal(a.flags.length,2)
})
test('window includes both endpoints and overlay can be disabled',()=>{
 assert.equal(desk.analyze(rows,rows[3],true,10).recent.device.length,2)
 assert.equal(desk.analyze(rows,rows[3],false,30).flags.length,0)
 assert.equal(desk.analyze(rows,rows[0],true,30).flags.length,0)
 assert.equal(desk.analyze(rows,rows[4],true,60).links.device.length,0)
})
test('customer and merchant panels escape dynamic labels and show linked evidence',()=>{
 desk.initialize(rows)
 desk.render(rows,3)
 assert.match(app.view.innerHTML,/Customer 360°/)
 assert.match(app.view.innerHTML,/Merchant 360°/)
 assert.match(app.view.innerHTML,/Linked purchases · device · 4/)
 assert.doesNotMatch(app.view.innerHTML,/<demo>/)
})
