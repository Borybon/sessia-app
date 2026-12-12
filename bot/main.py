import asyncio, logging, os
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.types import (Message, MenuButtonWebApp, WebAppInfo, BotCommand,
                           InlineKeyboardMarkup, InlineKeyboardButton)
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
TOKEN = os.environ["BOT_TOKEN"]
APP_URL = os.environ.get("APP_URL", "https://borybon.github.io/sessia-app/")

dp = Dispatcher()

def open_kb():
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Открыть трекер", web_app=WebAppInfo(url=APP_URL))]])

@dp.message(CommandStart())
async def start(m: Message):
    await m.answer("Трекер подготовки к сессии.", reply_markup=open_kb())

@dp.message(F.text)
async def other(m: Message):
    await m.answer("Открой трекер кнопкой «Сессия».", reply_markup=open_kb())

async def main():
    logging.basicConfig(level=logging.INFO)
    bot = Bot(TOKEN)
    await bot.set_chat_menu_button(menu_button=MenuButtonWebApp(text="Сессия", web_app=WebAppInfo(url=APP_URL)))
    await bot.set_my_commands([BotCommand(command="start", description="Открыть трекер")])
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
