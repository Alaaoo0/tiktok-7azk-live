import asyncio
import json
import os
import random
import re
import time
import urllib.request
from collections import deque
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from TikTokLive import TikTokLiveClient
from TikTokLive.events import CommentEvent, ConnectEvent, GiftEvent

try:
    import edge_tts
except Exception:
    edge_tts = None

load_dotenv()

ACTIVE_USERNAME = os.getenv("TIKTOK_USERNAME", "nova_scrolls").strip().lstrip("@")
if os.path.isfile("tiktok_username.txt"):
    try:
        saved = open("tiktok_username.txt", "r", encoding="utf-8").read().strip().lstrip("@")
        if saved:
            ACTIVE_USERNAME = saved
    except Exception:
        pass

GEN_API_KEY = os.getenv("GEN_API_KEY", "").strip()
GEN_URL = os.getenv("GEN_URL", "https://api.groq.com/openai/v1/chat/completions").strip()
GEN_ENGINE = os.getenv("GEN_ENGINE", "llama-3.1-8b-instant").strip()
GEN_TIMEOUT = 6.0

GIFT_TIERS = {
    "rose": "blue", "tiktok": "blue", "finger heart": "blue", "ice cream": "blue",
    "banana": "purple", "hot pepper": "purple", "pepper": "purple", "chili": "purple",
    "hand hearts": "purple", "perfume": "purple",
    "donut": "gold", "little crown": "gold", "crown": "gold", "heart": "gold",
    "love you": "gold", "hugs": "gold", "kisses": "gold",
    "galaxy": "legend", "universe": "legend", "lion": "legend",
    "sports car": "legend", "friendship necklace": "legend",
}

GIFT_ICONS = {
    "rose": "🌹", "tiktok": "🎵", "finger heart": "🫰", "ice cream": "🍦",
    "banana": "🍌", "hot pepper": "🌶️", "pepper": "🌶️", "chili": "🌶️",
    "hand hearts": "🫶", "perfume": "🧴",
    "donut": "🍩", "little crown": "👑", "crown": "👑", "heart": "💖",
    "love you": "💘", "hugs": "🤗", "kisses": "💋",
    "galaxy": "🌌", "universe": "🌠", "lion": "🦁",
    "sports car": "🏎️", "friendship necklace": "📿",
}

GIFT_DIAMONDS = {
    "rose": 1, "tiktok": 1, "finger heart": 5, "banana": 10,
    "donut": 30, "little crown": 50, "hot pepper": 15, "pepper": 15,
    "ice cream": 10, "hand hearts": 10, "heart": 20, "galaxy": 1000,
    "lion": 500, "sports car": 700,
}

STYLES = {
    "royal": [
        "في مجلسك يا {user}، تُقرأ الأوراق بهدوء:",
        "لحضورك يا {user} هيبة خاصة، وهذه خلاصة الطالع:",
        "على بساط الكشف يا {user}، تظهر الإشارة التالية:",
    ],
    "mystic": [
        "همس الطالع يا {user} يقول:",
        "بين السطور يا {user}، تلمع إشارة خفية:",
        "الستر ينجلي قليلاً يا {user} ليكشف:",
    ],
    "poetic": [
        "كضوء الفجر على النوافذ يا {user}، يصل الكشف:",
        "كأن النسيم يحمل رسالة خاصة يا {user}:",
        "في دفتر الأيام يا {user}، سطر جديد ينتظرك:",
    ],
    "warm": [
        "اسمعها من القلب يا {user}،",
        "بكل هدوء وثقة يا {user}،",
        "رسالة قريبة لك يا {user}:",
    ],
    "epic": [
        "خطوتك القادمة يا {user} ليست عادية:",
        "في مسارك الكبير يا {user}، تبدأ محطة مفصلية:",
        "أمامك لحظة تستحق الوقوف يا {user}:",
    ],
    "calm": [
        "خذ نفساً عميقاً يا {user}،",
        "في صمت اللحظة يا {user}، يتضح التالي:",
        "بهدوء العارفين يا {user}،",
    ],
    "practical": [
        "خلاصة طالعك يا {user} باختصار:",
        "المفيد لك اليوم يا {user}:",
        "قرار اليوم يختصر عليك الطريق يا {user}:",
    ],
}

STYLE_NAMES = {
    "royal": "ملكي فخم",
    "mystic": "غامض عرّافي",
    "poetic": "شاعري",
    "warm": "ناصح دافئ",
    "epic": "ملحمي واثق",
    "calm": "هادئ روحاني",
    "practical": "عملي مباشر",
}

TIER_RULES = {
    "blue": "تتكلم حصراً عن الحظ اليومي والأحداث القريبة والرسائل والفرص الصغيرة. ممنوع ذكر الصحة أو النصيب العاطفي أو المال الكبير.",
    "purple": "تتكلم حصراً عن الصحة والطاقة والراحة الجسدية والنفسية والتوازن الداخلي. ممنوع ذكر النصيب أو العمل أو الحظ العام.",
    "gold": "تتكلم حصراً عن النصيب والعاطفة والعمل والمال والمستقبل والخطوات المفصلية. ممنوع ذكر الصحة أو تفاصيل اليوم العادية.",
    "legend": "كشف ملكي شامل وعميق جداً عن مسار الحياة الداخلي، التحولات المصيرية، الهيبة، الصبر، القرارات الكبرى، والمرحلة القادمة التي تعيد رسم السنوات المقبلة. اجعله أطول وأعمق من الباقي (من 4 إلى 5 جمل، حتى 430 حرف).",
}

FORTUNE_BANK = {
    "blue": {
        "category": "طالع اليوم",
        "cores": [
            "طاقة اليوم تحمل انفراجة هادئة في مسارك، وتواصل مؤجل ينتظر التوقيت المناسب.",
            "إشارات اليوم تشير إلى تحوّل خفيف في المزاج العام لصالحك، فامنح حدسك مساحة أوسع.",
            "باب صغير ينفتح من جهة لم تكن تحسب لها حساباً، والتفاصيل البسيطة ستقودك للاتجاه الصحيح.",
            "ما كان يشغلك بالأمس يبدأ بفقدان ثقله تدريجياً مع أول خطوة واضحة تخطوها اليوم.",
            "نبض اليوم يشير إلى رسالة أو لقاء يعيد ترتيب أوراقك الداخلية نحو الأفضل.",
            "حضورك الهادئ هو أقوى ما تملك اليوم، فلا تستعجل النتائج قبل اكتمال الصورة.",
            "رياح خفيفة تدفعك نحو فرصة لم تكن في الحسبان، فافتح عينيك على التفاصيل الصغيرة.",
            "شيء مؤجل يعود إلى الواجهة بلطف، ويطلب منك قراراً هادئاً لا متسرعاً.",
            "يوم مناسب لترتيب أولوياتك؛ ما تختاره الآن سيختصر عليك أياماً قادمة.",
            "نبرة صادقة تصل إليك اليوم تحمل مفتاحاً لفهم موقف كان غامضاً.",
        ],
        "details": [
            "احتمال رسالة أو اتصال مفاجئ مرتفع اليوم.",
            "التوقيت بعد العصر مناسب لمبادرة صغيرة.",
            "التركيز على أمر واحد أفضل من تشتيت نفسك.",
            "حديث قصير مع شخص قريب يفتح لك باباً.",
            "التفاصيل البسيطة تحمل لك إشارة مهمة.",
        ],
        "advices": [
            "ثبّت قراراً واحداً مؤجلاً دون تردد.",
            "تعامل مع التفاصيل بهدوء ولا تلتفت للضجيج.",
            "امنح نفسك مساحة صافية بعيداً عن الاستعجال.",
            "استمع أكثر مما تتحدث، فالجواب قادم قريباً.",
            "أنجز المهمة الأهم أولاً قبل البقية.",
        ],
    },
    "purple": {
        "category": "الطاقة والحضور",
        "cores": [
            "حضورك أقوى من أيام مضت، لكن جسدك يطلب إبطاءً ذكياً لا توقفاً كاملاً.",
            "هناك فرق بين الانشغال بالتفاصيل وإدارة الأهم، وتوازنك الداخلي هو رأس مالك اليوم.",
            "صفاء ذهنك الليلة يساوي مكسب أسبوع كامل، فاسمح لنفسك براحة عميقة.",
            "طاقتك مرتفعة لكنها تحتاج توجيهاً، فاجمع انتباهك في هدف واحد واضح.",
            "نبضك هادئ ومتزن، وحافظ على هذه المساحة الصافية لأنها تجلب قرارات أدق.",
            "رسالة من جسدك: ماء أكثر، نوم أهدأ، وضغط أقل على التفاصيل.",
            "إشارة هادئة إلى أن راحتك النفسية ليست رفاهية بل أولوية اليوم.",
            "عقلك صافٍ لكنه يحتاج مسافة قصيرة من الشاشات والضجيج.",
        ],
        "details": [
            "أفضل وقت للراحة والاسترخاء مساء اليوم.",
            "قلل السهر والكافيين بعد العصر.",
            "خذ فترات توقف قصيرة أثناء العمل.",
            "تمدد وامشِ قليلاً لتجديد الدورة الدموية.",
        ],
        "advices": [
            "ارفع وتيرة العناية بنفسك اليوم.",
            "اهدئ من إيقاع السهر وخذ قسطاً كافياً.",
            "قلل الضجيج الذهني قبل النوم.",
            "اشرب ماءً أكثر وخذ فترات راحة قصيرة.",
        ],
    },
    "gold": {
        "category": "النصيب والمسار",
        "cores": [
            "بوابة قريبة تُفتح لاختيار كنت تتجنبه أو تنتظره منذ زمن، ووقتك الآن مناسب.",
            "في العاطفة أو العمل، الظهور بصدق واضح أفضل من محاولات إرضاء متعبة.",
            "نصيبك يميل لمن يشبه طموحك وهدوءك معاً، فلا تستعجل فالوقت يعمل لصالحك.",
            "خطوة مهنية أو مالية تأخذ وضعها الصحيح قريباً، فراجع أوراقك وجهّز نفسك.",
            "تغيير مكان أو مسار جديد يحمل لك حظاً أنقى مما كنت تتوقع.",
            "حديث صادق يفتح باباً مغلقاً منذ مدة، فلا تخف من قول ما تشعر به بوضوح راقٍ.",
        ],
        "details": [
            "راجع أرقامك أو عروضك قبل اتخاذ الخطوة.",
            "احتمال تواصل مهم من جهة عمل أو شخص مهتم.",
            "الوضوح العاطفي اليوم يختصر عليك أشهراً.",
            "فرصة مالية أو وظيفية قريبة تحتاج تجهيزاً.",
        ],
        "advices": [
            "خطط بهدوء ولا تستعجل الحصاد.",
            "وازن بين العقل والحدس في قراراتك القريبة.",
            "لا توقّع على شيء قبل مراجعة تفاصيله.",
            "استعد للخطوة القادمة بثقة دون اندفاع.",
        ],
    },
    "legend": {
        "category": "الكشف الملكي الشامل",
        "cores": [
            "خريطة أيامك القادمة تحمل تحولاً هيكلياً في مستوى حياتك ومكانتك بين الناس، فما كنت تراه بعيداً يبدأ بالاقتراب.",
            "ما زرعته بصمت في سنواتك الماضية يخرج الآن إلى العلن، وحافظ على هدوءك حين يلاحظ الآخرون حجم التغيير الذي يحدث فيك.",
            "قوتك الحقيقية في ضبط إيقاعك الداخلي لا في إثبات نفسك لمن لا يستحق، والمرحلة القادمة تكشف معدنك الأصلي.",
            "مفترق طرق مهم يلوح في أفق حياتك، واختيارك القادم لن يغيّر يومك فقط بل سيعيد رسم ملامح السنوات الخمس المقبلة.",
            "طالعك اليوم من أقوى ما يمر عليك في هذه الفترة، فالفرص الكبيرة تنجذب لهيبتك الهادئة ووضوح نيتك رغم كل ما مررت به.",
            "مرحلة جديدة تبدأ من حيث ظننت أن الأمور توقفت نهائياً، وللأفضل وبشكل ثابت لا رجعة فيه.",
            "أبواب كبيرة تتحرك بهدوء في الخلفية دون أن تدري، وستظهر نتائجها في توقيت مفاجئ يغيّر نظرتك لنفسك.",
            "خطوة كنت تؤجلها خوفاً من عدم الجاهزية أصبحت الآن أكثر أماناً مما تتصور، لأنك نضجت أكثر من قبل.",
        ],
        "details": [
            "تغيير واضح في التقدير أو المكانة أو الدائرة المحيطة بك.",
            "قرار مصيري قريب يعيد ترتيب أولويات حياتك من جذورها.",
            "فرصة كبيرة تدخل بهدوء إذا حافظت على ثباتك الداخلي.",
            "ثمار صبرك الطويل تظهر علناً عما قريب أمام الجميع.",
            "ثقتك الهادئة اليوم هي مفتاحك الأكبر لفتح ما كان مغلقاً.",
        ],
        "advices": [
            "حافظ على اتزانك ولا تستعجل إعلان خطواتك الكبيرة.",
            "ثبّت رؤيتك الكبيرة وتجاهل المشتتات الصغيرة التي تحاول كسر تركيزك.",
            "استثمر حضورك الهادئ اليوم فهو أقوى من أي كلام.",
            "افتح باباً لفرصة كبيرة دون تردد، فالتوقيت يعمل لصالحك.",
            "خلي قرارك واضحاً وصامتاً حتى ينضج تماماً في وقته.",
            "ضع خطتك الكبيرة على ورق واستمر بخطوة واحدة يومياً بثبات.",
            "لا تشرح خطواتك للجميع، اكتفِ بالنتائج حين تظهر.",
            "امنح نفسك ثقة أكبر في اللحظات المفصلية التي تحدد مسارك.",
        ],
    },
}

CLOSINGS = [
    "والنتيجة بيدك، فاختر خطوتك بهدوء.",
    "ثق بما يبدأ الآن، فهو بداية صحيحة.",
    "أغلق باب التردد وافتح باب التجربة.",
    "الطريق يظهر لمن يسير بثبات.",
    "خلي نيتك صافية، والباقي يأتي في وقته.",
    "تذكّر أن الهدوء قوة لا ضعف.",
    "كل خطوة صادقة اليوم تشبه بذرة لغدٍ أجمل.",
]

FOCUS_MAP = {
    "صحة": "الصحة والطاقة", "صحتي": "الصحة والطاقة",
    "تعب": "الراحة والطاقة", "نوم": "الراحة والطاقة",
    "طاقة": "الطاقة", "نصيب": "النصيب", "حب": "الحب والنصيب",
    "زواج": "النصيب", "حظ": "الحظ", "رزق": "الرزق",
    "شغل": "العمل والرزق", "مستقبل": "المستقبل", "برج": "البرج",
}

clients = set()
leaderboard = {}
events_log = []
event_counter = 0
live_task = None
live_client = None
live_state = "idle"
last_error = ""

core_pools = {tier: [] for tier in FORTUNE_BANK}
detail_pools = {tier: [] for tier in FORTUNE_BANK}
advice_pools = {tier: [] for tier in FORTUNE_BANK}
user_recent = {}
global_recent = deque(maxlen=45)
last_style_per_user = {}
last_core_per_user = {}
user_comments = {}
user_focus = {}
GEN_SEM = asyncio.Semaphore(2)


def resolve_tier(gift_name: str, diamonds: int = 0) -> str:
    name = (gift_name or "").strip().lower()
    if name in GIFT_TIERS:
        return GIFT_TIERS[name]
    if any(k in name for k in ("galaxy", "lion", "car", "universe")):
        return "legend"
    if any(k in name for k in ("crown", "heart", "hug", "love", "donut")):
        return "gold"
    if any(k in name for k in ("banana", "pepper", "chili", "ice", "perfume")):
        return "purple"
    if diamonds >= 300:
        return "legend"
    if diamonds >= 20:
        return "gold"
    if diamonds >= 8:
        return "purple"
    return "blue"


def resolve_gift_icon(gift_name: str, tier: str = "blue") -> str:
    name = (gift_name or "").strip().lower()
    if name in GIFT_ICONS:
        return GIFT_ICONS[name]
    for k, v in GIFT_ICONS.items():
        if k in name:
            return v
    return {
        "blue": "🔮",
        "purple": "🌿",
        "gold": "👑",
        "legend": "🌟",
    }.get(tier, "🎁")


def draw_from_pool(pool_dict, tier: str, bank_key: str):
    bank = FORTUNE_BANK[tier][bank_key]
    pool = pool_dict[tier]
    if not pool:
        idxs = list(range(len(bank)))
        random.shuffle(idxs)
        pool.extend(idxs)
    idx = pool.pop()
    return bank[idx]


def detect_focus(text: str) -> str:
    t = (text or "").lower()
    for k, v in FOCUS_MAP.items():
        if k in t:
            return v
    return ""


def clean_fortune(text: str, max_len: int = 300) -> str:
    t = text or ""
    t = re.sub(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", "", t)
    t = re.sub(r"[0-9٠-٩%]+", "", t)
    t = re.sub(r"(🔢|🎨|⚡|💎|\|)", " ", t)
    t = re.sub(r"\s+", " ", t).strip().strip('"\'«»“”`')
    if len(t) > max_len:
        t = t[:max_len].rsplit(" ", 1)[0]
    return t


def clean_tts_text(text: str) -> str:
    t = text or ""
    t = re.sub(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", " ", t)
    t = re.sub(r"(🔢|🎨|⚡|💎|\|)", " ", t)
    t = re.sub(r"[^\u0600-\u06FFa-zA-Z\s،.!؟:؛\-]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t[:700]


def focus_allowed(tier: str, focus: str) -> str:
    if not focus:
        return ""
    if tier == "purple" and any(k in focus for k in ("الصحة", "الطاقة", "الراحة")):
        return focus
    if tier == "gold" and any(k in focus for k in ("النصيب", "الحب", "العمل", "الرزق", "المستقبل", "البرج", "الحظ")):
        return focus
    if tier in ("blue", "legend") and any(k in focus for k in ("الحظ", "المستقبل", "الرزق", "النصيب")):
        return focus
    return ""


def compose_local_fortune(tier: str, user: str, handle: str, focus: str = ""):
    bank = FORTUNE_BANK.get(tier) or FORTUNE_BANK["blue"]
    prev_list = list(user_recent.get(user, []))
    prev_cores = last_core_per_user.get(user)

    style_options = [s for s in STYLES.keys() if s != last_style_per_user.get(user)]
    style = random.choice(style_options or list(STYLES.keys()))
    last_style_per_user[user] = style

    opening_templates = STYLES[style]
    opening = random.choice(opening_templates).format(user=user or "صاحب الكشف")

    core = draw_from_pool(core_pools, tier, "cores")
    attempts = 0
    while attempts < 8 and core == prev_cores:
        core = draw_from_pool(core_pools, tier, "cores")
        attempts += 1

    detail = draw_from_pool(detail_pools, tier, "details")
    advice = draw_from_pool(advice_pools, tier, "advices")
    closing = random.choice(CLOSINGS)

    relevant_focus = focus_allowed(tier, focus)
    extra = ""
    if relevant_focus:
        extra = f" وما يشغلك بخصوص {relevant_focus} يجد صداه العميق في هذا الكشف."
    elif user_comments.get(user) and tier in ("blue", "legend"):
        last_c = clean_fortune(user_comments[user][-1])[:26]
        if last_c:
            extra = f" وكلامك «{last_c}» يحمل إشارة واضحة."

    if tier == "legend":
        second_core = draw_from_pool(core_pools, tier, "cores")
        for _ in range(4):
            if second_core != core:
                break
            second_core = draw_from_pool(core_pools, tier, "cores")
        raw_fortune = f"{opening} {core} {second_core} {detail} {advice} {extra} {closing}"
        max_len = 500
    else:
        raw_fortune = f"{opening} {core} {detail} {advice} {extra} {closing}"
        max_len = 310

    fortune = clean_fortune(raw_fortune, max_len=max_len)

    for _ in range(6):
        if fortune not in prev_list and fortune not in global_recent:
            break
        core = draw_from_pool(core_pools, tier, "cores")
        detail = draw_from_pool(detail_pools, tier, "details")
        advice = draw_from_pool(advice_pools, tier, "advices")
        opening = random.choice(opening_templates).format(user=user or "صاحب الكشف")
        closing = random.choice(CLOSINGS)
        if tier == "legend":
            second_core = draw_from_pool(core_pools, tier, "cores")
            raw_fortune = f"{opening} {core} {second_core} {detail} {advice} {extra} {closing}"
            max_len = 500
        else:
            raw_fortune = f"{opening} {core} {detail} {advice} {extra} {closing}"
            max_len = 310
        fortune = clean_fortune(raw_fortune, max_len=max_len)

    last_core_per_user[user] = core
    user_recent.setdefault(user, deque(maxlen=5)).append(fortune)
    global_recent.append(fortune)
    return bank["category"], fortune, style


def call_gen_service(messages, max_tokens: int = 240):
    payload = json.dumps({
        "model": GEN_ENGINE,
        "messages": messages,
        "temperature": 0.9,
        "max_tokens": max_tokens,
    }, ensure_ascii=False).encode("utf-8")

    req = urllib.request.Request(
        GEN_URL,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {GEN_API_KEY}",
            "User-Agent": "NovaCardsLive/1.0",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=GEN_TIMEOUT) as resp:
        body = resp.read().decode("utf-8", "ignore")
    obj = json.loads(body)
    choices = obj.get("choices") or []
    if not choices:
        return ""
    msg = choices[0].get("message") or {}
    return msg.get("content") or ""


async def generate_ai_fortune(tier: str, user: str, handle: str, gift_name: str, count: int,
                              diamonds: int, entry: dict, rank: int, follow_role: str,
                              focus: str, style: str, prev_list: list):
    if not GEN_API_KEY:
        return None, None

    category = (FORTUNE_BANK.get(tier) or FORTUNE_BANK["blue"])["category"]
    style_desc = STYLE_NAMES.get(style, "راقي وهادئ")
    topic_rule = TIER_RULES.get(tier, "")
    is_legend = (tier == "legend")
    max_len = 460 if is_legend else 280
    min_len = 180 if is_legend else 40
    max_tokens = 380 if is_legend else 240

    context = {
        "اسم_المشاهد": user,
        "اليوزر": handle or user,
        "الهدية": gift_name,
        "عدد_المرات": count,
        "دياموندات": diamonds,
        "ترتيبه": rank,
        "بادج_المتابعة": follow_role or "غير معروف",
        "هداياه_السابقة": entry.get("gifts", 0),
        "مجموع_ديامونداته": entry.get("diamonds", 0),
        "آخر_تعليقاته": list(user_comments.get(user, []))[-3:],
        "نوع_البطاقة": category,
        "قاعدة_موضوع_البطاقة_الإلزامية": topic_rule,
        "الأسلوب_المطلوب": style_desc,
        "كشوف_سابقة_لا_تكررها": prev_list[-4:],
    }
    guide = (
        "أنت كاتب نصوص كشف طالع وتاروت راقٍ وفخم لبث تيك توك. "
        + (
            "اكتب كشفاً ملكياً عميقاً من أربع إلى خمس جمل بالعربية الفصحى الراقية (بحد أقصى 430 حرف) "
            "يتحدث بعمق عن مسار حياة صاحب الهدية، تحولاته الداخلية، صبره، مكانته القادمة، والقرار المصيري الذي ينتظره. "
            if is_legend else
            "اكتب ثلاث جمل بالعربية الفصحى الراقية (بحد أقصى 250 حرف) تحتوي: قراءة، تفصيلة عملية، ونصيحة. "
        )
        + "التزم حرفياً بقاعدة موضوع البطاقة الإلزامية ولا تخرج عنها إطلاقاً. "
        "ممنوع منعاً باتاً ذكر أي أرقام أو نسب مئوية أو ألوان حظ أو إيموجي أو كلام طفولي. "
        "لا تكرر أي جملة من قائمة الكشوف السابقة. "
        "لا تشخيص طبي ولا وعود مالية مؤكدة. اكتب النص فقط بدون عناوين."
    )
    try:
        async with GEN_SEM:
            raw = await asyncio.wait_for(
                asyncio.to_thread(call_gen_service, [
                    {"role": "system", "content": guide},
                    {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
                ], max_tokens),
                timeout=GEN_TIMEOUT + 1.0,
            )
        candidate = clean_fortune(raw, max_len=max_len)
        if candidate and len(candidate) >= min_len and candidate not in prev_list and candidate not in global_recent:
            global_recent.append(candidate)
            user_recent.setdefault(user, deque(maxlen=5)).append(candidate)
            return category, candidate
    except Exception as e:
        print(f"[GEN] fallback fast: {e}", flush=True)

    return None, None


def update_leaderboard(user, avatar, diamonds, count=1):
    if not user:
        return None
    entry = leaderboard.get(user)
    if not entry:
        entry = {"user": user, "avatar": avatar or "", "diamonds": 0, "gifts": 0}
        leaderboard[user] = entry
    if avatar and not entry["avatar"]:
        entry["avatar"] = avatar
    entry["diamonds"] += max(0, diamonds) * max(1, count)
    entry["gifts"] += max(1, count)
    return entry


def get_top_leaderboard(limit=5):
    return sorted(leaderboard.values(), key=lambda x: (x["diamonds"], x["gifts"]), reverse=True)[:limit]


def get_user_rank(user: str) -> int:
    for i, item in enumerate(get_top_leaderboard(limit=999), 1):
        if item.get("user") == user:
            return i
    return 0


def record_comment(user: str, text: str):
    if not user or not text:
        return
    user_comments.setdefault(user, deque(maxlen=4)).append(text[:120])
    focus = detect_focus(text)
    if focus:
        user_focus[user] = focus


async def broadcast(data):
    payload = json.dumps(data, ensure_ascii=False)
    dead = []
    for ws in list(clients):
        try:
            await ws.send_text(payload)
        except Exception:
            dead.append(ws)
    for ws in dead:
        clients.discard(ws)


async def push_event(data):
    global event_counter
    event_counter += 1
    item = dict(data)
    item["id"] = event_counter
    item["ts"] = time.time()
    events_log.append(item)
    if len(events_log) > 180:
        del events_log[:-180]
    await broadcast(item)
    return item


async def broadcast_status():
    await push_event({
        "type": "status",
        "username": ACTIVE_USERNAME,
        "state": live_state,
        "connected": live_state == "connected",
        "error": last_error,
        "gen_ready": bool(GEN_API_KEY),
        "tts_ready": bool(edge_tts),
    })


def make_client(username):
    c = TikTokLiveClient(unique_id=username)

    @c.on(ConnectEvent)
    async def on_connect(event: ConnectEvent):
        global live_state, last_error
        live_state = "connected"
        last_error = ""
        print(f"[LIVE] Connected @{event.unique_id}", flush=True)
        await push_event({"type": "connect", "user": event.unique_id})
        await broadcast_status()

    @c.on(GiftEvent)
    async def on_gift(event: GiftEvent):
        name = event.gift.name or ""
        diamonds = event.gift.diamond_count or GIFT_DIAMONDS.get(name.lower(), 10)
        tier = resolve_tier(name, diamonds)
        gift_icon = resolve_gift_icon(name, tier)
        avatar = ""
        try:
            if event.user.avatar_thumb and event.user.avatar_thumb.url_list:
                avatar = event.user.avatar_thumb.url_list[0]
        except Exception:
            pass

        count = event.repeat_count or 1
        handle = getattr(event.user, "unique_id", "") or ""
        follow_role = str(getattr(event.user, "follow_role", "") or "")

        print(f"[GIFT] {event.user.nickname} ({gift_icon}) -> {name} x{count} => {tier}", flush=True)

        entry = update_leaderboard(event.user.nickname, avatar, diamonds, count)
        rank = get_user_rank(event.user.nickname)
        focus = user_focus.get(event.user.nickname, "")
        prev_list = list(user_recent.get(event.user.nickname, []))

        category, fortune, style = compose_local_fortune(tier, event.user.nickname, handle, focus)

        ev = await push_event({
            "type": "gift",
            "user": event.user.nickname,
            "handle": handle,
            "avatar": avatar,
            "gift": name,
            "gift_icon": gift_icon,
            "count": count,
            "diamonds": diamonds * count,
            "tier": tier,
            "category": category,
            "fortune": fortune,
            "style": STYLE_NAMES.get(style, ""),
        })
        base_id = ev["id"]
        await push_event({"type": "leaderboard", "top": get_top_leaderboard()})

        async def ai_upgrade():
            if not GEN_API_KEY:
                return
            new_cat, new_fort = await generate_ai_fortune(
                tier, event.user.nickname, handle, name, count,
                diamonds * count, entry or {}, rank, follow_role, focus, style, prev_list
            )
            if new_fort and new_fort != fortune:
                await push_event({
                    "type": "gift",
                    "base_id": base_id,
                    "user": event.user.nickname,
                    "handle": handle,
                    "avatar": avatar,
                    "gift": name,
                    "gift_icon": gift_icon,
                    "count": count,
                    "tier": tier,
                    "category": new_cat or category,
                    "fortune": new_fort,
                    "style": STYLE_NAMES.get(style, ""),
                    "upgrade": True,
                })

        asyncio.create_task(ai_upgrade())

    @c.on(CommentEvent)
    async def on_comment(event: CommentEvent):
        record_comment(event.user.nickname, event.comment)
        await push_event({"type": "comment", "user": event.user.nickname, "text": event.comment})

    return c


async def run_live_client(c):
    global live_state, last_error
    while True:
        try:
            live_state = "connecting"
            last_error = ""
            await broadcast_status()
            print(f"[LIVE] Connecting @{ACTIVE_USERNAME} ...", flush=True)
            await c.start()
        except asyncio.CancelledError:
            live_state = "idle"
            raise
        except Exception as e:
            live_state = "error"
            last_error = str(e)[:180]
            print(f"[LIVE] Error: {e}", flush=True)
            await broadcast_status()
        await asyncio.sleep(4)


async def switch_username(new_username: str):
    global ACTIVE_USERNAME, live_task, live_client, live_state, last_error
    clean = (new_username or "").strip().lstrip("@")
    if not clean:
        return {"ok": False, "error": "اكتب اسم يوزر تيك توك أول"}

    if live_task:
        live_task.cancel()
        try:
            await live_task
        except Exception:
            pass
        live_task = None

    if live_client:
        try:
            if hasattr(live_client, "disconnect"):
                await live_client.disconnect()
        except Exception:
            pass
        live_client = None

    ACTIVE_USERNAME = clean
    live_state = "connecting"
    last_error = ""
    try:
        with open("tiktok_username.txt", "w", encoding="utf-8") as f:
            f.write(clean)
    except Exception:
        pass

    live_client = make_client(clean)
    live_task = asyncio.create_task(run_live_client(live_client))
    await broadcast_status()
    return {"ok": True, "username": clean, "state": live_state}


@asynccontextmanager
async def lifespan(app: FastAPI):
    global live_task, live_client, live_state
    if ACTIVE_USERNAME:
        live_client = make_client(ACTIVE_USERNAME)
        live_task = asyncio.create_task(run_live_client(live_client))
    else:
        live_state = "no_user"
    yield
    if live_task:
        live_task.cancel()
        try:
            await live_task
        except Exception:
            pass


app = FastAPI(lifespan=lifespan)


@app.get("/")
async def index():
    if os.path.isfile("index.html"):
        return FileResponse("index.html", media_type="text/html", headers={"Cache-Control": "no-store"})
    return HTMLResponse("<h1>index.html not found</h1>", status_code=404)


@app.get("/health")
async def health():
    return {
        "status": "ok", "username": ACTIVE_USERNAME or None,
        "state": live_state, "error": last_error,
        "gen_ready": bool(GEN_API_KEY), "tts_ready": bool(edge_tts),
        "clients": len(clients), "version": "v1009",
    }


@app.get("/api/config")
async def api_config():
    return {
        "username": ACTIVE_USERNAME or "", "state": live_state,
        "error": last_error, "gen_ready": bool(GEN_API_KEY),
        "tts_ready": bool(edge_tts), "version": "v1009",
    }


@app.get("/api/tts")
async def api_tts(text: str = Query(default=""), voice: str = Query(default="ar-SA-HamedNeural")):
    if edge_tts is None:
        return JSONResponse({"ok": False, "error": "edge_tts_not_installed"}, status_code=503)
    clean = clean_tts_text(text)
    if not clean:
        return JSONResponse({"ok": False, "error": "empty_text"}, status_code=400)
    try:
        comm = edge_tts.Communicate(clean, voice)
        buf = bytearray()
        async for chunk in comm.stream():
            if chunk.get("type") == "audio":
                buf.extend(chunk["data"])
        if not buf:
            return JSONResponse({"ok": False, "error": "no_audio"}, status_code=502)
        return Response(content=bytes(buf), media_type="audio/mpeg", headers={"Cache-Control": "no-store"})
    except Exception as e:
        print(f"[TTS] error: {e}", flush=True)
        return JSONResponse({"ok": False, "error": str(e)[:140]}, status_code=503)


@app.get("/api/poll")
async def api_poll(since: int = 0):
    new_events = [e for e in events_log if e["id"] > since]
    return {
        "events": new_events, "last_id": event_counter,
        "top": get_top_leaderboard(), "username": ACTIVE_USERNAME or "",
        "state": live_state, "error": last_error, "gen_ready": bool(GEN_API_KEY),
        "tts_ready": bool(edge_tts), "version": "v1009",
    }


@app.post("/api/set-user")
async def api_set_user(username: str = Query(default="")):
    return await switch_username(username)


@app.get("/api/set-user/{username}")
async def api_set_user_get(username: str):
    return await switch_username(username)


@app.get("/leaderboard")
async def get_leaderboard():
    return {"top": get_top_leaderboard()}


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws.accept()
    clients.add(ws)
    try:
        await ws.send_text(json.dumps({"type": "leaderboard", "top": get_top_leaderboard()}, ensure_ascii=False))
        await ws.send_text(json.dumps({
            "type": "status", "username": ACTIVE_USERNAME, "state": live_state,
            "connected": live_state == "connected", "error": last_error,
            "gen_ready": bool(GEN_API_KEY), "tts_ready": bool(edge_tts),
        }, ensure_ascii=False))
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        clients.discard(ws)
    except Exception:
        clients.discard(ws)


@app.get("/test/card/{tier}")
async def test_card(tier: str, user: str = "ضيف_اللايف", handle: str = "guest", focus: str = ""):
    tier = tier if tier in FORTUNE_BANK else "blue"
    diamonds = {"blue": 1, "purple": 10, "gold": 30, "legend": 500}.get(tier, 1)
    icon = {"blue": "🔮", "purple": "🌿", "gold": "👑", "legend": "🌟"}.get(tier, "🎁")
    entry = update_leaderboard(user, "", diamonds, 1)
    rank = get_user_rank(user)
    if focus:
        user_focus[user] = focus

    prev_list = list(user_recent.get(user, []))
    category, fortune, style = compose_local_fortune(tier, user, handle, focus or user_focus.get(user, ""))

    ev = await push_event({
        "type": "gift", "user": user, "handle": handle,
        "gift": icon, "gift_icon": icon, "count": 1, "diamonds": diamonds,
        "tier": tier, "category": category, "fortune": fortune,
        "style": STYLE_NAMES.get(style, ""),
    })
    base_id = ev["id"]
    await push_event({"type": "leaderboard", "top": get_top_leaderboard()})

    if GEN_API_KEY:
        async def ai_up():
            nc, nf = await generate_ai_fortune(tier, user, handle, icon, 1, diamonds, entry or {}, rank, "", focus or user_focus.get(user, ""), style, prev_list)
            if nf and nf != fortune:
                await push_event({
                    "type": "gift", "base_id": base_id, "user": user, "handle": handle,
                    "gift": icon, "gift_icon": icon, "tier": tier, "category": nc or category,
                    "fortune": nf, "style": STYLE_NAMES.get(style, ""), "upgrade": True,
                })
        asyncio.create_task(ai_up())

    return {
        "id": base_id,
        "tier": tier,
        "category": category,
        "fortune": fortune,
        "style": STYLE_NAMES.get(style, ""),
        "gift_icon": icon,
        "gen_ready": bool(GEN_API_KEY),
        "tts_ready": bool(edge_tts),
    }


@app.get("/test/comment")
async def test_comment(text: str = "صحتي تعبانة شوي", user: str = "ضيف_اللايف"):
    record_comment(user, text)
    await push_event({"type": "comment", "user": user, "text": text})
    return {"sent": text, "focus": user_focus.get(user, "")}


@app.get("/test/reset")
async def test_reset():
    leaderboard.clear()
    core_pools.update({t: [] for t in FORTUNE_BANK})
    detail_pools.update({t: [] for t in FORTUNE_BANK})
    advice_pools.update({t: [] for t in FORTUNE_BANK})
    user_recent.clear()
    global_recent.clear()
    last_style_per_user.clear()
    last_core_per_user.clear()
    user_comments.clear()
    user_focus.clear()
    await push_event({"type": "leaderboard", "top": []})
    return {"reset": True}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", "8000")))
