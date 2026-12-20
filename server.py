import os
import time
import threading
import asyncio
from pathlib import Path
from collections import deque

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

BASE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = BASE_DIR / "assets"
ASSETS_DIR.mkdir(parents=True, exist_ok=True)

DEFAULT_USERNAME = os.getenv("TIKTOK_USERNAME", "nova_scrolls").replace("@", "").strip()
ACTIVE_USERNAME = DEFAULT_USERNAME
API_KEY = (os.getenv("SIGN_API_KEY") or os.getenv("EULER_API_KEY") or "").strip()

if API_KEY:
    os.environ.setdefault("SIGN_API_KEY", API_KEY)
    os.environ.setdefault("EULER_API_KEY", API_KEY)

state_lock = threading.Lock()
events_queue = []              # توافق قديم مع overlay
event_log = deque(maxlen=300)  # ✅ سجل للأحداث لكل العملاء (بنظام تسلسل)
event_seq = 0
leaderboard = {}
connected = False
current_username = ACTIVE_USERNAME
client = None
client_loop = None
client_generation = 0

gift_streaks = {}
STREAK_GAP_SEC = 8.0
FINAL_DEDUPE_SEC = 1.5
FLUSH_DELAY_SEC = 2.5

app = FastAPI(title="TikTok Cat Live")
app.mount("/assets", StaticFiles(directory=str(ASSETS_DIR)), name="assets")


# ---------- Gift -> Action ----------
def decide_action(gift_name: str, single_diamonds: int = 1, total_diamonds: int = 1) -> str:
    """
    ربط الهدايا بالفيديوهات:
      1💎     → eat.mp4        (أكل سمكة)
      5💎     → meat.mp4       (أكل لحمة)
      10💎    → mortadella.mp4 (أكل مرتديلا)
      100💎   → wipe.mp4       (مسح الدموع)
      200💎   → clean.mp4      (تنظيف الإيدي)
      500💎   → jump.mp4       (تنط فرحانة)
      1000💎+ → sleep.mp4      (نامت)
      غير ذلك → cry.mp4        (القطة عم تبكي - الافتراضي)
    """
    d = max(1, single_diamonds)

    if d >= 1000:
        return "sleep"
    if d >= 500:
        return "jump"
    if d >= 200:
        return "clean"
    if d >= 100:
        return "wipe"
    if d >= 10:
        return "mortadella"
    if d >= 5:
        return "meat"
    if d >= 1:
        return "eat"
    return "cry"


def push_event(data: dict):
    global event_seq
    with state_lock:
        event_seq += 1
        data["id"] = str(event_seq)
        data["seq"] = event_seq
        events_queue.append(data)
        if len(events_queue) > 100:
            del events_queue[:-100]
        event_log.append(data)


def update_leaderboard(user_name: str, avatar: str, diamonds: int):
    with state_lock:
        entry = leaderboard.get(user_name, {"user": user_name, "avatar": avatar, "diamonds": 0})
        entry["diamonds"] += max(1, diamonds)
        if avatar:
            entry["avatar"] = avatar
        leaderboard[user_name] = entry


def award_gift(user_key: str, nickname: str, avatar: str, gift_id, gift_name: str,
               single_diamonds: int, repeat_count: int):
    total_diamonds = max(1, single_diamonds * max(1, repeat_count))
    action = decide_action(gift_name, single_diamonds, total_diamonds)

    update_leaderboard(nickname or user_key, avatar, total_diamonds)
    push_event({
        "type": "gift",
        "action": action,
        "gift": gift_name,
        "user": nickname or user_key,
        "uniqueId": user_key,
        "diamonds": total_diamonds,
        "repeatCount": repeat_count
    })
    print(f"🎁 {nickname or user_key} أرسل {gift_name} x{repeat_count} ({total_diamonds} 💎) → {action}")


def handle_gift_with_streak(user_key: str, nickname: str, avatar: str, gift_id,
                            gift_name: str, single_diamonds: int,
                            repeat_count: int, repeat_end: bool):
    now = time.time()
    key = (user_key, str(gift_id), gift_name.lower())
    to_award = 0

    with state_lock:
        st = gift_streaks.get(key)
        if st is None or (now - st["last_time"]) > STREAK_GAP_SEC:
            st = {
                "max_seen": 0,
                "awarded": 0,
                "last_time": now,
                "last_end_time": 0.0,
                "last_end_count": 0,
                "flush_handle": None,
                "ended": False,
            }
            gift_streaks[key] = st

        st["last_time"] = now
        if repeat_count > st["max_seen"]:
            st["max_seen"] = repeat_count

        if repeat_end:
            # ✅ تجاهل حزمة نهائية مكررة خلال مهلة قصيرة
            if (now - st["last_end_time"]) < FINAL_DEDUPE_SEC and repeat_count <= st["last_end_count"]:
                st["ended"] = True
                return

            # ✅ جلسة جديدة: العدد رجع أصغر/يساوي المحتسب بعد ما انتهى وقت الدمج
            if st["last_end_time"] > 0 and (now - st["last_end_time"]) >= FINAL_DEDUPE_SEC and repeat_count <= st["awarded"]:
                st["awarded"] = 0
                st["max_seen"] = repeat_count

            delta_count = max(0, repeat_count - st["awarded"])
            st["ended"] = True
            st["last_end_time"] = now
            st["last_end_count"] = repeat_count

            fh = st.get("flush_handle")
            if fh is not None:
                try:
                    fh.cancel()
                except Exception:
                    pass
                st["flush_handle"] = None

            if delta_count <= 0:
                return
            st["awarded"] += delta_count
            to_award = delta_count
        else:
            st["ended"] = False
            fh = st.get("flush_handle")
            if fh is not None:
                try:
                    fh.cancel()
                except Exception:
                    pass
                st["flush_handle"] = None

            def _flush():
                with state_lock:
                    cur = gift_streaks.get(key)
                    if not cur or cur.get("ended"):
                        return
                    delta = max(0, cur["max_seen"] - cur["awarded"])
                    if delta <= 0:
                        return
                    cur["awarded"] += delta
                    cur["ended"] = True
                    cur["last_end_time"] = time.time()
                    cur["last_end_count"] = cur["max_seen"]
                    cur["flush_handle"] = None
                award_gift(user_key, nickname, avatar, gift_id, gift_name, single_diamonds, delta)

            t = threading.Timer(FLUSH_DELAY_SEC, _flush)
            t.daemon = True
            t.start()
            st["flush_handle"] = t
            return

    award_gift(user_key, nickname, avatar, gift_id, gift_name, single_diamonds, to_award)


# ---------- TikTok Connection ----------
def _create_tiktok_client(username: str):
    from TikTokLive import TikTokLiveClient
    attempts = []
    if API_KEY:
        attempts.append({"unique_id": username, "api_key": API_KEY})
        attempts.append({"unique_id": username, "sign_api_key": API_KEY})
        attempts.append({"unique_id": username, "web_client_params": {"api_key": API_KEY}})
    attempts.append({"unique_id": username})

    last_err = None
    for kwargs in attempts:
        try:
            return TikTokLiveClient(**kwargs)
        except Exception as e:
            last_err = e
            continue
    raise last_err if last_err else Exception("فشل إنشاء عميل TikTokLive")


def start_tiktok_client(username: str, generation: int = None):
    global client, connected, current_username, client_loop, client_generation
    if generation is None:
        with state_lock:
            client_generation += 1
            generation = client_generation

    try:
        from TikTokLive.events import ConnectEvent, DisconnectEvent, GiftEvent, CommentEvent
    except Exception as e:
        print("TikTokLive import error:", e)
        connected = False
        return

    with state_lock:
        if generation != client_generation:
            return
        current_username = username
        connected = False

    try:
        c = _create_tiktok_client(username)
    except Exception as e:
        print("Client init error:", e)
        connected = False
        return

    with state_lock:
        if generation != client_generation:
            return
        client = c

    connect_event = asyncio.Event()
    disconnect_event = asyncio.Event()

    @c.on(ConnectEvent)
    async def on_connect(event):
        global connected
        connected = True
        connect_event.set()
        print(f"✅ Connected to @{username}")
        push_event({"type": "status", "connected": True, "username": username})

    @c.on(DisconnectEvent)
    async def on_disconnect(event):
        global connected
        connected = False
        disconnect_event.set()
        print("⚠️ Disconnected")
        push_event({"type": "status", "connected": False, "username": username})

    @c.on(GiftEvent)
    async def on_gift(event):
        try:
            user = event.user
            unique_id = getattr(user, "unique_id", None) or getattr(user, "nickname", "user")
            nickname = getattr(user, "nickname", unique_id)
            avatar_obj = getattr(user, "avatar_thumb", "")
            avatar = getattr(avatar_obj, "url", avatar_obj) if avatar_obj else ""
            if isinstance(avatar, list):
                avatar = avatar[0] if avatar else ""

            gift = event.gift
            gift_id = getattr(gift, "id", None) or getattr(event, "gift_id", 0)
            gift_name = getattr(gift, "name", "Gift")
            single_diamonds = max(1, getattr(gift, "diamond_count", 1) or 1)
            repeat_count = max(1, getattr(event, "repeat_count", 1) or 1)

            repeat_end_raw = getattr(event, "repeat_end", None)
            repeat_end = True if repeat_end_raw is None else bool(repeat_end_raw)

            handle_gift_with_streak(
                unique_id, nickname, avatar,
                gift_id, gift_name,
                single_diamonds, repeat_count, repeat_end
            )
        except Exception as e:
            print("Gift handler error:", e)

    @c.on(CommentEvent)
    async def on_comment(event):
        pass

    async def _run():
        global connected
        while True:
            with state_lock:
                if generation != client_generation:
                    return
            connect_event.clear()
            disconnect_event.clear()
            connected = False
            try:
                connect_task = asyncio.create_task(c.connect())
                wait_connect = asyncio.create_task(connect_event.wait())
                done, pending = await asyncio.wait(
                    {connect_task, wait_connect},
                    timeout=25,
                    return_when=asyncio.FIRST_COMPLETED
                )
                for p in pending:
                    if p is wait_connect:
                        p.cancel()

                is_connected = connect_event.is_set()
                if not is_connected and connect_task.done():
                    try:
                        exc = connect_task.exception()
                        if exc:
                            raise exc
                        is_connected = True
                    except Exception as e:
                        raise e

                if not is_connected:
                    if not connect_task.done():
                        connect_task.cancel()
                    raise Exception("Timeout waiting for ConnectEvent")

                is_blocking = not connect_task.done()

                connected = True
                push_event({"type": "status", "connected": True, "username": username})
                print(f"✅ Connected to @{username} ({'blocking' if is_blocking else 'non-blocking'})")

                while True:
                    with state_lock:
                        if generation != client_generation:
                            if not connect_task.done():
                                connect_task.cancel()
                            return
                    if disconnect_event.is_set():
                        break
                    if is_blocking and connect_task.done():
                        try:
                            exc = connect_task.exception()
                            if exc:
                                print("TikTok connection ended with error:", exc)
                        except Exception:
                            pass
                        break
                    await asyncio.sleep(1)

            except Exception as e:
                print("TikTok connect error:", e)
            finally:
                connected = False
                push_event({"type": "status", "connected": False, "username": username})

            await asyncio.sleep(15)

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    with state_lock:
        client_loop = loop
    try:
        loop.run_until_complete(_run())
    except Exception as e:
        connected = False
        print("TikTok loop error:", e)
    finally:
        try:
            loop.close()
        except Exception:
            pass


def restart_tiktok(username: str):
    global client_generation, connected, client
    with state_lock:
        client_generation += 1
        gen = client_generation
        connected = False
        old_client = client
        old_loop = client_loop
    try:
        if old_client is not None and old_loop is not None and hasattr(old_client, "disconnect"):
            asyncio.run_coroutine_threadsafe(old_client.disconnect(), old_loop)
    except Exception:
        pass
    t = threading.Thread(target=start_tiktok_client, args=(username, gen), daemon=True)
    t.start()


# ---------- Routes ----------
@app.get("/")
async def index():
    return FileResponse(BASE_DIR / "index.html")


@app.get("/overlay")
async def overlay():
    p = BASE_DIR / "overlay.html"
    if p.exists():
        return FileResponse(p)
    return FileResponse(BASE_DIR / "index.html")


@app.get("/api/assets")
async def api_assets():
    files = [
        f.name for f in ASSETS_DIR.iterdir()
        if f.is_file() and f.suffix.lower() in {
            ".gif", ".png", ".webp", ".jpg", ".jpeg", ".svg",
            ".mp4", ".webm", ".mov"
        }
    ]
    return {"assets": files}


@app.get("/api/poll")
async def api_poll(since: str = None):
    with state_lock:
        if since is None:
            # توافق قديم: نسحب ونمسح (overlay القديم فقط)
            events = list(events_queue)
            events_queue.clear()
        else:
            try:
                s = int(since)
            except Exception:
                s = 0
            events = [e for e in event_log if e.get("seq", 0) > s]
        latest = event_seq
        top = sorted(leaderboard.values(), key=lambda x: x["diamonds"], reverse=True)[:5]
        status = {
            "connected": connected,
            "username": current_username,
            "leaderboard": top
        }
    return {"events": events, "latestSeq": latest, "status": status}


@app.get("/api/config")
async def api_config_get():
    return {"username": ACTIVE_USERNAME, "connected": connected}


@app.post("/api/config")
async def api_config_post(request: Request):
    global ACTIVE_USERNAME
    try:
        data = await request.json()
    except Exception:
        data = {}
    new_user = (data.get("username") or "").replace("@", "").strip()
    if not new_user:
        return JSONResponse({"ok": False, "error": "اكتب اسم المستخدم"}, status_code=400)
    ACTIVE_USERNAME = new_user
    restart_tiktok(ACTIVE_USERNAME)
    return {"ok": True, "username": ACTIVE_USERNAME}


@app.post("/api/set-user")
async def api_set_user(request: Request):
    return await api_config_post(request)


@app.get("/api/test-gift")
async def api_test_gift(gift: str = "Galaxy", diamonds: int = 1000, user: str = "مشاهد تجريبي", repeat: int = 1):
    single = max(1, diamonds)
    total = max(1, single * max(1, repeat))
    action = decide_action(gift, single, total)
    update_leaderboard(user, "", total)
    push_event({
        "type": "gift",
        "action": action,
        "gift": gift,
        "user": user,
        "diamonds": total,
        "repeatCount": repeat
    })
    return {"ok": True, "gift": gift, "diamonds": total, "action": action}


@app.get("/api/health")
async def api_health():
    return "ok"


@app.on_event("startup")
async def _startup():
    global client_generation
    with state_lock:
        gen = client_generation + 1
        client_generation = gen
    threading.Thread(target=start_tiktok_client, args=(ACTIVE_USERNAME, gen), daemon=True).start()


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run(app, host="0.0.0.0", port=port, log_level="info")
