function webLink(value, base) {
  if (!value) return null
  try {
    const url = new URL(value, base || undefined)
    if (['http:', 'https:'].includes(url.protocol) && !url.username && !url.password) return url.href
  } catch {}
  return null
}

function parseFeed(text, base) {
  if (text.length > 5000000 || /<!DOCTYPE/i.test(text)) throw Error('Unsupported feed size or document type.')
  const doc = new DOMParser().parseFromString(text,'application/xml')
  const root = doc.querySelector('channel,feed')
  if (!root || doc.querySelector('parsererror')) throw Error('Choose an RSS or Atom podcast feed.')
  const title = row => Array.from(row.children).find(c => c.localName==='title')?.textContent.trim().slice(0,240)
  const episodes = []
  const links = new Set()
  for (const row of root.querySelectorAll('item,entry')) {
    const enc = row.querySelector('enclosure[url],link[rel="enclosure"][href]')
    if (!enc) continue
    const url = webLink(enc.getAttribute('url') || enc.getAttribute('href'), base)
    if (!url || links.has(url)) continue
    episodes.push({title:title(row) || 'Untitled episode',url})
    links.add(url)
    if (episodes.length === 100) break
  }
  if (!episodes.length) throw Error('No playable HTTP media enclosures found.')
  return {title:title(root) || 'Untitled show', episodes}
}

const shelf = document.querySelector('#shelf')
const message = document.querySelector('#notice')
const storageKey = 'brookstream.library.v1'
let shows = [], current = null
try {
  const saved = JSON.parse(localStorage.getItem(storageKey) || '[]')
  if (Array.isArray(saved)) shows = saved.filter(show=>show && Array.isArray(show.episodes))
} catch {message.textContent='Storage unavailable. Changes may last only for this tab.'}

function saveLibrary(){
  try {localStorage.setItem(storageKey,JSON.stringify(shows))}
  catch {message.textContent='Storage full or unavailable. Changes last only for this tab.'}
}
function rememberTime(){
  if (!current || !Number.isFinite(media.duration) || media.readyState===0) return
  current.at = media.ended ? 0 : Math.floor(media.currentTime)
  saveLibrary()
}
media.addEventListener('pause',rememberTime)
media.addEventListener('ended',rememberTime)
window.addEventListener('pagehide',rememberTime)
media.addEventListener('timeupdate',()=>{
  if(current && Math.abs(media.currentTime-(current.at || 0))>=10) rememberTime()
})
media.addEventListener('loadedmetadata',()=>{
  if(current?.at>0 && current.at<media.duration-1) media.currentTime=current.at
})
function button(label, click){
  const b = document.createElement('button')
  b.textContent=label
  b.onclick=click
  return b
}
function draw(){
  shelf.replaceChildren()
  for(const show of shows){
    const box=document.createElement('details')
    const heading=document.createElement('summary')
    heading.textContent=show.title+' · '+show.episodes.length
    box.append(heading)
    if(show.url) box.append(button('Refresh',()=>subscribe(show.url,show)))
    box.append(button('Remove',()=>{
      if(show.episodes.includes(current)) current=null
      shows=shows.filter(item=>item!==show)
      saveLibrary()
      draw()
    }))
    for(const ep of show.episodes){
      const url=webLink(ep.url)
      if(!url) continue
      const play=button(ep.title,()=>{
        loadMedia(url,ep)
        media.play().catch(()=>{message.textContent='Press play or check the media link.'})
      })
      play.className='episode'
      box.append(play)
    }
    shelf.append(box)
  }
}
function put(show, id, url, original){
  if(original && !shows.includes(original)) return
  const old=shows.find(s=>s.id===id)
  const items=new Map(old?.episodes.map(e=>[e.url,e]))
  show.episodes=show.episodes.map(e=>{
    const match=items.get(e.url)
    return match ? Object.assign(match,e) : e
  })
  shows=[{...show,id,url},...shows.filter(s=>s.id!==id)]
  message.textContent='Saved '+show.title
  saveLibrary()
  draw()
  shelf.firstChild.open=true
}
async function subscribe(raw, original){
  const url=webLink(raw)
  if(!url){message.textContent='Enter an HTTP or HTTPS feed URL.';return}
  message.textContent='Reading feed…'
  try {
    const response=await fetch(url,{credentials:'omit',referrerPolicy:'no-referrer',signal:AbortSignal.timeout(15000)})
    if(!response.ok || Number(response.headers.get('Content-Length'))>5000000) throw Error('Feed unavailable or too large.')
    put(parseFeed(await response.text(),response.url),url,url,original)
  } catch(e) {message.textContent='Cannot read feed. If the publisher blocks browser access, import its XML file.'}
}
el('#subscribe').onsubmit=e=>{e.preventDefault();subscribe(el('#feed').value)}
el('#xml').onchange=async e=>{
  const file=e.target.files[0]
  if(!file)return
  try {
    if(file.size>5000000)throw Error('Choose a feed under 5 MB.')
    put(parseFeed(await file.text()),'file:'+file.name,null)
  }catch(err){message.textContent=err.message}
  e.target.value=''
}
draw()
