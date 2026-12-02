"""Ko'p tilli so'z kontenti (word_i18n.py) — seed, endpointlar, fallback.

Ishga tushirish:  python test_word_i18n.py
"""
import json
import os
import sys
import tempfile

SCRATCH = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".test_tmp")
os.makedirs(SCRATCH, exist_ok=True)
DB_PATH = os.path.join(SCRATCH, "i18n_test.db")
if os.path.exists(DB_PATH):
    os.remove(DB_PATH)
os.environ["DATABASE_URL"] = "sqlite:///" + DB_PATH
os.environ["JWT_SECRET"] = "test-secret"
os.environ["REMINDERS_SCHEDULER"] = "off"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi.testclient import TestClient  # noqa: E402
import main  # noqa: E402
import word_i18n  # noqa: E402
from auth import create_access_token  # noqa: E402
from database import SessionLocal, engine  # noqa: E402
from models import Book, Unit, User, Word, WordTranslation  # noqa: E402

FAIL = []


def check(label, cond, detail=""):
    print(("  OK   " if cond else "  XATO ") + label + ("" if cond else f"  -> {detail}"))
    if not cond:
        FAIL.append(label)


client = TestClient(main.app)
s = SessionLocal()
b = Book(name="B"); s.add(b); s.flush()
u = Unit(name="U", book_id=b.id); s.add(u); s.flush()
ws = []
for en, uz, mn in [("apple", "olma", "uz-mnem-apple"), ("river", "daryo", "uz-mnem-river"),
                   ("stone", "tosh", None), ("cloud", "bulut", "uz-mnem-cloud")]:
    w = Word(word_en=en, word_uz=uz, mnemonic=mn, definition=f"{en} def",
             example=f"I see the {en}.", word_classes="n", unit_id=u.id)
    s.add(w); s.flush(); ws.append(w)
user = User(email="i@t", google_sub="i"); s.add(user); s.commit()
W = {w.word_en: w.id for w in ws}
UNIT, UID = u.id, user.id
s.close()

print("1) Til aniqlash")


class R:
    def __init__(self, q=None, h=None):
        self.query_params = q or {}
        self.headers = h or {}


check("?lang=ru", word_i18n.request_lang(R({"lang": "ru"})) == "ru")
check("Accept-Language: ru-RU,en;q=0.8", word_i18n.request_lang(R(h={"accept-language": "ru-RU,en;q=0.8"})) == "ru")
check("hech narsa -> uz", word_i18n.request_lang(R()) == "uz")
check("query sarlavhadan ustun", word_i18n.request_lang(R({"lang": "en"}, {"accept-language": "ru"})) == "en")

print("\n2) Seed")
d = tempfile.mkdtemp()
json.dump([
    {"id": W["apple"], "word_en": "apple", "translation": "яблоко", "mnemonic": "ru-mnem-apple"},
    {"id": W["river"], "word_en": "river", "translation": "река", "mnemonic": ""},
    {"id": W["stone"], "word_en": "WRONG", "translation": "камень"},     # so'z mos emas
    {"id": 99999, "word_en": "ghost", "translation": "призрак"},          # yo'q so'z
    {"id": W["cloud"], "word_en": "cloud", "translation": "  "},          # bo'sh
], open(os.path.join(d, "ru.json"), "w"), ensure_ascii=False)
json.dump([{"id": W["apple"], "word_en": "apple", "translation": "x"}],
          open(os.path.join(d, "uz.json"), "w"))  # manba til — e'tiborsiz
n = word_i18n.seed_translations(engine, d)
check("faqat to'g'ri 2 ta qator qo'shildi", n == 2, n)
check("qayta ishga tushsa — qo'shilmaydi", word_i18n.seed_translations(engine, d) == 0)
db = SessionLocal()
t = db.query(WordTranslation).filter_by(word_id=W["apple"], lang="ru").one()
t.translation = "яблоко (admin)"; db.commit()
word_i18n.seed_translations(engine, d)
db.refresh(t)
check("admin tahriri saqlanadi", t.translation == "яблоко (admin)", t.translation)
t.translation = "яблоко"; db.commit(); db.close()
check("papka yo'q -> 0, xato yo'q", word_i18n.seed_translations(engine, "/nope") == 0)

print("\n3) /word/{unit} — tilga qarab")
r = client.get(f"/word/{UNIT}").json()["data"]
a = next(x for x in r if x["word_en"] == "apple")
check("til yo'q -> o'zbekcha", a["translation"] == "olma" and a["mnemonic"] == "uz-mnem-apple"
      and a["translation_lang"] == "uz", a)
r = client.get(f"/word/{UNIT}", headers={"Accept-Language": "ru"}).json()["data"]
a = next(x for x in r if x["word_en"] == "apple")
rv = next(x for x in r if x["word_en"] == "river")
st = next(x for x in r if x["word_en"] == "stone")
check("ru -> яблоко + ruscha mnemonika", a["translation"] == "яблоко" and a["mnemonic"] == "ru-mnem-apple", a)
check("word_uz o'zgarmaydi (eski ilovalar)", a["word_uz"] == "olma")
check("ruscha mnemonika bo'sh -> mnemonika yo'q (o'zbekchasi aralashmasin)",
      rv["translation"] == "река" and rv["mnemonic"] is None, rv)
check("tarjima yo'q -> o'zbekchaga qaytadi", st["translation"] == "tosh" and st["translation_lang"] == "uz", st)

print("\n4) Sessiya, quiz")
H = {"Authorization": f"Bearer {create_access_token(UID)}", "Accept-Language": "ru"}
r = client.get("/reviews/session", params={"local_date": "2026-12-02"}, headers=H)
items = (r.json().get("data") or {}).get("words") or []
ap = next((x for x in items if x["word_en"] == "apple"), None)
check("sessiya elementida translation=яблоко", ap is not None and ap["translation"] == "яблоко", r.text[:300])
r = client.get(f"/quiz/unit/{UNIT}", params={"count": 4}, headers={"Accept-Language": "ru"}).json()["data"]
qs = {q["correct"]: q["question"] for q in r}
check("quiz savoli ruscha", qs.get("apple") == "яблоко" and qs.get("stone") == "tosh", qs)

print("\n5) /languages")
r = client.get("/languages").json()["data"]
check("2/4 tarjima (<90%) -> faqat uz", [x["code"] for x in r] == ["uz"], r)
db = SessionLocal()
for en in ("stone", "cloud"):
    db.add(WordTranslation(word_id=W[en], lang="ru", translation=en + "-ru"))
db.commit(); db.close()
r = client.get("/languages").json()["data"]
check("4/4 -> uz va ru", [x["code"] for x in r] == ["uz", "ru"], r)

print("\n" + "=" * 60)
if FAIL:
    print(f"XATOLAR ({len(FAIL)}):")
    for f in FAIL:
        print("  - " + f)
    sys.exit(1)
print("I18N TEKSHIRUVLARI O'TDI")
