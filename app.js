// Brookstream in the browser: the Android app's tabs and screens (Shows, Books, Music, News, Watch) and its
// player (ad-free copies, skips, transcripts, chapters, Up next). Works alone (podcasts, LibriVox, radio), and with
// your Brookstream server it adds the server's shows, library and Watch list, reads feeds that block browsers, and
// keeps your place in step with the phone.
'use strict'

// ---------- small helpers ----------

const $ = s => document.querySelector(s)
function h(tag, props, ...kids) {
  const e = document.createElement(tag)
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue
    if (k === 'class') e.className = v
    else if (k.startsWith('on')) e[k] = v
    else if (k === 'style') e.style.cssText = v
    else if (k === 'value') e.value = v
    else e.setAttribute(k, v === true ? '' : v)
  }
  for (const c of kids.flat(Infinity)) if (c != null && c !== false && c !== '') e.append(c instanceof Node ? c : String(c))
  return e
}
const ICONS = {
  mic: 'M12 14c1.66 0 2.99-1.34 2.99-3L15 5c0-1.66-1.34-3-3-3S9 3.34 9 5v6c0 1.66 1.34 3 3 3zm5.3-3c0 3-2.54 5.1-5.3 5.1S6.7 14 6.7 11H5c0 3.41 2.72 6.23 6 6.72V21h2v-3.28c3.28-.48 6-3.3 6-6.72h-1.7z',
  shows: 'M3 3v8h8V3H3zm6 6H5V5h4v4zm-6 4v8h8v-8H3zm6 6H5v-4h4v4zm4-16v8h8V3h-8zm6 6h-4V5h4v4zm-6 4v8h8v-8h-8zm6 6h-4v-4h4v4z',
  books: 'M21 5c-1.11-.35-2.33-.5-3.5-.5-1.95 0-4.05.4-5.5 1.5-1.45-1.1-3.55-1.5-5.5-1.5S2.45 4.9 1 6v14.65c0 .25.25.5.5.5.1 0 .15-.05.25-.05C3.1 20.45 5.05 20 6.5 20c1.95 0 4.05.4 5.5 1.5 1.35-.85 3.8-1.5 5.5-1.5 1.65 0 3.35.3 4.75 1.05.1.05.15.05.25.05.25 0 .5-.25.5-.5V6c-.6-.45-1.25-.75-2-1zm0 13.5c-1.1-.35-2.3-.5-3.5-.5-1.7 0-4.15.65-5.5 1.5V8c1.35-.85 3.8-1.5 5.5-1.5 1.2 0 2.4.15 3.5.5v11.5z',
  music: 'M12 3v10.55c-.59-.34-1.27-.55-2-.55-2.21 0-4 1.79-4 4s1.79 4 4 4 4-1.79 4-4V7h4V3h-6z',
  news: 'M19 3H5c-1.1 0-2 .9-2 2v14c0 1.1.9 2 2 2h14c1.1 0 2-.9 2-2V5c0-1.1-.9-2-2-2zm0 16H5V5h14v14zM7 7h10v2H7zm0 4h10v2H7zm0 4h7v2H7z',
  watch: 'M18 4l2 4h-3l-2-4h-2l2 4h-3l-2-4H8l2 4H7L5 4H4c-1.1 0-1.99.9-1.99 2L2 18c0 1.1.9 2 2 2h16c1.1 0 2-.9 2-2V4h-4z',
  search: 'M15.5 14h-.79l-.28-.27A6.471 6.471 0 0 0 16 9.5 6.5 6.5 0 1 0 9.5 16c1.61 0 3.09-.59 4.23-1.57l.27.28v.79l5 4.99L20.49 19l-4.99-5zm-6 0C7.01 14 5 11.99 5 9.5S7.01 5 9.5 5 14 7.01 14 9.5 11.99 14 9.5 14z',
  back: 'M20 11H7.83l5.59-5.59L12 4l-8 8 8 8 1.41-1.41L7.83 13H20v-2z',
  play: 'M8 5v14l11-7z',
  pause: 'M6 19h4V5H6v14zm8-14v14h4V5h-4z',
  done: 'M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm-2 15l-5-5 1.41-1.41L10 14.17l7.59-7.59L19 8l-9 9z',
  check: 'M9 16.17L4.83 12l-1.42 1.42L9 19 21 7l-1.41-1.41z',
  star: 'M12 17.27L18.18 21l-1.64-7.03L22 9.24l-7.19-.61L12 2 9.19 8.63 2 9.24l5.46 4.73L5.82 21z',
  starOff: 'M22 9.24l-7.19-.62L12 2 9.19 8.63 2 9.24l5.46 4.73L5.82 21 12 17.27 18.18 21l-1.63-7.03L22 9.24zM12 15.4l-3.76 2.27 1-4.28-3.32-2.88 4.38-.38L12 6.1l1.71 4.04 4.38.38-3.32 2.88 1 4.28L12 15.4z',
  save: 'M17 3H7c-1.1 0-1.99.9-1.99 2L5 21l7-3 7 3V5c0-1.1-.9-2-2-2zm0 15l-5-2.18L7 18V5h10v13z',
  saved: 'M17 3H7c-1.1 0-1.99.9-1.99 2L5 21l7-3 7 3V5c0-1.1-.9-2-2-2z',
  replay: 'M12 5V1L7 6l5 5V7c3.31 0 6 2.69 6 6s-2.69 6-6 6-6-2.69-6-6H4c0 4.42 3.58 8 8 8s8-3.58 8-8-3.58-8-8-8z',
  more: 'M12 8c1.1 0 2-.9 2-2s-.9-2-2-2-2 .9-2 2 .9 2 2 2zm0 2c-1.1 0-2 .9-2 2s.9 2 2 2 2-.9 2-2-.9-2-2-2zm0 6c-1.1 0-2 .9-2 2s.9 2 2 2 2-.9 2-2-.9-2-2-2z',
  down: 'M16.59 8.59L12 13.17 7.41 8.59 6 10l6 6 6-6z',
  next: 'M6 18l8.5-6L6 6v12zM16 6v12h2V6h-2z',
  radio: 'M3.24 6.15C2.51 6.43 2 7.17 2 8v12c0 1.1.89 2 2 2h16c1.11 0 2-.9 2-2V8c0-1.11-.89-2-2-2H8.3l8.26-3.34L15.88 1 3.24 6.15zM7 20c-1.66 0-3-1.34-3-3s1.34-3 3-3 3 1.34 3 3-1.34 3-3 3zm13-8h-2v-2h-2v2H4V8h16v4z',
  trailer: 'M21 3H3c-1.1 0-2 .9-2 2v14c0 1.1.9 2 2 2h18c1.1 0 2-.9 2-2V5c0-1.1-.9-2-2-2zM9.5 16.5v-9l7 4.5-7 4.5z',
  close: 'M19 6.41L17.59 5 12 10.59 6.41 5 5 6.41 10.59 12 5 17.59 6.41 19 12 13.41 17.59 19 19 17.59 13.41 12z',
  sleep: 'M12.34 2.02C6.59 1.82 2 6.42 2 12c0 5.52 4.48 10 10 10 3.71 0 6.93-2.02 8.66-5.02-7.51-.25-12.09-8.43-8.32-14.96z',
  add: 'M19 13h-6v6h-2v-6H5v-2h6V5h2v6h6v2z',
  arrow: 'M7 10l5 5 5-5z',
}
function icon(name, cls = '') {
  const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg')
  s.setAttribute('viewBox', '0 0 24 24')
  s.setAttribute('aria-hidden', 'true')
  s.setAttribute('class', 'i ' + cls)
  const p = document.createElementNS('http://www.w3.org/2000/svg', 'path')
  p.setAttribute('d', ICONS[name])
  s.append(p)
  return s
}
const iconButton = (name, label, onclick, cls = '') => h('button', {class: 'ib ' + cls, 'aria-label': label, title: label, onclick}, icon(name))
const store = {
  get(k, d) { try { const v = JSON.parse(localStorage.getItem('brookstream.' + k)); return v ?? d } catch { return d } },
  set(k, v) { try { localStorage.setItem('brookstream.' + k, JSON.stringify(v)) } catch { toast('Browser storage is full or off: this lasts only for this tab.') } },
}
const now = () => Math.floor(Date.now() / 1000)
function ago(sec) {
  if (!sec) return ''
  const d = now() - sec
  if (d < 90) return 'Just now'
  if (d < 3600) return Math.round(d / 60) + ' min ago'
  if (d < 86400) return Math.round(d / 3600) + ' h ago'
  if (d < 2 * 86400) return 'Yesterday'
  if (d < 7 * 86400) return Math.floor(d / 86400) + ' d ago'
  return new Date(sec * 1000).toLocaleDateString(undefined, {month: 'short', day: 'numeric', ...(d > 300 * 86400 ? {year: 'numeric'} : {})})
}
function length(sec) {
  sec = Math.round(sec || 0)
  if (!sec) return ''
  if (sec < 60) return sec + ' s'
  const m = Math.round(sec / 60)
  return m < 60 ? m + ' min' : Math.floor(m / 60) + ' h' + (m % 60 ? ' ' + (m % 60) + ' min' : '')
}
function clock(t) {
  t = Math.max(0, Math.floor(t || 0))
  const s = String(t % 60).padStart(2, '0'), m = Math.floor(t / 60) % 60, hrs = Math.floor(t / 3600)
  return hrs ? hrs + ':' + String(m).padStart(2, '0') + ':' + s : m + ':' + s
}
function art(src, cls, label = '') {
  const box = h('div', {class: 'art ' + (cls || '')}, label && h('span', {}, label))
  if (src) {
    const img = h('img', {alt: '', loading: 'lazy', src, referrerpolicy: 'no-referrer'})
    img.onerror = () => img.remove()
    box.append(img)
  }
  return box
}
// Plain text with its web links made clickable.
function linked(text) {
  const out = h('span', {})
  let last = 0
  for (const m of text.matchAll(/https?:\/\/[^\s<>"')]+/g)) {
    out.append(text.slice(last, m.index), h('a', {href: m[0], target: '_blank', rel: 'noopener noreferrer'}, m[0]))
    last = m.index + m[0].length
  }
  out.append(text.slice(last))
  return out
}
let toastTimer
function toast(text) {
  const t = $('#toast')
  t.textContent = text
  t.hidden = false
  clearTimeout(toastTimer)
  toastTimer = setTimeout(() => { t.hidden = true }, 4500)
}
async function getJson(url, init) {
  const r = await fetch(url, {credentials: 'omit', referrerPolicy: 'no-referrer', signal: AbortSignal.timeout(20000), ...init})
  if (!r.ok) throw Error('HTTP ' + r.status)
  return r.json()
}

// ---------- your server ----------

const server = {
  base: '', ok: false, token: localStorage.getItem('brookstream.token') || '', features: [], tokenNeeded: false,
  shows: [], adfree: {}, books: [], albums: [], video: [], watch: null, full: {},
}
const has = f => server.ok && server.features.includes(f)
// A file the server publishes, as a URL (the demo serves them from demo/server/).
const serverFile = path => window.hubDemo ? hubDemo.url(path) : server.base + path
async function api(path, options = {}) {
  const headers = {...(server.token ? {Authorization: 'Bearer ' + server.token} : {}), ...(options.headers || {})}
  const r = await fetch(server.base + path, {...options, headers})
  if (r.status === 404) return null
  if (!r.ok) throw Error(r.status === 401 ? 'The server refused the token.' : 'HTTP ' + r.status)
  return r.json()
}
const putRecord = (key, data, summary = '') => api('/api/records/' + key, {method: 'PUT', headers: {'Content-Type': 'application/json'},
                                                                         body: JSON.stringify({data, summary})})
async function connect() {
  const bases = [...new Set([store.get('server', ''), /^https?:$/.test(location.protocol) ? location.origin : ''].filter(Boolean))]
  for (const base of bases) {
    const ping = await getJson(base + '/api/ping').catch(() => null)
    if (ping?.name !== 'brookstream') continue
    server.base = base
    server.features = ping.features || []
    try {
      await api('/api/records/check')         // a record nobody writes: 404 means the token was accepted
    } catch {
      server.tokenNeeded = true
      server.ok = false
      draw()
      return
    }
    server.ok = true
    server.tokenNeeded = false
    await Promise.all([loadServerShows(), loadServerLibrary(), syncProgress()])
    draw()
    loadWatch().then(draw)
    return
  }
}
async function loadServerShows() {
  if (!has('podcasts')) return
  const [list, adfree] = await Promise.all([
    fetch(server.base + '/files/podcasts/podcasts.json').then(r => r.ok ? r.json() : {shows: []}).catch(() => ({shows: []})),
    fetch(server.base + '/files/podcasts/adfree/index.json?t=' + Date.now()).then(r => r.ok ? r.json() : {eps: {}}).catch(() => ({eps: {}})),
  ])
  server.adfree = adfree.eps || {}
  server.shows = (list.shows || []).map(s => serverShow(s, s.eps || []))
}
function serverShow(s, eps) {
  const show = {id: s.id, title: s.title, author: s.author || '', feed: s.feed || '', category: s.category || 'Other', desc: s.desc || '',
                art: s.art ? serverFile('/files/podcasts/' + s.art) : (s.image || ''), server: true, count: s.count || eps.length}
  show.eps = eps.map(e => episode(show, e))
  return show
}
function episode(show, e) {
  const ad = server.adfree[e.id]?.f === 1 ? server.adfree[e.id] : null
  return {id: e.id, show, title: e.t || 'Untitled episode', date: e.d || 0, secs: ad?.d || e.s || 0, desc: e.x || '', art: e.art || '',
          url: ad ? serverFile('/files/podcasts/adfree/' + e.id + '.mp3?v=' + ad.at) : (e.u || ''),
          ad, chapters: e.c || '', yt: e.v || '', hasTranscript: !!(ad?.x)}
}
// The whole episode list of a server show (podcasts.json carries only the newest).
async function fullShow(show) {
  if (!show.server || server.full[show.id]) return server.full[show.id] || show.eps
  const data = await fetch(server.base + '/files/podcasts/shows/' + show.id + '.json').then(r => r.ok ? r.json() : null).catch(() => null)
  if (data?.eps) {
    if (data.desc) show.desc = data.desc
    server.full[show.id] = data.eps.map(e => episode(show, e))
  }
  return server.full[show.id] || show.eps
}
async function loadServerLibrary() {
  if (!has('media')) return
  const [books, albums, video] = await Promise.all([
    fetch(server.base + '/media/books.json').then(r => r.ok ? r.json() : {}).catch(() => ({})),
    fetch(server.base + '/media/music/albums').then(r => r.ok ? r.json() : {}).catch(() => ({})),
    fetch(server.base + '/media/video/library').then(r => r.ok ? r.json() : {}).catch(() => ({})),
  ])
  server.books = (books.books || []).map(b => ({id: 'srv:' + b.id, title: b.title, author: b.author || '', art: b.art || '', desc: b.desc || '',
                                                secs: b.secs || 0, shelf: 'Local Media', parts: (b.parts || []).map(p => ({title: p.title, url: p.url, secs: p.secs || 0}))}))
  server.albums = albums.albums || []
  server.video = video.items || []
}
async function loadWatch() {
  if (!has('watch')) return
  server.watch = await fetch(server.base + '/files/watch/watch.json').then(r => r.ok ? r.json() : null).catch(() => null)
}
// A feed or page the browser can't read itself (the publisher sends no CORS header): the server reads it.
async function readText(url) {
  try {
    const r = await fetch(url, {credentials: 'omit', referrerPolicy: 'no-referrer', signal: AbortSignal.timeout(15000)})
    if (r.ok) return await r.text()
  } catch {}
  if (!has('fetch')) throw Error('blocked')
  const r = await fetch(server.base + '/api/fetch?url=' + encodeURIComponent(url),
                        {headers: server.token ? {Authorization: 'Bearer ' + server.token} : {}, signal: AbortSignal.timeout(30000)})
  if (!r.ok) throw Error('HTTP ' + r.status)
  return r.text()
}

// ---------- your shows, places and lists (this browser; the server's too when connected) ----------

// progress[id] = [seconds, duration, done, when, showId, heard in the ad-free copy] (the server's record shape)
let progress = store.get('progress', {})
let subs = store.get('subs', [])          // podcasts subscribed in this browser: parsePodcast results
const bookPlaces = store.get('bookPlaces', {})
const radio = store.get('radio', {fav: [], recent: []})
const watchMine = store.get('watchMine', {saved: [], seen: []})
const ui = {shows: {view: 'episodes', chip: 'All'}, books: {chip: 'All'}, music: {chip: ''}, news: {chip: 'All'}, watch: {chip: 'All', kind: '', genre: ''}}
const previews = {}                       // shows found but not subscribed: id -> show
const savedProgress = () => store.set('progress', progress)

// The page before this one kept shows as {title, url, episodes: [{title, url, published, at}]}.
;(() => {
  const old = store.get('library.v1', null)
  if (!Array.isArray(old)) return
  for (const s of old) {
    if (!s?.url || subs.some(x => x.feed === s.url)) continue
    const id = feedShowId(s.url)
    subs.push({id, title: s.title, author: '', art: '', desc: '', feed: s.url, category: 'Other', fetched: 0,
               eps: (s.episodes || []).map(e => ({id: episodeId(e.url), t: e.title, u: e.url, d: Math.floor((e.published || 0) / 1000), s: 0, x: ''}))})
    for (const e of s.episodes || []) if (e.at) progress[episodeId(e.url)] = [e.at, 0, 0, now(), id, 0]
  }
  store.set('subs', subs)
  savedProgress()
  localStorage.removeItem('brookstream.library.v1')
})()

function localShows() {
  return subs.map(s => {
    const show = {id: s.id, title: s.title, author: s.author, feed: s.feed, category: s.category || 'Other', desc: s.desc, art: s.art, server: false}
    show.eps = (s.eps || []).map(e => episode(show, e))
    return show
  })
}
let showCache = null
function allShows() {
  if (showCache) return showCache
  const onServer = new Set(server.shows.map(s => s.feed))
  showCache = [...server.shows, ...localShows().filter(s => !onServer.has(s.feed))]
  return showCache
}
const findShow = id => allShows().find(s => s.id === id) || previews[id]
const isSubscribed = feed => allShows().some(s => s.feed === feed)

async function syncProgress() {
  if (!has('records')) return
  const rec = await api('/api/records/progress').catch(() => null)
  for (const [id, p] of Object.entries(rec?.data?.progress || {})) {
    if (!progress[id] || (p[3] || 0) > (progress[id][3] || 0)) progress[id] = p
  }
  savedProgress()
}
let sentAt = 0
async function sendProgress(force) {
  if (!has('records') || (!force && Date.now() - sentAt < 30000)) return
  sentAt = Date.now()
  try {
    const rec = await api('/api/records/progress')
    const all = rec?.data?.progress || {}
    for (const [id, p] of Object.entries(progress)) if (!all[id] || (p[3] || 0) > (all[id][3] || 0)) all[id] = p
    await putRecord('progress', {progress: all}, String(Object.keys(all).length))
  } catch {}
}

// What a browser subscription keeps (browser storage holds only a few MB).
const keepEps = eps => eps.slice(0, 150).map(({id, t, d, s, u, x, art}) => ({id, t, d, s, u, x: (x || '').slice(0, 1500), art}))
async function subscribe(found) {
  // Through the server when connected: it reads the feed (publishers that block browsers too), and the phone sees it.
  if (has('subscriptions')) {
    const rec = await api('/api/records/subscriptions-browser').catch(() => null)
    const list = rec?.data?.shows || []
    if (!list.some(s => s.feed === found.feed)) {
      list.push({feed: found.feed, title: found.title, category: found.category || 'Other', added: now()})
      await putRecord('subscriptions-browser', {shows: list}, String(list.length))
    }
    toast('Your server is reading ' + found.title + '…')
    api('/api/refresh', {method: 'POST'}).catch(() => {})
    for (let i = 0; i < 12; i++) {
      await new Promise(r => setTimeout(r, 5000))
      await loadServerShows()
      showCache = null
      if (server.shows.some(s => s.feed === found.feed)) { toast('Subscribed to ' + found.title + '. The phone has it too.'); draw(); return }
    }
    toast('Your server will list ' + found.title + ' once it has read the feed.')
    return
  }
  try {
    const parsed = found.eps?.length ? found : parsePodcast(await readText(found.feed), found.feed)
    subs = [{...parsed, eps: keepEps(parsed.eps), title: found.title || parsed.title,
             art: found.art || parsed.art, category: found.category || 'Other', fetched: now()}, ...subs.filter(s => s.feed !== found.feed)]
    store.set('subs', subs)
    showCache = null
    toast('Subscribed to ' + (found.title || parsed.title) + '.')
    draw()
  } catch (e) {
    toast(e.message === 'blocked' ? 'This publisher doesn’t let browsers read its feed. Connect your Brookstream server and it reads it for you.'
                                  : 'Couldn’t read that feed.')
  }
}
async function unsubscribe(show) {
  if (show.server) {
    const rec = await api('/api/records/subscriptions-browser').catch(() => null)
    const list = rec?.data?.shows || []
    if (!list.some(s => s.feed === show.feed)) { toast('This show comes from the phone or the server’s list: unsubscribe there.'); return }
    await putRecord('subscriptions-browser', {shows: list.filter(s => s.feed !== show.feed)}, String(list.length - 1))
    server.shows = server.shows.filter(s => s.id !== show.id)
  }
  subs = subs.filter(s => s.feed !== show.feed)
  store.set('subs', subs)
  showCache = null
  toast('Unsubscribed from ' + show.title + '.')
  draw()
}
// Re-reads this browser's feeds now and then (the server keeps its own shows fresh).
async function refreshSubs() {
  let changed = false
  for (const s of subs) {
    if (now() - (s.fetched || 0) < 3600) continue
    try {
      const p = parsePodcast(await readText(s.feed), s.feed)
      Object.assign(s, {eps: keepEps(p.eps), fetched: now(),
                        art: s.art || p.art, desc: s.desc || p.desc})
      changed = true
    } catch { s.fetched = now() - 3000 }
  }
  if (changed) { store.set('subs', subs); showCache = null; draw() }
}

// ---------- routes ----------

const TABS = [['shows', 'Shows'], ['books', 'Books'], ['music', 'Music'], ['news', 'News'], ['watch', 'Watch']]
const scrolls = {}
let shownHash = ''
function route() {
  const [name = 'shows', ...args] = location.hash.replace(/^#\/?/, '').split('/').map(decodeURIComponent)
  return {name, args, tab: {show: 'shows', ep: 'shows', book: 'books', title: 'watch'}[name] || (TABS.some(t => t[0] === name) ? name : 'shows')}
}
const go = hash => { location.hash = hash }
function draw() {
  showCache = null
  const r = route()
  const keep = shownHash === location.hash
  if (!keep && shownHash) scrolls[shownHash] = scrollY
  const view = $('#view')
  view.replaceChildren(screen(r))
  for (const b of document.querySelectorAll('#tabs button')) b.toggleAttribute('aria-current', b.dataset.tab === r.tab)
  if (!keep) scrollTo(0, scrolls[location.hash] || 0)
  shownHash = location.hash
}
function screen(r) {
  const a = r.args
  switch (r.name) {
    case 'show': return showScreen(a[0])
    case 'ep': return episodeScreen(a[0], a[1])
    case 'book': return bookScreen(a[0])
    case 'title': return titleScreen(a[0])
    case 'books': return a[0] === 'find' ? findBooks() : booksTab()
    case 'music': return a[0] === 'find' ? findStations() : musicTab()
    case 'news': return a[0] === 'find' ? findNews() : newsTab()
    case 'watch': return watchTab(a[0] === 'find')
    default: return a[0] === 'find' ? findShows() : showsTab()
  }
}
// The top of a tab: the app's mark, search, and the menu.
function tabBar(find) {
  return h('header', {class: 'bar'}, h('div', {class: 'mark', title: 'Brookstream'}, icon('mic')), h('span', {class: 'grow'}),
           iconButton('search', 'Search', () => go(find)), iconButton('more', 'More', openMenu))
}
const backBar = title => h('header', {class: 'bar'}, iconButton('back', 'Back', () => history.length > 1 ? history.back() : go('#/')),
                           h('h1', {}, title))
function chips(list, selected, pick) {
  return h('div', {class: 'chips'}, list.map(c => typeof c === 'object' && !(c instanceof Node) && c.find
    ? h('button', {class: 'chip', onclick: c.find}, icon('search'), 'Find')
    : c instanceof Node ? c
    : h('button', {class: 'chip', 'aria-pressed': String(c === selected), onclick: () => pick(c)}, c)))
}
function empty(title, text, ...actions) {
  return h('div', {class: 'empty'}, h('h2', {}, title), h('p', {}, text), actions)
}
// Long lists draw in pages as you scroll.
function paged(rows, make, size = 40) {
  const box = h('div', {class: 'list'})
  let shown = 0
  const more = h('div', {class: 'sentinel'})
  const io = new IntersectionObserver(es => { if (es.some(e => e.isIntersecting)) add() }, {rootMargin: '600px'})
  function add() {
    more.remove()
    for (const r of rows.slice(shown, shown + size)) box.append(make(r))
    shown += size
    if (shown < rows.length) { box.append(more); io.observe(more) } else io.disconnect()
  }
  add()
  return box
}

// ---------- Shows ----------

function showsTab() {
  const st = ui.shows, shows = allShows()
  const v = h('div', {}, tabBar('#/shows/find'))
  v.append(h('div', {class: 'seg'}, ['episodes', 'shows'].map(k => h('button', {'aria-pressed': String(st.view === k),
    onclick: () => { st.view = k; draw() }}, k === 'episodes' ? 'Episodes' : 'Shows'))))
  const cats = [...new Set(shows.map(s => s.category).filter(c => c && c !== 'Other'))].sort()
  const eps = shows.flatMap(s => s.eps)
  const list = ['All', 'In progress', ...(eps.some(e => e.ad) ? ['No ads'] : []), ...cats]
  if (!list.includes(st.chip)) st.chip = 'All'
  v.append(chips([{find: () => go('#/shows/find')}, ...list], st.chip, c => { st.chip = c; draw() }))
  if (!shows.length) {
    v.append(empty('No shows yet', 'Find podcasts to follow. They stay in this browser' + (server.ok ? ' and on your server.' : '.'),
                   h('button', {class: 'pill filled', onclick: () => go('#/shows/find')}, 'Find shows'),
                   !server.ok && h('a', {class: 'pill', href: '?demo'}, 'Try the demo')))
    return v
  }
  const inCat = s => st.chip === 'All' || st.chip === 'In progress' || st.chip === 'No ads' || s.category === st.chip
  if (st.view === 'shows') {
    v.append(h('div', {class: 'grid shows'}, shows.filter(inCat).map(s => h('button', {class: 'card', onclick: () => go('#/show/' + s.id)},
      art(s.art, 'sq', s.title), h('b', {}, s.title)))))
    return v
  }
  const rows = eps.filter(e => inCat(e.show) && (st.chip !== 'No ads' || e.ad) &&
                          (st.chip !== 'In progress' || (progress[e.id] && !progress[e.id][2] && progress[e.id][0] > 5)))
    .sort((a, b) => st.chip === 'In progress' ? (progress[b.id][3] || 0) - (progress[a.id][3] || 0) : b.date - a.date)
  v.append(h('h2', {class: 'section'}, st.chip === 'In progress' ? 'Continue listening' : 'Latest'))
  v.append(rows.length ? paged(rows, e => epRow(e)) : h('p', {class: 'hint'}, 'Nothing here yet.'))
  return v
}
function epRow(e, withArt = true) {
  const p = progress[e.id], played = p?.[2], frac = p && !played && p[1] ? p[0] / p[1] : 0
  return h('div', {class: 'ep' + (played ? ' played' : ''), role: 'link', tabindex: 0, onclick: () => go('#/ep/' + e.show.id + '/' + e.id),
                   onkeydown: k => { if (k.key === 'Enter') go('#/ep/' + e.show.id + '/' + e.id) }},
    withArt && art(e.art || e.show.art, 'ep-art', e.show.title),
    h('div', {class: 'body'},
      h('div', {class: 't'}, e.title),
      h('div', {class: 'meta'}, h('b', {}, e.show.title), e.ad && h('span', {class: 'badge', title: 'Ads removed by your server'}, 'No ads'),
        h('span', {class: 'when'}, [ago(e.date), e.secs && !played ? length(e.secs) : '', played ? 'Played' : ''].filter(Boolean).join(' · '))),
      e.desc && h('div', {class: 'd'}, e.desc),
      frac > 0 && h('div', {class: 'bar-p'}, h('i', {style: 'width:' + Math.min(100, frac * 100) + '%'}))),
    played && icon('done', 'done'))
}
function showScreen(id) {
  const show = findShow(id)
  if (!show) return h('div', {}, backBar('Show'), empty('Not found', 'This show isn’t in your list any more.'))
  const v = h('div', {}, backBar(show.title))
  const subscribed = isSubscribed(show.feed)
  v.append(h('div', {class: 'hero'}, art(show.art, 'big', show.title),
    h('div', {}, h('h2', {}, show.title), h('div', {class: 'sub'}, show.author), h('div', {class: 'sub'}, show.category !== 'Other' ? show.category : ''),
      h('button', {class: 'pill ' + (subscribed ? '' : 'filled'), onclick: () => subscribed ? unsubscribe(show) : subscribe(show)},
        subscribed ? [icon('check'), 'Subscribed'] : [icon('add'), 'Subscribe']))))
  if (show.desc) v.append(h('p', {class: 'desc clamp', onclick: e => e.currentTarget.classList.toggle('clamp')}, show.desc))
  const list = h('div', {}, show.eps.length ? paged(show.eps, e => epRow(e, false)) : h('p', {class: 'hint'}, 'Loading episodes…'))
  v.append(h('h2', {class: 'section'}, 'Episodes'), list)
  if (show.server && !server.full[show.id]) fullShow(show).then(eps => { if (route().name === 'show') list.replaceChildren(paged(eps, e => epRow(e, false))) })
  if (!show.eps.length && previews[id]?.loading) previews[id].loading.then(() => { if (route().name === 'show') draw() })
  return v
}
function findEpisode(showId, id) {
  const show = findShow(showId)
  return show && (show.eps.find(e => e.id === id) || (server.full[showId] || []).find(e => e.id === id))
}
function episodeScreen(showId, id) {
  const e = findEpisode(showId, id)
  if (!e) {
    const show = findShow(showId)
    if (show?.server && !server.full[showId]) fullShow(show).then(() => draw())
    return h('div', {}, backBar('Episode'), empty('Not found', show ? 'Loading…' : 'This episode isn’t in your list any more.'))
  }
  const p = progress[e.id], played = p?.[2], resume = p && !played && p[0] > 5
  const v = h('div', {}, backBar(e.show.title))
  v.append(h('div', {class: 'hero small'}, art(e.art || e.show.art, 'mid', e.show.title),
    h('div', {}, h('b', {}, e.show.title), h('div', {class: 'sub'}, [ago(e.date), length(e.secs)].filter(Boolean).join(' · ')),
      e.ad && h('span', {class: 'badge'}, 'No ads'))))
  v.append(h('h2', {class: 'ep-title'}, e.title))
  const playing = player.entry?.id === e.id
  v.append(h('div', {class: 'actions'},
    e.url ? h('button', {class: 'pill filled', onclick: () => playing ? toggle() : playEpisode(e)},
              icon(playing && !media.paused ? 'pause' : 'play'), playing && !media.paused ? 'Pause' : resume ? 'Resume · ' + clock(p[0]) : 'Play')
          : e.yt && h('a', {class: 'pill filled', href: 'https://www.youtube.com/watch?v=' + encodeURIComponent(e.yt), target: '_blank', rel: 'noopener'}, icon('trailer'), 'Watch on YouTube'),
    h('button', {class: 'pill', onclick: () => markPlayed(e, !played)}, icon(played ? 'done' : 'check'), played ? 'Played' : 'Mark played')))
  if (e.url) v.append(h('div', {class: 'actions text'},
    h('button', {onclick: () => { queueAdd(epEntry(e), true); toast('Plays next.') }}, 'Play next'),
    h('button', {onclick: () => { queueAdd(epEntry(e)); toast('Added to Up next.') }}, 'Add to Up next')))
  if (e.ad) {
    const cut = (e.ad.cuts || []).reduce((n, [s, t]) => n + t - s, 0)
    v.append(h('p', {class: 'note'}, 'Your server removed ' + (e.ad.cuts || []).length + ((e.ad.cuts || []).length === 1 ? ' ad break' : ' ad breaks') +
      ' (' + length(cut) + ')' + ((e.ad.maybe || []).length ? ', and offers ' + e.ad.maybe.length + ' more as a skip.' : '.') +
      (e.ad.x ? ' Its transcript follows along in the player.' : '')))
  }
  if (e.desc) v.append(h('h3', {class: 'label'}, 'Summary'), h('p', {class: 'desc'}, linked(e.desc)))
  return v
}
function markPlayed(e, done) {
  progress[e.id] = done ? [0, e.secs || 0, 1, now(), e.show.id, e.ad ? 1 : 0] : [0, e.secs || 0, 0, now(), e.show.id, e.ad ? 1 : 0]
  savedProgress()
  sendProgress(true)
  draw()
}

function findShows() {
  const v = h('div', {}, backBar('Find shows'))
  const input = h('input', {type: 'search', class: 'find', placeholder: 'Search shows, episodes, all podcasts', 'aria-label': 'Search podcasts',
                            value: ui.shows.q || ''})
  const out = h('div', {})
  v.append(h('div', {class: 'pad'}, input), out)
  let timer
  input.oninput = () => { clearTimeout(timer); ui.shows.q = input.value; timer = setTimeout(run, 350) }
  async function run() {
    const q = input.value.trim().toLowerCase()
    out.replaceChildren(h('p', {class: 'hint'}, q ? 'Searching…' : 'Loading top shows…'))
    const mine = q ? allShows().flatMap(s => s.eps).filter(e => (e.title + ' ' + e.show.title).toLowerCase().includes(q)).slice(0, 12) : []
    let found = []
    try {
      if (q) {
        const r = await getJson('https://itunes.apple.com/search?media=podcast&entity=podcast&limit=40&term=' + encodeURIComponent(q))
        found = r.results.filter(x => x.feedUrl).map(x => ({id: 'apple:' + x.collectionId, title: x.collectionName, author: x.artistName,
          art: x.artworkUrl600 || x.artworkUrl100, feed: x.feedUrl, category: x.primaryGenreName || 'Other'}))
      } else {
        const r = await getJson('https://itunes.apple.com/us/rss/toppodcasts/limit=50/json')
        found = (r.feed?.entry || []).map(x => ({id: 'apple:' + x.id.attributes['im:id'], title: x['im:name'].label, author: x['im:artist']?.label || '',
          art: x['im:image']?.at(-1)?.label || '', feed: '', category: x.category?.attributes?.label || 'Other'}))
      }
    } catch { out.replaceChildren(h('p', {class: 'hint'}, 'Apple’s podcast directory didn’t answer. Paste a feed address instead.')) }
    if (input.value.trim().toLowerCase() !== q) return
    out.replaceChildren()
    if (/^https?:\/\//.test(q)) out.append(h('div', {class: 'row'}, h('div', {class: 'body'}, h('b', {}, 'Subscribe to this feed'), h('div', {class: 'sub'}, input.value.trim())),
      h('button', {class: 'pill filled', onclick: () => subscribe({feed: input.value.trim(), title: '', category: 'Other'})}, 'Subscribe')))
    if (mine.length) out.append(h('h2', {class: 'section'}, 'In your shows'), mine.map(e => epRow(e)))
    if (found.length) out.append(h('h2', {class: 'section'}, q ? 'All podcasts' : 'Top shows'))
    for (const s of found) out.append(foundRow(s))
  }
  run()
  setTimeout(() => input.focus())
  return v
}
function foundRow(s) {
  const subscribed = s.feed && isSubscribed(s.feed)
  return h('div', {class: 'row', role: 'link', tabindex: 0, onclick: () => preview(s)},
    art(s.art, 'row-art', s.title), h('div', {class: 'body'}, h('b', {}, s.title), h('div', {class: 'sub'}, [s.author, s.category].filter(Boolean).join(' · '))),
    subscribed ? icon('check', 'done') : iconButton('add', 'Subscribe to ' + s.title, async ev => {
      ev.stopPropagation()
      await withFeed(s)
      subscribe(s)
    }))
}
async function withFeed(s) {
  if (s.feed) return s
  const r = await getJson('https://itunes.apple.com/lookup?entity=podcast&id=' + s.id.slice(6)).catch(() => null)
  s.feed = r?.results?.[0]?.feedUrl || ''
  return s
}
function preview(s) {
  const mine = allShows().find(x => x.feed && x.feed === s.feed)
  if (mine) return go('#/show/' + mine.id)
  if (!previews[s.id]) {
    previews[s.id] = {...s, eps: [], server: false}
    previews[s.id].loading = withFeed(s).then(() => readText(s.feed)).then(text => {
      const p = parsePodcast(text, s.feed)
      const show = previews[s.id]
      Object.assign(show, {feed: s.feed, desc: p.desc, art: s.art || p.art})
      show.eps = p.eps.map(e => episode(show, e))
    }).catch(() => { previews[s.id].desc = 'This publisher doesn’t let browsers read its feed' + (server.ok ? '.' : ': subscribe through your Brookstream server to hear it.') })
  }
  go('#/show/' + s.id)
}

// ---------- Books ----------

let bundled = null
async function loadBundled() {
  if (bundled) return bundled
  const data = await getJson('android/core/src/main/assets/audiobooks.json').catch(() => ({books: []}))
  bundled = (data.books || []).map(b => ({id: b.id, title: b.title, author: b.author, art: b.art, desc: b.desc, secs: Number(b.secs) || 0,
    shelf: b.shelf, link: b.librivox, parts: (b.chapters || []).map(c => ({title: c[0], url: c[1], secs: c[2] || 0}))}))
  return bundled
}
const foundBooks = {}
const allBooks = () => [...server.books, ...(bundled || []), ...Object.values(foundBooks)]
const findBook = id => allBooks().find(b => b.id === id)
function bookFraction(b) {
  const place = bookPlaces[b.id]
  if (!place) return 0
  if (place.done) return 1
  const before = b.parts.slice(0, place.part).reduce((n, p) => n + p.secs, 0)
  return b.secs ? Math.min(1, (before + place.t) / b.secs) : 0
}
function bookCard(b) {
  const f = bookFraction(b)
  return h('button', {class: 'card', onclick: () => go('#/book/' + encodeURIComponent(b.id))},
    art(b.art, 'sq', b.title), h('b', {}, b.title), h('span', {class: 'sub'}, b.author), f > 0 && h('div', {class: 'bar-p'}, h('i', {style: 'width:' + f * 100 + '%'})))
}
function booksTab() {
  const v = h('div', {}, tabBar('#/books/find'))
  if (!bundled) { loadBundled().then(() => { if (route().name === 'books') draw() }); v.append(h('p', {class: 'hint'}, 'Loading…')); return v }
  const shelves = [...new Set(bundled.map(b => b.shelf))]
  const list = ['All', ...(server.books.length ? ['Local Media'] : []), ...shelves]
  if (!list.includes(ui.books.chip)) ui.books.chip = 'All'
  v.append(chips([{find: () => go('#/books/find')}, ...list], ui.books.chip, c => { ui.books.chip = c; draw() }))
  const c = ui.books.chip
  if (c !== 'All') {
    v.append(h('div', {class: 'grid'}, (c === 'Local Media' ? server.books : bundled.filter(b => b.shelf === c)).map(bookCard)))
    return v
  }
  const going = allBooks().filter(b => bookPlaces[b.id] && !bookPlaces[b.id].done).sort((a, b) => bookPlaces[b.id].at - bookPlaces[a.id].at)
  if (going.length) v.append(h('h2', {class: 'section'}, 'Continue listening'), h('div', {class: 'grid'}, going.map(bookCard)))
  if (server.books.length) v.append(shelfRow('Local Media', server.books))
  for (const s of shelves) v.append(shelfRow(s, bundled.filter(b => b.shelf === s)))
  v.append(h('p', {class: 'hint'}, 'Free public-domain recordings from LibriVox volunteers.'))
  return v
}
function shelfRow(name, books) {
  return h('section', {}, h('h2', {class: 'section link', onclick: () => { ui.books.chip = name; draw(); scrollTo(0, 0) }}, name, h('span', {class: 'more'}, 'See all')),
           h('div', {class: 'shelf'}, books.slice(0, 14).map(bookCard)))
}
function bookScreen(id) {
  const b = findBook(id)
  if (!b) {
    if (!bundled) loadBundled().then(draw)
    return h('div', {}, backBar('Book'), empty(bundled ? 'Not found' : 'Loading…', ''))
  }
  const v = h('div', {}, backBar(b.title))
  const place = bookPlaces[b.id]
  v.append(h('div', {class: 'hero'}, art(b.art, 'big', b.title),
    h('div', {}, h('h2', {}, b.title), h('div', {class: 'sub'}, b.author),
      h('div', {class: 'sub'}, [length(b.secs), b.parts.length ? b.parts.length + ' parts' : ''].filter(Boolean).join(' · ')))))
  if (!b.parts.length) {
    loadParts(b).then(() => { if (route().name === 'book') draw() })
    v.append(h('p', {class: 'hint'}, 'Loading chapters…'))
    return v
  }
  const resume = place && !place.done
  v.append(h('div', {class: 'actions'}, h('button', {class: 'pill filled wide', onclick: () => playBook(b, resume ? place.part : 0, resume ? place.t : 0)},
    icon('play'), resume ? 'Resume · ' + b.parts[place.part]?.title : 'Play')))
  if (b.desc) v.append(h('p', {class: 'desc clamp', onclick: e => e.currentTarget.classList.toggle('clamp')}, b.desc))
  v.append(h('h3', {class: 'label'}, 'Contents'))
  b.parts.forEach((p, i) => v.append(h('div', {class: 'part' + (player.entry?.bookId === b.id && player.entry.part === i ? ' now' : ''), role: 'button', tabindex: 0,
    onclick: () => playBook(b, i, 0)}, h('span', {class: 'n'}, i + 1), h('div', {}, h('div', {}, p.title), h('div', {class: 'sub'}, length(p.secs))))))
  if (b.link) v.append(h('p', {class: 'hint'}, h('a', {href: b.link, target: '_blank', rel: 'noopener'}, 'This recording on LibriVox')))
  return v
}
// A LibriVox book's chapters from its Internet Archive item.
async function loadParts(b) {
  const item = b.ia || /archive\.org\/download\/([^/]+)/.exec(b.art || '')?.[1]
  if (!item) return
  const r = await getJson('https://archive.org/metadata/' + encodeURIComponent(item) + '/files').catch(() => null)
  const files = (r?.result || []).filter(f => /64kb\.mp3$/i.test(f.name) || f.format === '64Kbps MP3').sort((x, y) => x.name.localeCompare(y.name, undefined, {numeric: true}))
  b.parts = files.map(f => ({title: f.title || f.name.replace(/_64kb\.mp3$/i, ''), url: 'https://archive.org/download/' + item + '/' + encodeURIComponent(f.name),
                            secs: seconds(f.length || '')}))
  b.secs = b.secs || b.parts.reduce((n, p) => n + p.secs, 0)
}
function findBooks() {
  const v = h('div', {}, backBar('Find audiobooks'))
  const input = h('input', {type: 'search', class: 'find', placeholder: 'Title or author on LibriVox', 'aria-label': 'Search audiobooks', value: ui.books.q || ''})
  const out = h('div', {class: 'grid'})
  v.append(h('div', {class: 'pad'}, input), out)
  let timer
  input.oninput = () => { clearTimeout(timer); ui.books.q = input.value; timer = setTimeout(run, 400) }
  async function run() {
    const q = input.value.trim()
    if (q.length < 2) { out.replaceChildren(); return }
    const words = q.replace(/[^\p{L}\p{N} ]/gu, ' ').trim()
    const mine = allBooks().filter(b => (b.title + ' ' + b.author).toLowerCase().includes(q.toLowerCase()))
    const r = await getJson('https://archive.org/advancedsearch.php?q=' + encodeURIComponent('collection:librivoxaudio AND (title:(' + words + ') OR creator:(' + words + '))') +
                            '&fl[]=identifier&fl[]=title&fl[]=creator&fl[]=description&sort[]=downloads+desc&rows=40&output=json').catch(() => null)
    if (input.value.trim() !== q) return
    const found = (r?.response?.docs || []).filter(d => !mine.some(b => b.art?.includes('/' + d.identifier + '/'))).map(d => {
      const id = 'ia:' + d.identifier
      return foundBooks[id] ||= {id, ia: d.identifier, title: String(d.title || d.identifier).replace(/\s*\(version \d+.*$/i, ''),
        author: [].concat(d.creator || '')[0], art: 'https://archive.org/services/img/' + d.identifier, desc: plainText([].concat(d.description || '')[0], 600),
        secs: 0, shelf: 'Found', parts: [], link: 'https://archive.org/details/' + d.identifier}
    })
    out.replaceChildren(...[...mine, ...found].map(bookCard))
    if (!mine.length && !found.length) out.replaceChildren(h('p', {class: 'hint'}, 'No LibriVox recordings match.'))
  }
  run()
  setTimeout(() => input.focus())
  return v
}

// ---------- Music: radio, and your server's music ----------

const RADIO_HOSTS = ['https://de1.api.radio-browser.info', 'https://fi1.api.radio-browser.info', 'https://de2.api.radio-browser.info']
async function radioBrowser(path) {
  for (const host of RADIO_HOSTS) {
    const r = await getJson(host + path).catch(() => null)
    if (r) return r
  }
  return []
}
const secure = u => location.protocol !== 'https:' || /^https:/.test(u || '')
const station = s => ({id: s.stationuuid, name: s.name.trim(), tags: (s.tags || '').split(',').slice(0, 3).join(', '),
                       format: [s.codec, s.bitrate ? s.bitrate + 'k' : ''].filter(Boolean).join(' '), logo: s.favicon || '', url: s.url_resolved || s.url})
const STATION_CHIPS = {'SomaFM': null, 'Relax': 'ambient', 'Jazz': 'jazz', 'Classical': 'classical', 'News': 'news', 'Talk': 'talk', 'Rock': 'rock', 'Country': 'country'}
const stationCache = {}
async function stations(chip) {
  if (stationCache[chip]) return stationCache[chip]
  if (chip === 'SomaFM') {
    const r = await getJson('https://somafm.com/channels.json').catch(() => ({channels: []}))
    return stationCache[chip] = r.channels.map(c => ({id: 'soma:' + c.id, name: 'SomaFM ' + c.title, tags: c.genre.replace(/\|/g, ', '), format: 'MP3 128k',
      logo: c.image, url: 'https://ice2.somafm.com/' + c.id + '-128-mp3', desc: c.description}))
  }
  const list = await radioBrowser('/json/stations/search?tag=' + encodeURIComponent(STATION_CHIPS[chip]) + '&order=clickcount&reverse=true&hidebroken=true&limit=80')
  return stationCache[chip] = list.map(station).filter(s => secure(s.url)).slice(0, 50)
}
function musicTab() {
  const v = h('div', {}, tabBar('#/music/find'))
  const list = [...(server.albums.length ? ['Your music'] : []), ...(radio.fav.length ? ['Favorites'] : []), ...(radio.recent.length ? ['Recent'] : []), ...Object.keys(STATION_CHIPS)]
  if (!list.includes(ui.music.chip)) ui.music.chip = list[0]
  const c = ui.music.chip
  v.append(chips([{find: () => go('#/music/find')}, ...list], c, x => { ui.music.chip = x; draw() }))
  if (c === 'Your music') {
    v.append(h('div', {class: 'grid'}, server.albums.map(a => h('button', {class: 'card', onclick: () => playAlbum(a)},
      art(a.art, 'sq', a.name), h('b', {}, a.name), h('span', {class: 'sub'}, a.artist || '')))))
    return v
  }
  const out = h('div', {class: 'list'}, h('p', {class: 'hint'}, 'Loading stations…'))
  v.append(out)
  const fill = rows => out.replaceChildren(...(rows.length ? rows.map(stationRow) : [h('p', {class: 'hint'}, 'No stations here yet.')]))
  if (c === 'Favorites') fill(radio.fav)
  else if (c === 'Recent') fill(radio.recent)
  else stations(c).then(rows => { if (ui.music.chip === c) fill(rows) })
  return v
}
function stationRow(s) {
  const fav = radio.fav.some(x => x.id === s.id), on = player.entry?.kind === 'live' && player.entry.id === s.id
  return h('div', {class: 'row' + (on ? ' now' : ''), role: 'button', tabindex: 0, onclick: () => playStation(s)},
    art(s.logo, 'row-art', ''), h('div', {class: 'body'}, h('div', {class: 't1'}, s.name), h('div', {class: 'sub'}, [s.tags, s.format].filter(Boolean).join(' · '))),
    iconButton(fav ? 'star' : 'starOff', fav ? 'Remove from favorites' : 'Add to favorites', ev => {
      ev.stopPropagation()
      radio.fav = fav ? radio.fav.filter(x => x.id !== s.id) : [s, ...radio.fav]
      store.set('radio', radio)
      draw()
    }, fav ? 'on' : ''))
}
function findStations() {
  const v = h('div', {}, backBar('Find stations'))
  const input = h('input', {type: 'search', class: 'find', placeholder: 'Station name, genre or city', 'aria-label': 'Search radio stations'})
  const out = h('div', {class: 'list'})
  v.append(h('div', {class: 'pad'}, input), out, h('p', {class: 'hint'}, 'Stations from the community Radio Browser directory and SomaFM.'))
  let timer
  input.oninput = () => { clearTimeout(timer); timer = setTimeout(run, 400) }
  async function run() {
    const q = input.value.trim()
    if (q.length < 2) { out.replaceChildren(); return }
    const [byName, byTag] = await Promise.all([
      radioBrowser('/json/stations/search?name=' + encodeURIComponent(q) + '&order=clickcount&reverse=true&hidebroken=true&limit=40'),
      radioBrowser('/json/stations/search?tag=' + encodeURIComponent(q.toLowerCase()) + '&order=clickcount&reverse=true&hidebroken=true&limit=30')])
    if (input.value.trim() !== q) return
    const seen = new Set()
    const rows = [...byName, ...byTag].map(station).filter(s => secure(s.url) && !seen.has(s.id) && seen.add(s.id))
    out.replaceChildren(...(rows.length ? rows.map(stationRow) : [h('p', {class: 'hint'}, 'No stations match.')]))
  }
  setTimeout(() => input.focus())
  return v
}
async function playAlbum(a) {
  const r = await fetch(server.base + '/media/music/album/' + a.id).then(x => x.ok ? x.json() : null).catch(() => null)
  const tracks = (r?.tracks || []).map(t => ({kind: 'track', id: 'track:' + t.id, title: t.name, sub: t.artist || a.artist || '', art: t.art || a.art, url: t.url}))
  if (!tracks.length) return
  player.queue = [...tracks.slice(1), ...player.queue]
  play(tracks[0])
}

// ---------- News ----------

let starterNews = null
const newsFeeds = store.get('newsFeeds', null)     // your list, once you change it; the app's starter list until then
const newsCache = {}
async function feedsForNews() {
  if (newsFeeds) return newsFeeds
  if (window.hubDemo?.news) return hubDemo.news
  starterNews ||= (await getJson('android/core/src/main/assets/news.json').catch(() => ({feeds: []}))).feeds
  return starterNews
}
async function readNews(f) {
  const c = newsCache[f.url]
  if (c && Date.now() - c.at < 600000) return c
  try { return newsCache[f.url] = {at: Date.now(), items: parseNews(await readText(f.url), f.name, f.url)} }
  catch (e) { return newsCache[f.url] = {at: Date.now(), items: [], failed: true} }
}
function newsTab() {
  const v = h('div', {}, tabBar('#/news/find'))
  const out = h('div', {class: 'list'}, h('p', {class: 'hint'}, 'Reading the news…'))
  v.append(h('div', {class: 'chips'}), out)
  feedsForNews().then(async feeds => {
    const cats = [...new Set(feeds.map(f => f.category))]
    if (!['All', ...cats].includes(ui.news.chip)) ui.news.chip = 'All'
    v.querySelector('.chips').replaceWith(chips([{find: () => go('#/news/find')}, 'All', ...cats], ui.news.chip, c => { ui.news.chip = c; draw() }))
    const picked = feeds.filter(f => ui.news.chip === 'All' || f.category === ui.news.chip)
    const read = await Promise.all(picked.map(f => readNews(f).then(r => ({f, ...r}))))
    const items = read.flatMap(r => r.items).sort((a, b) => b.date - a.date).slice(0, 200)
    out.replaceChildren(...items.map(a => h('a', {class: 'article', href: a.link, target: '_blank', rel: 'noopener noreferrer'},
      h('div', {class: 'body'}, h('div', {class: 'src'}, a.source + (a.date ? ' · ' + ago(Math.floor(a.date / 1000)) : '')), h('div', {class: 't'}, a.title),
        a.desc && a.desc !== a.title && h('div', {class: 'd'}, a.desc)),
      a.image && art(a.image, 'thumb'))))
    const failed = read.filter(r => r.failed).map(r => r.f.name)
    if (failed.length) out.append(h('p', {class: 'hint'}, failed.join(', ') + (failed.length === 1 ? ' doesn’t' : ' don’t') + ' let browsers read ' +
      (failed.length === 1 ? 'its feed' : 'their feeds') + (server.ok ? '.' : '. Connect your Brookstream server and it reads them for you.')))
    if (!items.length && !failed.length) out.append(h('p', {class: 'hint'}, 'No articles yet.'))
  })
  return v
}
function findNews() {
  const v = h('div', {}, backBar('News sources'))
  const input = h('input', {type: 'search', class: 'find', placeholder: 'Site or feed address' + (has('fetch') ? ', or a topic' : ''), 'aria-label': 'Find news sources'})
  const out = h('div', {class: 'list'})
  const mine = h('div', {class: 'list'})
  v.append(h('div', {class: 'pad'}, input), out, h('h2', {class: 'section'}, 'Your sources'), mine)
  const save = list => { store.set('newsFeeds', list); newsFeeds?.splice(0, newsFeeds.length, ...list) }
  async function current() { return [...(newsFeeds || await feedsForNews())] }
  async function drawMine() {
    const list = await current()
    mine.replaceChildren(...list.map(f => h('div', {class: 'row'}, h('div', {class: 'body'}, h('div', {class: 't1'}, f.name), h('div', {class: 'sub'}, f.category)),
      iconButton('close', 'Remove ' + f.name, async () => {
        const next = (await current()).filter(x => x.url !== f.url)
        if (!newsFeeds) store.set('newsFeeds', next); else save(next)
        location.reload()
      }))))
  }
  async function add(f) {
    const list = await current()
    if (!list.some(x => x.url === f.url)) list.push(f)
    store.set('newsFeeds', list)
    toast('Added ' + f.name + '.')
    location.hash = '#/news'
    location.reload()
  }
  let timer
  input.oninput = () => { clearTimeout(timer); timer = setTimeout(run, 500) }
  async function run() {
    const q = input.value.trim()
    if (q.length < 3) { out.replaceChildren(); return }
    out.replaceChildren(h('p', {class: 'hint'}, 'Looking…'))
    const rows = []
    if (/\.|:\/\//.test(q) && !/\s/.test(q)) {
      const base = (/^https?:\/\//.test(q) ? q : 'https://' + q).replace(/\/+$/, '')
      for (const u of [base, base + '/feed', base + '/rss', base + '/feed.xml', base + '/rss.xml', base + '/atom.xml', base + '/index.xml']) {
        try {
          const text = await readText(u)
          const items = parseNews(text, '', u)
          const name = new DOMParser().parseFromString(text, 'application/xml').querySelector('channel>title,feed>title')?.textContent.trim() || new URL(u).hostname
          if (items.length) { rows.push({name, url: u, category: 'Added', sample: items[0].title}); break }
        } catch {}
      }
    } else if (has('fetch')) {
      try {
        const r = JSON.parse(await readText('https://cloud.feedly.com/v3/search/feeds?count=30&query=' + encodeURIComponent(q)))
        for (const x of r.results || []) if (x.feedId?.startsWith('feed/')) rows.push({name: x.title, url: x.feedId.slice(5), category: 'Added', sample: x.description || x.website || ''})
      } catch {}
      rows.push({name: 'Google News: ' + q, url: 'https://news.google.com/rss/search?q=' + encodeURIComponent(q) + '&hl=en-US&gl=US&ceid=US:en', category: 'Topics',
                 sample: 'Every outlet Google News finds for “' + q + '”.'})
    }
    if (input.value.trim() !== q) return
    out.replaceChildren(...(rows.length ? rows.map(f => h('div', {class: 'row'}, h('div', {class: 'body'}, h('div', {class: 't1'}, f.name), h('div', {class: 'sub'}, f.sample)),
      h('button', {class: 'pill', onclick: () => add(f)}, 'Add'))) : [h('p', {class: 'hint'}, server.ok ? 'No feed found there.' :
        'No feed found that a browser can read. Your Brookstream server can read the rest.')]))
  }
  drawMine()
  setTimeout(() => input.focus())
  return v
}

// ---------- Watch ----------

const SERVICE_COLORS = {netflix: ['#E50914', '#fff'], prime: ['#00A8E1', '#fff'], disney: ['#113CCF', '#fff'], hulu: ['#1CE783', '#000'],
  paramount: ['#0064FF', '#fff'], tubi: ['#7408FF', '#fff'], youtube: ['#FF0000', '#fff'], max: ['#002BE7', '#fff'], apple: ['#1C1C1E', '#fff'],
  peacock: ['#000000', '#fff'], pluto: ['#FFF200', '#000']}
function serviceUrl(key, t) {
  const q = encodeURIComponent(t.title)
  return {netflix: 'https://www.netflix.com/search?q=' + q, prime: 'https://www.amazon.com/gp/video/search?phrase=' + q,
    disney: 'https://www.disneyplus.com/search?q=' + q, hulu: 'https://www.hulu.com/search?q=' + q, paramount: 'https://www.paramountplus.com/search/?q=' + q,
    tubi: 'https://tubitv.com/search/' + q, max: 'https://play.max.com/search?q=' + q, apple: 'https://tv.apple.com/search?term=' + q,
    peacock: 'https://www.peacocktv.com/search?q=' + q, pluto: 'https://pluto.tv/search/details?query=' + q,
    youtube: 'https://www.youtube.com/results?search_query=' + encodeURIComponent(t.title + ' ' + (t.year || '') + ' full movie'),
  }[key] || 'https://www.google.com/search?q=' + encodeURIComponent('watch ' + t.title + ' ' + (t.year || ''))
}
const serviceLabel = k => server.watch?.services?.find(s => s.key === k)?.label || k
const badge = (k, big) => {
  const [bg, fg] = SERVICE_COLORS[k] || ['#2E7D32', '#fff']
  return h('span', {class: 'svc' + (big ? ' big' : ''), style: 'background:' + bg + ';color:' + fg}, serviceLabel(k))
}
const votes = n => n >= 1e6 ? (n / 1e6).toFixed(1) + 'M' : n >= 1000 ? Math.round(n / 1000) + 'K' : String(n || '')
const titleMeta = t => [t.year ? t.year + (t.kind === 'tv' && !t.ended ? '–' : '') : '', t.kind === 'tv' ? 'Show' : 'Movie',
  t.kind === 'tv' && t.seasons ? t.seasons + (t.seasons === 1 ? ' season' : ' seasons') : length((t.runtime || 0) * 60), t.rated || ''].filter(Boolean).join(' · ')
const rating = t => t.imdbRating && h('div', {class: 'rating'}, icon('star', 'gold'), h('b', {}, t.imdbRating), ' IMDb' + (t.imdbVotes ? ' · ' + votes(t.imdbVotes) : ''))
const libraryFor = t => t.imdb && server.video.find(v => v.imdb === t.imdb)
function watchTab(finding) {
  const w = server.watch
  const v = h('div', {}, finding ? backBar('Find titles') : tabBar('#/watch/find'))
  if (!w?.titles?.length) {
    v.append(empty('Your Watch list', server.ok ? 'Your server has no Watch list yet: set BROOKSTREAM_TMDB_KEY on it and it builds one from the services you pick.'
      : 'Watch lists what’s on your streaming services, with IMDb ratings. It comes from your Brookstream server.',
      !server.ok && h('button', {class: 'pill filled', onclick: openServer}, 'Connect your server'), !server.ok && h('a', {class: 'pill', href: '?demo#/watch'}, 'Try the demo')))
    return v
  }
  const st = ui.watch
  let input
  if (finding) {
    input = h('input', {type: 'search', class: 'find', placeholder: 'Titles, people, genres', 'aria-label': 'Search the Watch list', value: st.q || ''})
    v.append(h('div', {class: 'pad'}, input))
  } else {
    const list = ['All', ...(watchMine.saved.length ? ['My list'] : []), ...(server.video.length ? ['Local Media'] : []), ...(w.services || []).map(s => s.label)]
    if (!list.includes(st.chip)) st.chip = 'All'
    v.append(chips([{find: () => go('#/watch/find')}, ...list], st.chip, c => { st.chip = c; draw() }))
    const genres = [...new Set(w.titles.flatMap(t => t.genres || []))].sort()
    const genre = h('select', {class: 'chip', 'aria-label': 'Genre', onchange: e => { st.genre = e.target.value; draw() }},
      h('option', {value: ''}, 'Genre'), genres.map(g => h('option', {value: g}, g)))
    genre.value = st.genre
    v.append(chips(['Movies', 'Shows', genre, h('button', {class: 'chip', 'aria-pressed': String(!!st.awards), onclick: () => { st.awards = !st.awards; draw() }}, 'Awards')],
      st.kind === 'movie' ? 'Movies' : st.kind === 'tv' ? 'Shows' : '', c => { const k = c === 'Movies' ? 'movie' : 'tv'; st.kind = st.kind === k ? '' : k; draw() }))
  }
  const out = h('div', {})
  v.append(out)
  const service = (w.services || []).find(s => s.label === st.chip)?.key
  const fill = () => {
    const q = (input?.value || '').trim().toLowerCase()
    const rows = w.titles.filter(t => {
      if (finding) return q.length > 1 && [t.title, ...(t.genres || []), ...(t.cast || []), ...(t.by || []), String(t.year || '')].some(x => String(x).toLowerCase().includes(q))
      if (st.kind && t.kind !== st.kind) return false
      if (st.genre && !(t.genres || []).includes(st.genre)) return false
      if (st.awards && !(t.awards || []).length) return false
      if (st.chip === 'My list') return watchMine.saved.includes(t.id)
      if (st.chip === 'Local Media') return !!libraryFor(t)
      if (service) return (t.services || []).includes(service)
      return (t.services || []).length > 0
    })
    if (st.chip === 'My list') rows.sort((a, b) => watchMine.saved.indexOf(a.id) - watchMine.saved.indexOf(b.id))
    out.replaceChildren(rows.length ? paged(rows, titleRow, 30) : h('p', {class: 'hint'}, finding && q.length < 2 ? '' : 'Nothing matches.'))
  }
  if (input) { let timer; input.oninput = () => { clearTimeout(timer); st.q = input.value; timer = setTimeout(fill, 250) }; setTimeout(() => input.focus()) }
  fill()
  v.append(h('p', {class: 'hint'}, 'From TMDB (this product uses the TMDB API but is not endorsed or certified by TMDB), JustWatch and IMDb.'))
  return v
}
function titleRow(t) {
  const w = server.watch
  return h('div', {class: 'title-row', role: 'link', tabindex: 0, onclick: () => go('#/title/' + t.id)},
    art(t.poster && w.images ? w.images + 'w92' + t.poster : '', 'poster', t.title),
    h('div', {class: 'body'}, h('div', {class: 't1'}, t.title, watchMine.saved.includes(t.id) && icon('saved', 'tiny')),
      h('div', {class: 'sub'}, titleMeta(t)), h('div', {class: 'sub'}, (t.genres || []).join(', ')), rating(t),
      h('div', {class: 'svcs'}, (t.services || []).map(k => badge(k)), libraryFor(t) && h('span', {class: 'svc', style: 'background:#2E7D32;color:#fff'}, 'Your library'))))
}
function titleScreen(id) {
  const w = server.watch
  const t = w?.titles?.find(x => String(x.id) === id)
  if (!t) return h('div', {}, backBar('Title'), empty(server.ok || window.hubDemo ? 'Loading…' : 'Not found', ''))
  const v = h('div', {}, backBar(t.title))
  const img = t.backdrop && w.images ? w.images + 'w780' + t.backdrop : t.poster && w.images ? w.images + 'w342' + t.poster : ''
  v.append(h('div', {class: 'banner', style: img ? '--img:url("' + img.replace(/"/g, '%22') + '")' : ''},
    img && h('img', {src: img, alt: '', referrerpolicy: 'no-referrer'})))
  v.append(h('div', {class: 'pad'}, h('h2', {class: 'ep-title'}, t.title), h('div', {class: 'sub'}, titleMeta(t)), h('div', {class: 'sub'}, (t.genres || []).join(', ')), rating(t)))
  const acts = h('div', {class: 'actions col'})
  for (const k of t.services || []) {
    const [bg, fg] = SERVICE_COLORS[k] || ['#2E7D32', '#fff']
    acts.append(h('a', {class: 'pill wide', style: 'background:' + bg + ';color:' + fg + ';border-color:' + bg, href: serviceUrl(k, t), target: '_blank', rel: 'noopener noreferrer'},
      icon('play'), 'Watch on ' + serviceLabel(k)))
  }
  const own = libraryFor(t)
  if (own) acts.append(h('button', {class: 'pill wide filled', onclick: () => playVideo(own)}, icon('play'), 'Play from your library'))
  v.append(acts)
  const saved = watchMine.saved.includes(t.id), seen = watchMine.seen.includes(t.id)
  const flip = (key, on) => { watchMine[key] = on ? watchMine[key].filter(x => x !== t.id) : [t.id, ...watchMine[key]]; store.set('watchMine', watchMine); draw() }
  v.append(h('div', {class: 'actions'}, h('button', {class: 'pill', onclick: () => flip('saved', saved)}, icon(saved ? 'saved' : 'save'), saved ? 'Saved' : 'Save'),
    h('button', {class: 'pill', onclick: () => flip('seen', seen)}, icon(seen ? 'done' : 'check'), seen ? 'Seen' : 'Mark seen'),
    t.trailer && h('a', {class: 'pill', href: 'https://www.youtube.com/watch?v=' + encodeURIComponent(t.trailer), target: '_blank', rel: 'noopener noreferrer'}, icon('trailer'), 'Trailer')))
  if (!(t.services || []).length && (t.elsewhere || []).length) v.append(h('p', {class: 'note'}, 'Not on your services. On ' + t.elsewhere.join(', ') + '.'))
  if (t.overview) v.append(h('p', {class: 'desc'}, t.overview))
  if ((t.awards || []).length) v.append(h('h3', {class: 'label'}, 'Awards'), h('ul', {class: 'plain'}, t.awards.map(a => h('li', {}, a))))
  if ((t.cast || []).length) v.append(h('h3', {class: 'label'}, 'Cast'), h('p', {class: 'desc'}, t.cast.join(', ')))
  if ((t.by || []).length) v.append(h('h3', {class: 'label'}, t.kind === 'tv' ? 'Created by' : 'Directed by'), h('p', {class: 'desc'}, t.by.join(', ')))
  if (t.imdb) v.append(h('p', {class: 'hint'}, h('a', {href: 'https://www.imdb.com/title/' + t.imdb + '/', target: '_blank', rel: 'noopener noreferrer'}, 'On IMDb')))
  return v
}
async function playVideo(item) {
  if (item.type === 'movie') return play({kind: 'video', id: 'video:' + item.id, title: item.name, sub: item.year ? String(item.year) : '', art: item.art, url: item.url})
  const r = await fetch(server.base + '/media/video/library/' + item.id).then(x => x.ok ? x.json() : null).catch(() => null)
  const eps = (r?.episodes || []).map(e => ({kind: 'video', id: 'video:' + item.id + ':' + e.season + ':' + e.episode,
    title: 'S' + e.season + 'E' + e.episode + (e.name ? ' · ' + e.name : ''), sub: item.name, art: item.art, url: e.url}))
  if (!eps.length) return
  player.queue = [...eps.slice(1), ...player.queue]
  play(eps[0])
}

// ---------- the player ----------

const media = $('#media')
const player = {entry: null, queue: [], ranges: [], lines: [], marks: [], undoTo: null, sleepAt: 0, sleepEnd: false, chapters: []}
const SPEEDS = [0.8, 1, 1.1, 1.25, 1.5, 1.75, 2]
media.playbackRate = store.get('speed', 1)

const epEntry = e => ({kind: 'ep', id: e.id, showId: e.show.id, title: e.title, sub: e.show.title, art: e.art || e.show.art, url: e.url, ad: e.ad, chapters: e.chapters, secs: e.secs})
function playEpisode(e) {
  const p = progress[e.id]
  let at = 0
  if (p && !p[2] && p[0] > 5) {
    // The place is in whichever file it was heard in: map it to this one.
    const cuts = e.ad?.cuts || []
    at = e.ad ? (p[5] ? p[0] : toClean(cuts, p[0])) : (p[5] && server.adfree[e.id] ? toOrig(server.adfree[e.id].cuts || [], p[0]) : p[0])
  }
  play({...epEntry(e), at})
}
function playBook(b, part, at) {
  play(bookEntry(b, part, at))
}
const bookEntry = (b, part, at = 0) => ({kind: 'book', id: b.id + ':' + part, bookId: b.id, part, title: b.parts[part].title, sub: b.title, art: b.art, url: b.parts[part].url, at})
function playStation(s) {
  radio.recent = [s, ...radio.recent.filter(x => x.id !== s.id)].slice(0, 30)
  store.set('radio', radio)
  play({kind: 'live', id: s.id, title: s.name, sub: s.tags || s.format, art: s.logo, url: s.url})
}
function play(entry, autoplay = true) {
  remember()
  player.entry = entry
  player.ranges = []
  player.lines = []
  player.marks = []
  player.chapters = []
  player.undoTo = null
  $('#side').value = ''
  media.src = entry.url
  if (entry.kind !== 'file') store.set('now', {...entry, at: entry.at || 0})
  if (autoplay) media.play().catch(() => toast('Press play to start.'))
  drawPlayer()
  draw()
  if (navigator.mediaSession) navigator.mediaSession.metadata = new MediaMetadata({title: entry.title, artist: entry.sub || '', artwork: entry.art ? [{src: entry.art}] : []})
}
function toggle() { if (!player.entry) return; media.paused ? media.play().catch(() => {}) : media.pause() }
function queueAdd(entry, first) {
  player.queue = player.queue.filter(x => x.id !== entry.id)
  first ? player.queue.unshift(entry) : player.queue.push(entry)
  if (!player.entry) play(player.queue.shift())
  drawPlayer()
}
function next() {
  const e = player.entry
  if (e?.kind === 'book') {
    const b = findBook(e.bookId)
    if (b && e.part + 1 < b.parts.length) return play(bookEntry(b, e.part + 1))
  }
  if (player.queue.length) play(player.queue.shift())
}
// Where you are, saved: episodes in the server's progress shape, books as a place in the book.
function remember(final) {
  const e = player.entry
  if (!e || !Number.isFinite(media.duration) || media.readyState === 0) return
  const t = Math.floor(media.currentTime), d = Math.floor(media.duration), done = media.ended || d - t < 15 ? 1 : 0
  if (e.kind === 'ep') {
    progress[e.id] = [done ? 0 : t, d, done, now(), e.showId, e.ad ? 1 : 0]
    savedProgress()
    sendProgress(final)
  } else if (e.kind === 'book') {
    const b = findBook(e.bookId)
    const last = b && e.part === b.parts.length - 1
    bookPlaces[e.bookId] = {part: done && !last ? e.part + 1 : e.part, t: done ? 0 : t, at: now(), done: !!(done && last)}
    store.set('bookPlaces', bookPlaces)
  }
  if (e.kind !== 'file' && e.kind !== 'live') store.set('now', {...e, at: done ? 0 : t})
}

// The skips: an ad-free copy's offered skips, a skip file, or a transcript's suggestions (detector.js).
function inRange() { return action(player.ranges, media.currentTime, $('#auto').checked) }
function skipTo(to) {
  player.undoTo = media.currentTime
  needle()
  media.currentTime = to
  drawSkip()
}
function drawSkip() {
  const step = inRange()
  const r = step && player.ranges.find(x => media.currentTime >= x.start && media.currentTime < x.end)
  $('#skip').hidden = !step
  if (r) $('#skip').textContent = 'Skip ' + (r.kind || 'break') + ' · ' + clock(r.end - media.currentTime)
  $('#undo').hidden = player.undoTo == null
}
// A needle lifting and dropping, so a skip isn't a jarring cut (the app plays the same).
let audio
function needle() {
  if (store.get('needle', true) === false) return
  try {
    audio ||= new AudioContext()
    const rate = audio.sampleRate, buf = audio.createBuffer(1, Math.floor(rate * 0.42), rate), d = buf.getChannelData(0)
    for (let i = 0; i < d.length; i++) {
      const x = i / rate
      const lift = x < 0.08 ? Math.exp(-x * 45) : 0, drop = x > 0.26 ? Math.exp(-(x - 0.26) * 30) : 0
      const crackle = Math.random() < 0.004 ? Math.random() * 2 - 1 : 0
      d[i] = (Math.random() * 2 - 1) * 0.18 * (lift + drop) + Math.sin(2 * Math.PI * 55 * x) * 0.5 * drop + crackle * 0.25
    }
    const src = audio.createBufferSource(), lp = audio.createBiquadFilter(), gain = audio.createGain()
    src.buffer = buf
    lp.type = 'lowpass'
    lp.frequency.value = 1800
    gain.gain.value = 0.3 * media.volume
    src.connect(lp).connect(gain).connect(audio.destination)
    src.start()
  } catch {}
}
let lastTime = 0
media.addEventListener('timeupdate', () => {
  const t = media.currentTime
  // In an ad-free copy, the needle where a break was cut out.
  if (!media.seeking && t > lastTime && t - lastTime < 1.5 && player.marks.some(m => m > lastTime && m <= t)) needle()
  lastTime = t
  const step = inRange()
  if (step?.automatic && !media.paused && !media.seeking) skipTo(step.to)
  drawSkip()
  drawTime()
  if (!media.paused) { if (Math.floor(t) % 10 === 0) remember(false) }
  if (player.sleepAt && Date.now() >= player.sleepAt) { media.pause(); player.sleepAt = 0; drawPlayer() }
})
media.addEventListener('loadedmetadata', async () => {
  const e = player.entry
  if (!e) return
  if (e.at > 0 && e.at < media.duration - 2) media.currentTime = e.at
  $('#stage').classList.toggle('video', media.videoWidth > 0)
  $('#side-box').hidden = e.kind !== 'file'
  if (e.ad) {
    try { player.ranges = readRanges({maybe: e.ad.maybe || [], skip: e.ad.skip || []}, media.duration).map(r => ({...r, kind: (e.ad.maybe || []).find(m => m[0] === r.start)?.[2]})) } catch { player.ranges = [] }
    // Ranges here are in the copy's time when it says so; the cut points become needle marks.
    player.marks = (e.ad.cuts || []).map(([s]) => toClean(e.ad.cuts, s)).filter(m => m > 1 && m < media.duration - 1)
    if (e.ad.x) {
      const x = await fetch(serverFile('/files/podcasts/adfree/' + e.id + '.extras.json?v=' + e.ad.at)).then(r => r.ok ? r.json() : null).catch(() => null)
      if (player.entry === e && x?.transcript?.lines) player.lines = x.transcript.lines.map(l => [l.t, l.x])
    }
  }
  if (e.chapters) loadChapters(e)
  if (player.entry === e) drawPlayer()
})
async function loadChapters(e) {
  try {
    const c = JSON.parse(await readText(e.chapters))
    if (player.entry !== e) return
    player.chapters = (c.chapters || []).filter(x => Number.isFinite(x.startTime) && x.title && x.toc !== false)
      .map(x => [e.ad ? toClean(e.ad.cuts || [], x.startTime) : x.startTime, x.title])
    drawPlayer()
  } catch {}
}
media.addEventListener('play', () => { drawPlay(); if (audio?.state === 'suspended') audio.resume() })
media.addEventListener('pause', () => { drawPlay(); remember(true) })
media.addEventListener('ended', () => {
  remember(true)
  if (player.sleepEnd) { player.sleepEnd = false; drawPlayer(); return }
  next()
})
media.addEventListener('error', () => { if (player.entry) toast('This can’t play here' + (player.entry.kind === 'live' ? ': the station may be off the air.' : '.')) })
addEventListener('pagehide', () => remember(true))

// Times between the original and the ad-free copy (cuts are in the original's time).
function toClean(cuts, t) {
  let gone = 0
  for (const [s, e] of cuts) { if (t >= e) gone += e - s; else if (t > s) return s - gone }
  return t - gone
}
function toOrig(cuts, t) {
  for (const [s, e] of cuts) { if (t >= s) t += e - s; else break }
  return t
}

function drawPlay() {
  const playing = !media.paused
  for (const b of document.querySelectorAll('.playpause')) { b.replaceChildren(icon(playing ? 'pause' : 'play')); b.setAttribute('aria-label', playing ? 'Pause' : 'Play') }
}
function drawTime() {
  const live = player.entry?.kind === 'live', d = media.duration
  $('#seek').hidden = $('#times').hidden = live || !Number.isFinite(d)
  $('#live').hidden = !live
  if (Number.isFinite(d) && !seeking) { $('#seek').max = d; $('#seek').value = media.currentTime }
  $('#t-now').textContent = clock(media.currentTime)
  $('#t-left').textContent = Number.isFinite(d) ? '-' + clock((d - media.currentTime) / media.playbackRate) : ''
  $('#mini-bar').style.width = Number.isFinite(d) && d ? (media.currentTime / d * 100) + '%' : '0'
  if (player.lines.length) {
    const i = player.lines.findLastIndex(l => l[0] <= media.currentTime)
    const rows = $('#lines').children
    for (const r of document.querySelectorAll('#lines .on')) r.classList.remove('on')
    if (rows[i]) {
      rows[i].classList.add('on')
      if (Date.now() - linesTouched > 6000 && !$('#find').value) { const box = $('#lines'); box.scrollTo({top: rows[i].offsetTop - box.clientHeight / 3, behavior: 'smooth'}) }
    }
  }
}
let seeking = false, linesTouched = 0
function drawPlayer() {
  const e = player.entry
  $('#mini').hidden = !e
  document.body.classList.toggle('has-mini', !!e)
  if (!e) return
  for (const id of ['#mini-art', '#big-art']) $(id).replaceChildren(art(e.art, '', e.sub || e.title))
  $('#mini-t').textContent = $('#big-t').textContent = e.title
  $('#mini-s').textContent = $('#big-s').textContent = e.sub || ''
  $('#big-s').onclick = () => { closePlayer(); if (e.kind === 'ep') go('#/show/' + e.showId); else if (e.kind === 'book') go('#/book/' + encodeURIComponent(e.bookId)) }
  const cut = (e.ad?.cuts || []).reduce((n, [s, t]) => n + t - s, 0)
  $('#adnote').hidden = !e.ad
  if (e.ad) $('#adnote').textContent = 'No ads · ' + (e.ad.cuts || []).length + ((e.ad.cuts || []).length === 1 ? ' break' : ' breaks') + ' removed (' + length(cut) + ')'
  $('#speed').textContent = media.playbackRate + '×'
  $('#sleep').classList.toggle('on', !!(player.sleepAt || player.sleepEnd))
  $('#sleep').title = player.sleepEnd ? 'Sleep at the end of this' : player.sleepAt ? 'Sleep in ' + Math.ceil((player.sleepAt - Date.now()) / 60000) + ' min' : 'Sleep timer'
  // Up next, chapters, transcript.
  const q = $('#queue')
  q.replaceChildren(...player.queue.map((x, i) => h('div', {class: 'row'}, art(x.art, 'row-art small', ''),
    h('div', {class: 'body', role: 'button', tabindex: 0, onclick: () => { player.queue.splice(i, 1); play(x) }}, h('div', {class: 't1'}, x.title), h('div', {class: 'sub'}, x.sub)),
    iconButton('close', 'Remove ' + x.title, () => { player.queue.splice(i, 1); drawPlayer() }))))
  $('#upnext').hidden = !player.queue.length
  const book = e.kind === 'book' && findBook(e.bookId)
  $('#nexttrack').hidden = !player.queue.length && !(book && e.part + 1 < book.parts.length)
  $('#chapters-box').hidden = !player.chapters.length
  $('#chapters').replaceChildren(...player.chapters.map(([t, title]) => h('button', {class: 'line', onclick: () => { media.currentTime = t }}, h('span', {class: 'at'}, clock(t)), title)))
  $('#transcript').hidden = !player.lines.length
  drawLines()
  drawPlay()
  drawTime()
  drawSkip()
}
function drawLines() {
  const q = $('#find').value.trim().toLowerCase()
  const rows = q ? player.lines.filter(l => l[1].toLowerCase().includes(q)) : player.lines
  $('#lines').replaceChildren(...rows.slice(0, 2000).map(([t, text]) => h('button', {class: 'line', onclick: () => { $('#auto').checked = false; media.currentTime = t }},
    h('span', {class: 'at'}, clock(t)), text)))
}
function openPlayer() {
  if (!player.entry || !$('#sheet').hidden) return
  $('#sheet').hidden = false
  document.body.classList.add('sheet-open')
  history.pushState({sheet: 1}, '')
  drawPlayer()
}
function closePlayer() {
  if ($('#sheet').hidden) return
  $('#sheet').hidden = true
  document.body.classList.remove('sheet-open')
  if (history.state?.sheet) history.back()
}
addEventListener('popstate', () => { if (!$('#sheet').hidden && !history.state?.sheet) { $('#sheet').hidden = true; document.body.classList.remove('sheet-open') } })

// ---------- menu, files, server ----------

function openMenu() {
  const d = $('#menu')
  d.replaceChildren(h('div', {class: 'menu'},
    h('button', {onclick: () => { d.close(); $('#file').click() }}, 'Open a file on this device…'),
    h('button', {onclick: () => { d.close(); openLink() }}, 'Play a link…'),
    h('button', {onclick: () => { d.close(); $('#xml').click() }}, 'Import a podcast feed file…'),
    h('button', {onclick: () => { d.close(); openServer() }}, server.ok ? 'Your server · connected' : 'Connect your server…'),
    h('button', {onclick: () => { store.set('needle', store.get('needle', true) === false); d.close(); toast(store.get('needle', true) ? 'Needle sound on skips is on.' : 'Needle sound on skips is off.') }},
      'Needle sound on skips: ' + (store.get('needle', true) === false ? 'off' : 'on')),
    h('a', {href: 'https://github.com/brooksr/brookstream', target: '_blank', rel: 'noopener'}, 'About Brookstream'),
    h('button', {class: 'muted', onclick: () => d.close()}, 'Close')))
  d.showModal()
}
function openLink() {
  const d = $('#menu')
  const input = h('input', {type: 'url', class: 'find', required: true, placeholder: 'Audio, radio or video address', 'aria-label': 'Media address'})
  d.replaceChildren(h('form', {class: 'menu pad', method: 'dialog', onsubmit: ev => {
    ev.preventDefault()
    const url = webLink(input.value)
    if (!url) return toast('Use an http or https address.')
    d.close()
    play({kind: 'file', id: 'link:' + url, title: new URL(url).pathname.split('/').pop() || url, sub: new URL(url).hostname, art: '', url})
  }}, h('h2', {}, 'Play a link'), input, h('div', {class: 'actions'}, h('button', {class: 'pill filled'}, 'Play'), h('button', {type: 'button', class: 'pill', onclick: () => d.close()}, 'Cancel'))))
  d.showModal()
  input.focus()
}
function openServer() {
  const d = $('#menu')
  const remote = /^https?:$/.test(location.protocol) && server.base && server.base !== location.origin
  const addr = h('input', {type: 'url', class: 'find', placeholder: 'https://your-server:8790', 'aria-label': 'Server address', value: store.get('server', '') || (remote ? server.base : '')})
  const token = h('input', {type: 'password', class: 'find', placeholder: 'Token (BROOKSTREAM_TOKEN)', 'aria-label': 'Server token', autocomplete: 'current-password', value: server.token})
  d.replaceChildren(h('form', {class: 'menu pad', onsubmit: async ev => {
    ev.preventDefault()
    if (addr.value.trim()) store.set('server', addr.value.trim().replace(/\/+$/, '')); else localStorage.removeItem('brookstream.server')
    server.token = token.value.trim()
    localStorage.setItem('brookstream.token', server.token)
    d.close()
    await connect()
    toast(server.ok ? 'Connected to your server.' : server.tokenNeeded ? 'The server refused that token.' : 'No Brookstream server answered there.')
  }}, h('h2', {}, 'Your Brookstream server'),
    h('p', {class: 'sub'}, server.ok ? 'Connected' + (server.base !== location.origin ? ' to ' + server.base : '') + '. Its shows, ad-free copies, library and Watch list are here, and your place is kept in step with the phone.'
      : 'Your server adds its shows with ads removed, your library, the Watch list, and keeps your place in step with the phone. Opened from the server itself, this page connects on its own; from elsewhere, give its address (https, since this page is).'),
    addr, token, h('div', {class: 'actions'}, h('button', {class: 'pill filled'}, 'Connect'), h('button', {type: 'button', class: 'pill', onclick: () => d.close()}, 'Close'))))
  d.showModal()
}
$('#file').onchange = ev => {
  const files = [...ev.target.files]
  const entries = files.map(f => ({kind: 'file', id: 'file:' + f.name + ':' + f.size, title: f.name, sub: 'On this device', art: '', url: URL.createObjectURL(f)}))
  if (entries.length) { player.queue = [...entries.slice(1), ...player.queue]; play(entries[0]); openPlayer() }
  ev.target.value = ''
}
$('#xml').onchange = async ev => {
  const file = ev.target.files[0]
  ev.target.value = ''
  if (!file) return
  try {
    if (file.size > 5000000) throw Error('Choose a feed under 5 MB.')
    const text = await file.text()
    const feed = new DOMParser().parseFromString(text, 'application/xml').querySelector('channel>link[href][rel="self"],feed>link[rel="self"]')?.getAttribute('href') || 'file:' + file.name
    const p = parsePodcast(text, feed.startsWith('file:') ? undefined : feed)
    subs = [{...p, eps: keepEps(p.eps), feed, id: feedShowId(feed), category: 'Other', fetched: now() + 86400 * 365}, ...subs.filter(s => s.feed !== feed)]
    store.set('subs', subs)
    toast('Imported ' + p.title + '.')
    go('#/shows')
    draw()
  } catch (e) { toast(e.message) }
}
// A skip file ({skip, maybe}) or a timed transcript ({lines: [[t, text]]}) for a file played from this device.
$('#side').onchange = async () => {
  const file = $('#side').files[0]
  if (!file || !Number.isFinite(media.duration)) return
  try {
    const data = JSON.parse(await file.text())
    player.ranges = readRanges(Array.isArray(data?.lines) ? {maybe: suggest(data.lines, media.duration)} : data, media.duration)
    player.lines = Array.isArray(data.lines) ? data.lines : []
    toast(player.ranges.length + (player.lines.length ? ' suggested skips (yours to take).' : ' skips loaded.'))
    drawPlayer()
  } catch (e) { toast(e.message) }
}

// ---------- wiring ----------

$('#tabs').replaceChildren(...TABS.map(([k, label]) => h('button', {'data-tab': k, onclick: () => {
  if (route().tab === k && route().name === k) { scrollTo({top: 0, behavior: 'smooth'}); return }
  go('#/' + k)
}}, h('span', {class: 'pillicon'}, icon(k)), label)))
$('#mini').onclick = ev => { if (!ev.target.closest('.playpause')) openPlayer() }
for (const b of document.querySelectorAll('.playpause')) b.onclick = ev => { ev.stopPropagation(); toggle() }
$('#collapse').onclick = closePlayer
$('#back10').onclick = () => { media.currentTime = Math.max(0, media.currentTime - 10) }
$('#fwd30').onclick = () => { media.currentTime = Math.min(media.duration || Infinity, media.currentTime + 30) }
$('#nexttrack').onclick = next
$('#speed').onclick = () => {
  const i = SPEEDS.indexOf(media.playbackRate)
  media.playbackRate = SPEEDS[(i + 1) % SPEEDS.length] || 1
  store.set('speed', media.playbackRate)
  drawPlayer()
}
$('#sleep').onclick = () => {
  // Off -> 15 -> 30 -> 60 min -> end of this -> off.
  const steps = [15, 30, 60]
  const left = player.sleepAt ? Math.round((player.sleepAt - Date.now()) / 60000) : 0
  if (player.sleepEnd) { player.sleepEnd = false; player.sleepAt = 0 }
  else if (!player.sleepAt) player.sleepAt = Date.now() + 15 * 60000
  else {
    const nextStep = steps.find(s => s > left + 1)
    if (nextStep) player.sleepAt = Date.now() + nextStep * 60000; else { player.sleepAt = 0; player.sleepEnd = true }
  }
  toast(player.sleepEnd ? 'Sleeps at the end of this.' : player.sleepAt ? 'Sleeps in ' + Math.round((player.sleepAt - Date.now()) / 60000) + ' min.' : 'Sleep timer off.')
  drawPlayer()
}
$('#seek').oninput = () => { seeking = true; $('#t-now').textContent = clock($('#seek').value) }
$('#seek').onchange = () => { media.currentTime = Number($('#seek').value); seeking = false }
$('#skip').onclick = () => { const s = action(player.ranges, media.currentTime, false); if (s) skipTo(s.to) }
$('#undo').onclick = () => { media.currentTime = player.undoTo; player.undoTo = null; drawSkip() }
$('#find').oninput = drawLines
$('#lines').addEventListener('wheel', () => { linesTouched = Date.now() }, {passive: true})
$('#lines').addEventListener('touchmove', () => { linesTouched = Date.now() }, {passive: true})
if (navigator.mediaSession) {
  const ms = navigator.mediaSession
  ms.setActionHandler('play', () => media.play())
  ms.setActionHandler('pause', () => media.pause())
  ms.setActionHandler('seekbackward', () => { media.currentTime -= 10 })
  ms.setActionHandler('seekforward', () => { media.currentTime += 30 })
  ms.setActionHandler('nexttrack', () => next())
}
addEventListener('keydown', e => {
  if (e.target.closest('input,select,textarea,button,[role=button],[role=link]') || e.metaKey || e.ctrlKey) return
  if (e.key === ' ' && player.entry) { e.preventDefault(); toggle() }
  if (e.key === 'ArrowLeft' && player.entry) media.currentTime -= 10
  if (e.key === 'ArrowRight' && player.entry) media.currentTime += 30
})
addEventListener('hashchange', draw)

// What was playing last time, ready to resume (not started on its own).
{
  const last = store.get('now', null)
  if (last?.url && last.kind !== 'file' && last.kind !== 'live') play(last, false)
}
draw()
connect().then(() => refreshSubs())
if (!subs.length || !server.ok) refreshSubs()
