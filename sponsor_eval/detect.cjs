// Evaluate the browser detector on unlabeled inputs via stdin.
const {suggest} = require('../detector.js')
const inputs = JSON.parse(require('node:fs').readFileSync(0,'utf8'))
console.log(JSON.stringify(Object.fromEntries(inputs.map(({id,lines,duration})=>[id,suggest(lines,duration)]))))
