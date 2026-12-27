import wekker as w
import muziek
import json, datetime, time, threading, secrets, socket, re, ipaddress, subprocess, os
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.request import urlopen
from xml.etree import ElementTree as ET

os.umask(0o077)
db=w.folder/'week.json'
keyfile=w.folder/'phone.key'
local_version=secrets.token_hex(12)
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
    require(e['kind'] in ('spot','spotstop','file','music','radio','news','pod','reflection','voice','stop','old'))
    require(all(isinstance(e[k],str) and len(e[k])<=n for k,n in [('title',100),('url',500),('text',900)]))
    require(type(e['minutes']) is int and 0<=e['minutes']<=480)
    require(type(e.get('autoPlay',False)) is bool)
    if e['kind']=='file': require(re.fullmatch('[a-f0-9]{64}',e['fileId']))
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
deadline=0
music_timer=None
music_end=0
def clear_music_timer():
    global music_timer,music_end
    if music_timer: music_timer.cancel()
    music_timer=None
    music_end=0
def pause_music(timer=None):
    with w.lock:
        if timer is not None and timer is not music_timer: return
        clear_music_timer()
        try:
            if not muziek.player_state()['ready']:
                w.status='Spotify-speler niet bereikbaar. Controleer het afspelen.'
                return
            muziek.control('pause')
            if not w.worker or not w.worker.is_alive(): w.status='Spotify gestopt'
        except muziek.Message as err: w.status=str(err)
def control_music(x):
    global music_timer,music_end
    with w.lock:
        minutes=x.get('minutes',0)
        if type(minutes)!=int or not 0<=minutes<=480: raise muziek.Message('Ongeldige speelduur.')
        if x['action']!='pause':
            if not muziek.player_state()['ready']: raise muziek.Message('Activeer eerst de speler op de Lenovo.')
            w.stop()
            if w.worker and w.worker.is_alive(): raise muziek.Message('Wacht tot de vorige bron is gestopt.')
        result=muziek.control(x['action'],x.get('url') or None)
        if x['action'] not in ('next','previous'):
            clear_music_timer()
            if minutes and x['action']=='play':
                music_end=time.monotonic()+minutes*60
                task=threading.Timer(minutes*60,lambda:pause_music(task))
                music_timer=task
                task.daemon=True
                task.start()
        return result
def remaining():
    if music_end: return max(0,int(music_end-time.monotonic()+.99))
    if not w.worker or not w.worker.is_alive() or w.cancel.is_set(): return 0
    return max(0,int(deadline-time.monotonic()+.99))
def launch(e,scheduled=False):
    with w.lock:
        return launch_locked(e,scheduled)
def launch_locked(e,scheduled):
    global deadline
    if e['kind']=='spotstop':
        pause_music()
        return
    if e['kind']=='spot':
        if scheduled and e.get('autoPlay') is True:
            try:
                control_music(dict(action='play',url=e['url'],minutes=e['minutes']))
                w.status='Spotify · start aangevraagd'
            except muziek.Message as err:
                w.status='Spotify niet gestart · '+str(err)
            except Exception:
                w.status='Spotify niet gestart · controleer de verbinding en koppeling.'
        else:
            w.status='Spotify staat klaar · tik op Start in de agenda'
        return
    with w.lock:
        clear_music_timer()
    if not muziek.quiet_browser():
        w.status='Pauzeer eerst de browserspeler.'
        return
    if e['kind']=='stop':
        with w.lock: w.stop()
        return
    kind=e['kind']
    c=dict(w.cfg) if kind=='old' else dict(verse=e['text'] if kind=='voice' else '',pod=kind=='pod',source={'news':'news','radio':w.sources[1],'music':'Spotify','reflection':'reflection'}.get(kind,'Stem'),url=e['url'])
    c.update(resume=e.get("resume") is True,day=state['day'] if scheduled else e.get('previewDay',state['day']),scheduled=scheduled)
    if kind=='file':
        c.update(source='local',fileId=e['fileId'])
    if scheduled:
        c['resume']=False
        if c['source']=='Spotify':
            c.update(source='Stem',url='',verse=c.get('verse') or 'Goedemorgen. Tijd om op te staan.')
    with w.lock:
        w.start(c)
        ev=w.cancel
        deadline=time.monotonic()+60*e["minutes"] if e["minutes"] else 0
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
netlock=threading.RLock()
publisher=None
alias='morgen.local'
def published():
    return publisher is not None and publisher.poll() is None
def unpublish():
    global publisher
    if published():
        publisher.terminate()
        try: publisher.wait(2)
        except subprocess.TimeoutExpired: publisher.kill()
    publisher=None
def publish(ip):
    global publisher
    if published(): return
    try:
        publisher=subprocess.Popen(['avahi-publish','-a','-R',alias,ip],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try: publisher.wait(1.3)
        except subprocess.TimeoutExpired: pass
    except OSError: publisher=None
def phone(on):
    global mobile
    with netlock:
        if not on: keyfile.unlink(missing_ok=True)
        unpublish()
        if mobile:
            mobile.shutdown()
            mobile.server_close()
            mobile=None
        if not on: return
        ip=address()
        if not keyfile.exists(): keyfile.write_text(secrets.token_urlsafe(32))
        mobile=ThreadingHTTPServer((ip,8766),Web)
        mobile.secret=keyfile.read_text()
        threading.Thread(target=mobile.serve_forever,daemon=True).start()
        publish(ip)
def reconnect():
    while True:
        try:
            with netlock:
                if keyfile.exists():
                    ip=address()
                    if not mobile or mobile.server_address[0]!=ip: phone(True)
                    elif not published(): publish(ip)
        except (ValueError,OSError,subprocess.SubprocessError): pass
        time.sleep(10)
def link(raw=False):
    with netlock:
        if not mobile: return ''
        name=mobile.server_address[0] if raw or not published() else alias
        return 'http://'+name+':8766/#'+mobile.secret
def dnsinfo():
    try: ip=address()
    except Exception: ip='Geen lokaal IPv4-adres'
    def read(cmd):
        try: return subprocess.check_output(cmd,text=True,timeout=2,stderr=subprocess.DEVNULL)
        except (OSError,subprocess.SubprocessError): return ''
    dns=read(['nmcli','-g','IP4.DNS,IP6.DNS','device','show']).replace('\\:',':').split()
    if not dns:
        dns=[s for line in read(['resolvectl','dns']).splitlines() for s in line.partition(': ')[2].split()]
    if not dns:
        dns=[line.split()[1] for line in read(['cat','/etc/resolv.conf']).splitlines() if line.startswith('nameserver ') and len(line.split())>1]
    result=read(['avahi-resolve','-4','-n',alias]).split() if published() else []
    status='Telefoonbediening uit' if not keyfile.exists() else ('Naam bevestigd op de Lenovo' if ip in result else 'Naam niet bevestigd · probeer de IP-link')
    return dict(ip=ip,dns=', '.join(dict.fromkeys(dns)) or 'Onbekend',name=alias,confirmed=ip in result,mdns=status,link=link(),fallback=link(True))
class Web(BaseHTTPRequestHandler):
    def trusted(self):
        host=self.headers.get('Host','')
        if self.server is not mobile: return host in ['localhost:8765','127.0.0.1:8765'] and self.client_address[0]=='127.0.0.1'
        return private(self.client_address[0]) and host.lower() in [self.server.server_address[0]+':8766',alias+':8766']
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
    def log_request(self,code='-',size='-'):
        if self.path.partition('?')[0]!='/callback': super().log_request(code,size)
    def do_GET(self):
        if not self.trusted(): return self.send_error(403)
        if self.path.partition('?')[0]=='/callback':
            if self.server is mobile or self.headers.get('Host')!='127.0.0.1:8765': return self.send_error(403)
            try: ok=muziek.callback(self.path)
            except Exception: ok=False
            self.send_response(303)
            self.send_header('Referrer-Policy','no-referrer')
            self.send_header('Cache-Control','no-store')
            self.send_header('Location','/music?auth='+('ok' if ok else 'error'))
            self.end_headers()
            return
        if self.path.partition('?')[0]=='/music':
            page=Path(__file__).with_name('music.html').read_text()
            return self.reply(page.replace('INSTANCE_ID',local_version).replace('LOCALKEY',local if self.server is not mobile else '').encode(),'text/html;charset=utf-8')
        if self.path=='/version': return self.reply(local_version)
        if self.path=='/status' and self.server is not mobile: return self.reply(w.status)
        if self.path.partition('?')[0]!='/': return self.send_error(404)
        page=Path(__file__).with_name('week.html').read_text()
        self.reply(page.replace('INSTANCE_ID',local_version).replace('LOCALKEY',local if self.server is not mobile else '').encode(),'text/html;charset=utf-8')
    def do_POST(self):
        global state
        if not self.trusted() or not secrets.compare_digest(self.headers.get('X-Key',''),self.server.secret): return self.send_error(403)
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<600000: raise ValueError()
            x=json.loads(self.rfile.read(n))
            admin=self.server is not mobile
            if self.path=='/music/control':
                try: return self.reply(control_music(x))
                except muziek.Message as err: return self.reply(str(err),code=400)
            if self.path.startswith('/music/'):
                try: return self.reply(muziek.api(self.path,x,admin))
                except muziek.Message as err: return self.reply(str(err),code=400)
            if self.path=='/network' and admin: return self.reply(dnsinfo())
            if self.path=='/status':
                player=muziek.player_state()
                label=('Spotify · '+player['title']) if player['playing'] else w.status
                return self.reply(dict(status=label,spotifyReady=player['ready'],remaining=remaining(),rev=state['rev'], today=datetime.datetime.now().weekday(),now=datetime.datetime.now().strftime('%H:%M')))
            if self.path=='/save':
                validate(x)
                with gate:
                    if state['rev']!=x['rev']: return self.reply('Ververs eerst de pagina. De planning is gewijzigd.',code=409)
                    x['rev']+=1
                    save(x)
                    disabled=state['on'] and not x['on']
                    state=x
                if disabled:
                    w.cancel.set()
                    if music_timer: pause_music(music_timer)
            elif self.path=='/test':
                check(x)
                if x['kind']=='music': return self.reply('Gebruik de browserspeler op de muziekpagina.',code=400)
                launch(x)
            elif self.path=='/stop':
                with w.lock:
                    clear_music_timer()
                    muziek.quiet_browser()
                    w.cancel.set()
                    if not w.worker or not w.worker.is_alive(): w.status='Gestopt'
            elif self.path=='/quick':
                if x['kind'] not in ('news','reflection','radio','pod'): raise ValueError()
                launch(dict(kind=x['kind'],url='',text='',minutes=0))
            elif self.path=='/phone' and admin: phone(x['on'])
            elif self.path=='/qr' and admin and mobile:
                import base64, io, qrcode
                png=io.BytesIO()
                qrcode.make(link(bool(x.get("raw")))).save(png,format='PNG')
                return self.reply(base64.b64encode(png.getvalue()).decode())
            elif self.path!='/load': raise ValueError()
            self.reply(dict(plan=state,link=link() if admin else ''))
        except Exception: self.reply('Controleer tijd, Spotify-link of netwerkverbinding.',code=400)
if __name__=='__main__':
    server=ThreadingHTTPServer(('127.0.0.1',8765),Web)
    server.secret=local
    for f in (refresh,schedule,reconnect): threading.Thread(target=f,daemon=True).start()
    server.serve_forever()
