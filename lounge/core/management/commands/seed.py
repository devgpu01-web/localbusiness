from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from core.models import *
class Command(BaseCommand):
    def add_arguments(self, p): p.add_argument("--no-users", action="store_true")
    def handle(self, *a, **k):
        for c, kd in [("PS5-01","PS5"),("PS5-02","PS5"),("PC-04","PC"),("PC-05","PC"),("VR-01","VR"),("Snooker-02","TABLE")]: Station.objects.get_or_create(code=c, kind=kd)
        base = {"PS5":100,"PC":70,"VR":250,"TABLE":200}
        for kd, r in base.items():
            for p in range(1,5): PricingRule.objects.get_or_create(kind=kd, players=p, defaults={"hourly_rate": r + (p-1)*(r*0.3 if kd=="PS5" else 0)})
        for n, p in [("Maggi",60),("Cold Coffee",90),("Red Bull",125),("Peri-Peri Fries",110),("Water",20)]: SnackItem.objects.get_or_create(name=n, defaults={"price": p})
        for n, m, p in [("5-Hour Pass",300,450),("10-Hour Pro Pass",600,850),("Weekend Squad Pack",480,700)]: Pack.objects.get_or_create(name=n, defaults={"minutes": m, "price": p})
        if k.get("no_users"): return
        if not User.objects.filter(username="owner").exists(): User.objects.create_superuser("owner", password="owner123")
        if not User.objects.filter(username="counter").exists(): User.objects.create_user("counter", password="counter123")
        self.stdout.write("Seeded. owner/owner123 and counter/counter123: change these in Owner > Manage.")
