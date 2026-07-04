import asyncio
import os
import pandas as pd
from dotenv import load_dotenv

from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton, FSInputFile
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.filters import CommandStart
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties

import database as db

# Seyfdagi (.env) ma'lumotlarni o'qiymiz
load_dotenv()
TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = int(os.getenv("ADMIN_ID"))
CHANNEL_ID = os.getenv("CHANNEL_ID")

bot = Bot(token=TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()

# --- HOLATLAR (FSM - Botning vaqtinchalik xotirasi) ---
class UserState(StatesGroup):
    register = State()
    waiting_for_test = State()
    waiting_for_answers = State()

class AdminState(StatesGroup):
    add_test = State()
    delete_test = State()
    get_excel = State()

# --- TUGMALAR ---
def check_sub_btn():
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📢 Kanalga a'zo bo'lish", url=f"https://t.me/{CHANNEL_ID.replace('@', '')}")],
        [InlineKeyboardButton(text="🔄 Obunani tekshirish", callback_data="check_sub")]
    ])
    return keyboard

def user_main_menu():
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text="📚 Matematika (Test ishlash)")]], resize_keyboard=True)

def admin_main_menu():
    keyboard = ReplyKeyboardMarkup(keyboard=[
        [KeyboardButton(text="➕ Test qo'shish"), KeyboardButton(text="🗑 Testni o'chirish")],
        [KeyboardButton(text="📊 Natijalar (Excel)"), KeyboardButton(text="👤 Foydalanuvchilar soni")],
        [KeyboardButton(text="🚪 Adminlikdan chiqish")]
    ], resize_keyboard=True)
    return keyboard

# --- OBUNANI TEKSHIRISH FUNKSIYASI ---
async def is_subscribed(user_id):
    try:
        member = await bot.get_chat_member(chat_id=CHANNEL_ID, user_id=user_id)
        return member.status in ['member', 'administrator', 'creator']
    except:
        return False

# --- /START BUYRUG'I ---
@dp.message(CommandStart())
async def start_cmd(message: Message, state: FSMContext):
    await state.clear()
    user_id = message.from_user.id
    
    # Obunani tekshiramiz
    if not await is_subscribed(user_id):
        await message.answer("Botdan foydalanish uchun kanalimizga obuna bo'lishingiz kerak!", reply_markup=check_sub_btn())
        return

    # Admin bo'lsa
    if user_id == ADMIN_ID:
        await message.answer("Admin panelga xush kelibsiz!", reply_markup=admin_main_menu())
        return

    # Foydalanuvchi bazada bormi?
    user = await db.get_user(user_id)
    if not user:
        await message.answer("Salom! Botimizga xush kelibsiz. Iltimos, Ism va Familiyangizni kiriting (Masalan: Ali Valiyev):")
        await state.set_state(UserState.register)
    else:
        await message.answer(f"Qaytganingizdan xursandmiz, {user[0]}!", reply_markup=user_main_menu())

# Obuna tekshirish tugmasi bosilganda
@dp.callback_query(F.data == "check_sub")
async def check_sub_callback(call: CallbackQuery, state: FSMContext):
    if await is_subscribed(call.from_user.id):
        await call.message.delete()
        await start_cmd(call.message, state) # Obuna bo'lsa startni qayta chaqiramiz
    else:
        await call.answer("Hali kanalga obuna bo'lmagansiz!", show_alert=True)

# --- FOYDALANUVCHI RO'YXATDAN O'TISHI ---
@dp.message(UserState.register)
async def register_user(message: Message, state: FSMContext):
    ism_familiya = message.text
    await db.add_user(message.from_user.id, ism_familiya)
    await message.answer("Ro'yxatdan muvaffaqiyatli o'tdingiz!", reply_markup=user_main_menu())
    await state.clear()
    # --- TEST ISHLASH MANTIG'I ---
@dp.message(F.text == "📚 Matematika (Test ishlash)")
async def ask_test_code(message: Message, state: FSMContext):
    await message.answer("Test kodini yuboring (Yoki birato'la <b>Kod*Javoblar</b> shaklida yuboring):")
    await state.set_state(UserState.waiting_for_test)

@dp.message(UserState.waiting_for_test)
async def process_test_code(message: Message, state: FSMContext):
    text = message.text.upper()
    
    # Agar Kod*Javob yuborgan bo'lsa
    if "*" in text:
        kod, javoblar = text.split("*", 1)
        await check_answers(message, kod, javoblar, state)
        return

    # Faqat kod yuborgan bo'lsa
    test = await db.get_test(text)
    if not test:
        await message.answer("Bunday kodli test mavjud emas!")
        return
        
    await state.update_data(test_kod=text)
    await message.answer("Endi javoblaringizni yuboring (Masalan: ABCDABCD):")
    await state.set_state(UserState.waiting_for_answers)

@dp.message(UserState.waiting_for_answers)
async def process_answers(message: Message, state: FSMContext):
    data = await state.get_data()
    test_kod = data.get("test_kod")
    javoblar = message.text.upper()
    await check_answers(message, test_kod, javoblar, state)

# Javoblarni tekshiruvchi yordamchi funksiya
async def check_answers(message: Message, test_kod: str, javoblar: str, state: FSMContext):
    test = await db.get_test(test_kod)
    if not test:
        await message.answer("Bunday kodli test mavjud emas!")
        return

    kalitlar = test[0]
    
    # Uzunlikni tekshirish
    if len(javoblar) != len(kalitlar):
        await message.answer(f"Javoblar sonida xatolik bor!\nSavollar soni: {len(kalitlar)} ta.\nSizning javobingiz: {len(javoblar)} ta.\n<b>Qaytadan yuboring!</b>")
        # State ni o'zgartirmaymiz, foydalanuvchi to'g'rilab qayta yuborishi mumkin
        await state.update_data(test_kod=test_kod)
        await state.set_state(UserState.waiting_for_answers)
        return

    # Ballni hisoblash
    to_gri = sum(1 for k, j in zip(kalitlar, javoblar) if k == j)
    notogri = len(kalitlar) - to_gri
    foiz = round((to_gri / len(kalitlar)) * 100, 1)

    # Natijani bazaga yozish
    user = await db.get_user(message.from_user.id)
    ism_familiya = user[0] if user else "Noma'lum"
    await db.add_result(message.from_user.id, test_kod, ism_familiya, to_gri)

    # Dinamik o'rinni aniqlash
    orin = await db.get_rank(test_kod, to_gri)

    # Natijani chiqarish
    javob_text = (
        f"📊 <b>NATIJA (Test: {test_kod})</b>\n\n"
        f"👤 O'quvchi: {ism_familiya}\n"
        f"✅ To'g'ri javoblar: {to_gri} ta\n"
        f"❌ Noto'g'ri javoblar: {notogri} ta\n"
        f"📈 Foiz: {foiz}%\n"
        f"🏆 O'rin (Reyting): {orin}-o'rin"
    )
    await message.answer(javob_text, reply_markup=user_main_menu())
    await state.clear()


# ==========================================
# --- ADMIN PANEL MANTIG'I ---
# ==========================================

@dp.message(F.text == "➕ Test qo'shish", F.from_user.id == ADMIN_ID)
async def admin_add_test(message: Message, state: FSMContext):
    await message.answer("Testni quyidagi shaklda yuboring:\n<code>Kod*Kalitlar</code>\nMasalan: 105*ABCDABCD")
    await state.set_state(AdminState.add_test)

@dp.message(AdminState.add_test, F.from_user.id == ADMIN_ID)
async def admin_save_test(message: Message, state: FSMContext):
    try:
        kod, kalitlar = message.text.upper().split("*")
        await db.add_test(kod.strip(), kalitlar.strip())
        await message.answer(f"✅ Test muvaffaqiyatli saqlandi!\nKod: {kod}\nKalitlar: {kalitlar}")
    except ValueError:
        await message.answer("❌ Xato format! Iltimos, Kod*Kalitlar shaklida yuboring.")
    await state.clear()

@dp.message(F.text == "🗑 Testni o'chirish", F.from_user.id == ADMIN_ID)
async def admin_del_test_ask(message: Message, state: FSMContext):
    await message.answer("O'chirmoqchi bo'lgan test kodini yozing:")
    await state.set_state(AdminState.delete_test)
@dp.message(AdminState.delete_test, F.from_user.id == ADMIN_ID) 
async def admin_del_test_do(message: Message, state: FSMContext):
    kod = message.text.upper().strip()
    await db.delete_test(kod)
    await message.answer(f"🗑 {kod}-test va unga tegishli barcha natijalar o'chirib yuborildi.")
    await state.clear()

@dp.message(F.text == "📊 Natijalar (Excel)", F.from_user.id == ADMIN_ID)
async def admin_excel_ask(message: Message, state: FSMContext):
    await message.answer("Natijalarini olmoqchi bo'lgan test kodini yozing:")
    await state.set_state(AdminState.get_excel)

@dp.message(AdminState.get_excel, F.from_user.id == ADMIN_ID)
async def admin_excel_send(message: Message, state: FSMContext):
    test_kod = message.text.upper().strip()
    results = await db.get_test_results(test_kod)
    
    if not results:
        await message.answer("Bunday kodli test uchun hali natijalar yo'q yoki test mavjud emas.")
        await state.clear()
        return

    # Pandas orqali Excel yasaymiz
    df = pd.DataFrame(results, columns=['Ism Familiya', 'Ball'])
    df.insert(0, 'O\'rin', range(1, 1 + len(df))) # 1, 2, 3... qilib o'rin qo'shamiz
    
    file_name = f"natijalar_{test_kod}.xlsx"
    df.to_excel(file_name, index=False)
    
    file = FSInputFile(file_name)
    await message.answer_document(file, caption=f"{test_kod}-test reytingi")
    
    os.remove(file_name) # Faylni jo'natib bo'lgach, xotirani tozalash uchun o'chiramiz
    await state.clear()

@dp.message(F.text == "👤 Foydalanuvchilar soni", F.from_user.id == ADMIN_ID)
async def admin_users_count(message: Message):
    count = await db.get_all_users_count()
    await message.answer(f"👥 Botdagi jami foydalanuvchilar soni: {count} ta.")

@dp.message(F.text == "🚪 Adminlikdan chiqish", F.from_user.id == ADMIN_ID)
async def admin_exit(message: Message, state: FSMContext):
    await message.answer("Oddiy foydalanuvchi rejimiga o'tdingiz.", reply_markup=user_main_menu())

# --- BOTNI ISHGA TUSHIRISH ---
async def main():
    await db.init_db() # Bazani ishga tushiramiz
    print("Bot ishga tushdi...")
    await dp.start_polling(bot)

import asyncio
from aiohttp import web
from aiogram import Bot, Dispatcher

# ... botingizning boshqa kodlari ...

# Mana bu qismni qo'shing
async def web_server(request):
    return web.Response(text="Bot ishlayapti!")

app = web.Application()
app.add_routes([web.get('/', web_server)])

async def run_app():
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, '0.0.0.0', 8080)
    await site.start()

async def main():
    # ... bazani yaratish va boshqa sozlamalar ...
    
    # Serverni va botni bir vaqtda ishga tushiramiz
    await run_app()
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())