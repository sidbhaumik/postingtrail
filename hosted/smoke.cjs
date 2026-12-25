// Only use simulated proxy headers on this loopback test instance.
const {chromium}=require('playwright')
const assert=require('node:assert/strict')
;(async()=>{
 const browser=await chromium.launch({channel:'chrome'})
 try{
  const p=await browser.newPage()
  p.setDefaultTimeout(8000)
  const errors=[]
  p.on('pageerror',e=>errors.push(e.message))
  const origin='http://127.0.0.1:8770'
  await p.route('**/*',r=>new URL(r.request().url()).origin===origin?r.continue():r.abort())
  await p.goto(origin+'/#access')
  await p.getByText('Workspace access unavailable').waitFor()
  await p.setExtraHTTPHeaders({'X-Forwarded-User':'demo-reader','X-Forwarded-Access-Token':'fixture-only'})
  await p.reload()
  await p.getByText('demo-reader',{exact:true}).waitFor()
  assert.equal(await p.locator('nav button').getByText('Cases',{exact:true}).count(),0)
  assert.equal(await p.locator('nav button').getByText('Knowledge',{exact:true}).count(),0)
  const statuses=await p.evaluate(async()=>{
   const codes=[]
   for(const action of ['cases','knowledge','audit','archive']){
    const r=await fetch('/api/'+action,{method:'POST',headers:{'Content-Type':'application/json','X-Ops-Key':'checker'},body:'{"op":"save"}'})
    codes.push(r.status)
   }
   return codes
  })
  assert.deepEqual(statuses,[403,403,403,403])
  assert.deepEqual(errors,[])
  console.log('Hosted identity, signed-out denial and write restrictions passed')
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
