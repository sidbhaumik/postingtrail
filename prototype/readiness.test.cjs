const {test}=require('node:test')
const assert=require('node:assert/strict')
const fs=require('node:fs')
const vm=require('node:vm')
function application(hash='#access'){
 const node={setAttribute(){},lastChild:{},remove(){},insertAdjacentHTML(){}}
 const ctx=vm.createContext({window:{hosted:true,cloudCases:true},document:{getElementById:()=>node},
  nav:{querySelector:()=>node,querySelectorAll:()=>Array(14).fill(node),insertAdjacentHTML(){}},
  location:{hash},view:{},history:{replaceState(){}},scrollTo(){},AbortSignal,
  governance:{open(){ctx.view.innerHTML='Access'}},console:{error(){}}})
 const run=code=>vm.runInContext(code,ctx)
 run(fs.readFileSync(__dirname+'/index.html','utf8').split('<script>').pop().split('</script>')[0])
 run(fs.readFileSync(__dirname+'/executive.js','utf8'))
 return {ctx,run}
}
test('late warehouse response does not replace another screen',async()=>{
 const {ctx,run}=application()
 let respond
 ctx.fetch=()=>new Promise(resolve=>{respond=resolve})
 const pending=run('page=0;load()')
 run('go(13)')
 respond({ok:false,status:503})
 assert.equal(await pending,false)
 assert.equal(ctx.view.innerHTML,'Access')
})
test('failed refresh retains prior data and revision together',async()=>{
 const {ctx,run}=application()
 ctx.fetch=async()=>({ok:true,json:async()=>({rows:[],revision:'new'})})
 assert.equal(await run("page=0;revisionId='old';snapshots=[[1]];load()"),false)
 assert.equal(run('revisionId'),'old')
 assert.equal(run('snapshots[0][0]'),1)
 assert.match(ctx.view.innerHTML,/Retry/)
})
test('executive drill-down reuses only a matching revision',async()=>{
 const {ctx,run}=application()
 let calls=0
 ctx.fetch=async url=>{
  calls++
  return {ok:true,json:async()=>({revision:'same',run:1,trend:[{run:1,value:1,matched:1,count:2}],merchants:[],items:[{ref:'TXN-1'}]})}
 }
 run("page=10;revisionId='same';snapshots=[[{purchase_ref:'TXN-1'}]];draw=()=>{}")
 await run('executive.open()')
 await run('executive.transaction(0)')
 assert.equal(calls,1)
 assert.equal(run('page'),4)
 run("revisionId='different'")
 await run('executive.transaction(0)')
 assert.equal(calls,2)
 assert.match(ctx.view.innerHTML,/Retry/)
})
test('hosted navigation marks one current workspace and excludes local Knowledge',()=>{
 const {ctx,run}=application()
 run('go(13)')
 const html=ctx.nav.innerHTML
 assert.equal(html.match(/<button /g).length,16)
 assert.equal(html.match(/aria-current="page"/g).length,1)
 assert.match(html,/aria-current="page" onclick="go\(13\)"/)
 assert.doesNotMatch(html,/onclick="go\(7\)"/)
})

const menus={
 'team app':[{hosted:true,cloudCases:true},[3,4,16,9]],
 'read-only app':[{hosted:true},[3,4,5]],
 'local app':[{},[3,4,5,9]],
 'offline demo':[{hosted:true,demo:{hidden:[5,7,12,13,14]}},[3,4,16,9]]
}
for(const [name,[flags,path]] of Object.entries(menus))test('main path in the '+name,()=>{
 const {ctx,run}=application()
 delete ctx.window.hosted;delete ctx.window.cloudCases
 Object.assign(ctx.window,flags)
 ctx.demo=flags.demo
 run('snapshots=[[]];page=11;scaleDesk={open(){}};draw()')
 const [main,more]=ctx.nav.innerHTML.split('<details')
 const targets=html=>[...html.matchAll(/onclick="(?:snapshots\?fraudDesk.example\(\):)?go\((\d+)\)/g)].map(m=>+m[1])
 assert.deepEqual(targets(main),path)
 assert.equal(targets(more).some(i=>path.includes(i)),false)
 assert.match(more,/^ open/)
 for(const hidden of flags.demo?.hidden||[])assert.equal(targets(more).includes(hidden),false)
})
test('the app opens on Exceptions',()=>assert.equal(application('').run('page'),3))
