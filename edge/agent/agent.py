"""Passerelle entrepot (BUFFER=0) et EDGE-TRUCK (BUFFER=1, store-and-forward SQLite)."""
import hashlib, hmac, json, os, socket, sqlite3, threading, time
import paho.mqtt.client as mqtt

NAME = os.getenv("NAME", "agent")
HOST = os.getenv("MOTE_HOST", "cooja")
PORTS = [int(p) for p in os.getenv("MOTE_PORTS", "60001").split(",")]
BUFFER = os.getenv("BUFFER", "0") == "1"
KEY = os.getenv("HMAC_KEY", "").encode()
if not KEY: raise SystemExit("Set HMAC_KEY")
STATUS = f"coldchain/status/{NAME}"
connected, db_lock = threading.Event(), threading.Lock()

db = None
if BUFFER:
    db = sqlite3.connect("/data/buffer.db", check_same_thread=False)
    db.execute("CREATE TABLE IF NOT EXISTS msgs(id TEXT PRIMARY KEY, topic TEXT,"
               " payload TEXT, sent INTEGER DEFAULT 0)")
    db.commit()

def on_connect(c, u, flags, rc, props=None):
    if rc == 0:
        connected.set()
        c.publish(STATUS, "online", qos=1, retain=True)
        print(f"[{NAME}] connecte au broker")
    else:
        print(f"[{NAME}] connexion refusee : {rc}")

def on_disconnect(c, u, flags, rc, props=None):
    connected.clear()
    print(f"[{NAME}] deconnecte ({rc})")

client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=NAME)
client.username_pw_set(os.getenv("MQTT_USER"), os.getenv("MQTT_PASS"))
client.will_set(STATUS, "offline", qos=1, retain=True)          # LWT
if os.getenv("MQTT_TLS") == "1":
    client.tls_set(ca_certs="/certs/ca.crt")
client.on_connect, client.on_disconnect = on_connect, on_disconnect
client.reconnect_delay_set(1, 5)
client.connect_async(os.getenv("MQTT_HOST", "mosquitto"),
                     int(os.getenv("MQTT_PORT", "1883")), keepalive=10)
client.loop_start()

def sign(d):
    base = f"{d['id']}|{d['sensor']}|{d['site']}|{d['seq']}|{float(d['temp']):.1f}|{d['ts']}"
    return hmac.new(KEY, base.encode(), hashlib.sha256).hexdigest()

def handle(line):
    try:
        d = json.loads(line)
        d["ts"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        d["via"] = NAME
        d["id"] = f"{d['sensor']}-{d['seq']}-{d['ts']}"
        d["sig"] = sign(d)
        topic = f"coldchain/{d['site']}/temperature/{d['sensor']}"
    except (ValueError, KeyError, TypeError):
        return
    payload = json.dumps(d)
    if BUFFER:
        with db_lock:
            db.execute("INSERT OR IGNORE INTO msgs(id,topic,payload) VALUES (?,?,?)",
                       (d["id"], topic, payload)); db.commit()
    elif connected.is_set():
        client.publish(topic, payload, qos=1)

def forwarder():                     # store-and-forward, confirme par PUBACK (QoS 1)
    inflight = {}
    while True:
        for mid_, info in list(inflight.items()):
            if info.is_published():
                with db_lock:
                    db.execute("UPDATE msgs SET sent=1 WHERE id=?", (mid_,)); db.commit()
                del inflight[mid_]
        if not connected.is_set():
            inflight.clear()         # sera renvoye apres reconnexion
        else:
            with db_lock:
                rows = db.execute("SELECT id,topic,payload FROM msgs WHERE sent=0"
                                  " ORDER BY rowid LIMIT 100").fetchall()
            for mid_, topic, payload in rows:
                if mid_ not in inflight:
                    inflight[mid_] = client.publish(topic, payload, qos=1)
        time.sleep(1)

def read_mote(port):
    while True:
        try:
            with socket.create_connection((HOST, port), timeout=10) as s:
                print(f"[{NAME}] mote {HOST}:{port} connecte")
                s.settimeout(None); buf = b""
                while (chunk := s.recv(1024)):
                    buf += chunk
                    while b"\n" in buf:
                        line, buf = buf.split(b"\n", 1)
                        if line.strip().startswith(b"{"):
                            handle(line.decode(errors="ignore").strip())
        except OSError:
            time.sleep(3)

if BUFFER: threading.Thread(target=forwarder, daemon=True).start()
for p in PORTS: threading.Thread(target=read_mote, args=(p,), daemon=True).start()
while True: time.sleep(60)
