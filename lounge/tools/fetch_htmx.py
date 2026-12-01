"""Run once with internet. Downloads htmx into the app so it works fully offline."""
import urllib.request, pathlib
d = pathlib.Path(__file__).resolve().parent.parent / "core" / "static" / "js" / "htmx.min.js"
urllib.request.urlretrieve("https://unpkg.com/htmx.org@2.0.4/dist/htmx.min.js", d); print("saved", d)
