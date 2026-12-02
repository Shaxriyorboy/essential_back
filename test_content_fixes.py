"""So'z ma'lumotlari tuzatishlari: faqat eski qiymat mos kelganda, bir marta.

Ishga tushirish:  ./venv/bin/python test_content_fixes.py
"""
import json
import os
import sys

SCRATCH = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".test_tmp")
os.makedirs(SCRATCH, exist_ok=True)
DB_PATH = os.path.join(SCRATCH, "content_fixes_test.db")
if os.path.exists(DB_PATH):
    os.remove(DB_PATH)
os.environ["DATABASE_URL"] = "sqlite:///" + DB_PATH
os.environ["JWT_SECRET"] = "test-secret"

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import main  # noqa: E402,F401
from content_fixes import FIELDS, FIXES_PATH, apply_content_fixes  # noqa: E402
from database import SessionLocal, engine  # noqa: E402
from mnemonic_seed import SEED_PATH  # noqa: E402
from models import Word  # noqa: E402

FAIL = []


def check(label, cond, detail=""):
    print(("  OK   " if cond else "  XATO ") + label
          + ("" if cond else f"  -> {detail}"))
    if not cond:
        FAIL.append(label)


fixes = json.load(open(FIXES_PATH, encoding="utf-8"))
seed = {x["id"]: x for x in json.load(open(SEED_PATH, encoding="utf-8"))}
print("Fayl")
check("har bir maydon ruxsat etilgan", all(x["field"] in FIELDS for x in fixes))
check("yangi qiymat bo'sh emas", all(x["new"].strip() for x in fixes))
check("eski va yangi farq qiladi", all(x["old"] != x["new"] for x in fixes))
check("bir maydon bir marta", len({(x["id"], x["field"]) for x in fixes})
      == len(fixes))
check("so'z yozuvi seed bilan bir xil", all(
    seed[x["id"]]["word_en"] == x["word_en"] for x in fixes))
uz = {x["id"]: x["new"] for x in fixes if x["field"] == "word_uz"}
check("181 ta tarjima", len(uz) == 181, len(uz))
check("alter = o'zgartirmoq", uz.get(1701) == "o'zgartirmoq")
check("envy = hasad", uz.get(1711, "").startswith("hasad"))

print("Qo'llash")
s = SessionLocal()
by_id = {}
for x in fixes:
    by_id.setdefault(x["id"], {"word_en": x["word_en"]})[x["field"]] = x["old"]
for i, vals in by_id.items():
    s.add(Word(id=i, **vals))
s.commit()
target = fixes[0]
other = next(x for x in fixes if x["id"] != target["id"])
setattr(s.get(Word, target["id"]), target["field"], "Admin tuzatgan")
s.get(Word, other["id"]).word_en = "boshqa"
s.commit()
n = apply_content_fixes(engine)
s.expire_all()
skipped_words = {other["id"]}
expected = len([x for x in fixes if x["id"] not in skipped_words]) - 1
check("kutilgan son qo'llandi", n == expected, (n, expected))
check("admin o'zgarishi saqlandi",
      getattr(s.get(Word, target["id"]), target["field"]) == "Admin tuzatgan")
check("yozuvi boshqa so'zga tegilmadi", all(
    getattr(s.get(Word, other["id"]), x["field"]) == x["old"]
    for x in fixes if x["id"] == other["id"]))
check("qolganlari yangi qiymatda", all(
    getattr(s.get(Word, x["id"]), x["field"]) == x["new"]
    for x in fixes if x is not target and x["id"] not in skipped_words))
check("ikkinchi marta hech narsa qilmaydi", apply_content_fixes(engine) == 0)
check("fayl yo'q bo'lsa server yiqilmaydi",
      apply_content_fixes(engine, "/yo'q/fayl.json") == 0)
s.close()

print()
if FAIL:
    print(f"{len(FAIL)} ta tekshiruv o'tmadi")
    sys.exit(1)
print("Hammasi o'tdi")
