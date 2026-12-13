const {chromium}=require('playwright')
const assert=require('node:assert/strict')
;(async()=>{
 const browser=await chromium.launch({channel:'chrome'})
 try{
 const p=await browser.newPage()
 p.on('pageerror',console.error)
 p.setDefaultTimeout(15000)
 const click=text=>p.getByText(text,{exact:true}).first().click()
 await p.goto('http://127.0.0.1:8765/#knowledge')
 await p.getByText('Knowledge',{exact:true}).waitFor({timeout:180000})
 await click('Knowledge')
 await click('EVD-301')
 await p.getByText(/EVD-301 · Version history/).waitFor()
 await click('Upload document')
 await p.fill('[name=doc]','TEAM-401')
 await p.fill('[name=effective]','2026-12-13')
 await p.setInputFiles('[name=file]',__dirname+'/examples/TEAM-401.md')
 await click('Preview passages')
 if(process.argv.includes('--publish')){
  await click('Publish to Databricks')
  await p.getByText('Published',{exact:true}).first().waitFor({timeout:240000})
  console.log('Published')
 }else await p.locator('#preview').filter({hasText:/later|passages/}).waitFor()
 await click('Semantic search')
 await p.fill('[aria-label="Policy question"]','Who takes ownership when the incoming shift is unavailable?')
 for(const day of ['2026-12-13','2026-12-12']){
  await p.fill('[aria-label="As of"]',day)
  await click('Search')
  await p.locator('#hits .box').first().waitFor({timeout:180000})
  console.log(day,await p.locator('#hits b').allTextContents())
  assert.equal((await p.locator('#hits').innerText()).includes('TEAM-401'),day==='2026-12-13')
 }
 await click('Evaluation')
 await p.getByText('Expected guide cited').waitFor()
 if(process.argv.includes('--evaluate')){
  await click('Run evaluation')
  await p.getByText('Evaluated',{exact:true}).first().waitFor({timeout:300000})
  await click('Evaluation')
  await p.getByText(/Revision .*Current/).waitFor()
 }
 console.log('Workspace passed')
 }finally{await browser.close()}
})()
