"""XP endpointlari.

    GET  /xp/me     — jami/haftalik XP va daraja
    POST /xp/claim  — bir martalik mukofot (jumboq, sandiq, reklama)
"""
from typing import Optional

from fastapi import APIRouter, Depends
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel
from sqlalchemy.orm import Session

import xp
from auth import get_current_user
from database import get_db
from models import User

xp_router = APIRouter(prefix='/xp')


class XpClaimModel(BaseModel):
    source: str
    ref: str
    attempts: Optional[int] = None


def _ok(message: str, data: dict):
    return jsonable_encoder({
        'success': True, 'code': 200, 'message': message, 'data': data,
    })


@xp_router.get('/me')
def my_xp(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return _ok('XP', xp.summary(db, user))


@xp_router.post('/claim')
def claim_xp(
    body: XpClaimModel,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    amount = xp.claim_amount(body.source, body.ref, body.attempts)
    if amount is None:
        return jsonable_encoder({
            'success': False, 'code': 400, 'message': "Noto'g'ri so'rov",
            'data': {'awarded': 0, **xp.summary(db, user)},
        })
    awarded = xp.award(db, user, amount, body.source, body.ref)
    db.commit()
    db.refresh(user)
    return _ok('XP', {'awarded': awarded, **xp.summary(db, user)})
