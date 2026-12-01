import os, secrets, sys
from pathlib import Path
BASE_DIR = Path(__file__).resolve().parent.parent
FROZEN = getattr(sys, "frozen", False)                      # True inside the Windows .exe
LOCAL_APP = FROZEN or os.environ.get("LOBBY_LOCAL") == "1"   # runs on the cafe PC, no HTTPS
if os.environ.get("LOBBY_DATA"): DATA_DIR = Path(os.environ["LOBBY_DATA"])
elif FROZEN: DATA_DIR = Path(os.environ.get("APPDATA", Path.home())) / "Lobby"   # data lives outside the exe
else: DATA_DIR = BASE_DIR
DATA_DIR.mkdir(parents=True, exist_ok=True)
LICENSE_REQUIRED = FROZEN or os.environ.get("LOBBY_LICENSE") == "1"
DEBUG = (not FROZEN) and os.environ.get("DEBUG", "1") == "1"

def _secret():
    if os.environ.get("SECRET_KEY"): return os.environ["SECRET_KEY"]
    f = DATA_DIR / "secret.key"
    if not f.exists(): f.write_text(secrets.token_urlsafe(50))
    return f.read_text().strip()
SECRET_KEY = _secret()
ALLOWED_HOSTS = ["*"]   # LAN access for tablets and the TV; every page except /tv-board/ needs a login
OWNER_PIN = os.environ.get("OWNER_PIN", "1234")   # only used until the owner sets a PIN
WHATSAPP_COUNTRY = "91"
INSTALLED_APPS = ["django.contrib.admin","django.contrib.auth","django.contrib.contenttypes","django.contrib.sessions","django.contrib.messages","django.contrib.staticfiles","core"]
MIDDLEWARE = ["core.middleware.LicenseMiddleware","django.middleware.security.SecurityMiddleware","django.contrib.sessions.middleware.SessionMiddleware","django.middleware.common.CommonMiddleware","django.middleware.csrf.CsrfViewMiddleware","django.contrib.auth.middleware.AuthenticationMiddleware","django.contrib.messages.middleware.MessageMiddleware"]
ROOT_URLCONF = "config.urls"
TEMPLATES = [{"BACKEND":"django.template.backends.django.DjangoTemplates","DIRS":[BASE_DIR/"core"/"templates"],"APP_DIRS":True,"OPTIONS":{"context_processors":["django.template.context_processors.request","django.contrib.auth.context_processors.auth","django.contrib.messages.context_processors.messages"]}}]
DATABASES = {"default":{"ENGINE":"django.db.backends.sqlite3","NAME":DATA_DIR/"db.sqlite3","OPTIONS":{"timeout":20}}}
TIME_ZONE = "Asia/Kolkata"; USE_TZ = True
STATIC_URL = "/static/"
LOGIN_URL = "/accounts/login/"; LOGIN_REDIRECT_URL = "/stations/"; LOGOUT_REDIRECT_URL = "/accounts/login/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_PASSWORD_VALIDATORS = [{"NAME":"django.contrib.auth.password_validation.MinimumLengthValidator","OPTIONS":{"min_length":8}},{"NAME":"django.contrib.auth.password_validation.CommonPasswordValidator"}]
SESSION_COOKIE_AGE = 60*60*12; SESSION_COOKIE_HTTPONLY = True; SESSION_COOKIE_SAMESITE = "Lax"; CSRF_COOKIE_SAMESITE = "Lax"
X_FRAME_OPTIONS = "DENY"; SECURE_CONTENT_TYPE_NOSNIFF = True; SECURE_REFERRER_POLICY = "same-origin"
if not DEBUG and not LOCAL_APP:   # only for a public HTTPS deployment
    SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = SECURE_SSL_REDIRECT = True; SECURE_HSTS_SECONDS = 31536000
    ALLOWED_HOSTS = os.environ.get("ALLOWED_HOSTS", "localhost").split(",")
