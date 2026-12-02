from datetime import datetime, timezone

from database import Base
from sqlalchemy import Column, Integer, Text, Boolean, String, ForeignKey, DateTime, UniqueConstraint
from sqlalchemy.orm import relationship
from sqlalchemy_utils.types import ChoiceType


class User(Base):
    __tablename__ = 'users'
    id = Column(Integer, primary_key=True)

    # Google Sign-In ma'lumotlari
    google_sub = Column(String, unique=True, index=True, nullable=True)  # Google'dagi unique id
    # Apple Sign-In ma'lumoti (Apple'dagi unique `sub`)
    apple_sub = Column(String, unique=True, index=True, nullable=True)
    email = Column(String, unique=True, index=True, nullable=True)
    name = Column(String, nullable=True)
    picture = Column(String, nullable=True)

    # Auth manbasi — hozir "google", kelajakda "phone" (SMS) qo'shiladi
    auth_provider = Column(String, default="google")
    phone = Column(String, unique=True, nullable=True)
    password_hash = Column(String, nullable=True)

    is_admin = Column(Boolean, default=False)

    # Streak (Bosqich 1) — ustunlarni hozir qo'shamiz, keyin migratsiya kerak bo'lmasin
    current_streak = Column(Integer, default=0)
    longest_streak = Column(Integer, default=0)
    last_active_date = Column(String, nullable=True)  # local sana, ISO "YYYY-MM-DD"
    # Oxirgi push slot'i "YYYY-MM-DD:HH" (mahalliy) — takror yubormaslik uchun
    last_push_slot = Column(String, nullable=True)
    # Uzilgan seriya (tiklash uchun) — streak_repair.py ga qarang
    lost_streak = Column(Integer, nullable=True)
    lost_streak_date = Column(String, nullable=True)   # eski seriyaning oxirgi faol kuni
    lost_streak_bridge = Column(Integer, nullable=True)

    # Streak muzlatgichi (streak freeze) — o'tkazib yuborilgan kunни "yopib"
    # streakni saqlaydi. Reklama (rewarded ad) ko'rib topiladi. Mavjud bazaga
    # `_ensure_schema` (main.py) qo'shadi.
    streak_freezes = Column(Integer, default=0)

    # XP (tajriba ballari) — jami. Har bir hodisa `XpEvent` da ham saqlanadi
    # (haftalik liga shundan hisoblanadi); bu ustun tez o'qish uchun kesh.
    xp = Column(Integer, default=0)

    # AI Speaking tarifi. "free" | "pro" | "premium". Kunlik vaqt limiti shunга
    # qarab beriladi (TIER_DAILY_SECONDS). tier_expires_at — oylik obuna tugash
    # sanasi (None = bepul/cheksiz). Tugagach avtomatik "free"ga qaytadi.
    tier = Column(String, default="free")
    tier_expires_at = Column(DateTime, nullable=True)

    # Placement test — oxirgi natija (profile'da ko'rsatish uchun, ixtiyoriy).
    # Test o'zi STATELESS (holat saqlanmaydi) — bu faqat OXIRGI natija keshi.
    last_placement_book_id = Column(Integer, ForeignKey('book.id'), nullable=True)
    last_placement_at = Column(DateTime, nullable=True)

    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class StreakDay(Base):
    """Foydalanuvchi ma'lum bir kunni "yopgan"ligini bildiradi (streak uchun).

    local_date — foydalanuvchining O'Z mahalliy sanasi ("YYYY-MM-DD"), client
    yuboradi (vaqt zonasi har kim uchun o'ziga mos bo'lishi uchun).
    Har bir (user, local_date) uchun bitta yozuv — kunni quiz YOKI ai yopadi.
    """
    __tablename__ = 'streak_days'
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id'), index=True)
    local_date = Column(String, index=True)   # "YYYY-MM-DD" (client local)
    source = Column(String)                    # "quiz" | "ai"
    score = Column(Integer, default=0)         # foiz (0-100)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        UniqueConstraint('user_id', 'local_date', name='uq_user_localdate'),
    )


class StreakRepairLog(Base):
    """Seriya tiklangan har bir hodisa — oylik cheklov va audit uchun."""
    __tablename__ = 'streak_repair_logs'
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id'), index=True)
    local_date = Column(String, index=True)
    lost_streak = Column(Integer)
    restored_streak = Column(Integer)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class StreakFreezeLog(Base):
    """Streak muzlatgichi topilgan har bir hodisa (reklama ko'rildi).

    Vazifasi ikkita: (1) kuniga nechta muzlatgich topilganini cheklab, buzuq
    client cheksiz muzlatgich "yasash"ining oldini olish (rate-limit); (2)
    audit izi. Bu YANGI jadval — `create_all` uni avtomatik yaratadi.

    ESLATMA: bu MVP darajasidagi himoya. Ishlab chiqarishда reklamani AdMob
    Server-Side Verification (SSV) callback'i orqali tasdiqlash tavsiya etiladi.
    """
    __tablename__ = 'streak_freeze_logs'
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id'), index=True)
    local_date = Column(String, index=True)   # "YYYY-MM-DD" (client local)
    source = Column(String, default="rewarded_ad")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class UnitCompletion(Base):
    """Foydalanuvchi ma'lum bir unitni tugatganini bildiradi.

    Unit quizini >=80% topshirilganda yoziladi. Har (user, unit) uchun bitta
    yozuv — bir marta tugatilgach o'zgarmaydi. Kitob "tugatilgan"ligi alohida
    saqlanmaydi — kitobdagi barcha unit complete bo'lsa, hisoblab chiqariladi.
    """
    __tablename__ = 'unit_completions'
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id'), index=True)
    unit_id = Column(Integer, ForeignKey('unit.id'), index=True)
    score = Column(Integer, default=0)   # birinchi tugatgandagi natija (foiz)
    completed_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        UniqueConstraint('user_id', 'unit_id', name='uq_user_unit'),
    )


class Device(Base):
    """Foydalanuvchining push (FCM) qurilmasi.

    Login bo'lganda ilova FCM tokenini shu yerga ro'yxatdan o'tkazadi
    (`POST /devices`). Server streak eslatmalarini shu tokenlarga yuboradi.
    `token` unique — bitta qurilma bitta yozuv. Qurilma egasi o'zgarsa
    (boshqa akkaunt kirsa) `user_id` yangilanadi.
    """
    __tablename__ = 'devices'
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id'), index=True)
    token = Column(String, unique=True, index=True)   # FCM registration token
    platform = Column(String, nullable=True)          # "android" | "ios"
    timezone = Column(String, nullable=True)          # IANA zona, masalan "Asia/Tashkent"
    locale = Column(String, nullable=True)            # push matni tili: uz | ru | en
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


class UserFavorite(Base):
    """Foydalanuvchining saralangan so'zi (per-user). Word.isFavorite global
    maydon o'rniga — har bir foydalanuvchining o'z favoritesi."""
    __tablename__ = 'user_favorites'
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id'), index=True)
    word_id = Column(Integer, ForeignKey('word.id'), index=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        UniqueConstraint('user_id', 'word_id', name='uq_user_word_fav'),
    )


class WordComment(Base):
    """Foydalanuvchining so'zga yozgan shaxsiy izohi (per-user, faqat o'zi ko'radi).
    Word.comment global maydon o'rniga — ommaviy UGC emas."""
    __tablename__ = 'word_comments'
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id'), index=True)
    word_id = Column(Integer, ForeignKey('word.id'), index=True)
    text = Column(String)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    __table_args__ = (
        UniqueConstraint('user_id', 'word_id', name='uq_user_word_comment'),
    )


class RefreshToken(Base):
    """Refresh token (uzoq muddat). Access token tugaganda client shu orqali
    yangi access token oladi. DB'da SAQLANADI (hash) — shuning uchun bekor
    qilish mumkin (logout, hisob o'chirish, barcha qurilmalardan chiqish).
    """
    __tablename__ = 'refresh_tokens'
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id'), index=True)
    token_hash = Column(String, unique=True, index=True)  # sha256(raw_token)
    expires_at = Column(DateTime)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class Book(Base):
    __tablename__ = 'book'
    id = Column(Integer,primary_key=True)
    name = Column(String)
    unit = relationship("Unit", back_populates="book")

class Unit(Base):
    __tablename__ = 'unit'
    id = Column(Integer,primary_key=True)
    name = Column(String)
    history = Column(String)
    book_id = Column(Integer, ForeignKey('book.id'))
    book = relationship("Book", back_populates="unit")
    word = relationship("Word",back_populates='unit')

class AiUsage(Base):
    """AI speaking partnyor uchun kunlik foydalanish hisoblagichi (per-user).

    Bepul Gemini kvotasi (API kalit bo'yicha UMUMIY ~1500/kun) ni himoya qilish
    uchun har foydalanuvchiga kunlik xabar limiti qo'yiladi. `date` — server
    UTC sanasi ("YYYY-MM-DD"). Har (user, date) uchun bitta yozuv.
    Bu YANGI jadval — `create_all` uni avtomatik yaratadi (qo'lda migratsiya kerakmas).
    """
    __tablename__ = 'ai_usage'
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id'), index=True)
    date = Column(String, index=True)   # foydalanuvchi mahalliy sanasi "YYYY-MM-DD"
    count = Column(Integer, default=0)            # xabarlar soni (statistika uchun)
    seconds_used = Column(Integer, default=0)     # shu kun ishlatilgan AI vaqt (soniya)

    __table_args__ = (
        UniqueConstraint('user_id', 'date', name='uq_ai_usage_user_date'),
    )


class SpeakingHistory(Base):
    """AI speaking partnyor suhbat tarixi (per-user, per-suhbat).

    Har bir turn (foydalanuvchi gapi va AI javobi) alohida qator sifatida
    saqlanadi. `conversation_key` suhbatni AJRATADI — unit kesimida
    "unit:{unit_id}", sevimlilar uchun "favorites". Shu tufayli har unit o'z
    suhbatini eslab qoladi va foydalanuvchi qaytib kirganda o'sha joydan davom
    etadi. Bu YANGI jadval — `create_all` uni avtomatik yaratadi.

    `corrections` — faqat AI (model) javobida, tuzatishlar JSON matn ko'rinishida.
    """
    __tablename__ = 'speaking_history'
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id'), index=True)
    conversation_key = Column(String, index=True)  # "unit:12" | "favorites"
    role = Column(String)                           # "user" | "model"
    text = Column(Text)
    corrections = Column(Text, nullable=True)       # JSON: [{original,fixed,note}]
    created_at = Column(
        DateTime, default=lambda: datetime.now(timezone.utc), index=True)


class UserWord(Base):
    """Foydalanuvchining bitta so'z bo'yicha o'zlashtirish holati (SRS).

    So'z "o'rganilgan/o'rganilmagan" emas — uning DARAJASI bor. Daraja qaysi
    mashq berilishini belgilaydi (SRS_SPEC.md, 1-bo'lim):
        0 tanish (4 variantli test)
        1 ma'noni eslash (karta + o'zini baholash)
        2 ishlab chiqarish (yozish)   <- passiv/aktiv chegarasi
        3 kontekst (gap to'ldirish)   <- Faza 3
        4 erkin nutq (speaking)       <- Faza 4

    `step`  — INTERVALS massividagi indeks (takrorlash oralig'i).
    `ease`  — SM-2 koeffitsienti ×100 (250 = 2.50). Butun son: SQLite va
              Postgres o'rtasida float farqlari bo'lmasin.
    `due_date` — foydalanuvchining MAHALLIY sanasi "YYYY-MM-DD" (StreakDay va
              AiUsage bilan bir xil konvensiya).

    Bu YANGI jadval — `create_all` uni avtomatik yaratadi (qo'lda migratsiya
    kerakmas). Indeks `main.py:_ensure_schema()` da qo'shiladi.
    """
    __tablename__ = 'user_words'
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id'), index=True)
    word_id = Column(Integer, ForeignKey('word.id'), index=True)

    stage = Column(Integer, default=0)          # 0..4
    stage_reps = Column(Integer, default=0)     # joriy darajadagi to'g'ri javoblar
    step = Column(Integer, default=0)           # INTERVALS indeksi
    ease = Column(Integer, default=250)         # ×100
    interval_days = Column(Integer, default=0)  # ko'rsatish/debug uchun
    due_date = Column(String, index=True)       # "YYYY-MM-DD" (client local)
    # Oxirgi takrorlash MAHALLIY sanasi. "Bugun nechta bajardim" ni aniq
    # hisoblash uchun — UTC `updated_at` bilan vaqt zonasi chalkashligi bo'lmasin.
    last_review_date = Column(String, index=True)

    reps = Column(Integer, default=0)           # jami javoblar
    lapses = Column(Integer, default=0)         # jami xatolar
    active_uses = Column(Integer, default=0)    # Faza 4: suhbatda erkin ishlatgan

    first_seen_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    __table_args__ = (
        UniqueConstraint('user_id', 'word_id', name='uq_user_word_srs'),
    )


class Word(Base):
    __tablename__ = 'word'
    id = Column(Integer, primary_key=True)
    word_en = Column(String)
    word_uz = Column(String)
    comment = Column(String,nullable=True)
    definition = Column(String)
    phonetic = Column(String)
    example = Column(String)
    word_classes = Column(String)
    isFavorite = Column(Boolean,default=False)
    unit_id = Column(Integer, ForeignKey('unit.id'))
    unit = relationship("Unit", back_populates='word')

    # AI mnemonika (xotira ilgagi) — admin panel orqali batch generatsiya
    # qilinadi va bazaga saqlanadi (barcha userlarga bir xil, keshlangan).
    # `main.py:_ensure_schema()` mavjud bazaga ustun sifatida qo'shadi.
    mnemonic = Column(Text, nullable=True)


class WordTranslation(Base):
    """So'zning boshqa tildagi tarjimasi va mnemonikasi (word_i18n.py).

    Manba til (o'zbek) `word` jadvalining o'zida. Har (so'z, til) uchun bitta qator.
    """
    __tablename__ = 'word_translations'
    __table_args__ = (UniqueConstraint('word_id', 'lang', name='uq_word_translation'),)
    id = Column(Integer, primary_key=True)
    word_id = Column(Integer, ForeignKey('word.id', ondelete='CASCADE'), index=True)
    lang = Column(String(8), index=True)
    translation = Column(String)
    mnemonic = Column(Text, nullable=True)


class WordLearnedEvent(Base):
    """Foydalanuvchi biror so'zni birinchi marta "yodladi" (stage=4, erkin
    nutq/faol) darajasiga yetgan hodisa — leaderboard uchun.

    Joriy `UserWord.stage` o'rniga alohida event sifatida saqlanishining
    sababi: stage keyinchalik pasayishi mumkin, lekin "yodlagan so'zlar soni"
    yutuq sifatida barqaror qolishi kerak. Shu bilan birga haftalik/umumiy
    reyting bir xil manbadan hisoblanadi (`learned_at` bo'yicha filtrlanadi).
    Bu YANGI jadval — `create_all` uni avtomatik yaratadi.
    """
    __tablename__ = 'word_learned_events'
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id'), index=True)
    word_id = Column(Integer, ForeignKey('word.id'), index=True)
    learned_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)

    __table_args__ = (
        UniqueConstraint('user_id', 'word_id', name='uq_user_word_learned'),
    )

class XpEvent(Base):
    """XP berilgan har bir hodisa (to'g'ri javob, kun yopildi, jumboq, sandiq).

    `ref` — bir martalik mukofotlar uchun (masalan "puzzle-12", "chest-2026-11-25"):
    bir foydalanuvchiga bir xil `ref` bilan ikkinchi marta XP berilmaydi.
    Haftalik liga `created_at` bo'yicha yig'indidan hisoblanadi.
    Bu YANGI jadval — `create_all` uni avtomatik yaratadi.
    """
    __tablename__ = 'xp_events'
    __table_args__ = (UniqueConstraint('user_id', 'ref', name='uq_xp_user_ref'),)
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id'), index=True)
    amount = Column(Integer, nullable=False)
    source = Column(String, nullable=False)
    ref = Column(String, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
