// When this page is served by a Brookstream server: its shows, ad-free copies, transcripts, your library,
// and listening progress kept in step with the phone. Opened as a plain file, this does nothing.
const hub = {token: localStorage.getItem('brookstream.token') || '', adfree: {}, progress: {}, features: [], connected: false, list: {shows: []}, video: []}

// A file the server publishes, as a URL a media element can play (the demo serves them from demo/server/).
function hubUrl(path){return window.hubDemo ? hubDemo.url(path) : location.origin + path}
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
    '<div id="hubFollowed"></div><div id="hubLibrary"></div><div id="hubWatch"></div>'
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
  hub.connected = true
  await hubShows()
  await hubLibrary()
  hubWatch()
}

// The server's shows, with their ad-free copies and your place in each.
async function hubShows(){
  const note = el('#hubNote')
  const [list, adfree, progress] = await Promise.all([
    fetch('/files/podcasts/podcasts.json').then(r => r.ok ? r.json() : {shows: []}),
    fetch('/files/podcasts/adfree/index.json?t=' + Date.now()).then(r => r.ok ? r.json() : {eps: {}}).catch(() => ({eps: {}})),
    hubJson('/api/records/progress').catch(() => null),
  ])
  hub.list = list
  hub.adfree = adfree.eps || {}
  hub.progress = progress?.data?.progress || {}
  const fromServer = (list.shows || []).map(s => ({
    id: 'srv:' + s.id, server: true, title: s.title,
    episodes: (s.eps || []).map(e => {
      const ad = hub.adfree[e.id], p = hub.progress[e.id]
      const ep = {id: e.id, showId: s.id, title: e.t, url: e.u, published: (e.d || 0) * 1000, ad: ad?.f === 1 ? ad : null}
      if (ep.ad) ep.url = hubUrl('/files/podcasts/adfree/' + e.id + '.mp3?v=' + ad.at)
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
  hubFollowed()
}

// Subscribing here, when connected, asks the server to follow the feed (record "subscriptions-browser"; the
// phone's list is its own record). The server reads the feed, so publishers that block browsers work too.
async function hubFollowList(){
  const rec = await hubJson('/api/records/subscriptions-browser')
  return rec?.data?.shows || []
}
async function hubFollowSave(list){
  await hubJson('/api/records/subscriptions-browser', {method: 'PUT', headers: {'Content-Type': 'application/json'},
                                                       body: JSON.stringify({data: {shows: list}, summary: String(list.length)})})
}
async function hubFollow(url){
  const list = await hubFollowList()
  if (list.some(s => s.feed === url)) { message.textContent = 'The server already follows that feed.'; return }
  list.push({feed: url, added: Math.floor(Date.now() / 1000)})
  await hubFollowSave(list)
  message.textContent = 'The server is reading the feed…'
  // It reads feeds as soon as the list changes; look for the show for up to a minute.
  for (let i = 0; i < 12; i++) {
    await new Promise(r => setTimeout(r, 5000))
    await hubShows()
    const show = (hub.list.shows || []).find(s => s.feed === url)
    if (show) { message.textContent = 'The server follows ' + show.title + '. The phone gets it too.'; return }
  }
  message.textContent = 'The server will follow it; it shows here once the server has read the feed.'
}
async function hubFollowed(){
  const box = el('#hubFollowed')
  const list = await hubFollowList().catch(() => [])
  box.replaceChildren()
  if (!list.length) return
  const d = document.createElement('details')
  const s = document.createElement('summary')
  s.textContent = 'Followed from the browser · ' + list.length
  d.append(s)
  for (const f of list) {
    const show = (hub.list.shows || []).find(x => x.feed === f.feed)
    const row = document.createElement('div')
    row.textContent = (show?.title || f.feed) + ' '
    row.append(button('Stop following', async () => {
      await hubFollowSave((await hubFollowList()).filter(x => x.feed !== f.feed))
      message.textContent = 'The server no longer follows ' + (show?.title || 'that feed') + '.'
      hubShows()
    }))
    d.append(row)
  }
  box.append(d)
}
{
  const form = el('#subscribe'), local = form.onsubmit
  form.onsubmit = e => {
    e.preventDefault()
    const url = webLink(el('#feed').value)
    if (!hub.connected || !url || !hub.features.includes('subscriptions')) return local(e)
    hubFollow(url).catch(err => { message.textContent = err.message })
  }
}

async function hubLibrary(){
  if (!hub.features.includes('media')) return
  const box = el('#hubLibrary')
  const [books, albums, video] = await Promise.all([
    fetch('/media/books.json').then(r => r.ok ? r.json() : {books: []}),
    fetch('/media/music/albums').then(r => r.ok ? r.json() : {albums: []}),
    fetch('/media/video/library').then(r => r.ok ? r.json() : {items: []}),
  ])
  hub.video = video.items || []
  box.replaceChildren()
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
  const named = v => v.name + (v.year ? ' (' + v.year + ')' : '')
  shelf('Movies', hub.video.filter(v => v.type === 'movie'), named, hubPlayVideo)
  shelf('Shows', hub.video.filter(v => v.type === 'show'), named, hubPlayVideo)
}

// A movie plays in the page's player; a show plays from its first episode, the rest queued.
async function hubPlayVideo(v){
  if (v.type === 'movie') return playEntry({title: v.name, url: v.url})
  const r = await fetch('/media/video/library/' + v.id)
  if (!r.ok) return
  const eps = (await r.json()).episodes.map(e => ({title: v.name + ' · S' + e.season + 'E' + e.episode + ' ' + e.name, url: e.url}))
  if (!eps.length) return
  playEntry(eps[0])
  eps.slice(1).forEach(enqueue)
}

// The Watch list: what's on your services (from TMDB, with IMDb ratings), searchable, and what's in your library.
async function hubWatch(){
  if (!hub.features.includes('watch')) return
  const data = await fetch('/files/watch/watch.json').then(r => r.ok ? r.json() : null).catch(() => null)
  if (!data?.titles?.length) return
  const box = el('#hubWatch')
  const labels = Object.fromEntries((data.services || []).map(s => [s.key, s.label]))
  const mine = new Map(hub.video.filter(v => v.imdb).map(v => [v.imdb, v]))
  const d = document.createElement('details')
  const s = document.createElement('summary')
  s.textContent = 'Watch · ' + data.titles.length + ' titles'
  const find = Object.assign(document.createElement('input'), {type: 'search', placeholder: 'Search titles, people, genres'})
  find.setAttribute('aria-label', 'Search the Watch list')
  const pick = document.createElement('select')
  pick.setAttribute('aria-label', 'Service')
  for (const [value, text] of [['', 'On your services'], ...(data.services || []).map(x => [x.key, x.label]),
                               ['library', 'In your library'], ['elsewhere', 'Not on yours']]) pick.append(new Option(text, value))
  const kind = document.createElement('select')
  kind.setAttribute('aria-label', 'Movies or shows')
  for (const [value, text] of [['', 'Movies and shows'], ['movie', 'Movies'], ['tv', 'Shows']]) kind.append(new Option(text, value))
  const list = document.createElement('ul')
  list.style.cssText = 'list-style:none;padding:0'
  const credit = document.createElement('small')
  credit.textContent = 'From TMDB (this product uses the TMDB API but is not endorsed or certified by TMDB), JustWatch and IMDb.'
  d.append(s, find, ' ', pick, ' ', kind, list, credit)
  box.replaceChildren(d)
  function draw(){
    const q = find.value.trim().toLowerCase(), where = pick.value
    const hits = data.titles.filter(t => {
      if (kind.value && t.kind !== kind.value) return false
      if (where === 'library') { if (!mine.has(t.imdb)) return false }
      else if (where === 'elsewhere') { if ((t.services || []).length) return false }
      else if (where) { if (!(t.services || []).includes(where)) return false }
      else if (!(t.services || []).length && !q) return false
      return !q || [t.title, ...(t.genres || []), ...(t.cast || []), ...(t.by || []), String(t.year || '')]
        .some(x => String(x).toLowerCase().includes(q))
    }).slice(0, 60)
    list.replaceChildren(...hits.map(t => {
      const li = document.createElement('li')
      li.style.cssText = 'display:flex;gap:.9rem;align-items:flex-start;margin:1rem 0'
      const img = Object.assign(document.createElement('img'), {alt: '', loading: 'lazy', width: 62, height: 93})
      img.style.cssText = 'flex:none;border-radius:4px;background:#1b3737;object-fit:cover'
      if (t.poster && data.images) img.src = data.images + 'w92' + t.poster
      const info = document.createElement('div')
      li.append(img, info)
      const b = document.createElement('b')
      b.textContent = t.title + (t.year ? ' (' + t.year + ')' : '')
      info.append(b)
      const bits = [t.imdbRating ? '★ ' + t.imdbRating + ' IMDb' : '', t.rated || '',
                    t.kind === 'tv' && t.seasons ? t.seasons + (t.seasons === 1 ? ' season' : ' seasons') : (t.runtime ? t.runtime + ' min' : ''),
                    (t.services || []).length ? (t.services || []).map(k => labels[k] || k).join(', ')
                                              : (t.elsewhere || []).length ? 'On ' + t.elsewhere.join(', ') : '',
                    (t.awards || [])[0] || ''].filter(Boolean)
      info.append(' · ' + bits.join(' · '))
      const own = mine.get(t.imdb)
      if (own) info.append(' ', button('Play from your library', () => hubPlayVideo(own)))
      if (t.trailer) {
        const a = Object.assign(document.createElement('a'), {href: 'https://www.youtube.com/watch?v=' + encodeURIComponent(t.trailer),
                                                               target: '_blank', rel: 'noopener noreferrer', textContent: 'Trailer'})
        info.append(' ', a)
      }
      if (t.overview) {
        const p = document.createElement('small')
        p.textContent = ' ' + t.overview
        info.append(document.createElement('br'), p)
      }
      return li
    }))
    if (!hits.length) list.replaceChildren(Object.assign(document.createElement('li'), {textContent: 'Nothing matches.'}))
  }
  find.oninput = pick.onchange = kind.onchange = draw
  draw()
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
