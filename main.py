import asyncio
import logging
import os

from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.utils.keyboard import InlineKeyboardBuilder
from dotenv import load_dotenv

load_dotenv()
bot = Bot(token=os.getenv("BOT_TOKEN"))
dp = Dispatcher()


# --- Шаг 3: /start и эхо ---

@dp.message(Command("start"))
async def start(message: types.Message):
    await message.answer(
        "Привет! Я бот записи.\n"
        "Напиши /help, чтобы узнать команды, или /book, чтобы выбрать услугу."
    )


@dp.message(Command("help"))
async def help_cmd(message: types.Message):
    await message.answer(
        "Что я умею:\n"
        "• /start — приветствие\n"
        "• /help — эта справка\n"
        "• /book — запись на услугу\n"
        "• Любой текст — отвечу эхом."
    )


@dp.message(Command("book"))
async def book(message: types.Message):
    kb = InlineKeyboardBuilder()
    kb.button(text="Стрижка", callback_data="service_haircut")
    kb.button(text="Окрашивание", callback_data="service_color")
    kb.button(text="Укладка", callback_data="service_styling")
    kb.button(text="❌ Отмена", callback_data="cancel")
    kb.adjust(1)  # каждая кнопка на новой строке
    await message.answer("Выберите услугу:", reply_markup=kb.as_markup())


# --- Шаг 4: обработка нажатий кнопок ---

SERVICES = {
    "haircut": "Стрижка",
    "color": "Окрашивание",
    "styling": "Укладка",
}


@dp.callback_query(lambda c: c.data.startswith("service_"))
async def choose_service(callback: types.CallbackQuery):
    key = callback.data.split("_", 1)[1]
    service_name = SERVICES.get(key, key)

    await callback.message.answer(
        f"Вы выбрали: {service_name}.\n"
        "Пока это демо — дальше добавим выбор даты и времени."
    )
    await callback.answer()  # убирает «часики» на кнопке


@dp.callback_query(lambda c: c.data == "cancel")
async def cancel(callback: types.CallbackQuery):
    await callback.message.answer("Запись отменена. Возвращайтесь командой /book!")
    await callback.answer()


# --- Эхо-хендлер должен идти ПОСЛЕДНИМ ---

@dp.message()
async def echo(message: types.Message):
    if message.text:
        await message.answer(message.text)
    else:
        await message.answer("Я понимаю только текст 🙂")


async def main():
    logging.basicConfig(level=logging.INFO)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())