const { chromium } = require('playwright')
const { pathToFileURL } = require('node:url')
const assert = require('node:assert/strict')

;(async () => {
  const browser = await chromium.launch({channel:'chrome'})
  async function session(role) {
    const page = await browser.newPage()
    page.setDefaultTimeout(10000)
    if (role==='reader') await page.goto('http://127.0.0.1:8765/#knowledge')
    else {
      await page.goto(pathToFileURL(__dirname+'/.knowledge/'+role+'.html').href)
      await page.getByRole('link').click()
    }
    await page.getByText(new RegExp('Meridian Bank · '+role)).waitFor()
    return page
  }
  try {
    const reader=await session('reader')
    assert.equal(await reader.getByText('Upload document').count(),0)
    const author=await session('author')
    await author.getByText('TEAM-401',{exact:true}).click()
    await author.getByText('Upload new version').click()
    await author.fill('[name=effective]','2026-12-14')
    for(const file of process.argv.slice(2)){
      await author.setInputFiles('[name=file]',file)
      await author.getByText('Preview passages').click()
      await author.locator('#preview').getByText(/TEAM-401 · Handover procedure · v2/).waitFor()
    }
    if(process.argv.length>2){
      await author.getByText('Submit for review').click()
      await author.getByText('Pending',{exact:true}).waitFor()
      assert.equal(await author.getByText('Approve and publish').count(),0)
      const reviewer=await session('reviewer')
      await reviewer.getByText(/Reviews ·/).click()
      const card=reviewer.locator('div.box').filter({hasText:'TEAM-401 · v2 · Handover procedure'})
      await card.getByText('Previous',{exact:true}).waitFor()
      await card.getByText('Proposed',{exact:true}).waitFor()
      await card.locator('[name=note]').fill('Synthetic workflow test only. Keep version 1 active.')
      await card.getByText('Reject',{exact:true}).click()
      await card.getByText('Rejected',{exact:true}).first().waitFor()
    }
    console.log('Workspace role checks passed')
  } finally { await browser.close() }
})()
