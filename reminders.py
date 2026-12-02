"""Push eslatmalari: kimga, qachon va qaysi matn — hamda ichki rejalashtiruvchi.

Tashqi cron SHART EMAS: server ishga tushganda fon oqimi har 10 daqiqada
`run_reminders()` ni chaqiradi. Har foydalanuvchiga bir soat-slotda faqat
bitta push ketadi (`users.last_push_slot` atomik "claim" qilinadi), shuning
uchun restart, deploy paytidagi ikki nusxa yoki qo'lda chaqiruv takror
yubormaydi.

Qoidalar (foydalanuvchining MAHALLIY vaqti bo'yicha):
- Bugun faol            → hech narsa.
- Seriya saqlab qolinadi → 12:00 va 20:00 da "seriya xavf ostida".
- Kecha faol (seriyasiz) → 19:00 da takrorlash yoki yangi so'zlar.
- 2–30 kun kirmagan     → faqat belgilangan kunlarda (2,3,5,7,10,14,21,30),
                          19:00 da bitta "sizni sog'indik". 30 kundan keyin
                          to'xtaymiz — spam ilovani o'chirishga olib keladi.
- Seriya uzilgan, tiklash mumkin → 19:00 da tiklash taklifi (1-kun, toq
                          kunlar, oxirgi kun "faqat bugun"); shu muddatda
                          boshqa winback yuborilmaydi.
- Hali umuman mashq qilmagan → ro'yxatdan keyingi 1,2,4,7-kunlari 19:00 da.
"""
import os
import threading
import time
import traceback
from datetime import date, datetime, timezone

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None

from sqlalchemy import func, or_, update

import push
import streak_repair
import reminder_texts
from models import Device, User, UserWord

STREAK_HOURS = {12, 20}
DAILY_HOUR = 19
# Necha kun kirmaganda qaysi matn guruhi yuboriladi.
WINBACK_DAYS = {
    2: "winback_soft",
    3: "winback_soft",
    5: "winback_week",
    7: "winback_week",
    10: "winback_restart",
    14: "winback_restart",
    21: "winback_last",
    30: "winback_last",
}
ONBOARDING_DAYS = {1, 2, 4, 7}
# streak.py dagi MAX_FREEZE_BRIDGE_DAYS bilan bir xil.
MAX_FREEZE_BRIDGE_DAYS = 2

SCHEDULER_INTERVAL_SECONDS = 600


def _parse_date(s):
    try:
        return date.fromisoformat(s)
    except (TypeError, ValueError):
        return None


def local_now(tz_name, now_utc=None):
    """Qurilma zonasidagi hozirgi vaqt; zona noto'g'ri bo'lsa None."""
    if not tz_name or ZoneInfo is None:
        return None
    now_utc = now_utc or datetime.now(timezone.utc)
    try:
        return now_utc.astimezone(ZoneInfo(tz_name))
    except Exception:
        return None


def due_count(db, user_id: int, local_date: str) -> int:
    return (
        db.query(func.count(UserWord.id))
        .filter(UserWord.user_id == user_id,
                UserWord.due_date.isnot(None),
                UserWord.due_date <= local_date)
        .scalar()
    ) or 0


def decide(user, today: date, hour: int, registered_on, due_fn, repair_fn=None):
    """Bu soatda shu foydalanuvchiga nima yuborish kerak.

    Qaytadi: (kategoriya, params) yoki None. `due_fn()` / `repair_fn()` faqat
    kerak bo'lganda chaqiriladi (ortiqcha DB so'rovi bo'lmasin).
    """
    last = _parse_date(user.last_active_date)

    if last is None:
        # Hali birorta kun yopilmagan — onboarding.
        if registered_on is None or hour != DAILY_HOUR:
            return None
        days = (today - registered_on).days
        return ("onboarding", {}) if days in ONBOARDING_DAYS else None

    gap = (today - last).days
    if gap <= 0:
        return None  # bugun faol

    streak = user.current_streak or 0
    freezes = user.streak_freezes or 0
    missed = gap - 1
    streak_saveable = streak >= 1 and (
        missed == 0 or missed <= min(freezes, MAX_FREEZE_BRIDGE_DAYS))

    if streak_saveable:
        if hour not in STREAK_HOURS:
            return None
        cat = "streak_risk_freeze" if (missed == 0 and freezes > 0) else "streak_risk"
        return (cat, {"streak": streak})

    if hour != DAILY_HOUR:
        return None

    # Seriya uzilgan, lekin tiklash mumkin — tiklash muddati davomida
    # FAQAT tiklash xabarlari (belgilangan kunlarda), boshqa winback yo'q.
    repair = repair_fn() if (repair_fn and streak >= streak_repair.MIN_STREAK) else None
    if repair:
        if repair["offer_day"] not in streak_repair.push_days(repair["window_days"]):
            return None
        cat = "streak_repair_last" if repair["last_chance"] else "streak_repair"
        return (cat, {"lost": repair["lost_streak"], "days": repair["days_left"]})

    if gap == 1:
        due = due_fn()
        return ("review_due", {"due": due}) if due > 0 else ("learn_new", {})

    cat = WINBACK_DAYS.get(gap)
    return (cat, {}) if cat else None


def _claim_slot(db, user_id: int, slot: str) -> bool:
    """Slotni atomik band qiladi. Kimdir allaqachon band qilgan bo'lsa False."""
    res = db.execute(
        update(User)
        .where(User.id == user_id,
               or_(User.last_push_slot.is_(None), User.last_push_slot != slot))
        .values(last_push_slot=slot)
    )
    db.commit()
    return res.rowcount == 1


def run_reminders(db, now_utc=None, force_category=None) -> dict:
    """Barcha foydalanuvchilarni ko'rib chiqib, vaqti kelganlarga push yuboradi.

    `force_category` — test uchun: soat/kun qoidalarini chetlab, shu
    kategoriyadagi matnni slot band qilmasdan hammaga yuboradi.
    """
    stats = {"sent": 0, "users": 0, "skipped": 0, "pruned": 0}
    if not push.is_configured():
        stats["error"] = "fcm_not_configured"
        return stats

    devices = (db.query(Device)
               .filter(Device.user_id.isnot(None))
               .order_by(Device.id)
               .all())
    by_user = {}
    for dev in devices:
        by_user.setdefault(dev.user_id, []).append(dev)
    if not by_user:
        return stats

    users = {u.id: u for u in db.query(User).filter(User.id.in_(list(by_user))).all()}

    for user_id, devs in by_user.items():
        user = users.get(user_id)
        if user is None:
            continue
        # Zona — eng oxirgi ro'yxatdan o'tgan qurilmaniki.
        ref_dev = devs[-1]
        now_local = local_now(ref_dev.timezone, now_utc)
        if now_local is None:
            stats["skipped"] += 1
            continue
        today = now_local.date()
        local_date = today.isoformat()

        if force_category:
            decision = (force_category, {"streak": user.current_streak or 1,
                                         "due": due_count(db, user_id, local_date) or 5,
                                         "lost": user.current_streak or 10,
                                         "days": 2})
        else:
            first = min((d.created_at for d in devs if d.created_at), default=None)
            registered_on = first.date() if first else None
            decision = decide(user, today, now_local.hour, registered_on,
                              lambda: due_count(db, user_id, local_date),
                              lambda: streak_repair.offer(db, user, today))
        if decision is None:
            stats["skipped"] += 1
            continue

        slot = f"{local_date}:{now_local.hour:02d}"
        if not force_category and not _claim_slot(db, user_id, slot):
            stats["skipped"] += 1
            continue

        category, params = decision
        delivered = False
        for dev in devs:
            title, body = reminder_texts.pick(
                category, dev.locale, user_id, today, **params)
            ok, unregistered = push.send_to_token(
                dev.token, title, body, data={"type": category})
            if ok:
                stats["sent"] += 1
                delivered = True
            elif unregistered:
                db.delete(dev)
                stats["pruned"] += 1
        if delivered:
            stats["users"] += 1

    if stats["pruned"]:
        db.commit()
    return stats


# --- Ichki rejalashtiruvchi -------------------------------------------------

state = {
    "running": False,
    "last_run_at": None,
    "last_result": None,
    "last_error": None,
}
_started = False
_start_lock = threading.Lock()


def scheduler_enabled() -> bool:
    return os.environ.get("REMINDERS_SCHEDULER", "on").strip().lower() not in (
        "off", "0", "false", "no")


def _loop(session_factory, interval):
    time.sleep(30)  # server to'liq ko'tarilsin
    while True:
        db = session_factory()
        try:
            state["last_result"] = run_reminders(db)
            state["last_error"] = None
        except Exception as e:  # oqim hech qachon o'lmasin
            state["last_error"] = f"{type(e).__name__}: {e}"
            traceback.print_exc()
            try:
                db.rollback()
            except Exception:
                pass
        finally:
            db.close()
        state["last_run_at"] = datetime.now(timezone.utc).isoformat()
        if state["last_result"] and state["last_result"].get("sent"):
            print(f"[reminders] {state['last_result']}")
        time.sleep(interval)


def start_scheduler(session_factory, interval=SCHEDULER_INTERVAL_SECONDS) -> bool:
    """Fon oqimini bir marta ishga tushiradi. O'chirilgan bo'lsa False."""
    global _started
    if not scheduler_enabled():
        return False
    with _start_lock:
        if _started:
            return True
        _started = True
    threading.Thread(target=_loop, args=(session_factory, interval),
                     name="reminders", daemon=True).start()
    state["running"] = True
    print(f"[reminders] scheduler started (every {interval}s), "
          f"fcm_configured={push.is_configured()}")
    return True
