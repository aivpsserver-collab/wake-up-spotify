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
def spotify(*args):
    try:
        p=sp.run(['playerctl','-p','spotify',*args],capture_output=True,timeout=4)
        return p.stdout.strip() if not p.returncode else None
    except (OSError,sp.TimeoutExpired): return None
def play(c,event):
    global status
    def run(*cmd):
        with sp.Popen(cmd) as p:
            while p.poll() is None:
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
        if c['verse'] and not speak(c['verse']) and not event.is_set(): raise RuntimeError()
        if event.is_set(): return
        if c['source']==sources[1]:
            status='Groot Nieuws Radio · live'
            run('mpv','--no-config','--no-video','--network-timeout=12',radio)
            if not event.is_set(): raise RuntimeError()
        elif c['source']=='Spotify':
            status='Spotify verbinden…'
            if c['url']:
                if spotify('open',c['url']) is None: raise RuntimeError()
                if event.wait(2): return
            try:
                spotify('play')
                for i in range(12):
                    if event.wait(.5): return
                    if spotify('status')==b'Playing': break
                else: raise RuntimeError()
                status='Spotify speelt'
                while not event.wait(2) and spotify('status')==b'Playing': pass
            finally: spotify('pause')
        status='Gereed'
    except Exception:
        status='Afspelen mislukt. Controleer geluid, internet of Spotify.'
        if not event.is_set():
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
        opts=''.join(f'<option {"selected" if x==c["source"] else ""}>{x}</option>' for x in sources)
        self.send(f"""<!doctype html><html lang=nl><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Ochtendwekker</title>
<style>body{{background:#102039;color:#fff;font:18px system-ui;max-width:620px;margin:4vh auto;padding:16px}}main{{background:#1b3050;padding:24px;border-radius:22px}}button,textarea,select,input{{font:inherit;border:0;border-radius:10px;padding:10px;box-sizing:border-box}}textarea,select,input[type=url]{{width:100%;margin-top:7px}}button{{background:#93eed5;cursor:pointer;margin:4px 2px}}button:last-child{{background:#ffbcab}}input[type=time]{{font-size:34px}}p{{color:#a6f1dc}}label{{display:inline-block;margin:4px 0}}input[type=checkbox]{{width:18px;height:18px}}</style>
<h1>Ochtendwekker</h1><main><form method=post>
<input type=hidden name=token value={token}>
<input type=time name=at required value="{c['at']}"> <label><input type=checkbox name=enabled {"checked" if c['enabled'] else ""}> Wekker aan</label>
<p>{days}</p>Bijbeltekst of boodschap vooraf
<textarea name=verse rows=3 maxlength=900>{html.escape(c['verse'])}</textarea>
<p>Daarna<select name=source>{opts}</select></p>
Spotify-link (leeg voor hervatten)
<input type=url name=url placeholder="https://open.spotify.com/…" value="{html.escape(c['url'])}">
<p id=state>{html.escape(status)}</p>
<button name=action value=save>Opslaan</button><button name=action value=test>Nu testen</button><button name=action value=stop formnovalidate>Stop</button></form></main>
<p>Testen slaat niets op. De radio speelt live, inclusief nieuws op de uitzendtijden.</p>
<script>setInterval(async()=>document.getElementById('state').textContent=await (await fetch('/status')).text(),1500)</script></html>""")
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
                if not re.fullmatch(r'([01]\d|2[0-3]):[0-5]\d',c['at']) or c['source'] not in sources: return self.send_error(400)
                if c['url'] and not re.fullmatch(r'https://open\.spotify\.com/(?:intl-[a-z]+/)?(?:track|album|playlist)/[A-Za-z0-9]+(?:\?[^ ]*)?',c['url']): return self.send('Gebruik een Spotify-link naar een nummer, album of playlist. Ga terug.')
                if c['source']=='Stem' and not c['verse']: return self.send('Vul een boodschap in. Ga terug.')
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
