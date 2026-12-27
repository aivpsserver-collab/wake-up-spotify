"""Local music index and manual Spotify catalogue. OAuth credentials stay on the Lenovo."""
import base64, hashlib, json, os, re, secrets, threading, time
from pathlib import Path
from urllib.parse import urlencode, parse_qs, urlsplit
from urllib.request import Request, urlopen
from urllib.error import HTTPError

ROOT=Path.home()/'.config/wake-up-spotify'
AUTH=ROOT/'spotify-account.json'
FAV=ROOT/'favorieten.json'
CALLBACK='http://127.0.0.1:8765/callback'
lock=threading.RLock()
pending={}
class Message(Exception): pass

def save(path,data):
    tmp=path.with_suffix('.tmp')
    with open(tmp,'w',encoding='utf8') as f:
        os.chmod(tmp,0o600)
        json.dump(data,f)
    tmp.replace(path)

def begin(client):
    if not re.fullmatch('[a-zA-Z0-9]{32}',client):
        raise Message('Controleer je Client ID van 32 tekens.')
    verifier=secrets.token_urlsafe(64)
    challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
    state=secrets.token_urlsafe(32)
    with lock:
        pending.clear()
        pending[state]=(time.monotonic()+600,client,verifier)
    return 'https://accounts.spotify.com/authorize?'+urlencode(dict(client_id=client,response_type='code',
        redirect_uri=CALLBACK,state=state,scope='playlist-read-private',code_challenge=challenge,code_challenge_method='S256'))

def request(req):
    try:
        with urlopen(req,timeout=9) as r: return json.load(r)
    except HTTPError as e:
        if e.code==429: raise Message('Spotify vraagt even te wachten. Probeer het later opnieuw.')
        if e.code==403: raise Message('Spotify weigert toegang. Controleer het account en de app in het Developer Dashboard.')
        if e.code in (400,401): raise Message('Controleer je Spotify-koppeling en meld opnieuw aan op de Lenovo.')
        raise Message('Spotify is niet bereikbaar.')
    except (OSError,ValueError): raise Message('Geen verbinding met Spotify.')

def exchange(client,**fields):
    data=request(Request('https://accounts.spotify.com/api/token',data=urlencode(dict(client_id=client,**fields)).encode()))
    info=dict(client=client,access=data['access_token'],refresh=data.get('refresh_token') or fields.get('refresh_token'),
              expires=time.time()+data['expires_in']-90)
    save(AUTH,info)
    return info['access']

def callback(path):
    q=parse_qs(urlsplit(path).query)
    with lock:
        record=pending.pop(q.get('state',[''])[0],None)
        if not record or record[0]<time.monotonic() or not q.get('code'): return False
        exchange(record[1],grant_type='authorization_code',code=q['code'][0],redirect_uri=CALLBACK,code_verifier=record[2])
        return True

def access():
    with lock:
        if not AUTH.exists(): raise Message('Koppel Spotify eerst op de Lenovo.')
        data=json.loads(AUTH.read_text())
        if data['expires']>time.time(): return data['access']
        if not data['refresh']: raise Message('Meld Spotify opnieuw aan.')
        return exchange(data['client'],grant_type='refresh_token',refresh_token=data['refresh'])

def catalogue(kind,q='',offset=0):
    if kind not in ('album','track','playlist','mine'): raise Message('Ongeldig soort zoekopdracht.')
    if kind=='mine':
        path='me/playlists?'+urlencode(dict(limit=10,offset=offset))
    else:
        if not 1<=len(q.strip())<=200: raise Message('Vul een titel of artiest in.')
        path='search?'+urlencode(dict(q=q.strip(),type=kind,limit=10,offset=offset))
    data=request(Request('https://api.spotify.com/v1/'+path,headers={'Authorization':'Bearer '+access()}))
    group=data if kind=='mine' else data.get(kind+'s',{})
    items=[]
    for i in group.get('items',[]):
        if not i or not re.fullmatch('[A-Za-z0-9]+',i.get('id') or ''): continue
        category='playlist' if kind=='mine' else kind
        images=(i.get('album') or i).get('images') or []
        cover=images[-1]['url'] if images else ''
        if not cover.startswith(('https://i.scdn.co/','https://mosaic.scdn.co/','https://image-cdn-ak.spotifycdn.com/')): cover=''
        artist=', '.join(a['name'] for a in i.get('artists',[])) or (i.get('owner') or {}).get('display_name','')
        items.append(dict(title=i['name'][:150],artist=artist[:150],cover=cover,url='https://open.spotify.com/'+category+'/'+i['id']))
    return dict(items=items,more=bool(group.get('next')) and offset<990)

def files():
    results={}
    for root in (Path.home()/'Muziek',Path.home()/'Music'):
        if root.is_symlink() or not root.is_dir(): continue
        for parent,dirs,names in os.walk(root,followlinks=False):
            dirs[:]=[d for d in dirs if not d.startswith('.')]
            for name in names:
                f=Path(parent)/name
                if f.suffix.lower() not in ('.mp3','.wav','.m4a','.ogg','.flac','.opus','.aac') or f.is_symlink() or not f.is_file(): continue
                results[hashlib.sha256(os.fsencode(f)).hexdigest()]=f
    return results

def api(route,x,admin):
    if route=='/music/library':
        return sorted([dict(id=i,title=p.stem[:100]) for i,p in files().items()],key=lambda a:a['title'].casefold())
    if route=='/music/connect' and admin: return begin(x['client'].strip())
    if route=='/music/disconnect' and admin:
        with lock:
            pending.clear()
            AUTH.unlink(missing_ok=True)
        return True
    if route=='/music/search': return catalogue(x['kind'],x['q'],max(0,min(int(x.get('offset',0)),990)))
    with lock:
        fav=json.loads(FAV.read_text()) if FAV.exists() else {}
        if route=='/music/favorite':
            url=x['url'].partition('?')[0]
            if not re.fullmatch(r'https://open\.spotify\.com/(?:intl-[a-z]+/)?(album|track|playlist)/[A-Za-z0-9]+',url): raise Message('Gebruik een geldige Spotify-link.')
            if url in fav: del fav[url]
            elif len(fav)<500: fav[url]=dict(url=url,title=str(x['title'])[:150],artist=str(x.get('artist',''))[:150])
            else: raise Message('De lijst met favorieten is vol.')
            save(FAV,fav)
        elif route!='/music/info': raise Message('Alleen beschikbaar op de Lenovo.')
        return dict(connected=AUTH.exists(),favorites=list(fav.values()))
