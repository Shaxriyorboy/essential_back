"""Leaderboard — streak va "yodlangan so'zlar" bo'yicha reyting.

Ikkita mustaqil reyting:
    GET /leaderboard/streak                  — User.current_streak bo'yicha
    GET /leaderboard/words?period=weekly|alltime — WordLearnedEvent bo'yicha

Ikkalasi ham top-N ro'yxat + joriy foydalanuvchining o'z o'rni/qiymatini
qaytaradi (top-N'da bo'lmasa ham) — "sizning o'rningiz" qatori uchun.
"""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from fastapi.encoders import jsonable_encoder
from sqlalchemy import func
from sqlalchemy.orm import Session

from auth import get_current_user
from database import get_db
import xp
from models import User, WordLearnedEvent, XpEvent

leaderboard_router = APIRouter(prefix='/leaderboard')

DEFAULT_LIMIT = 50


def _entry(u: User, value: int, rank: int) -> dict:
    return {
        'rank': rank,
        'user_id': u.id,
        'name': u.name or 'Foydalanuvchi',
        'picture': u.picture,
        'value': value,
    }


@leaderboard_router.get('/streak')
def streak_leaderboard(
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Eng ko'p (joriy) streak bo'yicha reyting."""
    top = (
        db.query(User)
        .filter(User.current_streak > 0)
        .order_by(User.current_streak.desc(), User.id.asc())
        .limit(limit)
        .all()
    )
    entries = [_entry(u, u.current_streak or 0, i + 1) for i, u in enumerate(top)]

    my_value = user.current_streak or 0
    me = None
    if my_value > 0:
        higher = (
            db.query(func.count(User.id))
            .filter(User.current_streak > my_value)
            .scalar()
        ) or 0
        me = {'rank': higher + 1, 'value': my_value}

    return jsonable_encoder({
        'success': True, 'code': 200, 'message': 'Hammasi yaxshi',
        'data': {'entries': entries, 'me': me},
    })


def _week_start_utc() -> datetime:
    """Joriy hafta boshi (Dushanba, 00:00 UTC).

    MVP soddalashtirish: foydalanuvchining o'z mahalliy vaqt zonasi hisobga
    olinmaydi, server (UTC) haftasi ishlatiladi.
    """
    now = datetime.now(timezone.utc)
    start_of_day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return start_of_day - timedelta(days=start_of_day.weekday())


@leaderboard_router.get('/words')
def words_leaderboard(
    period: str = Query('alltime', pattern='^(weekly|alltime)$'),
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Eng ko'p "yodlangan" (stage=4 ga birinchi yetgan) so'z bo'yicha reyting.

    `period=weekly` — joriy hafta ichida yodlangan so'zlar; `alltime` — hech
    qanday sana filtri yo'q (jami yodlangan so'zlar soni).
    """
    base = db.query(
        WordLearnedEvent.user_id.label('user_id'),
        func.count(WordLearnedEvent.id).label('cnt'),
    )
    if period == 'weekly':
        base = base.filter(WordLearnedEvent.learned_at >= _week_start_utc())
    base = base.group_by(WordLearnedEvent.user_id)

    top_rows = base.order_by(func.count(WordLearnedEvent.id).desc()).limit(limit).all()
    users_by_id = {
        u.id: u for u in
        db.query(User).filter(User.id.in_([r.user_id for r in top_rows])).all()
    } if top_rows else {}
    entries = [
        _entry(users_by_id[r.user_id], r.cnt, i + 1)
        for i, r in enumerate(top_rows)
        if r.user_id in users_by_id
    ]

    my_value_q = db.query(func.count(WordLearnedEvent.id)).filter(
        WordLearnedEvent.user_id == user.id)
    if period == 'weekly':
        my_value_q = my_value_q.filter(WordLearnedEvent.learned_at >= _week_start_utc())
    my_value = my_value_q.scalar() or 0

    me = None
    if my_value > 0:
        subq = base.subquery()
        higher = (
            db.query(func.count())
            .select_from(subq)
            .filter(subq.c.cnt > my_value)
            .scalar()
        ) or 0
        me = {'rank': higher + 1, 'value': my_value}

    return jsonable_encoder({
        'success': True, 'code': 200, 'message': 'Hammasi yaxshi',
        'data': {'entries': entries, 'me': me},
    })


@leaderboard_router.get('/xp')
def xp_leaderboard(
    period: str = Query('weekly', pattern='^(weekly|alltime)$'),
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """XP bo'yicha reyting. `weekly` — haftalik liga (Dushanbadan beri),
    `alltime` — jami XP (`User.xp`)."""
    if period == 'alltime':
        top = (
            db.query(User)
            .filter(User.xp > 0)
            .order_by(User.xp.desc(), User.id.asc())
            .limit(limit)
            .all()
        )
        entries = [_entry(u, u.xp or 0, i + 1) for i, u in enumerate(top)]
        my_value = user.xp or 0
        me = None
        if my_value > 0:
            higher = db.query(func.count(User.id)).filter(User.xp > my_value).scalar() or 0
            me = {'rank': higher + 1, 'value': my_value}
    else:
        total = func.sum(XpEvent.amount)
        base = (
            db.query(XpEvent.user_id.label('user_id'), total.label('cnt'))
            .filter(XpEvent.created_at >= xp.week_start_utc())
            .group_by(XpEvent.user_id)
        )
        top_rows = base.order_by(total.desc()).limit(limit).all()
        users_by_id = {
            u.id: u for u in
            db.query(User).filter(User.id.in_([r.user_id for r in top_rows])).all()
        } if top_rows else {}
        entries = [
            _entry(users_by_id[r.user_id], int(r.cnt or 0), i + 1)
            for i, r in enumerate(top_rows)
            if r.user_id in users_by_id
        ]
        my_value = xp.weekly_xp(db, user.id)
        me = None
        if my_value > 0:
            subq = base.subquery()
            higher = (
                db.query(func.count()).select_from(subq)
                .filter(subq.c.cnt > my_value).scalar()
            ) or 0
            me = {'rank': higher + 1, 'value': int(my_value)}

    return jsonable_encoder({
        'success': True, 'code': 200, 'message': 'Hammasi yaxshi',
        'data': {'entries': entries, 'me': me},
    })
