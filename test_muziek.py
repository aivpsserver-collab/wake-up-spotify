import os,tempfile,stat
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlparse,parse_qs
with tempfile.TemporaryDirectory() as home:
    os.environ['HOME']=home
    import agenda as a, muziek as m
    query=parse_qs(urlparse(m.begin('a'*32)).query)
    assert query['redirect_uri']==[m.CALLBACK] and query['code_challenge_method']==['S256']
    callback='/callback?code=example&state='+query['state'][0]
    assert not m.callback('/callback?code=example&state=wrong')
    with patch.object(m,'request',return_value=dict(access_token='test',refresh_token='refresh',expires_in=3600)):
        assert m.callback(callback) and not m.callback(callback)
    assert stat.S_IMODE(m.AUTH.stat().st_mode)==0o600
    for kind in ['track','album','playlist','mine']:
        group=dict(items=[dict(name='Demo',id='ABC',artists=[dict(name='Test')])])
        with patch.object(m,'request',return_value=group if kind=='mine' else {kind+'s':group}):
            item=m.catalogue(kind,'Demo')['items'][0]
            assert item['title']=='Demo' and item['artist']=='Test'
    assert m.api('/music/favorite',item,False)['favorites']
    assert not m.api('/music/favorite',item,False)['favorites']
    try: m.api('/music/disconnect',{},False)
    except m.Message: pass
    assert m.AUTH.exists()
    m.api('/music/disconnect',{},True)
    assert not m.AUTH.exists()
    root=Path(home)/'Muziek'
    root.mkdir()
    (root/'voorbeeld.mp3').touch()
    (root/'link.mp3').symlink_to(root/'voorbeeld.mp3')
    assert list(m.files().values())==[root/'voorbeeld.mp3']
    e=dict(at='06:30',d=1,kind='file',title='voorbeeld',fileId=next(iter(m.files())),text='',url='',minutes=30)
    a.check(e)
    with patch.object(a.w,'start') as start,patch.object(a.threading,'Timer') as timer:
        a.launch(e,True)
        assert start.call_args.args[0]['source']=='local'
        assert timer.call_args.args[0]==1800
        e.update(kind='music')
        a.launch(e,True)
        assert start.call_args.args[0]['source']=='Stem'
    print('Muziek OK')
