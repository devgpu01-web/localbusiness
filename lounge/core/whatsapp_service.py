"""Swap deep_link() for a WhatsApp Cloud API client later; callers only use these functions."""
from urllib.parse import quote
from django.conf import settings

def deep_link(phone, text):
    digits = "".join(c for c in phone if c.isdigit())[-10:]
    return f"https://wa.me/{settings.WHATSAPP_COUNTRY}{digits}?text={quote(text)}"

TEMPLATES = {
    "tournament": "Hi {name}! Weekend tournament at the lounge. Squads welcome. Reply to reserve your spot.",
    "offpeak": "Hi {name}! Off-peak deal: cheaper gaming on weekday afternoons. Come by this week.",
    "thanks": "Hi {name}, thanks for playing with us today! Your next visit is on us for a free snack. See you soon.",
    "missyou": "Hi {name}, we miss you at the lounge! Come back this week for a special rate.",
}
def message(gamer, key): return TEMPLATES[key].format(name=gamer.display.split()[0])
def broadcast(gamer, key): return deep_link(gamer.phone, message(gamer, key))
def custom(gamer, text): return deep_link(gamer.phone, text.replace("{name}", gamer.display.split()[0]))
def slot_confirmation(gamer, station, when): return deep_link(gamer.phone, f"Hi {gamer.display}, your slot on {station} at {when:%d %b, %I:%M %p} is confirmed.")
def receipt(gamer, session):
    return deep_link(gamer.phone, f"Receipt {session.station.code}: gaming ₹{session.time_charge()} + snacks ₹{session.snack_total()} - discount ₹{session.discount} = ₹{session.total()}. Thanks!")
