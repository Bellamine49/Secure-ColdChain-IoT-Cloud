"""ColdChain - Python 3.10+. Test hors ligne avec --test."""
import os
import argparse
import hashlib
import json
import math
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PROJECT = os.getenv("GOOGLE_CLOUD_PROJECT")
SUB = "coldchain-telemetry-sub"
ORG, BUCKET = "coldchain", "telemetry"

def number(x):
    if isinstance(x, bool):
        raise ValueError("boolean")
    v = float(x)
    if not math.isfinite(v):
        raise ValueError("non finite")
    return v

def label(x):
    if not isinstance(x, str) or not x.strip() or not x.isprintable() or len(x)>256:
        raise ValueError("invalid text")
    return x

def parse(msg):
    d = json.loads(msg.data)
    if not isinstance(d, dict):
        raise ValueError("object expected")
    tags = dict(sensor=label(d["sensor"]), site=label(d["site"]),
                source=label(d.get("source","unknown")), unit=label(d.get("unit","C")))
    eid = d.get("event_id") or msg.message_id
    if type(eid) not in (str,int):
        raise ValueError("event_id")
    fields = dict(value=number(d["temperature"]), event_id=label(str(eid)))
    ts = d.get("timestamp")
    stamp = datetime.fromisoformat(label(ts).replace("Z","+00:00")) if ts else msg.publish_time
    if stamp is None or stamp.utcoffset() is None:
        raise ValueError("missing timezone")
    if isinstance(d.get("simulated"),bool):
        fields["simulated"] = d["simulated"]
    if "humidity" in d:
        h = number(d["humidity"])
        if not 0 <= h <= 100:
            raise ValueError("humidity")
        fields["humidity"] = h
    if "door" in d:
        if type(d["door"]) not in (bool,int) or d["door"] not in (0,1):
            raise ValueError("door")
        fields["door"] = int(d["door"])
    if "motion" in d:
        if type(d["motion"]) not in (int,bool) or d["motion"] not in (0,1):
            raise ValueError("motion")
        fields["motion"] = int(d["motion"])
    if "seq" in d:
        if type(d["seq"]) is not int or not 0 <= d["seq"] < 2**63:
            raise ValueError("seq")
        fields["seq"] = d["seq"]
    return tags,fields,stamp.astimezone(timezone.utc)

def point(row):
    from influxdb_client import Point
    tags,fields,stamp = row
    p = Point("temperature")
    for k,v in tags.items():
        p.tag(k,v)
    for k,v in fields.items():
        p.field(k,v)
    return p.time(stamp)

class Receiver:
    def __init__(self, path, write):
        self.db = sqlite3.connect(path,check_same_thread=False)
        self.lock = threading.Lock()
        self.write = write
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS seen(k TEXT PRIMARY KEY, t INTEGER);
        CREATE INDEX IF NOT EXISTS seen_time ON seen(t);
        CREATE TABLE IF NOT EXISTS rejected(mid TEXT PRIMARY KEY, body BLOB, reason TEXT);
        """)

    def handle(self,msg):
        try:
            row = parse(msg)
        except (ValueError,KeyError,TypeError,OverflowError,RecursionError) as e:
            with self.lock,self.db:
                self.db.execute("INSERT OR IGNORE INTO rejected VALUES(?,?,?)",
                                (msg.message_id,msg.data,type(e).__name__))
            print("REJET local",msg.message_id,type(e).__name__,flush=True)
            return
        tags,fields,_ = row
        key = hashlib.sha256(json.dumps([tags,fields["event_id"]],sort_keys=True).encode()).hexdigest()
        with self.lock,self.db:
            self.db.execute("DELETE FROM seen WHERE t < strftime('%s','now') - 604800")
            if self.db.execute("SELECT 1 FROM seen WHERE k=?",(key,)).fetchone():
                print("DOUBLON",fields["event_id"],flush=True)
                return
            self.write(row)
            self.db.execute("INSERT INTO seen VALUES(?,strftime('%s','now'))",(key,))
        print("INFLUX OK",fields["event_id"],tags["sensor"],fields,flush=True)

    def callback(self,msg):
        try:
            self.handle(msg)
        except Exception as e:
            print("NACK",msg.message_id,type(e).__name__,flush=True)
            msg.nack()
        else:
            msg.ack()

def test():
    from unittest.mock import Mock
    now = datetime.now(timezone.utc)
    def msg(d,mid):
        return Mock(data=json.dumps(d).encode(),message_id=mid,publish_time=now)
    out=[]
    r=Receiver(":memory:",out.append)
    old=dict(sensor="S1",site="warehouse",temperature=4.2,simulated=True)
    new=dict(sensor="S4",site="truck",temperature=11.5,source="cooja-edge-truck",
             humidity=61,door=1,seq=228,event_id="S4-228",timestamp="2026-12-12T12:00:00Z")
    for i,d in enumerate([old,new,new,dict(new,humidity=110),dict(new,door=2),dict(new,seq=-1)]):
        m=msg(d,str(i))
        r.callback(m)
        m.ack.assert_called_once()
    assert len(out)==2 and out[0][2]==now and out[0][1]==dict(value=4.2,simulated=True,event_id="0")
    assert out[1][1]==dict(value=11.5,humidity=61.0,door=1,seq=228,event_id="S4-228")
    assert out[1][2].hour==12 and r.db.execute("SELECT count(*) FROM rejected").fetchone()[0]==3
    r.write=Mock(side_effect=OSError())
    m=msg(old,"retry")
    r.callback(m)
    m.nack.assert_called_once()
    m.ack.assert_not_called()
    r.write=out.append
    r.callback(m)
    m.ack.assert_called_once()
    assert len(out)==3
    try:
        import influxdb_client
    except ImportError:
        print("Client InfluxDB absent, serialisation ignoree")
    else:
        for row in out[:2]:
            print(point(row).to_line_protocol())
    r.db.close()
    print("TEST LOCAL OK - aucun envoi, REJET et NACK simules")

def run():
    if not PROJECT: raise SystemExit("Set GOOGLE_CLOUD_PROJECT")
    import os
    from google.cloud import pubsub_v1
    from influxdb_client import InfluxDBClient
    from influxdb_client.client.write_api import SYNCHRONOUS
    os.umask(0o077)
    token=(ROOT/".influx_token").read_text().strip()
    if not token:
        raise RuntimeError("Token vide")
    with InfluxDBClient(url="http://localhost:8086",token=token,org=ORG) as client:
        if not client.ping():
            raise RuntimeError("InfluxDB inaccessible")
        with client.write_api(write_options=SYNCHRONOUS) as api:
            r=Receiver(ROOT/"subscriber_v2.sqlite3",lambda row: api.write(bucket=BUCKET,org=ORG,record=point(row)))
            with pubsub_v1.SubscriberClient() as sub:
                future=sub.subscribe(sub.subscription_path(PROJECT,SUB),callback=r.callback,
                                     await_callbacks_on_shutdown=True)
                print("ColdChain V3",SUB,flush=True)
                try:
                    future.result()
                except KeyboardInterrupt:
                    future.cancel()
                    future.result()
                finally:
                    r.db.close()

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--test",action="store_true")
    test() if parser.parse_args().test else run()
