import urllib.request, xml.etree.ElementTree as ET
import os, json, time, threading, subprocess as sp, datetime, html, re, secrets
from pathlib import Path
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs

folder=Path.home()/'.config/wake-up-spotify'
folder.mkdir(parents=True,exist_ok=True)
file=folder/'alarm.json'
cfg=dict(at='07:00',days=list('01234'),enabled=False,source='Stem',verse='Dit is de dag die de Heer gemaakt heeft. Laten we blij zijn en juichen.',url='')
if file.exists(): cfg.update(json.loads(file.read_text()))
token=secrets.token_hex(20)
status='Gereed'
cancel=threading.Event()
worker=None
lock=threading.RLock()
radio='https://playerservices.streamtheworld.com/api/livestream-redirect/GNR.mp3'
sources=['Stem','Groot Nieuws Radio','Spotify']
feed_url="https://www.omnycontent.com/d/playlist/23720574-0158-4c60-a7b3-ae6e012652c4/3cb34f7b-2986-46a7-b439-ae71009fa0c8/11a733c3-73c6-4590-ad6e-ae71009fa0db/podcast.rss"
def episodes(data):
    out={}
    for item in ET.fromstring(data).findall('channel/item'):
        title=item.findtext('title','')
        match=re.match(r'Dag\s*(\d+)',title,re.I)
        enc=item.find('enclosure')
        if match and enc is not None and enc.get('url','').startswith('https://traffic.omny.fm/'):
            out[int(match[1])]=(title,enc.get('url'))
    if not out: raise ValueError()
    return out
def podcast():
    cache=folder/'podcast.xml'
    if cache.exists() and time.time()-cache.stat().st_mtime<604800:
        return episodes(cache.read_bytes())
    try:
        with urllib.request.urlopen(feed_url,timeout=7) as res:
            data=res.read(6000000)
        items=episodes(data)
        tmp=cache.with_suffix('.part')
        tmp.write_bytes(data)
        tmp.replace(cache)
        return items
    except Exception:
        if cache.exists(): return episodes(cache.read_bytes())
        raise
def day(c):
    return int(c.get('day',1))
def advance(c,items,number):
    global cfg
    with lock:
        if cfg is not c: return
        nxt=next((x for x in sorted(items) if x>number),min(items))
        updated=dict(c,day=nxt)
        tmp=file.with_suffix('.tmp')
        tmp.write_text(json.dumps(updated))
        tmp.replace(file)
        cfg=updated
def spotify(*args):
    try:
        p=sp.run(['playerctl','-p','spotify',*args],capture_output=True,timeout=4)
        return p.stdout.strip() if not p.returncode else None
    except (OSError,sp.TimeoutExpired): return None
news_feed='https://www.omnycontent.com/d/playlist/eda304ce-6d49-41e5-960f-b495008e1fcd/572b846d-97dc-4fda-8c84-b49d010d3b3c/f19b725d-5207-469a-a8ef-b49d010d3b49/podcast.rss'
def latest_news(data):
    from email.utils import parsedate_to_datetime
    from zoneinfo import ZoneInfo
    options=[]
    for item in ET.fromstring(data).findall('channel/item'):
        enc=item.find('enclosure')
        if enc is None: continue
        url=enc.get('url','')
        if not url.startswith('https://traffic.omny.fm/'): continue
        try: published=parsedate_to_datetime(item.findtext('pubDate')).timestamp()
        except (ValueError,TypeError,OverflowError): continue
        if -300<=time.time()-published<=6*3600: options.append((published,url))
    if not options: raise ValueError('Geen recent bulletin')
    stamp,url=max(options)
    when=datetime.datetime.fromtimestamp(stamp,ZoneInfo('Europe/Amsterdam'))
    return str(int(stamp)),when.strftime('%d-%m %H:%M'),url
def read_news():
    with urllib.request.urlopen(news_feed,timeout=6) as res:
        return latest_news(res.read(2000000))
def quiet_spotify():
    if spotify('status')==b'Playing':
        spotify('pause')
        return spotify('status') in (b'Paused',b'Stopped')
    return True
def play(c,event):
    global status
    def run(*cmd):
        if event.is_set(): return False
        with sp.Popen(cmd) as p:
            next_check=time.monotonic()+1
            while p.poll() is None:
                if time.monotonic()>=next_check:
                    if not quiet_spotify(): event.set()
                    next_check=time.monotonic()+2
                if event.wait(.15):
                    p.terminate()
                    try: p.wait(2)
                    except sp.TimeoutExpired: p.kill()
                    return False
            return p.returncode==0
    def speak(msg):
        return run('espeak-ng','-v','nl','-s','145','--',msg)
    try:
        status='Wekker actief'
        if c['source']!='Spotify' or c['verse'] or c.get('pod'):
            if not quiet_spotify():
                status='Pauzeer Spotify op de Lenovo en probeer opnieuw.'
                return
        if event.is_set(): return
        if c['verse'] and not speak(c['verse']) and not event.is_set(): raise RuntimeError()
        if event.is_set(): return
        if c.get('pod'):
            status='Bijbelpodcast laden…'
            items=podcast()
            if event.is_set(): return
            number=next((x for x in sorted(items) if x>=day(c)),min(items))
            title,url=items[number]
            status=title
            if not run('mpv','--no-config','--no-video','--network-timeout=12',url): raise RuntimeError()
            if event.is_set(): return
            if c is cfg or c.get('scheduled'):
                # The scheduler owns the lock during stop. Never block cancellation.
                while not event.is_set():
                    if lock.acquire(timeout=.1):
                        try:
                            if not event.is_set(): advance(c,items,number)
                        finally: lock.release()
                        break
            if event.is_set(): return
        if c['source']=='local':
            import muziek
            path=muziek.files().get(c['fileId'])
            if not path:
                status='Bestand ontbreekt in Muziek of Music.'
                if c.get('scheduled'): speak('Goedemorgen. Tijd om op te staan.')
                return
            status='Eigen muziek · '+path.stem
            if not run('mpv','--no-config','--no-video','--',str(path)): raise RuntimeError()
        elif c['source']=='news':
            status='Laatste nieuws ophalen…'
            try: stamp,when,url=read_news()
            except Exception:
                status='Geen recent nieuws beschikbaar. Controleer internet.'
                return
            if event.is_set(): return
            marker=folder/'last-news'
            if c.get('scheduled') and marker.exists() and marker.read_text()==stamp:
                status='Al beluisterd · '+when
                return
            status='TalkRadio · ANP-nieuws · '+when
            if not run('mpv','--no-config','--no-video','--network-timeout=12',url):
                status='Gestopt' if event.is_set() else 'Nieuws kon niet starten'
                return
            if not event.is_set():
                marker.write_text(stamp)
                if c.get('resume') and not event.is_set():
                    play(dict(source='Spotify',verse='',url='',scheduled=False),event)
                    return
                status='Nieuws beluisterd · '+when
                return
        elif c['source']=='reflection':
            title,url=json.loads((folder/'reflection.json').read_text())
            status='Overdenking · '+title
            if not run('mpv','--no-config','--no-video','--network-timeout=12',url): raise RuntimeError()
        elif c['source']==sources[1]:
            status='Groot Nieuws Radio · live'
            run('mpv','--no-config','--no-video','--network-timeout=12',radio)
            if not event.is_set(): raise RuntimeError()
        elif c['source']=='Spotify':
            status='Spotify verbinden…'
            if c['url']:
                if spotify('open',c['url']) is None: raise RuntimeError()
                if event.wait(2):
                    spotify('pause')
                    return
            try:
                spotify('play')
                for i in range(12):
                    if event.wait(.5): return
                    if spotify('status')==b'Playing': break
                else: raise RuntimeError()
                status='Spotify speelt'
                while not event.wait(2) and spotify('status')==b'Playing': pass
            finally: spotify('pause')
        status='Gestopt' if event.is_set() else 'Gereed'
    except Exception:
        if event.is_set():
            status='Gestopt'
            return
        status='Afspelen mislukt. Controleer geluid, internet of Spotify.'
        if c.get('scheduled') and not event.is_set() and quiet_spotify():
            try: speak('Goedemorgen. Tijd om op te staan.')
            except OSError: pass
def stop():
    global status
    cancel.set()
    if worker: worker.join(10)
    status='Gestopt'
def start(c):
    global worker,cancel
    with lock:
        stop()
        if worker and worker.is_alive(): return
        cancel=threading.Event()
        worker=threading.Thread(target=play,args=(c,cancel),daemon=True)
        worker.start()
def due(c,t):
    return c['enabled'] and str(t.weekday()) in c['days'] and t.strftime('%H:%M')==c['at']
def schedule():
    last=None
    while True:
        with lock:
            t=datetime.datetime.now()
            key=t.strftime('%F %H:%M')
            if due(cfg,t) and key!=last:
                last=key
                start(cfg)
        time.sleep(1)
class Web(BaseHTTPRequestHandler):
    def valid(self):
        return self.headers.get('Host') in ['localhost:8765','127.0.0.1:8765']
    def do_GET(self):
        if not self.valid(): return self.send_error(403)
        if self.path=='/status': return self.send(status,'text/plain')
        c=cfg
        days=''.join(f'<label><input type=checkbox name=days value={i} {"checked" if str(i) in c["days"] else ""}>{day}</label> ' for i,day in enumerate('Ma Di Wo Do Vr Za Zo'.split()))
        opts=''.join(f'<option {"selected" if x==c["source"] else ""}>{'Geen muziek' if x=='Stem' else x}</option>' for x in sources)
        self.send(f"""<!doctype html><html lang=nl><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Ochtendwekker</title>
<style>body{{background:#102039;color:#fff;font:18px system-ui;max-width:620px;margin:4vh auto;padding:16px}}main{{background:#1b3050;padding:24px;border-radius:22px}}button,textarea,select,input{{font:inherit;border:0;border-radius:10px;padding:10px;box-sizing:border-box}}textarea,select,input[type=url]{{width:100%;margin-top:7px}}button{{background:#93eed5;cursor:pointer;margin:4px 2px}}button:last-child{{background:#ffbcab}}input[type=time]{{font-size:34px}}p{{color:#a6f1dc}}label{{display:inline-block;margin:4px 0}}input[type=checkbox]{{width:18px;height:18px}}</style>
<h1>Ochtendwekker</h1><main><form method=post id=alarm>
<input type=hidden name=token value={token}>
<input type=time name=at required value="{c['at']}"> <label><input type=checkbox name=enabled {"checked" if c['enabled'] else ""}> Wekker aan</label>
<p>{days}</p>Bijbeltekst of boodschap vooraf
<textarea name=verse rows=3 maxlength=900>{html.escape(c['verse'])}</textarea>
<p><label><input type=checkbox name=pod {"checked" if c.get("pod") else ""}> Bijbelpodcast · Lees de Bijbel in twee jaar</label></p>
<input type=hidden name=original value="{day(c)}"><label>Volgende dag <input type=number min=1 max=730 required name=day value="{day(c)}"></label>
<small>Na een volledig afgespeelde wekaflevering gaat de teller verder. Testen en stoppen tellen niet mee. Na dag 730 begint de reeks opnieuw.</small>
<p>Daarna<select name=source>{opts}</select></p>
Spotify-link (leeg voor hervatten)
<input type=url name=url placeholder="https://open.spotify.com/…" value="{html.escape(c['url'])}">
<p id=state>{html.escape(status)}</p>
<button name=action value=save>Opslaan</button><button name=action value=test>Nu testen</button><button name=action value=stop formnovalidate>Stop</button></form></main>
<p>Testen slaat niets op. De radio speelt live, inclusief nieuws op de uitzendtijden.</p>
<script>const form=document.getElementById('alarm');form.onsubmit=async e=>{{if(e.submitter.value==='save')return;e.preventDefault();let data=new URLSearchParams(new FormData(form));data.set('action',e.submitter.value);let r=await fetch('/',{{method:'POST',body:data}});if(!r.redirected)alert(await r.text())}};setInterval(async()=>document.getElementById('state').textContent=await (await fetch('/status')).text(),1500)</script></html>""")
    def send(self,s,m='text/html'):
        self.send_response(200)
        self.send_header('Content-Type',m+'; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Frame-Options','DENY')
        self.end_headers()
        self.wfile.write(s.encode())
    def do_POST(self):
        global cfg,status
        n=int(self.headers.get('Content-Length','0'))
        if not self.valid() or not 0<n<20000: return self.send_error(403)
        data=parse_qs(self.rfile.read(n).decode())
        def get(k): return data.get(k,[''])[0].strip()
        if get('token')!=token: return self.send_error(403)
        a=get('action')
        with lock:
            if a=='stop': stop()
            else:
                c=dict(at=get('at'),days=data.get('days',[]),enabled=bool(get('enabled')),source=get('source'),verse=get('verse'),url=get('url'))
                num=get('day') or '1'
                if not num.isdecimal() or len(num)>3 or not 1<=int(num)<=730: return self.send('Kies dag 1 t/m 730.')
                if get("original")==num and day(cfg)!=int(num): num=str(day(cfg))
                c.update(pod=bool(get('pod')),day=int(num))
                if not re.fullmatch(r'([01]\d|2[0-3]):[0-5]\d',c['at']) or c['source'] not in sources: return self.send_error(400)
                if c['url'] and not re.fullmatch(r'https://open\.spotify\.com/(?:intl-[a-z]+/)?(?:track|album|playlist)/[A-Za-z0-9]+(?:\?[^ ]*)?',c['url']): return self.send('Gebruik een Spotify-link naar een nummer, album of playlist. Ga terug.')
                if c['source']=='Stem' and not c['verse'] and not c['pod']: return self.send('Vul een boodschap in. Ga terug.')
                if a=='test': start(c)
                elif a=='save':
                    if c['enabled'] and not c['days']: return self.send('Kies minstens één dag. Ga terug.')
                    tmp=file.with_suffix('.tmp')
                    tmp.write_text(json.dumps(c))
                    tmp.replace(file)
                    cfg=c
                    status='Opgeslagen'
        self.send_response(303)
        self.send_header('Location','/')
        self.end_headers()
if __name__=='__main__':
    server=HTTPServer(('127.0.0.1',8765),Web)
    threading.Thread(target=schedule,daemon=True).start()
    server.serve_forever()
