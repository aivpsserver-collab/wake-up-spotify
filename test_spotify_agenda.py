import os,tempfile,datetime
from unittest.mock import patch
with tempfile.TemporaryDirectory() as home:
    os.environ['HOME']=home
    import agenda as a
    event=dict(kind='spot',d=1,at='07:00',title='Voorbeeld',url='https://open.spotify.com/track/ABC',text='',minutes=15)
    stop=dict(event,kind='spotstop',at='07:30',minutes=0,url='')
    plan=dict(on=True,day=1,events=[event,stop])
    a.validate(plan)
    with patch.object(a.muziek,'control',return_value=True) as command,patch.object(a.muziek,'player_state',return_value={'ready':True}):
        a.launch(event,True)
        command.assert_not_called()
        event['autoPlay']=True
        a.launch(a.due(plan,datetime.datetime(2026,12,29,7,0)),True)
        command.assert_called_once_with('play',event['url'])
        assert a.remaining()>898
        a.pause_music()
        command.reset_mock()
        with patch.object(a.muziek,'player_state',return_value={'ready':False}):
            a.launch(event,True)
            command.assert_not_called()
            assert 'niet gestart' in a.w.status
        a.launch(dict(event,url='',minutes=0),True)
        command.assert_called_once_with('play',None)
        assert not a.music_timer
        play=dict(action='play',url=event['url'],minutes=15)
        a.control_music(play)
        old=a.music_timer
        assert 898<=a.remaining()<=900
        a.control_music(play)
        a.pause_music(old)
        command.assert_called_with('play',event['url'])
        a.pause_music(a.music_timer)
        command.assert_called_with('pause')
        assert not a.remaining()
        a.control_music(play)
        a.launch(a.due(plan,datetime.datetime(2026,12,29,7,30)),True)
        command.assert_called_with('pause')
        assert not a.music_timer
    print('Spotify agenda OK')
