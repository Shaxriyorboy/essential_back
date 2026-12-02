"""So'z kontentini foydalanuvchi tilida berish (ko'p tilli tuzilma).

Manba til — o'zbek: `word.word_uz` va `word.mnemonic` ustunlari. Boshqa tillar
`word_translations` jadvalida (har til uchun bitta qator). Yangi til qo'shish:
`content/<lang>.json` faylini qo'shish kifoya — server ishga tushganda yuklanadi
(`seed_translations`), kod o'zgarmaydi.

Til so'rovdan olinadi: `?lang=ru` yoki `Accept-Language: ru` sarlavhasi.
Til ko'rsatilmasa yoki tarjima yo'q bo'lsa — o'zbekcha (eski ilovalar uchun
hech narsa o'zgarmaydi).
"""
import json
import os

from fastapi import APIRouter, Depends, Request
from fastapi.encoders import jsonable_encoder
from sqlalchemy import func, select

from database import get_db
from models import Word, WordTranslation

SOURCE_LANG = "uz"
LANG_NAMES = {"uz": "O'zbekcha", "ru": "Русский", "en": "English"}
CONTENT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "content")
# Til "tayyor" hisoblanishi uchun so'zlarning shuncha qismi tarjima qilingan bo'lsin.
READY_SHARE = 0.9


def normalize(code) -> str:
    return (code or "").strip().lower().replace("_", "-").split("-")[0][:3]


def request_lang(request: Request) -> str:
    """FastAPI dependency: so'rov tili (`?lang=` > `Accept-Language`)."""
    code = request.query_params.get("lang")
    if not code:
        header = request.headers.get("accept-language") or ""
        code = header.split(",")[0]
    return normalize(code) or SOURCE_LANG


def translations(db, word_ids, lang: str) -> dict:
    """{word_id: WordTranslation} — manba til uchun bo'sh."""
    if lang == SOURCE_LANG or not word_ids:
        return {}
    rows = (db.query(WordTranslation)
            .filter(WordTranslation.lang == lang,
                    WordTranslation.word_id.in_(list(word_ids)))
            .all())
    return {r.word_id: r for r in rows}


def localized(word, tmap: dict):
    """(tarjima, mnemonika, til) — tarjima bo'lmasa o'zbekcha."""
    t = tmap.get(word.id)
    if t is not None and t.translation:
        return t.translation, (t.mnemonic or None), t.lang
    return word.word_uz, word.mnemonic, SOURCE_LANG


def available_languages(db) -> list:
    """Kontenti tayyor tillar (manba til har doim bor)."""
    total = db.query(func.count(Word.id)).scalar() or 0
    out = [{"code": SOURCE_LANG, "name": LANG_NAMES[SOURCE_LANG], "words": total}]
    rows = (db.query(WordTranslation.lang, func.count(WordTranslation.id))
            .group_by(WordTranslation.lang).all())
    for lang, n in sorted(rows):
        if total and n >= total * READY_SHARE:
            out.append({"code": lang, "name": LANG_NAMES.get(lang, lang), "words": n})
    return out


def seed_translations(engine, content_dir: str = CONTENT_DIR) -> int:
    """`content/<lang>.json` fayllarini yuklaydi. Idempotent.

    Faqat YO'Q qatorlar qo'shiladi — admin keyin tahrirlagan tarjima
    qayta yozilmaydi. So'z `id` VA `word_en` mos kelsagina (boshqa bazaga
    noto'g'ri tarjima tushmasin). Xato serverni yiqitmaydi.
    """
    if not os.path.isdir(content_dir):
        return 0
    added = 0
    try:
        with engine.begin() as conn:
            words = {r.id: (r.word_en or "").strip().lower()
                     for r in conn.execute(select(Word.id, Word.word_en))}
            for name in sorted(os.listdir(content_dir)):
                if not name.endswith(".json"):
                    continue
                lang = normalize(name[:-5])
                if not lang or lang == SOURCE_LANG:
                    continue
                with open(os.path.join(content_dir, name), encoding="utf-8") as f:
                    items = json.load(f)
                have = {r[0] for r in conn.execute(
                    select(WordTranslation.word_id).where(WordTranslation.lang == lang))}
                batch = []
                for it in items:
                    wid = it.get("id")
                    if wid in have or wid not in words:
                        continue
                    if words[wid] != (it.get("word_en") or "").strip().lower():
                        continue
                    if not (it.get("translation") or "").strip():
                        continue
                    batch.append({
                        "word_id": wid, "lang": lang,
                        "translation": it["translation"].strip(),
                        "mnemonic": (it.get("mnemonic") or "").strip() or None,
                    })
                for i in range(0, len(batch), 500):
                    conn.execute(WordTranslation.__table__.insert(), batch[i:i + 500])
                added += len(batch)
                print(f"[i18n] {lang}: +{len(batch)} (jami fayl: {len(items)})")
    except Exception as e:  # server ishga tushishi to'xtamasin
        print(f"[i18n] seed xatosi: {type(e).__name__}: {e}")
        return 0
    return added


i18n_router = APIRouter(prefix='/languages')


@i18n_router.get('')
def list_languages(db=Depends(get_db)):
    """Kontenti tayyor tillar — ilova til tanlovida faqat shularni ko'rsatadi."""
    return jsonable_encoder({
        'success': True, 'code': 200, 'message': 'OK',
        'data': available_languages(db),
    })
