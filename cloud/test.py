from publisher import normalize,connect,ingest,deliver,Path
from subscriber_v3 import parse
import json,tempfile,types
def receive(d):
    return parse(types.SimpleNamespace(data=json.dumps(d).encode()))[1]
m=dict(sensor='S4',site='truck',id='test',ts='2026-12-12T10:00:00Z',temp=5,hum=65,door=0,seq=0,via='edge-truck')
old=normalize(json.dumps(m))
assert 'motion' not in receive(old)
for call in [lambda:normalize(json.dumps(dict(m,motion=2))),lambda:receive(dict(old,motion=2))]:
    try:call()
    except ValueError:continue
    raise AssertionError()
with tempfile.TemporaryDirectory() as t:
    f=Path(t)/'log';f.touch();p=Path(t)/'state';db=connect(p,f)
    data=[dict(m,id='S4-'+str(i),seq=i,motion=i%2,ts=f'2026-12-12T10:00:{i*5:02}Z') for i in range(12)]
    f.write_text(''.join(json.dumps(x)+'\n' for x in data+data))
    ingest(db,f)
    try:deliver(db,lambda _: (_ for _ in ()).throw(ConnectionError()))
    except ConnectionError:pass
    db.close();db=connect(p,f);out=[]
    deliver(db,lambda b:out.append(json.loads(b)) or 'mock')
    assert len(out)==12 and {d['event_id'] for d in out}=={d['id'] for d in data}
    for d in out:
        assert receive(d)['motion']==data[d['seq']]['motion'] and d['timestamp'].startswith(data[d['seq']]['ts'][:-1])
print('OK 12/12, reprise locale et mouvement')
