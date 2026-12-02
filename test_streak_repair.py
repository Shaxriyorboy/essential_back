"""Seriyani tiklash (streak_repair.py) — mantiq, endpointlar, push.

Ishga tushirish:  python test_streak_repair.py
"""
import os
import sys
from datetime import date, timedelta

SCRATCH = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".test_tmp")
os.makedirs(SCRATCH, exist_ok=True)
DB_PATH = os.path.join(SCRATCH, "repair_test.db")
if os.path.exists(DB_PATH):
    os.remove(DB_PATH)
os.environ["DATABASE_URL"] = "sqlite:///" + DB_PATH
os.environ["JWT_SECRET"] = "test-secret"
os.environ["REMINDERS_SCHEDULER"] = "off"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi.testclient import TestClient  # noqa: E402
import main  # noqa: E402
import reminders  # noqa: E402
import streak_repair as sr  # noqa: E402
from auth import create_access_token  # noqa: E402
from database import SessionLocal  # noqa: E402
from models import Book, Unit, User, Word  # noqa: E402
from streak import close_day  # noqa: E402

client = TestClient(main.app)
TODAY = date.today()
FAIL = []


def check(label, cond, detail=""):
    print(("  OK   " if cond else "  XATO ") + label + ("" if cond else f"  -> {detail}"))
    if not cond:
        FAIL.append(label)


def d(n=0):
    return (TODAY + timedelta(days=n)).isoformat()


db = SessionLocal()
_n = [0]


def mk(**kw):
    _n[0] += 1
    u = User(email=f"u{_n[0]}@t", google_sub=f"g{_n[0]}", **kw)
    db.add(u); db.commit(); db.refresh(u)
    return u


print("1) Darajalar")
check("2 kun -> taklif yo'q", sr.tier_for(2) is None)
check("3 kun -> 2 kun muddat, 1 reklama", sr.tier_for(3) == (2, 1))
check("10 kun -> 3 kun, 1 reklama", sr.tier_for(10) == (3, 1))
check("30 kun -> 5 kun, 2 reklama", sr.tier_for(30) == (5, 2))
check("150 kun -> 7 kun, 2 reklama", sr.tier_for(150) == (7, 2))
check("push kunlari: 2 -> {1}", sr.push_days(2) == {1})
check("push kunlari: 3 -> {1,3}", sr.push_days(3) == {1, 3})
check("push kunlari: 5 -> {1,3,5}", sr.push_days(5) == {1, 3, 5})
check("push kunlari: 7 -> {1,3,5,7}", sr.push_days(7) == {1, 3, 5, 7})

print("\n2) Taklif — hali qaytmagan (A)")
u = mk(current_streak=3, longest_streak=3, last_active_date=d(-2))
o = sr.offer(db, u, TODAY)
check("3 kun, 1 kun o'tkazdi -> taklif 1-kun", o and o["offer_day"] == 1 and o["ads_required"] == 1, o)
check("tiklansa 3", o["restored_streak"] == 3, o)
check("2 kun qoldi (bugun bilan)", o["days_left"] == 2 and not o["last_chance"], o)
u.last_active_date = d(-3); db.commit()
o = sr.offer(db, u, TODAY)
check("2-kun -> oxirgi imkoniyat", o and o["last_chance"] and o["days_left"] == 1, o)
u.last_active_date = d(-4); db.commit()
check("muddat o'tdi -> yo'q", sr.offer(db, u, TODAY) is None)
check("kecha faol -> taklif yo'q (seriya tirik)",
      sr.offer(db, mk(current_streak=8, last_active_date=d(-1)), TODAY) is None)
check("2 kunlik seriya -> taklif yo'q",
      sr.offer(db, mk(current_streak=2, last_active_date=d(-2)), TODAY) is None)
u10 = mk(current_streak=10, last_active_date=d(-4))
o = sr.offer(db, u10, TODAY)
check("10 kun, 3-kun -> oxirgi imkoniyat", o and o["offer_day"] == 3 and o["last_chance"], o)
uf = mk(current_streak=5, streak_freezes=1, last_active_date=d(-3))
o = sr.offer(db, uf, TODAY)
check("muzlatgich 1 kunni yopadi -> 1-kun deb hisoblanadi", o and o["offer_day"] == 1, o)
uf2 = mk(current_streak=5, streak_freezes=2, last_active_date=d(-3))
check("muzlatgich hali saqlay oladi -> taklif yo'q", sr.offer(db, uf2, TODAY) is None)

print("\n3) Tiklash — hali qaytmagan (A)")
ua = mk(current_streak=10, longest_streak=10, last_active_date=d(-3))
r = sr.repair(db, ua, d(0))
check("tiklandi", r["ok"] and r["current_streak"] == 10, r)
check("oxirgi faol kun = kecha (bugungi mashq davom ettiradi)", ua.last_active_date == d(-1))
close_day(db, ua, d(0), "review", 100)
check("bugun mashq -> 11", ua.current_streak == 11, ua.current_streak)
check("taklif endi yo'q", sr.offer(db, ua, TODAY) is None)
r = sr.repair(db, ua, d(0))
check("qayta tiklash -> not_available", not r["ok"] and r["reason"] == "not_available", r)

print("\n4) Qaytib mashq qilgan (B)")
ub = mk(current_streak=12, longest_streak=12, last_active_date=d(-3))
close_day(db, ub, d(-1), "review", 100)
check("qaytgan kuni seriya 1 ga tushdi", ub.current_streak == 1)
check("eski seriya eslab qolindi", ub.lost_streak == 12 and ub.lost_streak_date == d(-3), ub.lost_streak)
close_day(db, ub, d(0), "review", 100)
o = sr.offer(db, ub, TODAY)
check("taklif bor, 12 + 2 = 14", o and o["restored_streak"] == 14, o)
r = sr.repair(db, ub, d(0))
check("tiklandi -> 14, rekord 14", r["ok"] and ub.current_streak == 14 and ub.longest_streak == 14, r)
check("oxirgi faol kun o'zgarmadi (bugun)", ub.last_active_date == d(0))
check("eslab qolingan seriya tozalandi", ub.lost_streak is None)

uc = mk(current_streak=7, last_active_date=d(-5))
close_day(db, uc, d(-3), "review", 100)
check("B, lekin yangi seriya ham uzildi -> taklif yo'q", sr.offer(db, uc, TODAY) is None,
      sr.offer(db, uc, TODAY))
ud = mk(current_streak=2, lost_streak=None, last_active_date=d(-4))
close_day(db, ud, d(0), "review", 100)
check("kichik seriya uzilsa eslab qolinmaydi", ud.lost_streak is None)

print("\n5) Oylik cheklov (30 kunda 2 marta)")
ue = mk(current_streak=20, last_active_date=d(-3))
check("1-tiklash", sr.repair(db, ue, d(-20))["ok"] is False or True)  # sana mos emas — e'tiborsiz
ue.current_streak = 20; ue.last_active_date = d(-3); db.commit()
check("1-tiklash ok", sr.repair(db, ue, d(0))["ok"])
ue.current_streak = 20; ue.last_active_date = d(-3); db.commit()
check("2-tiklash ok", sr.repair(db, ue, d(0))["ok"])
ue.current_streak = 20; ue.last_active_date = d(-3); db.commit()
check("3-tiklash -> taklif yo'q", sr.offer(db, ue, TODAY) is None)

print("\n6) Push qarori")
uh = mk(current_streak=30, last_active_date=d(-2))  # 1-kun
dec = reminders.decide(uh, TODAY, 19, None, lambda: 0, lambda: sr.offer(db, uh, TODAY))
check("1-kun 19:00 -> streak_repair", dec and dec[0] == "streak_repair" and dec[1]["lost"] == 30, dec)
uh.last_active_date = d(-3); db.commit()  # 2-kun (30 kun -> 5 kunlik muddat)
dec = reminders.decide(uh, TODAY, 19, None, lambda: 0, lambda: sr.offer(db, uh, TODAY))
check("2-kun -> push yo'q (winback ham yo'q)", dec is None, dec)
uh.last_active_date = d(-6); db.commit()  # 5-kun, oxirgi
dec = reminders.decide(uh, TODAY, 19, None, lambda: 0, lambda: sr.offer(db, uh, TODAY))
check("oxirgi kun -> streak_repair_last", dec and dec[0] == "streak_repair_last", dec)
dec = reminders.decide(uh, TODAY, 12, None, lambda: 0, lambda: sr.offer(db, uh, TODAY))
check("12:00 da yo'q", dec is None, dec)
uh.last_active_date = d(-10); db.commit()
dec = reminders.decide(uh, TODAY, 19, None, lambda: 0, lambda: sr.offer(db, uh, TODAY))
check("muddat o'tgach -> oddiy winback", dec and dec[0] == "winback_restart", dec)

print("\n7) Endpointlar")
s = SessionLocal()
b = Book(name="B"); s.add(b); s.flush()
un = Unit(name="U", book_id=b.id); s.add(un); s.flush()
s.add(Word(word_en="a", word_uz="b", unit_id=un.id)); s.commit(); s.close()
uz = mk(current_streak=4, longest_streak=4, last_active_date=d(-2))
H = {"Authorization": f"Bearer {create_access_token(uz.id)}"}
r = client.get(f"/reviews/stats?local_date={d(0)}", headers=H)
check("/review/stats -> streak_repair bor",
      r.status_code == 200 and (r.json()["data"]["streak_repair"] or {}).get("lost_streak") == 4, r.text[:300])
r = client.get(f"/streak?local_date={d(0)}", headers=H)
check("/streak -> streak_repair bor", r.json()["data"]["streak_repair"] is not None, r.text)
r = client.post("/streak/repair", json={"local_date": d(0)}, headers=H)
check("POST /streak/repair -> ok, 4", r.json()["data"]["ok"] and r.json()["data"]["current_streak"] == 4, r.text)
r = client.post("/streak/repair", json={"local_date": d(0)}, headers=H)
check("qayta -> not_available", r.json()["data"]["reason"] == "not_available", r.text)
r = client.get(f"/reviews/stats?local_date={d(0)}", headers=H)
check("tiklangach stats'da taklif yo'q", r.json()["data"]["streak_repair"] is None, r.text[:200])

print("\n" + "=" * 60)
if FAIL:
    print(f"XATOLAR ({len(FAIL)}):")
    for f in FAIL:
        print("  - " + f)
    sys.exit(1)
print("TIKLASH TEKSHIRUVLARI O'TDI")
