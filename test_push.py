"""Push eslatmalari (reminders.py, reminder_texts.py, device_routes) — FCM MOCK.

Ishga tushirish:  python test_push.py
"""
import os
import re
import sys
from datetime import date, datetime, timedelta, timezone

SCRATCH = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".test_tmp")
os.makedirs(SCRATCH, exist_ok=True)
DB_PATH = os.path.join(SCRATCH, "push_test.db")
if os.path.exists(DB_PATH):
    os.remove(DB_PATH)
os.environ["DATABASE_URL"] = "sqlite:///" + DB_PATH
os.environ["JWT_SECRET"] = "test-secret"
os.environ["CRON_SECRET"] = "cron-secret-123"
os.environ["REMINDERS_SCHEDULER"] = "off"

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi.testclient import TestClient  # noqa: E402
import main  # noqa: E402
import push  # noqa: E402
import reminders  # noqa: E402
import reminder_texts as rt  # noqa: E402
from auth import create_access_token  # noqa: E402
from database import SessionLocal  # noqa: E402
from models import Book, Device, Unit, User, UserWord, Word  # noqa: E402

client = TestClient(main.app)
TODAY = date(2026, 12, 2)
# Toshkent UTC+5: 07:00 UTC = 12:00, 14:00 UTC = 19:00 mahalliy.
AT_12 = datetime(2026, 12, 2, 7, 0, tzinfo=timezone.utc)
AT_19 = datetime(2026, 12, 2, 14, 0, tzinfo=timezone.utc)
AT_15 = datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc)

FAIL = []


def check(label, cond, detail=""):
    print(("  OK   " if cond else "  XATO ") + label
          + ("" if cond else f"  -> {detail}"))
    if not cond:
        FAIL.append(label)


def d(n=0):
    return (TODAY + timedelta(days=n)).isoformat()


class U:  # decide() uchun yengil foydalanuvchi
    def __init__(self, last=None, streak=0, freezes=0):
        self.last_active_date = last
        self.current_streak = streak
        self.streak_freezes = freezes


def dec(user, hour, registered_on=None, due=0):
    return reminders.decide(user, TODAY, hour, registered_on, lambda: due)


# --- 1. decide() qoidalari ---------------------------------------------------
print("1) decide() — kimga, qachon, nima")
check("bugun faol -> None", dec(U(d(0), 5), 12) is None)
check("seriya xavfda, 12:00 -> streak_risk",
      dec(U(d(-1), 12), 12) == ("streak_risk", {"streak": 12}))
check("seriya xavfda, 20:00 -> yuboriladi", dec(U(d(-1), 12), 20) is not None)
check("seriya xavfda, 19:00 -> yo'q (faqat 12/20)", dec(U(d(-1), 12), 19) is None)
check("muzlatgich bor -> streak_risk_freeze",
      dec(U(d(-1), 5, 2), 12)[0] == "streak_risk_freeze")
check("1 kun o'tkazdi + muzlatgich -> hali saqlab qolsa bo'ladi",
      dec(U(d(-2), 5, 1), 12)[0] == "streak_risk")
check("2 kun o'tkazdi, muzlatgich yo'q -> winback (19:00)",
      dec(U(d(-2), 5, 0), 19) == ("winback_soft", {}))
check("kecha faol, seriyasiz, takrorlash bor -> review_due",
      dec(U(d(-1), 0), 19, due=7) == ("review_due", {"due": 7}))
check("kecha faol, seriyasiz, ish yo'q -> learn_new",
      dec(U(d(-1), 0), 19) == ("learn_new", {}))
check("5 kun -> winback_week", dec(U(d(-5)), 19)[0] == "winback_week")
check("4 kun -> hech narsa (har kuni bezovta qilmaymiz)", dec(U(d(-4)), 19) is None)
check("14 kun -> winback_restart", dec(U(d(-14)), 19)[0] == "winback_restart")
check("30 kun -> winback_last", dec(U(d(-30)), 19)[0] == "winback_last")
check("31+ kun -> to'xtaymiz", dec(U(d(-45)), 19) is None)
check("winback faqat 19:00 da", dec(U(d(-5)), 12) is None)
check("hali mashq qilmagan, 1-kun -> onboarding",
      dec(U(None), 19, registered_on=TODAY - timedelta(days=1)) == ("onboarding", {}))
check("hali mashq qilmagan, 3-kun -> yo'q",
      dec(U(None), 19, registered_on=TODAY - timedelta(days=3)) is None)
check("hali mashq qilmagan, ro'yxat sanasi noma'lum -> yo'q", dec(U(None), 19) is None)

# --- 2. Matnlar -------------------------------------------------------------
print("\n2) Matnlar — to'liqlik va almashish")
params = {"streak": 9, "due": 14, "lost": 15, "days": 3}
for cat, langs in rt.TEXTS.items():
    check(f"{cat}: uz/ru/en bor", set(langs) == set(rt.SUPPORTED), set(langs))
    counts = {len(v) for v in langs.values()}
    check(f"{cat}: tillarda variant soni teng (>=2)",
          len(counts) == 1 and min(counts) >= 2, counts)
    for lang, variants in langs.items():
        for i in range(len(variants)):
            day = TODAY + timedelta(days=i)
            title, body = rt.pick(cat, lang, 0, day, **params)
            if re.search(r"[{}]", title + body):
                FAIL.append(f"{cat}/{lang}: placeholder qoldi")
                print(f"  XATO {cat}/{lang}: {title} | {body}")
            if len(title) > 50 or len(body) > 120:
                FAIL.append(f"{cat}/{lang}: juda uzun")
                print(f"  XATO uzun {cat}/{lang}: {len(title)}/{len(body)} {title}")
a = rt.pick("winback_soft", "uz", 7, TODAY)
b = rt.pick("winback_soft", "uz", 7, TODAY + timedelta(days=1))
check("ketma-ket kunlarda variant boshqa", a != b, (a, b))
check("noma'lum til -> uz", rt.normalize_lang("de") == "uz")
check("'ru-RU' -> ru", rt.normalize_lang("ru-RU") == "ru")
check("seriya keyingi kun soni", "10" in rt.TEXTS["streak_risk"]["uz"][3][1].format(
    streak=9, streak_next=10))

# --- 3. run_reminders: yuborish, til, takror yo'q, prune --------------------
print("\n3) run_reminders (FCM mock)")
s = SessionLocal()
book = Book(name="B"); s.add(book); s.flush()
unit = Unit(name="U", book_id=book.id); s.add(unit); s.flush()
word = Word(word_en="apple", word_uz="olma", unit_id=unit.id); s.add(word); s.flush()


def mk_user(**kw):
    u = User(**kw); s.add(u); s.flush(); return u


u_active = mk_user(email="a@t", google_sub="a", last_active_date=d(0), current_streak=3)
u_streak = mk_user(email="s@t", google_sub="s", last_active_date=d(-1), current_streak=12)
u_week = mk_user(email="w@t", google_sub="w", last_active_date=d(-5))
u_dead = mk_user(email="x@t", google_sub="x", last_active_date=d(-1), current_streak=2)
u_badtz = mk_user(email="b@t", google_sub="b", last_active_date=d(-1), current_streak=4)
u_new = mk_user(email="n@t", google_sub="n")
s.add(UserWord(user_id=u_week.id, word_id=word.id, stage=1, due_date=d(0)))
created = datetime(2026, 12, 1, 9, 0)
for tok, uid, loc, tz in [
    ("t-active", u_active.id, "uz", "Asia/Tashkent"),
    ("t-streak-uz", u_streak.id, "uz", "Asia/Tashkent"),
    ("t-streak-ru", u_streak.id, "ru", "Asia/Tashkent"),
    ("t-week", u_week.id, "en", "Asia/Tashkent"),
    ("dead-token", u_dead.id, "uz", "Asia/Tashkent"),
    ("t-badtz", u_badtz.id, "uz", "Not/AZone"),
    ("t-new", u_new.id, None, "Asia/Tashkent"),
]:
    s.add(Device(token=tok, user_id=uid, locale=loc, timezone=tz,
                 platform="android", created_at=created))
s.commit()
IDS = {"active": u_active.id, "streak": u_streak.id, "week": u_week.id}
s.close()

sent = []


def fake_send(token, title, body, data=None):
    sent.append({"token": token, "title": title, "body": body,
                 "type": (data or {}).get("type")})
    return (False, True) if token == "dead-token" else (True, False)


push.is_configured = lambda: True
push.send_to_token = fake_send

db = SessionLocal()
r = reminders.run_reminders(db, now_utc=AT_12)
toks = {x["token"] for x in sent}
check("12:00 — seriya xavfdagi userning IKKALA qurilmasiga",
      {"t-streak-uz", "t-streak-ru"} <= toks, toks)
ru = next(x for x in sent if x["token"] == "t-streak-ru")
uz = next(x for x in sent if x["token"] == "t-streak-uz")
check("ru qurilmaga ruscha matn", re.search("[а-яА-Я]", ru["body"]) is not None, ru)
check("uz qurilmaga o'zbekcha matn", re.search("[а-яА-Я]", uz["body"]) is None, uz)
check("seriya soni matnda", "12" in uz["title"] + uz["body"], uz)
check("bugun faol userga yo'q", "t-active" not in toks)
check("12:00 da winback yo'q", "t-week" not in toks)
check("noto'g'ri zona — o'tkazib yuboriladi", "t-badtz" not in toks)
check("o'lik token o'chirildi", r["pruned"] == 1 and
      db.query(Device).filter(Device.token == "dead-token").first() is None, r)

n = len(sent)
r2 = reminders.run_reminders(db, now_utc=AT_12 + timedelta(minutes=10))
check("shu soatda qayta ishga tushsa — takror yo'q", len(sent) == n, sent[n:])

reminders.run_reminders(db, now_utc=AT_15)
check("15:00 — hech kimga yo'q", len(sent) == n, sent[n:])

reminders.run_reminders(db, now_utc=AT_19)
new = {x["token"]: x for x in sent[n:]}
check("19:00 — 5 kunlik userga winback (en)", new.get("t-week", {}).get("type") == "winback_week", new)
check("en qurilmaga inglizcha", "t-week" in new and re.search("[а-яА-Я]", new["t-week"]["body"]) is None)
check("19:00 — yangi userga onboarding (uz default)", new.get("t-new", {}).get("type") == "onboarding", new)
check("19:00 — seriya useriga yo'q (12/20 da)", "t-streak-uz" not in new)

n = len(sent)
reminders.run_reminders(db, now_utc=AT_19 + timedelta(hours=1))
new = {x["token"] for x in sent[n:]}
check("20:00 — seriya useriga ikkinchi eslatma", "t-streak-uz" in new, new)
db.close()

push.is_configured = lambda: False
r = reminders.run_reminders(SessionLocal(), now_utc=AT_12)
check("FCM sozlanmagan -> xato belgisi, yiqilmaydi", r.get("error") == "fcm_not_configured", r)
push.is_configured = lambda: True

# --- 4. Endpointlar ---------------------------------------------------------
print("\n4) Endpointlar")
r = client.post("/devices/send-reminders", headers={"X-Cron-Secret": "wrong"})
check("noto'g'ri secret -> 401", r.status_code == 401, r.status_code)
r = client.post("/devices/send-reminders?category=nope",
                headers={"X-Cron-Secret": "cron-secret-123"})
check("noma'lum kategoriya -> 400", r.status_code == 400, r.status_code)
n = len(sent)
r = client.post("/devices/send-reminders?category=winback_soft",
                headers={"X-Cron-Secret": "cron-secret-123"})
check("test kategoriya -> hammaga yuboriladi",
      r.status_code == 200 and len(sent) > n and
      all(x["type"] == "winback_soft" for x in sent[n:]), r.json())

token = create_access_token(IDS["active"])
hdr = {"Authorization": f"Bearer {token}"}
r = client.post("/devices", json={"token": "t-reg", "platform": "ios",
                                  "timezone": "Europe/Moscow", "locale": "ru-RU"},
                headers=hdr)
check("ro'yxat -> 200", r.status_code == 200, r.text)
check("server_reminders = False (scheduler o'chiq)",
      r.json()["data"] == {"server_reminders": False}, r.json())
dv = SessionLocal().query(Device).filter(Device.token == "t-reg").first()
check("til saqlandi (ru)", dv is not None and dv.locale == "ru", dv and dv.locale)

r = client.get("/devices/push-status")
check("push-status -> 200 va maydonlar",
      r.status_code == 200 and {"fcm_configured", "scheduler_running", "last_run_at"}
      <= set(r.json()["data"]), r.text)

print("\n" + "=" * 60)
if FAIL:
    print(f"XATOLAR ({len(FAIL)}):")
    for f in FAIL:
        print("  - " + f)
    sys.exit(1)
print("PUSH TEKSHIRUVLARI O'TDI")
