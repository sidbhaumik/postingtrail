const test=require('node:test')
const assert=require('node:assert/strict')
const vm=require('node:vm')
const fs=require('node:fs')
function setup(ready){
 const row={purchase_ref:'TXN-104831',run_id:1}
 const packet={ref:row.purchase_ref,run:1,ready,id:'abc',flags:[],links:{},steps:[]}
 const data={packet,evidence:{policy:'OPS-206 · test'},claims:[{text:'Inspect records.',sources:['policy']}]}
 const jumps=[]
 const ctx={window:{},AbortSignal,records:()=>[row],revisionId:'a',run:0,page:16,selected:0,times:['test'],
  esc:String,money:String,tag:String,view:{},document:{getElementById:()=>({})},
  aiQuality:{verdict:()=>''},ops:{jump:(...args)=>jumps.push(args)},
  fetch:async()=>({ok:true,json:async()=>data})}
 const agent=vm.runInNewContext(fs.readFileSync(__dirname+'/agent.js','utf8')+'\ncaseAgent',ctx)
 return {ctx,jumps,agent,c:{ref:row.purchase_ref,run:1,status:'Open'}}
}
const form={elements:{goal:{value:'Review'},simulate:{checked:false}}}
test('held claims cannot transfer',async()=>{
 const {agent,jumps,c}=setup(false)
 await agent.start(form)
 agent.ack(true)
 agent.handoff()
 assert.equal(jumps.length,0)
 assert.equal(agent.offer(c),'')
})
test('acknowledged draft can populate only a matching open case',async()=>{
 const {agent,jumps,c,ctx}=setup(true)
 await agent.start(form)
 assert.equal(agent.offer(c),'')
 agent.ack(true)
 agent.handoff()
 assert.deepEqual(jumps,[[c.ref,1]])
 assert.match(agent.offer(c),/Use reviewed/)
 for(const bad of [{run:2},{ref:'TXN-2'},{status:'Closed'}])assert.equal(agent.offer({...c,...bad}),'')
 const fields={note:{value:''},evidence:{value:''}}
 agent.fill({elements:fields})
 assert.equal(fields.note.value,'Inspect records.')
 fields.note.value='User note'
 agent.fill({elements:fields})
 assert.equal(fields.note.value,'User note')
 ctx.revisionId='changed'
 assert.equal(agent.offer(c),'')
})
test('a timeout releases the run button and does not transfer a draft',async()=>{
 const {agent,ctx,c}=setup(true)
 const fetch=ctx.fetch
 ctx.fetch=async()=>{throw Object.assign(new Error(),{name:'TimeoutError'})}
 await agent.start(form)
 assert.match(ctx.view.innerHTML,/timed out/)
 assert.equal(agent.offer(c),'')
 ctx.fetch=fetch
 await agent.start(form)
 assert.match(ctx.view.innerHTML,/Analyst review required/)
})
