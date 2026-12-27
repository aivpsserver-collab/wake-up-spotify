import os,tempfile,datetime,threading,urllib.request as u,urllib.parse as p
with tempfile.TemporaryDirectory() as d:
    os.environ['HOME']=d
    import wekker as w
    server=w.HTTPServer(('127.0.0.1',8765),w.Web)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    url='http://127.0.0.1:8765/'
    assert b'Ochtendwekker' in u.urlopen(url).read()
    def post(a):
        return u.urlopen(url,p.urlencode(dict(token=w.token,action=a,at='07:22',days='0',enabled='on',source='Stem',verse='Hallo')).encode()).read()
    post('save')
    c=w.json.loads(w.file.read_text())
    assert w.due(c,datetime.datetime(2026,12,28,7,22))
    assert not w.due(c,datetime.datetime(2026,12,29,7,22))
    assert not w.due(c,datetime.datetime(2026,12,28,7,23))
    seen=[]
    def mock(c,e):
        seen.append(c['verse'])
        e.wait(3)
    real_play=w.play
    w.play=mock
    post('test')
    post('stop')
    assert seen==['Hallo'] and not w.worker.is_alive()
    server.shutdown()
    print('OK')
    from unittest.mock import patch,MagicMock
    sample=b'<rss><channel><item><title>Dag 645: B</title><enclosure url="https://traffic.omny.fm/b"/></item><item><title>Dag 643: A</title><enclosure url="https://traffic.omny.fm/a"/></item></channel></rss>'
    items=w.episodes(sample)
    proc=MagicMock()
    proc.__enter__.return_value.poll.return_value=0
    proc.__enter__.return_value.returncode=0
    w.cfg=dict(c,pod=True,verse='',day=643)
    with patch.object(w,'spotify',return_value=None),patch.object(w,'podcast',return_value=items),patch.object(w.sp,'Popen',return_value=proc) as player:
        w.play=real_play
        w.play(w.cfg.copy(),threading.Event())
        assert w.day(w.cfg)==643
        w.play(w.cfg,threading.Event())
        assert w.day(w.cfg)==645 and player.call_args.args[0][-1].endswith('/a')
        w.play(w.cfg,threading.Event())
        assert w.day(w.cfg)==643
    print('Podcast OK')
