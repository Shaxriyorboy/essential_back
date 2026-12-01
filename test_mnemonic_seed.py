"""Mnemonika seed: to'liqlik, ID+so'z mosligi, mavjud matnni saqlash.

Ishga tushirish:  ./venv/bin/python test_mnemonic_seed.py
"""
import json
import os
import sys

SCRATCH = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".test_tmp")
os.makedirs(SCRATCH, exist_ok=True)
DB_PATH = os.path.join(SCRATCH, "mnemonic_seed_test.db")
if os.path.exists(DB_PATH):
    os.remove(DB_PATH)
os.environ["DATABASE_URL"] = "sqlite:///" + DB_PATH
os.environ["JWT_SECRET"] = "test-secret"

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import main  # noqa: E402,F401
from database import SessionLocal, engine  # noqa: E402
from mnemonic_seed import SEED_PATH, seed_mnemonics  # noqa: E402
from models import Word  # noqa: E402
from sqlalchemy import case, update  # noqa: E402
from sqlalchemy.dialects import postgresql  # noqa: E402

FAIL = []


def check(label, cond, detail=""):
    print(("  OK   " if cond else "  XATO ") + label
          + ("" if cond else f"  -> {detail}"))
    if not cond:
        FAIL.append(label)


seed = json.load(open(SEED_PATH, encoding="utf-8"))
by_id = {x["id"]: x for x in seed}
print("Fayl")
check("3600 ta, ID'lar 1..3600", sorted(by_id) == list(range(1, 3601))
      and len(seed) == 3600, len(seed))
check("bo'sh matn yo'q", all(x["mnemonic"].strip() for x in seed))
check("takror matn yo'q", len({x["mnemonic"] for x in seed}) == 3600)

print("Yuklash")
check("bo'sh bazada xatosiz 0 qaytaradi", seed_mnemonics(engine) == 0)
s = SessionLocal()
for x in seed:
    s.add(Word(id=x["id"], word_en=x["word_en"], word_uz="-"))
s.add(Word(id=9001, word_en="extra", word_uz="-"))
s.commit()
s.get(Word, 10).mnemonic = "Admin yozgan matn"
s.get(Word, 11).mnemonic = ""
s.get(Word, 12).word_en = "boshqa so'z"
s.get(Word, 13).word_en = "  " + by_id[13]["word_en"].upper() + " "
s.commit()
n = seed_mnemonics(engine)
s.expire_all()
check("3598 ta to'ldirildi", n == 3598, n)
check("mavjud matn saqlandi", s.get(Word, 10).mnemonic == "Admin yozgan matn")
check("bo'sh satr to'ldirildi", s.get(Word, 11).mnemonic == by_id[11]["mnemonic"])
check("yozuvi boshqa so'z tegilmadi", s.get(Word, 12).mnemonic is None)
check("registr/bo'shliq farqi xalaqit bermaydi",
      s.get(Word, 13).mnemonic == by_id[13]["mnemonic"])
check("seed'da yo'q so'z tegilmadi", s.get(Word, 9001).mnemonic is None)
check("har bir matn o'z ID'sida", all(
    s.get(Word, i).mnemonic == by_id[i]["mnemonic"]
    for i in by_id if i not in (10, 12)))
check("ikkinchi marta hech narsa yozmaydi", seed_mnemonics(engine) == 0)
s.close()

print("Chidamlilik")
check("fayl yo'q bo'lsa server yiqilmaydi",
      seed_mnemonics(engine, "/yo'q/fayl.json") == 0)
t = Word.__table__
sql = str(update(t).where(t.c.id.in_([1, 2])).values(
    mnemonic=case({1: "a", 2: "b"}, value=t.c.id)
).compile(dialect=postgresql.dialect()))
check("Postgres uchun SQL tuziladi", "CASE word.id WHEN" in sql, sql)

print()
if FAIL:
    print(f"{len(FAIL)} ta tekshiruv o'tmadi")
    sys.exit(1)
print("Hammasi o'tdi")
