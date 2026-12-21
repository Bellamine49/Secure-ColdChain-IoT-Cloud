"""Run local checks without network access or credentials."""
import json
from pathlib import Path
import subprocess
import sys

root = Path(__file__).resolve().parent
for name in root.rglob("*.json"):
    if name.parent.name in ("grafana", "nodered"):
        json.loads(name.read_text(encoding="utf8"))
for script, *args in [
    ("cloud/test.py",), ("cloud/subscriber_v3.py", "--test"),
    ("lab/demo.py", "--test"), ("lab/reprise.py", "--test")
]:
    subprocess.run([sys.executable, str(root / script), *args], check=True)
    print("OK", script, flush=True)
