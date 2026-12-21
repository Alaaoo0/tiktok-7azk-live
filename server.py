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

GEN_API_KEY = os.getenv("GEN_API_KEY", "").strip()
GEN_URL = os.getenv("GEN_URL", "https://api.groq.com/openai/v1/chat/completions").strip()
GEN_ENGINE = os.getenv("GEN_ENGINE", "llama-3.1-8b-instant").strip()
GEN_TIMEOUT = 3.2

GIFT_TIERS = {
    "rose": "blue", "tiktok": "blue", "finger heart": "blue", "ice cream": "blue",
    "banana": "purple", "hot pepper": "purple", "pepper": "purple", "chili": "purple",
    "hand hearts": "purple", "perfume": "purple",
    "donut": "gold", "little crown": "gold", "crown": "gold", "heart": "gold",
    "love you": "gold", "hugs": "gold", "kisses": "gold",
    "galaxy": "legend", "universe": "legend", "lion": "legend",
    "sports car": "legend", "friendship necklace": "legend",
}

GIFT_DIAMONDS = {
    "rose": 1, "tiktok": 1, "finger heart": 5, "banana": 10,
    "donut": 30, "little crown": 50, "hot pepper": 15, "pepper": 15,
    "ice cream": 10, "hand hearts": 10, "heart": 20, "galaxy": 1000,
    "lion": 500, "sports car": 700,
}

# نصوص فخمة بالعربية الفصحى — بدون أرقام حظ ولا ألوان ولا نسب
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
        ],
        "advices": [
            "ارفع وتيرة العناية بنفسك اليوم.",
            "اهدئ من إيقاع السهر وخذ قسطاً كافياً.",
            "قلل الضجيج الذهني قبل النوم.",
            "امشِ قليلاً واترك الهاتف بعيداً لدقائق.",
            "رتّب يومك حسب الأولوية لا حسب الطارئ.",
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
        "advices": [
            "خطط بهدوء ولا تستعجل الحصاد.",
            "وازن بين العقل والحدس في قراراتك القريبة.",
            "لا توقّع على شيء قبل مراجعة تفاصيله.",
            "افتح مساحة لحوار صريح ومحترم.",
            "استعد للخطوة القادمة بثقة دون اندفاع.",
        ],
    },
    "legend": {
        "category": "الكشف الملكي الشامل",
        "cores": [
            "خريطة أيامك القادمة تحمل تحولاً هيكلياً: تغيير في مستوى أو مكانة أو دائرة محيطة.",
            "ما زرعته بصمت في الفترة الأخيرة يبدأ بإعطاء ثماره علناً، فحافظ على هدوءك حين يلاحظك الآخرون.",
            "قوتك الحقيقية في ضبط إيقاعك لا في إثبات نفسك، والفترة القادمة تكشف معدنك.",
            "مفترق طرق مهم يلوح بالأفق، واختيارك القادم يعيد رسم ملامح السنوات المقبلة.",
            "طالعك اليوم من أقوى ما يمر عليك، والفرص تنجذب لهيبتك الهادئة ووضوح نيتك.",
            "مرحلة جديدة تبدأ من حيث ظننت أن الأمور توقفت، للأفضل وبشكل ثابت.",
        ],
        "advices": [
            "حافظ على اتزانك ولا تستعجل إعلان خطواتك.",
            "ثبّت رؤيتك الكبيرة وتجاهل المشتتات الصغيرة.",
            "استثمر حضورك الهادئ اليوم.",
            "افتح باباً لفرصة كبيرة دون تردد.",
            "خلي قرارك واضحاً وصامتاً حتى ينضج.",
        ],
    },
}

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

deck_pools = {tier: [] for tier in FORTUNE_BANK}
last_fortunes = {}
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


def detect_focus(text: str) -> str:
    t = (text or "").lower()
    for k, v in FOCUS_MAP.items():
        if k in t:
            return v
    return ""


def strip_emojis(text: str) -> str:
    return re.sub(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", "", text or "")


def clean_fortune(text: str) -> str:
    t = strip_emojis(text or "")
    t = re.sub(r"\s+", " ", t).strip().strip('"\'«»“”`')
    # شيل أي بقايا أرقام أو نسب أو رموز دخيلة
    t = re.sub(r"(🔢|🎨|⚡|💎|\b\d+%\b)", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    if len(t) > 260:
        t = t[:260].rsplit(" ", 1)[0]
    return t


def local_fortune(tier: str, user: str, handle: str, focus: str = ""):
    bank = FORTUNE_BANK.get(tier) or FORTUNE_BANK["blue"]
    prev = list(last_fortunes.get(user, []))

    core = draw_unique(tier, "core")
    for _ in range(5):
        if core not in prev:
            break
        core = draw_unique(tier, "core")

    advice = draw_unique(tier, "advice")
    extra = ""
    if focus:
        extra = f" وما يشغلك بخصوص {focus} يستحق نظرة أعمق وثقة أكبر."
    elif user_comments.get(user):
        last_c = user_comments[user][-1][:26]
        extra = f" وكلامك «{last_c}» يحمل إشارة واضحة."

    fortune = clean_fortune(f"{core} {advice}{extra}")
    last_fortunes.setdefault(user, deque(maxlen=3)).append(fortune)
    return bank["category"], fortune


def call_gen_service(messages):
    payload = json.dumps({
        "model": GEN_ENGINE,
        "messages": messages,
        "temperature": 0.85,
        "max_tokens": 180,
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
    category, fortune = local_fortune(tier, user, handle, focus)

    if GEN_API_KEY:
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
            "تركيز_مطلوب": focus or "",
            "نوع_البطاقة": category,
        }
        guide = (
            "أنت كاتب نصوص كشف طالع راقٍ وفخم لبث تيك توك. "
            "اكتب جملتين أو ثلاث بالعربية الفصحى الراقية الهادئة (بحد أقصى 220 حرف) "
            "خالية تماماً من العامية السوقية والكلام الطفولي. "
            "ممنوع منعاً باتاً ذكر أرقام حظ أو ألوان حظ أو نسب مئوية أو إيموجي. "
            "اجعل النص مخصصاً لصاحب الهدية بناءً على اسمه وهديته وترتيبه وتعليقاته. "
            "لا تشخيص طبي، ولا وعود مالية مؤكدة. اكتب النص فقط بدون عناوين."
        )
        try:
            async with GEN_SEM:
                raw = await asyncio.wait_for(
                    asyncio.to_thread(call_gen_service, [
                        {"role": "system", "content": guide},
                        {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
                    ]),
                    timeout=GEN_TIMEOUT + 0.8,
                )
            candidate = clean_fortune(raw)
            if candidate and len(candidate) >= 30:
                fortune = candidate
                last_fortunes.setdefault(user, deque(maxlen=3)).append(fortune)
        except Exception as e:
            print(f"[GEN] fallback fast: {e}", flush=True)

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
    if len(events_log) > 160:
        del events_log[:-160]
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
        category = FORTUNE_BANK[tier]["category"]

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

        entry = update_leaderboard(event.user.nickname, avatar, diamonds, count)
        rank = get_user_rank(event.user.nickname)
        focus = user_focus.get(event.user.nickname, "")
        category, fortune = local_fortune(tier, event.user.nickname, handle, focus)

        await push_event({
            "type": "gift",
            "user": event.user.nickname,
            "handle": handle,
            "avatar": avatar,
            "gift": name,
            "count": count,
            "diamonds": diamonds * count,
            "tier": tier,
            "category": category,
            "fortune": fortune,
        })
        await push_event({"type": "leaderboard", "top": get_top_leaderboard()})

        async def ai_upgrade():
            if not GEN_API_KEY:
                return
            new_cat, new_fort = await generate_fortune(
                tier, event.user.nickname, handle, name, count,
                diamonds * count, entry or {}, rank, follow_role, focus
            )
            if new_fort and new_fort != fortune:
                await push_event({
                    "type": "gift",
                    "user": event.user.nickname,
                    "handle": handle,
                    "avatar": avatar,
                    "gift": name,
                    "tier": tier,
                    "category": new_cat,
                    "fortune": new_fort,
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
        "gen_ready": bool(GEN_API_KEY), "clients": len(clients),
        "version": "v1001",
    }


@app.get("/api/config")
async def api_config():
    return {
        "username": ACTIVE_USERNAME or "", "state": live_state,
        "error": last_error, "gen_ready": bool(GEN_API_KEY),
        "version": "v1001",
    }


@app.get("/api/poll")
async def api_poll(since: int = 0):
    new_events = [e for e in events_log if e["id"] > since]
    return {
        "events": new_events, "last_id": event_counter,
        "top": get_top_leaderboard(), "username": ACTIVE_USERNAME or "",
        "state": live_state, "error": last_error, "gen_ready": bool(GEN_API_KEY),
        "version": "v1001",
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
    diamonds = {"blue": 1, "purple": 10, "gold": 30, "legend": 500}.get(tier, 1)
    entry = update_leaderboard(user, "", diamonds, 1)
    rank = get_user_rank(user)
    if focus:
        user_focus[user] = focus

    category, fortune = local_fortune(tier, user, handle, focus or user_focus.get(user, ""))

    await push_event({
        "type": "gift", "user": user, "handle": handle,
        "gift": f"بطاقة {tier}", "count": 1, "diamonds": diamonds,
        "tier": tier, "category": category, "fortune": fortune,
    })
    await push_event({"type": "leaderboard", "top": get_top_leaderboard()})

    if GEN_API_KEY:
        async def ai_up():
            nc, nf = await generate_fortune(tier, user, handle, f"بطاقة {tier}", 1, diamonds, entry or {}, rank, "", focus)
            if nf and nf != fortune:
                await push_event({
                    "type": "gift", "user": user, "handle": handle, "gift": f"بطاقة {tier}",
                    "tier": tier, "category": nc, "fortune": nf, "upgrade": True,
                })
        asyncio.create_task(ai_up())

    return {"tier": tier, "category": category, "fortune": fortune, "gen_ready": bool(GEN_API_KEY)}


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
