"""One JSON object per line, after validation in Node-RED."""
import os
import datetime as dt
import json
import math
import sqlite3
import sys
import time
from pathlib import Path

TOPIC = "projects/{}/topics/coldchain-telemetry".format(os.getenv("GOOGLE_CLOUD_PROJECT",""))
LOG = Path("/input/measures.log")

def normalize(raw):
    m = json.loads(raw)
    site = {"S1":"warehouse","S2":"warehouse","S3":"truck","S4":"truck"}[m["sensor"]]
    if m["site"] != site or not isinstance(m["id"],str) or not m["id"].strip():
        raise ValueError("site/id")
    stamp = dt.datetime.fromisoformat(m["ts"].replace("Z","+00:00"))
    if stamp.utcoffset() is None:
        raise ValueError("timezone")
    for key in ("temp","hum"):
        if type(m[key]) not in (int,float) or not math.isfinite(m[key]):
            raise ValueError(key)
    if not 0 <= m["hum"] <= 100 or m["door"] not in (0,1):
        raise ValueError("hum/door")
    if "motion" in m:
        if type(m["motion"]) not in (int,bool) or m["motion"] not in (0,1):
            raise ValueError("motion")
    return dict(event_id=m["id"], sensor=m["sensor"], site=site,
                timestamp=stamp.isoformat(), temperature=float(m["temp"]),
                humidity=m["hum"], door=int(m["door"]), source="cooja-"+m["via"],
                seq=m["seq"], **({"motion": int(m["motion"])} if "motion" in m else {}))

def connect(path, log):
    db = sqlite3.connect(path)
    with db:
        db.execute("CREATE TABLE IF NOT EXISTS cursor_state(id INTEGER PRIMARY KEY,pos INTEGER)")
        db.execute("CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY, body TEXT, sent REAL)")
        db.execute("INSERT OR IGNORE INTO cursor_state VALUES(1,?)",(log.stat().st_size,))
    return db

def ingest(db, log):
    pos = db.execute("SELECT pos FROM cursor_state").fetchone()[0]
    if log.stat().st_size < pos:
        raise RuntimeError("Journal tronqué. Vérifier le volume avant reprise.")
    with log.open("rb") as f:
        f.seek(pos)
        for _ in range(100):
            raw = f.readline(65537)
            if len(raw)>65536:
                raise ValueError("ligne trop longue")
            if not raw.endswith(b"\n"):
                return
            m = normalize(raw)
            with db:
                db.execute("INSERT OR IGNORE INTO events VALUES(?,?,NULL)",
                           (m["event_id"],json.dumps(m,allow_nan=False)))
                db.execute("UPDATE cursor_state SET pos=?",(f.tell(),))

def deliver(db, send):
    for key,body in db.execute("SELECT id,body FROM events WHERE sent IS NULL ORDER BY rowid LIMIT 50").fetchall():
        mid = send(body.encode())
        with db:
            db.execute("UPDATE events SET sent=?,body=NULL WHERE id=?",(time.time(),key))
        print("OK",key,"Pub/Sub",mid)
    with db:
        db.execute("DELETE FROM events WHERE sent < ?",(time.time()-604800,))

def main():
    if not os.getenv("GOOGLE_CLOUD_PROJECT"): sys.exit("Set GOOGLE_CLOUD_PROJECT")
    from google.cloud import pubsub_v1
    client = pubsub_v1.PublisherClient()
    db = connect("/state/queue.db",LOG)
    print("Lecture des nouvelles lignes ou reprise du curseur",TOPIC)
    delay = 1
    while True:
        try:
            ingest(db,LOG)
            deliver(db,lambda data: client.publish(TOPIC,data).result(timeout=60))
            delay = 1
        except Exception as exc:
            print("Échec",type(exc).__name__,"curseur",db.execute("SELECT pos FROM cursor_state").fetchone()[0],
                  "Vérifier JSON, accès fichier, ADC, IAM et réseau")
            delay = min(60,delay*2)
        time.sleep(delay)

if __name__ == "__main__":
    if sys.argv[1:] == ["--check"]:
        print(json.dumps(normalize(sys.stdin.buffer.read()),indent=2))
    elif len(sys.argv)==1:
        main()
    else:
        sys.exit("Option attendue --check")
