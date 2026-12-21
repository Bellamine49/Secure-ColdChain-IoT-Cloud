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

def measures(t,source):
    stamp = datetime.now(timezone.utc).isoformat()
    for sensor,site,low in SENSORS:
        if sensor == 'S4' and 45 <= t < 75:
            low = 10
        yield dict(event_id=str(uuid4()),timestamp=stamp,sensor=sensor,site=site,
                   temperature=round(random.uniform(low,low+2),2),unit='C',
                   source=source,simulated=True)

def publish(rows,token):
    data = {'messages':[{'data':base64.b64encode(json.dumps(row).encode()).decode()} for row in rows]}
    req = Request(URL, data=json.dumps(data).encode(),headers={
        'Authorization':'Bearer '+token,'Content-Type':'application/json'})
    with urlopen(req,timeout=8) as r:
        if len(json.load(r).get('messageIds',[])) != len(rows):
            raise SystemExit('Confirmation Pub/Sub incomplete.')

def main():
    source = 'windows-simulator' if os.name=='nt' else 'eve-ng-simulator'
    test = '--test' in sys.argv
    if not test and sys.argv[1:] != ["--live"]: raise SystemExit("Use --test or --live")
    with lock():
        token = None if test else auth()
        print('TEST LOCAL' if test else 'ColdChain | '+source,flush=True)
        start = time.monotonic()
        for t in range(0,180,5):
            if not test:
                time.sleep(max(0,start+t-time.monotonic()))
            rows = list(measures(t,source))
            if not test:
                publish(rows,token)
            state = 'ALERTE S4' if rows[-1]['temperature'] > 8 else 'NORMAL'
            print('%3ds | %s | %s'%(t,state,'  '.join('%s %.2f C'%(r['sensor'],r['temperature']) for r in rows)),flush=True)
        if not test:
            time.sleep(max(0,start+180-time.monotonic()))
        print('Fin des 3 minutes. Simulation arretee.')

if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print('Simulation arretee.')
    except HTTPError as e:
        sys.exit({401:'Jeton invalide ou expire. Relancez la demo.',403:'Publication refusee. Verifiez le role Pub/Sub Publisher.',404:'Topic introuvable.'}.get(e.code,'Erreur HTTP '+str(e.code)))
    except (URLError, TimeoutError, subprocess.TimeoutExpired, OSError) as e:
        sys.exit('Erreur reseau ou systeme : '+str(e))
    except (ValueError,EOFError):
        sys.exit('Entree ou reponse invalide. Relancez la demo.')
