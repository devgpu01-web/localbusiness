"""Windows launcher: starts Lobby offline on this PC, opens the browser, shows LAN addresses for tablets and the TV."""
import mimetypes, os, socket, sys, threading, time, webbrowser
from pathlib import Path
from wsgiref.util import FileWrapper
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django; django.setup()
from django.conf import settings
from django.core.management import call_command
from django.core.wsgi import get_wsgi_application

PORT = int(os.environ.get("LOBBY_PORT", 8000))

def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try: s.connect(("10.255.255.255", 1)); return s.getsockname()[0]
    except OSError: return "127.0.0.1"
    finally: s.close()

class Static:
    def __init__(self, app): self.app = app; self.root = (settings.BASE_DIR / "core" / "static").resolve()
    def __call__(self, env, start):
        p = env.get("PATH_INFO", "")
        if p.startswith("/static/"):
            f = (self.root / p[8:]).resolve()
            if self.root in f.parents and f.is_file():
                start("200 OK", [("Content-Type", mimetypes.guess_type(str(f))[0] or "application/octet-stream"), ("Content-Length", str(f.stat().st_size)), ("Cache-Control", "max-age=3600")])
                return FileWrapper(open(f, "rb"))
            start("404 Not Found", [("Content-Type", "text/plain")]); return [b"Not found"]
        return self.app(env, start)

def housekeeping():
    from core import exports
    while True:
        for fn in (exports.auto_export_previous_month, exports.backup_db):
            try: fn()
            except Exception as e: print("housekeeping:", e)
        time.sleep(6 * 3600)

def main():
    try:   # already running? just open it
        socket.create_connection(("127.0.0.1", PORT), timeout=1).close(); webbrowser.open(f"http://127.0.0.1:{PORT}/"); return
    except OSError: pass
    call_command("migrate", interactive=False, verbosity=0)
    from core.models import Station
    if not Station.objects.exists(): call_command("seed", no_users=True)
    threading.Thread(target=housekeeping, daemon=True).start()
    ip = lan_ip()
    print(f"\n  Lobby is running. Keep this window open.\n  This PC:        http://127.0.0.1:{PORT}/\n  Tablets/phones: http://{ip}:{PORT}/\n  Lounge TV:      http://{ip}:{PORT}/tv-board/\n  Data folder:    {settings.DATA_DIR}\n")
    threading.Timer(1.5, lambda: webbrowser.open(f"http://127.0.0.1:{PORT}/")).start()
    from waitress import serve
    serve(Static(get_wsgi_application()), host="0.0.0.0", port=PORT, threads=8)

if __name__ == "__main__": main()
