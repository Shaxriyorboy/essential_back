"""So'z ma'lumotlaridagi aniqlangan xatolarni (`content_fixes.json`) tuzatadi.

Har bir yozuv: id, word_en, field, old, new. Maydon faqat ID va inglizcha
yozuv mos kelsa VA uning joriy qiymati aynan `old` bo'lsa almashtiriladi.
Shu tufayli tuzatish bir marta qo'llanadi, admin keyinroq qo'lda kiritgan
o'zgarishlar esa hech qachon ustidan yozilmaydi.

Server har ishga tushganda chaqiriladi. Xato bo'lsa log yoziladi, lekin server
ishga tushishiga to'sqinlik qilmaydi.
"""
import json
import os

from sqlalchemy import case, select, update

from models import Word

FIXES_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "content_fixes.json")
FIELDS = ("word_uz", "definition", "example", "word_classes", "mnemonic")
BATCH_SIZE = 200


def _norm(value):
    return (value or "").strip().lower()


def apply_content_fixes(engine, path=FIXES_PATH):
    """Qo'llangan tuzatishlar sonini qaytaradi (xato bo'lsa 0)."""
    table = Word.__table__
    try:
        with open(path, encoding="utf-8") as f:
            fixes = [x for x in json.load(f) if x["field"] in FIELDS]
        ids = sorted({x["id"] for x in fixes})
        with engine.begin() as conn:
            current = {}
            for start in range(0, len(ids), 500):
                chunk = ids[start:start + 500]
                cols = [table.c.id, table.c.word_en] + [table.c[f] for f in FIELDS]
                for row in conn.execute(select(*cols).where(table.c.id.in_(chunk))):
                    current[row.id] = row._mapping

            todo = {f: {} for f in FIELDS}
            skipped = 0
            for fix in fixes:
                row = current.get(fix["id"])
                if row is None or _norm(row["word_en"]) != _norm(fix["word_en"]):
                    skipped += 1
                    continue
                if (row[fix["field"]] or "") == (fix["old"] or ""):
                    todo[fix["field"]][fix["id"]] = fix["new"]

            applied = 0
            for field, values in todo.items():
                keys = sorted(values)
                for start in range(0, len(keys), BATCH_SIZE):
                    chunk = keys[start:start + BATCH_SIZE]
                    conn.execute(
                        update(table)
                        .where(table.c.id.in_(chunk))
                        .values({field: case(
                            {i: values[i] for i in chunk}, value=table.c.id)}))
                    applied += len(chunk)
        print(f"[content_fixes] qo'llandi: {applied}, "
              f"so'z mos kelmadi: {skipped}", flush=True)
        return applied
    except Exception as e:  # noqa: BLE001 — tuzatish serverni to'xtatmasin
        print(f"[content_fixes] xato: {type(e).__name__}: {e}"[:500],
              flush=True)
        return 0
