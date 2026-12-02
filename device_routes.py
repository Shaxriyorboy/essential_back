import os

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.encoders import jsonable_encoder
from sqlalchemy.orm import Session

from auth import get_current_user
from database import get_db
from models import Device, User
from schemes import DeviceRegisterModel, DeviceUnregisterModel
import push
import reminder_texts
import reminders

device_router = APIRouter(prefix='/devices')


@device_router.post('')
def register_device(
    body: DeviceRegisterModel,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """FCM qurilma tokenini ro'yxatdan o'tkazadi (login'dan keyin).

    Token allaqachon mavjud bo'lsa — egasi/platforma/zona yangilanadi
    (qurilmada boshqa akkaunt kirgan bo'lishi mumkin)."""
    token = (body.token or "").strip()
    if not token:
        raise HTTPException(status_code=400, detail="Token bo'sh")

    device = db.query(Device).filter(Device.token == token).first()
    if device is None:
        device = Device(token=token)
        db.add(device)

    device.user_id = user.id
    device.platform = body.platform
    device.timezone = body.timezone
    if body.locale:
        device.locale = reminder_texts.normalize_lang(body.locale)
    db.commit()

    return jsonable_encoder({
        'success': True,
        'code': 200,
        'message': "Qurilma ro'yxatdan o'tkazildi",
        # True — eslatmalarni server yuboradi; ilova o'zining lokal
        # eslatmalarini o'chiradi (ikki marta kelmasin).
        'data': {'server_reminders': server_reminders_active()},
    })


@device_router.post('/unregister')
def unregister_device(
    body: DeviceUnregisterModel,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Chiqishda/hisob o'chirishda qurilma tokenini o'chiradi."""
    token = (body.token or "").strip()
    if token:
        db.query(Device).filter(Device.token == token).delete()
        db.commit()

    return jsonable_encoder({
        'success': True,
        'code': 200,
        'message': "Qurilma o'chirildi",
        'data': None,
    })


def server_reminders_active() -> bool:
    """Server push eslatmalarini haqiqatan yubora oladimi."""
    return reminders.scheduler_enabled() and push.is_configured()


@device_router.get('/push-status')
def push_status():
    """Eslatma tizimi holati (maxfiy ma'lumot yo'q) — deploydan keyin tekshirish uchun."""
    st = reminders.state
    return jsonable_encoder({
        'success': True,
        'code': 200,
        'message': "OK",
        'data': {
            'fcm_configured': push.is_configured(),
            'scheduler_running': st['running'],
            'last_run_at': st['last_run_at'],
            'last_result': st['last_result'],
            'last_error': st['last_error'],
        },
    })


@device_router.post('/send-reminders')
def send_reminders(
    db: Session = Depends(get_db),
    x_cron_secret: str = Header(None),
    category: str = Query(None, description="Test: shu turdagi matnni hammaga darhol yuborish"),
):
    """Eslatmalarni qo'lda ishga tushirish (odatda server o'zi har 10 daqiqada qiladi).

    Header: X-Cron-Secret: <CRON_SECRET>. `category` berilsa (masalan
    `winback_soft`) — soat/kun qoidalarisiz hammaga yuboradi (test uchun).
    """
    secret = os.environ.get("CRON_SECRET")
    if not secret or x_cron_secret != secret:
        raise HTTPException(status_code=401, detail="Cron secret yaroqsiz")

    if not push.is_configured():
        raise HTTPException(
            status_code=503,
            detail="FCM sozlanmagan (FIREBASE_SERVICE_ACCOUNT yo'q)",
        )
    if category and category not in reminder_texts.TEXTS:
        raise HTTPException(status_code=400, detail="Noma'lum kategoriya")

    stats = reminders.run_reminders(db, force_category=category)
    return jsonable_encoder({
        'success': True,
        'code': 200,
        'message': "Eslatmalar yuborildi",
        'data': stats,
    })
