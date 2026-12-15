const {chromium}=require('playwright')
const assert=require('node:assert/strict')
const fixture=process.argv.includes('--fixture')
;(async()=>{
 const browser=await chromium.launch({channel:'chrome'})
 try{
  const p=await browser.newPage()
  const errors=[]
  p.on('pageerror',e=>errors.push(e.message))
  p.setDefaultTimeout(fixture?8000:180000)
  if(fixture){
   const ref='TXN-106800',day='2026-12-12'
   await p.route('**/api/archive',route=>{
    const {op,page,state}=route.request().postDataJSON()
    const json={version:1,user:'reader',queue:true,settings:{split:true,combined:true,repost:true}}
    if(op==='summary')json.series=[[day,'missing',1,1200,0,1200,1]]
    else if(op==='detail'||op==='ask'){
     json.row={purchase_ref:ref,business_date:day,merchant_id:101,account_id:6100,
      cleared:1200,posted:0,outcome:'missing',decision:'missing',evidence:[{side:'C',eid:'C-106800-0',amount:1200}]}
     if(op==='ask')json.answer={model:'fixture',state:'generated',claims:[{text:'No posting present.',sources:['posting']}],evidence:{posting:'No posting.'}}
    }else json.rows=Array.from({length:25},(_,i)=>[i||page?'TXN-'+i:ref,day,101,1200,0,'missing',state?550:108090])
    return route.fulfill({json})
   })
   await p.route('**/api/cases',route=>route.fulfill({json:{user:'reader',workload:{jordan:1,maya:0},
    cases:[{ref:'S90:'+ref,status:'Open',due:'2026-12-15T00:00:00Z',batch:day,result:'missing',owner:'jordan',
     records:['C-106800-0'],events:[],cleared:1200,posted:0,version:1}]}}))
  }
  const click=name=>p.locator('#view').getByRole('button',{name,exact:true}).click()
  await p.goto('http://127.0.0.1:8765/#history')
  await p.getByText(/of 108,090/).waitFor()
  await click('Next')
  await p.getByText(/26–50/).waitFor()
  await click('Exceptions')
  await p.getByText(/of 550/).waitFor()
  await click('Executive trends')
  await click('2026-12-12')
  await click('TXN-106800')
  await click('Ask')
  await p.getByRole('heading',{name:'Sources'}).waitFor()
  await click('Find case →')
  await click('Transaction 360° →')
  await p.getByText('C-106800-0',{exact:true}).waitFor()
  assert.deepEqual(errors,[])
  console.log(fixture?'Fixture browser flow passed':'Live browser flow passed')
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
