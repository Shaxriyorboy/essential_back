"""Kontentni o'zgartiradigan endpointlar X-Admin-Secret'siz ishlamasligi kerak.

Ishga tushirish:  ./venv/bin/python test_admin_protection.py
"""
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
SCRATCH = os.path.join(ROOT, ".test_tmp")
os.makedirs(SCRATCH, exist_ok=True)
DB_PATH = os.path.join(SCRATCH, "admin_test.db")
if os.path.exists(DB_PATH):
    os.remove(DB_PATH)
# MUHIM: lokal SQLite — bu test import(replace) ni ham chaqiradi
os.environ["DATABASE_URL"] = "sqlite:///" + DB_PATH
os.environ["JWT_SECRET"] = "test-secret"
os.environ["ADMIN_SECRET"] = "test-admin"
sys.path.insert(0, ROOT)

from fastapi.testclient import TestClient  # noqa: E402
import main  # noqa: E402
import speaking_routes  # noqa: E402
from auth import get_current_user  # noqa: E402
from database import SessionLocal  # noqa: E402
from models import Book, Unit, Word  # noqa: E402

client = TestClient(main.app)
ADMIN = {"X-Admin-Secret": "test-admin"}
FAIL = []


def check(label, cond, detail=""):
    print(("  OK   " if cond else "  XATO ") + label
          + ("" if cond else f"  -> {detail}"))
    if not cond:
        FAIL.append(label)


s = SessionLocal()
book = Book(name="Essential 1")
s.add(book); s.flush()
unit = Unit(name="Unit 1", history="", book_id=book.id)
s.add(unit); s.flush()
s.add(Word(word_en="apple", word_uz="olma", comment="", definition="",
           phonetic="", example="", word_classes="", unit_id=unit.id))
s.commit()


def counts():
    db = SessionLocal()
    try:
        return (db.query(Book).count(), db.query(Unit).count(),
                db.query(Word).count())
    finally:
        db.close()


WORD = {"word_en": "x", "word_uz": "x", "comment": "", "definition": "",
        "phonetic": "", "example": "", "word_classes": "",
        "isFavorite": False, "unit_id": 1}
UNIT = {"name": "x", "history": "", "book_id": 1}
PROTECTED = [
    ("POST", "/book/add-book", {"name": "x"}),
    ("PUT", "/book/edit-book/1", {"name": "x"}),
    ("DELETE", "/book/delete-book?id=1", None),
    ("POST", "/unit/add-unit", UNIT),
    ("PUT", "/unit/edit-unit/1", UNIT),
    ("DELETE", "/unit/delete-unit/1", None),
    ("POST", "/word/add-word", WORD),
    ("PUT", "/word/edit-word/1", WORD),
    ("DELETE", "/word/delete-word?id=1", None),
    ("POST", "/data/import", {"mode": "replace", "data": []}),
    ("GET", "/data/export", None),
]

print("Kalitsiz va noto'g'ri kalit bilan — 403")
before = counts()
for method, url, body in PROTECTED:
    for name, headers in (("kalitsiz", {}),
                          ("noto'g'ri kalit", {"X-Admin-Secret": "wrong"})):
        r = client.request(method, url, json=body, headers=headers)
        check(f"{method} {url} ({name})", r.status_code == 403, r.status_code)
check("hech narsa o'zgarmadi", counts() == before, counts())

print("Serverda ADMIN_SECRET yo'q bo'lsa — hammasi yopiq")
speaking_routes.ADMIN_SECRET = ""
for headers in ({}, {"X-Admin-Secret": ""}):
    r = client.post("/data/import", json={"mode": "replace", "data": []},
                    headers=headers)
    check("bo'sh kalit rad etiladi", r.status_code == 403, r.status_code)
check("ma'lumot joyida", counts() == before, counts())
speaking_routes.ADMIN_SECRET = "test-admin"

print("Ilova ishlatadigan o'qish endpointlari ochiq qoldi")
for url in ("/book/all-book", "/unit/1", "/word/1", "/stats/", "/quiz/unit/1"):
    r = client.get(url)
    check(f"GET {url}", r.status_code == 200, r.status_code)

print("To'g'ri kalit bilan admin panel ishlaydi")
for method, url, body in (PROTECTED[0], PROTECTED[1], PROTECTED[3],
                          PROTECTED[4], PROTECTED[6], PROTECTED[7],
                          PROTECTED[10], PROTECTED[8], PROTECTED[5],
                          PROTECTED[2], PROTECTED[9]):
    r = client.request(method, url, json=body, headers=ADMIN)
    check(f"{method} {url}",
          r.status_code in (200, 201, 202) and r.json().get("success"),
          (r.status_code, r.text[:200]))
check("import(replace) bazani tozaladi", counts() == (0, 0, 0), counts())

print("Yangi himoyasiz yozish endpointi qo'shilib qolmagan")
# Login/token endpointlari o'z tekshiruviga ega; qolganlari o'z kalitini tekshiradi
OWN_CHECK = {"/auth/google", "/auth/apple", "/auth/refresh", "/auth/logout",
             "/devices/send-reminders", "/telegram/webhook",
             "/telegram/set-webhook"}
GUARDS = {speaking_routes.require_admin_secret, get_current_user}


def guarded(dependant):
    return any(d.call in GUARDS or guarded(d) for d in dependant.dependencies)


for route in main.app.routes:
    writes = getattr(route, "methods", set()) & {"POST", "PUT", "PATCH", "DELETE"}
    if writes and hasattr(route, "dependant") and route.path not in OWN_CHECK:
        if not guarded(route.dependant):
            check(f"{sorted(writes)} {route.path}", False, "himoyasiz")
check("ro'yxat tekshirildi", True)

print()
if FAIL:
    print(f"{len(FAIL)} ta XATO")
    sys.exit(1)
print("Hammasi o'tdi")
