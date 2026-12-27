import wekker as w
import json, datetime, time, threading, secrets, socket, re, ipaddress, subprocess, os
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.request import urlopen
from xml.etree import ElementTree as ET

os.umask(0o077)
db=w.folder/'week.json'
keyfile=w.folder/'phone.key'
local=secrets.token_urlsafe(24)
mobile=None
gate=threading.RLock()
feed='https://www.omnycontent.com/d/playlist/23720574-0158-4c60-a7b3-ae6e012652c4/fea5ca43-26af-4c1e-b6dc-ae7100a13440/1cabf858-f648-4182-bede-ae7100a13453/podcast.rss'
def reflection(data):
    for i in ET.fromstring(data).findall('channel/item'):
        e=i.find('enclosure')
        if e is not None and e.get('url','').startswith('https://traffic.omny.fm/') and 'overdenking' in (i.findtext('description','')[:120]+i.findtext('title','')).lower():
            return i.findtext('title'),e.get('url')
    raise ValueError()
def refresh():
    while True:
        try:
            with urlopen(feed,timeout=12) as res: item=reflection(res.read(16000000))
            tmp=w.folder/'reflection.tmp'
            tmp.write_text(json.dumps(item))
            tmp.replace(w.folder/'reflection.json')
        except Exception: pass
        time.sleep(3600)
def save(x):
    tmp=db.with_suffix('.tmp')
    tmp.write_text(json.dumps(x))
    tmp.replace(db)
def migrate():
    c=w.cfg
    return dict(rev=0,on=c['enabled'],day=w.day(c),events=[dict(d=int(d),at=c['at'],kind='old',title='Mijn oude wekker',url='',text='',minutes=0) for d in c['days']] if w.file.exists() else [])
state=json.loads(db.read_text()) if db.exists() else migrate()
def require(ok):
    if not ok: raise ValueError()
def check(e):
    require(type(e['d']) is int and 0<=e['d']<7)
    require(re.fullmatch(r'([01]\d|2[0-3]):[0-5]\d',e['at']))
    require(e['kind'] in ('music','radio','news','pod','reflection','voice','stop','old'))
    require(all(isinstance(e[k],str) and len(e[k])<=n for k,n in [('title',100),('url',500),('text',900)]))
    require(type(e['minutes']) is int and 0<=e['minutes']<=480)
    if e['kind']=='voice': require(e['text'].strip())
    if e['url']: require(re.fullmatch(r'https://open\.spotify\.com/(?:intl-[a-z]+/)?(?:track|album|playlist)/[A-Za-z0-9]+(?:\?[^ ]*)?',e['url']))
def validate(x):
    if not isinstance(x['on'],bool) or type(x['day'])!=int or not 1<=x['day']<=730 or len(x['events'])>350: raise ValueError()
    for e in x['events']: check(e)
    if len({(e['d'],e['at']) for e in x['events']})!=len(x['events']): raise ValueError()
def advance(c,items,number):
    if not c.get('scheduled'): return
    with gate:
        if state['day']==c['day']:
            state['day']=next((i for i in sorted(items) if i>number),min(items))
            state['rev']+=1
            save(state)
w.advance=advance
def launch(e,scheduled=False):
    if e['kind']=='stop':
        with w.lock: w.stop()
        return
    kind=e['kind']
    c=dict(w.cfg) if kind=='old' else dict(verse=e['text'] if kind=='voice' else '',pod=kind=='pod',source={'news':'news','radio':w.sources[1],'music':'Spotify','reflection':'reflection'}.get(kind,'Stem'),url=e['url'])
    c.update(resume=e.get("resume") is True,day=state['day'] if scheduled else e.get('previewDay',state['day']),scheduled=scheduled)
    with w.lock:
        w.start(c)
        ev=w.cancel
        if e['minutes']:
            timer=threading.Timer(e['minutes']*60,ev.set)
            timer.daemon=True
            timer.start()
def due(x,t):
    if x['on']: return next((e for e in x['events'] if e['d']==t.weekday() and e['at']==t.strftime('%H:%M')),None)
def schedule():
    last=None
    while True:
        t=datetime.datetime.now()
        key=t.strftime('%F %H:%M')
        if key!=last:
            last=key
            e=due(state,t)
            if e: launch(e,True)
        time.sleep(.5)
def address():
    try:
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
            sock.connect(('192.0.2.1',80))
            ip=sock.getsockname()[0]
            if private(ip): return ip
    except OSError: pass
    for ip in subprocess.check_output(['hostname','-I'],text=True).split():
        if private(ip): return ip
    raise ValueError()
def private(ip):
    return any(ipaddress.ip_address(ip) in ipaddress.ip_network(n) for n in ('10.0.0.0/8','192.168.0.0/16','172.16.0.0/12'))
def phone(on):
    global mobile
    if mobile:
        mobile.shutdown()
        mobile.server_close()
        mobile=None
    if not on:
        keyfile.unlink(missing_ok=True)
        return
    ip=address()
    if not keyfile.exists(): keyfile.write_text(secrets.token_urlsafe(32))
    mobile=ThreadingHTTPServer((ip,8766),Web)
    mobile.secret=keyfile.read_text()
    threading.Thread(target=mobile.serve_forever,daemon=True).start()
def link():
    return 'http://'+mobile.server_address[0]+':8766/#'+mobile.secret if mobile else ''
class Web(BaseHTTPRequestHandler):
    def trusted(self):
        host=self.headers.get('Host','')
        if self.server is not mobile: return host in ['localhost:8765','127.0.0.1:8765'] and self.client_address[0]=='127.0.0.1'
        return private(self.client_address[0]) and host==self.server.server_address[0]+':8766'
    def reply(self,obj,mime='application/json',code=200):
        b=json.dumps(obj).encode() if mime=='application/json' else obj
        self.send_response(code)
        self.send_header('Cache-Control','no-store')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(b)))
        self.end_headers()
        self.wfile.write(b)
    def do_GET(self):
        if not self.trusted(): return self.send_error(403)
        if self.path=='/status' and self.server is not mobile: return self.reply(w.status)
        if self.path!='/': return self.send_error(404)
        page=Path(__file__).with_name('week.html').read_text()
        self.reply(page.replace('LOCALKEY',local if self.server is not mobile else '').encode(),'text/html;charset=utf-8')
    def do_POST(self):
        global state
        if not self.trusted() or not secrets.compare_digest(self.headers.get('X-Key',''),self.server.secret): return self.send_error(403)
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<600000: raise ValueError()
            x=json.loads(self.rfile.read(n))
            admin=self.server is not mobile
            if self.path=='/status': return self.reply(dict(status=w.status,rev=state['rev'], today=datetime.datetime.now().weekday(),now=datetime.datetime.now().strftime('%H:%M')))
            if self.path=='/save':
                validate(x)
                with gate:
                    if state['rev']!=x['rev']: return self.reply('Ververs eerst de pagina. De planning is gewijzigd.',code=409)
                    x['rev']+=1
                    save(x)
                    state=x
                    if not x['on']: w.cancel.set()
            elif self.path=='/test':
                check(x)
                launch(x)
            elif self.path=='/stop':
                with w.lock:
                    w.cancel.set()
                    if not w.worker or not w.worker.is_alive(): w.status='Gestopt'
            elif self.path=='/quick':
                if x['kind'] not in ('news','reflection','radio','music','pod'): raise ValueError()
                launch(dict(kind=x['kind'],url='',text='',minutes=0))
            elif self.path=='/phone' and admin: phone(x['on'])
            elif self.path=='/qr' and admin and mobile:
                import base64, io, qrcode
                png=io.BytesIO()
                qrcode.make(link()).save(png,format='PNG')
                return self.reply(base64.b64encode(png.getvalue()).decode())
            elif self.path=='/current':
                url=(w.spotify('metadata','xesam:url') or b'').decode()
                return self.reply(dict(url=re.sub(r'^spotify:track:', 'https://open.spotify.com/track/',url),title=(w.spotify('metadata','xesam:title') or b'').decode()))
            elif self.path!='/load': raise ValueError()
            self.reply(dict(plan=state,link=link() if admin else ''))
        except Exception: self.reply('Controleer tijd, Spotify-link of netwerkverbinding.',code=400)
if __name__=='__main__':
    server=ThreadingHTTPServer(('127.0.0.1',8765),Web)
    server.secret=local
    if keyfile.exists():
        def reconnect():
            for _ in range(60):
                if mobile or not keyfile.exists(): break
                try: phone(True)
                except Exception: time.sleep(3)
        threading.Thread(target=reconnect,daemon=True).start()
    for f in (refresh,schedule): threading.Thread(target=f,daemon=True).start()
    server.serve_forever()
