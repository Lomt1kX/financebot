import asyncio
import json
import os
import sys
from datetime import datetime, timedelta, date
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import Message, ReplyKeyboardMarkup, KeyboardButton
from aiohttp import web

API_TOKEN = os.getenv("BOT_TOKEN")
DEADLINE = date(2026, 9, 30)

bot = Bot(token=API_TOKEN)
dp = Dispatcher()

# ---------- Хранилища данных ----------
def load_json(filename):
    if os.path.exists(filename):
        with open(filename, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

def save_json(filename, data):
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def get_user_data(user_id):
    data = load_json("debts.json")
    return data.get(str(user_id), {"debts": [], "history": []})

def set_user_data(user_id, user_data):
    data = load_json("debts.json")
    data[str(user_id)] = user_data
    save_json("debts.json", data)

def get_shifts(user_id):
    data = load_json("shifts.json")
    return data.get(str(user_id), [])

def set_shifts(user_id, shifts):
    data = load_json("shifts.json")
    data[str(user_id)] = shifts
    save_json("shifts.json", data)

def get_taxes(user_id):
    data = load_json("taxes.json")
    return data.get(str(user_id), {"incomes": [], "payments": []})

def set_taxes(user_id, taxes):
    data = load_json("taxes.json")
    data[str(user_id)] = taxes
    save_json("taxes.json", data)

def get_finish(user_id):
    data = load_json("finish.json")
    return data.get(str(user_id), {"total_debt": 0, "paid": 0})

def set_finish(user_id, finish):
    data = load_json("finish.json")
    data[str(user_id)] = finish
    save_json("finish.json", data)

# ---------- Главное меню ----------
main_kb = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="💸 Долговая яма"), KeyboardButton(text="🏭 Сменщик WB")],
        [KeyboardButton(text="🧾 Налогович"), KeyboardButton(text="🎯 Финиш 2026")],
    ],
    resize_keyboard=True
)

@dp.message(Command("start"))
async def start_cmd(msg: Message):
    await msg.answer(
        "Привет, Илья! Выбери раздел:\n\n"
        "💸 Долговая яма — учёт и погашение долгов\n"
        "🏭 Сменщик WB — подсчёт чистого дохода со смен\n"
        "🧾 Налогович — контроль налогов самозанятого\n"
        "🎯 Финиш 2026 — прогресс до 30.09.2026",
        reply_markup=main_kb
    )

# ==================== 💸 ДОЛГОВАЯ ЯМА ====================
debts_kb = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="📋 Мои долги"), KeyboardButton(text="➕ Добавить долг")],
        [KeyboardButton(text="💳 Внести платёж"), KeyboardButton(text="📊 Прогресс")],
        [KeyboardButton(text="❄️ Стратегия"), KeyboardButton(text="🔙 Главное меню")],
    ],
    resize_keyboard=True
)

@dp.message(F.text == "💸 Долговая яма")
async def debts_menu(msg: Message):
    await msg.answer("💸 Управление долгами. Что делаем?", reply_markup=debts_kb)

@dp.message(F.text == "📋 Мои долги")
async def debts_list(msg: Message):
    user_data = get_user_data(msg.from_user.id)
    if not user_data["debts"]:
        await msg.answer("Долгов пока нет. Добавь через кнопку «➕ Добавить долг»")
        return
    text = "📋 Твои долги:\n"
    for d in user_data["debts"]:
        progress = (1 - d["remaining"] / d["total"]) * 100 if d["total"] > 0 else 100
        text += f"▸ {d['name']}: {d['remaining']:.0f} из {d['total']:.0f} ₽ ({progress:.1f}%)\n"
    await msg.answer(text)

@dp.message(F.text == "➕ Добавить долг")
async def debts_add_prompt(msg: Message):
    await msg.answer(
        "Отправь данные в формате:\n"
        "`Имя Сумма МинПлатёж`\n\n"
        "Например: `Кредитка1 126000 4000`",
        parse_mode="Markdown"
    )

@dp.message(F.text.regexp(r"^[А-Яа-яA-Za-z0-9 ]+ \d+ \d+$"))
async def debts_add_execute(msg: Message):
    parts = msg.text.rsplit(" ", 2)
    name = parts[0].strip()
    total = float(parts[1])
    min_pay = float(parts[2])

    user_data = get_user_data(msg.from_user.id)
    user_data["debts"].append({
        "name": name,
        "total": total,
        "remaining": total,
        "min_payment": min_pay,
        "start_date": datetime.now().isoformat()
    })
    set_user_data(msg.from_user.id, user_data)
    await msg.answer(f"✅ Долг «{name}» на {total:.0f} ₽ добавлен. Мин. платёж: {min_pay:.0f} ₽")

@dp.message(F.text == "💳 Внести платёж")
async def debts_pay_prompt(msg: Message):
    await msg.answer("Отправь: `ИмяДолга Сумма`\nПример: `Кредитка1 5000`", parse_mode="Markdown")

@dp.message(F.text.regexp(r"^.+ \d+$"))
async def debts_pay_execute(msg: Message):
    parts = msg.text.rsplit(" ", 1)
    name = parts[0].strip()
    amount = float(parts[1])

    user_data = get_user_data(msg.from_user.id)
    for d in user_data["debts"]:
        if d["name"].lower() == name.lower():
            if amount > d["remaining"]:
                amount = d["remaining"]
            d["remaining"] -= amount
            user_data["history"].append({
                "debt": name,
                "amount": amount,
                "date": datetime.now().isoformat()
            })
            set_user_data(msg.from_user.id, user_data)
            await msg.answer(f"✅ Платёж {amount:.0f} ₽. Осталось: {d['remaining']:.0f} ₽")
            return
    await msg.answer(f"Долг «{name}» не найден")

@dp.message(F.text == "📊 Прогресс")
async def debts_progress(msg: Message):
    user_data = get_user_data(msg.from_user.id)
    if not user_data["debts"]:
        await msg.answer("Нет долгов")
        return
    total_all = sum(d["total"] for d in user_data["debts"])
    remaining_all = sum(d["remaining"] for d in user_data["debts"])
    paid = total_all - remaining_all
    percent = (paid / total_all * 100) if total_all > 0 else 0

    now = datetime.now()
    forecast = "Нет данных для прогноза"
    if user_data["history"]:
        first_payment = datetime.fromisoformat(user_data["history"][0]["date"])
        days_passed = (now - first_payment).days or 1
        total_paid = sum(h["amount"] for h in user_data["history"])
        daily_avg = total_paid / days_passed
        if daily_avg > 0:
            days_left = remaining_all / daily_avg
            finish_date = now + timedelta(days=days_left)
            forecast = f"📅 Прогноз закрытия: {finish_date.strftime('%d.%m.%Y')} (темп {daily_avg:.0f} ₽/день)"

    await msg.answer(
        f"📊 Общий долг: {total_all:.0f} ₽\n"
        f"✅ Погашено: {paid:.0f} ₽ ({percent:.1f}%)\n"
        f"⚠️ Осталось: {remaining_all:.0f} ₽\n{forecast}"
    )

@dp.message(F.text == "❄️ Стратегия")
async def debts_strategy(msg: Message):
    user_data = get_user_data(msg.from_user.id)
    if not user_data["debts"]:
        await msg.answer("Нет долгов")
        return
    sorted_debts = sorted(user_data["debts"], key=lambda d: d["remaining"])
    text = "❄️ Снежный ком (от малого к большому):\n"
    for i, d in enumerate(sorted_debts, 1):
        text += f"{i}. {d['name']} — {d['remaining']:.0f} ₽\n"
    await msg.answer(text)

# ==================== 🏭 СМЕНЩИК WB ====================
shifts_kb = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="🔄 Записать смену"), KeyboardButton(text="📈 Статистика")],
        [KeyboardButton(text="🔮 Прогноз"), KeyboardButton(text="🔙 Главное меню")],
    ],
    resize_keyboard=True
)

@dp.message(F.text == "🏭 Сменщик WB")
async def shifts_menu(msg: Message):
    await msg.answer("🏭 Учёт смен Wildberries. Выбери действие:", reply_markup=shifts_kb)

@dp.message(F.text == "🔄 Записать смену")
async def shift_add_prompt(msg: Message):
    await msg.answer(
        "Отправь: `Доход [Штрафы]`\n"
        "Если не указать штрафы, автоматически вычтется 14%\n"
        "Пример: `11000 1500`",
        parse_mode="Markdown"
    )

@dp.message(F.text.regexp(r"^\d+ \d+$"))
async def shift_add_with_penalty(msg: Message):
    parts = msg.text.split()
    gross = float(parts[0])
    penalty = float(parts[1])
    net = gross - penalty
    shifts = get_shifts(msg.from_user.id)
    shifts.append({
        "date": datetime.now().isoformat(),
        "gross": gross,
        "penalty": penalty,
        "net": net
    })
    set_shifts(msg.from_user.id, shifts)
    await msg.answer(f"✅ Чистый доход: {net:.0f} ₽ (штрафы: {penalty:.0f} ₽)")

@dp.message(F.text.regexp(r"^\d+$"))
async def shift_add_no_penalty(msg: Message):
    gross = float(msg.text)
    penalty = gross * 0.14
    net = gross - penalty
    shifts = get_shifts(msg.from_user.id)
    shifts.append({
        "date": datetime.now().isoformat(),
        "gross": gross,
        "penalty": penalty,
        "net": net
    })
    set_shifts(msg.from_user.id, shifts)
    await msg.answer(f"✅ Чистый доход: {net:.0f} ₽ (штраф 14%: {penalty:.0f} ₽)")

@dp.message(F.text == "📈 Статистика")
async def shifts_stats(msg: Message):
    shifts = get_shifts(msg.from_user.id)
    if not shifts:
        await msg.answer("Нет смен")
        return
    now = datetime.now()
    week_ago = now - timedelta(days=7)
    recent = [s for s in shifts if datetime.fromisoformat(s["date"]) >= week_ago]
    if not recent:
        recent = shifts
    total_net = sum(s["net"] for s in recent)
    total_gross = sum(s["gross"] for s in recent)
    avg_net = total_net / len(recent) if recent else 0
    await msg.answer(
        f"📊 За последние 7 дней:\n"
        f"Смен: {len(recent)}\n"
        f"Грязными: {total_gross:.0f} ₽\n"
        f"Чистыми: {total_net:.0f} ₽\n"
        f"Средняя чистая: {avg_net:.0f} ₽"
    )

@dp.message(F.text == "🔮 Прогноз")
async def shifts_forecast(msg: Message):
    shifts = get_shifts(msg.from_user.id)
    if not shifts:
        await msg.answer("Нет данных")
        return
    now = datetime.now()
    month_ago = now - timedelta(days=30)
    recent = [s for s in shifts if datetime.fromisoformat(s["date"]) >= month_ago] or shifts
    avg_net = sum(s["net"] for s in recent) / len(recent)
    monthly = avg_net * 22
    await msg.answer(f"🔮 Прогноз на месяц (22 смены): ~{monthly:.0f} ₽ чистого дохода")

# ==================== 🧾 НАЛОГОВИЧ ====================
taxes_kb = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="💰 Доход"), KeyboardButton(text="💸 Налог к уплате")],
        [KeyboardButton(text="✅ Оплатил налог"), KeyboardButton(text="🔙 Главное меню")],
    ],
    resize_keyboard=True
)

@dp.message(F.text == "🧾 Налогович")
async def taxes_menu(msg: Message):
    await msg.answer("🧾 Налогович. Что делаем?", reply_markup=taxes_kb)

@dp.message(F.text == "💰 Доход")
async def tax_income_prompt(msg: Message):
    await msg.answer("Отправь сумму дохода (одно число). Например: `11000`")

@dp.message(lambda m: m.text.isdigit() and float(m.text) > 0)
async def tax_income_execute(msg: Message):
    amount = float(msg.text)
    tax = amount * 0.06
    taxes = get_taxes(msg.from_user.id)
    taxes["incomes"].append({
        "date": datetime.now().isoformat(),
        "amount": amount,
        "tax": tax
    })
    set_taxes(msg.from_user.id, taxes)
    await msg.answer(f"✅ Доход {amount:.0f} ₽ записан. Налог 6%: {tax:.2f} ₽")

@dp.message(F.text == "💸 Налог к уплате")
async def tax_show(msg: Message):
    taxes = get_taxes(msg.from_user.id)
    now = datetime.now()
    month = now.strftime("%Y-%m")
    month_incomes = [i for i in taxes["incomes"] if i["date"].startswith(month)]
    total_tax = sum(i["tax"] for i in month_incomes)
    paid = any(p["month"] == month for p in taxes["payments"])
    status = "✅ Уплачен" if paid else "❌ Не уплачен"
    await msg.answer(
        f"📅 {month}\n"
        f"Доход: {sum(i['amount'] for i in month_incomes):.0f} ₽\n"
        f"Налог: {total_tax:.2f} ₽\n"
        f"Статус: {status}"
    )

@dp.message(F.text == "✅ Оплатил налог")
async def tax_paid(msg: Message):
    taxes = get_taxes(msg.from_user.id)
    month = datetime.now().strftime("%Y-%m")
    for p in taxes["payments"]:
        if p["month"] == month:
            await msg.answer("Уже отмечено")
            return
    taxes["payments"].append({"month": month, "paid_at": datetime.now().isoformat()})
    set_taxes(msg.from_user.id, taxes)
    await msg.answer(f"✅ Налог за {month} уплачен!")

# ==================== 🎯 ФИНИШ 2026 ====================
finish_kb = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="🎯 Установить цель"), KeyboardButton(text="💳 Платёж")],
        [KeyboardButton(text="📊 Статус"), KeyboardButton(text="📆 Дневная норма")],
        [KeyboardButton(text="🔙 Главное меню")],
    ],
    resize_keyboard=True
)

@dp.message(F.text == "🎯 Финиш 2026")
async def finish_menu(msg: Message):
    await msg.answer("🎯 Путь к свободе 30.09.2026", reply_markup=finish_kb)

@dp.message(F.text == "🎯 Установить цель")
async def finish_set_prompt(msg: Message):
    await msg.answer("Отправь общую сумму долга. Например: `678000`")

@dp.message(F.text == "💳 Платёж")
async def finish_pay_prompt(msg: Message):
    await msg.answer("Отправь сумму, которую погасил. Например: `15000`")

@dp.message(F.text == "📊 Статус")
async def finish_status(msg: Message):
    finish = get_finish(msg.from_user.id)
    if finish["total_debt"] == 0:
        await msg.answer("Сначала установи цель")
        return
    total = finish["total_debt"]
    paid = finish["paid"]
    remaining = total - paid
    percent = (paid / total * 100)
    today = date.today()
    days_left = (DEADLINE - today).days

    filled = int(percent / 5)
    bar = "▓" * filled + "░" * (20 - filled)

    await msg.answer(
        f"🎯 ФИНИШ 30.09.2026\n"
        f"[{bar}] {percent:.1f}%\n"
        f"💸 Всего: {total:.0f} ₽\n"
        f"✅ Погашено: {paid:.0f} ₽\n"
        f"⚠️ Осталось: {remaining:.0f} ₽\n"
        f"📅 Дней: {days_left}"
    )

@dp.message(F.text == "📆 Дневная норма")
async def finish_daily(msg: Message):
    finish = get_finish(msg.from_user.id)
    if finish["total_debt"] == 0:
        await msg.answer("Сначала установи цель")
        return
    remaining = finish["total_debt"] - finish["paid"]
    days_left = (DEADLINE - date.today()).days
    if days_left <= 0:
        await msg.answer("Дедлайн наступил!")
        return
    daily = remaining / days_left
    await msg.answer(f"📆 Чтобы успеть, плати ~{daily:.0f} ₽/день\nОсталось дней: {days_left}")

@dp.message(lambda m: m.text.isdigit() and float(m.text) > 0)
async def finish_pay_execute(msg: Message):
    finish = get_finish(msg.from_user.id)
    if finish["total_debt"] == 0:
        finish["total_debt"] = float(msg.text)
        set_finish(msg.from_user.id, finish)
        await msg.answer(f"✅ Цель: {finish['total_debt']:.0f} ₽")
    else:
        amount = float(msg.text)
        finish["paid"] += amount
        if finish["paid"] > finish["total_debt"]:
            finish["paid"] = finish["total_debt"]
        set_finish(msg.from_user.id, finish)
        await msg.answer(f"✅ +{amount:.0f} ₽. Всего погашено: {finish['paid']:.0f} ₽")

@dp.message(F.text == "🔙 Главное меню")
async def back_to_main(msg: Message):
    await msg.answer("Главное меню", reply_markup=main_kb)

# ---------- Веб-сервер для Render ----------
async def health_check(request):
    return web.Response(text="OK")

async def run_web_server():
    app = web.Application()
    app.router.add_get("/", health_check)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", 8080)
    await site.start()
    print("Web server started on port 8080")

async def main():
    # Запускаем веб-сервер как asyncio-задачу (не в потоке!)
    asyncio.create_task(run_web_server())
    # Запускаем бота
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
