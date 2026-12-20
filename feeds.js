// Feeds for the browser player: podcast RSS/Atom into the server's episode shape, news feeds into articles, and
// the server's ids (the first 12 hex digits of SHA-1 of an episode's guid or URL), so a place in an episode is the
// same on the phone, the server and here.

function sha1hex(text) {
  const bytes = new TextEncoder().encode(text)
  const words = new Uint32Array(((bytes.length + 8 >> 6) + 1) * 16)
  for (let i = 0; i < bytes.length; i++) words[i >> 2] |= bytes[i] << (24 - (i % 4) * 8)
  words[bytes.length >> 2] |= 0x80 << (24 - (bytes.length % 4) * 8)
  words[words.length - 1] = bytes.length * 8
  let [a, b, c, d, e] = [0x67452301, 0xefcdab89, 0x98badcfe, 0x10325476, 0xc3d2e1f0]
  const w = new Uint32Array(80), rol = (x, n) => (x << n) | (x >>> (32 - n))
  for (let i = 0; i < words.length; i += 16) {
    for (let t = 0; t < 80; t++) w[t] = t < 16 ? words[i + t] : rol(w[t - 3] ^ w[t - 8] ^ w[t - 14] ^ w[t - 16], 1)
    let [A, B, C, D, E] = [a, b, c, d, e]
    for (let t = 0; t < 80; t++) {
      const f = t < 20 ? (B & C) | (~B & D) : t < 40 ? B ^ C ^ D : t < 60 ? (B & C) | (B & D) | (C & D) : B ^ C ^ D
      const k = t < 20 ? 0x5a827999 : t < 40 ? 0x6ed9eba1 : t < 60 ? 0x8f1bbcdc : 0xca62c1d6
      const tmp = (rol(A, 5) + f + E + k + w[t]) >>> 0
      E = D; D = C; C = rol(B, 30) >>> 0; B = A; A = tmp
    }
    a = (a + A) >>> 0; b = (b + B) >>> 0; c = (c + C) >>> 0; d = (d + D) >>> 0; e = (e + E) >>> 0
  }
  return [a, b, c, d, e].map(x => x.toString(16).padStart(8, '0')).join('')
}
const episodeId = key => sha1hex(key).slice(0, 12)
const feedShowId = feed => 'f' + episodeId(feed.trim())

function webLink(value, base) {
  if (!value) return null
  try {
    const url = new URL(value, base || undefined)
    if (['http:', 'https:'].includes(url.protocol) && !url.username && !url.password) return url.href
  } catch {}
  return null
}

// HTML to plain text, whitespace collapsed; [limit] characters at most, cut at a word.
function plainText(html, limit) {
  if (!html) return ''
  const doc = new DOMParser().parseFromString('<body>' + String(html).replace(/<(br|p|\/p|li|div)[^>]*>/gi, ' $&'), 'text/html')
  let s = (doc.body.textContent || '').replace(/\s+/g, ' ').trim()
  if (limit && s.length > limit) s = s.slice(0, limit).replace(/\s+\S*$/, '') + '…'
  return s
}

function xmlDoc(text) {
  if (text.length > 40000000 || /<!DOCTYPE/i.test(text.slice(0, 500))) throw Error('Unsupported feed size or document type.')
  const doc = new DOMParser().parseFromString(text, 'application/xml')
  const root = doc.querySelector('channel,feed')
  if (!root || doc.querySelector('parsererror')) throw Error('Not an RSS or Atom feed.')
  return root
}
const kids = (el, ...names) => Array.from(el?.children || []).filter(c => names.includes(c.localName))
const kid = (el, ...names) => kids(el, ...names)[0]
const kidText = (el, ...names) => (kid(el, ...names)?.textContent || '').trim()

function seconds(value) {
  if (!value) return 0
  if (/^\d+(\.\d+)?$/.test(value.trim())) return Math.round(Number(value))
  return value.trim().split(':').reduce((sum, part) => sum * 60 + (Number(part) || 0), 0)
}

// A podcast feed -> {id, title, author, art, desc, feed, eps: [{id, t, d, s, u, x}]}, newest first.
function parsePodcast(text, feed) {
  const root = xmlDoc(text)
  const image = kid(root, 'image')
  const art = kid(root, 'image')?.getAttribute('href') || kidText(image, 'url') || ''
  const eps = [], seen = new Set()
  for (const row of kids(root, 'item', 'entry')) {
    const enc = row.querySelector('enclosure[url],link[rel="enclosure"][href]')
    const url = enc && webLink(enc.getAttribute('url') || enc.getAttribute('href'), feed)
    if (!url || seen.has(url) || /^video\//.test(enc.getAttribute('type') || '')) continue
    seen.add(url)
    const guid = kidText(row, 'guid', 'id')
    eps.push({
      id: episodeId(guid || url), t: kidText(row, 'title') || 'Untitled episode', u: url,
      d: Math.floor((Date.parse(kidText(row, 'pubDate', 'published', 'updated')) || 0) / 1000),
      s: seconds(kidText(row, 'duration')),
      x: plainText(kidText(row, 'description', 'summary', 'encoded', 'content'), 4000),
      art: kid(row, 'image')?.getAttribute('href') || '',
    })
    if (eps.length === 300) break
  }
  if (!eps.length) throw Error('No playable episodes in that feed.')
  eps.sort((a, b) => b.d - a.d)
  return {id: feedShowId(feed), title: kidText(root, 'title') || 'Untitled show', author: kidText(root, 'author') ||
          kidText(root, 'managingEditor'), art: webLink(art, feed) || '', desc: plainText(kidText(root, 'description', 'subtitle'), 600),
          feed, eps}
}

// A news feed -> [{title, link, date (ms), desc, image, source}], newest first.
function parseNews(text, source, feed) {
  const root = xmlDoc(text)
  const out = []
  // RSS 1.0 (RDF) keeps its items beside the channel, not in it.
  const rows = kids(root, 'item', 'entry').length ? kids(root, 'item', 'entry') : kids(root.parentElement, 'item')
  for (const row of rows) {
    const linkEl = kids(row, 'link').find(l => !l.getAttribute('rel') || l.getAttribute('rel') === 'alternate')
    const link = webLink(linkEl?.getAttribute('href') || linkEl?.textContent.trim(), feed)
    if (!link) continue
    const html = kidText(row, 'description', 'summary', 'encoded', 'content')
    const media = row.querySelector('thumbnail[url],content[url][medium="image"],enclosure[type^="image"]')
    const inline = /<img[^>]+src="([^"]+)"/i.exec(html)
    out.push({title: plainText(kidText(row, 'title'), 300) || 'Untitled', link, source,
              date: Date.parse(kidText(row, 'pubDate', 'published', 'updated', 'date')) || 0,
              desc: plainText(html, 300), image: webLink(media?.getAttribute('url') || inline?.[1], feed) || ''})
    if (out.length === 40) break
  }
  return out.sort((a, b) => b.date - a.date)
}

if (typeof module !== 'undefined') module.exports = {sha1hex, episodeId, feedShowId, seconds}
