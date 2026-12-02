"""Placement test — foydalanuvchi qaysi kitobdan boshlashi kerakligini
aniqlaydi. Har bir kitobdan bir nechta so'z tasodifiy tanlanadi (kamida 20 ta
savol), natijaga qarab tavsiya etilgan kitob hisoblanadi.

Test STATELESS: server hech qanday oraliq holat saqlamaydi, shuning uchun
foydalanuvchi xohlagan payt qayta topshirishi mumkin — hech qanday "bir
martalik" cheklov yo'q.
"""
import random
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from fastapi.encoders import jsonable_encoder
from sqlalchemy.orm import Session

import srs
import word_i18n
from word_i18n import request_lang
from auth import get_current_user
from database import get_db
from models import Book, Unit, User, Word
from schemes import PlacementSubmitModel

placement_router = APIRouter(prefix='/placement')

MIN_QUESTIONS = 20
PASS_THRESHOLD = 0.70  # shundan past aniqlik — "bu kitobni hali bilmaydi"


def _ok(message: str, data):
    return jsonable_encoder({
        "success": True, "code": 200, "message": message, "data": data,
    })


@placement_router.get('/test')
def get_placement_test(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    lang: str = Depends(request_lang),
):
    """Har kitobdan bir nechta so'z — jami kamida `MIN_QUESTIONS` ta savol.

    Savollar kitob tartibida (oson -> qiyin) qaytadi, shuning uchun client
    ularni progress-bar bilan ketma-ket ko'rsatishi kifoya.
    """
    books = db.query(Book).order_by(Book.id).all()
    if not books:
        raise HTTPException(status_code=404, detail="Kitoblar topilmadi")

    words_by_book = {}
    for b in books:
        words = (
            db.query(Word)
            .join(Unit, Unit.id == Word.unit_id)
            .filter(Unit.book_id == b.id)
            .all()
        )
        if words:
            words_by_book[b.id] = words

    if not words_by_book:
        raise HTTPException(status_code=404, detail="So'zlar topilmadi")

    per_book = max(1, -(-MIN_QUESTIONS // len(words_by_book)))  # ceil
    all_words = [w for ws in words_by_book.values() for w in ws]

    questions = []
    for b in books:
        pool = words_by_book.get(b.id)
        if not pool:
            continue
        picked = random.sample(pool, min(per_book, len(pool)))
        tmap = word_i18n.translations(db, [x.id for x in picked], lang)
        for w in picked:
            distractor_pool = [
                x for x in all_words
                if x.id != w.id and x.word_en != w.word_en
            ]
            distractors = random.sample(
                distractor_pool, min(3, len(distractor_pool)))
            options = [w.word_en] + [d.word_en for d in distractors]
            random.shuffle(options)
            questions.append({
                'word_id': w.id,
                'book_id': b.id,
                'prompt': word_i18n.localized(w, tmap)[0],
                'options': options,
            })

    return _ok("Test", {'questions': questions})


@placement_router.post('/submit')
def submit_placement_test(
    body: PlacementSubmitModel,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Javoblarni kitob bo'yicha guruhlab baholaydi va tavsiya etilgan
    kitobni aniqlaydi: aniqlik `PASS_THRESHOLD`dan PASTGA tushgan BIRINCHI
    kitob (hammasi o'tsa — eng oxirgi/yuqori kitob).

    `selectable_books` — tavsiya etilgan kitobgacha (shu jumladan) bo'lgan
    ro'yxat, foydalanuvchi pastroq kitobni ham tanlab boshlashi uchun.
    """
    if not body.answers:
        raise HTTPException(status_code=400, detail="Javoblar bo'sh")

    word_ids = [a.word_id for a in body.answers]
    words = {w.id: w for w in db.query(Word).filter(Word.id.in_(word_ids)).all()}
    unit_ids = {w.unit_id for w in words.values()}
    unit_to_book = {
        u.id: u.book_id
        for u in db.query(Unit).filter(Unit.id.in_(unit_ids)).all()
    }

    per_book_stats = {}  # book_id -> [correct, total]
    for a in body.answers:
        w = words.get(a.word_id)
        if w is None:
            continue
        book_id = unit_to_book.get(w.unit_id)
        if book_id is None:
            continue
        stat = per_book_stats.setdefault(book_id, [0, 0])
        stat[1] += 1
        if srs.is_answer_correct(a.answer, w.word_en):
            stat[0] += 1

    books = db.query(Book).order_by(Book.id).all()
    per_book_results = []
    recommended_book_id = None
    for b in books:
        stat = per_book_stats.get(b.id)
        if stat is None:
            continue
        correct, total = stat
        accuracy = correct / total if total else 0
        per_book_results.append({
            'book_id': b.id,
            'book_name': b.name,
            'correct': correct,
            'total': total,
            'accuracy': round(accuracy * 100),
        })
        if accuracy < PASS_THRESHOLD and recommended_book_id is None:
            recommended_book_id = b.id

    if recommended_book_id is None and per_book_results:
        # Hamma kitobdan o'tdi — eng yuqori (oxirgi) kitob tavsiya qilinadi.
        recommended_book_id = per_book_results[-1]['book_id']

    selectable_books = [
        {'id': b.id, 'name': b.name}
        for b in books
        if recommended_book_id is not None and b.id <= recommended_book_id
    ]

    if recommended_book_id is not None:
        user.last_placement_book_id = recommended_book_id
        user.last_placement_at = datetime.now(timezone.utc)
        db.commit()

    return _ok("Natija", {
        'recommended_book_id': recommended_book_id,
        'per_book': per_book_results,
        'selectable_books': selectable_books,
    })
