import os,tempfile,datetime
with tempfile.TemporaryDirectory() as home:
    os.environ['HOME']=home
    import agenda as a
    e=dict(kind='radio',d=0,at='07:00',title='',url='',text='',minutes=30)
    x=dict(on=True,day=1,events=[e],rev=0)
    a.validate(x)
    assert a.due(x,datetime.datetime(2026,12,28,7,0))==e
    assert not a.due(x,datetime.datetime(2026,12,28,6,59))
    assert not a.due(x,datetime.datetime(2026,12,29,7,0))
    try: a.validate(dict(x,events=[e,e]))
    except ValueError: pass
    else: raise AssertionError('duplicate')
    a.state=x
    a.advance(dict(day=1,scheduled=False),{1:0,2:0},1)
    assert a.state['day']==1
    a.advance(dict(day=1,scheduled=True),{1:0,2:0},1)
    assert a.state['day']==2
    assert a.private('192.168.1.1') and not a.private('8.8.8.8')
    print('Agenda OK')
