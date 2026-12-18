// When this page is served by a Brookstream server: its shows, ad-free copies, transcripts, your library,
// and listening progress kept in step with the phone. Opened as a plain file, this does nothing.
const hub = {token: localStorage.getItem('brookstream.token') || '', adfree: {}, progress: {}, features: []}

function hubHeaders(){return hub.token ? {Authorization: 'Bearer ' + hub.token} : {}}
async function hubJson(path, options = {}){
  const r = await fetch(path, {...options, headers: {...hubHeaders(), ...(options.headers || {})}})
  if (r.status === 404) return null
  if (!r.ok) throw Error(r.status === 401 ? 'The server refused the token.' : 'HTTP ' + r.status)
  return r.json()
}

// Times between the original and the ad-free copy (cuts are in the original's time).
function toClean(cuts, t){
  let gone = 0
  for (const [s, e] of cuts) { if (t >= e) gone += e - s; else if (t > s) return s - gone }
  return t - gone
}
function toOrig(cuts, t){
  for (const [s, e] of cuts) { if (t >= s) t += e - s; else break }
  return t
}

function hubSection(){
  const box = document.createElement('section')
  box.id = 'hub'
  box.innerHTML = '<h2>Your server</h2><small id="hubNote"></small>' +
    '<form id="hubLogin" style="display:none"><input id="hubToken" type="password" placeholder="Server token" aria-label="Server token" autocomplete="current-password"> <button>Connect</button></form>' +
    '<div id="hubLibrary"></div>'
  el('#browse').before(box)
  el('#hubLogin').onsubmit = e => {
    e.preventDefault()
    hub.token = el('#hubToken').value.trim()
    localStorage.setItem('brookstream.token', hub.token)
    hubStart()
  }
}

async function hubStart(){
  const note = el('#hubNote')
  try {
    // A record nobody writes: 404 means the token was accepted.
    await hubJson('/api/records/check')
  } catch (e) {
    el('#hubLogin').style.display = ''
    note.textContent = (hub.token ? e.message + ' ' : '') + 'Enter the token set as BROOKSTREAM_TOKEN to see its shows and your library.'
    return
  }
  el('#hubLogin').style.display = 'none'
  const [list, adfree, progress] = await Promise.all([
    fetch('/files/podcasts/podcasts.json').then(r => r.ok ? r.json() : {shows: []}),
    fetch('/files/podcasts/adfree/index.json?t=' + Date.now()).then(r => r.ok ? r.json() : {eps: {}}).catch(() => ({eps: {}})),
    hubJson('/api/records/progress').catch(() => null),
  ])
  hub.adfree = adfree.eps || {}
  hub.progress = progress?.data?.progress || {}
  const fromServer = (list.shows || []).map(s => ({
    id: 'srv:' + s.id, server: true, title: s.title,
    episodes: (s.eps || []).map(e => {
      const ad = hub.adfree[e.id], p = hub.progress[e.id]
      const ep = {id: e.id, showId: s.id, title: e.t, url: e.u, published: (e.d || 0) * 1000, ad: ad?.f === 1 ? ad : null}
      if (ep.ad) ep.url = location.origin + '/files/podcasts/adfree/' + e.id + '.mp3?v=' + ad.at
      if (p && !p[2]) {
        // [t, duration, done, at, showId, clean]: the position in whichever file it was heard in.
        const cuts = ep.ad?.cuts || []
        ep.at = ep.ad ? (p[5] ? p[0] : toClean(cuts, p[0])) : (p[5] && ad ? toOrig(ad.cuts || [], p[0]) : p[0])
      }
      return ep
    }),
  }))
  shows = [...fromServer, ...shows.filter(s => !s.server)]
  draw()
  const copies = Object.values(hub.adfree).filter(a => a.f === 1).length
  note.textContent = fromServer.length + (fromServer.length === 1 ? ' show' : ' shows') + ' from the server' + (copies ? ', ' + copies + (copies === 1 ? ' ad-free copy' : ' ad-free copies') : '') +
    '. Your place is kept in step with the phone.'
  hubLibrary()
}

async function hubLibrary(){
  if (!hub.features.includes('media')) return
  const box = el('#hubLibrary')
  const [books, albums] = await Promise.all([
    fetch('/media/books.json').then(r => r.ok ? r.json() : {books: []}),
    fetch('/media/music/albums').then(r => r.ok ? r.json() : {albums: []}),
  ])
  function shelf(title, items, label, open){
    if (!items.length) return
    const d = document.createElement('details')
    const s = document.createElement('summary')
    s.textContent = title + ' · ' + items.length
    d.append(s)
    for (const it of items) d.append(button(label(it), () => open(it)))
    box.append(d)
  }
  function playAll(tracks){
    if (!tracks.length) return
    playEntry(tracks[0])
    tracks.slice(1).forEach(enqueue)
  }
  shelf('Audiobooks', books.books || [], b => b.title + (b.author ? ' · ' + b.author : ''),
        b => playAll(b.parts.map(p => ({title: b.title + ' · ' + p.title, url: p.url}))))
  shelf('Music', albums.albums || [], a => a.name + (a.artist ? ' · ' + a.artist : ''), async a => {
    const r = await fetch('/media/music/album/' + a.id)
    if (r.ok) playAll((await r.json()).tracks.map(t => ({title: t.name + ' · ' + t.artist, url: t.url})))
  })
}

// The ad-free copy's suggested skips and its transcript, once the copy is loaded.
media.addEventListener('loadedmetadata', async () => {
  const ep = current
  if (!ep?.ad) return
  try {
    ranges = readRanges({maybe: ep.ad.maybe || [], skip: ep.ad.skip || []}, media.duration)
  } catch { ranges = [] }
  const n = (ep.ad.cuts || []).length
  statusLine.textContent = 'Ad-free copy: ' + n + (n === 1 ? ' break' : ' breaks') + ' removed.'
  if (ep.ad.x) {
    const x = await fetch('/files/podcasts/adfree/' + ep.id + '.extras.json?v=' + ep.ad.at).then(r => r.ok ? r.json() : null).catch(() => null)
    if (current === ep && x?.transcript?.lines) lines = x.transcript.lines.map(l => [l.t, l.x])
  }
  if (current === ep) { showBreaks(); update() }
})

// Progress back to the server: newest wins, as the phone does.
let hubSent = 0
async function hubSave(final){
  const ep = current
  if (!ep?.showId) return
  if (!final && Date.now() - hubSent < 30000) return
  hubSent = Date.now()
  try {
    const rec = await hubJson('/api/records/progress')
    const all = rec?.data?.progress || {}
    all[ep.id] = [Math.floor(media.currentTime), Math.floor(media.duration || 0), media.ended ? 1 : 0,
                  Math.floor(Date.now() / 1000), ep.showId, ep.ad ? 1 : 0]
    await hubJson('/api/records/progress', {method: 'PUT', headers: {'Content-Type': 'application/json'},
                                            body: JSON.stringify({data: {progress: all}, summary: String(Object.keys(all).length)})})
  } catch {}
}
media.addEventListener('timeupdate', () => { if (!media.paused) hubSave(false) })
media.addEventListener('pause', () => hubSave(true))
media.addEventListener('ended', () => hubSave(true))

fetch('/api/ping').then(r => r.ok ? r.json() : null).then(p => {
  if (p?.name !== 'brookstream') return
  hub.features = p.features || []
  hubSection()
  hubStart()
}).catch(() => {})
