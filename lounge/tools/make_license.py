"""VENDOR ONLY. python tools/make_license.py <MACHINE-ID> --name "Cafe Name" [--months 12]"""
import argparse, base64, datetime, json
from cryptography.hazmat.primitives.serialization import load_pem_private_key
a = argparse.ArgumentParser(); a.add_argument("mid"); a.add_argument("--name", default=""); a.add_argument("--months", type=int); a.add_argument("--key", default="vendor_private.pem"); a = a.parse_args()
exp = (datetime.date.today() + datetime.timedelta(days=30 * a.months)).isoformat() if a.months else None
payload = json.dumps({"mid": a.mid.strip().upper(), "name": a.name, "exp": exp}, separators=(",", ":")).encode()
sig = load_pem_private_key(open(a.key, "rb").read(), None).sign(payload); b = lambda x: base64.urlsafe_b64encode(x).decode().rstrip("=")
print(b(payload) + "." + b(sig))
