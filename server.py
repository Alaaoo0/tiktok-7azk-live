import asyncio
import hashlib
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
from fastapi.responses import FileResponse, HTMLResponse
from TikTokLive import TikTokLiveClient
from TikTokLive.events import CommentEvent, ConnectEvent, GiftEvent

load_dotenv()

ACTIVE_USERNAME = os.getenv("TIKTOK_USERNAME", "nova_scrolls").strip().lstrip("@")
if os.path.isfile("tiktok_username.txt"):
    try:
        saved = open("tiktok_username.txt", "r", encoding="utf-8").read().strip().lstrip("@")
        if saved:
            ACTIVE_USERNAME = saved
    except Exception:
        pass

# إعدادات محرك التوليد الخارجي
GEN_API_KEY = os.getenv("GEN_API_KEY", "").strip()
GEN_URL = os.getenv("GEN_URL", "https://api.groq.com/openai/v1/chat/completions").strip()
GEN_ENGINE = os.getenv("GEN_ENGINE", "llama-3.1-8b-instant").strip()
GEN_TIMEOUT = float(os.getenv("GEN_TIMEOUT", "7"))

GIFT_TIERS = {
    "rose": "blue",
    "tiktok": "blue",
    "finger heart": "blue",
    "ice cream": "blue",
    "banana": "purple",
    "hot pepper": "purple",
    "pepper": "purple",
    "chili": "purple",
    "hand hearts": "purple",
    "perfume": "purple",
    "donut": "gold",
    "little crown": "gold",
    "crown": "gold",
    "heart": "gold",
    "love you": "gold",
    "hugs": "gold",
    "kisses": "gold",
    "galaxy": "legend",
    "universe": "legend",
    "lion": "legend",
    "sports car": "legend",
    "friendship necklace": "legend",
}

GIFT_DIAMONDS = {
    "rose": 1, "tiktok": 1, "finger heart": 5, "banana": 10,
    "donut": 30, "little crown": 50, "hot pepper": 15, "pepper": 15,
    "ice cream": 10, "hand hearts": 10, "heart": 20, "galaxy": 1000,
    "lion": 500, "sports car": 700,
}

FORTUNE_BANK = {
    "blue": {
        "category": "الحظ اليومي",
        "cores": [
            "حظك اليوم أخضر والخير جاي بالطريق",
            "خبر حلو مفاجئ رح يوصلك قريباً",
            "شخص قريب يفكر فيك وبيتمنى لك السعادة",
            "أول خطوة تعملها اليوم رح تنجح بقوة",
            "باب رزق صغير رح ينفتحلك من مكان غير متوقع",
            "طاقتك الإيجابية اليوم بتجذب الناس إلك",
            "موقف بسيط اليوم رح يرسم ضحكة على وجهك",
            "الفرصة قريبة، خليك جاهز وخليك واثق",
            "رسالة أو اتصال قريب بيغيّر مزاجك للأحلى",
            "اختيار صغير اليوم بيجيبلك نتيجة كبيرة",
        ],
        "advices": [
            "لا تضيّع الفرصة وابدأ الآن",
            "ابتسم وتفاءل بالخير",
            "قلل التردد وثق بقرارك",
            "خلي قلبك صافي وروحك مرتاحة",
            "اهتم بتفاصيل صغيرة اليوم",
            "استغل طاقتك في شي مفيد",
            "جرب شي جديد ولو بسيط",
            "خليك قريب من الناس اللي تحبك",
        ],
    },
    "purple": {
        "category": "الصحة والطاقة",
        "cores": [
            "جسمك يحتاج نوم وترتاح شوي",
            "طاقتك ممتازة بس خفف القهوة والتوتر",
            "قلبك صافي ومشاعرك مرتاحة",
            "نشاطك اليوم عالي ومزاجك حلو",
            "صحتك بخير والأيام الجاية فيها نشاط",
            "جسمك يطلب ماء أكثر وحركة خفيفة",
            "راحتك النفسية أهم من أي شي اليوم",
            "توازنك الداخلي بيرجع لحاله قريباً",
            "طاقتك الإيجابية بتنعكس على كل حواليك",
            "يوم مناسب لترتيب روتينك الصحي",
        ],
        "advices": [
            "اشرب ماء ونام بكير",
            "امش 20 دقيقة وابتعد عن التوتر",
            "خذ نفس عميق وارتاح من الشاشة شوي",
            "كل شي خفيف وصحي اليوم",
            "حافظ على ضحكتك فهي دواء",
            "خلي يومك متوازن بين الشغل والراحة",
            "جرب تمدد عضلاتك الصبح",
            "قلل السهر وارتاح منيح",
        ],
    },
    "gold": {
        "category": "النصيب والمستقبل",
        "cores": [
            "نصيبك قريب وشخص صادق بيدخل حياتك",
            "مشروع أو فرصة عمل بتبلش قريباً",
            "اللي تعبت عليه الفترة الماضية رح يثمر",
            "خطوة عاطفية سعيدة جاية بالطريق",
            "سفر أو تغيير مكان بيجيبلك حظ كبير",
            "استقرار مادي قادم وارتياح بالبال",
            "قرار مهم رح يكون صح ويغيّر مسارك للأحلى",
            "شخص بيثق فيك رح يفتحلك باب مهم",
            "طريق جديد قدامك فيه نجاح واضح",
            "مرحلة أحلى جاية وقلبك مطمئن",
        ],
        "advices": [
            "لا تستعجل وثق بالوقت",
            "خطط منيح ونفذ بهدوء",
            "خليك صادق مع حالك ومع الناس",
            "استعد للخطوة الجاية بثقة",
            "لا تترك الفرصة تفوتك",
            "وازن بين عقلك وقلبك",
            "اكتب هدفك وخطوة الخطوة",
            "خليك منفتح على الجديد",
        ],
    },
    "legend": {
        "category": "الكشف الأسطوري",
        "cores": [
            "أنت من مواليد الحظ الذهبي ونصيبك كبير",
            "طاقة ملكية وكل اللي ببالك رح يتحقق بإصرار",
            "نجم اللايف! حظك استثنائي ورزقك واسع",
            "كشف كامل: خير قادم وسعادة قريبة وتوفيق بكل خطوة",
            "أنت محظوظ بالفطرة ومن يدعمك اليوم يشهد صعودك",
            "أبواب كبيرة رح تنفتحلك قريباً وتترك أثر",
            "حضورك قوي وتأثيرك واضح والناس تحبك",
            "مرحلة جديدة ومشرقة بانتظارك قريباً جداً",
            "حظك اليوم من أقوى الأيام اللي بتعدي عليك",
            "طريقك مرسوم بالنجاح والفرص بتلحقك",
        ],
        "advices": [
            "استمر ولا توقف، النجاح قريب",
            "خليك واثق وقود الناس بطاقتك",
            "اغتنم اللحظة وابدأ بأكبر خطوة",
            "ضعف النية يجيب لك كل خير",
            "خلي طموحك فوق أي عقبة",
            "أنت قدها وقدود",
            "خلي بصمتك تلمع",
            "شارك خيرك مع الناس",
        ],
    },
}

LUCKY_COLORS = ["الذهبي", "الأخضر", "الأزرق", "الوردي", "البنفسجي", "الأبيض", "الأحمر", "الفيروزي"]
ELEMENTS = ["النار", "الماء", "الهواء", "التراب"]

FOCUS_MAP = {
    "صحة": "الصحة والطاقة",
    "صحتي": "الصحة والطاقة",
    "تعب": "الراحة والطاقة",
    "نوم": "الراحة والطاقة",
    "طاقة": "الطاقة",
    "نصيب": "النصيب",
    "حب": "الحب والنصيب",
    "زواج": "النصيب",
    "حظ": "الحظ",
    "رزق": "الرزق",
    "شغل": "العمل والرزق",
    "مستقبل": "المستقبل",
    "برج": "البرج",
}

clients = set()
leaderboard = {}
events_log = []
event_counter = 0
live_task = None
live_client = None
live_state = "idle"
last_error = ""

deck_pools = {tier: [] for tier in FORTUNE_BANK}
last_fortunes = {}
user_comments = {}
user_focus = {}

GEN_SEM = asyncio.Semaphore(3)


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


def draw_unique(tier: str, key: str):
    bank = FORTUNE_BANK[tier][key]
    pool = deck_pools[tier]

    if not pool:
        pool.extend(("core", i) for i in random.sample(range(len(FORTUNE_BANK[tier]["cores"])), len(FORTUNE_BANK[tier]["cores"])))
        pool.extend(("advice", i) for i in random.sample(range(len(FORTUNE_BANK[tier]["advices"])), len(FORTUNE_BANK[tier]["advices"])))
        random.shuffle(pool)

    for pos, (kind, idx) in enumerate(pool):
        if kind == key:
            pool.pop(pos)
            return bank[idx]
    return random.choice(bank)


def profile_traits(handle: str, nickname: str) -> dict:
    seed = f"{handle or ''}|{nickname or ''}".encode("utf-8", "ignore")
    h = hashlib.sha256(seed).hexdigest()
    return {
        "lucky_num": int(h[:4], 16) % 99 + 1,
        "lucky_color": LUCKY_COLORS[int(h[4:6], 16) % len(LUCKY_COLORS)],
        "element": ELEMENTS[int(h[6:8], 16) % len(ELEMENTS)],
        "code": h[:6].upper(),
    }


def detect_focus(text: str) -> str:
    t = (text or "").lower()
    for k, v in FOCUS_MAP.items():
        if k in t:
            return v
    return ""


def clean_fortune(text: str) -> str:
    t = re.sub(r"\s+", " ", (text or "").strip())
    t = t.strip('"\'«»“”`')
    if len(t) > 210:
        t = t[:210].rsplit(" ", 1)[0]
    return t


def local_fortune(tier: str, user: str, handle: str, gift: str, diamonds: int, rank: int, focus: str):
    bank = FORTUNE_BANK.get(tier) or FORTUNE_BANK["blue"]
    traits = profile_traits(handle or user, user or "")
    prev = list(last_fortunes.get(user, []))

    core = draw_unique(tier, "core")
    for _ in range(5):
        if core not in prev:
            break
        core = draw_unique(tier, "core")

    advice = draw_unique(tier, "advice")
    extra = ""
    if focus:
        extra = f" تركيزك على {focus} واضح اليوم."
    elif user_comments.get(user):
        last_c = user_comments[user][-1][:24]
        extra = f" كلامك «{last_c}» فيه إشارة حلوة."

    percent = random.randint(68, 99)
    fortune = f"{core}. {advice}.{extra} 🔢 {traits['lucky_num']} | 🎨 {traits['lucky_color']} | ⚡ {percent}%"
    fortune = clean_fortune(fortune)
    last_fortunes.setdefault(user, deque(maxlen=3)).append(fortune)
    return bank["category"], fortune


def build_messages(context: dict):
    guide = (
        "أنت محرك كشف ترفيهي عربي لبث مباشر على تيك توك. "
        "اكتب جملتين قصيرتين جداً بالعربية (بحد أقصى 190 حرفاً) بأسلوب حماسي وودود ومخصص لصاحب الهدية. "
        "اعتمد على البيانات المرفقة: الاسم، اليوزر، الهدية، الدياموندات، الترتيب، بادج المتابعة، آخر التعليقات، "
        "رقم الحظ واللون والعنصر، والكشوف السابقة كي لا تكررها. "
        "أضف تفصيلة جديدة مرتبطة بنوع البطاقة وتفاصيل صاحبها. "
        "خليها ترفيه وتشجيع فقط: لا تشخيص طبي، ولا نصائح خطرة، ولا وعود مالية مؤكدة. "
        "لا تذكر أي شيء تقني أو أنك روبوت أو كيف تعمل. اكتب النص فقط بدون عناوين وبدون علامات اقتباس."
    )
    return [
        {"role": "system", "content": guide},
        {"role": "user", "content": "بيانات الكشف:\n" + json.dumps(context, ensure_ascii=False)},
    ]


def call_gen_service(messages):
    payload = json.dumps({
        "model": GEN_ENGINE,
        "messages": messages,
        "temperature": 0.95,
        "max_tokens": 140,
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


async def generate_fortune(tier: str, user: str, handle: str, gift_name: str, count: int,
                           diamonds: int, entry: dict, rank: int, follow_role: str = "", focus: str = ""):
    category = (FORTUNE_BANK.get(tier) or FORTUNE_BANK["blue"])["category"]
    traits = profile_traits(handle or user, user or "")
    comments = list(user_comments.get(user, []))
    previous = list(last_fortunes.get(user, []))
    fortune = ""

    if GEN_API_KEY:
        context = {
            "اسم_المشاهد": user,
            "اليوزر": handle or user,
            "الهدية": gift_name,
            "عدد_المرات": count,
            "دياموندات_هذه_الهدية": diamonds,
            "ترتيبه": rank,
            "بادج_المتابعة": follow_role or "غير معروف",
            "هداياه_السابقة": entry.get("gifts", 0),
            "مجموع_ديامونداته": entry.get("diamonds", 0),
            "آخر_تعليقاته": comments[-4:],
            "تركيز_مطلوب": focus or "",
            "نوع_البطاقة": category,
            "رقم_الحظ": traits["lucky_num"],
            "لون_الحظ": traits["lucky_color"],
            "العنصر": traits["element"],
            "رمز_الكشف": traits["code"],
            "كشوف_سابقة_لا_تكررها": previous,
        }
        try:
            async with GEN_SEM:
                raw = await asyncio.wait_for(
                    asyncio.to_thread(call_gen_service, build_messages(context)),
                    timeout=GEN_TIMEOUT + 1.5,
                )
            candidate = clean_fortune(raw)
            bad_terms = ("ذكاء اصطناعي", "ذكاء صناعي", "chatgpt", "نموذج لغوي")
            if candidate and len(candidate) >= 16 and not any(w in candidate.lower() for w in bad_terms):
                fortune = candidate
        except Exception as e:
            print(f"[GEN] fallback: {e}", flush=True)

    if not fortune:
        category, fortune = local_fortune(tier, user, handle, gift_name, diamonds, rank, focus)
    else:
        if "🔢" not in fortune and len(fortune) < 165:
            fortune = f"{fortune} 🔢 {traits['lucky_num']} | 🎨 {traits['lucky_color']}"
        fortune = clean_fortune(fortune)
        last_fortunes.setdefault(user, deque(maxlen=3)).append(fortune)

    return category, fortune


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
    top = get_top_leaderboard(limit=999)
    for i, item in enumerate(top, 1):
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
    if len(events_log) > 120:
        del events_log[:-120]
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
    })


def make_client(username):
    kwargs = {"unique_id": username}
    euler_key = os.getenv("EULER_API_KEY", "").strip()
    if euler_key:
        try:
            kwargs["euler_stream_api_key"] = euler_key
        except Exception:
            pass

    c = TikTokLiveClient(**kwargs)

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
        category = (FORTUNE_BANK.get(tier) or FORTUNE_BANK["blue"])["category"]

        avatar = ""
        try:
            if event.user.avatar_thumb and event.user.avatar_thumb.url_list:
                avatar = event.user.avatar_thumb.url_list[0]
        except Exception:
            pass

        count = event.repeat_count or 1
        handle = getattr(event.user, "unique_id", "") or ""
        follow_role = str(getattr(event.user, "follow_role", "") or "")

        print(f"[GIFT] {event.user.nickname} (@{handle}) -> {name} x{count} => {tier}", flush=True)

        # فتح البطاقة فوراً بحالة "جاري الكشف"
        opening = await push_event({
            "type": "opening",
            "user": event.user.nickname,
            "handle": handle,
            "avatar": avatar,
            "gift": name,
            "count": count,
            "diamonds": diamonds * count,
            "tier": tier,
            "category": category,
        })

        entry = update_leaderboard(event.user.nickname, avatar, diamonds, count)
        rank = get_user_rank(event.user.nickname)
        focus = user_focus.get(event.user.nickname, "")

        new_category, fortune = await generate_fortune(
            tier, event.user.nickname, handle, name, count,
            diamonds * count, entry or {}, rank, follow_role, focus
        )

        await push_event({
            "type": "gift",
            "open_id": opening.get("id"),
            "user": event.user.nickname,
            "handle": handle,
            "avatar": avatar,
            "gift": name,
            "count": count,
            "diamonds": diamonds * count,
            "tier": tier,
            "category": new_category,
            "fortune": fortune,
        })
        await push_event({"type": "leaderboard", "top": get_top_leaderboard()})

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
        return FileResponse("index.html", media_type="text/html")
    return HTMLResponse("<h1>index.html not found</h1>", status_code=404)


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "username": ACTIVE_USERNAME or None,
        "state": live_state,
        "error": last_error,
        "gen_ready": bool(GEN_API_KEY),
        "clients": len(clients),
    }


@app.get("/api/config")
async def api_config():
    return {
        "username": ACTIVE_USERNAME or "",
        "state": live_state,
        "error": last_error,
        "gen_ready": bool(GEN_API_KEY),
    }


@app.get("/api/poll")
async def api_poll(since: int = 0):
    new_events = [e for e in events_log if e["id"] > since]
    return {
        "events": new_events,
        "last_id": event_counter,
        "top": get_top_leaderboard(),
        "username": ACTIVE_USERNAME or "",
        "state": live_state,
        "error": last_error,
        "gen_ready": bool(GEN_API_KEY),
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
            "gen_ready": bool(GEN_API_KEY),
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
    category = FORTUNE_BANK[tier]["category"]
    diamonds = {"blue": 1, "purple": 10, "gold": 30, "legend": 500}.get(tier, 1)

    opening = await push_event({
        "type": "opening",
        "user": user,
        "handle": handle,
        "gift": f"بطاقة {tier}",
        "count": 1,
        "diamonds": diamonds,
        "tier": tier,
        "category": category,
    })

    entry = update_leaderboard(user, "", diamonds, 1)
    rank = get_user_rank(user)
    if focus:
        user_focus[user] = focus

    new_category, fortune = await generate_fortune(
        tier, user, handle, f"بطاقة {tier}", 1, diamonds, entry or {}, rank, "", focus or user_focus.get(user, "")
    )

    await push_event({
        "type": "gift",
        "open_id": opening.get("id"),
        "user": user,
        "handle": handle,
        "gift": f"بطاقة {tier}",
        "count": 1,
        "diamonds": diamonds,
        "tier": tier,
        "category": new_category,
        "fortune": fortune,
    })
    await push_event({"type": "leaderboard", "top": get_top_leaderboard()})
    return {
        "tier": tier,
        "category": new_category,
        "fortune": fortune,
        "gen_ready": bool(GEN_API_KEY),
    }


@app.get("/test/comment")
async def test_comment(text: str = "صحتي تعبانة شوي", user: str = "ضيف_اللايف"):
    record_comment(user, text)
    await push_event({"type": "comment", "user": user, "text": text})
    return {"sent": text, "focus": user_focus.get(user, "")}


@app.get("/test/reset")
async def test_reset():
    leaderboard.clear()
    deck_pools.update({t: [] for t in FORTUNE_BANK})
    last_fortunes.clear()
    user_comments.clear()
    user_focus.clear()
    await push_event({"type": "leaderboard", "top": []})
    return {"reset": True}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", "8000")))
