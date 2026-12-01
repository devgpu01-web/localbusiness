import sqlite3
from datetime import datetime
from pathlib import Path
from io import BytesIO
from django.conf import settings
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from .models import *

def month_range(y, m):
    tz = timezone.get_current_timezone()
    return timezone.make_aware(datetime(y, m, 1), tz), timezone.make_aware(datetime(y + (m == 12), m % 12 + 1, 1), tz)
def nv(dt): return timezone.make_naive(dt) if dt else None
def f(x): return float(x)

def sheet(wb, title, headers, rows, money=()):
    ws = wb.create_sheet(title); ws.append(headers)
    for c in ws[1]: c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="1C1C20")
    for r in rows: ws.append(r)
    ws.freeze_panes = "A2"
    for i, h in enumerate(headers, 1):
        ws.column_dimensions[get_column_letter(i)].width = min(40, max([len(str(h))] + [len(str(r[i - 1] or "")) for r in rows[:300]]) + 2)
    for col in money:
        for cell in ws[col][1:]: cell.number_format = "#,##0.00"
    return ws

def build_workbook(y, m):
    s, e = month_range(y, m); wb = Workbook(); wb.remove(wb.active)
    sess = list(GamingSession.objects.filter(ended_at__gte=s, ended_at__lt=e).exclude(status="running").select_related("station", "wallet").prefetch_related("snacks__item").order_by("ended_at"))
    pays = list(Payment.objects.filter(created_at__gte=s, created_at__lt=e).select_related("session__station").order_by("created_at"))
    packs = list(PackSale.objects.filter(created_at__gte=s, created_at__lt=e).select_related("gamer", "sold_by").order_by("created_at"))
    rows = []; per = {}; snack_qty = {}; tg = ts = td = 0.0; cancelled = 0
    for x in sess:
        ok = x.status == "closed"; g = f(x.time_charge()) if ok else 0.0; sn = f(x.snack_total()) if ok else 0.0; d = f(x.discount) if ok else 0.0; t = f(x.total()) if ok else 0.0
        cancelled += not ok; tg += g; ts += sn; td += d
        rows.append([nv(x.ended_at), x.station.code, x.wallet.display if x.wallet else "Walk-in", x.wallet.phone if x.wallet else "", x.get_mode_display(), x.players, x.billed_minutes(), f(x.hourly_rate), g, sn, d, t, x.status])
        p = per.setdefault(x.station.code, [0, 0, 0.0]); 
        if ok:
            p[0] += 1; p[1] += x.billed_minutes(); p[2] += t
            for sk in x.snacks.all(): q = snack_qty.setdefault(sk.item.name, [0, 0.0]); q[0] += sk.qty; q[1] += f(sk.item.price * sk.qty)
    by = {k: sum(f(p.amount) for p in pays if p.method == k) for k in ("CASH", "UPI", "WALLET")}; pack_total = sum(f(p.price) for p in packs)
    summ = [["Month", f"{y}-{m:02d}"], ["Sessions completed", len(sess) - cancelled], ["Sessions cancelled", cancelled], ["Gaming revenue", tg], ["Snacks revenue", ts], ["Discounts given", td],
        ["Collected: Cash", by["CASH"]], ["Collected: UPI", by["UPI"]], ["Wallet minutes used (₹ value)", by["WALLET"]], ["Prepaid packs sold", pack_total], ["Cash + UPI total (sessions + packs)", by["CASH"] + by["UPI"] + pack_total]]
    ws = sheet(wb, "Summary", ["Item", "Value"], summ); ws.column_dimensions["A"].width = 38; ws.column_dimensions["B"].width = 18
    ws.append([]); ws.append(["Station", "Sessions", "Minutes", "Revenue"])
    for c in ws[ws.max_row]: c.font = Font(bold=True)
    for k, v in sorted(per.items()): ws.append([k, *v])
    ws2 = sheet(wb, "Sessions", ["Ended", "Station", "Gamer", "Phone", "Mode", "Players", "Minutes", "Rate/hr", "Gaming ₹", "Snacks ₹", "Discount ₹", "Total ₹", "Status"], rows, money=("H", "I", "J", "K", "L"))
    ws2.append(["Total", "", "", "", "", "", "", "", f"=SUM(I2:I{len(rows)+1})", f"=SUM(J2:J{len(rows)+1})", f"=SUM(K2:K{len(rows)+1})", f"=SUM(L2:L{len(rows)+1})"])
    sheet(wb, "Payments", ["Time", "Station", "Method", "Amount ₹"], [[nv(p.created_at), p.session.station.code, p.method, f(p.amount)] for p in pays], money=("D",))
    sheet(wb, "Snacks sold", ["Item", "Quantity", "Revenue ₹"], [[k, *v] for k, v in sorted(snack_qty.items())], money=("C",))
    sheet(wb, "Pack sales", ["Time", "Gamer", "Phone", "Pack", "Minutes", "Price ₹", "Method", "Sold by"], [[nv(p.created_at), p.gamer.display, p.gamer.phone, p.pack_name, p.minutes, f(p.price), p.method, p.sold_by.username] for p in packs], money=("F",))
    sheet(wb, "Gamers", ["Name", "Phone", "Favorite", "Wallet min", "Visits (all time)", "Offers OK", "Notes"],
        [[g.name, g.phone, g.tag, g.minutes, g.sessions.filter(status="closed").count(), "Yes" if g.marketing_ok else "No", g.notes] for g in GamerWallet.objects.order_by("name")])
    sheet(wb, "Audit log", ["Time", "User", "Station", "Action", "Old", "New", "Reason"],
        [[nv(a.timestamp), a.user.username, a.station, a.action, a.old_value, a.new_value, a.reason] for a in AuditLog.objects.filter(timestamp__gte=s, timestamp__lt=e).select_related("user").order_by("timestamp")])
    buf = BytesIO(); wb.save(buf); return buf.getvalue()

def auto_export_previous_month():
    t = timezone.localdate(); y, m = (t.year - 1, 12) if t.month == 1 else (t.year, t.month - 1)
    p = Path(settings.DATA_DIR) / "exports" / f"Lobby-{y}-{m:02d}.xlsx"
    if not p.exists(): p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(build_workbook(y, m))

def backup_db():
    d = Path(settings.DATA_DIR) / "backups"; d.mkdir(parents=True, exist_ok=True); dest = d / f"db-{timezone.localdate()}.sqlite3"
    if dest.exists(): return
    src = sqlite3.connect(str(settings.DATABASES["default"]["NAME"])); dst = sqlite3.connect(str(dest)); src.backup(dst); dst.close(); src.close()
    for old in sorted(d.glob("db-*.sqlite3"))[:-30]: old.unlink()
