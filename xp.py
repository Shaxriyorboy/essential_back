"""XP (tajriba ballari) va darajalar.

Qayerdan XP keladi:
    - takrorlashda har bir to'g'ri javob          XP_PER_CORRECT
    - kun yopilganda (streak oshganda)             XP_DAY_CLOSED
    - kunlik so'z jumbog'i (kamroq urinish = ko'p) puzzle_xp(attempts)
    - kunlik topshiriqlar sandig'i                 XP_CHEST
    - reklama ko'rish (kuniga AD_BONUS_PER_DAY)    XP_AD_BONUS

Daraja formulasi: L-darajaga yetish uchun 50 * (L-1)^2 XP kerak
    L1: 0, L2: 50, L3: 200, L4: 450, L5: 800, L10: 4050 ...
Boshida tez ko'tariladi (motivatsiya), keyin sekinlashadi.
"""
import math
import re
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from models import User, XpEvent

XP_PER_CORRECT = 2
XP_DAY_CLOSED = 20
XP_CHEST = 30
XP_AD_BONUS = 20
AD_BONUS_PER_DAY = 3
LEVEL_STEP = 50

PUZZLE_MAX_ATTEMPTS = 6
_PUZZLE_REF = re.compile(r'^puzzle-(\d{1,5})$')
_CHEST_REF = re.compile(r'^chest-(\d{4}-\d{2}-\d{2})$')

# "ad-2026-12-01-2" = shu kungi 2-reklama bonusi. `ref` unikal bo'lgani uchun
# raqamni cheklash kunlik limitni ham beradi.
_AD_REF = re.compile(r'^ad-(\d{4}-\d{2}-\d{2})-([1-9])$')


def level_for(total: int) -> int:
    total = max(0, total or 0)
    return int(math.floor(math.sqrt(total / LEVEL_STEP))) + 1


def level_start(level: int) -> int:
    return LEVEL_STEP * (level - 1) ** 2


def puzzle_xp(attempts: int) -> int:
    """1 urinish = 35 XP ... 6 urinish = 10 XP."""
    return 10 + (PUZZLE_MAX_ATTEMPTS - attempts) * 5


def week_start_utc() -> datetime:
    """Joriy hafta boshi (Dushanba 00:00 UTC) — liga haftasi."""
    now = datetime.now(timezone.utc)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return start - timedelta(days=start.weekday())


def award(db: Session, user: User, amount: int, source: str, ref: str = None) -> int:
    """XP beradi. `ref` berilgan va avval ishlatilgan bo'lsa — 0 qaytaradi.

    Commit QILMAYDI (chaqiruvchi o'z tranzaksiyasida commit qiladi), lekin
    `ref` takrorini aniqlash uchun savepoint ishlatadi.
    """
    if amount <= 0:
        return 0
    if ref is not None:
        exists = db.query(XpEvent.id).filter(
            XpEvent.user_id == user.id, XpEvent.ref == ref).first()
        if exists is not None:
            return 0
        try:
            with db.begin_nested():
                db.add(XpEvent(user_id=user.id, amount=amount, source=source, ref=ref))
        except IntegrityError:
            # Parallel so'rov bir vaqtda yozdi — ikkinchisi hisoblanmaydi
            return 0
    else:
        db.add(XpEvent(user_id=user.id, amount=amount, source=source, ref=ref))
    user.xp = (user.xp or 0) + amount
    return amount


def weekly_xp(db: Session, user_id: int) -> int:
    return db.query(func.coalesce(func.sum(XpEvent.amount), 0)).filter(
        XpEvent.user_id == user_id,
        XpEvent.created_at >= week_start_utc(),
    ).scalar() or 0


def summary(db: Session, user: User) -> dict:
    total = user.xp or 0
    level = level_for(total)
    return {
        'total': total,
        'weekly': weekly_xp(db, user.id),
        'level': level,
        'level_start': level_start(level),
        'next_level_at': level_start(level + 1),
    }


def claim_amount(source: str, ref: str, attempts: int = None):
    """Client so'ragan bir martalik mukofot uchun XP miqdori.

    Miqdorni client emas, server belgilaydi. Noto'g'ri so'rov -> None.
    """
    if source == 'puzzle':
        if not _PUZZLE_REF.match(ref or ''):
            return None
        if attempts is None or not 1 <= attempts <= PUZZLE_MAX_ATTEMPTS:
            return None
        return puzzle_xp(attempts)
    if source == 'chest':
        if not _CHEST_REF.match(ref or ''):
            return None
        return XP_CHEST
    if source == 'ad_bonus':
        m = _AD_REF.match(ref or '')
        if not m or int(m.group(2)) > AD_BONUS_PER_DAY:
            return None
        try:
            day = date.fromisoformat(m.group(1))
        except ValueError:
            return None
        # Client mahalliy sanasi UTC'dan ko'pi bilan 1 kun farq qiladi. Aks
        # holda soxta client ixtiyoriy sanalar bilan cheksiz XP olardi.
        if abs((day - datetime.now(timezone.utc).date()).days) > 1:
            return None
        return XP_AD_BONUS
    return None
