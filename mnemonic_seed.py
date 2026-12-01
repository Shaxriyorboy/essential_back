"""Tayyor mnemonikalarni (`mnemonics_seed.json`) bazaga yuklaydi.

Server har ishga tushganda chaqiriladi va idempotent:
- so'z ID va inglizcha yozuvi bo'yicha mos kelsagina to'ldiriladi (bir xil
  yozilgan so'zlar bor, ID esa baza qayta import qilinsa siljishi mumkin);
- faqat bo'sh mnemonika to'ldiriladi, mavjud matn o'zgartirilmaydi.

Xato bo'lsa log yoziladi, lekin server ishga tushishiga to'sqinlik qilmaydi.
"""
import json
import os

from sqlalchemy import case, or_, select, update

from models import Word

SEED_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "mnemonics_seed.json")
# Uzoqdagi bazaga 3600 ta alohida so'rov sekin — guruhlab yozamiz.
BATCH_SIZE = 200


def _norm(value):
    return (value or "").strip().lower()


def seed_mnemonics(engine, path=SEED_PATH):
    """To'ldirilgan so'zlar sonini qaytaradi (xato bo'lsa 0)."""
    table = Word.__table__
    is_empty = or_(table.c.mnemonic.is_(None), table.c.mnemonic == "")
    try:
        with engine.begin() as conn:
            rows = conn.execute(
                select(table.c.id, table.c.word_en).where(is_empty)).all()
            if not rows:
                return 0
            with open(path, encoding="utf-8") as f:
                seed = {item["id"]: item for item in json.load(f)}

            texts = {}
            mismatched = 0
            for word_id, word_en in rows:
                item = seed.get(word_id)
                if item is None:
                    continue
                if _norm(item["word_en"]) != _norm(word_en):
                    mismatched += 1
                    continue
                texts[word_id] = item["mnemonic"]

            ids = sorted(texts)
            for start in range(0, len(ids), BATCH_SIZE):
                chunk = ids[start:start + BATCH_SIZE]
                conn.execute(
                    update(table)
                    .where(table.c.id.in_(chunk), is_empty)
                    .values(mnemonic=case(
                        {i: texts[i] for i in chunk}, value=table.c.id)))
        print(f"[mnemonic_seed] to'ldirildi: {len(ids)}, "
              f"mos kelmadi: {mismatched}", flush=True)
        return len(ids)
    except Exception as e:  # noqa: BLE001 — seed serverni to'xtatmasin
        print(f"[mnemonic_seed] xato: {type(e).__name__}: {e}"[:500],
              flush=True)
        return 0
