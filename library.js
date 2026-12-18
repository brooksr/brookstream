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
    const date = Array.from(row.children).find(c=>['pubDate','published','updated'].includes(c.localName))
    episodes.push({title:title(row) || 'Untitled episode',url,published:Date.parse(date?.textContent)||0})
    links.add(url)
    if (episodes.length === 300) break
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
  // Shows from a Brookstream server (hub.js) are the server's to keep.
  try {localStorage.setItem(storageKey,JSON.stringify(shows.filter(s=>!s.server)))}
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
const queue=[]
function playEntry(ep){
  const src=ep.file || webLink(ep.url)
  if(!src)return
  const index=queue.indexOf(ep)
  if(index!==-1){queue.splice(index,1);drawQueue()}
  loadMedia(src,ep.file?null:ep)
  media.play().catch(()=>{message.textContent='Press play or check the media link.'})
}
function drawQueue(){
  el('#upnext').hidden=queue.length===0
  el('#queue').replaceChildren()
  queue.forEach((ep,i)=>{
    const row=document.createElement('li')
    row.className='line'
    row.append(button(ep.title,()=>playEntry(ep)),
               button('Remove',()=>{queue.splice(i,1);drawQueue()}))
    el('#queue').append(row)
  })
}
function enqueue(ep){
  if(!queue.includes(ep))queue.push(ep)
  drawQueue()
}
media.addEventListener('ended',()=>{
  if(queue.length)playEntry(queue[0])
})
let pageSize=24
function playButton(ep,showTitle=''){
  const b=button(ep.title,()=>playEntry(ep))
  b.className='episode'
  if(showTitle){
    const note=document.createElement('small')
    note.textContent=[showTitle,ep.published?new Date(ep.published).toLocaleDateString():'',
      ep.at?'Resume '+Math.floor(ep.at/60)+'m':''].filter(Boolean).join(' · ')
    b.prepend(note)
  }
  const row=document.createElement('div')
  row.className='line'
  const add=button('+',()=>enqueue(ep))
  add.setAttribute('aria-label','Queue '+ep.title)
  row.append(b,add)
  return row
}
function latest(){
  const list=el('#latest')
  el('#browse').hidden=!shows.length
  list.replaceChildren()
  const filter=el('#search').value.trim().toLowerCase()
  const rows=shows.flatMap(show=>show.episodes.map((ep,i)=>({show,ep,i})))
    .filter(({show,ep})=>webLink(ep.url) && (show.title+' '+ep.title).toLowerCase().includes(filter))
    .sort((a,b)=>(b.ep.published||0)-(a.ep.published||0)||a.i-b.i)
  for(const {show,ep} of rows.slice(0,pageSize)) list.append(playButton(ep,show.title))
  if(!rows.length)list.textContent='No matching episodes.'
  el('#more').hidden=rows.length<=pageSize
}
el('#search').oninput=()=>{pageSize=24;latest()}
el('#more').onclick=()=>{pageSize+=24;latest()}
function draw(){
  latest()
  shelf.replaceChildren()
  for(const show of shows){
    const box=document.createElement('details')
    const heading=document.createElement('summary')
    heading.textContent=show.title+' · '+show.episodes.length
    box.append(heading)
    if(show.url) box.append(button('Refresh',()=>subscribe(show.url,show)))
    if(!show.server) box.append(button('Remove',()=>{
      if(show.episodes.includes(current)) current=null
      for(let i=queue.length-1;i>=0;i--)if(show.episodes.includes(queue[i]))queue.splice(i,1)
      drawQueue()
      shows=shows.filter(item=>item!==show)
      saveLibrary()
      draw()
    }))
    let shown=0
    const more=button('More from this show',append)
    function append(){
      more.remove()
      for(const ep of show.episodes.slice(shown,shown+30)){
        if(webLink(ep.url)) box.append(playButton(ep))
      }
      shown+=30
      if(shown<show.episodes.length)box.append(more)
    }
    append()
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
