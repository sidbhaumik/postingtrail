const test = require('node:test')
const assert = require('node:assert/strict')
global.window = {}
global.tag = text => text
global.esc = text => String(text).replaceAll('<','&lt;')
require('./quality.js')

test('unchecked answers have no semantic badge',()=>{
  assert.equal(window.aiQuality.verdict(undefined,0),'')
})

test('each claim shows the corresponding votes and failure state',()=>{
  const report={models:['first','second'],rubric:'v1',decisions:[
    {status:'disputed',votes:['supported','contradicted']},
    {status:'unavailable',votes:['unsupported','unavailable']}
  ]}
  const first=window.aiQuality.verdict(report,0)
  assert.match(first,/Judges disagree/)
  assert.match(first,/first · Supported/)
  assert.match(first,/second · Contradicted/)
  const second=window.aiQuality.verdict(report,1)
  assert.match(second,/Check unavailable/)
  assert.doesNotMatch(second,/Judges disagree/)
})

require('./risk.js')
test('separate versions, disagreements and unavailable votes',()=>{
  const rows=['supported','contradicted','disputed','unavailable'].map(status=>({day:'today',model:'a',prompt:'v1',status,count:1}))
  const [a,b]=window.riskDesk.aggregate([...rows,{...rows[0],prompt:'v2'}])
  assert.deepEqual([a.total,a.supported,a.split,a.risk,a.missing,b.total],[4,1,1,1,1,1])
})
