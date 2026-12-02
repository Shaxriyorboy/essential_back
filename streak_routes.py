"""Streak va streak-muzlatgichi (streak freeze) endpointlari.

    GET  /streak              — joriy streak + muzlatgichlar soni
    POST /streak/earn-freeze  — reklama ko'rilgach bitta muzlatgich beradi
    POST /streak/repair       — reklama ko'rilgach uzilgan seriyani tiklaydi

MUHIM (yo'l nomlari): `''` ishlatilgan, `'/'` emas — aks holda FastAPI 307
redirect qiladi va `Authorization` header yo'qoladi -> 401
(`review_routes.py` dagi izohga qarang).

XAVFSIZLIK: `earn-freeze` MVP darajasida — kod client'ning "reklama ko'rildi"
so'roviga ishonadi, lekin kunlik cheklov (EARN_PER_DAY_CAP) va maksimum ushlash
(MAX_FREEZES_HELD) bilan himoyalangan. Ishlab chiqarishda AdMob Server-Side
Verification (SSV) callback'i orqali tasdiqlash tavsiya etiladi.
"""
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, Query
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel
from sqlalchemy.orm import Session

import streak
import streak_repair
from auth import get_current_user
from database import get_db
from models import User

streak_router = APIRouter(prefix='/streak')


class EarnFreezeModel(BaseModel):
    # Client mahalliy sanasi "YYYY-MM-DD" (kunlik cheklov shunga bog'lanadi).
    local_date: str


def _today(local_date):
    try:
        return date.fromisoformat(local_date)
    except (TypeError, ValueError):
        return datetime.now(timezone.utc).date()


def _ok(message: str, data):
    return jsonable_encoder({
        "success": True,
        "code": 200,
        "message": message,
        "data": data,
    })


@streak_router.get('')
def get_streak(
    local_date: str = Query(None, description="Client mahalliy sanasi YYYY-MM-DD"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Joriy streak holati — bosh ekran va profil uchun."""
    return _ok("Streak", {
        "streak_repair": streak_repair.offer(db, user, _today(local_date)),
        "current_streak": user.current_streak or 0,
        "longest_streak": user.longest_streak or 0,
        "streak_freezes": user.streak_freezes or 0,
        "max_freezes": streak.MAX_FREEZES_HELD,
        "last_active_date": user.last_active_date,
    })


@streak_router.post('/earn-freeze')
def earn_freeze(
    body: EarnFreezeModel,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Reklama (rewarded ad) ko'rilgach bitta muzlatgich beradi.

    Cheklovga uchrasa `ok=False` va sabab qaytadi (HTTP 200 — bu xato emas,
    kutilgan holat). Client `ok` va `reason` ga qarab xabar ko'rsatadi.
    """
    res = streak.earn_freeze(db, user, body.local_date)
    message = "Muzlatgich qo'shildi" if res["ok"] else "Cheklovga yetildi"
    return _ok(message, res)


@streak_router.post('/repair')
def repair_streak(
    body: EarnFreezeModel,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Reklama(lar) ko'rilgach uzilgan seriyani tiklaydi.

    Taklif yo'q bo'lsa (muddat o'tgan, oylik cheklov) `ok=False`,
    `reason="not_available"` — HTTP 200.
    """
    res = streak_repair.repair(db, user, body.local_date)
    return _ok("Seriya tiklandi" if res["ok"] else "Tiklab bo'lmaydi", res)
