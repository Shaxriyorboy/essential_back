"""Uzilgan seriyani tiklash (streak repair).

Seriya uzilsa yo'qolmaydi: ma'lum muddat ichida rewarded reklama ko'rib
tiklash mumkin. Muddat va narx seriya uzunligiga bog'liq (TIERS).

Ikki holat:
  A) Foydalanuvchi hali qaytmagan — `current_streak` eski qiymatda,
     `last_active_date` eski. Uzilish shu ikkisidan hisoblanadi.
  B) Qaytib mashq qilgan — `close_day` seriyani 1 ga tushirgan va eski
     seriyani `lost_streak*` ustunlariga yozib qo'ygan. Tiklansa:
     eski + yangi yig'ilgan kunlar (10 + 2 = 12).

"Kun" hisobi: offer_day = 1 — seriya uzilgandan keyingi birinchi kun
(muzlatgich yopib bera oladigan kunlar hisobga olinmaydi).
"""
from datetime import date, timedelta

from models import StreakRepairLog, User

MIN_STREAK = 3
REPAIRS_PER_30_DAYS = 2
MAX_FREEZE_BRIDGE_DAYS = 2  # streak.py bilan bir xil

# (eng kam seriya, tiklash muddati kunlarda, kerakli reklama soni)
TIERS = (
    (100, 7, 2),
    (30, 5, 2),
    (10, 3, 1),
    (MIN_STREAK, 2, 1),
)


def tier_for(streak: int):
    for min_streak, window, ads in TIERS:
        if streak >= min_streak:
            return window, ads
    return None


def push_days(window: int) -> set:
    """Qaysi kunlari push yuboriladi: 1-kun, toq kunlar va oxirgi kun."""
    days = {d for d in range(1, window + 1) if d % 2 == 1}
    if window >= 3:
        days.add(window)
    return days if window >= 3 else {1}


def _d(s):
    try:
        return date.fromisoformat(s)
    except (TypeError, ValueError):
        return None


def _bridge(user) -> int:
    return min(user.streak_freezes or 0, MAX_FREEZE_BRIDGE_DAYS)


def _run_alive(user, today: date) -> bool:
    """Joriy (yangi) seriya hali uzilmaganmi."""
    last = _d(user.last_active_date)
    if last is None:
        return False
    missed = (today - last).days - 1
    return missed <= 0 or missed <= _bridge(user)


def _lost(user, today: date):
    """(eski seriya, eski seriyaning oxirgi faol kuni, bridge, qaytganmi) yoki None."""
    # B) Qaytgan va yangi seriyasi hali tirik.
    if (user.lost_streak or 0) >= MIN_STREAK and user.lost_streak_date:
        lost_last = _d(user.lost_streak_date)
        if lost_last is not None and _run_alive(user, today):
            return (user.lost_streak, lost_last, user.lost_streak_bridge or 0, True)
    # A) Hali qaytmagan: eski seriya hali `current_streak` da.
    last = _d(user.last_active_date)
    streak = user.current_streak or 0
    if last is not None and streak >= MIN_STREAK:
        missed = (today - last).days - 1
        bridge = _bridge(user)
        if missed > bridge:
            return (streak, last, bridge, False)
    return None


def repairs_used(db, user_id: int, today: date) -> int:
    since = (today - timedelta(days=30)).isoformat()
    return (db.query(StreakRepairLog)
            .filter(StreakRepairLog.user_id == user_id,
                    StreakRepairLog.local_date > since)
            .count())


def offer(db, user, today: date):
    """Hozir tiklash taklifi bormi. Bor bo'lsa dict, yo'q bo'lsa None."""
    info = _lost(user, today)
    if info is None:
        return None
    lost, lost_last, bridge, returned = info
    tier = tier_for(lost)
    if tier is None:
        return None
    window, ads = tier
    day = (today - lost_last).days - 1 - bridge
    if day < 1 or day > window:
        return None
    used = repairs_used(db, user.id, today)
    if used >= REPAIRS_PER_30_DAYS:
        return None
    restored = lost + ((user.current_streak or 0) if returned else 0)
    return {
        "lost_streak": lost,
        "restored_streak": restored,
        "ads_required": ads,
        "offer_day": day,
        "window_days": window,
        "days_left": window - day + 1,  # bugun ham kiradi
        "last_chance": day == window,
        "repairs_left": REPAIRS_PER_30_DAYS - used,
        # Bitta uzilishni aniqlovchi kalit — client reklama progressini shu
        # bilan saqlaydi (yangi uzilishda progress qayta boshlanadi).
        "key": f"{lost}:{lost_last.isoformat()}",
    }


def record_break(user, old_streak: int, last_active: date):
    """`close_day` seriyani uzayotganda chaqiriladi — eski seriyani eslab qoladi."""
    if old_streak >= MIN_STREAK and last_active is not None:
        user.lost_streak = old_streak
        user.lost_streak_date = last_active.isoformat()
        user.lost_streak_bridge = _bridge(user)
    else:
        clear(user)


def clear(user):
    user.lost_streak = None
    user.lost_streak_date = None
    user.lost_streak_bridge = None


def repair(db, user, local_date: str) -> dict:
    """Seriyani tiklaydi. Qaytadi: {ok, reason, current_streak, longest_streak}."""
    today = _d(local_date)
    o = offer(db, user, today) if today else None
    if o is None:
        return {"ok": False, "reason": "not_available",
                "current_streak": user.current_streak or 0,
                "longest_streak": user.longest_streak or 0}

    info = _lost(user, today)
    returned = info[3]
    user.current_streak = o["restored_streak"]
    if not returned:
        # O'tkazilgan kunlar "yopildi" — bugungi mashq seriyani davom ettiradi.
        user.last_active_date = (today - timedelta(days=1)).isoformat()
    if (user.current_streak or 0) > (user.longest_streak or 0):
        user.longest_streak = user.current_streak
    clear(user)
    db.add(StreakRepairLog(user_id=user.id, local_date=local_date,
                           lost_streak=o["lost_streak"],
                           restored_streak=o["restored_streak"]))
    db.commit()
    db.refresh(user)
    return {"ok": True, "reason": "",
            "current_streak": user.current_streak or 0,
            "longest_streak": user.longest_streak or 0}
