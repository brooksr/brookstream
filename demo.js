// The demo (index.html?demo): answers the server's API from the static files in demo/server/ (made by
// demo/make.py), so the player can be tried with no server, for example on GitHub Pages. Records (your place in
// an episode) stay in this browser. Without ?demo this does nothing.
(() => {
  if (!/[?&]demo(=|&|$)/.test(location.search)) return
  const root = new URL('demo/server/', location.href).href
  const absolute = v => typeof v === 'string' && v.startsWith('demo/server/') ? new URL(v, location.href).href : v
  const fix = o => Array.isArray(o) ? o.map(fix)
    : o && typeof o === 'object' ? Object.fromEntries(Object.entries(o).map(([k, v]) => [k, fix(v)])) : absolute(o)
  const json = (data, status = 200) => new Response(JSON.stringify(data), {status, headers: {'Content-Type': 'application/json'}})
  const real = window.fetch.bind(window)
  const fixed = url => real(url).then(r => r.ok ? r.json().then(d => json(fix(d))) : r)
  const media = {'books.json': 'books.json', 'music/albums': 'albums.json', 'video/library': 'video-library.json'}
  const records = key => 'brookstream.demo.' + key

  window.hubDemo = {url: path => root + path.replace(/^\//, '').replace(/[?#].*$/, '')}
  window.fetch = async (input, init = {}) => {
    const url = new URL(typeof input === 'string' ? input : input.url, location.href)
    if (url.origin !== location.origin) return real(input, init)
    const path = url.pathname
    if (path === '/api/ping')
      return json({name: 'brookstream', version: 'demo', features: ['records', 'podcasts', 'adfree', 'media', 'watch']})
    if (path.startsWith('/api/records/')) {
      const key = path.slice('/api/records/'.length)
      if ((init.method || 'GET') === 'PUT') {
        const body = JSON.parse(init.body || '{}'), at = Math.floor(Date.now() / 1000)
        localStorage.setItem(records(key), JSON.stringify({key, at, data: body.data, summary: body.summary || ''}))
        return json({at})
      }
      const saved = localStorage.getItem(records(key))
      return saved ? json(JSON.parse(saved)) : json({error: 'no record'}, 404)
    }
    if (path.startsWith('/api/')) return json({error: 'not in the demo'}, 404)
    if (path.startsWith('/files/')) {
      const rest = path.slice('/files/'.length)
      return rest.endsWith('.json') ? fixed(root + 'files/' + rest) : real(root + 'files/' + rest, init)
    }
    if (path.startsWith('/media/')) {
      const rest = decodeURIComponent(path.slice('/media/'.length))
      const name = media[rest] || (rest.startsWith('video/library/') ? 'video-' + rest.slice(14) + '.json' : null)
      return name ? fixed(root + 'media/' + name) : json({error: 'not found'}, 404)
    }
    return real(input, init)
  }

  addEventListener('DOMContentLoaded', () => {
    const note = document.createElement('p')
    note.id = 'demoNote'
    note.style.cssText = 'background:#1b3737;border-radius:8px;padding:.8rem 1rem'
    note.innerHTML = '<strong>Demo.</strong> The shows, movies and titles from "your server" here are made up and served from ' +
      'static files (the host\u2019s voice is the author\u2019s, cloned; the ad\u2019s is synthetic). Play <em>Fog Season</em> (under Latest episodes) to hear an ad-free copy: an inserted ad ' +
      'and a sponsor read are gone, a promo is offered as a skip, and the transcript follows along. Then try Watch, ' +
      'Movies and Shows under "Your server". <a style="color:#a7ecd6" href="https://github.com/brooksr/brookstream#get-started">Run your own</a>.'
    document.querySelector('h1').after(note)
  })
})()
