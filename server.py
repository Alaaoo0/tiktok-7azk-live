import asyncio
import json
import os
import random
import time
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

# ===== بنك الكشوفات القابل للتعديل (زيد ما شئت) =====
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
        ],
        "advices": [
            "لا تضيّع الفرصة وابدأ الآن",
            "ابتسم وتفاءل بالخير",
            "قلل التردد وثق بقرارك",
            "خلي قلبك صافي وروحك مرتاحة",
            "اهتم بتفاصيل صغيرة اليوم",
            "استغل طاقتك في شي مفيد",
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
        ],
        "advices": [
            "اشرب ماء ونام بكير",
            "امش 20 دقيقة وابتعد عن التوتر",
            "خذ نفس عميق وارتاح من الشاشة شوي",
            "كل شي خفيف وصحي اليوم",
            "حافظ على ضحكتك فهي دواء",
            "خلي يومك متوازن بين الشغل والراحة",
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
        ],
        "advices": [
            "لا تستعجل وثق بالوقت",
            "خطط منيح ونفذ بهدوء",
            "خليك صادق مع حالك ومع الناس",
            "استعد للخطوة الجاية بثقة",
            "لا تترك الفرصة تفوتك",
            "وازن بين عقلك وقلبك",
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
        ],
        "advices": [
            "استمر ولا توقف، النجاح قريب",
            "خليك واثق وقود الناس بطاقتك",
            "اغتنم اللحظة وابدأ بأكبر خطوة",
            "ضعف النية يجيب لك كل خير",
            "خلي طموحك فوق أي عقبة",
            "أنت قدها وقدود",
        ],
    },
}

LUCKY_COLORS = ["الذهبي", "الأخضر", "الأزرق", "الوردي", "البنفسجي", "الأبيض", "الأحمر", "الفيروزي"]

clients = set()
leaderboard = {}
events_log = []
event_counter = 0
live_task = None
live_client = None
live_state = "idle"
last_error = ""

# ذاكرة عدم التكرار
deck_pools = {tier: [] for tier in FORTUNE_BANK}
last_message_per_user = {}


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
    # نبني رزمة مخلوطة لكل مستوى إذا فضي
    if not pool:
        indices = list(range(len(FORTUNE_BANK[tier]["cores"])))
        random.shuffle(indices)
        deck_pools[tier] = [("core", i) for i in indices]
        # نضيف نصائح مخلوطة
        adv_indices = list(range(len(FORTUNE_BANK[tier]["advices"])))
        random.shuffle(adv_indices)
        deck_pools[tier] += [("advice", i) for i in adv_indices]

    # اختار عنصر من النوع المطلوب من الرزمة
    for pos, (kind, idx) in enumerate(pool):
        if kind == key:
            pool.pop(pos)
            return bank[idx]
    # إذا خلص النوع، اختار عشوائي
    return random.choice(bank)


def pick_fortune(tier: str, user: str = ""):
    bank = FORTUNE_BANK.get(tier) or FORTUNE_BANK["blue"]
    category = bank["category"]

    core = draw_unique(tier, "core")
    advice = draw_unique(tier, "advice")

    # منع نفس الرسالة لنفس المستخدم مرتين ورا بعض
    prev = last_message_per_user.get(user)
    for _ in range(4):
        if core != prev:
            break
        core = draw_unique(tier, "core")
    last_message_per_user[user] = core

    lucky_num = random.randint(1, 99)
    lucky_color = random.choice(LUCKY_COLORS)
    percent = random.randint(65, 99)

    fortune = f"{core}. {advice}. 🔢 {lucky_num} | 🎨 {lucky_color} | ⚡ {percent}%"
    return category, fortune


def update_leaderboard(user, avatar, diamonds, count=1):
    if not user:
        return
    entry = leaderboard.get(user)
    if not entry:
        entry = {"user": user, "avatar": avatar or "", "diamonds": 0, "gifts": 0}
        leaderboard[user] = entry
    if avatar and not entry["avatar"]:
        entry["avatar"] = avatar
    entry["diamonds"] += max(0, diamonds) * max(1, count)
    entry["gifts"] += max(1, count)


def get_top_leaderboard(limit=5):
    return sorted(leaderboard.values(), key=lambda x: (x["diamonds"], x["gifts"]), reverse=True)[:limit]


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
        category, fortune = pick_fortune(tier, event.user.nickname)

        avatar = ""
        try:
            if event.user.avatar_thumb and event.user.avatar_thumb.url_list:
                avatar = event.user.avatar_thumb.url_list[0]
        except Exception:
            pass
        count = event.repeat_count or 1

        print(f"[GIFT] {event.user.nickname} -> {name} x{count} => {tier}", flush=True)

        update_leaderboard(event.user.nickname, avatar, diamonds, count)

        await push_event({
            "type": "gift",
            "user": event.user.nickname,
            "avatar": avatar,
            "gift": name,
            "count": count,
            "diamonds": diamonds * count,
            "tier": tier,
            "category": category,
            "fortune": fortune,
        })
        await push_event({"type": "leaderboard", "top": get_top_leaderboard()})

    @c.on(CommentEvent)
    async def on_comment(event: CommentEvent):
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
        "clients": len(clients),
    }


@app.get("/api/config")
async def api_config():
    return {
        "username": ACTIVE_USERNAME or "",
        "state": live_state,
        "error": last_error,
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
        }, ensure_ascii=False))
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        clients.discard(ws)
    except Exception:
        clients.discard(ws)


@app.get("/test/card/{tier}")
async def test_card(tier: str, user: str = "ضيف_اللايف"):
    tier = tier if tier in FORTUNE_BANK else "blue"
    category, fortune = pick_fortune(tier, user)
    diamonds = {"blue": 1, "purple": 10, "gold": 30, "legend": 500}.get(tier, 1)
    update_leaderboard(user, "", diamonds, 1)
    await push_event({
        "type": "gift",
        "user": user,
        "gift": f"بطاقة {tier}",
        "count": 1,
        "diamonds": diamonds,
        "tier": tier,
        "category": category,
        "fortune": fortune,
    })
    await push_event({"type": "leaderboard", "top": get_top_leaderboard()})
    return {"tier": tier, "category": category, "fortune": fortune}


@app.get("/test/reset")
async def test_reset():
    leaderboard.clear()
    deck_pools.update({t: [] for t in FORTUNE_BANK})
    last_message_per_user.clear()
    await push_event({"type": "leaderboard", "top": []})
    return {"reset": True}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", "8000")))
