import os,tempfile,threading,time
from email.utils import formatdate
from unittest.mock import patch,MagicMock
with tempfile.TemporaryDirectory() as home:
    os.environ['HOME']=home
    import agenda as a
    w=a.w
    def item(seconds):
        return f'<item><pubDate>{formatdate(time.time()-seconds)}</pubDate><enclosure url="https://traffic.omny.fm/{seconds}"/></item>'
    assert w.latest_news('<rss><channel>'+item(800)+item(22)+'</channel></rss>')[2].endswith('/22')
    try: w.latest_news('<rss><channel>'+item(25000)+'</channel></rss>')
    except ValueError: pass
    else: raise AssertionError()
    e=dict(kind='news',d=0,at='07:00',title='',url='',text='',minutes=0)
    a.check(e)
    player=MagicMock()
    player.__enter__.return_value.poll.return_value=0
    player.__enter__.return_value.returncode=0
    calls=[]
    def spotify(action):
        calls.append(action)
        return b'Playing' if len(calls)==1 else b'Paused'
    with patch.object(w,'read_news',return_value=('123','01-01 07:00','https://traffic.omny.fm/test')),patch.object(w,'spotify',spotify),patch.object(w.sp,'Popen',return_value=player) as play:
        for scheduled,count in [(True,1),(True,1),(False,2)]:
            a.launch(e,scheduled)
            w.worker.join(2)
            assert play.call_count==count
        assert calls[:3]==['status','pause','status']
    print('News OK')
