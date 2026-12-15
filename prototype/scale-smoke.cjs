const {chromium}=require('playwright')
const assert=require('node:assert/strict')
;(async()=>{
 const browser=await chromium.launch({channel:'chrome'})
 try{
  const page=await browser.newPage()
  const errors=[]
  page.on('pageerror',e=>errors.push(e.message))
  await page.goto('http://127.0.0.1:8765/#platform')
  await page.getByText('Verified processing phases').waitFor({timeout:180000})
  const stats=await page.locator('.stats b').allTextContents()
  assert.deepEqual(stats,['90','108,090','550','90'])
  assert.equal(await page.getByRole('button',{name:/21 missing/}).count(),5)
  await page.getByRole('button',{name:/2026-09-14 · 1 missing/}).click()
  assert.match(await page.locator('#daily').innerText(),/1,196 of 1,201/)
  assert.deepEqual(errors,[])
  console.log('Verified all KPIs and five days with elevated missing postings')
 }finally{await browser.close()}
})()
