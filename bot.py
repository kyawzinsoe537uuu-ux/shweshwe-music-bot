import os
import json
import asyncio
from aiohttp import web
from pyrogram import Client, filters
from pyrogram.enums import ChatType, ChatMemberStatus

API_ID = int(os.environ.get("API_ID", 0))
API_HASH = os.environ.get("API_HASH", "")
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
OWNER_ID = int(os.environ.get("OWNER_ID", 0)) # သင့် Telegram User ID ထည့်ပါ

DATA_FILE = "bot_data.json"

def load_data():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"users": [], "groups": {}}

def save_data(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

db = load_data()
app = Client("shweshwe_bot", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN)

@app.on_message(filters.private & filters.command("start"))
async def start_cmd(client, message):
    user_id = message.from_user.id
    if user_id not in db["users"]:
        db["users"].append(user_id)
        save_data(db)

    await message.reply_text(
        "🎵 **SAWE SAWE MUSIC BOT** မှ ကြိုဆိုပါတယ်။\n"
        "Group ထဲမှာ Admin ပေးပြီး သီချင်းဖွင့်နိုင်ပါပြီ။"
    )

@app.on_message(filters.group)
async def track_groups(client, message):
    chat_id = str(message.chat.id)
    if chat_id not in db["groups"]:
        try:
            me = await client.get_chat_member(message.chat.id, "me")
            if me.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER):
                db["groups"][chat_id] = message.chat.title or "Unnamed Group"
                save_data(db)
        except Exception:
            pass

@app.on_message(filters.command("stats"))
async def stats_cmd(client, message):
    if OWNER_ID and message.from_user.id != OWNER_ID:
        return

    # လက်ရှိ Admin ဖြစ်နေသေးတဲ့ group တွေကို ပြန်စစ်မယ်
    valid_groups = {}
    for cid, title in list(db["groups"].items()):
        try:
            chat = await client.get_chat(int(cid))
            me = await client.get_chat_member(int(cid), "me")
            if me.status in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER):
                valid_groups[cid] = chat.title or title
        except Exception:
            pass

    db["groups"] = valid_groups
    save_data(db)

    group_lines = "\n".join(
        [f"▸ {title} (`{cid}`)" for cid, title in valid_groups.items()]
    ) or "▸ မရှိသေးပါ"

    text = (
        f"✦ 𝗕𝗢𝗧 𝗦𝗧𝗔𝗧𝗦\n"
        f"◈ Users : {len(db['users'])}\n"
        f"◈ Admin Groups ({len(valid_groups)}) :\n"
        f"{group_lines}"
    )
    await message.reply_text(text)

# Render Web Service အတွက် Dummy Web Server
async def handle_web(request):
    return web.Response(text="SAWE SAWE MUSIC BOT is running!")

async def main():
    web_app = web.Application()
    web_app.router.add_get("/", handle_web)
    runner = web.AppRunner(web_app)
    await runner.setup()
    port = int(os.environ.get("PORT", 10000))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()

    await app.start()
    print("Bot started...")
    await asyncio.Event().wait()

if __name__ == "__main__":
    asyncio.run(main())
