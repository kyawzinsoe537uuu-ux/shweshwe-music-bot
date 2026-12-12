import os
from threading import Thread
from flask import Flask
import telebot

BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
if not BOT_TOKEN:
    raise RuntimeError("Missing BOT_TOKEN environment variable")

bot = telebot.TeleBot(BOT_TOKEN)
web_app = Flask(__name__)


@web_app.route("/")
def index():
    return "ShweShweMusic_bot is running!"


def run_web():
    port = int(os.environ.get("PORT", 10000))
    web_app.run(host="0.0.0.0", port=port)


@bot.message_handler(commands=["start", "help"])
def send_welcome(message):
    bot.reply_to(
        message,
        "မင်္ဂလာပါ! @ShweShweMusic_bot မှ ကြိုဆိုပါတယ်။\n"
        "သီချင်းအမည် (သို့မဟုတ် အဆိုတော်အမည်) ရိုက်ပို့ပြီး ရှာဖွေကြည့်နိုင်ပါတယ် — /playlist လို့လည်း ရိုက်နိုင်ပါတယ်။",
    )


@bot.message_handler(commands=["playlist"])
def send_playlist(message):
    bot.reply_to(
        message,
        "🎶 လက်ရှိ နမူနာ Playlist:\n"
        "1. မိုးစက်လေးများ\n"
        "2. ရွှေရောင်လွင်ပြင်\n"
        "3. ရန်ကုန်ညများ\n\n"
        "ကိုယ်ပိုင် သီချင်းစာရင်း/လင့်ခ်တွေကို bot.py ထဲမှာ ထပ်ထည့်နိုင်ပါတယ်။",
    )


@bot.message_handler(func=lambda m: True)
def handle_music_query(message):
    query = (message.text or "").strip()
    bot.reply_to(
        message,
        f"🎧 '{query}' အတွက် ရှာဖွေမှု မှတ်တမ်းရရှိပါပြီ။\n"
        "နောက်ထပ် mp3 file / audio link / playlist feature တွေ ထပ်ထည့်ချင်ရင် ဆက်ပြောနိုင်ပါတယ်။",
    )


if __name__ == "__main__":
    Thread(target=run_web, daemon=True).start()
    bot.infinity_polling(skip_pending=True, timeout=20, long_polling_timeout=15)
