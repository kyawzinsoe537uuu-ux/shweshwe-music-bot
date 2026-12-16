import asyncio
import os
import re
from collections import defaultdict, deque
from typing import Dict, List, Optional, Set, Tuple

from aiohttp import web
from pyrogram import Client, enums, filters
from pyrogram.errors import SessionPasswordNeeded
from pyrogram.types import ChatPermissions, Message

# ==========================================
# CONFIGURATION
# ==========================================
API_ID = int(os.getenv("API_ID") or "21169718")
API_HASH = os.getenv("API_HASH") or "ecd5f5f839b83c4262d2a9b4bbbca095"
BOT_TOKEN = os.getenv("BOT_TOKEN") or "9185103981:AAHmPmTICn_Be9SJcJ8sfXsAvdZ_6A4lRtM"
OWNER_ID = int(os.getenv("OWNER_ID") or "8798123736")
PORT = int(os.getenv("PORT") or "10000")

# Assistant account String Session (Render Environment Variables မှာ SESSION_STRING ထည့်ပါ)
SESSION_STRING = os.getenv("SESSION_STRING") or ""

try:
    import yt_dlp  # type: ignore
except ImportError:
    yt_dlp = None

try:
    from pytgcalls import PyTgCalls, filters as fl  # type: ignore
    from pytgcalls.types import MediaStream, AudioQuality, VideoQuality, Update as TgUpdate  # type: ignore
except ImportError:
    PyTgCalls = None
    fl = None
    MediaStream = None
    AudioQuality = None
    VideoQuality = None
    TgUpdate = None


# ==========================================
# BOT, ASSISTANT USER & STATE
# ==========================================
bot = Client(
    name="all_in_one_vc_bot",
    api_id=API_ID,
    api_hash=API_HASH,
    bot_token=BOT_TOKEN,
    in_memory=True,
)

user = Client(
    name="vc_assistant_user",
    api_id=API_ID,
    api_hash=API_HASH,
    session_string=SESSION_STRING.strip() if SESSION_STRING.strip() else None,
    in_memory=True,
)

call_py: Optional[object] = None
assistant_ready: bool = False

KNOWN_CHATS: Set[int] = set()
GUARD_GROUPS: Set[int] = set()
QUEUES: Dict[int, deque] = defaultdict(deque)
CURRENT_PLAYING: Dict[int, dict] = {}


def is_owner(user_id: Optional[int]) -> bool:
    return user_id == OWNER_ID


def register_chat(chat: Optional[object]) -> None:
    if not chat or not getattr(chat, "id", None):
        return
    chat_id = chat.id
    KNOWN_CHATS.add(chat_id)
    chat_type = getattr(chat, "type", None)
    if chat_type in {enums.ChatType.GROUP, enums.ChatType.SUPERGROUP}:
        GUARD_GROUPS.add(chat_id)


def build_start_text(is_owner_user: bool) -> str:
    user_section = (
        "⚡ 𝗦𝗔𝗪𝗘 𝗦𝗔𝗪𝗘 𝗠𝗨𝗦𝗜𝗖 𝗕𝗢𝗧 ⚡\n"
        "✦ ━━━━━━━━━━━━━━━━━━ ✦\n"
        "🎶 High Quality VC Music & Video\n"
        "🛡️ Smart Group Guard & Anti-Link\n"
        "✦ ━━━━━━━━━━━━━━━━━━ ✦\n\n"
        "သီချင်း / ဗီဒီယို Commands:\n"
        "• /play သီချင်းနာမည် သို့မဟုတ် link — သီချင်းဖွင့်ရန်\n"
        "• /vplay ဗီဒီယိုနာမည် သို့မဟုတ် link — VC ထဲ ဗီဒီယိုဖွင့်ရန်\n"
        "• /skip — နောက်တစ်ပုဒ်ကျော်ရန်\n"
        "• /stop — ရပ်နားပြီး VC မှထွက်ရန်\n"
        "• /queue — Queue စာရင်းကြည့်ရန်\n\n"
        "Group Guard & မြန်မာစကားပြော:\n"
        "• Admin မဟုတ်သူ Link ချရင် Auto Mute (Ban မလုပ်ပါ)\n"
        "• Group အဝင်/အထွက် ကြိုဆို/နှုတ်ဆက်ခြင်း\n"
        "• မြန်မာလို စကားပြောရင် ပြန်ဖြေခြင်း"
    )

    owner_section = (
        "\n\nOwner / Admin Commands:\n"
        "• /broadcast စာသား (သို့မဟုတ် Reply) — Bot chats ထဲ ပို့ရန်\n"
        "• Reply လုပ်ပြီး /forward — Group တွေဆီ Forward ချရန်\n"
        "• /send စာသား — Group တွေဆီ စာချရန်\n"
        "• /myid — User ID / Chat ID ကြည့်ရန်"
    )

    return user_section + owner_section if is_owner_user else user_section


def build_streaming_card(title: str, is_video: bool, requester: str) -> str:
    kind_label = "Video (VC)" if is_video else "Music (VC)"
    return (
        "🎵 **Started Streaming** 🎶\n"
        "────────────────────\n"
        f"📌 **Title:** {title}\n"
        f"🎧 **Type:** {kind_label}\n"
        f"🙋 **Requested By:** {requester}\n"
        "────────────────────"
    )


def extract_media_info(query: str, is_video: bool) -> dict:
    title = query.strip()
    stream_url = query.strip()

    if yt_dlp is not None:
        ydl_opts = {
            "format": "bestvideo+bestaudio/best" if is_video else "bestaudio/best",
            "noplaylist": True,
            "quiet": True,
            "no_warnings": True,
            "default_search": "ytsearch1",
            "socket_timeout": 15,
        }
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                target = query if query.startswith(("http://", "https://")) else f"ytsearch1:{query}"
                info = ydl.extract_info(target, download=False)
                if isinstance(info, dict) and "entries" in info and info["entries"]:
                    info = info["entries"][0]
                if isinstance(info, dict):
                    title = info.get("title") or title
                    stream_url = info.get("url") or stream_url
        except Exception:
            pass

    return {
        "title": title,
        "url": stream_url,
        "is_video": is_video,
        "query": query,
    }


async def ensure_assistant_in_chat(chat_id: int) -> Tuple[bool, str]:
    if not assistant_ready:
        return False, "Assistant SESSION_STRING မထည့်ရသေးပါ (Render Env မှာ SESSION_STRING ထည့်ပါ)။"
    try:
        u_me = await user.get_me()
        try:
            await user.get_chat_member(chat_id, u_me.id)
            return True, ""
        except Exception:
            try:
                link = await bot.export_chat_invite_link(chat_id)
                await user.join_chat(link)
                return True, ""
            except Exception as join_err:
                return False, f"Assistant account ကို Group ထဲ ထည့်ပြီး Admin ပေးပါ ({join_err})"
    except Exception as exc:
        return False, str(exc)


async def start_stream_in_chat(chat_id: int, item: dict) -> Tuple[bool, str]:
    CURRENT_PLAYING[chat_id] = item
    if call_py is None or MediaStream is None:
        return False, "py-tgcalls install မလုပ်ရသေးပါ။"

    ok_member, member_err = await ensure_assistant_in_chat(chat_id)
    if not ok_member:
        return False, member_err

    try:
        if item["is_video"]:
            media = MediaStream(
                item["url"],
                audio_parameters=AudioQuality.HIGH,
                video_parameters=VideoQuality.HD_720p,
            )
        else:
            media = MediaStream(
                item["url"],
                audio_parameters=AudioQuality.HIGH,
                video_flags=MediaStream.Flags.IGNORE,
            )
        await call_py.play(chat_id, media)
        return True, ""
    except Exception as exc:
        print(f"[VC PLAY ERROR] chat_id={chat_id}: {exc}")
        return False, str(exc)


async def play_next_in_queue(client: Client, chat_id: int) -> None:
    if QUEUES[chat_id]:
        next_item = QUEUES[chat_id].popleft()
        requester = next_item.get("requester", "Member")
        ok, err = await start_stream_in_chat(chat_id, next_item)
        if ok:
            await client.send_message(
                chat_id,
                build_streaming_card(next_item["title"], next_item["is_video"], requester),
            )
        else:
            CURRENT_PLAYING.pop(chat_id, None)
            await client.send_message(chat_id, f"⚠️ ဆက်ဖွင့်မရပါ: `{err}`")
    else:
        CURRENT_PLAYING.pop(chat_id, None)
        if call_py is not None and assistant_ready:
            try:
                await call_py.leave_call(chat_id)
            except Exception:
                pass


# ==========================================
# /start & /myid
# ==========================================
@bot.on_message(filters.command("start"))
async def start_cmd(client: Client, message: Message):
    register_chat(message.chat)
    uid = message.from_user.id if message.from_user else None
    await message.reply_text(build_start_text(is_owner(uid)))


@bot.on_message(filters.command("myid"))
async def myid_cmd(client: Client, message: Message):
    register_chat(message.chat)
    uid = message.from_user.id if message.from_user else "N/A"
    cid = message.chat.id if message.chat else "N/A"
    await message.reply_text(f"🆔 သင့် User ID: `{uid}`\n💬 Chat ID: `{cid}`")


# ==========================================
# MUSIC & VIDEO VC COMMANDS
# ==========================================
async def enqueue_and_play(client: Client, message: Message, is_video: bool):
    register_chat(message.chat)
    if len(message.command) < 2:
        cmd = "/vplay" if is_video else "/play"
        await message.reply_text(f"အသုံးပြုပုံ: `{cmd} သီချင်းနာမည် သို့မဟုတ် link`")
        return

    query = message.text.split(None, 1)[1].strip()
    requester = message.from_user.mention if message.from_user else "Member"
    status_msg = await message.reply_text("🔎 **SAWE SAWE MUSIC BOT** ရှာဖွေနေပါသည်...")

    item = await asyncio.to_thread(extract_media_info, query, is_video)
    item["requester"] = requester
    chat_id = message.chat.id

    if chat_id not in CURRENT_PLAYING:
        ok, err = await start_stream_in_chat(chat_id, item)
        if ok:
            await status_msg.edit_text(
                build_streaming_card(item["title"], is_video, requester)
            )
        else:
            CURRENT_PLAYING.pop(chat_id, None)
            await status_msg.edit_text(f"⚠️ VC ပေါ် ဖွင့်မရပါ: `{err}`")
    else:
        QUEUES[chat_id].append(item)
        pos = len(QUEUES[chat_id])
        await status_msg.edit_text(f"➕ Queue ထဲ ထည့်ပြီးပါပြီ (#{pos}): **{item['title']}**")


@bot.on_message(filters.command("play"))
async def play_cmd(client: Client, message: Message):
    await enqueue_and_play(client, message, is_video=False)


@bot.on_message(filters.command("vplay"))
async def vplay_cmd(client: Client, message: Message):
    await enqueue_and_play(client, message, is_video=True)


@bot.on_message(filters.command("skip"))
async def skip_cmd(client: Client, message: Message):
    register_chat(message.chat)
    chat_id = message.chat.id
    if chat_id not in CURRENT_PLAYING and not QUEUES[chat_id]:
        await message.reply_text("⏭️ ကျော်ရန် လက်ရှိ ဖွင့်နေတဲ့ အစီအစဉ် မရှိပါ။")
        return
    await message.reply_text("⏭️ လက်ရှိတစ်ပုဒ်ကို ကျော်လိုက်ပါပြီ။")
    await play_next_in_queue(client, chat_id)


@bot.on_message(filters.command("stop"))
async def stop_cmd(client: Client, message: Message):
    register_chat(message.chat)
    chat_id = message.chat.id
    QUEUES[chat_id].clear()
    CURRENT_PLAYING.pop(chat_id, None)
    if call_py is not None and assistant_ready:
        try:
            await call_py.leave_call(chat_id)
        except Exception:
            pass
    await message.reply_text("⏹️ ရပ်နားပြီး VC မှ ထွက်လိုက်ပါပြီ။")


@bot.on_message(filters.command("queue"))
async def queue_cmd(client: Client, message: Message):
    register_chat(message.chat)
    chat_id = message.chat.id
    current = CURRENT_PLAYING.get(chat_id)
    waiting = list(QUEUES[chat_id])

    if not current and not waiting:
        await message.reply_text("📭 Queue စာရင်း လွတ်နေပါသည်။")
        return

    lines = ["📋 **SAWE SAWE MUSIC BOT • Queue စာရင်း**"]
    if current:
        kind = "ဗီဒီယို" if current["is_video"] else "သီချင်း"
        lines.append(f"▶️ လက်ရှိ ({kind}): **{current['title']}**")
    for idx, item in enumerate(waiting, start=1):
        kind = "ဗီဒီယို" if item["is_video"] else "သီချင်း"
        lines.append(f"{idx}. ({kind}) {item['title']}")

    await message.reply_text("\n".join(lines))


# ==========================================
# OWNER / ADMIN COMMANDS
# ==========================================
@bot.on_message(filters.command("broadcast"))
async def broadcast_cmd(client: Client, message: Message):
    register_chat(message.chat)
    if not message.from_user or not is_owner(message.from_user.id):
        await message.reply_text("⛔ ဒီ command ကို Owner သာ အသုံးပြုနိုင်ပါသည်။")
        return

    reply_msg = message.reply_to_message
    text_to_send = message.text.split(None, 1)[1].strip() if len(message.command) > 1 else ""
    if not reply_msg and not text_to_send:
        await message.reply_text("အသုံးပြုပုံ: `/broadcast စာသား` သို့မဟုတ် စာတစ်ခုကို Reply လုပ်ပြီး `/broadcast` ရိုက်ပါ။")
        return

    sent, failed = 0, 0
    for chat_id in list(KNOWN_CHATS):
        try:
            if reply_msg:
                await reply_msg.copy(chat_id)
            else:
                await client.send_message(chat_id, text_to_send)
            sent += 1
        except Exception:
            failed += 1

    await message.reply_text(f"📣 Broadcast ပြီးပါပြီ။\n✅ ပို့ပြီး: {sent}\n❌ မရောက်: {failed}")


@bot.on_message(filters.command("forward"))
async def forward_cmd(client: Client, message: Message):
    register_chat(message.chat)
    if not message.from_user or not is_owner(message.from_user.id):
        await message.reply_text("⛔ ဒီ command ကို Owner သာ အသုံးပြုနိုင်ပါသည်။")
        return
    if not message.reply_to_message:
        await message.reply_text("အသုံးပြုပုံ: Forward ချလိုတဲ့ စာကို Reply လုပ်ပြီး `/forward` ရိုက်ပါ။")
        return

    target_groups = list(GUARD_GROUPS)
    if not target_groups:
        await message.reply_text("⚠️ Group chat များ မတွေ့သေးပါ။")
        return

    sent, failed = 0, 0
    for gid in target_groups:
        try:
            await message.reply_to_message.forward(gid)
            sent += 1
        except Exception:
            failed += 1

    await message.reply_text(f"↪️ Forward ပြီးပါပြီ။\n✅ ရောက်ရှိ Group: {sent}\n❌ မရောက်: {failed}")


@bot.on_message(filters.command("send"))
async def send_cmd(client: Client, message: Message):
    register_chat(message.chat)
    if not message.from_user or not is_owner(message.from_user.id):
        await message.reply_text("⛔ ဒီ command ကို Owner သာ အသုံးပြုနိုင်ပါသည်။")
        return
    if len(message.command) < 2:
        await message.reply_text("အသုံးပြုပုံ: `/send ပို့လိုသော စာသား`")
        return

    text_to_send = message.text.split(None, 1)[1].strip()
    target_groups = list(GUARD_GROUPS)
    if not target_groups:
        await message.reply_text("⚠️ Group chat များ မတွေ့သေးပါ။")
        return

    sent, failed = 0, 0
    for gid in target_groups:
        try:
            await client.send_message(gid, text_to_send)
            sent += 1
        except Exception:
            failed += 1

    await message.reply_text(f"✉️ Group များဆီ ပို့ပြီးပါပြီ။\n✅ ရောက်ရှိ Group: {sent}\n❌ မရောက်: {failed}")


# ==========================================
# GROUP GUARD (WELCOME / GOODBYE / ANTI-LINK)
# ==========================================
@bot.on_message(filters.new_chat_members)
async def welcome_members(client: Client, message: Message):
    register_chat(message.chat)
    me = await client.get_me()
    names: List[str] = []
    for member in message.new_chat_members:
        if member.id == me.id:
            GUARD_GROUPS.add(message.chat.id)
            await message.reply_text("👋 မင်္ဂလာပါ! **SAWE SAWE MUSIC BOT** ကို Group ထဲ ထည့်ပေးတဲ့အတွက် ကျေးဇူးတင်ပါတယ်။ `/start` နှိပ်ပြီး ကြည့်နိုင်ပါတယ်။")
            return
        names.append(member.mention)

    if names:
        await message.reply_text(f"🎉 မင်္ဂလာပါ {', '.join(names)}! Group ထဲကို နွေးထွေးစွာ ကြိုဆိုပါတယ်ခင်ဗျာ။")


@bot.on_message(filters.left_chat_member)
async def goodbye_member(client: Client, message: Message):
    register_chat(message.chat)
    left = message.left_chat_member
    if left and left.first_name:
        await message.reply_text(f"👋 **{left.first_name}** Group မှ ထွက်ခွာသွားပါပြီ။ ကံကောင်းပါစေခင်ဗျာ။")


LINK_PATTERN = re.compile(r"(https?://\S+|www\.\S+|t\.me/\S+|@\w+)", re.IGNORECASE)


@bot.on_message(filters.group & ~filters.service)
async def group_guard_and_chat(client: Client, message: Message):
    register_chat(message.chat)
    text = message.text or message.caption or ""
    user_msg = message.from_user

    if user_msg and LINK_PATTERN.search(text):
        try:
            member = await client.get_chat_member(message.chat.id, user_msg.id)
            is_admin_or_owner = member.status in {
                enums.ChatMemberStatus.ADMINISTRATOR,
                enums.ChatMemberStatus.OWNER,
            }
        except Exception:
            is_admin_or_owner = False

        if not is_admin_or_owner:
            try:
                await message.delete()
            except Exception:
                pass
            try:
                await client.restrict_chat_member(
                    message.chat.id,
                    user_msg.id,
                    permissions=ChatPermissions(),
                )
                await message.reply_text(
                    f"🔇 {user_msg.mention} သည် Admin မဟုတ်ဘဲ Link ချခဲ့သည့်အတွက် Auto Mute လုပ်လိုက်ပါသည်။"
                )
            except Exception:
                pass
            return

    if re.search(r"[\u1000-\u109F]", text) and not text.startswith("/"):
        if any(k in text for k in ["မင်္ဂလာပါ", "ဟယ်လို", "hi", "hello"]):
            await message.reply_text("မင်္ဂလာပါခင်ဗျာ! ဘာကူညီပေးရမလဲ?")
        elif any(k in text for k in ["ကျေးဇူး", "thanks", "thank you"]):
            await message.reply_text("ရပါတယ်ခင်ဗျာ! ထပ်လိုအပ်တာရှိရင် ပြောပါ။")
        elif any(k in text for k in ["သီချင်း", "music", "play"]):
            await message.reply_text("🎶 သီချင်းဖွင့်ချင်ရင် `/play သီချင်းနာမည်` လို့ ရိုက်ပြီး ဖွင့်လို့ရပါတယ်ခင်ဗျာ!")


# ==========================================
# ASSISTANT LOGIN, RENDER SERVER & MAIN RUNNER
# ==========================================
async def start_assistant_user() -> bool:
    if SESSION_STRING.strip():
        await user.start()
        return True

    if os.getenv("RENDER") or os.getenv("PORT"):
        print("[ASSISTANT WARNING] SESSION_STRING မထည့်ရသေးပါ။ Render Env မှာ SESSION_STRING ထည့်မှ VC ဖွင့်နိုင်မည်။")
        return False

    await user.connect()
    try:
        await user.get_me()
        return True
    except Exception:
        pass

    print("\n=== Assistant User Account Login ===")
    while True:
        phone = (await asyncio.to_thread(input, "ဖုန်းနံပါတ် (+959...): ")).strip().replace(" ", "").replace("-", "")
        if not phone.startswith("+"):
            phone = "+" + phone
        try:
            sent_code = await user.send_code(phone)
            break
        except Exception as e:
            print(f"⚠️ ဖုန်းနံပါတ် မှားနေပါတယ် ({e})။ ထပ်ရိုက်ကြည့်ပါ။")

    code = (await asyncio.to_thread(input, "OTP Code: ")).strip()
    try:
        await user.sign_in(phone, sent_code.phone_code_hash, code)
    except SessionPasswordNeeded:
        pw = (await asyncio.to_thread(input, "2FA Password: ")).strip()
        await user.check_password(pw)

    try:
        exported = await user.export_session_string()
        print("\n[SESSION_STRING]")
        print(exported)
        print("================\n")
    except Exception:
        pass
    return True


async def start_web_server() -> web.AppRunner:
    async def health_check(request):
        return web.Response(text="SAWE SAWE MUSIC BOT is alive")

    app_web = web.Application()
    app_web.router.add_get("/", health_check)
    app_web.router.add_get("/health", health_check)
    runner = web.AppRunner(app_web)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", PORT)
    await site.start()
    return runner


async def main():
    global call_py, assistant_ready
    if not BOT_TOKEN:
        raise ValueError("BOT_TOKEN မပါသေးပါ။")

    web_runner = await start_web_server()
    await bot.start()
    assistant_ready = await start_assistant_user()

    if PyTgCalls is not None and assistant_ready:
        call_py = PyTgCalls(user)
        if fl is not None and TgUpdate is not None:
            @call_py.on_update(fl.stream_end())
            async def on_stream_end(_client, update: TgUpdate):
                chat_id = getattr(update, "chat_id", None)
                if chat_id:
                    await play_next_in_queue(bot, chat_id)
        try:
            await call_py.start()
        except Exception as exc:
            print(f"[PYTGCALLS START WARNING] {exc}")

    print("SAWE SAWE MUSIC BOT is running...")
    try:
        await asyncio.Event().wait()
    finally:
        if call_py is not None:
            try:
                await call_py.stop()
            except Exception:
                pass
        if assistant_ready:
            try:
                await user.stop()
            except Exception:
                pass
        try:
            await bot.stop()
        except Exception:
            pass
        await web_runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
