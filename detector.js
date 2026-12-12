// Deliberately conservative. A suggestion requires a sponsor cue, an offer and a return to the show.
function suggest(lines, duration) {
  if (!Array.isArray(lines) || !Number.isFinite(duration) || duration <= 0) throw Error('Expected timed lines.')
  let prev = -1
  for (const row of lines) {
    if (!Array.isArray(row) || !Number.isFinite(row[0]) || row[0] < 0 || row[0] <= prev ||
        row[0] >= duration || typeof row[1] !== 'string') throw Error('Check transcript timestamps and media duration.')
    prev = row[0]
  }
  const cue = /\b(?:thanks to our sponsor|brought to you by|a word from our sponsor|sponsored by)\b/i
  const offer = /\b(?:(?:use|enter) (?:the |promo )?code|free trial|at checkout|off your first|free shipping)\b/i
  const end = /^(?:back (?:to|at)|now (?:listen|back)|let.s (?:return|get back)|welcome back)\b/i
  const editorial = /\b(?:fictional|parody|quote|quoting|mock ad|made up|not sponsored|no such company|old commercial|example|spoof|ad copy|imitation|satire|used to be sponsored)\b/i
  const ranges = []
  for (let i = 0; i < lines.length; i++) {
    if (!cue.test(lines[i][1])) continue
    for (let j=i+1; j<lines.length && lines[j][0]-lines[i][0]<=180; j++) {
      if (cue.test(lines[j][1])) break
      if (!end.test(lines[j][1].trim())) continue
      const context = lines.slice(Math.max(0,i-2),j+1).map(r=>r[1]).join(' ')
      if (!editorial.test(context) && lines.slice(i,j).some(r=>offer.test(r[1])) &&
          lines[j][0]-lines[i][0]>=8) ranges.push([lines[i][0],lines[j][0]])
      break
    }
  }
  return ranges
}
if (typeof module !== 'undefined') module.exports = {suggest}
