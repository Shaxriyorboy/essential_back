"""XP: darajalar, bir martalik mukofotlar, review'dan XP va haftalik liga.

Ishga tushirish:  ./venv/bin/python test_xp.py
"""
import os
import sys

SCRATCH = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".test_tmp")
os.makedirs(SCRATCH, exist_ok=True)
DB_PATH = os.path.join(SCRATCH, "xp_test.db")
if os.path.exists(DB_PATH):
    os.remove(DB_PATH)
os.environ["DATABASE_URL"] = "sqlite:///" + DB_PATH
os.environ["JWT_SECRET"] = "test-secret"

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi.testclient import TestClient  # noqa: E402
import main  # noqa: E402
import xp  # noqa: E402
from database import SessionLocal  # noqa: E402
from models import User, XpEvent  # noqa: E402
from auth import create_access_token  # noqa: E402

client = TestClient(main.app)
FAIL = []


def check(label, cond, detail=""):
    print(("  OK   " if cond else "  XATO ") + label
          + ("" if cond else f"  -> {detail}"))
    if not cond:
        FAIL.append(label)


def new_user(email):
    s = SessionLocal()
    u = User(email=email, name=email, google_sub=email)
    s.add(u); s.commit(); s.refresh(u)
    return u.id, {"Authorization": "Bearer " + create_access_token(u.id)}


print("Darajalar")
check("0 XP = 1-daraja", xp.level_for(0) == 1)
check("49 XP = 1-daraja", xp.level_for(49) == 1)
check("50 XP = 2-daraja", xp.level_for(50) == 2)
check("200 XP = 3-daraja", xp.level_for(200) == 3)
check("4050 XP = 10-daraja", xp.level_for(4050) == 10)
check("3-daraja boshi 200", xp.level_start(3) == 200)
check("jumboq 1 urinish = 35", xp.puzzle_xp(1) == 35)
check("jumboq 6 urinish = 10", xp.puzzle_xp(6) == 10)

print("Bir martalik mukofotlar")
uid, h = new_user("a@test")
r = client.get("/xp/me", headers=h).json()["data"]
check("yangi user: 0 XP, 1-daraja", r["total"] == 0 and r["level"] == 1, r)

r = client.post("/xp/claim", headers=h,
                json={"source": "puzzle", "ref": "puzzle-1", "attempts": 3}).json()
check("jumboq 3 urinish = 25 XP", r["data"]["awarded"] == 25, r)
check("jami 25", r["data"]["total"] == 25, r)

r = client.post("/xp/claim", headers=h,
                json={"source": "puzzle", "ref": "puzzle-1", "attempts": 1}).json()
check("o'sha jumboq qayta: 0 XP", r["data"]["awarded"] == 0, r)
check("jami o'zgarmadi", r["data"]["total"] == 25, r)

r = client.post("/xp/claim", headers=h,
                json={"source": "chest", "ref": "chest-2026-11-25"}).json()
check("sandiq = 30 XP", r["data"]["awarded"] == 30 and r["data"]["total"] == 55, r)
check("55 XP = 2-daraja", r["data"]["level"] == 2, r)
check("haftalik ham 55", r["data"]["weekly"] == 55, r)

r = client.post("/xp/claim", headers=h,
                json={"source": "puzzle", "ref": "puzzle-2", "attempts": 9}).json()
check("noto'g'ri urinish soni rad etiladi", r["success"] is False and r["data"]["awarded"] == 0, r)
r = client.post("/xp/claim", headers=h,
                json={"source": "gift", "ref": "x"}).json()
check("noma'lum manba rad etiladi", r["success"] is False, r)
r = client.post("/xp/claim", headers=h,
                json={"source": "chest", "ref": "chest-bad"}).json()
check("noto'g'ri sandiq ref rad etiladi", r["success"] is False, r)

print("Liga")
uid2, h2 = new_user("b@test")
client.post("/xp/claim", headers=h2, json={"source": "puzzle", "ref": "puzzle-1", "attempts": 1})
lb = client.get("/leaderboard/xp?period=weekly", headers=h).json()["data"]
names = [e["name"] for e in lb["entries"]]
check("haftalik liga tartibi (55 > 35)", names[:2] == ["a@test", "b@test"], lb)
check("mening o'rnim 1", lb["me"] == {"rank": 1, "value": 55}, lb)
lb2 = client.get("/leaderboard/xp?period=alltime", headers=h2).json()["data"]
check("umumiy: b 2-o'rinda", lb2["me"] == {"rank": 2, "value": 35}, lb2)

print("Statistika javobida XP bor")
STATS_URL = "/reviews/stats?local_date=2026-11-25"
st = client.get(STATS_URL, headers=h).json()
check("stats.xp.total = 55", st["data"].get("xp", {}).get("total") == 55, st)

s = SessionLocal()
events = s.query(XpEvent).filter_by(user_id=uid).count()
check("2 ta XP hodisasi yozildi", events == 2, events)

print("Reklama bonusi")
from datetime import datetime, timedelta, timezone  # noqa: E402
uid3, h3 = new_user("c@test")
today = datetime.now(timezone.utc).date()


def ad_claim(ref):
    return client.post("/xp/claim", headers=h3,
                       json={"source": "ad_bonus", "ref": ref}).json()


for n in (1, 2, 3):
    r = ad_claim(f"ad-{today}-{n}")
    check(f"{n}-reklama = 20 XP", r["data"]["awarded"] == 20, r)
r = ad_claim(f"ad-{today}-3")
check("takror = 0 XP", r["success"] and r["data"]["awarded"] == 0, r)
for label, ref in (
    ("4-reklama rad etiladi", f"ad-{today}-4"),
    ("eski sana rad etiladi", f"ad-{today - timedelta(days=5)}-1"),
    ("kelajak sana rad etiladi", f"ad-{today + timedelta(days=5)}-1"),
    ("mavjud bo'lmagan sana rad etiladi", "ad-2026-13-40-1"),
):
    r = ad_claim(ref)
    check(label, r["success"] is False and r["data"]["awarded"] == 0, r)
check("jami 60 XP", r["data"]["total"] == 60, r)

print()
if FAIL:
    print(f"{len(FAIL)} ta XATO")
    sys.exit(1)
print("Hammasi o'tdi")
