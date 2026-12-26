import os
import asyncio
from collections import deque
from flask import Flask
from threading import Thread

from pyrogram import Client, filters
from pyrogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton
from pyrogram.errors import FloodWait
from pytgcalls import PyTgCalls, idle
from pytgcalls.types import MediaStream, AudioQuality

# ==========================================
# 1. CONFIG & CREDENTIALS
# ==========================================
API_ID = int(os.environ.get("API_ID", "21169718"))
API_HASH = os.environ.get("API_HASH", "ecd5f5f839b83c4262d2a9b4bbbca095")
OWNER_ID = int(os.environ.get("OWNER_ID", "8798123736"))
BOT_TOKEN = os.environ.get("BOT_TOKEN", "9185103981:AAEs_KduPHxFHYC4re19qwdUGrubb0B4xgQ")

# VC Assistant Account session string (required to join Voice Chat & play audio)
SESSION_STRING = os.environ.get("SESSION_STRING", "")

# Optional: Telegram Song Channel ID (e.g. -1001234567890)
SONG_CHANNEL_ID = int(os.environ.get("SONG_CHANNEL_ID", "0"))

DOWNLOAD_DIR = "downloads"
os.makedirs(DOWNLOAD_DIR, exist_ok=True)

# ==========================================
# 2. WEB KEEP-ALIVE (FOR RENDER)
# ==========================================
web_app = Flask(__name__)

@web_app.route("/")
def home():
    return "SHADOW X MUSIC (@ShweShweMusic_bot) - Direct Telegram VC Audio Active", 200

def run_web():
    port = int(os.environ.get("PORT", 8080))
    web_app.run(host="0.0.0.0", port=port)

# ==========================================
# 3. CLIENTS SETUP
# ==========================================
bot = Client(
    "shadow_x_music_bot",
    api_id=API_ID,
    api_hash=API_HASH,
    bot_token=BOT_TOKEN,
    workdir=DOWNLOAD_DIR,
)

userbot = Client(
    "shadow_x_vc_assistant",
    api_id=API_ID,
    api_hash=API_HASH,
    session_string=SESSION_STRING,
    workdir=DOWNLOAD_DIR,
)

call_py = PyTgCalls(userbot)

# {chat_id: {"queue": deque([...]), "current": dict | None}}
queues = {}
# {song_key: {"title": str, "file_path": str, "chat_id": int, "msg_id": int}}
saved_songs = {}

def get_chat_state(chat_id: int):
    if chat_id not in queues:
        queues[chat_id] = {"queue": deque(), "current": None}
    return queues[chat_id]

def clean_file(path: str):
    try:
        if path and os.path.exists(path):
            os.remove(path)
    except Exception:
        pass

# ==========================================
# 4. VC PLAYBACK & QUEUE ENGINE
# ==========================================
async def start_stream(chat_id: int, track: dict, status_msg: Message | None = None):
    state = get_chat_state(chat_id)
    state["current"] = track

    file_path = track["file_path"]
    title = track["title"]
    requested_by = track.get("by", "Member")

    stream = MediaStream(
        file_path,
        audio_parameters=AudioQuality.HIGH,
    )

    try:
        await call_py.play(chat_id, stream)
    except Exception:
        await call_py.join_group_call(chat_id, stream)

    buttons = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("⏭ Skip", callback_data=f"skip|{chat_id}"),
            InlineKeyboardButton("⏹ Stop", callback_data=f"stop|{chat_id}"),
        ]
    ])

    text = (
        f"**SHADOW X MUSIC — Now Playing**\n\n"
        f"**Title:** `{title}`\n"
        f"**Source:** `{track.get('source', 'Telegram Audio')}`\n"
        f"**Requested by:** {requested_by}"
    )

    if status_msg:
        try:
            await status_msg.edit_text(text, reply_markup=buttons)
        except Exception:
            await bot.send_message(chat_id, text, reply_markup=buttons)
    else:
        await bot.send_message(chat_id, text, reply_markup=buttons)

async def play_next(chat_id: int):
    state = get_chat_state(chat_id)
    prev = state.get("current")
    if prev and prev.get("auto_delete") and prev.get("file_path"):
        clean_file(prev["file_path"])

    if state["queue"]:
        next_track = state["queue"].popleft()
        await start_stream(chat_id, next_track)
    else:
        state["current"] = None
        try:
            await call_py.leave_call(chat_id)
        except Exception:
            pass

@call_py.on_update()
async def on_call_update(_, update):
    update_name = type(update).__name__
    if "StreamEnded" in update_name or "CallEnded" in update_name:
        chat_id = getattr(update, "chat_id", None)
        if chat_id:
            await play_next(chat_id)

# ==========================================
# 5. RESOLVE AUDIO FROM REPLY / CHANNEL / LINK
# ==========================================
async def extract_audio_from_message(msg: Message, label: str = "Telegram Audio"):
    if not msg:
        return None
    media = msg.audio or msg.voice or msg.document
    if not media:
        return None

    file_name = getattr(media, "file_name", None) or f"track_{msg.id}.mp3"
    title = getattr(media, "title", None) or os.path.splitext(file_name)[0]
    performer = getattr(media, "performer", None)
    if performer:
        title = f"{performer} - {title}"

    target_path = os.path.join(DOWNLOAD_DIR, f"{msg.chat.id}_{msg.id}_{file_name}")
    downloaded = await userbot.download_media(msg, file_name=target_path)
    if not downloaded or not os.path.exists(downloaded):
        return None

    return {
        "title": title,
        "file_path": downloaded,
        "source": label,
        "auto_delete": True,
    }

def parse_tg_message_link(text: str):
    text = text.strip()
    if "t.me/" not in text:
        return None, None
    parts = text.split("t.me/", 1)[1].split("?")[0].strip("/").split("/")
    if len(parts) >= 3 and parts[0] == "c":
        try:
            chat_id = int(f"-100{parts[1]}")
            msg_id = int(parts[2])
            return chat_id, msg_id
        except ValueError:
            return None, None
    elif len(parts) >= 2:
        username = parts[0]
        try:
            msg_id = int(parts[1])
            return username, msg_id
        except ValueError:
            return None, None
    return None, None

# ==========================================
# 6. BOT COMMANDS
# ==========================================
@bot.on_message(filters.command("start"))
async def start_cmd(_, message: Message):
    await message.reply_text(
        "**SHADOW X MUSIC (@ShweShweMusic_bot)**\n"
        "YouTube IP မလိုဘဲ Telegram Audio / Channel မှ သီချင်းများကို VC ထဲ တိုက်ရိုက်ဖွင့်ပေးပါသည်။\n\n"
        "**အသုံးပြုနည်း:**\n"
        "• MP3 / Audio ဖိုင်ကို Reply လုပ်ပြီး `/play` ဟု ရိုက်ပါ\n"
        "• `/play <Telegram Message Link>` (Channel/Group ထဲက audio post link)\n"
        "• `/play <Saved Song Name>` (သိမ်းထားသော သီချင်းအမည်)\n"
        "• `/save <Song Name>` — MP3 ကို Reply လုပ်ပြီး သီချင်းအမည်ဖြင့် သိမ်းရန်\n"
        "• `/skip`, `/stop`, `/queue` — VC ထိန်းချုပ်ရန်"
    )

@bot.on_message(filters.command("save") & filters.reply)
async def save_song_cmd(_, message: Message):
    if len(message.command) < 2:
        return await message.reply_text("သီချင်းအမည် ထည့်ပေးပါ။ ဥပမာ- `/save ထားခဲ့`")

    song_title = " ".join(message.command[1:]).strip()
    song_key = song_title.lower()
    replied = message.reply_to_message
    media = replied.audio or replied.voice or replied.document
    if not media:
        return await message.reply_text("MP3 / Audio ဖိုင်ကို Reply လုပ်ပြီး `/save <နာမည်>` ခေါ်ပါ။")

    status = await message.reply_text("သီချင်း သိမ်းဆည်းနေပါသည်...")
    try:
        if SONG_CHANNEL_ID:
            copied = await replied.copy(SONG_CHANNEL_ID)
            saved_songs[song_key] = {
                "title": song_title,
                "chat_id": SONG_CHANNEL_ID,
                "msg_id": copied.id,
                "source": "Song Channel",
            }
        else:
            track = await extract_audio_from_message(replied, label="Saved Local Audio")
            if not track:
                return await status.edit_text("Audio ဖိုင်ကို ဖတ်မရပါ။")
            track["auto_delete"] = False
            track["title"] = song_title
            saved_songs[song_key] = track

        await status.edit_text(f"သိမ်းပြီးပါပြီ — `{song_title}`")
    except Exception as e:
        await status.edit_text(f"သိမ်းရာတွင် အမှားဖြစ်သွားသည်: `{e}`")

@bot.on_message(filters.command("play") & filters.group)
async def play_cmd(_, message: Message):
    chat_id = message.chat.id
    state = get_chat_state(chat_id)
    status = await message.reply_text("Audio ပြင်ဆင်နေပါသည်...")

    track = None
    requester = message.from_user.mention if message.from_user else "Member"

    try:
        if message.reply_to_message:
            track = await extract_audio_from_message(message.reply_to_message, label="Reply Audio")
            if not track:
                return await status.edit_text("Reply လုပ်ထားသော Message တွင် Audio/MP3 ဖိုင် မရှိပါ။")

        elif len(message.command) >= 2:
            query = " ".join(message.command[1:]).strip()
            tg_chat, tg_msg_id = parse_tg_message_link(query)

            if tg_chat is not None and tg_msg_id is not None:
                fetched = await userbot.get_messages(tg_chat, tg_msg_id)
                track = await extract_audio_from_message(fetched, label="Telegram Link")
                if not track:
                    return await status.edit_text("ထို Link တွင် Audio/MP3 ဖိုင် မတွေ့ပါ။")
            else:
                key = query.lower()
                if key in saved_songs:
                    item = saved_songs[key]
                    if "file_path" in item and os.path.exists(item["file_path"]):
                        track = dict(item)
                        track["auto_delete"] = False
                    elif "chat_id" in item and "msg_id" in item:
                        fetched = await userbot.get_messages(item["chat_id"], item["msg_id"])
                        track = await extract_audio_from_message(fetched, label="Song Channel")
                        if track:
                            track["title"] = item["title"]

                if not track:
                    return await status.edit_text(
                        "YouTube link မလိုပါ။ MP3 ကို Reply လုပ်ပြီး `/play` ခေါ်ပါ၊ Telegram audio link ထည့်ပါ၊ သို့မဟုတ် `/save <နာမည်>` ဖြင့် သိမ်းထားသော သီချင်းအမည် ရိုက်ပါ။"
                    )
        else:
            return await status.edit_text("MP3 ဖိုင်ကို Reply လုပ်ပြီး `/play` ခေါ်ပါ သို့မဟုတ် သီချင်းအမည်/Link ထည့်ပါ။")

        track["by"] = requester

        if state["current"] is None:
            await start_stream(chat_id, track, status_msg=status)
        else:
            state["queue"].append(track)
            pos = len(state["queue"])
            await status.edit_text(
                f"**Queue ထဲ ထည့်ပြီးပါပြီ (#{pos})**\n"
                f"**Title:** `{track['title']}`\n"
                f"**Requested by:** {requester}"
            )

    except FloodWait as e:
        await asyncio.sleep(e.value)
        await status.edit_text("Rate limit ခဏဖြစ်သွားပါသည်၊ ထပ်ကြိုးစားကြည့်ပါ။")
    except Exception as e:
        await status.edit_text(f"ဖွင့်ရာတွင် အမှားဖြစ်သွားသည်: `{e}`")

@bot.on_message(filters.command("queue") & filters.group)
async def queue_cmd(_, message: Message):
    state = get_chat_state(message.chat.id)
    cur = state.get("current")
    q = list(state.get("queue", []))

    if not cur and not q:
        return await message.reply_text("လက်ရှိ Queue ထဲတွင် သီချင်းမရှိပါ။")

    lines = ["**SHADOW X MUSIC — Queue**\n"]
    if cur:
        lines.append(f"▶ **Now:** `{cur['title']}`")
    for idx, item in enumerate(q, start=1):
        lines.append(f"{idx}. `{item['title']}`")

    await message.reply_text("\n".join(lines))

@bot.on_message(filters.command("skip") & filters.group)
async def skip_cmd(_, message: Message):
    state = get_chat_state(message.chat.id)
    if not state.get("current") and not state.get("queue"):
        return await message.reply_text("Skip လုပ်ရန် သီချင်းမရှိပါ။")
    await message.reply_text("⏭ နောက်သီချင်းသို့ ကျော်နေပါသည်...")
    await play_next(message.chat.id)

@bot.on_message(filters.command("stop") & filters.group)
async def stop_cmd(_, message: Message):
    chat_id = message.chat.id
    state = get_chat_state(chat_id)
    cur = state.get("current")
    if cur and cur.get("auto_delete") and cur.get("file_path"):
        clean_file(cur["file_path"])
    for item in state["queue"]:
        if item.get("auto_delete") and item.get("file_path"):
            clean_file(item["file_path"])
    state["queue"].clear()
    state["current"] = None
    try:
        await call_py.leave_call(chat_id)
    except Exception:
        pass
    await message.reply_text("⏹ VC မှ ထွက်ပြီး Queue ရှင်းလင်းပြီးပါပြီ။")

@bot.on_callback_query(filters.regex(r"^(skip|stop)\|(-?\d+)$"))
async def callback_controls(_, cq):
    action, chat_id_str = cq.data.split("|")
    chat_id = int(chat_id_str)
    if action == "skip":
        await cq.answer("Skipping...")
        await play_next(chat_id)
    elif action == "stop":
        await cq.answer("Stopping...")
        state = get_chat_state(chat_id)
        cur = state.get("current")
        if cur and cur.get("auto_delete") and cur.get("file_path"):
            clean_file(cur["file_path"])
        for item in state["queue"]:
            if item.get("auto_delete") and item.get("file_path"):
                clean_file(item["file_path"])
        state["queue"].clear()
        state["current"] = None
        try:
            await call_py.leave_call(chat_id)
        except Exception:
            pass
        try:
            await cq.message.edit_text("⏹ Stopped by user.")
        except Exception:
            pass

# ==========================================
# 7. STARTUP
# ==========================================
async def main():
    Thread(target=run_web, daemon=True).start()
    await bot.start()
    await userbot.start()
    await call_py.start()
    print("SHADOW X MUSIC (@ShweShweMusic_bot) started without YouTube!")
    await idle()
    await bot.stop()
    await userbot.stop()

if __name__ == "__main__":
    asyncio.run(main())
