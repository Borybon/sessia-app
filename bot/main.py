import asyncio, logging, os, sqlite3, time
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import (Message, MenuButtonWebApp, WebAppInfo, BotCommand,
                           InlineKeyboardMarkup, InlineKeyboardButton)
from dotenv import load_dotenv

BASE = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE, "..", ".env"))
TOKEN = os.environ["BOT_TOKEN"]
APP_URL = os.environ.get("APP_URL", "https://borybon.github.io/sessia-app/")
DB = os.environ.get("DB_PATH", os.path.join(BASE, "..", "..", "sessia.db"))

db = sqlite3.connect(DB)
db.execute("create table if not exists users(id integer primary key, username text, name text,"
           " first integer, last integer, msgs integer default 0)")
db.execute("create table if not exists kv(k text primary key, v text)")
db.commit()

def admin_id():
    if os.environ.get("ADMIN_ID"):
        return int(os.environ["ADMIN_ID"])
    r = db.execute("select v from kv where k='admin'").fetchone()
    return int(r[0]) if r else None

def track(m: Message):
    u = m.from_user
    if not u:
        return
    now = int(time.time())
    name = " ".join(x for x in [u.first_name, u.last_name] if x)
    db.execute("insert into users(id,username,name,first,last,msgs) values(?,?,?,?,?,1)"
               " on conflict(id) do update set username=excluded.username, name=excluded.name,"
               " last=excluded.last, msgs=msgs+1", (u.id, u.username, name, now, now))
    if admin_id() is None:  # первый, кто написал боту, становится админом
        db.execute("insert into kv values('admin',?)", (str(u.id),))
    db.commit()

dp = Dispatcher()

def open_kb():
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Открыть трекер", web_app=WebAppInfo(url=APP_URL))]])

def fmt(ts):
    return time.strftime("%d.%m %H:%M", time.localtime(ts))

@dp.message(Command("stats"))
async def stats(m: Message):
    track(m)
    if m.from_user.id != admin_id():
        return await m.answer("Открой трекер кнопкой «Сессия».", reply_markup=open_kb())
    now = int(time.time())
    total = db.execute("select count(*) from users").fetchone()[0]
    d1 = db.execute("select count(*) from users where last>?", (now - 86400,)).fetchone()[0]
    d7 = db.execute("select count(*) from users where last>?", (now - 7 * 86400,)).fetchone()[0]
    rows = db.execute("select id,username,name,first,last,msgs from users order by last desc limit 30").fetchall()
    lines = [f"Всего: {total} · за сутки: {d1} · за 7 дней: {d7}", ""]
    for i, un, nm, f, l, c in rows:
        who = (nm or "") + (f" @{un}" if un else f" id{i}")
        lines.append(f"{who} — с {fmt(f)}, был {fmt(l)}, сообщений {c}")
    await m.answer("\n".join(lines))

@dp.message(CommandStart())
async def start(m: Message):
    track(m)
    await m.answer("Трекер подготовки к сессии.", reply_markup=open_kb())

@dp.message()
async def other(m: Message):
    track(m)
    await m.answer("Открой трекер кнопкой «Сессия».", reply_markup=open_kb())

async def main():
    logging.basicConfig(level=logging.INFO)
    bot = Bot(TOKEN)
    await bot.set_chat_menu_button(menu_button=MenuButtonWebApp(text="Сессия", web_app=WebAppInfo(url=APP_URL)))
    await bot.set_my_commands([BotCommand(command="start", description="Открыть трекер")])
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
