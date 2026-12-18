"""
Бот записи для автосервиса «Анта» (aiogram 3.x).

Диалог (FSM): /book -> услуга -> авто -> дата и время -> телефон -> подтверждение.
Из любого шага: /cancel.

.env (рядом с main.py):
    BOT_TOKEN=токен_от_BotFather
    ADMIN_CHAT_ID=числовой_id_чата_владельца   (необязательно; узнать id можно командой /myid)

Состояния хранятся в памяти: после перезапуска бота незавершённые диалоги пропадут.
Сохранение записей в базу данных добавим на следующем этапе.
"""

import asyncio
import logging
import os
import re

from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.utils.keyboard import InlineKeyboardBuilder
from dotenv import load_dotenv

load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_CHAT_ID = os.getenv("ADMIN_CHAT_ID")  # строка или None

logging.basicConfig(level=logging.INFO)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# Замените на реальный прайс-лист сервиса (ключ - для callback_data, значение - для людей).
SERVICES = {
    "to": "Плановое ТО",
    "oil": "Замена масла и фильтров",
    "diag": "Диагностика",
    "brakes": "Тормозная система",
    "suspension": "Ходовая часть",
    "tires": "Шиномонтаж",
    "other": "Другое",
}


class Booking(StatesGroup):
    service = State()  # выбор услуги (кнопка)
    car = State()      # марка, модель, год (текст)
    date = State()     # желаемые дата и время (текст)
    phone = State()    # телефон (текст, проверяем форматом)
    confirm = State()  # подтверждение (кнопки)


def normalize_phone(text: str) -> str | None:
    """Возвращает телефон в виде +7XXXXXXXXXX или None, если формат неверный."""
    digits = re.sub(r"\D", "", text)
    if len(digits) == 11 and digits[0] in "78":
        return "+7" + digits[1:]
    if len(digits) == 10:
        return "+7" + digits
    return None


# --------------------------- обычные команды ---------------------------
@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    await message.answer(
        "Здравствуйте! Это бот автосервиса «Ант».\n"
        "Нажмите /book, чтобы записаться на обслуживание."
    )


@dp.message(Command("help"))
async def cmd_help(message: types.Message):
    await message.answer(
        "/book - записаться\n"
        "/cancel - отменить текущую запись\n"
        "/help - справка"
    )


@dp.message(Command("myid"))
async def cmd_myid(message: types.Message):
    # Нужна один раз: владелец пишет /myid, а вы кладёте число в ADMIN_CHAT_ID.
    await message.answer(f"Ваш chat id: {message.chat.id}")


# /cancel регистрируем РАНО: иначе в состояниях date/phone текст "/cancel"
# попал бы в их обработчики и был бы принят за ответ.
@dp.message(Command("cancel"))
async def cmd_cancel(message: types.Message, state: FSMContext):
    if await state.get_state() is None:
        await message.answer("Сейчас нет активной записи.")
        return
    await state.clear()
    await message.answer("Запись отменена. Чтобы начать заново, нажмите /book.")


# --------------------------- шаг 1: услуга ---------------------------
@dp.message(Command("book"))
async def cmd_book(message: types.Message, state: FSMContext):
    await state.clear()  # на случай, если человек начал заново посреди диалога
    await state.set_state(Booking.service)

    kb = InlineKeyboardBuilder()
    for key, title in SERVICES.items():
        kb.button(text=title, callback_data=f"service_{key}")
    kb.adjust(1)
    await message.answer("Что нужно сделать с автомобилем?", reply_markup=kb.as_markup())


@dp.callback_query(Booking.service, F.data.startswith("service_"))
async def choose_service(callback: types.CallbackQuery, state: FSMContext):
    key = callback.data.removeprefix("service_")
    title = SERVICES.get(key)
    if title is None:
        await callback.answer("Неизвестная услуга", show_alert=True)
        return

    await state.update_data(service=title)
    await state.set_state(Booking.car)
    await callback.message.answer(
        f"Услуга: {title}.\nНапишите марку, модель и год автомобиля, например: Kia Rio 2018"
    )
    await callback.answer()  # убирает "часики" на кнопке


# --------------------------- шаг 2: автомобиль ---------------------------
@dp.message(Booking.car, F.text)
async def enter_car(message: types.Message, state: FSMContext):
    car = message.text.strip()
    if not 2 <= len(car) <= 60:
        await message.answer("Напишите марку и модель коротко, до 60 символов.")
        return  # остаёмся в том же состоянии и ждём новый ответ

    await state.update_data(car=car)
    await state.set_state(Booking.date)
    await message.answer("Когда вам удобно приехать? Например: завтра в 15:00 или 25.12 после обеда")


# --------------------------- шаг 3: дата и время ---------------------------
@dp.message(Booking.date, F.text)
async def enter_date(message: types.Message, state: FSMContext):
    when = message.text.strip()
    if not 2 <= len(when) <= 60:
        await message.answer("Напишите дату и время коротко, до 60 символов.")
        return

    # Сейчас сохраняем как текст. Позже (ИИ + база) превратим в точный слот.
    await state.update_data(date=when)
    await state.set_state(Booking.phone)
    await message.answer(
        "Оставьте номер телефона, чтобы мастер мог подтвердить запись.\n"
        "Отправляя номер, вы соглашаетесь на его обработку для целей записи."
    )


# --------------------------- шаг 4: телефон ---------------------------
@dp.message(Booking.phone, F.text)
async def enter_phone(message: types.Message, state: FSMContext):
    phone = normalize_phone(message.text)
    if phone is None:
        await message.answer("Не похоже на номер. Пример: +7 900 123-45-67")
        return

    await state.update_data(phone=phone)
    data = await state.get_data()
    await state.set_state(Booking.confirm)

    kb = InlineKeyboardBuilder()
    kb.button(text="Подтвердить", callback_data="confirm_yes")
    kb.button(text="Отменить", callback_data="confirm_no")
    kb.adjust(2)
    await message.answer(
        "Проверьте данные:\n"
        f"Услуга: {data['service']}\n"
        f"Авто: {data['car']}\n"
        f"Когда: {data['date']}\n"
        f"Телефон: {data['phone']}",
        reply_markup=kb.as_markup(),
    )


# --------------------------- шаг 5: подтверждение ---------------------------
@dp.callback_query(Booking.confirm, F.data == "confirm_yes")
async def confirm_yes(callback: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    user = callback.from_user

    text = (
        "Новая заявка\n"
        f"Услуга: {data['service']}\n"
        f"Авто: {data['car']}\n"
        f"Когда: {data['date']}\n"
        f"Телефон: {data['phone']}\n"
        f"Telegram: @{user.username or 'нет username'} (id {user.id})"
    )
    logging.info(text.replace("\n", " | "))

    # Уведомляем владельца. Ошибка отправки не должна ломать диалог с клиентом.
    if ADMIN_CHAT_ID:
        try:
            await bot.send_message(int(ADMIN_CHAT_ID), text)
        except Exception:
            logging.exception("Не удалось отправить уведомление владельцу")

    await callback.message.answer("Заявка отправлена. Мы свяжемся с вами для подтверждения времени.")
    await state.clear()
    await callback.answer()


@dp.callback_query(Booking.confirm, F.data == "confirm_no")
async def confirm_no(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.answer("Запись отменена. Чтобы начать заново, нажмите /book.")
    await callback.answer()


# --------------------------- запасной обработчик ---------------------------
# Срабатывает только когда у человека НЕТ активного диалога.
@dp.message(StateFilter(None))
async def fallback(message: types.Message):
    await message.answer("Не понял. Нажмите /book, чтобы записаться, или /help.")


async def main():
    await dp.start_polling(bot)


if __name__ == "__main__":
    if not BOT_TOKEN:
        raise SystemExit("Не найден BOT_TOKEN. Проверьте файл .env")
    asyncio.run(main())