"""AI mnemonika (xotira ilgagi) — so'zlarga LLM orqali oldindan generatsiya
qilinadigan eslab qolish ilgaklari.

Har bir so'z uchun BIR MARTA (admin panel orqali batch) generatsiya qilinadi
va `word.mnemonic` ustuniga saqlanadi — barcha foydalanuvchilarga bir xil,
keshlangan holda qaytadi (`GET /word/{unit_id}` orqali), shuning uchun
foydalanuvchi tomonda hech qanday kutish yoki alohida so'rov kerak emas.
"""
import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.encoders import jsonable_encoder
from sqlalchemy.orm import Session

from database import get_db
from llm import LLMError, generate_chat
from models import Word
from speaking_routes import require_admin_secret

mnemonic_router = APIRouter(prefix='/admin/words')

_SYSTEM_INSTRUCTION = (
    "Sen ingliz tili o'quvchilariga so'zlarni yodda saqlashda yordam beruvchi "
    "mnemonika (xotira ilgagi) yaratuvchi yordamchisan. Har bir so'z uchun "
    "QISQA (1-2 gap), o'zbek tilida yozilgan, esda qolarli assotsiatsiya yoki "
    "mini-hikoya yarat. Eng yaxshi usul — so'zning inglizcha talaffuzini "
    "o'zbekcha tanish bo'g'inlarga bo'lib, ma'no bilan bog'lovchi vizual yoki "
    "kulgili obraz yaratish (masalan: \"abandon\" so'zi \"e-BEND-en\" deb "
    "eshitiladi — \"bir bandni (to'siqni) tashlab, undan chiqib ketish\" kabi "
    "tasvirlash mumkin). Mnemonika aniq, tabiiy o'zbek tilida yozilgan va "
    "so'zning ma'nosiga mos bo'lsin. Har bir kirish so'zi uchun ANIQ bitta "
    "chiqish elementi (bir xil `id` bilan) qaytar, boshqa hech narsa qo'shma."
)

# "Oddiy" (Gemini-uslubidagi) sxema — Azure uchun `azure_openai._strictify`
# avtomatik ravishda `additionalProperties`/`required` qo'shadi.
_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer"},
                    "mnemonic": {"type": "string"},
                },
                "required": ["id", "mnemonic"],
            },
        },
    },
    "required": ["items"],
}

MAX_BATCH = 30


@mnemonic_router.post('/generate-mnemonics')
def generate_mnemonics(
    limit: int = 15,
    db: Session = Depends(get_db),
    _: bool = Depends(require_admin_secret),
):
    """Mnemonikasi hali yo'q so'zlardan bitta batch tanlab, LLM orqali
    generatsiya qiladi va saqlaydi.

    Idempotent — qayta chaqirilsa faqat `mnemonic IS NULL` qolganlarni
    ishlaydi, shuning uchun keyinchalik qo'shiladigan yangi so'zlar uchun ham
    xuddi shu endpointni qayta chaqirish yetarli. Admin panel `remaining > 0`
    bo'lguncha shuni loop qilib chaqiradi.
    """
    batch_size = max(1, min(limit, MAX_BATCH))
    words = (
        db.query(Word)
        .filter(Word.mnemonic.is_(None))
        .order_by(Word.id)
        .limit(batch_size)
        .all()
    )
    if not words:
        return jsonable_encoder({
            'success': True, 'code': 200, 'message': "Hammasi tayyor",
            'data': {'processed': 0, 'remaining': 0},
        })

    payload = [
        {
            'id': w.id,
            'word_en': w.word_en,
            'word_uz': w.word_uz,
            'definition': w.definition,
            'example': w.example,
        }
        for w in words
    ]
    contents = [{
        'role': 'user',
        'parts': [{'text': json.dumps(payload, ensure_ascii=False)}],
    }]

    try:
        result = generate_chat(
            _SYSTEM_INSTRUCTION, contents,
            response_schema=_RESPONSE_SCHEMA,
            schema_name="word_mnemonics",
        )
    except LLMError as e:
        raise HTTPException(status_code=502, detail=f"LLM xatosi: {e}")

    items = result.get('items') or []
    by_id = {w.id: w for w in words}
    processed = 0
    for item in items:
        word = by_id.get(item.get('id'))
        text = (item.get('mnemonic') or '').strip()
        if word is not None and text:
            word.mnemonic = text
            processed += 1
    db.commit()

    remaining = db.query(Word).filter(Word.mnemonic.is_(None)).count()
    return jsonable_encoder({
        'success': True, 'code': 200, 'message': 'Hammasi yaxshi',
        'data': {'processed': processed, 'remaining': remaining},
    })


@mnemonic_router.get('/mnemonics-status')
def mnemonics_status(
    db: Session = Depends(get_db),
    _: bool = Depends(require_admin_secret),
):
    """Admin panel progress-bar uchun: jami so'z soni va mnemonikasi yo'qlar soni."""
    total = db.query(Word).count()
    remaining = db.query(Word).filter(Word.mnemonic.is_(None)).count()
    return jsonable_encoder({
        'success': True, 'code': 200, 'message': 'Hammasi yaxshi',
        'data': {'total': total, 'remaining': remaining, 'done': total - remaining},
    })
