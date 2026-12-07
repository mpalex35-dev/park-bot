import os
import sqlite3
import asyncio
from datetime import datetime, timedelta, timezone

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage

TOKEN = os.getenv("BOT_TOKEN")
DB = "park.db"

NUMBERS = [
    "5395HA4", "5353HA4", "5384HA4", "5387HA4", "5388HA4",
    "5368HA4", "5371HA4", "5378HA4", "5386HA4", "5416HA4",
    "9207HT4", "9208HT4", "9225HT4", "9206HT4"
]

bot = Bot(TOKEN)
dp = Dispatcher(storage=MemoryStorage())

class FreeFlow(StatesGroup):
    waiting_date = State()
    waiting_time = State()

def get_now():
    return datetime.now(timezone.utc) + timedelta(hours=3)

def init_db():
    conn = sqlite3.connect(DB)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS cars (
            number TEXT PRIMARY KEY,
            free_until TEXT
        )
    """)
    for n in NUMBERS:
        conn.execute("INSERT OR IGNORE INTO cars (number) VALUES (?)", (n,))
    conn.commit()
    conn.close()

def get_car_status(number: str):
    conn = sqlite3.connect(DB)
    row = conn.execute("SELECT free_until FROM cars WHERE number = ?", (number,)).fetchone()
    conn.close()
    
    if not row or not row[0]:
        return None
    
    free_until_str = row[0]
    try:
        free_until_dt = datetime.strptime(free_until_str, "%d.%m.%Y %H:%M")
        if free_until_dt >= get_now():
            return free_until_str
    except ValueError:
        pass
    return None

def save_free_until(number: str, free_until: str):
    conn = sqlite3.connect(DB)
    conn.execute("UPDATE cars SET free_until = ? WHERE number = ?", (free_until, number))
    conn.commit()
    conn.close()

def reset_car(number: str):
    conn = sqlite3.connect(DB)
    conn.execute("UPDATE cars SET free_until = NULL WHERE number = ?", (number,))
    conn.commit()
    conn.close()

def cars_keyboard():
    kb = InlineKeyboardBuilder()
    now = get_now()
    
    conn = sqlite3.connect(DB)
    rows = conn.execute("SELECT number, free_until FROM cars").fetchall()
    conn.close()
    
    statuses = {row[0]: row[1] for row in rows}

    for n in NUMBERS:
        free_until_str = statuses.get(n)
        is_free = False
        
        if free_until_str:
            try:
                free_until_dt = datetime.strptime(free_until_str, "%d.%m.%Y %H:%M")
                if free_until_dt >= now:
                    is_free = True
            except ValueError:
                pass
        
        icon = "🟢" if is_free else "🔴"
        kb.button(text=f"{icon} {n}", callback_data=f"car:{n}")
        
    kb.button(text="🔄 Обновить список", callback_data="refresh_list")
    kb.adjust(2, 2, 2, 2, 2, 2, 2, 1)
    return kb.as_markup()

def dates_keyboard():
    kb = InlineKeyboardBuilder()
    today = get_now()
    for i in range(7):
        d = today + timedelta(days=i)
        date_str = d.strftime("%d.%m.%Y")
        label = ["Сегодня", "Завтра"][i] if i < 2 else d.strftime("%d.%m")
        label = f"{label} ({d.strftime('%d.%m')})" if i < 2 else label
        kb.button(text=label, callback_data=f"date:{date_str}")
    kb.button(text="⬅️ Назад", callback_data="back:cars")
    kb.adjust(2, 2, 2, 1, 1)
    return kb.as_markup()

def times_keyboard():
    kb = InlineKeyboardBuilder()
    for h in range(24):
        kb.button(text=f"{h:02d}:00", callback_data=f"time:{h}")
    kb.button(text="⬅️ Назад", callback_data="back:dates")
    kb.adjust(4, 4, 4, 4, 4, 4, 1)
    return kb.as_markup()

@dp.message(Command("free", "start"))
async def cmd_free(message: Message):
    await message.answer(
        "🟢 — свободна | 🔴 — занята\nВыберите машину:", 
        reply_markup=cars_keyboard()
    )

# ИСПРАВЛЕННАЯ ФУНКЦИЯ ОБНОВЛЕНИЯ
@dp.callback_query(F.data == "refresh_list")
async def refresh_list(callback: CallbackQuery):
    await callback.message.edit_text(
        "🟢 — свободна | 🔴 — занята\nВыберите машину:\u200b", # \u200b - невидимый пробел
        reply_markup=cars_keyboard()
    )
    await callback.answer("Список обновлен!")

@dp.callback_query(F.data == "back:cars")
async def back_to_cars(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text(
        "🟢 — свободна | 🔴 — занята\nВыберите машину:\u200b", # И здесь тоже добавим
        reply_markup=cars_keyboard()
    )

@dp.callback_query(F.data == "back:dates")
async def back_to_dates(callback: CallbackQuery, state: FSMContext):
    await state.set_state(FreeFlow.waiting_date)
    data = await state.get_data()
    await callback.message.edit_text(
        f"Машина {data.get('car_number', '')}.\nВыберите дату:",
        reply_markup=dates_keyboard()
    )

@dp.callback_query(F.data.startswith("car:"))
async def choose_car(callback: CallbackQuery, state: FSMContext):
    number = callback.data.split(":", 1)[1]
    await state.update_data(car_number=number)
    
    status_time = get_car_status(number)
    
    if status_time:
        status_text = f"🟢 Машина свободна до: {status_time}"
    else:
        status_text = "🔴 Машина занята"

    await state.set_state(FreeFlow.waiting_date)
    
    kb = InlineKeyboardBuilder()
    today = get_now()
    for i in range(7):
        d = today + timedelta(days=i)
        date_str = d.strftime("%d.%m.%Y")
        label = ["Сегодня", "Завтра"][i] if i < 2 else d.strftime("%d.%m")
        label = f"{label} ({d.strftime('%d.%m')})" if i < 2 else label
        kb.button(text=label, callback_data=f"date:{date_str}")
    
    kb.button(text="🔴 Сделать ЗАНЯТОЙ", callback_data=f"reset:{number}")
    kb.button(text="⬅️ Назад", callback_data="back:cars")
    kb.adjust(2, 2, 2, 1, 1, 1)

    await callback.message.edit_text(
        f"{status_text}\n\n"
        f"Машина {number}. Выберите новую дату, до которой она свободна:",
        reply_markup=kb.as_markup()
    )
    await callback.answer()

@dp.callback_query(F.data.startswith("reset:"))
async def reset_car_handler(callback: CallbackQuery, state: FSMContext):
    number = callback.data.split(":", 1)[1]
    reset_car(number)
    await state.clear()
    await callback.message.edit_text(
        f"✅ {number} снова в работе (занята).\n\n"
        f"🟢 — свободна | 🔴 — занята\n"
        f"Выберите машину:\u200b",
        reply_markup=cars_keyboard()
    )
    await callback.answer("Сброшено")

@dp.callback_query(F.data.startswith("date:"), FreeFlow.waiting_date)
async def choose_date(callback: CallbackQuery, state: FSMContext):
    date_str = callback.data.split(":", 1)[1] 
    await state.update_data(date=date_str)
    await state.set_state(FreeFlow.waiting_time)
    data = await state.get_data()
    
    await callback.message.edit_text(
        f"Машина {data['car_number']}, дата {date_str}.\n"
        f"Выберите час:",
        reply_markup=times_keyboard()
    )
    await callback.answer()

@dp.callback_query(F.data.startswith("time:"), FreeFlow.waiting_time)
async def choose_time(callback: CallbackQuery, state: FSMContext):
    hour = int(callback.data.split(":")[1])
    data = await state.get_data()
    free_until = f"{data['date']} {hour:02d}:00"
    
    save_free_until(data["car_number"], free_until)
    await state.clear()
    
    await callback.message.edit_text(
        f"✅ {data['car_number']} свободна до {free_until}\n\n"
        f"🟢 — свободна | 🔴 — занята\n"
        f"Выберите машину:\u200b",
        reply_markup=cars_keyboard()
    )
    await callback.answer("Сохранено")

async def main():
    init_db()
    print("Бот запущен и готов к работе!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
