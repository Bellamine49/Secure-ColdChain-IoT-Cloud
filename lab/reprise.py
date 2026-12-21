"""ColdChain demo. Python 3.9+, standard library only."""
import base64, hashlib, json, os, random, shutil, subprocess, sys, time
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from uuid import uuid4

PROJECT = os.getenv('GOOGLE_CLOUD_PROJECT','')
ACCOUNT = 'coldchain-publisher@' + PROJECT + '.iam.gserviceaccount.com'
URL = 'https://pubsub.googleapis.com/v1/projects/' + PROJECT + '/topics/coldchain-telemetry:publish'
SENSORS = [('S1','warehouse',2),('S2','warehouse',3),('S3','truck',4),('S4','truck',5)]

def lock():
    f = open(Path.home()/'.coldchain-demo.lock','a+b')
    try:
        if os.name == 'nt':
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        raise SystemExit('Demo deja active pour cet utilisateur ou verrou inaccessible.')
    return f

def read_packet():
    import termios
    if not sys.stdin.isatty():
        raise SystemExit('Console interactive requise.')
    old = termios.tcgetattr(0)
    new = old.copy()
    new[3] &= ~(termios.ECHO | termios.ECHONL)
    parts = []
    try:
        termios.tcsetattr(0, termios.TCSAFLUSH, new)
        print('Collez le bloc complet (fin incluse) puis Entree. Saisie masquee.',flush=True)
        while True:
            s = input().strip()
            if s == 'FIN':
                break
            if not s:
                print('Bloc incomplet ? Ctrl+C pour annuler.',flush=True)
            else:
                parts.append(s)
    finally:
        termios.tcsetattr(0, termios.TCSAFLUSH, old)
    packet = ''.join(parts)
    digest, token = packet[:64], packet[64:]
    if not token or hashlib.sha256(token.encode()).hexdigest() != digest:
        raise SystemExit('Collage incomplet ou modifie. Aucun envoi. Recommencez avec le bloc entier.')
    return token

def auth():
    if not PROJECT: raise SystemExit('Set GOOGLE_CLOUD_PROJECT')
    cli = shutil.which('gcloud.cmd' if os.name == 'nt' else 'gcloud')
    if cli and '--paste' not in sys.argv:
        cp = subprocess.run([cli,'auth','print-access-token','--lifetime=600s',
                             '--impersonate-service-account='+ACCOUNT],
                            capture_output=True,text=True,timeout=40)
        if cp.returncode or not cp.stdout.strip():
            raise SystemExit('Echec gcloud. Verifiez le compte actif et le droit de generer un jeton.')
        return cp.stdout.strip()
    if os.name == 'nt':
        raise SystemExit('Ouvrez Google Cloud SDK Shell et verifiez gcloud auth list.')
    return read_packet()

import argparse, sqlite3, threading, tempfile
from datetime import timedelta
from urllib.error import HTTPError

DB=Path(__file__).resolve().with_name('reprise.sqlite3')
SOURCE='eve-ng-reprise'
def connect(path):
    db=sqlite3.connect(path,timeout=10)
    db.execute('CREATE TABLE IF NOT EXISTS q(id TEXT PRIMARY KEY, payload TEXT NOT NULL, sent INTEGER DEFAULT 0)')
    return db

def cycle(db,run,n,now):
    rows=[]
    for sensor,site,low in SENSORS:
        door=int(sensor=='S2' and 3<=n<=5)
        motion=int(door or (sensor=='S4' and 5<=n<=7))
        temp=round(random.uniform(low,low+2),2)
        if sensor=='S4' and 12<=n<16:
            temp=11.5
        row=dict(sensor=sensor,site=site,door=door,motion=motion,seq=n+1,
                 event_id=f'{run}-{n+1:02}-{sensor}',timestamp=now.isoformat(),
                 temperature=temp,humidity=random.randint(60,78),unit='C',
                 source=SOURCE,simulated=True)
        rows.append(row)
    with db:
        db.executemany('INSERT INTO q(id,payload) VALUES(?,?)',[(r['event_id'],json.dumps(r)) for r in rows])
    return rows

def pending(db):
    return db.execute('SELECT COUNT(*) FROM q WHERE sent=0').fetchone()[0]

def deliver(db,send):
    batch=db.execute('SELECT id,payload FROM q WHERE sent=0 ORDER BY rowid LIMIT 100').fetchall()
    if not batch:return 0
    if send([p for _,p in batch])!=len(batch):
        raise ValueError('Accuse incomplet')
    with db:
        db.executemany('UPDATE q SET sent=1 WHERE id=?',[(k,) for k,_ in batch])
    return len(batch)

def publish(payloads,token):
    body={'messages':[{'data':base64.b64encode(p.encode()).decode()} for p in payloads]}
    req=Request(URL,data=json.dumps(body).encode(),headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'})
    with urlopen(req,timeout=6) as r:
        return len(json.load(r).get('messageIds',[]))

def test():
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'test.db'
        db=connect(path)
        expected=[]; got=[]
        def send(batch):
            got.extend(json.loads(p) for p in batch)
            return len(batch)
        start=datetime.now(timezone.utc)
        for n in range(36):
            expected.extend(cycle(db,'TEST',n,start+timedelta(seconds=5*n)))
            if 9<=n<21:
                try:deliver(db,lambda b:0)
                except ValueError:pass
                if n==20:
                    db.close(); db=connect(path)
                    assert pending(db)==48
                    print('Coupure simulee 60 s | 48 en attente apres reouverture SQLite')
                    deliver(db,send)
            else:deliver(db,send)
        assert got==expected and len(got)==len({r['event_id'] for r in got})==144 and pending(db)==0
        db.close()
        print('TEST LOCAL OK | 144/144 | horodatages conserves | attente 0 | aucun envoi Internet')

def main():
    parser=argparse.ArgumentParser()
    mode=parser.add_mutually_exclusive_group(required=True)
    for m in ['test','demo','live','drain','status']:mode.add_argument('--'+m,action='store_true')
    parser.add_argument('--paste',action='store_true')
    args=parser.parse_args()
    if args.test:return test()
    if args.status:
        if not DB.exists():return print('Aucune file')
        with connect(DB) as db:print('En attente',pending(db))
        return
    guard=lock()
    db=connect(DB)
    if args.demo or args.live:
        if pending(db):raise SystemExit('File non vide : utiliser --drain avant une nouvelle demo.')
    elif not pending(db):return print('File vide')
    token=auth()
    run='EVE-'+uuid4().hex[:12]
    print('Session',run,'| source',SOURCE,flush=True)
    stop=threading.Event(); pause=threading.Event(); error=threading.Event()
    def worker():
        out=connect(DB)
        try:
            while not stop.is_set():
                if pause.is_set():
                    stop.wait(.2);continue
                try:
                    count=deliver(out,lambda batch:publish(batch,token))
                    if count:print('Pub/Sub confirme',count,'| attente',pending(out),flush=True)
                    else:stop.wait(.2)
                except HTTPError as e:
                    print('HTTP',e.code,'| mesures conservees',flush=True)
                    if e.code in (400,401,403,404):
                        error.set();break
                    stop.wait(3)
                except (OSError,ValueError,ConnectionError) as e:
                    print('Envoi a reprendre',type(e).__name__,flush=True)
                    stop.wait(3)
        finally:
            out.close()
    thread=threading.Thread(target=worker,daemon=True);thread.start()
    try:
        start=time.monotonic()
        for n in range(0 if args.drain else 36):
            time.sleep(max(0,start+5*n-time.monotonic()))
            if args.demo and n==9:
                pause.set();print('PAUSE SIMULEE DU PUBLISHER pendant 60 s',flush=True)
            if args.demo and n==21:
                print('REPRISE | attente',pending(db),flush=True);pause.clear()
            rows=cycle(db,run,n,datetime.now(timezone.utc))
            print(f'{n*5:3}s | seq {n+1:02} | S4 {rows[-1]["temperature"]} C | mouvement S4 {rows[-1]["motion"]} | attente {pending(db)}',flush=True)
        deadline=time.monotonic()+(60 if args.drain else max(0,180-(time.monotonic()-start)))
        while time.monotonic()<deadline and thread.is_alive() and (not args.drain or pending(db)):time.sleep(.2)
    finally:
        stop.set();thread.join(8)
        left=pending(db)
        print('En attente',left,'| relancer avec --drain pour reprendre' if left else '| file vide')
        db.close()
    if left or error.is_set():raise SystemExit(1)
if __name__=='__main__':
    try:main()
    except KeyboardInterrupt:print('Arret manuel. Les mesures validees restent dans SQLite.')
