import os,tempfile,json,time
from unittest.mock import patch,MagicMock
with tempfile.TemporaryDirectory() as home:
    os.environ['HOME']=home
    import agenda as a, muziek as m
    m.save(m.AUTH,dict(access='mock',expires=time.time()+1800,client='demo'))
    assert not m.enabled()
    m.save(m.AUTH,dict(scope=m.SCOPES,access='mock',expires=time.time()+1800,client='demo'))
    assert m.api('/music/token',{},True)=='mock'
    for route in ['token','register','reconnect','disconnect']:
        try: m.api('/music/'+route,{},False)
        except m.Message: pass
        else: raise AssertionError('Local access required')
    assert m.register(dict(device='Lenovo',claim=True))
    assert not m.register(dict(device='Other',playing=True))
    response=MagicMock()
    response.__enter__.return_value.status=204
    with patch.object(m,'urlopen',return_value=response) as http:
        for kind in ['track','album','playlist']:
            m.control('play','https://open.spotify.com/intl-nl/'+kind+'/ABC?si=123')
            req=http.call_args.args[0]
            assert req.full_url.endswith('/play?device_id=Lenovo')
            assert json.loads(req.data)==({'uris':['spotify:track:ABC']} if kind=='track' else {'context_uri':'spotify:'+kind+':ABC'})
        m.control('transfer')
        req=http.call_args.args[0]
        assert req.full_url.endswith('/me/player') and req.method=='PUT'
        assert json.loads(req.data)==dict(device_ids=['Lenovo'],play=True)
        assert m.quiet_browser()
        assert http.call_args.args[0].full_url.endswith('/pause?device_id=Lenovo')
        m.browser['seen']=0
        try: m.control('play')
        except m.Message: pass
        else: raise AssertionError('Stale device should be rejected')
    print('Browser player OK')
