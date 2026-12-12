const {test} = require('node:test')
const assert = require('node:assert/strict')
const {suggest} = require('./detector')
const cases = require('./sponsor_eval/cases.json')
for (const c of cases) test('suggestions '+c.id, () => {
  const ranges = suggest(c.lines,c.duration)
  for (const [a,b] of ranges) assert.ok(c.expected.some(([x,y])=>a>=x && b<=y))
  if (c.expected.length) assert.ok(ranges.length)
})
test('rejects malformed timestamps and unclosed offers', () => {
  assert.throws(()=>suggest([[4,'x'],[3,'y']],20))
  assert.deepEqual(suggest([[0,'Thanks to our sponsor'],[8,'Use code AB']],15),[])
})
