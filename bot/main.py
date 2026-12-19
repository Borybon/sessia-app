import asyncio, hashlib, hmac, json, logging, os, re, sqlite3, time, urllib.parse
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from aiohttp import web
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import (Message, MenuButtonWebApp, WebAppInfo, BotCommand,
                           InlineKeyboardMarkup, InlineKeyboardButton)
from dotenv import load_dotenv

BASE = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE, "..", ".env"))
TOKEN = os.environ["BOT_TOKEN"]
APP_URL = os.environ.get("APP_URL", "https://borybon.github.io/sessia-app/")


def app_url():
    # ?v=<хеш index.html>: Telegram кэширует Mini App, новый адрес заставляет загрузить свежую версию
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "index.html"), "rb") as f:
            v = hashlib.md5(f.read()).hexdigest()[:8]
    except OSError:
        return APP_URL
    return APP_URL + ("&" if "?" in APP_URL else "?") + "v=" + v
DB = os.environ.get("DB_PATH", os.path.join(BASE, "..", "..", "sessia.db"))

db = sqlite3.connect(DB)
db.execute("create table if not exists users(id integer primary key, username text, name text,"
           " first integer, last integer, msgs integer default 0)")
db.execute("create table if not exists kv(k text primary key, v text)")
# События трекера (Mini App): ev = open (заход) | t (открыт билет s/n). uid = tg:<id> (проверено initData) или a:<анонимный id браузера>
db.execute("create table if not exists ev(ts integer, day text, uid text, ev text, s text, n text)")
db.execute("create index if not exists ev_day on ev(day)")
db.execute("create table if not exists who(uid text primary key, username text, name text, first integer, last integer)")
db.commit()

ADMIN_HASH = "998e9b33908595d97356d1dce036019afc7982f310b986961632513954f04671"  # sha256 от Telegram id админа

def is_admin(uid):
    if os.environ.get("ADMIN_ID"):
        return uid == int(os.environ["ADMIN_ID"])
    return hashlib.sha256(str(uid).encode()).hexdigest() == ADMIN_HASH

def track(m: Message):
    u = m.from_user
    if not u:
        return
    now = int(time.time())
    name = " ".join(x for x in [u.first_name, u.last_name] if x)
    db.execute("insert into users(id,username,name,first,last,msgs) values(?,?,?,?,?,1)"
               " on conflict(id) do update set username=excluded.username, name=excluded.name,"
               " last=excluded.last, msgs=msgs+1", (u.id, u.username, name, now, now))
    db.commit()

try:
    MSK = ZoneInfo("Europe/Moscow")
except Exception:
    from datetime import timezone
    MSK = timezone(timedelta(hours=3))
KEEP_NAMES = os.environ.get("STATS_NAMES", "1") == "1"
NM = {"R": "РЧП", "F": "Философия", "G": "ИГПР", "T": "ТГП"}
SUBJ = "RFGT"

def init_user(init):
    """Проверка подписи Telegram initData; возвращает dict пользователя или None."""
    if not init or len(init) > 4096:
        return None
    try:
        p = dict(urllib.parse.parse_qsl(init, strict_parsing=True))
        h = p.pop("hash", "")
        dcs = "\n".join(f"{k}={v}" for k, v in sorted(p.items()))
        sk = hmac.new(b"WebAppData", TOKEN.encode(), hashlib.sha256).digest()
        if not hmac.compare_digest(hmac.new(sk, dcs.encode(), hashlib.sha256).hexdigest(), h):
            return None
        u = json.loads(p.get("user", "null"))
        return u if u and isinstance(u.get("id"), int) else None
    except Exception:
        return None

CORS = {"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Methods": "POST, OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type"}
N_RE = re.compile(r"^(\d{1,3}|g[a-z]?)$")
A_RE = re.compile(r"^[a-z0-9]{6,40}$")

async def ev_handler(req: web.Request):
    if req.method == "OPTIONS":
        return web.Response(status=204, headers=CORS)
    raw = await req.content.read(8193)
    if len(raw) > 8192:
        return web.Response(status=413, headers=CORS)
    try:
        d = json.loads(raw)
        ev = d.get("ev")
        s, n = str(d.get("s") or ""), str(d.get("n") or "")
        if ev == "t":
            if s not in SUBJ or len(s) != 1 or not N_RE.match(n):
                raise ValueError
        elif ev == "open":
            s = n = ""
        else:
            raise ValueError
    except Exception:
        return web.Response(status=400, headers=CORS)
    now = int(time.time())
    u = init_user(d.get("init") or "")
    if u:
        uid = f"tg:{u['id']}"
        name = " ".join(x for x in [u.get("first_name"), u.get("last_name")] if x) if KEEP_NAMES else None
        un = u.get("username") if KEEP_NAMES else None
        db.execute("insert into who(uid,username,name,first,last) values(?,?,?,?,?) on conflict(uid) do update set"
                   " username=excluded.username, name=excluded.name, last=excluded.last", (uid, un, name, now, now))
    else:
        aid = str(d.get("aid") or "")
        if not A_RE.match(aid):
            return web.Response(status=400, headers=CORS)
        uid = "a:" + aid
    day = datetime.now(MSK).strftime("%Y-%m-%d")
    if db.execute("select count(*) from ev where day=? and uid=?", (day, uid)).fetchone()[0] < 600:
        db.execute("insert into ev values(?,?,?,?,?,?)", (now, day, uid, ev, s, n))
    db.commit()
    return web.Response(status=204, headers=CORS)

async def ping(_):
    return web.Response(text="ok", headers=CORS)

async def start_web():
    app = web.Application(client_max_size=16384)
    app.router.add_route("POST", "/e", ev_handler)
    app.router.add_route("OPTIONS", "/e", ev_handler)
    app.router.add_get("/ping", ping)
    app.router.add_get("/", ping)
    r = web.AppRunner(app, access_log=None)
    await r.setup()
    await web.TCPSite(r, "127.0.0.1", int(os.environ.get("STATS_PORT", "47821"))).start()

def tname(s, n):
    return f"{NM.get(s, s)} {'шпаргалка' if n.startswith('g') else ('б.' if s == 'F' else '№') + n}"

def app_stats(days=7):
    today = datetime.now(MSK).date()
    since = (today - timedelta(days=days - 1)).isoformat()
    L = [f"Трекер, последние {days} дн. (по МСК)", "день: людей (из них Telegram) · заходов · билетов открыто (разных)"]
    for i in range(days):
        d = (today - timedelta(days=i)).isoformat()
        r = db.execute("select count(distinct uid), count(distinct case when uid like 'tg:%' then uid end),"
                       " sum(ev='open'), sum(ev='t'), count(distinct case when ev='t' then s||n end) from ev where day=?",
                       (d,)).fetchone()
        if r[0]:
            L.append(f"{d[8:10]}.{d[5:7]}: {r[0]} ({r[1]}) · {r[2] or 0} · {r[3] or 0} ({r[4]})")
    tot = db.execute("select count(distinct uid), count(distinct case when uid like 'tg:%' then uid end) from ev where day>=?",
                     (since,)).fetchone()
    all_ = db.execute("select count(distinct uid), min(day) from ev").fetchone()
    L.append(f"Разных людей за {days} дн.: {tot[0]} (Telegram {tot[1]}); за всё время: {all_[0]}"
             + (f" (с {all_[1][8:10]}.{all_[1][5:7]})" if all_[1] else ""))
    sub = db.execute("select s, count(*), count(distinct uid) from ev where ev='t' and day>=? group by s order by 2 desc",
                     (since,)).fetchall()
    if sub:
        L.append("По предметам (открытий / людей): " + ", ".join(f"{NM.get(s, s)} {c}/{u}" for s, c, u in sub))
    top = db.execute("select s, n, count(*), count(distinct uid) from ev where ev='t' and day>=? group by s, n"
                     " order by 4 desc, 3 desc limit 10", (since,)).fetchall()
    if top:
        L.append("Топ билетов (людей, открытий): " + "; ".join(f"{tname(s, n)} ({u}, {c})" for s, n, c, u in top))
    ppl = db.execute("select e.uid, w.name, w.username, sum(e.ev='open'), sum(e.ev='t'), max(e.ts) from ev e"
                     " left join who w on w.uid=e.uid where e.day>=? group by e.uid order by 6 desc limit 40",
                     (since,)).fetchall()
    if ppl:
        L += ["", "Кто заходил (заходов, билетов, последний раз):"]
        for uid, nm, un, o, t, last in ppl:
            who = ((nm or "") + (f" @{un}" if un else "")).strip() or ("Telegram " + uid[3:] if uid.startswith("tg:") else "браузер без Telegram")
            L.append(f"{who} — {o or 0}, {t or 0}, {fmt(last)}")
    try:
        st = open(os.environ.get("HTTPS_STATUS", "/opt/sessia_bot/https_status")).read().strip()
    except OSError:
        st = "нет данных"
    L.append(f"\nПриём статистики (HTTPS): {st}")
    return "\n".join(L)

def ticket_stats(days=7):
    since = (datetime.now(MSK).date() - timedelta(days=days - 1)).isoformat()
    L = [f"Билеты за {days} дн.: номер (людей/открытий)"]
    for s in SUBJ:
        rows = db.execute("select n, count(distinct uid), count(*) from ev where ev='t' and s=? and day>=? group by n",
                          (s, since)).fetchall()
        if rows:
            rows.sort(key=lambda r: (not r[0].isdigit(), int(r[0]) if r[0].isdigit() else 0, r[0]))
            L.append(f"{NM[s]}: " + ", ".join(f"{'ш' if n.startswith('g') else n} ({u}/{c})" for n, u, c in rows))
    return "\n".join(L) if len(L) > 1 else "Билеты пока никто не открывал."

async def send_long(m: Message, text):
    while text:
        cut = text if len(text) <= 4000 else text[:text.rfind("\n", 0, 4000)]
        await m.answer(cut)
        text = text[len(cut):].lstrip("\n")

dp = Dispatcher()

def open_kb():
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Открыть трекер", web_app=WebAppInfo(url=app_url()))]])

def fmt(ts):
    return datetime.fromtimestamp(ts, MSK).strftime("%d.%m %H:%M")

@dp.message(Command("stats"))
async def stats(m: Message):
    track(m)
    if not is_admin(m.from_user.id):
        return await m.answer("Открой трекер кнопкой «Сессия».", reply_markup=open_kb())
    now = int(time.time())
    total = db.execute("select count(*) from users").fetchone()[0]
    d1 = db.execute("select count(*) from users where last>?", (now - 86400,)).fetchone()[0]
    d7 = db.execute("select count(*) from users where last>?", (now - 7 * 86400,)).fetchone()[0]
    rows = db.execute("select id,username,name,first,last,msgs from users order by last desc limit 30").fetchall()
    lines = [app_stats(), "", ticket_stats(), "", f"Бот (кто писал боту): всего {total} · за сутки {d1} · за 7 дней {d7}", ""]
    for i, un, nm, f, l, c in rows:
        who = (nm or "") + (f" @{un}" if un else f" id{i}")
        lines.append(f"{who} — с {fmt(f)}, был {fmt(l)}, сообщений {c}")
    await send_long(m, "\n".join(lines))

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
    await bot.set_chat_menu_button(menu_button=MenuButtonWebApp(text="Сессия", web_app=WebAppInfo(url=app_url())))
    await bot.set_my_commands([BotCommand(command="start", description="Открыть трекер")])
    try:
        await start_web()
    except OSError as e:  # порт занят — бот работает дальше, без приёма статистики
        logging.error("stats web server failed: %s", e)
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
