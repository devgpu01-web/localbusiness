"""Hardware-locked licensing. The vendor signs (machine id + optional expiry) with a private key
that never ships; the app only holds the public key, so licenses cannot be forged or moved to another PC."""
import base64, datetime, functools, hashlib, json, subprocess, sys, time, uuid
from pathlib import Path
from django.conf import settings

PUBLIC_KEY_B64 = "REPLACE_WITH_YOUR_PUBLIC_KEY"   # paste the output of tools/keygen.py here before building

def _run(cmd):
    try:
        kw = {"creationflags": 0x08000000} if sys.platform == "win32" else {}
        return subprocess.check_output(cmd, stderr=subprocess.DEVNULL, timeout=10, text=True, **kw).strip()
    except Exception: return ""

@functools.lru_cache(maxsize=1)
def machine_id():
    parts = []
    if sys.platform == "win32":
        try:
            import winreg
            k = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography", 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY)
            parts.append(winreg.QueryValueEx(k, "MachineGuid")[0])
        except Exception: pass
        parts.append(_run(["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_BaseBoard).SerialNumber + (Get-CimInstance Win32_BIOS).SerialNumber"]))
    else:
        for p in ("/etc/machine-id", "/var/lib/dbus/machine-id"):
            try: parts.append(Path(p).read_text().strip()); break
            except OSError: pass
    h = hashlib.sha256(("lobby|" + ("|".join(parts) or str(uuid.getnode()))).encode()).hexdigest()[:20].upper()
    return "-".join(h[i:i + 5] for i in range(0, 20, 5))

def verify(text):
    if PUBLIC_KEY_B64.startswith("REPLACE"): return False, "This build has no vendor key. Run tools/keygen.py and rebuild."
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        p64, s64 = text.strip().split(".")
        payload = base64.urlsafe_b64decode(p64 + "=="); sig = base64.urlsafe_b64decode(s64 + "==")
        Ed25519PublicKey.from_public_bytes(base64.b64decode(PUBLIC_KEY_B64)).verify(sig, payload)
        d = json.loads(payload)
    except Exception: return False, "This license key isn't valid. Paste the whole key."
    if d.get("mid") != machine_id(): return False, "This license belongs to a different computer."
    if d.get("exp") and datetime.date.fromisoformat(d["exp"]) < datetime.date.today(): return False, f"This license expired on {d['exp']}."
    return True, d.get("name", "")

def _clock_ok():
    f = Path(settings.DATA_DIR) / ".clock"; now = time.time()
    try: last = float(f.read_text())
    except Exception: last = 0.0
    if now < last - 86400: return False
    if now > last + 30:
        try: f.write_text(str(now))
        except OSError: pass
    return True

_cache = {"t": 0, "v": (True, "")}
def status():
    if not settings.LICENSE_REQUIRED: return True, "dev"
    if time.time() - _cache["t"] < 60: return _cache["v"]
    f = Path(settings.DATA_DIR) / "lobby.lic"
    v = verify(f.read_text()) if f.exists() else (False, "This computer isn't activated yet.")
    if v[0] and not _clock_ok(): v = (False, "The computer clock was set back. Fix the date and time, then reload.")
    _cache.update(t=time.time(), v=v); return v

def install(text):
    ok, msg = verify(text)
    if ok: (Path(settings.DATA_DIR) / "lobby.lic").write_text(text.strip()); _cache["t"] = 0
    return ok, msg
