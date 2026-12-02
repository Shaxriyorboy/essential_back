"""Push eslatma matnlari — uz / ru / en, har bir holat uchun bir nechta variant.

Variant har kuni almashadi (`pick`), shuning uchun foydalanuvchi bir xil
xabarni ketma-ket ikki marta ko'rmaydi. Matnlar qisqa: lock-screen'da
sarlavha ~40, matn ~110 belgigacha to'liq ko'rinadi.

Placeholderlar: {streak} — seriya kunlari, {due} — takrorlashga tayyor so'zlar.
"""
from datetime import date

SUPPORTED = ("uz", "ru", "en")
DEFAULT_LANG = "uz"

TEXTS = {
    # Kecha faol edi, bugun hali kirmadi, seriya xavf ostida (muzlatgich yo'q).
    "streak_risk": {
        "uz": [
            ("🔥 {streak} kunlik seriya xavf ostida!", "Bugun mashq qilmasangiz, seriya uziladi. 5 daqiqa kifoya — hozir saqlab qoling."),
            ("🔥 Olovni o'chirmang!", "{streak} kun ketma-ket o'qidingiz. Bugun ham bir necha so'z — va seriya davom etadi."),
            ("⏳ Seriyangiz sizni kutyapti", "{streak} kunlik mehnat bekorga ketmasin. Bitta qisqa mashq yetarli."),
            ("💪 {streak} kun — zo'r natija!", "Bugungi mashqni qilib, {streak_next} kunga chiqaring."),
            ("🔥 Bugun ham kelasizmi?", "Seriya {streak} kunda. Tun yarmigacha vaqt bor — 5 daqiqa ajrating."),
        ],
        "ru": [
            ("🔥 Серия из {streak} дн. под угрозой!", "Не позанимаетесь сегодня — серия прервётся. Хватит 5 минут."),
            ("🔥 Не дайте огню погаснуть!", "{streak} дн. подряд — отличный результат. Пара слов сегодня, и серия продолжится."),
            ("⏳ Ваша серия ждёт вас", "Не теряйте {streak} дн. труда. Одной короткой тренировки достаточно."),
            ("💪 {streak} дн. — это сила!", "Позанимайтесь сегодня и дойдите до {streak_next} дн."),
            ("🔥 Сегодня тоже с нами?", "Серия — {streak} дн. До полуночи ещё есть время: 5 минут."),
        ],
        "en": [
            ("🔥 Your {streak}-day streak is at risk!", "Skip today and it resets. 5 minutes is all it takes."),
            ("🔥 Keep the fire going!", "{streak} days in a row. A few words today and the streak lives on."),
            ("⏳ Your streak is waiting", "Don't lose {streak} days of work. One short session is enough."),
            ("💪 {streak} days — impressive!", "Practice today and make it {streak_next}."),
            ("🔥 Joining us today?", "Streak: {streak} days. There's still time before midnight — 5 minutes."),
        ],
    },
    # Seriya uzildi, lekin tiklash mumkin ({lost} — eski seriya, {days} — qolgan kun).
    "streak_repair": {
        "uz": [
            ("💔 {lost} kunlik seriyangiz uzildi", "Lekin hali kech emas — uni tiklab olishingiz mumkin. Ilovani oching!"),
            ("🔥 Seriyangizni qaytarib oling!", "{lost} kunlik mehnat bekorga ketmasin. Tiklash uchun {days} kun bor."),
            ("🛟 Seriyani qutqarish imkoniyati", "{lost} kunlik seriyangizni tiklab, davom ettirsangiz bo'ladi."),
        ],
        "ru": [
            ("💔 Серия из {lost} дн. прервалась", "Но ещё не поздно — её можно восстановить. Откройте приложение!"),
            ("🔥 Верните свою серию!", "Не теряйте {lost} дн. труда. На восстановление есть {days} дн."),
            ("🛟 Шанс спасти серию", "Восстановите серию из {lost} дн. и продолжайте."),
        ],
        "en": [
            ("💔 Your {lost}-day streak broke", "But it's not too late — you can restore it. Open the app!"),
            ("🔥 Get your streak back!", "Don't lose {lost} days of work. You have {days} days to restore it."),
            ("🛟 A chance to save your streak", "Restore your {lost}-day streak and keep going."),
        ],
    },
    # Tiklashning oxirgi kuni.
    "streak_repair_last": {
        "uz": [
            ("⏰ Faqat bugun!", "{lost} kunlik seriyangizni tiklashning oxirgi imkoniyati. Ertaga kech bo'ladi."),
            ("🔥 Oxirgi imkoniyat", "Bugun tiklamasangiz, {lost} kunlik seriya butunlay yo'qoladi."),
            ("💔 {lost} kun — abadiy yo'qolishiga oz qoldi", "Faqat bugun tiklash mumkin. Bir daqiqa ajrating!"),
        ],
        "ru": [
            ("⏰ Только сегодня!", "Последний шанс восстановить серию из {lost} дн. Завтра будет поздно."),
            ("🔥 Последний шанс", "Не восстановите сегодня — серия из {lost} дн. исчезнет навсегда."),
            ("💔 {lost} дн. вот-вот пропадут", "Восстановить можно только сегодня. Уделите минуту!"),
        ],
        "en": [
            ("⏰ Today only!", "Last chance to restore your {lost}-day streak. Tomorrow will be too late."),
            ("🔥 Last chance", "If you don't restore it today, your {lost}-day streak is gone for good."),
            ("💔 {lost} days about to vanish", "You can only restore it today. Take a minute!"),
        ],
    },
    # Seriya xavf ostida, lekin muzlatgich bor — yumshoqroq.
    "streak_risk_freeze": {
        "uz": [
            ("🧊 Muzlatgich seriyangizni qo'riqlayapti", "Lekin uni bejiz sarflamang — 5 daqiqa mashq qilib, {streak} kunni davom ettiring."),
            ("🔥 {streak} kunlik seriya", "Bugun kirmasangiz muzlatgich sarflanadi. Uni qiyin kunga asrang!"),
            ("❄️ Muzlatgichni tejang", "Qisqa mashq qiling — seriya ham, muzlatgich ham saqlanadi."),
        ],
        "ru": [
            ("🧊 Заморозка защищает вашу серию", "Но не тратьте её зря — 5 минут, и серия из {streak} дн. продолжится."),
            ("🔥 Серия из {streak} дн.", "Не зайдёте сегодня — потратится заморозка. Сберегите её на трудный день!"),
            ("❄️ Сберегите заморозку", "Короткая тренировка — и серия, и заморозка останутся с вами."),
        ],
        "en": [
            ("🧊 A freeze is guarding your streak", "But don't waste it — 5 minutes keeps your {streak}-day streak going."),
            ("🔥 {streak}-day streak", "Skip today and a freeze gets used. Save it for a tough day!"),
            ("❄️ Save your freeze", "One short session keeps both your streak and your freeze."),
        ],
    },
    # Seriya yo'q, lekin takrorlash vaqti kelgan so'zlar bor.
    "review_due": {
        "uz": [
            ("📚 {due} ta so'z takrorlashga tayyor", "Hozir takrorlasangiz, ular xotirangizda uzoq qoladi."),
            ("🧠 Xotira mashqi vaqti", "{due} ta so'z unutilish arafasida. 5 daqiqada mustahkamlab qo'ying."),
            ("⏰ So'zlaringiz sizni kutyapti", "{due} ta so'z bugun takrorlanishi kerak. Ayni vaqti!"),
            ("✨ {due} ta so'z — 5 daqiqa", "Eng yaxshi payt: hali eslaysiz, lekin unutish boshlanmoqda."),
        ],
        "ru": [
            ("📚 {due} слов готовы к повторению", "Повторите сейчас — и они надолго останутся в памяти."),
            ("🧠 Время тренировки памяти", "{due} слов вот-вот забудутся. Закрепите их за 5 минут."),
            ("⏰ Ваши слова ждут", "Сегодня нужно повторить {due} слов. Самое время!"),
            ("✨ {due} слов — 5 минут", "Лучший момент: вы ещё помните, но забывание уже началось."),
        ],
        "en": [
            ("📚 {due} words ready to review", "Review them now and they'll stick for much longer."),
            ("🧠 Memory workout time", "{due} words are about to fade. Lock them in within 5 minutes."),
            ("⏰ Your words are waiting", "{due} words are due today. Perfect timing!"),
            ("✨ {due} words — 5 minutes", "Best moment: you still remember, but forgetting has begun."),
        ],
    },
    # Kecha faol, takrorlash yo'q — yangi so'zlarga chaqirish.
    "learn_new": {
        "uz": [
            ("✨ Bugungi yangi so'zlar tayyor", "Bir necha daqiqa — va lug'atingiz yana boyiydi."),
            ("🚀 Kecha zo'r ishladingiz!", "Bugun ham davom etamizmi? Yangi so'zlar sizni kutyapti."),
            ("📖 5 daqiqa ingliz tili", "Har kuni ozgina — eng ishonchli yo'l. Bugungi so'zlarni oching."),
        ],
        "ru": [
            ("✨ Новые слова на сегодня готовы", "Пара минут — и ваш словарный запас снова вырастет."),
            ("🚀 Вчера вы отлично поработали!", "Продолжим сегодня? Новые слова уже ждут."),
            ("📖 5 минут английского", "Понемногу каждый день — самый надёжный путь. Откройте слова дня."),
        ],
        "en": [
            ("✨ Today's new words are ready", "A couple of minutes and your vocabulary grows again."),
            ("🚀 Great work yesterday!", "Shall we keep going? New words are waiting."),
            ("📖 5 minutes of English", "A little every day is the surest way. Open today's words."),
        ],
    },
    # 2–3 kun kirmagan — yengil, iliq.
    "winback_soft": {
        "uz": [
            ("👋 Qayerlarda qoldingiz?", "So'zlaringiz sizni sog'indi. Bugun 5 daqiqa ajrating — qaytish oson."),
            ("💙 Sizni sog'indik!", "Bir-ikki kunlik tanaffus — muammo emas. Muhimi, qaytib kelish."),
            ("🌱 Kichik qadam — katta natija", "Bugun atigi 5 ta so'z. Boshlash uchun shuning o'zi yetarli."),
            ("☕ Choy bilan 5 daqiqa ingliz tili?", "Qisqa mashq sizni kutyapti. Qaytib kelganingizdan xursand bo'lamiz!"),
        ],
        "ru": [
            ("👋 Куда вы пропали?", "Ваши слова соскучились. Уделите сегодня 5 минут — вернуться легко."),
            ("💙 Мы скучаем по вам!", "Пара дней перерыва — не проблема. Главное — вернуться."),
            ("🌱 Маленький шаг — большой результат", "Сегодня всего 5 слов. Для начала этого достаточно."),
            ("☕ 5 минут английского за чаем?", "Короткая тренировка ждёт. Будем рады вашему возвращению!"),
        ],
        "en": [
            ("👋 Where have you been?", "Your words miss you. Give it 5 minutes today — coming back is easy."),
            ("💙 We miss you!", "A day or two off is fine. What matters is coming back."),
            ("🌱 Small step, big results", "Just 5 words today. That's enough to restart."),
            ("☕ 5 minutes of English with your tea?", "A short session is waiting. We'd love to see you back!"),
        ],
    },
    # 5–7 kun — o'rganilgan so'zlar unutilmoqda (yo'qotish qo'rquvi).
    "winback_week": {
        "uz": [
            ("🧠 So'zlaringiz unutilmoqda", "Bir hafta takrorlamasangiz, o'rganganlaringizning yarmi yo'qoladi. 5 daqiqada qutqaring!"),
            ("💙 Bir haftadan beri ko'rinmaysiz", "Siz bilan yana birga o'qishni sog'indik. Bugun qisqa takrorlashdan boshlaymiz."),
            ("📉 Xotira sizni kutib turmaydi", "O'rgangan so'zlaringizni saqlab qolish uchun hozir eng to'g'ri payt."),
            ("🎯 Maqsadingizni eslang", "Ingliz tilini nega boshlagandingiz? O'sha sabab hali ham kutyapti."),
        ],
        "ru": [
            ("🧠 Ваши слова забываются", "Без повторения за неделю теряется половина выученного. Спасите их за 5 минут!"),
            ("💙 Вас не было целую неделю", "Мы скучаем по нашим занятиям. Начнём с короткого повторения."),
            ("📉 Память не ждёт", "Сейчас лучший момент, чтобы сохранить выученные слова."),
            ("🎯 Вспомните свою цель", "Зачем вы начали учить английский? Эта причина всё ещё ждёт."),
        ],
        "en": [
            ("🧠 Your words are fading", "After a week without review you lose about half of what you learned. Save them in 5 minutes!"),
            ("💙 It's been a week", "We miss studying with you. Let's start with a quick review."),
            ("📉 Memory doesn't wait", "Right now is the best moment to keep the words you've learned."),
            ("🎯 Remember your goal", "Why did you start learning English? That reason is still waiting."),
        ],
    },
    # 10–14 kun — yangi boshlanishni taklif qilish, bosimsiz.
    "winback_restart": {
        "uz": [
            ("🌅 Yangidan boshlaymizmi?", "Hech qachon kech emas. Bugun bitta qisqa dars — va yana yo'ldasiz."),
            ("💙 Sizni hali ham kutyapmiz", "Qayerda to'xtagan bo'lsangiz, o'sha joydan davom ettirasiz. Hammasi saqlangan."),
            ("🚀 Yangi seriya — yangi imkoniyat", "Bugun boshlang va 7 kunlik seriya yig'ing. Biz yordam beramiz!"),
        ],
        "ru": [
            ("🌅 Начнём заново?", "Никогда не поздно. Один короткий урок сегодня — и вы снова в пути."),
            ("💙 Мы всё ещё ждём вас", "Продолжите с того места, где остановились. Всё сохранено."),
            ("🚀 Новая серия — новый шанс", "Начните сегодня и соберите серию из 7 дней. Мы поможем!"),
        ],
        "en": [
            ("🌅 Fresh start?", "It's never too late. One short lesson today and you're back on track."),
            ("💙 We're still here for you", "Pick up right where you left off. Everything is saved."),
            ("🚀 New streak, new chance", "Start today and build a 7-day streak. We'll help you!"),
        ],
    },
    # 21–30 kun — oxirgi, eng yumshoq chaqiriq. Keyin to'xtaymiz.
    "winback_last": {
        "uz": [
            ("💙 Eshik siz uchun doim ochiq", "Ingliz tilini davom ettirmoqchi bo'lsangiz, so'zlaringiz shu yerda. 5 daqiqadan boshlang."),
            ("📖 Bir oy — yangi bob uchun yaxshi payt", "Kichik qadamdan boshlang: bugun 5 ta so'z."),
        ],
        "ru": [
            ("💙 Дверь для вас всегда открыта", "Если хотите продолжить английский — ваши слова здесь. Начните с 5 минут."),
            ("📖 Месяц — хороший момент для новой главы", "Начните с малого: 5 слов сегодня."),
        ],
        "en": [
            ("💙 The door is always open", "If you want to continue English, your words are right here. Start with 5 minutes."),
            ("📖 A month is a good time for a new chapter", "Start small: 5 words today."),
        ],
    },
    # Ro'yxatdan o'tgan, lekin hali birorta mashq qilmagan.
    "onboarding": {
        "uz": [
            ("👋 Birinchi so'zlaringiz tayyor!", "Bor-yo'g'i 5 daqiqa — va birinchi 10 ta so'zni yodlaysiz."),
            ("🚀 Boshlash eng qiyin qadam", "Uni birga qo'yamiz: bugun bitta qisqa dars."),
            ("✨ Ingliz tili — kuniga 5 daqiqa", "Kichik odatlar katta natija beradi. Birinchi darsni boshlang!"),
        ],
        "ru": [
            ("👋 Ваши первые слова готовы!", "Всего 5 минут — и первые 10 слов выучены."),
            ("🚀 Начать — самый трудный шаг", "Сделаем его вместе: один короткий урок сегодня."),
            ("✨ Английский — 5 минут в день", "Маленькие привычки дают большой результат. Начните первый урок!"),
        ],
        "en": [
            ("👋 Your first words are ready!", "Just 5 minutes and you'll learn your first 10 words."),
            ("🚀 Starting is the hardest step", "Let's take it together: one short lesson today."),
            ("✨ English in 5 minutes a day", "Small habits bring big results. Start your first lesson!"),
        ],
    },
}


def normalize_lang(lang) -> str:
    code = (lang or "").strip().lower()[:2]
    return code if code in SUPPORTED else DEFAULT_LANG


def pick(category: str, lang, user_id: int, day: date, **params):
    """(title, body) — variant foydalanuvchi va kunga qarab almashadi.

    `(user_id + kun_tartibi) % n` — ketma-ket ikki kunda bir xil variant
    chiqmaydi va har xil foydalanuvchilar bir kunda har xil matn oladi.
    """
    variants = TEXTS[category][normalize_lang(lang)]
    title, body = variants[(user_id + day.toordinal()) % len(variants)]
    if "streak" in params:
        params.setdefault("streak_next", params["streak"] + 1)
    return title.format(**params), body.format(**params)
