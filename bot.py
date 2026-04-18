import asyncio
import logging
import sqlite3
import sys
import os
import subprocess
import signal
import json
from datetime import datetime
from aiogram import Bot, Dispatcher, types, F
from aiogram.client.default import DefaultBotProperties
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton
from telethon import TelegramClient, events
from telethon.sessions import StringSession

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# ==================================================================================
# CONFIGURATION SECTION
# ==================================================================================
API_TOKEN = os.getenv('API_TOKEN', '8660518781:AAGlXi58zm5BWt3tssZ7ui4rh243s5AfP70')
ADMIN_ID = int(os.getenv('ADMIN_ID', '7294172618'))
SECONDARY_ADMIN_ID = int(os.getenv('SECONDARY_ADMIN_ID', '7931109296'))
API_ID = int(os.getenv('API_ID', '34665549'))
API_HASH = os.getenv('API_HASH', '9b8c814bdbeddcb2855773c5be6b5492')
TARGET_BOT = os.getenv('TARGET_BOT', '@ResetFluoriteKeys_Bot')
DRIP_RESET_BOT = os.getenv('DRIP_RESET_BOT', '@ResetDrip_bot')
CONTACT_USERNAME = os.getenv('CONTACT_USERNAME', '@DRIFTxCHEAT')
SESSION_STRING = os.getenv('SESSION_STRING', '1BJWap1sBu3kflzZtnI4OK-5tyomqWPHtXwuWVKDCYerMxkQ7nYbtbw_HHXyIDNAj-_u2GZhBm4j_CyCVaZ7RN3R9rwjSCg9GzfhBPDNIgHOKpQuJ-B2qUoZxz1Q2XzMsUyk7APvm2yDJHnLZC5iwOBanKz2BPxxlV0tQx1oohvvGKsUHyCmmjZH4zxF7sCCjG-wcPMhNchA3rYfzHNsQkZYWB_fsjbANQgTjSzLQMqOqvpvhRxxUAL0_DFJYflIBiffZqR2R2qZdHUphfCD1OqEAS9vt-6parWqTJI4pdLzrz-49CH45DmvHaoPOhEmUvbdyS7F19djqjxAz6DZOERpv8fIrFzU=')

IS_SECONDARY = os.getenv('IS_SECONDARY', 'False') == 'True'
DB_NAME = os.getenv('DB_NAME', 'bot_data.db')
SESSION_NAME = os.getenv('BOT_SESSION_NAME', 'bot_session')

PURCHASE_CONTACT_MSG = f"**To purchase, please contact us:**\n{CONTACT_USERNAME}"

# ==================================================================================
# DATABASE INITIALIZATION
# ==================================================================================
def init_db():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()

    cursor.execute('''CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        authorized INTEGER DEFAULT 0,
        username TEXT,
        used_login TEXT,
        balance REAL DEFAULT 0.0
    )''')

    cursor.execute("PRAGMA table_info(users)")
    columns = [c[1] for c in cursor.fetchall()]
    if 'username' not in columns:
        cursor.execute("ALTER TABLE users ADD COLUMN username TEXT")
    if 'used_login' not in columns:
        cursor.execute("ALTER TABLE users ADD COLUMN used_login TEXT")
    if 'balance' not in columns:
        cursor.execute("ALTER TABLE users ADD COLUMN balance REAL DEFAULT 0.0")

    cursor.execute('''CREATE TABLE IF NOT EXISTS accounts (login TEXT PRIMARY KEY, password TEXT, created_by INTEGER)''')
    cursor.execute("PRAGMA table_info(accounts)")
    columns = [c[1] for c in cursor.fetchall()]
    if 'created_by' not in columns:
        cursor.execute("ALTER TABLE accounts ADD COLUMN created_by INTEGER")

    cursor.execute('''CREATE TABLE IF NOT EXISTS sub_admins (user_id INTEGER PRIMARY KEY)''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS banned_users (user_id INTEGER PRIMARY KEY)''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS sub_admin_permissions (
        user_id INTEGER PRIMARY KEY,
        can_add_account INTEGER DEFAULT 1,
        can_manage_accounts INTEGER DEFAULT 1,
        can_add_sub_admin INTEGER DEFAULT 0,
        can_remove_sub_admin INTEGER DEFAULT 0,
        can_delete_users INTEGER DEFAULT 0,
        can_ban_users INTEGER DEFAULT 0,
        can_list_sub_admins INTEGER DEFAULT 0
    )''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS stock (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        product_key TEXT,
        duration_key TEXT,
        key_code TEXT
    )''')

    cursor.execute("PRAGMA table_info(stock)")
    columns = [c[1] for c in cursor.fetchall()]
    if 'key_code' not in columns:
        cursor.execute("ALTER TABLE stock ADD COLUMN key_code TEXT")
    if 'product_key' not in columns:
        cursor.execute("ALTER TABLE stock ADD COLUMN product_key TEXT")
    if 'duration_key' not in columns:
        cursor.execute("ALTER TABLE stock ADD COLUMN duration_key TEXT")

    cursor.execute('''CREATE TABLE IF NOT EXISTS purchase_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        product_name TEXT,
        price REAL,
        key_code TEXT,
        timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
    )''')

    cursor.execute("PRAGMA table_info(purchase_history)")
    columns = [c[1] for c in cursor.fetchall()]
    if 'key_code' not in columns:
        cursor.execute("ALTER TABLE purchase_history ADD COLUMN key_code TEXT")
    if 'product_name' not in columns:
        cursor.execute("ALTER TABLE purchase_history ADD COLUMN product_name TEXT")

    cursor.execute('''CREATE TABLE IF NOT EXISTS deposit_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        amount REAL,
        timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
    )''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS secondary_bots (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        token TEXT UNIQUE,
        api_id INTEGER,
        api_hash TEXT,
        admin_id INTEGER,
        target_bot TEXT,
        contact_username TEXT,
        status TEXT DEFAULT 'stopped'
    )''')

    conn.commit()
    conn.close()

init_db()

bot = Bot(token=API_TOKEN, default=DefaultBotProperties(parse_mode="Markdown"))
dp = Dispatcher()

# ==================================================================================
# FSM STATES
# ==================================================================================
class LoginStates(StatesGroup):
    waiting_for_credentials = State()

class DripStates(StatesGroup):
    waiting_for_drip_code = State()
    waiting_for_file = State()

class AdminStates(StatesGroup):
    waiting_for_acc_details = State()
    waiting_for_sub_admin_id = State()
    waiting_for_sub_admin_to_remove = State()
    waiting_for_admin_id_to_manage_perms = State()
    waiting_for_user_id_to_delete = State()
    waiting_for_user_id_to_ban = State()
    waiting_for_add_balance_id = State()
    waiting_for_add_balance_amount = State()
    waiting_for_sub_balance_id = State()
    waiting_for_sub_balance_amount = State()
    waiting_for_stock_code = State()
    waiting_for_stock_duration = State()
    waiting_for_bot_token = State()
    waiting_for_bot_admin_id = State()
    waiting_for_bot_target = State()
    waiting_for_bot_contact = State()
    waiting_for_terminal_input = State()

# ==================================================================================
# PRODUCT DEFINITIONS
# ==================================================================================
PRODUCTS = {
    "FLOURITE": {
        "name": "FLOURITE",
        "key_type": "BUY KEY 🔑 ( IOS )",
        "prices": {
            "1":  {"days": 1,  "price": 4.00},
            "7":  {"days": 7,  "price": 12.00},
            "30": {"days": 30, "price": 22.00},
        }
    }
}

# ==================================================================================
# HELPER FUNCTIONS
# ==================================================================================
def is_sub_admin(user_id):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM sub_admins WHERE user_id = ?", (user_id,))
    result = cursor.fetchone()
    conn.close()
    return result is not None

def add_sub_admin(user_id):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("INSERT OR IGNORE INTO sub_admins (user_id) VALUES (?)", (user_id,))
    conn.commit()
    conn.close()

AVAILABLE_PERMISSIONS = {
    "can_add_account":    "➕ Add New Account",
    "can_manage_accounts":"🗑️ Manage Accounts",
    "can_add_sub_admin":  "👑 Add Sub-Admins",
    "can_remove_sub_admin":"🗑️ Remove Sub-Admin",
    "can_list_sub_admins":"📜 Sub-Admin List",
    "can_delete_users":   "🗑️ Delete Users",
    "can_ban_users":      "🚫 Ban/Unban Users"
}

def get_admin_permissions(user_id):
    if user_id in (ADMIN_ID, SECONDARY_ADMIN_ID):
        return {p: 1 for p in AVAILABLE_PERMISSIONS}
    if is_sub_admin(user_id):
        perms = {p: 0 for p in AVAILABLE_PERMISSIONS}
        perms["can_add_account"] = 1
        perms["can_manage_accounts"] = 1
        return perms
    return {p: 0 for p in AVAILABLE_PERMISSIONS}

def has_permission(user_id, permission_name):
    if user_id in (ADMIN_ID, SECONDARY_ADMIN_ID):
        return True
    if not is_sub_admin(user_id):
        return False
    return permission_name in ("can_add_account", "can_manage_accounts")

def is_banned(user_id):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM banned_users WHERE user_id = ?", (user_id,))
    result = cursor.fetchone()
    conn.close()
    return result is not None

def ban_user(user_id):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("INSERT OR IGNORE INTO banned_users (user_id) VALUES (?)", (user_id,))
    conn.commit()
    conn.close()

def unban_user(user_id):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM banned_users WHERE user_id = ?", (user_id,))
    conn.commit()
    conn.close()

def remove_sub_admin(user_id):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM sub_admins WHERE user_id = ?", (user_id,))
    cursor.execute("DELETE FROM sub_admin_permissions WHERE user_id = ?", (user_id,))
    if user_id not in (ADMIN_ID, SECONDARY_ADMIN_ID):
        cursor.execute("DELETE FROM accounts WHERE created_by = ?", (user_id,))
    cursor.execute("UPDATE users SET authorized = 0, used_login = NULL WHERE user_id = ?", (user_id,))
    conn.commit()
    conn.close()

def get_all_sub_admins():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT user_id FROM sub_admins")
    admins = [row[0] for row in cursor.fetchall()]
    conn.close()
    return [a for a in admins if a != ADMIN_ID]

def is_authorized(user_id):
    if user_id in (ADMIN_ID, SECONDARY_ADMIN_ID) or is_sub_admin(user_id):
        return True
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT u.authorized FROM users u
        JOIN accounts a ON u.used_login = a.login
        WHERE u.user_id = ? AND u.authorized = 1
    """, (user_id,))
    result = cursor.fetchone()
    conn.close()
    return result is not None

def register_user(user_id, username):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("INSERT OR IGNORE INTO users (user_id, authorized, username) VALUES (?, 0, ?)", (user_id, username))
    conn.commit()
    conn.close()

def get_username(user_id):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT username FROM users WHERE user_id = ?", (user_id,))
    result = cursor.fetchone()
    conn.close()
    return result[0] if result else "N/A"

def authorize_user(user_id, login):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET authorized = 1, used_login = ? WHERE user_id = ?", (login, user_id))
    conn.commit()
    conn.close()

def logout_user(user_id):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET authorized = 0, used_login = NULL WHERE user_id = ?", (user_id,))
    conn.commit()
    conn.close()

def check_credentials(login, password):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM accounts WHERE login = ? AND password = ?", (login, password))
    result = cursor.fetchone()
    conn.close()
    return result is not None

def add_account(login, password, created_by):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("INSERT OR REPLACE INTO accounts (login, password, created_by) VALUES (?, ?, ?)", (login, password, created_by))
    conn.commit()
    conn.close()

def get_all_accounts(user_id):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    if user_id == ADMIN_ID:
        cursor.execute("SELECT login, password FROM accounts")
    else:
        cursor.execute("SELECT login, password FROM accounts WHERE created_by = ?", (user_id,))
    accounts = cursor.fetchall()
    conn.close()
    return accounts

def delete_account(login, user_id):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    if user_id == ADMIN_ID:
        cursor.execute("DELETE FROM accounts WHERE login = ?", (login,))
    else:
        cursor.execute("DELETE FROM accounts WHERE login = ? AND created_by = ?", (login, user_id))
    conn.commit()
    conn.close()

def get_user_data(user_id):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT used_login, balance FROM users WHERE user_id = ?", (user_id,))
    result = cursor.fetchone()
    conn.close()
    return result if result else ("N/A", 0.0)

def update_balance(user_id, amount):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, user_id))
    if amount > 0:
        cursor.execute("INSERT INTO deposit_history (user_id, amount) VALUES (?, ?)", (user_id, amount))
    conn.commit()
    conn.close()

def add_stock(product, duration, key):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("INSERT INTO stock (product_key, duration_key, key_code) VALUES (?, ?, ?)", (product, duration, key))
    conn.commit()
    conn.close()

def get_stock_count(product, duration):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM stock WHERE product_key = ? AND duration_key = ?", (product, duration))
    count = cursor.fetchone()[0]
    conn.close()
    return count

def get_key_from_stock(product, duration):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT id, key_code FROM stock WHERE product_key = ? AND duration_key = ? LIMIT 1", (product, duration))
    result = cursor.fetchone()
    if result:
        cursor.execute("DELETE FROM stock WHERE id = ?", (result[0],))
        conn.commit()
    conn.close()
    return result[1] if result else None

def log_purchase(user_id, product, price, key):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("INSERT INTO purchase_history (user_id, product_name, price, key_code) VALUES (?, ?, ?, ?)", (user_id, product, price, key))
    conn.commit()
    conn.close()

def escape_markdown(text):
    return text if text else ""

# ==================================================================================
# KEYBOARD GENERATORS
# ==================================================================================
def get_main_kb():
    kb = [
        [KeyboardButton(text="🛒 Store"),           KeyboardButton(text="🏛 Account")],
        [KeyboardButton(text="🔄 DRIP Key Reset"),  KeyboardButton(text="📁 Check File")],
        [KeyboardButton(text="📞 Support"),          KeyboardButton(text="🚪 Logout")]
    ]
    return ReplyKeyboardMarkup(keyboard=kb, resize_keyboard=True)

def get_admin_kb(user_id):
    kb = []
    perms = get_admin_permissions(user_id)
    if perms.get("can_add_account") or perms.get("can_manage_accounts"):
        kb.append([InlineKeyboardButton(text="🔄 DRIP Key Reset",  callback_data="drip_reset_start")])
        kb.append([InlineKeyboardButton(text="📁 Check File",      callback_data="check_file_start")])
        kb.append([InlineKeyboardButton(text="👤 Manage Accounts", callback_data="manage_accounts")])
    if user_id in (ADMIN_ID, SECONDARY_ADMIN_ID):
        kb.append([InlineKeyboardButton(text="👑 Manage Sub-Admins", callback_data="manage_sub_admins")])
        kb.append([InlineKeyboardButton(text="📦 Manage Stock",      callback_data="manage_stock")])
        kb.append([InlineKeyboardButton(text="💰 Manage Balance",    callback_data="manage_balance")])
        kb.append([InlineKeyboardButton(text="🚫 Manage Users",      callback_data="manage_users")])
        if not IS_SECONDARY and user_id == ADMIN_ID:
            kb.append([InlineKeyboardButton(text="🤖 Manage Bots",  callback_data="manage_secondary_bots")])
    kb.append([InlineKeyboardButton(text="🚪 Logout", callback_data="logout_btn")])
    return InlineKeyboardMarkup(inline_keyboard=kb)

def get_cancel_kb():
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="❌ Cancel", callback_data="cancel")]])

# ==================================================================================
# TELETHON CLIENT
# ==================================================================================
if SESSION_STRING:
    client = TelegramClient(StringSession(SESSION_STRING), API_ID, API_HASH)
else:
    client = TelegramClient(SESSION_NAME, API_ID, API_HASH)

pending_requests = {}

# ==================================================================================
# BOT-ADD FSM HANDLERS (must be at top for priority)
# ==================================================================================
@dp.message(AdminStates.waiting_for_bot_token, F.text)
async def process_bot_token(message: types.Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID: return
    token = message.text.strip()
    if ":" not in token or not token.split(":")[0].isdigit():
        await message.answer("**❌ Send a valid token (format: 123456:ABC...):**", reply_markup=get_cancel_kb())
        return
    await state.update_data(token=token)
    await message.answer("**✅ Token received. Send Admin ID:**", reply_markup=get_cancel_kb())
    await state.set_state(AdminStates.waiting_for_bot_admin_id)

@dp.message(AdminStates.waiting_for_bot_admin_id, F.text)
async def process_bot_admin_id(message: types.Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID: return
    if not message.text.strip().isdigit():
        await message.answer("**❌ Admin ID must be numbers only:**", reply_markup=get_cancel_kb())
        return
    await state.update_data(admin_id=int(message.text.strip()))
    await message.answer("**✅ Admin ID received. Send bot USERNAME (e.g. @MyBot):**", reply_markup=get_cancel_kb())
    await state.set_state(AdminStates.waiting_for_bot_target)

@dp.message(AdminStates.waiting_for_bot_target, F.text)
async def process_bot_target(message: types.Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID: return
    target = message.text.strip()
    if not target.startswith("@"):
        await message.answer("**❌ Username must start with @:**", reply_markup=get_cancel_kb())
        return
    await state.update_data(target=target)
    await message.answer("**✅ Bot username received. Send support username (e.g. @SupportUser):**", reply_markup=get_cancel_kb())
    await state.set_state(AdminStates.waiting_for_bot_contact)

@dp.message(AdminStates.waiting_for_bot_contact, F.text)
async def process_bot_final(message: types.Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID: return
    contact = message.text.strip()
    if not contact.startswith("@"):
        await message.answer("**❌ Username must start with @:**", reply_markup=get_cancel_kb())
        return
    data = await state.get_data()
    await message.answer("**✅ Username received. Starting secondary bot...**")
    try:
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        cursor.execute("""INSERT INTO secondary_bots (token, api_id, api_hash, admin_id, target_bot, contact_username)
            VALUES (?, ?, ?, ?, ?, ?)""",
            (data['token'], API_ID, API_HASH, data['admin_id'], data['target'], contact))
        bot_id = cursor.lastrowid
        conn.commit()
        conn.close()
        await state.clear()
        await message.answer(f"**🎉 Data saved. Starting bot #{bot_id}...**")
        await start_secondary_bot_logic(bot_id, message)
    except Exception as e:
        await message.answer(f"**❌ Error:** `{str(e)}`", reply_markup=get_admin_kb(ADMIN_ID))
        await state.clear()

# ==================================================================================
# CORE HANDLERS
# ==================================================================================
@dp.message(Command("start"))
async def cmd_start(message: types.Message, state: FSMContext):
    await state.clear()
    user_id = message.from_user.id
    username = message.from_user.username or "N/A"
    register_user(user_id, username)
    if is_banned(user_id):
        await message.answer("**❌ You are banned from using this bot.**")
        return
    welcome_text = (
        "**👋 Welcome to the Flourite Bot!**\n\n"
        "**This bot allows you to purchase keys and manage your account.**\n\n"
        "**🔑 To get started, please login using /login**"
    )
    if is_authorized(user_id):
        await message.answer("**Welcome back! Use the menu below.**", reply_markup=get_main_kb())
        if user_id in (ADMIN_ID, SECONDARY_ADMIN_ID) or is_sub_admin(user_id):
            await message.answer("**🛠 Admin Panel:**", reply_markup=get_admin_kb(user_id))
    else:
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔑 Login", callback_data="login_btn")]])
        await message.answer(welcome_text, reply_markup=kb)

@dp.callback_query(F.data == "login_btn")
@dp.message(Command("login"))
async def cmd_login(event, state: FSMContext):
    user_id = event.from_user.id
    if is_authorized(user_id):
        text = "**✅ You are already authorized!**"
        if isinstance(event, types.Message):
            await event.answer(text)
        else:
            await event.message.edit_text(text)
        return
    text = "**Please send your credentials in the following format:**\n\n`LOGIN`\n`PASSWORD`"
    if isinstance(event, types.Message):
        await event.answer(text, reply_markup=get_cancel_kb())
    else:
        await event.message.edit_text(text, reply_markup=get_cancel_kb())
    await state.set_state(LoginStates.waiting_for_credentials)

@dp.callback_query(F.data == "cancel")
async def cancel_handler(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    user_id = callback.from_user.id
    if user_id == ADMIN_ID or is_sub_admin(user_id):
        await callback.message.edit_text("**❌ Operation cancelled.**", reply_markup=get_admin_kb(user_id))
    else:
        await callback.message.edit_text("**❌ Operation cancelled.**")

@dp.message(LoginStates.waiting_for_credentials)
async def process_login(message: types.Message, state: FSMContext):
    data = message.text.split('\n')
    if len(data) == 2:
        login, password = data[0].strip(), data[1].strip()
        if check_credentials(login, password):
            authorize_user(message.from_user.id, login)
            await state.clear()
            await message.answer("**✅ Login successful! Welcome.**", reply_markup=get_main_kb())
            if message.from_user.id in (ADMIN_ID, SECONDARY_ADMIN_ID) or is_sub_admin(message.from_user.id):
                await message.answer("**🛠 Admin Panel:**", reply_markup=get_admin_kb(message.from_user.id))
        else:
            await message.answer("**❌ Invalid credentials. Please try again.**", reply_markup=get_cancel_kb())
    else:
        await message.answer("**❌ Invalid format.**\n\n`LOGIN`\n`PASSWORD`", reply_markup=get_cancel_kb())

@dp.message(F.text == "🚪 Logout")
@dp.callback_query(F.data == "logout_btn")
async def process_logout(event, state: FSMContext):
    user_id = event.from_user.id
    logout_user(user_id)
    await state.clear()
    text = "**✅ You have been logged out successfully.**"
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔑 Login", callback_data="login_btn")]])
    if isinstance(event, types.Message):
        await event.answer(text, reply_markup=types.ReplyKeyboardRemove())
        await event.answer("**Please login again to access features.**", reply_markup=kb)
    else:
        await event.message.edit_text(text, reply_markup=kb)

# ==================================================================================
# /reset COMMAND — sends /flourite to TARGET_BOT
# ==================================================================================
@dp.message(Command("reset"))
async def cmd_reset(message: types.Message, command: CommandObject):
    user_id = message.from_user.id
    if not is_authorized(user_id):
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔑 Login", callback_data="login_btn")]])
        await message.answer(
            "**❌ Access Denied. Please /login first.**\n\n"
            f"**For access or support, contact admin → {CONTACT_USERNAME}**",
            reply_markup=kb
        )
        return
    # Build the /flourite command to forward
    if command.args:
        forward_text = f"/flourite {command.args}"
    else:
        forward_text = "/flourite"
    await execute_reset_logic(user_id, forward_text, message)

async def execute_reset_logic(user_id, full_text, event_context, origin_bot_token=None):
    if not API_ID or not API_HASH:
        error_msg = "**❌ Operation rejected: No Telegram account linked (API_ID/API_HASH missing).**"
        if hasattr(event_context, "answer"):
            await event_context.answer(error_msg)
        else:
            await bot.send_message(user_id, error_msg)
        return

    username = get_username(user_id)
    notification_msg = f"**📩 New Flourite Reset Request**\n**User:** `{user_id}` (@{username})\n**Message:** `{full_text}`"
    await bot.send_message(ADMIN_ID, notification_msg)

    try:
        if not client.is_connected():
            await client.connect()
        sent_msg = await client.send_message(TARGET_BOT, full_text)
        request_key = f"{origin_bot_token}_{user_id}" if origin_bot_token else str(user_id)
        pending_requests[request_key] = {
            "type": "flourite",
            "user_id": user_id,
            "origin_bot_token": origin_bot_token,
            "msg_id": sent_msg.id,
            "timestamp": datetime.now()
        }
        await event_context.answer("**⏳ Your reset request has been sent. Please wait for the response...**")
    except Exception as e:
        if hasattr(event_context, 'answer'):
            await event_context.answer(f"**❌ Error sending request:** `{str(e)}`")

# ==================================================================================
# TELETHON RESPONSE HANDLER
# ==================================================================================
@client.on(events.NewMessage())
async def handle_bot_response(event):
    now = datetime.now()
    expired_keys = [k for k, v in pending_requests.items() if (now - v.get('timestamp', now)).total_seconds() > 600]
    for k in expired_keys:
        del pending_requests[k]

    if not pending_requests:
        return

    sender = await event.get_sender()
    sender_username = getattr(sender, "username", None)
    if not sender_username:
        return

    current_bot = sender_username.lower()
    drip_bot_name  = DRIP_RESET_BOT.replace("@", "").lower()
    target_bot_name = TARGET_BOT.replace("@", "").lower()

    if current_bot not in (drip_bot_name, target_bot_name):
        return

    response_text = event.message.message or ""
    request_key = None
    reply_to_msg_id = getattr(event.message.reply_to, 'reply_to_msg_id', None)

    if reply_to_msg_id:
        for r_key, data in pending_requests.items():
            if data.get("msg_id") == reply_to_msg_id:
                request_key = r_key
                break

    if not request_key:
        sorted_requests = sorted(pending_requests.items(), key=lambda x: x[1].get('timestamp', datetime.now()))
        for r_key, data in sorted_requests:
            if current_bot == drip_bot_name and data.get("type") == "drip":
                request_key = r_key
                break
            elif current_bot == target_bot_name and data.get("type") != "drip":
                request_key = r_key
                break

    if not request_key:
        return

    user_id = pending_requests[request_key].get("user_id", request_key)
    if isinstance(user_id, str) and "_" in user_id:
        user_id = int(user_id.split("_")[-1])
    else:
        user_id = int(user_id)

    if current_bot == drip_bot_name:
        if response_text and any(p in response_text for p in ["PROCESSING KEY", "Authenticating", "Please wait"]):
            return
        if event.message.file:
            file_path = await event.message.download_media(file=f"res_{user_id}_")
            await bot.send_document(user_id, types.FSInputFile(file_path), caption="**✅ File check complete!**")
            await bot.send_document(ADMIN_ID, types.FSInputFile(file_path), caption=f"**File check result for user** `{user_id}`")
            os.remove(file_path)
        else:
            if "Token is already reset" in response_text or "409" in response_text:
                final_msg = "✅ **The key has been successfully reset!** 🔄"
            elif "Token not found" in response_text or "404" in response_text:
                final_msg = "❌ **This key is invalid or has expired!** ⚠️"
            elif "RESET SUCCESSFUL" in response_text or "Operation Complete" in response_text:
                final_msg = "✅ **The key has been successfully reset!** 🎯"
            elif "LIMIT REACHED" in response_text or "Daily Limit Exhausted" in response_text:
                final_msg = (
                    f"────────────────────\n⏰ LIMIT REACHED\n────────────────────\n\n"
                    f"⚠️ Daily Limit Exhausted\n\n{response_text}\n\n"
                    f"💡 Options:\n├ Wait for reset\n└ Upgrade tier\n\n────────────────────"
                )
            else:
                final_msg = f"**{response_text}**"
            await bot.send_message(user_id, final_msg)
            await bot.send_message(ADMIN_ID, f"**DRIP Response for user** `{user_id}`:\n{final_msg}")
        del pending_requests[request_key]

    elif current_bot == target_bot_name:
        unwanted = ["Enter the credentials", "Your account:"]
        if any(p in response_text for p in unwanted):
            return
        safe_text = response_text.replace("*", "\\*").replace("_", "\\_")
        final_msg = f"**{safe_text}**"
        await bot.send_message(user_id, final_msg)
        await bot.send_message(ADMIN_ID, f"**Response for user** `{user_id}`:\n{final_msg}")
        del pending_requests[request_key]

# ==================================================================================
# ACCOUNT INFO
# ==================================================================================
@dp.message(F.text == "🏛 Account")
@dp.callback_query(F.data == "account_info")
async def account_info_handler(event):
    user_id = event.from_user.id
    if not is_authorized(user_id):
        return
    login, balance = get_user_data(user_id)
    text = f"**👤 Your Account:**\n - Login: `{login}`\n - Balance: `{balance:.2f}$`"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📜 Purchase History", callback_data="purchase_history")],
        [InlineKeyboardButton(text="💳 Deposit History",  callback_data="deposit_history")]
    ])
    if isinstance(event, types.Message):
        await event.answer(text, reply_markup=kb)
    else:
        await event.message.edit_text(text, reply_markup=kb)

@dp.callback_query(F.data == "purchase_history")
async def show_purchase_history(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT product_name, price, key_code, timestamp FROM purchase_history WHERE user_id = ? ORDER BY timestamp DESC LIMIT 10", (user_id,))
    history = cursor.fetchall()
    conn.close()
    if not history:
        await callback.answer("**📜 No purchase history found.**", show_alert=True)
        return
    text = "**📜 Last 10 Purchases:**\n\n"
    for item in history:
        text += f"**📦 {item[0]} | 💰 {item[1]}$**\n**🔑 `{item[2]}`**\n**📅 {item[3]}**\n\n"
    kb = [[InlineKeyboardButton(text="🔙 Back", callback_data="account_info")]]
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

@dp.callback_query(F.data == "deposit_history")
async def show_deposit_history(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT amount, timestamp FROM deposit_history WHERE user_id = ? ORDER BY timestamp DESC LIMIT 10", (user_id,))
    history = cursor.fetchall()
    conn.close()
    if not history:
        await callback.answer("**📜 No deposit history found.**", show_alert=True)
        return
    text = "**💳 Last 10 Deposits:**\n\n"
    for item in history:
        text += f"**💰 +{item[0]}$ | 📅 {item[1]}**\n"
    kb = [[InlineKeyboardButton(text="🔙 Back", callback_data="account_info")]]
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

# ==================================================================================
# DRIP RESET HANDLERS
# ==================================================================================
@dp.message(F.text == "🔄 DRIP Key Reset")
@dp.callback_query(F.data == "drip_reset_start")
async def drip_reset_start(event, state: FSMContext):
    user_id = event.from_user.id
    if not is_authorized(user_id):
        return
    text = "**📝 Please send the 10-digit code to reset your DRIP key:**"
    if isinstance(event, types.CallbackQuery):
        await event.message.edit_text(text, reply_markup=get_cancel_kb())
    else:
        await event.answer(text, reply_markup=get_cancel_kb())
    await state.set_state(DripStates.waiting_for_drip_code)

@dp.message(DripStates.waiting_for_drip_code)
async def process_drip_code(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    if not is_authorized(user_id):
        return
    code = message.text.strip()
    if not code.isdigit() or len(code) != 10:
        await message.answer("**❌ Invalid code! Please send a 10-digit numeric code.**", reply_markup=get_cancel_kb())
        return
    username = get_username(user_id)
    await bot.send_message(ADMIN_ID, f"**📩 New DRIP Reset Request**\n**User:** `{user_id}` (@{username})\n**Code:** `{code}`")
    try:
        if not client.is_connected():
            await client.connect()
        sent_msg = await client.send_message(DRIP_RESET_BOT, code)
        pending_requests[str(user_id)] = {
            "type": "drip", "user_id": user_id, "code": code,
            "msg_id": sent_msg.id, "timestamp": datetime.now()
        }
        await state.clear()
        await message.answer("**⏳ Your request has been sent. Please wait for the response...**")
    except Exception as e:
        kb = get_admin_kb(user_id) if is_sub_admin(user_id) or user_id == ADMIN_ID else get_main_kb()
        await message.answer(f"**❌ Error sending request:** `{str(e)}`", reply_markup=kb)
        await state.clear()

@dp.message(F.text == "📁 Check File")
@dp.callback_query(F.data == "check_file_start")
async def check_file_start(event, state: FSMContext):
    user_id = event.from_user.id
    if not is_authorized(user_id):
        return
    text = "**📁 Please send the file you want to check:**"
    if isinstance(event, types.CallbackQuery):
        await event.message.edit_text(text, reply_markup=get_cancel_kb())
    else:
        await event.answer(text, reply_markup=get_cancel_kb())
    await state.set_state(DripStates.waiting_for_file)

@dp.message(DripStates.waiting_for_file, F.document)
async def process_file_check(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    if not is_authorized(user_id):
        return
    document = message.document
    username = get_username(user_id)
    await bot.send_message(ADMIN_ID, f"**📩 New File Check Request**\n**User:** `{user_id}` (@{username})\n**File:** `{document.file_name}`")
    pending_requests[str(user_id)] = {"type": "drip", "user_id": user_id, "file_name": document.file_name, "timestamp": datetime.now()}
    try:
        file = await bot.get_file(document.file_id)
        file_path = f"temp_{document.file_name}"
        await bot.download_file(file.file_path, file_path)
        await client.send_file(DRIP_RESET_BOT, file_path, caption=document.file_name)
        os.remove(file_path)
        await state.clear()
        await message.answer("**⏳ Your file has been sent for checking. Please wait for the response...**")
    except Exception as e:
        kb = get_admin_kb(user_id) if is_sub_admin(user_id) or user_id == ADMIN_ID else get_main_kb()
        await message.answer(f"**❌ Error sending file:** `{str(e)}`", reply_markup=kb)
        await state.clear()

# ==================================================================================
# STORE HANDLERS
# ==================================================================================
@dp.message(F.text == "🛒 Store")
async def store_handler(message: types.Message):
    if not is_authorized(message.from_user.id):
        return
    kb = [[InlineKeyboardButton(text=p["name"], callback_data=f"prod_{pid}")] for pid, p in PRODUCTS.items()]
    await message.answer("**🛒 Select a product:**", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

@dp.callback_query(F.data.startswith("prod_"))
async def product_handler(callback: types.CallbackQuery):
    pid = callback.data.replace("prod_", "")
    pdata = PRODUCTS[pid]
    kb = []
    for dur, ddata in pdata["prices"].items():
        stock = get_stock_count(pid, dur)
        kb.append([InlineKeyboardButton(text=f"{ddata['days']} Days - {ddata['price']}$ (Stock: {stock})", callback_data=f"buy_{pid}_{dur}")])
    kb.append([InlineKeyboardButton(text="🔙 Back", callback_data="store_back")])
    await callback.message.edit_text(f"**📦 Product: {pdata['name']}**\n**Select duration:**", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

@dp.callback_query(F.data == "store_back")
async def store_back(callback: types.CallbackQuery):
    kb = [[InlineKeyboardButton(text=p["name"], callback_data=f"prod_{pid}")] for pid, p in PRODUCTS.items()]
    await callback.message.edit_text("**🛒 Select a product:**", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

@dp.callback_query(F.data.startswith("buy_"))
async def buy_handler(callback: types.CallbackQuery):
    _, pid, dur = callback.data.split("_")
    pdata = PRODUCTS[pid]
    ddata = pdata["prices"][dur]
    user_id = callback.from_user.id
    _, balance = get_user_data(user_id)
    if balance < ddata["price"]:
        await callback.answer("**❌ Insufficient balance!**", show_alert=True)
        return
    if get_stock_count(pid, dur) <= 0:
        await callback.answer("**❌ Out of stock!**", show_alert=True)
        return
    text = (f"**⚠️ Confirm Purchase:**\n\n**Product: {pdata['name']}**\n"
            f"**Duration: {ddata['days']} Days**\n**Price: {ddata['price']}$**\n\n**Do you want to proceed?**")
    kb = [
        [InlineKeyboardButton(text="✅ Confirm", callback_data=f"confirm_buy_{pid}_{dur}")],
        [InlineKeyboardButton(text="❌ Cancel",  callback_data=f"prod_{pid}")]
    ]
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

@dp.callback_query(F.data.startswith("confirm_buy_"))
async def confirm_buy_handler(callback: types.CallbackQuery):
    _, _, pid, dur = callback.data.split("_")
    pdata = PRODUCTS[pid]
    ddata = pdata["prices"][dur]
    user_id = callback.from_user.id
    _, balance = get_user_data(user_id)
    if balance < ddata["price"]:
        await callback.answer("**❌ Insufficient balance!**", show_alert=True)
        return
    key = get_key_from_stock(pid, dur)
    if not key:
        await callback.answer("**❌ Out of stock!**", show_alert=True)
        return
    update_balance(user_id, -ddata["price"])
    log_purchase(user_id, f"{pdata['name']} ({ddata['days']} Days)", ddata["price"], key)
    success_text = (
        "**✅ Purchase Successful!**\n\n"
        f"**📦 Product: {pdata['name']}**\n"
        f"**📅 Duration: {ddata['days']} Days**\n"
        f"**🔑 Key: `{key}`**\n\n"
        "**Thank you for your purchase!**"
    )
    await callback.message.edit_text(success_text)
    await bot.send_message(ADMIN_ID,
        f"**💰 New Purchase!**\n**👤 User: {user_id} (@{callback.from_user.username})**\n"
        f"**📦 Product: {pdata['name']} ({ddata['days']} Days)**\n"
        f"**💰 Price: {ddata['price']}$**\n**🔑 Key: `{key}`**"
    )

# ==================================================================================
# SUPPORT
# ==================================================================================
@dp.message(F.text == "📞 Support")
async def support_handler(message: types.Message):
    await message.answer(f"**📞 Support:**\n\n**For any issues or inquiries, contact: {CONTACT_USERNAME}**")

# ==================================================================================
# ADMIN PANEL HANDLERS
# ==================================================================================
@dp.callback_query(F.data == "manage_accounts")
async def admin_manage_accounts(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    if user_id not in (ADMIN_ID, SECONDARY_ADMIN_ID) and not is_sub_admin(user_id):
        return
    perms = get_admin_permissions(user_id)
    kb = []
    if perms.get("can_add_account"):
        kb.append([InlineKeyboardButton(text="➕ Add Account",   callback_data="admin_add_acc")])
    if perms.get("can_manage_accounts"):
        kb.append([InlineKeyboardButton(text="🗑️ Delete Account", callback_data="admin_del_acc")])
        kb.append([InlineKeyboardButton(text="📜 View Accounts",  callback_data="admin_list_acc")])
    kb.append([InlineKeyboardButton(text="🔙 Back", callback_data="admin_back")])
    await callback.message.edit_text("**👤 Account Management:**", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

@dp.callback_query(F.data == "admin_add_acc")
async def admin_add_acc_btn(callback: types.CallbackQuery, state: FSMContext):
    await callback.message.edit_text("**Send account details in this format:**\n\n`LOGIN`\n`PASSWORD`", reply_markup=get_cancel_kb())
    await state.set_state(AdminStates.waiting_for_acc_details)

@dp.message(AdminStates.waiting_for_acc_details)
async def process_admin_add_acc(message: types.Message, state: FSMContext):
    data = message.text.split('\n')
    if len(data) == 2:
        login, password = data[0].strip(), data[1].strip()
        add_account(login, password, message.from_user.id)
        await state.clear()
        await message.answer(f"**✅ Account added:**\n`{login}`", reply_markup=get_admin_kb(message.from_user.id))
    else:
        await message.answer("**❌ Wrong format. Please try again.**", reply_markup=get_cancel_kb())

@dp.callback_query(F.data == "admin_list_acc")
async def admin_list_acc_btn(callback: types.CallbackQuery):
    accounts = get_all_accounts(callback.from_user.id)
    if not accounts:
        await callback.answer("**📜 No accounts available.**", show_alert=True)
        return
    text = "**📜 Account List:**\n\n"
    for acc in accounts:
        text += f"**👤 `{acc[0]}` | 🔑 `{acc[1]}`**\n"
    kb = [[InlineKeyboardButton(text="🔙 Back", callback_data="manage_accounts")]]
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

@dp.callback_query(F.data == "admin_del_acc")
async def admin_del_acc_btn(callback: types.CallbackQuery):
    accounts = get_all_accounts(callback.from_user.id)
    if not accounts:
        await callback.answer("**📜 No accounts to delete.**", show_alert=True)
        return
    kb = [[InlineKeyboardButton(text=f"❌ {acc[0]}", callback_data=f"del_acc_{acc[0]}")] for acc in accounts]
    kb.append([InlineKeyboardButton(text="🔙 Back", callback_data="manage_accounts")])
    await callback.message.edit_text("**🗑️ Choose account to delete:**", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

@dp.callback_query(F.data.startswith("del_acc_"))
async def process_del_acc(callback: types.CallbackQuery):
    login = callback.data.replace("del_acc_", "")
    delete_account(login, callback.from_user.id)
    await callback.answer(f"**✅ Account {login} deleted**")
    await admin_del_acc_btn(callback)

@dp.callback_query(F.data == "manage_stock")
async def admin_manage_stock(callback: types.CallbackQuery):
    if callback.from_user.id not in (ADMIN_ID, SECONDARY_ADMIN_ID):
        return
    kb = [
        [InlineKeyboardButton(text="➕ Add Codes",  callback_data="admin_add_stock")],
        [InlineKeyboardButton(text="📜 View Stock", callback_data="admin_list_stock")],
        [InlineKeyboardButton(text="🔙 Back",       callback_data="admin_back")]
    ]
    await callback.message.edit_text("**📦 Stock Management:**", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

@dp.callback_query(F.data == "admin_add_stock")
async def admin_add_stock_btn(callback: types.CallbackQuery):
    kb = [[InlineKeyboardButton(text=p["name"], callback_data=f"addstock_{pid}")] for pid, p in PRODUCTS.items()]
    kb.append([InlineKeyboardButton(text="🔙 Back", callback_data="manage_stock")])
    await callback.message.edit_text("**📦 Choose product to add codes:**", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

@dp.callback_query(F.data.startswith("addstock_"))
async def admin_add_stock_prod(callback: types.CallbackQuery, state: FSMContext):
    pid = callback.data.replace("addstock_", "")
    await state.update_data(pid=pid)
    pdata = PRODUCTS[pid]
    kb = [[InlineKeyboardButton(text=f"{d['days']} Days", callback_data=f"adddur_{dur}")] for dur, d in pdata["prices"].items()]
    await callback.message.edit_text(f"**📦 Product: {pdata['name']}**\n**Choose duration:**", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

@dp.callback_query(F.data.startswith("adddur_"))
async def admin_add_stock_dur(callback: types.CallbackQuery, state: FSMContext):
    dur = callback.data.replace("adddur_", "")
    await state.update_data(dur=dur)
    await callback.message.edit_text("**📝 Send codes (one per line):**", reply_markup=get_cancel_kb())
    await state.set_state(AdminStates.waiting_for_stock_code)

@dp.message(AdminStates.waiting_for_stock_code)
async def process_add_stock(message: types.Message, state: FSMContext):
    data = await state.get_data()
    pid, dur = data['pid'], data['dur']
    codes = [c.strip() for c in message.text.strip().split('\n') if c.strip()]
    for code in codes:
        add_stock(pid, dur, code)
    await state.clear()
    await message.answer(f"**✅ Successfully added {len(codes)} code(s).**", reply_markup=get_admin_kb(message.from_user.id))

@dp.callback_query(F.data == "admin_list_stock")
async def admin_list_stock_btn(callback: types.CallbackQuery):
    text = "**📦 Stock Status:**\n\n"
    for pid, pdata in PRODUCTS.items():
        text += f"**🔹 {pdata['name']}:**\n"
        for dur, ddata in pdata["prices"].items():
            count = get_stock_count(pid, dur)
            text += f"  - {ddata['days']} Days: `{count}`\n"
        text += "\n"
    kb = [[InlineKeyboardButton(text="🔙 Back", callback_data="manage_stock")]]
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

@dp.callback_query(F.data == "manage_balance")
async def admin_manage_balance(callback: types.CallbackQuery):
    if callback.from_user.id not in (ADMIN_ID, SECONDARY_ADMIN_ID):
        return
    kb = [
        [InlineKeyboardButton(text="➕ Add Balance",    callback_data="admin_add_bal")],
        [InlineKeyboardButton(text="➖ Deduct Balance", callback_data="admin_sub_bal")],
        [InlineKeyboardButton(text="🔙 Back",           callback_data="admin_back")]
    ]
    await callback.message.edit_text("**💰 Balance Management:**", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

@dp.callback_query(F.data == "admin_add_bal")
async def admin_add_bal_btn(callback: types.CallbackQuery, state: FSMContext):
    await callback.message.edit_text("**🆔 Send User ID:**", reply_markup=get_cancel_kb())
    await state.set_state(AdminStates.waiting_for_add_balance_id)

@dp.message(AdminStates.waiting_for_add_balance_id)
async def process_add_bal_id(message: types.Message, state: FSMContext):
    try:
        uid = int(message.text.strip())
        await state.update_data(uid=uid)
        await message.answer(f"**💰 Send amount to add for user {uid}:**", reply_markup=get_cancel_kb())
        await state.set_state(AdminStates.waiting_for_add_balance_amount)
    except:
        await message.answer("**❌ Invalid ID.**")

@dp.message(AdminStates.waiting_for_add_balance_amount)
async def process_add_bal_amount(message: types.Message, state: FSMContext):
    try:
        amount = float(message.text.strip())
        data = await state.get_data()
        uid = data['uid']
        update_balance(uid, amount)
        await state.clear()
        await message.answer(f"**✅ Added {amount}$ to user {uid} balance.**", reply_markup=get_admin_kb(message.from_user.id))
        try:
            await bot.send_message(uid, f"**💰 {amount}$ has been added to your balance!**")
        except:
            pass
    except:
        await message.answer("**❌ Invalid amount.**")

@dp.callback_query(F.data == "admin_sub_bal")
async def admin_sub_bal_btn(callback: types.CallbackQuery, state: FSMContext):
    await callback.message.edit_text("**🆔 Send User ID:**", reply_markup=get_cancel_kb())
    await state.set_state(AdminStates.waiting_for_sub_balance_id)

@dp.message(AdminStates.waiting_for_sub_balance_id)
async def process_sub_bal_id(message: types.Message, state: FSMContext):
    try:
        uid = int(message.text.strip())
        await state.update_data(uid=uid)
        await message.answer(f"**💰 Send amount to deduct from user {uid}:**", reply_markup=get_cancel_kb())
        await state.set_state(AdminStates.waiting_for_sub_balance_amount)
    except:
        await message.answer("**❌ Invalid ID.**")

@dp.message(AdminStates.waiting_for_sub_balance_amount)
async def process_sub_bal_amount(message: types.Message, state: FSMContext):
    try:
        amount = float(message.text.strip())
        data = await state.get_data()
        uid = data['uid']
        update_balance(uid, -amount)
        await state.clear()
        await message.answer(f"**✅ Deducted {amount}$ from user {uid} balance.**", reply_markup=get_admin_kb(message.from_user.id))
    except:
        await message.answer("**❌ Invalid amount.**")

@dp.callback_query(F.data == "manage_users")
async def admin_manage_users(callback: types.CallbackQuery):
    if callback.from_user.id not in (ADMIN_ID, SECONDARY_ADMIN_ID):
        return
    kb = [
        [InlineKeyboardButton(text="🚫 Ban User",   callback_data="admin_ban_user")],
        [InlineKeyboardButton(text="✅ Unban User", callback_data="admin_unban_user")],
        [InlineKeyboardButton(text="🔙 Back",       callback_data="admin_back")]
    ]
    await callback.message.edit_text("**🚫 User Management:**", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

@dp.callback_query(F.data == "admin_ban_user")
async def admin_ban_user_btn(callback: types.CallbackQuery, state: FSMContext):
    await callback.message.edit_text("**🆔 Send User ID to ban:**", reply_markup=get_cancel_kb())
    await state.set_state(AdminStates.waiting_for_user_id_to_ban)

@dp.message(AdminStates.waiting_for_user_id_to_ban)
async def process_ban_user(message: types.Message, state: FSMContext):
    try:
        uid = int(message.text.strip())
        ban_user(uid)
        await state.clear()
        await message.answer(f"**✅ User {uid} has been banned.**", reply_markup=get_admin_kb(message.from_user.id))
    except:
        await message.answer("**❌ Invalid ID.**")

@dp.callback_query(F.data == "admin_unban_user")
async def admin_unban_user_btn(callback: types.CallbackQuery):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT user_id FROM banned_users")
    banned = cursor.fetchall()
    conn.close()
    if not banned:
        await callback.answer("**📜 No banned users.**", show_alert=True)
        return
    kb = [[InlineKeyboardButton(text=f"✅ {u[0]}", callback_data=f"unban_{u[0]}")] for u in banned]
    kb.append([InlineKeyboardButton(text="🔙 Back", callback_data="manage_users")])
    await callback.message.edit_text("**✅ Choose user to unban:**", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

@dp.callback_query(F.data.startswith("unban_"))
async def process_unban(callback: types.CallbackQuery):
    uid = int(callback.data.replace("unban_", ""))
    unban_user(uid)
    await callback.answer(f"**✅ User {uid} unbanned**")
    await admin_unban_user_btn(callback)

@dp.callback_query(F.data == "manage_sub_admins")
async def admin_manage_sub_admins(callback: types.CallbackQuery):
    if callback.from_user.id not in (ADMIN_ID, SECONDARY_ADMIN_ID):
        return
    kb = [
        [InlineKeyboardButton(text="➕ Add Sub-Admin",    callback_data="admin_add_sub")],
        [InlineKeyboardButton(text="🗑️ Remove Sub-Admin", callback_data="admin_remove_sub")],
        [InlineKeyboardButton(text="📜 Sub-Admin List",   callback_data="admin_list_subs")],
        [InlineKeyboardButton(text="🔙 Back",             callback_data="admin_back")]
    ]
    await callback.message.edit_text("**👑 Sub-Admin Management:**", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

@dp.callback_query(F.data == "admin_add_sub")
async def admin_add_sub_btn(callback: types.CallbackQuery, state: FSMContext):
    await callback.message.edit_text("**🆔 Send User ID to make sub-admin:**", reply_markup=get_cancel_kb())
    await state.set_state(AdminStates.waiting_for_sub_admin_id)

@dp.message(AdminStates.waiting_for_sub_admin_id)
async def process_add_sub(message: types.Message, state: FSMContext):
    try:
        uid = int(message.text.strip())
        add_sub_admin(uid)
        await state.clear()
        await message.answer(f"**✅ User {uid} added as sub-admin.**", reply_markup=get_admin_kb(message.from_user.id))
    except:
        await message.answer("**❌ Invalid ID.**")

@dp.callback_query(F.data == "admin_list_subs")
async def admin_list_subs_btn(callback: types.CallbackQuery):
    admins = get_all_sub_admins()
    if not admins:
        await callback.answer("**📜 No sub-admins currently.**", show_alert=True)
        return
    text = "**📜 Sub-Admin List:**\n\n"
    for aid in admins:
        username = get_username(aid)
        text += f"**👤 ID: `{aid}` | Username: @{username}**\n"
    kb = [[InlineKeyboardButton(text="🔙 Back", callback_data="manage_sub_admins")]]
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

@dp.callback_query(F.data == "admin_remove_sub")
async def admin_remove_sub_btn(callback: types.CallbackQuery):
    if callback.from_user.id not in (ADMIN_ID, SECONDARY_ADMIN_ID):
        return
    admins = get_all_sub_admins()
    if not admins:
        await callback.answer("**📜 No sub-admins to remove.**", show_alert=True)
        return
    kb = [[InlineKeyboardButton(text=f"❌ {aid}", callback_data=f"remove_admin_{aid}")] for aid in admins]
    kb.append([InlineKeyboardButton(text="🔙 Back", callback_data="manage_sub_admins")])
    await callback.message.edit_text("**🗑️ Choose sub-admin to remove:**", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

@dp.callback_query(F.data.startswith("remove_admin_"))
async def process_remove_sub_admin(callback: types.CallbackQuery):
    if callback.from_user.id not in (ADMIN_ID, SECONDARY_ADMIN_ID):
        return
    aid = int(callback.data.replace("remove_admin_", ""))
    remove_sub_admin(aid)
    await callback.answer(f"**✅ Sub-admin {aid} removed**")
    await admin_remove_sub_btn(callback)

@dp.callback_query(F.data == "admin_back")
async def admin_back_btn(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text("**🛠 Admin Panel:**", reply_markup=get_admin_kb(callback.from_user.id))

# ==================================================================================
# SECONDARY BOTS MANAGEMENT
# ==================================================================================
active_processes = {}

def get_secondary_bots():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT id, token, status FROM secondary_bots")
    bots = cursor.fetchall()
    conn.close()
    return bots

@dp.callback_query(F.data == "manage_secondary_bots")
async def admin_manage_secondary_bots(callback: types.CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        return
    bots = get_secondary_bots()
    kb = [[InlineKeyboardButton(text="➕ Add New Bot", callback_data="add_secondary_bot")]]
    for b in bots:
        status_icon = "🟢" if b[2] == 'running' else "🔴"
        kb.append([InlineKeyboardButton(text=f"{status_icon} Bot ID: {b[0]}", callback_data=f"view_bot_{b[0]}")])
    kb.append([InlineKeyboardButton(text="🔙 Back", callback_data="admin_back")])
    await callback.message.edit_text("**🤖 Secondary Bot Management:**", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

@dp.callback_query(F.data == "add_secondary_bot")
async def add_bot_start(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id != ADMIN_ID:
        return
    await callback.message.edit_text("**1️⃣ Send secondary bot token:**", reply_markup=get_cancel_kb())
    await state.set_state(AdminStates.waiting_for_bot_token)

@dp.callback_query(F.data.startswith("view_bot_"))
async def view_bot_details(callback: types.CallbackQuery):
    bot_id = int(callback.data.replace("view_bot_", ""))
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM secondary_bots WHERE id = ?", (bot_id,))
    bot_data = cursor.fetchone()
    conn.close()
    if not bot_data:
        return
    status_text = "🟢 Running" if bot_data[7] == 'running' else "🔴 Stopped"
    text = (f"**🤖 Bot #{bot_id} Info:**\n\n"
            f"**Status:** {status_text}\n"
            f"**Token:** `{bot_data[1][:15]}...`\n"
            f"**Admin:** `{bot_data[4]}`\n"
            f"**Target:** `{bot_data[5]}`\n")
    kb = []
    if bot_data[7] == 'stopped':
        kb.append([InlineKeyboardButton(text="▶️ Start", callback_data=f"start_bot_{bot_id}")])
    else:
        kb.append([InlineKeyboardButton(text="⏹️ Stop",  callback_data=f"stop_bot_{bot_id}")])
    kb.append([InlineKeyboardButton(text="🗑️ Delete", callback_data=f"delete_bot_{bot_id}")])
    kb.append([InlineKeyboardButton(text="🔙 Back",   callback_data="manage_secondary_bots")])
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))

@dp.callback_query(F.data.startswith("start_bot_"))
async def start_secondary_bot_callback(callback: types.CallbackQuery):
    parts = callback.data.split('_')
    if len(parts) >= 3 and parts[-1].isdigit():
        await start_secondary_bot_logic(int(parts[-1]), callback)
    else:
        await callback.answer("❌ Invalid bot ID")

async def start_secondary_bot_logic(bot_id, event_context):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM secondary_bots WHERE id = ?", (bot_id,))
    bot_data = cursor.fetchone()
    conn.close()
    if not bot_data:
        return
    script_path = os.path.abspath(sys.argv[0])
    env = os.environ.copy()
    env["API_TOKEN"]        = str(bot_data[1])
    env["ADMIN_ID"]         = str(bot_data[4])
    env["API_ID"]           = str(bot_data[2])
    env["API_HASH"]         = str(bot_data[3])
    env["TARGET_BOT"]       = str(bot_data[5])
    env["CONTACT_USERNAME"] = str(bot_data[6])
    env["IS_SECONDARY"]     = "True"
    env["DB_NAME"]          = f"bot_{bot_id}.db"
    env["BOT_SESSION_NAME"] = f"bot_session_{bot_id}"
    try:
        log_file = open(f"bot_{bot_id}.log", "a")
        process = subprocess.Popen(
            [sys.executable, script_path],
            env=env,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            start_new_session=(os.name != 'nt')
        )
        active_processes[bot_id] = process
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        cursor.execute("UPDATE secondary_bots SET status = 'running' WHERE id = ?", (bot_id,))
        conn.commit()
        conn.close()
        if hasattr(event_context, 'answer'):
            await event_context.answer("🚀 Starting bot...")
        if isinstance(event_context, types.CallbackQuery):
            await view_bot_details(event_context)
        else:
            await event_context.answer(f"**✅ Bot #{bot_id} started successfully!**", reply_markup=get_admin_kb(ADMIN_ID))
    except Exception as e:
        error_msg = f"**❌ Failed to start bot:** `{str(e)}`"
        if isinstance(event_context, types.CallbackQuery):
            await event_context.message.answer(error_msg)
        else:
            await event_context.answer(error_msg)

@dp.callback_query(F.data.startswith("stop_bot_"))
async def stop_secondary_bot(callback: types.CallbackQuery):
    bot_id = int(callback.data.replace("stop_bot_", ""))
    if bot_id in active_processes:
        active_processes[bot_id].terminate()
        del active_processes[bot_id]
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("UPDATE secondary_bots SET status = 'stopped' WHERE id = ?", (bot_id,))
    conn.commit()
    conn.close()
    await callback.answer("🛑 Bot stopped.")
    await view_bot_details(callback)

@dp.callback_query(F.data.startswith("delete_bot_"))
async def delete_secondary_bot(callback: types.CallbackQuery):
    bot_id = int(callback.data.replace("delete_bot_", ""))
    if bot_id in active_processes:
        active_processes[bot_id].terminate()
        del active_processes[bot_id]
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM secondary_bots WHERE id = ?", (bot_id,))
    conn.commit()
    conn.close()
    await callback.answer("🗑️ Bot deleted.")
    await admin_manage_secondary_bots(callback)

# ==================================================================================
# GENERAL MESSAGE HANDLER
# ==================================================================================
@dp.message(F.text)
async def handle_all_messages(message: types.Message, state: FSMContext):
    current_state = await state.get_state()
    if current_state is not None:
        return
    user_id = message.from_user.id
    if user_id not in (ADMIN_ID, SECONDARY_ADMIN_ID):
        try:
            await bot.send_message(ADMIN_ID,
                f"**📩 New Message from** `{user_id}`\n"
                f"**👤 Username:** @{message.from_user.username or 'N/A'}\n"
                f"**📝 Message:** {message.text or 'Non-text'}"
            )
        except:
            pass
    if is_banned(user_id):
        return
    if not is_authorized(user_id):
        return

# ==================================================================================
# MAIN EXECUTION
# ==================================================================================
async def main():
    is_secondary = os.getenv("IS_SECONDARY") == "True"
    if is_secondary:
        print(f"Secondary Bot {os.getenv('API_TOKEN', '')[:10]}... Started")
        await dp.start_polling(bot)
    else:
        try:
            if SESSION_STRING:
                await client.connect()
                if not await client.is_user_authorized():
                    print("ERROR: SESSION_STRING is invalid or expired!")
                    await dp.start_polling(bot)
                    return
                print("Telethon Client Started (StringSession)")
            else:
                await client.start()
                print("Telethon Client Started")
        except Exception as e:
            print(f"Telethon start error: {e}")
            await dp.start_polling(bot)
            return
        print("Bot Started — Running 24/7")
        await asyncio.gather(
            dp.start_polling(bot),
            client.run_until_disconnected()
        )

if __name__ == '__main__':
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        print("Bot stopped.")
    except Exception as e:
        print(f"Unexpected error: {e}")
