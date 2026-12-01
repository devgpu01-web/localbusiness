from decimal import Decimal
from django.conf import settings
from django.db import models
from django.utils import timezone

KINDS = [("PS5","PS5"),("PC","PC"),("VR","VR"),("TABLE","Table")]
METHODS = [("CASH","Cash"),("UPI","UPI"),("WALLET","Wallet")]

class AppSetting(models.Model):
    key = models.CharField(max_length=40, unique=True)
    value = models.CharField(max_length=200)

class Station(models.Model):
    code = models.CharField(max_length=20, unique=True)
    kind = models.CharField(max_length=5, choices=KINDS)
    active = models.BooleanField(default=True)
    def __str__(self): return self.code
    @property
    def current_session(self): return self.sessions.filter(status="running").first()

class PricingRule(models.Model):
    kind = models.CharField(max_length=5, choices=KINDS)
    players = models.PositiveSmallIntegerField(default=1)
    hourly_rate = models.DecimalField(max_digits=8, decimal_places=2)
    class Meta: unique_together = ("kind","players")

class SnackItem(models.Model):
    name = models.CharField(max_length=60)
    price = models.DecimalField(max_digits=8, decimal_places=2)
    active = models.BooleanField(default=True)
    def __str__(self): return self.name

class Pack(models.Model):
    name = models.CharField(max_length=60)
    minutes = models.PositiveIntegerField()
    price = models.DecimalField(max_digits=8, decimal_places=2)
    active = models.BooleanField(default=True)
    def __str__(self): return self.name

class GamerWallet(models.Model):
    """A gamer profile with a prepaid-minutes wallet."""
    phone = models.CharField(max_length=15, unique=True)
    name = models.CharField(max_length=60, blank=True)
    minutes = models.PositiveIntegerField(default=0)
    tag = models.CharField(max_length=30, blank=True, help_text="e.g. PS5/FIFA")
    notes = models.TextField(blank=True)
    marketing_ok = models.BooleanField(default=True)
    created_at = models.DateTimeField(default=timezone.now)
    def __str__(self): return self.name or self.phone
    @property
    def display(self): return self.name or f"Player {self.phone[-4:]}"

class PackSale(models.Model):
    gamer = models.ForeignKey(GamerWallet, on_delete=models.PROTECT, related_name="pack_sales")
    pack_name = models.CharField(max_length=60)
    minutes = models.PositiveIntegerField()
    price = models.DecimalField(max_digits=8, decimal_places=2)
    method = models.CharField(max_length=6, choices=METHODS[:2])
    sold_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(default=timezone.now)

class GamingSession(models.Model):
    station = models.ForeignKey(Station, on_delete=models.PROTECT, related_name="sessions")
    mode = models.CharField(max_length=5, choices=[("FIXED","Fixed"),("OPEN","Open")])
    players = models.PositiveSmallIntegerField(default=1)
    hourly_rate = models.DecimalField(max_digits=8, decimal_places=2)
    started_at = models.DateTimeField(default=timezone.now)
    expected_end_at = models.DateTimeField(null=True, blank=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=10, default="running")  # running / closed / cancelled
    wallet = models.ForeignKey(GamerWallet, null=True, blank=True, on_delete=models.SET_NULL, related_name="sessions")
    minutes_override = models.PositiveIntegerField(null=True, blank=True)
    discount = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("0"))
    def billed_minutes(self):
        if self.minutes_override: return self.minutes_override
        end = self.ended_at or timezone.now()
        if self.mode == "FIXED" and self.expected_end_at: end = self.expected_end_at
        return max(1, int((end - self.started_at).total_seconds() // 60))
    def time_charge(self): return (self.hourly_rate * self.billed_minutes() / 60).quantize(Decimal("0.01"))
    def snack_total(self): return sum((s.item.price * s.qty for s in self.snacks.select_related("item")), Decimal("0"))
    def total(self): return max(Decimal("0"), self.time_charge() + self.snack_total() - self.discount)

class SessionSnack(models.Model):
    session = models.ForeignKey(GamingSession, on_delete=models.CASCADE, related_name="snacks")
    item = models.ForeignKey(SnackItem, on_delete=models.PROTECT)
    qty = models.PositiveSmallIntegerField(default=1)

class Payment(models.Model):
    session = models.ForeignKey(GamingSession, on_delete=models.PROTECT, related_name="payments")
    method = models.CharField(max_length=6, choices=METHODS)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    created_at = models.DateTimeField(default=timezone.now)

class AuditLog(models.Model):
    timestamp = models.DateTimeField(default=timezone.now, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, editable=False)
    station = models.CharField(max_length=20, editable=False)
    action = models.CharField(max_length=40, editable=False)
    old_value = models.CharField(max_length=120, blank=True, editable=False)
    new_value = models.CharField(max_length=120, blank=True, editable=False)
    reason = models.CharField(max_length=200, blank=True, editable=False)
    def save(self, *a, **k):
        if self.pk: raise PermissionError("AuditLog is immutable")
        super().save(*a, **k)
    def delete(self, *a, **k): raise PermissionError("AuditLog is immutable")
