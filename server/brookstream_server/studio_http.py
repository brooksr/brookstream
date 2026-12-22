"""TLS-only single-owner Studio API. The access token grants editing rights."""
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import re
import shutil
import ssl
from email.utils import formatdate
from xml.etree import ElementTree as ET


def rss(show, base, root):
    feed = ET.Element('rss',version='2.0')
    channel = ET.SubElement(feed,'channel')
    for k in ('title','description'):
        ET.SubElement(channel,k).text = show[k]
    ET.SubElement(channel,'link').text = base+'/feed/'+show['id']+'.xml'
    if show.get('cover'):
        image = ET.SubElement(channel,'image')
        ET.SubElement(image,'url').text = base+'/'+show['cover']
        ET.SubElement(image,'title').text = show['title']
        ET.SubElement(image,'link').text = base+'/feed/'+show['id']+'.xml'
    for ep in show['episodes']:
        if 'audio' not in ep:
            continue
        item = ET.SubElement(channel,'item')
        ET.SubElement(item,'guid',isPermaLink='false').text = ep['id']
        ET.SubElement(item,'pubDate').text = formatdate(ep['created'],usegmt=True)
        ET.SubElement(item,'title').text = ep['title']
        ET.SubElement(item,'description').text = ep['description']
        ET.SubElement(item,'enclosure',url=base+'/'+ep['audio'], type='audio/mpeg',
                      length=str((root/ep['audio']).stat().st_size))
    return ET.tostring(feed,encoding='utf-8',xml_declaration=True)



def server(address, studio, token, cert, key):
    if len(token) < 32:
        raise ValueError('Studio needs a dedicated access token')

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def setup(self):
            super().setup()
            self.connection.settimeout(30)

        def authorized(self):
            if hmac.compare_digest(self.headers.get('Authorization','').encode(), ('Bearer '+token).encode()):
                return True
            self.send_error(401)
            return False

        def result(self, value, code=200):
            data=json.dumps(value).encode()
            self.send_response(code)
            self.send_header('Content-Type','application/json')
            self.send_header('Cache-Control','no-store')
            self.send_header('Content-Length',str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if not self.authorized():
                return
            if self.path=='/library':
                return self.result(studio.library())
            match = re.fullmatch(r'/feed/([a-f0-9]{32})[.]xml',self.path)
            if match:
                show = next((s for s in studio.library()['shows'] if s['id']==match[1]),None)
                if not show:
                    return self.send_error(404)
                data=rss(show,'https://%s:%s'%address,studio.root)
                self.send_response(200)
                self.send_header('Content-Type','application/rss+xml')
                self.send_header('Cache-Control','no-store')
                self.send_header('Content-Length',str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            if re.fullmatch('/[a-f0-9]{32}\\.(mp3|jpg)',self.path):
                file=studio.root/self.path[1:]
                if file.is_file():
                    self.send_response(200)
                    self.send_header('Content-Type','audio/mpeg' if file.suffix=='.mp3' else 'image/jpeg')
                    self.send_header('Content-Length',str(file.stat().st_size))
                    self.send_header('Cache-Control','no-store')
                    self.end_headers()
                    with file.open('rb') as src:
                        shutil.copyfileobj(src,self.wfile)
                    return
            self.send_error(404)

        def do_POST(self):
            if not self.authorized():
                return
            try:
                size=int(self.headers.get('Content-Length','0'))
                if not 0 < size <= 600000:
                    return self.send_error(413)
                obj=json.loads(self.rfile.read(size))
                if self.path=='/suggest':
                    return self.result(studio.suggest(obj))
                if self.path=='/sample':
                    return self.result(studio.sample(obj))
                if self.path=='/save':
                    obj.pop('slot',None)
                    return self.result(studio.update(obj))
                if self.path=='/listening':
                    return self.result(studio.record(obj))
                self.send_error(404)
            except (ValueError,KeyError,TypeError,AttributeError):
                self.result({'error':'Check the fields, voices and episode length.'},400)
            except Exception:
                self.result({'error':'Studio unavailable. Please retry.'},503)

    http=ThreadingHTTPServer(address, Handler)
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(cert,key)
    http.socket=ctx.wrap_socket(http.socket,server_side=True)
    return http
