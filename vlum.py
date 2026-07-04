import asyncio
import random
import string
import aiohttp

from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import CommandStart
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties

BOT_TOKEN = "8623184817:AAEB22-kLIedXpq2FwU9JkR0vxmK74Lr0DQ"
CRYPTO_TOKEN = "565465:AAEtVcxPK4cysjoXKcp7yJB7NkDpy5OSqC7"

bot = Bot(
    token=BOT_TOKEN,
    default=DefaultBotProperties(parse_mode=ParseMode.HTML)
)

dp = Dispatcher()
API = "https://pay.crypt.bot/api"

users = {}
order_id = 1000000

# ===== Генерация =====
def gen_acc():
    return ''.join(random.choices(string.ascii_uppercase, k=8)) + ":" + \
           ''.join(random.choices(string.ascii_lowercase + string.digits, k=10))

def gen_bundle(n):
    return "\n".join(gen_acc() for _ in range(n))

def gen_order():
    global order_id
    order_id += 1
    return f"VL{order_id}"

def gen_code():
    return str(random.randint(1000, 9999))

# ===== Crypto =====
async def create_invoice(amount, desc):
    async with aiohttp.ClientSession() as s:
        headers = {"Crypto-Pay-API-Token": CRYPTO_TOKEN}
        data = {"asset": "USDT", "amount": amount, "description": desc}
        async with s.post(f"{API}/createInvoice", json=data, headers=headers) as r:
            return await r.json()

async def check_invoice(iid):
    async with aiohttp.ClientSession() as s:
        headers = {"Crypto-Pay-API-Token": CRYPTO_TOKEN}
        async with s.get(f"{API}/getInvoices?invoice_ids={iid}", headers=headers) as r:
            return await r.json()

# ===== UI =====
def main_menu():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🛒 Купить", callback_data="shop")],
        [
            InlineKeyboardButton(text="👤 Профиль", callback_data="profile"),
            InlineKeyboardButton(text="👥 Рефералы", callback_data="ref")
        ],
        [
            InlineKeyboardButton(text="🔥 Предложения", callback_data="deals"),
            InlineKeyboardButton(text="⚙️ Поддержка", callback_data="support")
        ]
    ])

def back(where="home"):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="← Назад", callback_data=where)]
    ])

async def edit(call, text, kb):
    try:
        await call.message.edit_text(text, reply_markup=kb)
    except:
        await call.message.answer(text, reply_markup=kb)

# ===== START =====
@dp.message(CommandStart())
async def start(message: Message):
    uid = message.from_user.id

    if uid not in users:
        users[uid] = {
            "balance": 0,
            "refs": 0,
            "ref": None,
            "total": 0
        }

    text = """<b>VLUM MARKET</b>

Аккаунты с мгновенной выдачей без ожиданий.

— автоматическая система  
— стабильная работа  
— оплата через CryptoBot  

Поддержка: @vIumick
Бот: @vIlum_market_bot

Выбери действие ниже 👇"""
    await message.answer(text, reply_markup=main_menu())

# ===== НОВЫЕ ПАКЕТЫ =====
packs = {
    "entry": (1, 8),
    "basic": (3, 24),
    "smart": (5, 40),
    "power": (10, 80),
    "legend": (20, 160)
}

def shop_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="Entry", callback_data="item_entry"),
            InlineKeyboardButton(text="Basic", callback_data="item_basic")
        ],
        [
            InlineKeyboardButton(text="Smart", callback_data="item_smart"),
            InlineKeyboardButton(text="Power", callback_data="item_power")
        ],
        [InlineKeyboardButton(text="Legend", callback_data="item_legend")],
        [InlineKeyboardButton(text="← Назад", callback_data="home")]
    ])

@dp.callback_query(F.data == "shop")
async def shop(call: CallbackQuery):
    text = """Выбор пакета:

Entry — быстрый доступ  
Basic — стандарт  
Smart — выгодный вариант  
Power — для объёма  
Legend — максимум

Чем больше пакет — тем ниже цена за аккаунт."""
    await edit(call, text, shop_kb())

# ===== ТОВАР (КАК В ONLY СТИЛЕ) =====
def item_kb(name):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💳 Купить", callback_data=f"pay_{name}")],
        [InlineKeyboardButton(text="← Назад", callback_data="shop")]
    ])

@dp.callback_query(F.data.startswith("item_"))
async def item(call: CallbackQuery):
    name = call.data.split("_")[1]
    count, price = packs[name]

    text = f"""📦 <b>Информация о товаре</b>

<b>├ Сервис:</b> Cash App  
<b>├ Количество:</b> {count} шт  
<b>╰ Стоимость:</b> ${price}

💡 После оплаты выдача происходит автоматически"""
    await edit(call, text, item_kb(name))

# ===== АКЦИИ =====
@dp.callback_query(F.data == "deals")
async def deals(call: CallbackQuery):
    text = """🔥 Предложения:

• Smart и выше → кешбек  
• Повторная покупка → бонус  
• Чем больше берёшь — тем выгоднее  

Следи за обновлениями."""
    await edit(call, text, back())

# ===== ОПЛАТА =====
@dp.callback_query(F.data.startswith("pay_"))
async def pay(call: CallbackQuery):
    name = call.data.split("_")[1]
    count, price = packs[name]

    invoice = await create_invoice(price, f"VLUM {name}")
    url = invoice["result"]["pay_url"]
    iid = invoice["result"]["invoice_id"]

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💳 Оплатить", url=url)],
        [InlineKeyboardButton(text="✅ Проверить оплату", callback_data=f"check_{iid}_{name}_{count}_{price}")],
        [InlineKeyboardButton(text="← Назад", callback_data="shop")]
    ])

    text = """💳 <b>Оплата заказа</b>

1. Нажми «Оплатить»  
2. Заверши оплату  
3. Нажми «Проверить оплату»  

После подтверждения ты сразу получишь аккаунты"""
    await edit(call, text, kb)

# ===== ПРОВЕРКА =====
@dp.callback_query(F.data.startswith("check_"))
async def check(call: CallbackQuery):
    _, iid, name, count, price = call.data.split("_")
    count = int(count)
    price = float(price)

    data = await check_invoice(iid)
    status = data["result"]["items"][0]["status"]

    if status == "paid":
        user = users[call.from_user.id]
        user["total"] += count

        order = gen_order()
        goods = gen_bundle(count)

        cashback = ""
        if count >= 5:
            cb = price * 0.05
            user["balance"] += cb
            cashback = f"\n💸 Кешбек: ${cb:.2f}"

        text = f"""✅ Заказ {order} выполнен

{goods}{cashback}

Спасибо за покупку."""
        await edit(call, text, back())
    else:
        await call.answer("Оплата не найдена", show_alert=True)

# ===== ПРОФИЛЬ =====
@dp.callback_query(F.data == "profile")
async def profile(call: CallbackQuery):
    u = call.from_user
    user = users[u.id]

    username = f"@{u.username}" if u.username else "—"

    text = f"""👤 Профиль

Имя: {u.first_name}  
Username: {username}  
ID: {u.id}

Баланс: ${user['balance']:.2f}  
Куплено: {user['total']}  
Рефералы: {user['refs']}"""
    await edit(call, text, back())

# ===== РЕФ =====
@dp.callback_query(F.data == "ref")
async def ref(call: CallbackQuery):
    uid = call.from_user.id
    user = users[uid]

    link = f"https://t.me/vIlum_market_bot?start={uid}"

    text = f"""👥 Реферальная система

10% с покупок приглашённых

Друзей: {user['refs']}  
Баланс: ${user['balance']:.2f}

{link}"""
    await edit(call, text, back())

# ===== SUPPORT =====
@dp.callback_query(F.data == "support")
async def support(call: CallbackQuery):
    code = gen_code()
    await edit(call, f"⚙️ Поддержка\nКод: {code}\nМенеджер: @vIumik", back())

# ===== HOME =====
@dp.callback_query(F.data == "home")
async def home(call: CallbackQuery):
    await edit(call, "Главное меню", main_menu())

# ===== RUN =====
async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())