import random
import word_i18n
from word_i18n import request_lang
from fastapi import Depends, HTTPException, APIRouter
from fastapi.encoders import jsonable_encoder
from sqlalchemy.orm import Session
from models import Unit, Word, User
from database import get_db
from auth import get_current_user
from schemes import QuizSubmitModel
from streak import close_day, QUIZ_PASS_PERCENT
from progress import complete_unit_if_new

quiz_router = APIRouter(
    prefix='/quiz'
)


@quiz_router.get('/')
async def get_quiz():
    return {"message": "Bu sahifa savollar uchun"}


def pick_distractors(word: Word, pool: list, n: int = 3) -> list:
    """Noto'g'ri variantlarni BIR XIL so'z turkumidan tanlaydi.

    Avval tasodifiy tanlanardi: to'g'ri javob sifat bo'lib, qolgan uchtasi fe'l
    chiqishi mumkin edi — user so'zni bilmasa ham grammatikaga qarab topardi.
    `word_classes` bazada 100% to'ldirilgan, shuni ishlatamiz.

    Bir xil turkumda yetarli so'z bo'lmasa, qolgani umumiy fonddan to'ldiriladi.
    """
    same_pos = [w for w in pool
                if w.id != word.id and w.word_classes == word.word_classes]
    if len(same_pos) >= n:
        chosen = random.sample(same_pos, n)
    else:
        same_ids = {w.id for w in same_pos}
        rest = [w for w in pool if w.id != word.id and w.id not in same_ids]
        chosen = same_pos + random.sample(rest, min(n - len(same_pos), len(rest)))
    return [w.word_en for w in chosen]


def build_question(word: Word, all_words: list, options_count: int = 4, tmap=None):
    """Bitta so'z uchun savol va variantlar tuzadi"""
    correct_answer = word.word_en

    options = pick_distractors(word, all_words, options_count - 1) + [correct_answer]
    random.shuffle(options)

    return {
        "id": word.id,
        "question": word_i18n.localized(word, tmap or {})[0],
        "options": options,
        "correct": correct_answer
    }


@quiz_router.get("/book/{book_id}")
def get_book_quiz(book_id: int, count: int = 10, db: Session = Depends(get_db),
                  lang: str = Depends(request_lang)):
    # Shu book'ga tegishli unitlarni topamiz
    units = db.query(Unit).filter(Unit.book_id == book_id).all()
    if not units:
        raise HTTPException(status_code=404, detail="Kitob bo‘yicha unitlar topilmadi")

    # Shu unitlardan wordlarni yig'amiz
    words = db.query(Word).filter(Word.unit_id.in_([u.id for u in units])).all()
    if not words:
        raise HTTPException(status_code=404, detail="Kitob bo‘yicha so‘zlar topilmadi")

    selected = random.sample(words, min(count, len(words)))
    tmap = word_i18n.translations(db, [w.id for w in selected], lang)
    return jsonable_encoder({
        "success": True,
        "status_code": 200,
        "data": [build_question(w, words, tmap=tmap) for w in selected]
    })


@quiz_router.get("/unit/{unit_id}")
def get_unit_quiz(unit_id: int, count: int = 10, db: Session = Depends(get_db),
                  lang: str = Depends(request_lang)):
    words = db.query(Word).filter(Word.unit_id == unit_id).all()
    if not words:
        raise HTTPException(status_code=404, detail="Unit bo‘yicha so‘zlar topilmadi")

    selected = random.sample(words, min(count, len(words)))
    tmap = word_i18n.translations(db, [w.id for w in selected], lang)
    return jsonable_encoder({
        "success": True,
        "status_code": 200,
        "data": [build_question(w, words, tmap=tmap) for w in selected]
    })


@quiz_router.post("/submit")
def submit_quiz(
    body: QuizSubmitModel,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Quiz javoblarini SERVER baholaydi (client'ga ishonmaymiz) va natija
    >= 80% bo'lsa foydalanuvchining bugungi streakini yopadi.

    Kun client'ning mahalliy sanasi (`local_date`) bo'yicha hisoblanadi."""
    answers = body.answers
    total = len(answers)
    if total == 0:
        raise HTTPException(status_code=400, detail="Javoblar bo'sh")

    # So'zlarni bitta so'rovda olib, id -> to'g'ri javob (word_en) xaritasini tuzamiz
    word_ids = [a.word_id for a in answers]
    words = db.query(Word).filter(Word.id.in_(word_ids)).all()
    correct_by_id = {w.id: (w.word_en or "").strip().lower() for w in words}

    correct = 0
    for a in answers:
        right = correct_by_id.get(a.word_id)
        if right is not None and (a.answer or "").strip().lower() == right:
            correct += 1

    score = round(correct / total * 100)
    passed = score >= QUIZ_PASS_PERCENT

    streak = {
        "current_streak": user.current_streak or 0,
        "longest_streak": user.longest_streak or 0,
        "last_active_date": user.last_active_date,
        "increased": False,
    }
    completion = {
        "newly_completed": False,
        "already_completed": False,
        "book_id": None,
        "book_completed": False,
    }

    # Streak FAQAT yangi unit tugatilganda beriladi (kelishilgan qoida).
    # Shu sababli streak uchun unit_id majburiy — book quiz (aralash) streak bermaydi.
    if passed and body.unit_id is not None:
        completion = complete_unit_if_new(db, user.id, body.unit_id, score)
        if completion["newly_completed"]:
            streak = close_day(db, user, body.local_date, "quiz", score)
        # UnitCompletion'ni kafolatli saqlaymiz: close_day kun allaqachon
        # yopilgan bo'lsa commit qilmaydi, shuning uchun bu yerda commit qilamiz.
        db.commit()

    return jsonable_encoder({
        "success": True,
        "code": 200,
        "message": "Natija qabul qilindi",
        "data": {
            "score": score,
            "correct": correct,
            "total": total,
            "passed": passed,
            "pass_percent": QUIZ_PASS_PERCENT,
            "streak": streak,
            "completion": completion,
        },
    })
