import asyncio
import json
import calendar
import os
from datetime import datetime, timedelta, time
from aiogram import Bot, Dispatcher, F
from aiogram.types import (
    Message, CallbackQuery,
    InlineKeyboardMarkup, InlineKeyboardButton
)
from aiogram.filters import CommandStart
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage

# ================= НАСТРОЙКИ =================

TOKEN = os.getenv("TOKEN")
MASTER_ID = 1263457337

bot = Bot(token=TOKEN)
dp = Dispatcher(storage=MemoryStorage())

WORK_START = time(9, 0)
WORK_END = time(18, 0)
LUNCH_START = time(13, 0)
LUNCH_END = time(14, 0)
BUFFER = 10
OVERTIME = 10
WORK_DAYS = [0, 1, 2, 3, 4]  # ПН–ПТ

# ================= ФАЙЛЫ =================

def load_bookings():
    try:
        with open("bookings.json", "r", encoding="utf-8") as f:
            return json.load(f)
    except:
        return []

def save_bookings(data):
    with open("bookings.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=4)

def load_schedule():
    try:
        with open("schedule.json", "r", encoding="utf-8") as f:
            return json.load(f)
    except:
        return {}

def save_schedule(data):
    with open("schedule.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=4)

# ================= УСЛУГИ =================

services = {
    "Гигиенический маникюр": {
        "Классический маникюр": {"price": 1100, "duration": 60},
        "Аппаратный маникюр": {"price": 1400, "duration": 60},
        "Европейский маникюр": {"price": 1500, "duration": 60},
        "Мужской маникюр": {"price": 1500, "duration": 50},
        "Детский маникюр": {"price": 800, "duration": 30}
    },
    "Покрытия и наращивание": {
        "Покрытие лаком": {"price": 700, "duration": 40},
        "Покрытие гель-лаком": {"price": 1600, "duration": 90},
        "Комплекс «Всё включено»": {"price": 2800, "duration": 120},
        "Японский маникюр": {"price": 1800, "duration": 60},
        "Укрепление ногтей": {"price": 2200, "duration": 90},
        "Наращивание ногтей": {"price": 4000, "duration": 150}
    },
    "Педикюр": {
        "Гигиенический педикюр": {"price": 2500, "duration": 90},
        "Педикюр с гель-лаком": {"price": 3500, "duration": 120},
        "Smart-педикюр": {"price": 3200, "duration": 120},
        "Экспресс-педикюр": {"price": 1700, "duration": 60}
    },
    "SPA": {
        "Парафинотерапия": {"price": 600, "duration": 30},
        "SPA-уход": {"price": 1000, "duration": 40},
        "Массаж рук и стоп": {"price": 500, "duration": 20}
    }
}

class Booking(StatesGroup):
    category = State()
    service = State()
    month = State()
    date = State()
    time_block = State()
    time = State()
    client_name = State()
    client_phone = State()

class ScheduleState(StatesGroup):
    month = State()
# ================= КАЛЕНДАРЬ =================

MONTHS_RU = [
    "январь","февраль","март","апрель","май","июнь",
    "июль","август","сентябрь","октябрь","ноябрь","декабрь"
]

MONTHS_RU_GEN = [
    "января","февраля","марта","апреля","мая","июня",
    "июля","августа","сентября","октября","ноября","декабря"
]

def next_3_months():
    today = datetime.today()
    result = []
    for i in range(3):
        month = (today.month - 1 + i) % 12 + 1
        year = today.year + ((today.month - 1 + i) // 12)
        result.append((year, month))
    return result

def format_month(y, m):
    return f"{MONTHS_RU[m-1].capitalize()} {y}"

def format_date_ru(d):
    return f"{d.day} {MONTHS_RU_GEN[d.month-1]} {d.year}"

def dates_in_month(y, m):
    today = datetime.today().date()
    schedule = load_schedule()
    _, last = calendar.monthrange(y, m)
    result = []

    for day in range(1, last + 1):
        d = datetime(y, m, day).date()
        key = d.strftime("%Y-%m-%d")

        # Проверка отключённых мастером дней
        if key in schedule:
            if not schedule[key]:
                continue
        else:
            if d.weekday() not in WORK_DAYS:
                continue

        if d >= today:
            result.append(d)

    return result

# ================= ВРЕМЯ =================

def overlaps(a_start, a_end, b_start, b_end):
    return max(a_start, b_start) < min(a_end, b_end)

def generate_times(date_obj, duration):
    bookings = load_bookings()
    start_day = datetime.combine(date_obj, WORK_START)
    end_day = datetime.combine(date_obj, WORK_END) + timedelta(minutes=OVERTIME)

    current = start_day
    times = []

    while current + timedelta(minutes=duration) <= end_day:
        end_time = current + timedelta(minutes=duration)

        lunch_start = datetime.combine(date_obj, LUNCH_START)
        lunch_end = datetime.combine(date_obj, LUNCH_END)

        if overlaps(current, end_time, lunch_start, lunch_end):
            current = lunch_end
            continue

        conflict = False
        for b in bookings:
            if b["date"] == date_obj.strftime("%Y-%m-%d"):
                b_start = datetime.combine(date_obj, datetime.strptime(b["start"], "%H:%M").time())
                b_end = datetime.combine(date_obj, datetime.strptime(b["end"], "%H:%M").time())
                if overlaps(current, end_time, b_start, b_end):
                    conflict = True
                    break

        if not conflict:
            times.append(current.strftime("%H:%M"))

        current += timedelta(minutes=BUFFER)

    return times

def split_time_blocks(times):
    morning = []
    midday = []
    evening = []

    for t in times:
        hour = int(t.split(":")[0])
        if 9 <= hour < 12:
            morning.append(t)
        elif 12 <= hour < 15:
            midday.append(t)
        elif 15 <= hour <= 18:
            evening.append(t)

    return morning, midday, evening
# ================= МЕНЮ =================

def client_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💅 Записаться", callback_data="start")],
        [InlineKeyboardButton(text="📅 Мои записи", callback_data="my")]
    ])

def master_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📅 Все записи", callback_data="all")],
        [InlineKeyboardButton(text="📊 Статистика", callback_data="stats")],
        [InlineKeyboardButton(text="🗓 График работы", callback_data="schedule")]
    ])

@dp.message(CommandStart())
async def start(message: Message):
    if message.from_user.id == MASTER_ID:
        await message.answer("👩‍🎨 Панель мастера", reply_markup=master_menu())
    else:
        await message.answer("Добро пожаловать 💅", reply_markup=client_menu())

# ================= ЗАПИСЬ =================

@dp.callback_query(F.data == "start")
async def start_booking(callback: CallbackQuery, state: FSMContext):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=c, callback_data=f"cat|{c}")]
        for c in services
    ] + [[InlineKeyboardButton(text="⬅ Назад", callback_data="main")]])

    await state.set_state(Booking.category)
    await callback.message.edit_text("Выберите категорию:", reply_markup=kb)

@dp.callback_query(F.data == "main")
async def back_main(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    if callback.from_user.id == MASTER_ID:
        await callback.message.edit_text("👩‍🎨 Панель мастера", reply_markup=master_menu())
    else:
        await callback.message.edit_text("Главное меню", reply_markup=client_menu())

@dp.callback_query(F.data.startswith("cat|"))
async def choose_service(callback: CallbackQuery, state: FSMContext):
    category = callback.data.split("|")[1]
    await state.update_data(category=category)

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text=f"{s} — {services[category][s]['price']} ₽",
            callback_data=f"serv|{s}"
        )] for s in services[category]
    ] + [[InlineKeyboardButton(text="⬅ Назад", callback_data="start")]])

    await state.set_state(Booking.service)
    await callback.message.edit_text("Выберите услугу:", reply_markup=kb)

@dp.callback_query(F.data.startswith("serv|"))
async def choose_month(callback: CallbackQuery, state: FSMContext):
    service = callback.data.split("|")[1]
    await state.update_data(service=service)

    months = next_3_months()

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text=format_month(y, m),
            callback_data=f"month|{y}-{m}"
        )] for y, m in months
    ] + [[InlineKeyboardButton(text="⬅ Назад", callback_data="start")]])

    await state.set_state(Booking.month)
    await callback.message.edit_text("Выберите месяц:", reply_markup=kb)

@dp.callback_query(F.data.startswith("month|"))
async def choose_date(callback: CallbackQuery, state: FSMContext):
    y, m = callback.data.split("|")[1].split("-")
    y, m = int(y), int(m)

    dates = dates_in_month(y, m)

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text=format_date_ru(d),
            callback_data=f"date|{d.strftime('%Y-%m-%d')}"
        )] for d in dates
    ] + [[InlineKeyboardButton(text="⬅ Назад", callback_data="start")]])

    await state.set_state(Booking.date)
    await callback.message.edit_text("Выберите дату:", reply_markup=kb)
# ================= ВРЕМЯ =================

@dp.callback_query(F.data.startswith("date|"))
async def choose_time_block(callback: CallbackQuery, state: FSMContext):
    date_str = callback.data.split("|")[1]
    await state.update_data(date=date_str)

    data = await state.get_data()
    duration = services[data["category"]][data["service"]]["duration"]

    date_obj = datetime.strptime(date_str, "%Y-%m-%d").date()
    times = generate_times(date_obj, duration)

    if not times:
        await callback.answer("Нет свободного времени", show_alert=True)
        return

    morning, midday, evening = split_time_blocks(times)
    blocks = []

    if morning:
        blocks.append(("09:00–12:00", morning))
    if midday:
        blocks.append(("12:00–15:00", midday))
    if evening:
        blocks.append(("15:00–18:00", evening))

    if len(blocks) == 1:
        return await show_times(callback, state, blocks[0][1])

    buttons = [
        [InlineKeyboardButton(text=f"🕒 {label}", callback_data=f"block|{i}")]
        for i, (label, _) in enumerate(blocks)
    ] + [[InlineKeyboardButton(text="⬅ Назад", callback_data=f"date|{date_str}")]]

    await state.update_data(time_blocks=blocks)
    await state.set_state(Booking.time_block)

    await callback.message.edit_text(
        "Выберите промежуток времени:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons)
    )

@dp.callback_query(F.data.startswith("block|"))
async def handle_block(callback: CallbackQuery, state: FSMContext):
    index = int(callback.data.split("|")[1])
    data = await state.get_data()
    blocks = data["time_blocks"]
    return await show_times(callback, state, blocks[index][1])

async def show_times(callback, state, selected_times):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t, callback_data=f"time|{t}")]
        for t in selected_times
    ] + [[InlineKeyboardButton(text="⬅ Назад", callback_data="start")]])

    await state.set_state(Booking.time)
    await callback.message.edit_text("Выберите точное время:", reply_markup=kb)

# ================= ПОДТВЕРЖДЕНИЕ =================

@dp.callback_query(F.data.startswith("time|"))
async def confirm(callback: CallbackQuery, state: FSMContext):
    start_time = callback.data.split("|")[1]
    await state.update_data(start=start_time)

    data = await state.get_data()
    duration = services[data["category"]][data["service"]]["duration"]
    price = services[data["category"]][data["service"]]["price"]

    start_dt = datetime.strptime(start_time, "%H:%M")
    end_dt = start_dt + timedelta(minutes=duration)

    await state.set_state(Booking.client_name)

    await callback.message.edit_text(
        f"💅 {data['service']}\n"
        f"📅 {data['date']}\n"
        f"⏰ {start_time}–{end_dt.strftime('%H:%M')}\n"
        f"💰 {price} ₽\n\n"
        f"Введите ваше имя:"
    )

@dp.message(Booking.client_name)
async def get_client_name(message: Message, state: FSMContext):
    await state.update_data(client_name=message.text)
    await state.set_state(Booking.client_phone)
    await message.answer("Введите ваш номер телефона:")

@dp.message(Booking.client_phone)
async def get_client_phone(message: Message, state: FSMContext):
    data = await state.get_data()

    client_name = data["client_name"]
    phone = message.text

    duration = services[data["category"]][data["service"]]["duration"]
    price = services[data["category"]][data["service"]]["price"]

    start_dt = datetime.strptime(data["start"], "%H:%M")
    end_dt = start_dt + timedelta(minutes=duration)

    bookings = load_bookings()
    bookings.append({
        "user_id": message.from_user.id,
        "name": client_name,
        "phone": phone,
        "service": data["service"],
        "date": data["date"],
        "start": data["start"],
        "end": end_dt.strftime("%H:%M"),
        "price": price,
        "reminded": False
    })
    save_bookings(bookings)

    await state.clear()
    await message.answer("✅ Запись создана!", reply_markup=client_menu())
# ================= МОИ ЗАПИСИ КЛИЕНТА =================

@dp.callback_query(F.data == "my")
async def my_bookings(callback: CallbackQuery):
    user_id = callback.from_user.id
    bookings = load_bookings()
    user_bookings = [b for b in bookings if b["user_id"] == user_id]

    if not user_bookings:
        await callback.message.edit_text(
            "У вас нет записей.",
            reply_markup=client_menu()
        )
        return

    buttons = []
    text = "📅 Ваши записи:\n\n"

    for i, b in enumerate(user_bookings):
        text += (
            f"{i+1}. {b['service']}\n"
            f"{b['date']} {b['start']}\n\n"
        )

        buttons.append([
            InlineKeyboardButton(
                text=f"Открыть {i+1}",
                callback_data=f"view_client|{i}"
            )
        ])

    buttons.append([
        InlineKeyboardButton(text="⬅ Назад", callback_data="main")
    ])

    await callback.message.edit_text(
        text,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons)
    )

@dp.callback_query(F.data.startswith("view_client|"))
async def view_client_booking(callback: CallbackQuery):
    index = int(callback.data.split("|")[1])
    user_id = callback.from_user.id

    bookings = load_bookings()
    user_bookings = [b for b in bookings if b["user_id"] == user_id]

    if index >= len(user_bookings):
        return

    b = user_bookings[index]

    text = (
        f"💅 {b['service']}\n"
        f"📅 {b['date']}\n"
        f"⏰ {b['start']}–{b['end']}\n"
        f"👤 {b.get('name','')}\n"
        f"📞 {b.get('phone','')}\n"
        f"💰 {b['price']} ₽"
    )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="❌ Отменить запись",
            callback_data=f"cancel_client|{index}"
        )],
        [InlineKeyboardButton(text="⬅ Назад", callback_data="my")]
    ])

    await callback.message.edit_text(text, reply_markup=kb)

@dp.callback_query(F.data.startswith("cancel_client|"))
async def cancel_client_booking(callback: CallbackQuery):
    index = int(callback.data.split("|")[1])
    user_id = callback.from_user.id

    bookings = load_bookings()
    user_bookings = [b for b in bookings if b["user_id"] == user_id]

    if index >= len(user_bookings):
        return

    booking_to_remove = user_bookings[index]
    bookings.remove(booking_to_remove)
    save_bookings(bookings)

    await callback.answer("Запись отменена ✅")
    await my_bookings(callback)

# ================= МАСТЕР =================

@dp.callback_query(F.data == "all")
async def all_bookings(callback: CallbackQuery):
    if callback.from_user.id != MASTER_ID:
        return

    bookings = load_bookings()

    # Хронологическая сортировка
    bookings.sort(
        key=lambda b: datetime.strptime(
            f"{b['date']} {b['start']}",
            "%Y-%m-%d %H:%M"
        )
    )

    if not bookings:
        await callback.message.edit_text("Записей нет", reply_markup=master_menu())
        return

    text = "📅 Все записи:\n\n"
    for b in bookings:
        text += (
            f"💅 {b['service']}\n"
            f"📅 {b['date']}\n"
            f"⏰ {b['start']}–{b['end']}\n"
            f"{b.get('name','')} | {b.get('phone','')}\n"
            f"💰 {b['price']} ₽\n\n"
        )

    await callback.message.edit_text(text, reply_markup=master_menu())

@dp.callback_query(F.data == "stats")
async def stats(callback: CallbackQuery):
    if callback.from_user.id != MASTER_ID:
        return

    bookings = load_bookings()
    total_income = sum(b["price"] for b in bookings)
    total_count = len(bookings)

    await callback.message.edit_text(
        f"📊 Статистика\n\nВсего записей: {total_count}\nОбщий доход: {total_income} ₽",
        reply_markup=master_menu()
    )

# ================= ГРАФИК РАБОТЫ =================

@dp.callback_query(F.data == "schedule")
async def schedule_menu(callback: CallbackQuery):
    months = next_3_months()

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text=format_month(y, m),
            callback_data=f"schedule_month|{y}-{m}"
        )] for y, m in months
    ] + [[InlineKeyboardButton(text="⬅ Назад", callback_data="main")]])

    await callback.message.edit_text("Выберите месяц:", reply_markup=kb)

@dp.callback_query(F.data.startswith("schedule_month|"))
async def schedule_days(callback: CallbackQuery):
    y, m = callback.data.split("|")[1].split("-")
    y, m = int(y), int(m)

    schedule = load_schedule()
    _, last = calendar.monthrange(y, m)

    buttons = []

    for day in range(1, last + 1):
        d = datetime(y, m, day).date()
        key = d.strftime("%Y-%m-%d")

        if key in schedule:
            status = schedule[key]
        else:
            status = d.weekday() in WORK_DAYS

        icon = "✅" if status else "❌"

        buttons.append([
            InlineKeyboardButton(
                text=f"{icon} {format_date_ru(d)}",
                callback_data=f"toggle_day|{key}"
            )
        ])

    buttons.append([
        InlineKeyboardButton(text="⬅ Назад", callback_data="schedule")
    ])

    await callback.message.edit_text(
        "Управление графиком:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons)
    )

@dp.callback_query(F.data.startswith("toggle_day|"))
async def toggle_day(callback: CallbackQuery):
    date_key = callback.data.split("|")[1]
    schedule = load_schedule()

    current = schedule.get(date_key, None)

    if current is None:
        # если день стандартный рабочий → выключаем
        schedule[date_key] = False
    else:
        # если уже изменён → удаляем настройку (возвращаем к шаблону)
        del schedule[date_key]

    save_schedule(schedule)

    await callback.answer("Статус изменён ✅")
    await schedule_days(callback)

# ================= НАПОМИНАНИЯ =================

async def reminder_loop():
    while True:
        bookings = load_bookings()
        now = datetime.now()
        updated = False

        for b in bookings:
            if b.get("reminded"):
                continue

            booking_dt = datetime.strptime(
                f"{b['date']} {b['start']}",
                "%Y-%m-%d %H:%M"
            )

            diff = booking_dt - now

            if timedelta(hours=23, minutes=59) <= diff <= timedelta(hours=24, minutes=1):
                try:
                    await bot.send_message(
                        b["user_id"],
                        f"🔔 Напоминание!\n\n"
                        f"💅 {b['service']}\n"
                        f"📅 {b['date']}\n"
                        f"⏰ {b['start']}–{b['end']}\n"
                        f"💰 {b['price']} ₽"
                    )
                    b["reminded"] = True
                    updated = True
                except:
                    pass

        if updated:
            save_bookings(bookings)

        await asyncio.sleep(60)

# ================= ЗАПУСК =================

async def main():
    print("Бот запущен...")
    asyncio.create_task(reminder_loop())
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
# ================= WEB SERVER FOR RENDER =================

from fastapi import FastAPI
import uvicorn
import threading

app = FastAPI()

@app.get("/")
async def root():
    return {"status": "Bot is running"}

def run_web():
    uvicorn.run(app, host="0.0.0.0", port=10000)

async def main():
    print("Бот запущен...")

    threading.Thread(target=run_web).start()

    asyncio.create_task(reminder_loop())
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())