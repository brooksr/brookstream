function readRanges(data, duration) {
  if (!data || typeof data !== 'object' || Array.isArray(data) ||
      !('skip' in data || 'maybe' in data) || !Number.isFinite(duration) || duration <= 0)
    throw Error('Choose a recorded episode and its skip file.')
  const ranges = []
  for (const key of ['skip', 'maybe']) {
    const rows = key in data ? data[key] : []
    if (!Array.isArray(rows)) throw Error('Expected a list of intervals.')
    for (const row of rows) {
      if (!Array.isArray(row)) throw Error('Invalid interval.')
      const [start,end] = row
      if (![start,end].every(Number.isFinite) || start < 0 || end <= start || end > duration)
        throw Error('Interval outside this episode.')
      ranges.push({start,end,optional:key === 'maybe'})
    }
  }
  ranges.sort((a,b) => a.start - b.start)
  if (ranges.some((r,i) => i && r.start < ranges[i-1].end)) throw Error('Overlapping intervals.')
  return ranges
}

function action(ranges, time, auto) {
  const r = ranges.find(r => time >= r.start && time < r.end)
  return r && {to:r.end, automatic:auto && !r.optional}
}
if (typeof module !== 'undefined') module.exports = {readRanges,action}
