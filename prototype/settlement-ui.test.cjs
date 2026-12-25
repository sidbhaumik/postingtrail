const {test}=require('node:test')
const assert=require('node:assert/strict')
const fs=require('node:fs')
const vm=require('node:vm')
test('compare settlement controls and return to matching with a batch filter',async()=>{
 const view={querySelector:()=>({scrollIntoView(){}})}
 const batch={batch:'P18',net:100,cash_gap:0,issues:[],open:0,events:[],repeated:[],exposure:0}
 const data={groups:[],config:{},totals:{clearing:{},posting:{}},batches:{},benchmark:{},
   settlement:{standard:[batch],stress:[{...batch,issues:['Network fee'],cash_gap:500}]}}
 const recon=vm.runInNewContext(fs.readFileSync(__dirname+'/engine.js','utf8')+'\nrecon',
  {AbortSignal,view,run:2,page:8,money:String,esc:String,tag:String,fetch:async()=>({ok:true,json:async()=>data})})
 await recon.execute({})
 assert.match(view.innerHTML,/Settlement intelligence/)
 recon.tab(true)
 assert.match(view.innerHTML,/Settlement balanced/)
 recon.stress(true)
 assert.match(view.innerHTML,/Network fee/)
 assert.match(view.innerHTML,/Control exception/)
 recon.breaks(0)
 assert.match(view.innerHTML,/Batch P18/)
})
