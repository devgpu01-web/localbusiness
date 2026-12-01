import hmac, re
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from functools import wraps
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count, Max, Q, Sum
from django.http import HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST
from . import license as lic, whatsapp_service as wa
from .models import *

# ---------- helpers ----------
def clean_phone(raw):
    d = "".join(c for c in (raw or "") if c.isdigit())[-10:]
    return d if re.match(r"^[6-9]\d{9}$", d) else None

def dec(v, allow_zero=True):
    try: x = Decimal(str(v or "0").strip())
    except InvalidOperation: raise ValueError("Enter a valid amount")
    if x < 0 or (x == 0 and not allow_zero): raise ValueError("Enter a valid amount")
    return x.quantize(Decimal("0.01"))

def owner_required(f):
    @login_required
    @wraps(f)
    def w(request, *a, **k):
        if not request.user.is_superuser: return HttpResponseForbidden("Owner only")
        return f(request, *a, **k)
    return w

def audit(request, station, action, old="", new="", reason=""):
    AuditLog.objects.create(user=request.user, station=station, action=action, old_value=str(old)[:120], new_value=str(new)[:120], reason=str(reason)[:200])

def check_pin(pin):
    s = AppSetting.objects.filter(key="owner_pin").first()
    return check_password(pin, s.value) if s else hmac.compare_digest(pin, settings.OWNER_PIN)

def pin_gate(request, station, action):
    """None if allowed. Owners skip it; staff need the PIN; 5 wrong tries lock them out for 10 minutes."""
    if request.user.is_superuser: return None
    key = f"pinfail:{request.user.pk}"; n = cache.get(key, 0)
    if n >= 5: return HttpResponse("Too many wrong PINs. Try again in 10 minutes.", status=429)
    if check_pin(request.POST.get("pin", "")): cache.delete(key); return None
    cache.set(key, n + 1, 600); audit(request, station, "PIN_FAILED", reason=action)
    return HttpResponse("Wrong PIN", status=403)

def back(request, name, msg=None, err=False, **kw):
    if msg: (messages.error if err else messages.success)(request, msg)
    return redirect(name, **kw)

# ---------- stations ----------
def home(request): return redirect("stations")

def grid_ctx():
    rules = {}
    for p in PricingRule.objects.order_by("players"): rules.setdefault(p.kind, {})[p.players] = p.hourly_rate
    zones = []
    for kind, label in KINDS:
        sts = list(Station.objects.filter(kind=kind, active=True).order_by("code"))
        for s in sts: s.cur = s.current_session
        zones.append({"label": label, "kind": kind, "stations": sts, "rates": rules.get(kind, {})})
    allst = [s for z in zones for s in z["stations"]]
    stats = {"total": len(allst), "running": sum(1 for s in allst if s.cur), "free": sum(1 for s in allst if not s.cur)}
    return {"zones": zones, "now": timezone.now(), "stats": stats}

@login_required
def stations(request):
    return render(request, "core/stations.html", {"snacks": SnackItem.objects.filter(active=True), "gamer_list": GamerWallet.objects.all()[:500], **grid_ctx()})

@login_required
def grid(request): return render(request, "core/_grid.html", {"snacks": SnackItem.objects.filter(active=True), **grid_ctx()})

@login_required
@require_POST
def start(request, pk):
    st = get_object_or_404(Station, pk=pk, active=True)
    if st.current_session: return HttpResponse("That station is already running", status=409)
    try: players = int(request.POST.get("players", 1)); minutes = int(request.POST.get("minutes", 60))
    except ValueError: return HttpResponse("Bad input", status=400)
    mode = request.POST.get("mode", "FIXED")
    if mode not in ("FIXED", "OPEN") or minutes not in (30, 60, 90, 120): return HttpResponse("Bad input", status=400)
    rule = PricingRule.objects.filter(kind=st.kind, players=players).first()
    if not rule: return HttpResponse("No rate set for that player count", status=400)
    gamer = None; raw = request.POST.get("phone", "").strip()
    if raw:
        phone = clean_phone(raw)
        if not phone: return HttpResponse("Enter a valid 10-digit mobile number", status=400)
        name = request.POST.get("name", "").strip()[:60]
        gamer, _ = GamerWallet.objects.get_or_create(phone=phone, defaults={"name": name})
        if name and not gamer.name: gamer.name = name; gamer.save(update_fields=["name"])
    now = timezone.now()
    GamingSession.objects.create(station=st, mode=mode, players=players, hourly_rate=rule.hourly_rate, started_at=now,
        expected_end_at=now + timedelta(minutes=minutes) if mode == "FIXED" else None, wallet=gamer)
    return grid(request)

@login_required
@require_POST
def extend(request, pk):
    s = get_object_or_404(GamingSession, pk=pk, status="running", mode="FIXED")
    s.expected_end_at += timedelta(minutes=60 if request.POST.get("m") == "60" else 30)   # extend only, never reduce
    s.save(update_fields=["expected_end_at"]); return grid(request)

@login_required
@require_POST
def add_snack(request, pk):
    s = get_object_or_404(GamingSession, pk=pk, status="running")
    item = get_object_or_404(SnackItem, pk=request.POST.get("item"), active=True)
    try: qty = int(request.POST.get("qty", 1))
    except ValueError: return HttpResponse("Bad quantity", status=400)
    if not 1 <= qty <= 20: return HttpResponse("Quantity must be 1 to 20", status=400)
    row, _ = SessionSnack.objects.get_or_create(session=s, item=item, defaults={"qty": 0}); row.qty += qty; row.save()
    return grid(request)

@login_required
@require_POST
def cancel(request, pk):
    s = get_object_or_404(GamingSession, pk=pk, status="running")
    reason = request.POST.get("reason", "").strip()
    if not reason: return HttpResponse("Add a reason", status=400)
    blocked = pin_gate(request, s.station.code, "cancel")
    if blocked: return blocked
    old = f"{s.billed_minutes()}m"; s.status = "cancelled"; s.ended_at = timezone.now(); s.save()
    audit(request, s.station.code, "CANCEL", old=old, new="0", reason=reason)
    return grid(request)

@login_required
@require_POST
def adjust(request, pk):
    """Edit billed minutes or apply a discount. Owner, or staff with the Owner PIN. Always audited."""
    s = get_object_or_404(GamingSession, pk=pk, status="running"); P = request.POST
    reason = P.get("reason", "").strip()
    if not reason: return back(request, "checkout", "Add a reason for the change", True, pk=pk)
    blocked = pin_gate(request, s.station.code, "adjust")
    if blocked: return back(request, "checkout", blocked.content.decode(), True, pk=pk)
    try:
        if P.get("minutes"):
            m = int(P["minutes"])
            if m < 1: raise ValueError
            audit(request, s.station.code, "EDIT_MINUTES", s.billed_minutes(), m, reason); s.minutes_override = m
        if P.get("discount"):
            d = dec(P["discount"])
            if d != s.discount: audit(request, s.station.code, "DISCOUNT", f"₹{s.discount}", f"₹{d}", reason); s.discount = d
    except ValueError: return back(request, "checkout", "Enter valid minutes and amounts", True, pk=pk)
    s.save(); return back(request, "checkout", "Saved and logged", pk=pk)

@login_required
def checkout(request, pk):
    s = get_object_or_404(GamingSession.objects.select_related("station", "wallet"), pk=pk)
    if request.method == "POST":
        P = request.POST
        if P.get("act") == "attach":
            phone = clean_phone(P.get("phone"))
            if not phone: return back(request, "checkout", "Enter a valid 10-digit mobile number", True, pk=pk)
            g, _ = GamerWallet.objects.get_or_create(phone=phone, defaults={"name": P.get("name", "").strip()[:60]})
            s.wallet = g; s.save(update_fields=["wallet"]); return back(request, "checkout", "Gamer saved", pk=pk)
        if s.status != "running": return redirect("checkout", pk=pk)
        try:
            cash, upi = dec(P.get("cash")), dec(P.get("upi")); wmin = int(P.get("wallet_min") or 0)
            if wmin < 0: raise ValueError
        except ValueError: return back(request, "checkout", "Enter valid amounts", True, pk=pk)
        with transaction.atomic():
            s.ended_at = timezone.now(); total = s.total(); wallet_amt = Decimal("0"); w = None
            if wmin:
                if not s.wallet: return back(request, "checkout", "Attach a gamer to use wallet minutes", True, pk=pk)
                w = GamerWallet.objects.select_for_update().get(pk=s.wallet_id)
                wmin = min(wmin, w.minutes, s.billed_minutes()); wallet_amt = (s.hourly_rate * wmin / 60).quantize(Decimal("0.01"))
            paid = cash + upi + wallet_amt
            if paid < total: return back(request, "checkout", f"Short by ₹{total - paid}", True, pk=pk)
            cash = max(Decimal("0"), cash - (paid - total))   # change handed back
            if w: w.minutes -= wmin; w.save()
            for m, a in (("CASH", cash), ("UPI", upi), ("WALLET", wallet_amt)):
                if a > 0: Payment.objects.create(session=s, method=m, amount=a)
            s.status = "closed"; s.save()
        return back(request, "checkout", "Bill settled", pk=pk)
    g = s.wallet
    return render(request, "core/checkout.html", {"s": s, "wa_receipt": wa.receipt(g, s) if g else "", "wa_thanks": wa.broadcast(g, "thanks") if g else "",
        "wallet_cap": min(g.minutes, s.billed_minutes()) if g else 0})

# ---------- TV ----------
def tv(request): return render(request, "core/tv.html", grid_ctx())
def tv_grid(request): return render(request, "core/_tv_grid.html", grid_ctx())

# ---------- gamers & packs ----------
@login_required
def gamers(request):
    if request.method == "POST":
        phone = clean_phone(request.POST.get("phone"))
        if not phone: return back(request, "gamers", "Enter a valid 10-digit mobile number", True)
        g, new = GamerWallet.objects.get_or_create(phone=phone, defaults={"name": request.POST.get("name", "").strip()[:60], "tag": request.POST.get("tag", "").strip()[:30]})
        return back(request, "gamers", "Gamer added" if new else "That number is already saved")
    q = request.GET.get("q", "").strip(); f = request.GET.get("f", "")
    qs = GamerWallet.objects.annotate(visits=Count("sessions", filter=Q(sessions__status="closed"), distinct=True), last=Max("sessions__ended_at", filter=Q(sessions__status="closed")))
    if q: qs = qs.filter(Q(name__icontains=q) | Q(phone__icontains=q) | Q(tag__icontains=q))
    if f == "lapsed": qs = qs.filter(Q(last__lt=timezone.now() - timedelta(days=14)) | Q(last__isnull=True))
    rows = [(g, wa.broadcast(g, "missyou" if f == "lapsed" else "thanks")) for g in qs.order_by("-last", "name")[:300]]
    return render(request, "core/gamers.html", {"rows": rows, "q": q, "f": f, "total": GamerWallet.objects.count()})

@login_required
def gamer(request, pk):
    g = get_object_or_404(GamerWallet, pk=pk)
    if request.method == "POST":
        g.name = request.POST.get("name", "").strip()[:60]; g.tag = request.POST.get("tag", "").strip()[:30]
        g.notes = request.POST.get("notes", "").strip()[:500]; g.marketing_ok = request.POST.get("marketing_ok") == "on"; g.save()
        return back(request, "gamer", "Saved", pk=pk)
    hist = g.sessions.filter(status="closed").select_related("station").order_by("-ended_at")[:30]
    spent = Payment.objects.filter(session__wallet=g, method__in=["CASH", "UPI"]).aggregate(t=Sum("amount"))["t"] or 0
    links = {k: wa.broadcast(g, k) for k in ("thanks", "missyou", "tournament", "offpeak")}
    return render(request, "core/gamer.html", {"g": g, "hist": hist, "spent": spent, "links": links, "visits": g.sessions.filter(status="closed").count()})

@login_required
def wallets(request):
    if request.method == "POST":
        phone = clean_phone(request.POST.get("phone")); pack = Pack.objects.filter(pk=request.POST.get("pack"), active=True).first()
        method = request.POST.get("method")
        if not phone or not pack or method not in ("CASH", "UPI"): return back(request, "wallets", "Check the mobile number, pack and payment method", True)
        with transaction.atomic():
            g, _ = GamerWallet.objects.get_or_create(phone=phone, defaults={"name": request.POST.get("name", "").strip()[:60]})
            g = GamerWallet.objects.select_for_update().get(pk=g.pk); g.minutes += pack.minutes; g.save()
            PackSale.objects.create(gamer=g, pack_name=pack.name, minutes=pack.minutes, price=pack.price, method=method, sold_by=request.user)
        return back(request, "wallets", f"{pack.name} added. Balance {g.minutes} min")
    return render(request, "core/wallets.html", {"gamers": GamerWallet.objects.filter(minutes__gt=0).order_by("-minutes"), "packs": Pack.objects.filter(active=True), "gamer_list": GamerWallet.objects.all()[:500]})

@login_required
def broadcast(request):
    key = request.GET.get("t", "tournament"); key = key if key in wa.TEMPLATES else "tournament"
    tag = request.GET.get("tag", ""); custom = request.GET.get("msg", "").strip()[:300]
    qs = GamerWallet.objects.filter(marketing_ok=True)
    if tag: qs = qs.filter(tag__icontains=tag)
    rows = [(g, wa.custom(g, custom) if custom else wa.broadcast(g, key)) for g in qs.order_by("name")]
    return render(request, "core/broadcast.html", {"rows": rows, "key": key, "custom": custom, "preview": custom or wa.TEMPLATES[key],
        "tags": GamerWallet.objects.exclude(tag="").values_list("tag", flat=True).distinct()})

# ---------- owner ----------
@owner_required
def owner(request):
    day = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
    pay = {m: Payment.objects.filter(method=m, created_at__gte=day).aggregate(t=Sum("amount"))["t"] or 0 for m in ("CASH", "UPI", "WALLET")}
    packs = PackSale.objects.filter(created_at__gte=day).aggregate(t=Sum("price"))["t"] or 0
    closed = GamingSession.objects.filter(status="closed", ended_at__gte=day)
    gaming = sum((x.time_charge() for x in closed), Decimal("0")); snacks = sum((x.snack_total() for x in closed), Decimal("0"))
    n = Station.objects.filter(active=True).count() or 1; busy = sum(x.billed_minutes() for x in closed)
    elapsed = max(1, int((timezone.now() - day).total_seconds() // 60))
    lapsed = GamerWallet.objects.annotate(last=Max("sessions__ended_at")).filter(Q(last__lt=timezone.now() - timedelta(days=14)) | Q(last__isnull=True)).count()
    return render(request, "core/owner.html", {"pay": pay, "packs": packs, "gaming": gaming, "snacks": snacks, "util": min(100, round(100 * busy / (n * elapsed))),
        "live_list": GamingSession.objects.filter(status="running").select_related("station", "wallet"), "gamer_count": GamerWallet.objects.count(), "lapsed": lapsed,
        "alerts": AuditLog.objects.select_related("user").order_by("-timestamp")[:20],
        "this_month": timezone.localdate().strftime("%Y-%m"), "export_dir": settings.DATA_DIR / "exports"})

def _station_add(r, P):
    code = P.get("code", "").strip()[:20]
    if not code or P.get("kind") not in dict(KINDS): raise ValueError("Enter a station name and type")
    Station.objects.create(code=code, kind=P["kind"]); return f"{code} added"
def _toggle(model, label):
    def f(r, P):
        o = get_object_or_404(model, pk=P.get("pk")); o.active = not o.active; o.save(); return f"{label} {'enabled' if o.active else 'hidden'}"
    return f
def _rate_set(r, P):
    if P.get("kind") not in dict(KINDS) or not 1 <= int(P.get("players", 0)) <= 4: raise ValueError("Check type and players")
    PricingRule.objects.update_or_create(kind=P["kind"], players=int(P["players"]), defaults={"hourly_rate": dec(P.get("rate"), False)}); return "Rate saved"
def _rate_del(r, P): PricingRule.objects.filter(pk=P.get("pk")).delete(); return "Rate removed"
def _snack_add(r, P):
    n = P.get("name", "").strip()[:60]
    if not n: raise ValueError("Enter a name")
    SnackItem.objects.create(name=n, price=dec(P.get("price"), False)); return f"{n} added"
def _snack_price(r, P):
    s = get_object_or_404(SnackItem, pk=P.get("pk")); s.price = dec(P.get("price"), False); s.save(); return f"{s.name} price updated"
def _pack_add(r, P):
    n = P.get("name", "").strip()[:60]; m = int(P.get("minutes", 0))
    if not n or m < 1: raise ValueError("Enter a name and minutes")
    Pack.objects.create(name=n, minutes=m, price=dec(P.get("price"), False)); return f"{n} added"
def _pin_set(r, P):
    if not re.match(r"^\d{4}$", P.get("pin", "")): raise ValueError("PIN must be exactly 4 digits")
    AppSetting.objects.update_or_create(key="owner_pin", defaults={"value": make_password(P["pin"])}); return "Owner PIN changed"
def _staff_add(r, P):
    u = P.get("username", "").strip()
    if not re.match(r"^[\w.@-]{3,30}$", u) or User.objects.filter(username__iexact=u).exists(): raise ValueError("Pick a different username (3+ letters or numbers)")
    validate_password(P.get("password", "")); User.objects.create_user(u, password=P["password"]); return f"Counter login {u} created"
def _staff_toggle(r, P):
    u = get_object_or_404(User, pk=P.get("pk"), is_superuser=False); u.is_active = not u.is_active; u.save(); return f"{u.username} {'enabled' if u.is_active else 'disabled'}"
ACTIONS = {"st_add": _station_add, "st_toggle": _toggle(Station, "Station"), "rate_set": _rate_set, "rate_del": _rate_del, "snack_add": _snack_add, "snack_price": _snack_price,
    "snack_toggle": _toggle(SnackItem, "Snack"), "pack_add": _pack_add, "pack_toggle": _toggle(Pack, "Pack"), "pin_set": _pin_set, "staff_add": _staff_add, "staff_toggle": _staff_toggle}

@owner_required
def manage(request):
    if request.method == "POST":
        act = request.POST.get("act")
        if act not in ACTIONS: return back(request, "manage", "Unknown action", True)
        try:
            with transaction.atomic(): msg = ACTIONS[act](request, request.POST)
        except (ValueError, ValidationError, IntegrityError) as e: return back(request, "manage", (e.messages[0] if isinstance(e, ValidationError) else str(e)) or "Check the values and try again", True)
        audit(request, "-", "SETTINGS", new=act, reason=msg); return back(request, "manage", msg)
    return render(request, "core/manage.html", {"stations": Station.objects.order_by("kind", "code"), "rules": PricingRule.objects.order_by("kind", "players"), "kinds": KINDS,
        "snacks": SnackItem.objects.all(), "packs": Pack.objects.all(), "staff": User.objects.filter(is_superuser=False)})

@owner_required
def export_xlsx(request):
    from .exports import build_workbook
    m = re.match(r"^(\d{4})-(\d{2})$", request.GET.get("month", ""))
    if not m or not 1 <= int(m[2]) <= 12: return back(request, "owner", "Pick a month to export", True)
    audit(request, "-", "EXPORT", new=f"{m[1]}-{m[2]}")
    r = HttpResponse(build_workbook(int(m[1]), int(m[2])), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    r["Content-Disposition"] = f'attachment; filename="Lobby-{m[1]}-{m[2]}.xlsx"'; return r

def setup(request):
    """First run only: create the owner account and Owner PIN."""
    if User.objects.exists(): return redirect("login")
    if request.method == "POST":
        P = request.POST; u = P.get("username", "").strip()
        try:
            if not re.match(r"^[\w.@-]{3,30}$", u): raise ValueError("Username needs 3 or more letters or numbers")
            if not re.match(r"^\d{4}$", P.get("pin", "")): raise ValueError("PIN must be exactly 4 digits")
            validate_password(P.get("password", ""))
        except (ValueError, ValidationError) as e:
            messages.error(request, e.messages[0] if isinstance(e, ValidationError) else str(e)); return redirect("setup")
        User.objects.create_superuser(u, password=P["password"])
        AppSetting.objects.update_or_create(key="owner_pin", defaults={"value": make_password(P["pin"])})
        messages.success(request, "Owner account created. Sign in."); return redirect("login")
    return render(request, "core/setup.html")

def activate(request):
    ok, msg = lic.status()
    if request.method == "POST":
        ok2, m2 = lic.install(request.POST.get("license", ""))
        if ok2: return redirect("/")
        messages.error(request, m2); return redirect("activate")
    return render(request, "core/activate.html", {"mid": lic.machine_id(), "ok": ok, "msg": msg})

def sw(request):
    with open(settings.BASE_DIR / "core" / "static" / "js" / "sw.js") as fh: return HttpResponse(fh.read(), content_type="application/javascript")
