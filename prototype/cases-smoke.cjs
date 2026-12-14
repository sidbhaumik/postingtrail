const {chromium}=require('playwright')
const assert=require('node:assert/strict')
const {pathToFileURL}=require('node:url')
;(async()=>{
 const browser=await chromium.launch({channel:'chrome'})
 try{
  for(const role of ['reader','jordan','maya','checker']){
   const p=await browser.newPage()
   p.setDefaultTimeout(8000)
   p.on('pageerror',console.error)
   if(role==='reader')await p.goto('http://127.0.0.1:8765/#cases')
   else{
    await p.goto(pathToFileURL(__dirname+'/.knowledge/'+role+'.html').href)
    await p.getByRole('link').click()
   }
   await p.getByText(new RegExp('PostgreSQL · '+role)).waitFor()
   assert.equal(await p.getByText('Sync exceptions').count(),['jordan','maya'].includes(role)?1:0)
   if(role==='reader'||role==='checker'){
    await p.getByText('TXN-104829',{exact:true}).click()
    await p.getByText(/Case history/).waitFor()
    assert.equal(await p.getByText('Assign',{exact:true}).count(),role==='checker'?1:0)
   }else{
    await p.getByLabel('Case filter').selectOption('Mine')
    await p.locator('tbody button,table button').first().click()
    await p.getByText('Add note').waitFor()
   }
   await p.close()
  }
  console.log('Verified reader, analysts, checker and evidence history')
 }finally{await browser.close()}
})()
