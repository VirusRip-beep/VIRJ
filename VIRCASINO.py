import asyncio
import random
import re
import sqlite3
import time
from datetime import datetime, timedelta, timezone

from aiogram import Bot, Dispatcher, F, types
from aiogram.client.default import DefaultBotProperties
from aiogram.filters import Command
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder
from aiogram.exceptions import TelegramBadRequest

import os
from supabase import create_client, Client

# Путь к базе данных
DB_PATH = os.path.join(os.getcwd(), 'VIR.db')

def get_db_connection():
    return sqlite3.connect(DB_PATH)

# Настройки Supabase для облачного сохранения файла базы данных
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

def download_db_from_supabase():
    if not SUPABASE_URL or not SUPABASE_KEY:
        print("Supabase не настроен, работаем локально.")
        return
    try:
        supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)
        response = supabase.storage.from_("bot_backup").download("VIR.db")
        with open(DB_PATH, "wb") as f:
            f.write(response)
        print("База данных успешно загружена из Supabase!")
    except Exception as e:
        print(f"Не удалось загрузить БД (возможно, это первый запуск): {e}")

def upload_db_to_supabase():
    if not SUPABASE_URL or not SUPABASE_KEY:
        return
    try:
        if os.path.exists(DB_PATH):
            supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)
            with open(DB_PATH, "rb") as f:
                supabase.storage.from_("bot_backup").upload(
                    path="VIR.db", 
                    file=f, 
                    file_options={"x-upsert": "true"}
                )
            print("Бэкап базы данных успешно отправлен в Supabase!")
    except Exception as e:
        print(f"Ошибка сохранения бэкапа: {e}")

async def auto_backup_loop():
    while True:
        await asyncio.sleep(300) # Сохранять каждые 5 минут
        upload_db_to_supabase()

# ==========================================
# 1. НАСТРОЙКИ И ТОКЕН 
# ==========================================
TOKEN = os.getenv('BOT_TOKEN') 
ADMIN_ID = int(os.getenv('ADMIN_ID', '7463968638')) 
CURRENCY = 'VIR'
GIF_URL = 'https://t.me/CHAT_VIRUSA/42830'
ROUND_DURATION = 15     

if not TOKEN:
    raise ValueError("Критическая ошибка: Переменная окружения BOT_TOKEN не задана!")

bot = Bot(token=TOKEN, default=DefaultBotProperties(parse_mode='HTML'))
dp = Dispatcher()

# ... ТУТ ИДЕТ ВЕСЬ ОСТАЛЬНОЙ ТВОЙ КОД БОТА БЕЗ ИЗМЕНЕНИЙ ...
# (Вставляй сюда абсолютно все функции, которые были у тебя в оригинальном файле)

bot = Bot(token=TOKEN, default=DefaultBotProperties(parse_mode='HTML'))
dp = Dispatcher()

is_spinning = {}        
round_start_time = {}   
active_bets = {}        
last_bets_db = {}       

mines_lock = asyncio.Lock()
db_lock = asyncio.Lock()  # Глобальный лок для безопасных транзакций SQLite

forced_chat_numbers = {}  
losers_blacklist = {}      
active_joke_999m = {}      
admin_states = {}         

# ID КАСТОМНЫХ ЭМОДЗИ ДЛЯ КНОПОК И ТЕКСТА
ID_REPEAT    = "5215245256999608070"  # 🔁
ID_X2        = "5215636610124651721"  # ✖2
ID_QUESTION  = "5215510479820073778"  # ❓
ID_CHECK     = "5215712094174879777"  # ✔️
ID_BOMB      = "5215499836891109096"  # 💣
ID_CANCEL    = "5215378624324081591"  # ❌
ID_CLAIM     = "5215543980564977467"  # 💸
ID_GIFT      = "5215249423117884368"  # 🎁
ID_GREEN     = "5213439755827586494"  # 🟢
ID_RED       = "5215188636445744636"  # 🔴
ID_TOOLS     = "5213045546549291193"  # 🛠
ID_MONEY     = "5215611119493750259"  # 💰
ID_LOSS      = "5215536670530638186"  # 📉
ID_BOOM      = "5215272225099259137"  # 💥
ID_USER      = "5215492363648014236"  # 👤
ID_TARGET    = "5215438912780016740"  # 🎯
ID_CLOWN     = "5215245604891957845"  # 🤡
ID_BACK      = "5213141208355875522"  # ⬅️
ID_BLACK     = "5215286304002056618"  # ⚫
ID_SLOT      = "5215235958395414146"  # 🎰
ID_BAN       = "5215562938550627800"  # 🚫
ID_TROPHY    = "5215723699176510800"  # 🏆
ID_WAIT      = "5215276820714265264"  # ⏳
ID_FIRE      = "5215277898751054754"  # 🔥
ID_WARN      = "5215649095594579678"  # ⚠️
ID_PARTY     = "5215492595576250179"  # 🎉
ID_ID        = "5215221072038762438"  # 🆔

# ИСПРАВЛЕНО: удален неподдерживаемый тег <get-emoji> для обычного текста
def t_emo(emoji_id, default_char=""):
    return default_char

def fmt(num):
    return f"{num:,}".replace(",", " ")

M_MONEY  = t_emo(ID_MONEY, "💰")
M_BAN    = t_emo(ID_BAN, "🚫")
M_CANCEL = t_emo(ID_CANCEL, "❌")
M_TROPHY = t_emo(ID_TROPHY, "🏆")
M_GIFT   = t_emo(ID_GIFT, "🎁")
M_USER   = t_emo(ID_USER, "👤")
M_ID     = t_emo(ID_ID, "🆔")
M_FIRE   = t_emo(ID_FIRE, "🔥")
M_WAIT   = t_emo(ID_WAIT, "⏳")
M_PARTY  = t_emo(ID_PARTY, "🎉")
M_WARN   = t_emo(ID_WARN, "⚠️")

# --- МАТЕМАТИКА ---
def calculate_prizes(total_prize, winners_count):
    if winners_count <= 0: return []
    if winners_count == 1: return [total_prize]
    first_place = int(total_prize * 0.6)
    rest_prize = int((total_prize - first_place) / (winners_count - 1))
    prizes = [first_place]
    for _ in range(winners_count - 1):
        prizes.append(rest_prize)
    diff = total_prize - sum(prizes)
    prizes[0] += diff
    return prizes

# --- ОТПРАВКА В КАНАЛ (ИСПРАВЛЕН ВЫВОД ТЕКСТА ДЛЯ ДРУГИХ БОТОВ) ---
async def send_results_to_channel(channel_id, winners_list, show_amount=True):
    text = "🏆 <b>Результаты розыгрыша</b>\n\n"
    for i, (uid, name, amount) in enumerate(winners_list, 1):
        if show_amount:
            text += f"<code>{i} </code><a href='tg://user?id={uid}'>{name}</a> (<b>+{fmt(amount)} {CURRENCY}</b>)\n"
        else:
            text += f"<code>{i} </code><a href='tg://user?id={uid}'>{name}</a>\n"
    text += "\n❕Призы выдает администратор пожалуйста подождите ❕"
    
    try:
        await bot.send_message(channel_id, text, parse_mode="HTML")
    except Exception as e:
        print(f"Ошибка отправки результатов в канал {channel_id}: {e}")

# --- ОТЧЕТ АДМИНУ (МОНОШРИФТ ДО САМОГО КОНЦА СТРОКИ С HTML) ---
async def send_admin_report(admin_id, winners_list):
    text = "Розыгрыш другие боты завершён.\nПожалуйста, выдайте призы вручную:\n\n"
    place_emojis = {1: "🥇", 2: "🥈", 3: "🥉", 4: "4️⃣", 5: "5️⃣"}
    
    for i, (uid, name, amount) in enumerate(winners_list, 1):
        emoji = place_emojis.get(i, "🔹")
        text += f"<code>П {uid} {amount} поздравляю с победой в канале {emoji}</code>\n"
        
    try:
        await bot.send_message(chat_id=admin_id, text=text, parse_mode="HTML")
    except Exception as e:
        print(f"Ошибка отправки отчета админу: {e}")

# ==========================================
# 2. ФУНКЦИИ БАЗЫ ДАННЫХ (SQLite)
# ==========================================
def get_db_connection():
    conn = sqlite3.connect(DB_PATH, timeout=45)
    conn.execute('PRAGMA journal_mode=WAL;')  
    conn.execute('PRAGMA busy_timeout = 45000;')
    return conn

def init_db():
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY, balance INTEGER DEFAULT 3000, name TEXT,
                last_bonus_date TEXT DEFAULT '', total_bets INTEGER DEFAULT 0,
                total_losses INTEGER DEFAULT 0, max_win INTEGER DEFAULT 0
            )
        ''')
        cursor.execute('CREATE TABLE IF NOT EXISTS game_history (id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id INTEGER DEFAULT 0, win_number INTEGER)')
        cursor.execute('CREATE TABLE IF NOT EXISTS transfer_logs (id INTEGER PRIMARY KEY AUTOINCREMENT, sender_id INTEGER, receiver_id INTEGER, amount INTEGER, timestamp REAL)')
        cursor.execute('CREATE TABLE IF NOT EXISTS active_mines (user_id INTEGER PRIMARY KEY, chat_id INTEGER, bet INTEGER, mines TEXT, uncovered TEXT, message_id INTEGER)')
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS promocodes (
                code TEXT PRIMARY KEY, amount INTEGER, max_uses INTEGER, current_uses INTEGER DEFAULT 0,
                used_users TEXT DEFAULT '', source_chat_id INTEGER, source_chat_title TEXT, expires_at TEXT DEFAULT ''
            )
        ''')
        cursor.execute('CREATE TABLE IF NOT EXISTS banned_users (user_id INTEGER PRIMARY KEY, until_time TEXT, reason TEXT)')
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS pending_promos (
                id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT, amount INTEGER, max_uses INTEGER, 
                source_chat_id INTEGER, source_chat_title TEXT, expires_at TEXT, status TEXT DEFAULT 'pending'
            )
        ''')
        cursor.execute('CREATE TABLE IF NOT EXISTS connected_channels (channel_id INTEGER PRIMARY KEY, title TEXT, username TEXT)')
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS giveaways (
                id INTEGER PRIMARY KEY AUTOINCREMENT, type TEXT, channel_id INTEGER, prize_pool INTEGER, winners_count INTEGER,
                prizes_distribution TEXT, sponsors TEXT, text_content TEXT, message_id INTEGER, post_url TEXT, status TEXT DEFAULT 'active',
                end_type TEXT, end_value TEXT
            )
        ''')
        cursor.execute('CREATE TABLE IF NOT EXISTS giveaway_participants (giveaway_id INTEGER, user_id INTEGER, PRIMARY KEY(giveaway_id, user_id))')
        conn.commit()

def get_msk_now():
    return datetime.now(timezone(timedelta(hours=3)))

def get_msk_date():
    return get_msk_now().strftime("%Y-%m-%d")

def is_user_banned(user_id):
    if not user_id or user_id == ADMIN_ID: return False, "", ""
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT until_time, reason FROM banned_users WHERE user_id = ?', (user_id,))
            row = cursor.fetchone()
            if row:
                until_time_str, reason = row
                now_str = get_msk_now().strftime("%Y-%m-%d %H:%M:%S")
                if now_str < until_time_str: return True, until_time_str, reason
                else:
                    cursor.execute('DELETE FROM banned_users WHERE user_id = ?', (user_id,))
                    conn.commit()
    except: pass
    return False, "", ""

def init_user(user: types.User):
    if not user: return
    parts = []
    if user.first_name: parts.append(user.first_name)
    if user.last_name: parts.append(user.last_name)
    name_str = " ".join(parts).strip() if parts else "Игрок"
    name_str = name_str.replace('<', '&lt;').replace('>', '&gt;')
    
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT user_id FROM users WHERE user_id = ?', (user.id,))
            if not cursor.fetchone():
                cursor.execute('INSERT INTO users (user_id, balance, name, total_bets, total_losses, max_win) VALUES (?, 3000, ?, 0, 0, 0)', (user.id, name_str))
            else:
                cursor.execute('UPDATE users SET name = ? WHERE user_id = ?', (name_str, user.id))
            conn.commit()
    except: pass

def get_user_data(user_id):
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT balance, name, last_bonus_date, total_bets, total_losses, max_win FROM users WHERE user_id = ?', (user_id,))
            row = cursor.fetchone()
            if row:
                return {
                    'balance': row[0], 'name': row[1], 'last_bonus_date': row[2],
                    'total_bets': row[3], 'total_losses': row[4], 'max_win': row[5]
                }
    except: pass
    return {'balance': 3000, 'name': 'Игрок', 'last_bonus_date': '', 'total_bets': 0, 'total_losses': 0, 'max_win': 0}

def update_user_balance(user_id, new_balance):
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('UPDATE users SET balance = ? WHERE user_id = ?', (new_balance, user_id))
        conn.commit()

def log_transfer(sender_id, receiver_id, amount):
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('INSERT INTO transfer_logs (sender_id, receiver_id, amount, timestamp) VALUES (?, ?, ?, ?)', (sender_id, receiver_id, amount, time.time()))
        conn.commit()

def get_roulette_history(chat_id):
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT win_number FROM game_history WHERE chat_id = ? ORDER BY id DESC LIMIT 12', (chat_id,))
        return [row[0] for row in cursor.fetchall()]

# ==========================================
# 3. МЕХАНИКИ И КЛАВИАТУРЫ
# ==========================================
ROULETTE_MAP = {
    0: ('🟢', 'GREEN', 'none'),
    1: ('🔴', 'RED', 'odd'), 3: ('🔴', 'RED', 'odd'), 5: ('🔴', 'RED', 'odd'),
    7: ('🔴', 'RED', 'odd'), 9: ('🔴', 'RED', 'odd'), 12: ('🔴', 'RED', 'even'),
    14: ('🔴', 'RED', 'even'), 16: ('🔴', 'RED', 'even'), 18: ('🔴', 'RED', 'even'),
    19: ('🔴', 'RED', 'odd'), 21: ('🔴', 'RED', 'odd'), 23: ('🔴', 'RED', 'odd'),
    25: ('🔴', 'RED', 'odd'), 27: ('🔴', 'RED', 'odd'), 30: ('🔴', 'RED', 'even'),
    32: ('🔴', 'RED', 'even'), 34: ('🔴', 'RED', 'even'), 36: ('🔴', 'RED', 'even'),
    2: ('⚫', 'BLACK', 'even'), 4: ('⚫', 'BLACK', 'even'), 6: ('⚫', 'BLACK', 'even'),
    8: ('⚫', 'BLACK', 'even'), 10: ('⚫', 'BLACK', 'even'), 11: ('⚫', 'BLACK', 'odd'),
    13: ('⚫', 'BLACK', 'odd'), 15: ('⚫', 'BLACK', 'odd'), 17: ('⚫', 'BLACK', 'odd'),
    20: ('⚫', 'BLACK', 'even'), 22: ('⚫', 'BLACK', 'even'), 24: ('⚫', 'BLACK', 'even'),
    26: ('⚫', 'BLACK', 'even'), 28: ('⚫', 'BLACK', 'even'), 29: ('⚫', 'BLACK', 'odd'),
    31: ('⚫', 'BLACK', 'odd'), 33: ('⚫', 'BLACK', 'odd'), 35: ('⚫', 'BLACK', 'odd')
}

MINES_MULTIPLIERS = [
    1.0, 1.28, 1.65, 2.15, 2.82, 3.73, 5.0, 6.78, 9.33, 13.06, 
    18.67, 27.22, 40.59, 61.98, 97.4, 157.79, 264.25, 458.04, 
    824.47, 1551.0, 3071.0, 6449.0, 14511.0, 36279.0, 108839.0
]

def db_get_mine_game(user_id):
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT chat_id, bet, mines, uncovered, message_id FROM active_mines WHERE user_id = ?', (user_id,))
        row = cursor.fetchone()
        if row:
            return {
                "chat_id": row[0], "bet": row[1],
                "mines": [int(x) for x in row[2].split(",") if x],
                "uncovered": [int(x) for x in row[3].split(",") if x],
                "message_id": row[4]
            }
    return None

def db_save_mine_game(user_id, game):
    with get_db_connection() as conn:
        cursor = conn.cursor()
        mines_str = ",".join(map(str, game["mines"]))
        uncovered_str = ",".join(map(str, game["uncovered"]))
        cursor.execute('INSERT OR REPLACE INTO active_mines (user_id, chat_id, bet, mines, uncovered, message_id) VALUES (?, ?, ?, ?, ?, ?)', (user_id, game["chat_id"], game["bet"], mines_str, uncovered_str, game["message_id"]))
        conn.commit()

def db_delete_mine_game(user_id):
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('DELETE FROM active_mines WHERE user_id = ?', (user_id,))
        conn.commit()

def update_user_stats(user_id, add_bets, add_losses, max_win_candidate):
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('UPDATE users SET total_bets = total_bets + ?, total_losses = total_losses + ?, max_win = MAX(max_win, ?) WHERE user_id = ?', (add_bets, add_losses, max_win_candidate, user_id))
        conn.commit()

def update_user_bonus(user_id, bonus_date):
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('UPDATE users SET last_bonus_date = ? WHERE user_id = ?', (bonus_date, user_id))
        conn.commit()

def save_win_number(chat_id, num):
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('INSERT INTO game_history (chat_id, win_number) VALUES (?, ?)', (chat_id, num))
        conn.commit()

def get_private_keyboard(user_id):
    builder = ReplyKeyboardBuilder()
    if user_id == ADMIN_ID:
        builder.row(types.KeyboardButton(text="VIRUS MENU", icon_custom_emoji_id=ID_RED))
    builder.row(types.KeyboardButton(text="Профиль", icon_custom_emoji_id=ID_USER), types.KeyboardButton(text="Бонус", icon_custom_emoji_id=ID_GIFT))
    return builder.as_markup(resize_keyboard=True)

def get_virus_menu_keyboard():
    builder = ReplyKeyboardBuilder()
    builder.row(types.KeyboardButton(text="Выбор Лога (Подкрутка)", icon_custom_emoji_id=ID_TARGET), types.KeyboardButton(text="Шутки над участниками", icon_custom_emoji_id=ID_CLOWN))
    builder.row(types.KeyboardButton(text="Создать конкурс"), types.KeyboardButton(text="РОЗЫГРЫШИ", icon_custom_emoji_id=ID_PARTY))
    builder.row(types.KeyboardButton(text="Вернуть всё как было", icon_custom_emoji_id=ID_GREEN), types.KeyboardButton(text="Назад в меню", icon_custom_emoji_id=ID_BACK))
    return builder.as_markup(resize_keyboard=True)

# ==========================================
# 4. ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ
# ==========================================
def get_mention(user_id):
    user_data = get_user_data(user_id)
    name = str(user_data['name'])
    return f'<a href="tg://user?id={user_id}">{name}</a>'

async def send_long_message(chat_id, lines, headline="", reply_markup=None):
    current_msg = headline if headline else ""
    for line in lines:
        if len(current_msg) + len(line) + 2 > 3800:
            await bot.send_message(chat_id, current_msg, parse_mode="HTML")
            current_msg = line
        else:
            if current_msg: current_msg += "\n" + line
            else: current_msg = line
    if current_msg:
        await bot.send_message(chat_id, current_msg, reply_markup=reply_markup, parse_mode="HTML")

def get_time_until_midnight():
    now = get_msk_now()
    tomorrow = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    remaining = tomorrow - now
    hours, remainder = divmod(remaining.seconds, 3600)
    minutes, _ = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}"

def check_bonus_available(user_id):
    user_data = get_user_data(user_id)
    return user_data['last_bonus_date'] != get_msk_date()

def parse_time_interval(param):
    match = re.match(r"^!*(\d+)([мчдг])$", param.lower())
    if not match: return None
    value = int(match.group(1))
    unit = match.group(2)
    now = get_msk_now()
    if unit == 'м': delta = timedelta(minutes=value)
    elif unit == 'ч': delta = timedelta(hours=value)
    elif unit == 'д': delta = timedelta(days=value)
    elif unit == 'г': delta = timedelta(days=value * 365)
    else: return None
    return (now + delta).strftime("%Y-%m-%d %H:%M:%S")

def is_user_under_lose_joke(user_id):
    if user_id not in losers_blacklist: return False
    if time.time() > losers_blacklist[user_id]:
        del losers_blacklist[user_id]
        return False
    return True

async def check_ban_and_notify(message: types.Message) -> bool:
    user_id = message.from_user.id if message.from_user else 0
    if not user_id or user_id == ADMIN_ID: return False
    banned, until_time, reason = is_user_banned(user_id)
    if banned:
        if message.chat.type == 'private':
            try:
                dt = datetime.strptime(until_time, "%Y-%m-%d %H:%M:%S")
                await bot.send_message(user_id, f"{M_BAN} <b>Вы заблокированы.</b>\nДо: <code>{dt.strftime('%d.%m.%Y в %H:%M')} по МСК</code>\nПричина: <code>{reason}</code>", parse_mode="HTML")
            except: pass
        return True
    return False

def process_claim_bonus(user_id):
    user_data = get_user_data(user_id)
    if not check_bonus_available(user_id):
        return f"Осталось подождать {get_time_until_midnight()} до следующего бонуса"
    if user_data['balance'] >= 70000:
        return f"{M_CANCEL} Бонус доступен только если ваш баланс меньше 70 000 {CURRENCY}!"
    update_user_balance(user_id, user_data['balance'] + 2500)
    update_user_bonus(user_id, get_msk_date())
    return f"Вам начислено: 2500 {CURRENCY}\n\nСледующий бонус будет доступен через {get_time_until_midnight()}"

def apply_bets_safely(chat_id, user_id, collapsed_bets):
    mention = get_mention(user_id)
    current_balance = get_user_data(user_id)['balance']
    if chat_id not in active_bets: active_bets[chat_id] = {}
    if user_id not in active_bets[chat_id]: active_bets[chat_id][user_id] = []
    accepted_lines, failed_lines = [], []
    accepted_any = False

    for bet in collapsed_bets:
        if len(active_bets[chat_id][user_id]) >= 150:
            failed_lines.append(f"{M_CANCEL} Максимальное количество ставок (150) достигнуто!")
            break
        if current_balance < bet['amount']:
            failed_lines.append("Недостаточно баланса для ставки")
            continue
        current_balance -= bet['amount']
        accepted_any = True
        found = False
        for existing in active_bets[chat_id][user_id]:
            if existing['type'] == bet['type']:
                existing['amount'] += bet['amount']
                found = True
                break
        if not found: active_bets[chat_id][user_id].append(bet)
        accepted_lines.append(f"Ставка принята: {mention} {fmt(bet['amount'])} {CURRENCY} на {bet['display']}")

    if accepted_any: update_user_balance(user_id, current_balance)
    return accepted_lines + failed_lines

def force_rollback_999m_user(target_id):
    if target_id not in active_joke_999m: return False
    joke_info = active_joke_999m[target_id]
    snapshot = joke_info["snapshot"]
    start_time = joke_info["start_time"]
    
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT DISTINCT sender_id FROM transfer_logs WHERE receiver_id = ? AND timestamp >= ?', (target_id, start_time))
        affected_users = [r[0] for r in cursor.fetchall()]
        cursor.execute('SELECT DISTINCT receiver_id FROM transfer_logs WHERE sender_id = ? AND timestamp >= ?', (target_id, start_time))
        affected_users.extend([r[0] for r in cursor.fetchall()])
        affected_users.append(target_id)
        
        for uid in set(affected_users):
            if uid in snapshot:
                cursor.execute('UPDATE users SET balance = ? WHERE user_id = ?', (snapshot[uid], uid))
        cursor.execute('DELETE FROM transfer_logs WHERE (sender_id = ? OR receiver_id = ?) AND timestamp >= ?', (target_id, target_id, start_time))
        conn.commit()
        
    if target_id in active_joke_999m:
        del active_joke_999m[target_id]
    return True

def start_temporary_balance_timer(target_id, total_seconds, time_display_text):
    async def rollback():
        await asyncio.sleep(total_seconds) 
        if target_id in active_joke_999m:
            force_rollback_999m_user(target_id)
            try: await bot.send_message(ADMIN_ID, f"⏳ <b>Шутка окончена!</b>\nВремя ({time_display_text}) прошло. Балансы пользователя <code>{target_id}</code> возвращены.", parse_mode="HTML")
            except: pass
    asyncio.create_task(rollback())

# ==========================================
# 5. КОМАНДА ТОП 
# ==========================================
@dp.message(F.text.cast(str).lower().strip().in_(['топ', '/топ']))
async def show_chat_top(message: types.Message):
    if await check_ban_and_notify(message): return
    if message.chat.type == 'private':
        await message.reply("Пожалуйста играйте в группах")
        return

    chat_id = message.chat.id
    init_user(message.from_user)

    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT user_id, balance, name FROM users ORDER BY balance DESC')
        all_global_users = cursor.fetchall()

    top_lines = []
    rank = 1

    for row in all_global_users:
        uid, bal, name = row
        if rank > 10: break
        
        in_chat = False
        try:
            member = await bot.get_chat_member(chat_id, uid)
            if member.status in ['creator', 'administrator', 'member']:
                in_chat = True
        except: pass

        if in_chat:
            top_lines.append(f"{rank}. <b>{name}</b> — {fmt(bal)} {CURRENCY}")
            rank += 1

    if not top_lines:
        await message.answer(f"{M_TROPHY} <b>Топ игроков чата</b>\n\nВ этом чате пока никто не зарегистрирован.", parse_mode="HTML")
    else:
        output = f"{M_TROPHY} <b>Топ-10 игроков чата</b>\n\n" + "\n".join(top_lines)
        await message.answer(output, parse_mode="HTML")

# ==========================================
# 6. РУЛЕТКА
# ==========================================
@dp.message(F.chat.type != 'private', F.text.as_('text'), lambda m: m.text.split() and m.text.split()[0].isdigit())
async def place_bet(message: types.Message, text: str):
    if await check_ban_and_notify(message): return
        
    chat_id = message.chat.id
    if chat_id in is_spinning and is_spinning[chat_id]: return  
    init_user(message.from_user)
    user_id = message.from_user.id
    tokens = text.lower().split()
    try: bet_amount = int(tokens[0])
    except: return
    if bet_amount <= 0: return

    parsed_targets = []
    for target in tokens[1:]:
        grid_type = None
        if target in ['к', 'красный', 'red']: grid_type, display_name, multiplier = 'color_red', 'RED', 2
        elif target in ['ч', 'черный', 'black']: grid_type, display_name, multiplier = 'black', 'BLACK', 2
        elif target in ['одд', 'odd', 'нечетное', 'нечётное']: grid_type, display_name, multiplier = 'size_odd', 'ODD', 2
        elif target in ['евен', 'even', 'четное', 'чётное']: grid_type, display_name, multiplier = 'size_even', 'EVEN', 2
        elif '-' in target:
            try:
                start, end = map(int, target.split('-'))
                if 0 <= start <= 36 and 0 <= end <= 36 and start < end:
                    grid_type = f"range_{start}_{end}"
                    display_name = f"{start}-{end}"
                    multiplier = round(36 / ((end - start) + 1), 2)
            except: pass
        elif target.isdigit() and 0 <= int(target) <= 36:
            grid_type, display_name, multiplier = f"num_{target}", f"{target}", 36

        if grid_type:
            parsed_targets.append({'type': grid_type, 'display': display_name, 'mult': multiplier, 'amount': bet_amount})

    if not parsed_targets: return
    combined_list = []
    seen_types = set()
    for b in parsed_targets:
        if b['type'] not in seen_types:
            b_copy = b.copy()
            b_copy['amount'] = sum(x['amount'] for x in parsed_targets if x['type'] == b['type'])
            combined_list.append(b_copy)
            seen_types.add(b['type'])

    responses = apply_bets_safely(chat_id, user_id, combined_list)
    if responses:
        if chat_id not in round_start_time or round_start_time[chat_id] == 0: round_start_time[chat_id] = time.time()
        await send_long_message(chat_id, responses)

@dp.message(F.chat.type != 'private', F.text.cast(str).lower().strip().in_(['го', 'гоу', 'go']))
async def spin_roulette(message: types.Message):
    if await check_ban_and_notify(message): return
    chat_id = message.chat.id
    global is_spinning, round_start_time, forced_chat_numbers
    if chat_id in is_spinning and is_spinning[chat_id]: return  
    init_user(message.from_user)
    mention = get_mention(message.from_user.id)

    if chat_id not in active_bets or not any(active_bets[chat_id].values()):
        await message.answer(f"{M_CANCEL} Не найдено ни одной активной ставки, {mention}!", parse_mode="HTML")
        return

    elapsed_time = time.time() - round_start_time.get(chat_id, 0)
    if elapsed_time < ROUND_DURATION:
        await message.answer(f"Ошибка. Закончить раунд можно через {int(ROUND_DURATION - elapsed_time)} секунд", parse_mode="HTML")
        return

    is_spinning[chat_id] = True
    try: gif_msg = await bot.send_animation(chat_id, GIF_URL)
    except: gif_msg = await bot.send_message(chat_id, "🎰 Рулетка крутится...", parse_mode="HTML")
    await asyncio.sleep(5)
    try: await bot.delete_message(chat_id, gif_msg.message_id)
    except: pass

    winning_number = None
    if chat_id in forced_chat_numbers and forced_chat_numbers[chat_id] is not None:
        winning_number = forced_chat_numbers[chat_id]
        del forced_chat_numbers[chat_id]  

    if winning_number is None:
        players_in_room = [uid for uid, bets in active_bets[chat_id].items() if bets]
        has_joke_victim = any(is_user_under_lose_joke(uid) for uid in players_in_room)
        
        if has_joke_victim:
            if len(players_in_room) == 1:
                victim_id = players_in_room[0]
                loser_numbers = set()
                for bet in active_bets[chat_id][victim_id]:
                    b_type = bet['type']
                    if b_type.startswith('num_'): loser_numbers.add(int(b_type.replace('num_', '')))
                    elif b_type == 'color_red': loser_numbers.update([k for k, v in ROULETTE_MAP.items() if v[1] == 'RED'])
                    elif b_type == 'black': loser_numbers.update([k for k, v in ROULETTE_MAP.items() if v[1] == 'BLACK'])
                    elif b_type == 'size_odd': loser_numbers.update([k for k, v in ROULETTE_MAP.items() if v[2] == 'odd'])
                    elif b_type == 'size_even': loser_numbers.update([k for k, v in ROULETTE_MAP.items() if v[2] == 'even'])
                    elif b_type.startswith('range_'):
                        _, start, end = b_type.split('_')
                        loser_numbers.update(range(int(start), int(end) + 1))
                
                safe_choices = [n for n in range(37) if n not in loser_numbers]
                if safe_choices: winning_number = random.choice(safe_choices)
            else:
                winning_number = random.randint(0, 36)

    if winning_number is None: winning_number = random.randint(0, 36)

    save_win_number(chat_id, winning_number) 
    emoji, color_text, parity = ROULETTE_MAP[winning_number]
    lines_all_bets, lines_winners = [], []
    if chat_id not in last_bets_db: last_bets_db[chat_id] = {}

    for uid, bets in active_bets[chat_id].items():
        if bets: last_bets_db[chat_id][uid] = bets

    for user_id, bets in list(active_bets[chat_id].items()):
        player_mention = get_mention(user_id)
        current_balance = get_user_data(user_id)['balance']
        round_bets_sum, round_losses_sum, round_max_win = 0, 0, 0
        is_victim = is_user_under_lose_joke(user_id)
        
        for bet in bets:
            lines_all_bets.append(f"{player_mention} {fmt(bet['amount'])} {CURRENCY} на {bet['display']}")
            round_bets_sum += bet['amount']
            is_win = False
            b_type = bet['type']
            if b_type == 'color_red' and color_text == 'RED': is_win = True
            elif b_type == 'black' and color_text == 'BLACK': is_win = True
            elif b_type == 'size_odd' and parity == 'odd': is_win = True
            elif b_type == 'size_even' and parity == 'even': is_win = True
            elif b_type.startswith('num_') and winning_number == int(b_type.replace('num_', '')): is_win = True
            elif b_type.startswith('range_'):
                _, start, end = b_type.split('_')
                if int(start) <= winning_number <= int(end): is_win = True

            if is_win:
                if is_victim: round_losses_sum += bet['amount']
                else:
                    win_sum = int(bet['amount'] * bet['mult'])
                    current_balance += win_sum
                    round_max_win = max(round_max_win, win_sum)
                    lines_winners.append(f"💰 {player_mention} выиграл {fmt(win_sum)} на {bet['display']}")
            else:
                round_losses_sum += bet['amount']
                
        update_user_balance(user_id, current_balance)
        update_user_stats(user_id, round_bets_sum, round_losses_sum, round_max_win)

    active_bets[chat_id].clear()
    round_start_time[chat_id] = 0
    
    builder = InlineKeyboardBuilder()
    builder.row(
        types.InlineKeyboardButton(text="Повторить", callback_data="btn_repeat", icon_custom_emoji_id=ID_REPEAT),
        types.InlineKeyboardButton(text="Удвоить", callback_data="btn_double", icon_custom_emoji_id=ID_X2)
    )
    
    final_text_lines = [f"Рулетка: {winning_number}{emoji}"]
    if lines_all_bets: final_text_lines.extend(lines_all_bets)
    if lines_winners:
        final_text_lines.append("")
        final_text_lines.extend(lines_winners)
    await send_long_message(chat_id, final_text_lines, reply_markup=builder.as_markup())
    is_spinning[chat_id] = False

# ==========================================
# 7. VIRUS MENU И АДМИН-СТЕЙТЫ
# ==========================================
@dp.message(F.chat.type == 'private', F.from_user.id == ADMIN_ID, F.text.in_(["🔴 VIRUS MENU", "VIRUS MENU"]))
async def cmd_virus_menu(message: types.Message):
    if ADMIN_ID not in admin_states: admin_states[ADMIN_ID] = {}
    await message.answer("🔴 <b>VIRUS MENU</b>\nСистема управления готова.", reply_markup=get_virus_menu_keyboard(), parse_mode="HTML")

@dp.message(F.chat.type == 'private', F.from_user.id == ADMIN_ID, F.text == "Назад в меню")
async def cmd_virus_back(message: types.Message):
    if ADMIN_ID in admin_states: admin_states[ADMIN_ID].clear()
    await message.answer("Вы вернулись в главное меню.", reply_markup=get_private_keyboard(ADMIN_ID))

@dp.message(F.chat.type == 'private', F.from_user.id == ADMIN_ID, F.text == "В Вирус Меню")
async def cmd_virus_to_vmenu(message: types.Message):
    if ADMIN_ID in admin_states: admin_states[ADMIN_ID].clear()
    await message.answer("Назад в VIRUS MENU.", reply_markup=get_virus_menu_keyboard())

@dp.message(F.chat.type == 'private', F.from_user.id == ADMIN_ID, F.text == "Выбор Лога (Подкрутка)")
async def admin_choose_log_chat(message: types.Message):
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT DISTINCT chat_id FROM game_history')
        chat_ids = [r[0] for r in cursor.fetchall()]
    if not chat_ids:
        await message.answer("❌ Игр в группах еще не зафиксировано.", reply_markup=get_virus_menu_keyboard())
        return
    builder = ReplyKeyboardBuilder()
    for cid in chat_ids:
        try:
            chat_info = await bot.get_chat(cid)
            title = chat_info.title if chat_info.title else f"Чат {cid}"
        except: title = f"Группа ID: {cid}"
        builder.row(types.KeyboardButton(text=f"🌐 {title} | {cid}"))
    builder.row(types.KeyboardButton(text="В Вирус Меню", icon_custom_emoji_id=ID_BACK))
    admin_states[ADMIN_ID] = {'state': 'waiting_chat_selection'}
    await message.answer("Выберите чат для заказа числа:", reply_markup=builder.as_markup(resize_keyboard=True), parse_mode="HTML")

@dp.message(F.chat.type == 'private', F.from_user.id == ADMIN_ID, lambda m: admin_states.get(ADMIN_ID, {}).get('state') == 'waiting_chat_selection')
async def handle_admin_chat_selection(message: types.Message):
    if " | " not in message.text:
        await message.answer("Пожалуйста, выберите чат, используя клавиатуру ниже.")
        return
    try:
        chat_id = int(message.text.split(" | ")[-1])
        admin_states[ADMIN_ID] = {'state': 'waiting_forced_number', 'target_chat_id': chat_id}
        await message.answer(f"Выбран чат: <code>{chat_id}</code>\nВведите число от 0 до 36 для следующего раунда:", parse_mode="HTML")
    except ValueError:
        await message.answer("Произошла ошибка при определении ID чата.")

@dp.message(F.chat.type == 'private', F.from_user.id == ADMIN_ID, lambda m: admin_states.get(ADMIN_ID, {}).get('state') == 'waiting_forced_number')
async def handle_admin_forced_number(message: types.Message):
    state_data = admin_states.get(ADMIN_ID, {})
    chat_id = state_data.get('target_chat_id')
    try:
        num = int(message.text.strip())
        if not (0 <= num <= 36): raise ValueError
        forced_chat_numbers[chat_id] = num
        admin_states[ADMIN_ID].clear()
        await message.answer(f"🎯 Число <b>{num}</b> успешно заказано для чата <code>{chat_id}</code>!", reply_markup=get_virus_menu_keyboard(), parse_mode="HTML")
    except ValueError:
        await message.answer("Ошибка! Введите целое число от 0 до 36.")

@dp.message(F.chat.type == 'private', F.from_user.id == ADMIN_ID, F.text == "Шутки над участниками")
async def admin_jokes_main(message: types.Message):
    builder = ReplyKeyboardBuilder()
    builder.row(types.KeyboardButton(text="Выбрать жертву из списка", request_users=types.KeyboardButtonRequestUsers(request_id=1, user_is_bot=False, max_quantity=1)))
    builder.row(types.KeyboardButton(text="В Вирус Меню", icon_custom_emoji_id=ID_BACK))
    await message.answer("🤡 Нажмите кнопку ниже, чтобы выбрать игрока прямо из списка диалогов Telegram:", reply_markup=builder.as_markup(resize_keyboard=True))

@dp.message(F.from_user.id == ADMIN_ID, F.users_shared)
async def handle_shared_user(message: types.Message):
    shared_user_id = message.users_shared.users[0].user_id
    u_data = get_user_data(shared_user_id)
    
    builder = InlineKeyboardBuilder()
    builder.row(
        types.InlineKeyboardButton(text="Вечно проигрывать", callback_data=f"joke_action_lose_{shared_user_id}", icon_custom_emoji_id=ID_LOSS),
        types.InlineKeyboardButton(text="Баланс 999 млн", callback_data=f"joke_action_999m_{shared_user_id}", icon_custom_emoji_id=ID_MONEY)
    )
    builder.row(types.InlineKeyboardButton(text="Назад", callback_data="joke_action_cancel", icon_custom_emoji_id=ID_BACK))
    
    await message.answer(f"🎯 <b>Жертва выбрана через Telegram!</b>\nНик: {u_data['name']}\nID: <code>{shared_user_id}</code>", reply_markup=builder.as_markup(), parse_mode="HTML")

@dp.message(F.chat.type == 'private', F.from_user.id == ADMIN_ID, F.text == "Вернуть всё как было")
async def admin_rollback_panel(message: types.Message):
    builder = InlineKeyboardBuilder()
    for uid in list(active_joke_999m.keys()):
        udata = get_user_data(uid)
        builder.row(types.InlineKeyboardButton(text=f"{udata['name']} (999M)", callback_data=f"clear_single_999m_{uid}", icon_custom_emoji_id=ID_MONEY))
    now_ts = time.time()
    for uid, until in list(losers_blacklist.items()):
        if until > now_ts:
            udata = get_user_data(uid)
            builder.row(types.InlineKeyboardButton(text=f"{udata['name']} (Слив)", callback_data=f"clear_single_lose_{uid}", icon_custom_emoji_id=ID_LOSS))
    builder.row(types.InlineKeyboardButton(text="Освободить всё", callback_data="clear_all_jokes_action", icon_custom_emoji_id=ID_BOOM))
    builder.row(types.InlineKeyboardButton(text="Закрыть панель", callback_data="joke_action_cancel", icon_custom_emoji_id=ID_CANCEL))
    await message.answer("🛠 <b>Панель управления отменой шуток</b>", reply_markup=builder.as_markup(), parse_mode="HTML")

# ==========================================
# 8. СТРАТЕГИИ ВЫПОЛНЕНИЯ ШУТОК И ИХ ОТМЕНА
# ==========================================
async def execute_999m_joke(target_id, total_seconds, time_display_text):
    snapshot = {}
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT user_id, balance FROM users')
        for r in cursor.fetchall(): snapshot[r[0]] = r[1]
    old_balance = snapshot.get(target_id, 3000)
    active_joke_999m[target_id] = {"snapshot": snapshot, "start_time": time.time(), "until": time.time() + total_seconds}
    update_user_balance(target_id, old_balance + 999000000)
    start_temporary_balance_timer(target_id, total_seconds, time_display_text)
    await bot.send_message(ADMIN_ID, f"🔥 Баланс 999 млн выдан на {time_display_text}!", reply_markup=get_virus_menu_keyboard(), parse_mode="HTML")

async def execute_lose_joke(target_id, total_seconds, time_display_text):
    losers_blacklist[target_id] = time.time() + total_seconds
    await bot.send_message(ADMIN_ID, f"📉 Режим полного слива включен на {time_display_text}!", reply_markup=get_virus_menu_keyboard(), parse_mode="HTML")

@dp.callback_query(F.data.startswith("joke_action_"))
async def handle_joke_inline_callbacks(call: types.CallbackQuery):
    if call.from_user.id != ADMIN_ID: return
    data_parts = call.data.split("_")
    action = data_parts[2]
    if action == "cancel":
        try: await bot.delete_message(ADMIN_ID, call.message.message_id)
        except: pass
        await bot.send_message(ADMIN_ID, "Панель закрыта.", reply_markup=get_virus_menu_keyboard())
        return
    target_id = int(data_parts[3])
    builder = InlineKeyboardBuilder()
    builder.row(
        types.InlineKeyboardButton(text="5 минут", callback_data=f"joke_time_{action}_5m_{target_id}", icon_custom_emoji_id=ID_WAIT),
        types.InlineKeyboardButton(text="10 минут", callback_data=f"joke_time_{action}_10m_{target_id}", icon_custom_emoji_id=ID_WAIT),
        types.InlineKeyboardButton(text="20 минут", callback_data=f"joke_time_{action}_20m_{target_id}", icon_custom_emoji_id=ID_WAIT)
    )
    builder.row(types.InlineKeyboardButton(text="Своё время", callback_data=f"joke_time_{action}_custom_{target_id}", icon_custom_emoji_id=ID_TOOLS))
    await bot.edit_message_text(text="⏳ Время шутки:", chat_id=ADMIN_ID, message_id=call.message.message_id, reply_markup=builder.as_markup())

@dp.callback_query(F.data.startswith("joke_time_"))
async def handle_joke_time_callbacks(call: types.CallbackQuery):
    if call.from_user.id != ADMIN_ID: return
    data_parts = call.data.split("_")
    joke_type = data_parts[2]  
    time_type = data_parts[3]  
    target_id = int(data_parts[4])
    try: await bot.delete_message(ADMIN_ID, call.message.message_id)
    except: pass
    if time_type == "5m":
        if joke_type == "999m": await execute_999m_joke(target_id, 300, "5 минут")
        else: await execute_lose_joke(target_id, 300, "5 минут")
    elif time_type == "10m":
        if joke_type == "999m": await execute_999m_joke(target_id, 600, "10 минут")
        else: await execute_lose_joke(target_id, 600, "10 минут")
    elif time_type == "20m":
        if joke_type == "999m": await execute_999m_joke(target_id, 1200, "20 минут")
        else: await execute_lose_joke(target_id, 1200, "20 минут")
    elif time_type == "custom":
        admin_states[ADMIN_ID] = {'state': 'waiting_custom_joke_time', 'target_user_id': target_id, 'joke_type': joke_type}
        await bot.send_message(ADMIN_ID, "📝 Введите время (например: <code>!15м</code>):", reply_markup=types.ReplyKeyboardRemove(), parse_mode="HTML")

@dp.message(F.chat.type == 'private', F.from_user.id == ADMIN_ID, lambda m: admin_states.get(ADMIN_ID, {}).get('state') == 'waiting_custom_joke_time')
async def handle_admin_custom_joke_time(message: types.Message):
    state_data = admin_states.get(ADMIN_ID, {})
    target_id = state_data.get('target_user_id')
    joke_type = state_data.get('joke_type')
    
    time_str = message.text.strip()
    parsed_date = parse_time_interval(time_str)
    if not parsed_date:
        await message.answer("Неверный формат времени! Введите строку вроде <code>!15м</code> или <code>1ч</code>.", parse_mode="HTML")
        return
        
    try:
        dt = datetime.strptime(parsed_date, "%Y-%m-%d %H:%M:%S")
        total_seconds = int((dt - get_msk_now()).total_seconds())
        if total_seconds <= 0: raise ValueError
    except:
        await message.answer("Ошибка парсинга времени.")
        return

    admin_states[ADMIN_ID].clear()
    if joke_type == "999m": await execute_999m_joke(target_id, total_seconds, time_str)
    else: await execute_lose_joke(target_id, total_seconds, time_str)

@dp.callback_query(lambda call: call.data.startswith("clear_single_") or call.data == "clear_all_jokes_action")
async def handle_rollbacks_and_clears(call: types.CallbackQuery):
    if call.from_user.id != ADMIN_ID: return
    if call.data == "clear_all_jokes_action":
        count_999m = 0
        for uid in list(active_joke_999m.keys()):
            if force_rollback_999m_user(uid): count_999m += 1
        count_lose = len(losers_blacklist)
        losers_blacklist.clear()
        await bot.edit_message_text(text=f"💥 Все шутки отменены! Сброшено 999M: {count_999m}, Сливов: {count_lose}", chat_id=ADMIN_ID, message_id=call.message.message_id)
        return
    data_parts = call.data.split("_")
    j_type = data_parts[2]
    target_id = int(data_parts[3])
    if j_type == "999m" and target_id in active_joke_999m: force_rollback_999m_user(target_id)
    elif j_type == "lose" and target_id in losers_blacklist: del losers_blacklist[target_id]
    
    try: await bot.delete_message(ADMIN_ID, call.message.message_id)
    except: pass
    await admin_rollback_panel(call.message)

# ==========================================
# 9. СТАНДАРТНЫЕ КОМАНДЫ
# ==========================================
@dp.message(Command('start'))
async def cmd_start(message: types.Message):
    if await check_ban_and_notify(message): return
    init_user(message.from_user)
    user_id = message.from_user.id
    
    if message.text and "bonus" in message.text:
        await message.answer(process_claim_bonus(user_id), reply_markup=get_private_keyboard(user_id), parse_mode="HTML")
        return

    if message.text and len(message.text.split()) > 1:
        payload = message.text.split()[1]
        if payload.startswith("join_"):
            try:
                gv_id = int(payload.split("_")[1])
                await process_user_direct_join(message, gv_id)
                return
            except: pass

    if message.chat.type == 'private':
        if user_id == ADMIN_ID: admin_states[ADMIN_ID] = {}
        await message.answer("Добро пожаловать в меню бота!", reply_markup=get_private_keyboard(user_id))

@dp.message(F.chat.type == 'private', F.text == "Бонус")
async def private_bonus(message: types.Message):
    if await check_ban_and_notify(message): return
    init_user(message.from_user)
    await message.answer(process_claim_bonus(message.from_user.id), reply_markup=get_private_keyboard(message.from_user.id), parse_mode="HTML")

@dp.message(F.chat.type == 'private', F.text.cast(str).lower().in_(["профиль", "/профиль"]))
async def private_profile(message: types.Message):
    if await check_ban_and_notify(message): return
    init_user(message.from_user)
    user_id = message.from_user.id
    data = get_user_data(user_id)
    response = f"{M_USER} Ник: {data['name']}\n{M_ID} ID: {user_id}\n{M_MONEY} Баланс: {fmt(data['balance'])} {CURRENCY}\n🎰 Все ставки: {fmt(data['total_bets'])} {CURRENCY}\n🏆 Выигрыш: {fmt(data['max_win'])} {CURRENCY}"
    await message.answer(response, reply_markup=get_private_keyboard(user_id), parse_mode="HTML")

@dp.message(F.text.cast(str).lower().strip() == 'б')
async def check_balance(message: types.Message):
    if await check_ban_and_notify(message): return
    init_user(message.from_user)
    user_id = message.from_user.id
    user_data = get_user_data(user_id)
    markup = None
    if user_data['balance'] <= 69999 and check_bonus_available(user_id):
        builder = InlineKeyboardBuilder()
        bot_info = await bot.get_me()
        builder.row(types.InlineKeyboardButton(text="Бонус", url=f"t.me/{bot_info.username}?start=bonus", icon_custom_emoji_id=ID_GIFT))
        markup = builder.as_markup()
    await message.answer(f"{get_mention(user_id)}\n{M_MONEY} Баланс: {fmt(user_data['balance'])} {CURRENCY}", reply_markup=markup, parse_mode="HTML")

@dp.message(F.text.cast(str).lower().strip() == 'отмена')
async def cancel_bets(message: types.Message):
    if message.chat.type == 'private':
        await message.reply("Пожалуйста играйте в группах")
        return
    if message.chat.id in is_spinning and is_spinning[message.chat.id]: return  
    init_user(message.from_user)
    user_id = message.from_user.id
    mention = get_mention(user_id)
    if message.chat.id not in active_bets or user_id not in active_bets[message.chat.id] or not active_bets[message.chat.id][user_id]:
        await message.answer(f"Не найдено активных ставок {mention}", parse_mode="HTML")
        return
    returned_amount = sum(bet['amount'] for bet in active_bets[message.chat.id][user_id])
    update_user_balance(user_id, get_user_data(user_id)['balance'] + returned_amount)
    active_bets[message.chat.id][user_id] = []
    if not any(active_bets[message.chat.id].values()): round_start_time[message.chat.id] = 0
    await message.answer(f"Ставки отменены {mention}", parse_mode="HTML")

@dp.message(F.text.cast(str).lower().strip() == 'лог')
async def show_log(message: types.Message):
    if await check_ban_and_notify(message): return
    if message.chat.type == 'private':
        await message.reply("Пожалуйста играйте в группах")
        return
    history = get_roulette_history(message.chat.id)
    if not history: return
    await message.answer("\n".join([f"{num}{ROULETTE_MAP[num][0]}" for num in history]), parse_mode="HTML")

# ==========================================
# 10. МИНЫ И ПЕРЕВОДЫ
# ==========================================
def make_mines_keyboard(user_id, game, state="play"):
    builder = InlineKeyboardBuilder()
    for i in range(5):
        row_btns = []
        for j in range(5):
            idx = i * 5 + j
            callback_data = f"mine_click_{user_id}_{idx}"
            if state == "play":
                if idx in game["uncovered"]: row_btns.append(types.InlineKeyboardButton(text=" ", callback_data=callback_data, icon_custom_emoji_id=ID_CHECK))
                else: row_btns.append(types.InlineKeyboardButton(text=" ", callback_data=callback_data, icon_custom_emoji_id=ID_QUESTION))
            elif state == "lose":
                if idx in game["mines"]: row_btns.append(types.InlineKeyboardButton(text=" ", callback_data="mine_disabled", icon_custom_emoji_id=ID_BOMB))
                elif idx in game["uncovered"]: row_btns.append(types.InlineKeyboardButton(text=" ", callback_data="mine_disabled", icon_custom_emoji_id=ID_CHECK))
                else: row_btns.append(types.InlineKeyboardButton(text=" ", callback_data="mine_disabled"))
            elif state == "win":
                if idx in game["uncovered"]: row_btns.append(types.InlineKeyboardButton(text=" ", callback_data="mine_disabled", icon_custom_emoji_id=ID_CHECK))
                elif idx in game["mines"]: row_btns.append(types.InlineKeyboardButton(text=" ", callback_data="mine_disabled", icon_custom_emoji_id=ID_BOMB))
                else: row_btns.append(types.InlineKeyboardButton(text=" ", callback_data="mine_disabled"))
        builder.row(*row_btns)
    if state == "play":
        if len(game["uncovered"]) == 0: builder.row(types.InlineKeyboardButton(text="Отмена", callback_data=f"mine_claim_{user_id}", icon_custom_emoji_id=ID_CANCEL))
        else: builder.row(types.InlineKeyboardButton(text="Забрать", callback_data=f"mine_claim_{user_id}", icon_custom_emoji_id=ID_CLAIM))
    return builder.as_markup()

@dp.message(F.text.cast(str).lower().startswith('мины '))
async def start_mines_game(message: types.Message):
    if await check_ban_and_notify(message): return
    if message.chat.type == 'private':
        await message.reply("Пожалуйста играйте в группах")
        return
        
    init_user(message.from_user)
    user_id = message.from_user.id
    tokens = message.text.split()
    async with mines_lock:
        if db_get_mine_game(user_id) is not None: return
        try: bet_amount = int(tokens[1])
        except: return
        if bet_amount <= 0: return
        user_balance = get_user_data(user_id)['balance']
        if user_balance < bet_amount: return
        update_user_balance(user_id, user_balance - bet_amount)
        game_data = {"chat_id": message.chat.id, "bet": bet_amount, "mines": random.sample(range(25), 6), "uncovered": [], "message_id": 0}
        db_save_mine_game(user_id, game_data)
    
    mention = get_mention(user_id)
    text_start = f"{mention}, вы начали игру минное поле!\n💰Ставка: {fmt(bet_amount)} {CURRENCY}"
    sent_msg = await message.answer(text_start, reply_markup=make_mines_keyboard(user_id, game_data, "play"), parse_mode="HTML")
    game_data["message_id"] = sent_msg.message_id
    db_save_mine_game(user_id, game_data)

@dp.callback_query(F.data.startswith("mine_"))
async def handle_mines_callbacks(call: types.CallbackQuery):
    user_id = call.from_user.id
    data_parts = call.data.split("_")
    action = data_parts[1]
    if action == "disabled": return
    if user_id != int(data_parts[2]): return
    game = db_get_mine_game(user_id)
    if game is None: return
    
    init_user(call.from_user)
    mention = get_mention(user_id)
    
    if action == "click":
        idx = int(data_parts[3])
        if idx in game["uncovered"]: return
        if idx in game["mines"]:
            update_user_stats(user_id, game["bet"], game["bet"], 0)
            try: await bot.edit_message_text(text=f"💥 {mention}, вы подорвались!", chat_id=game["chat_id"], message_id=game["message_id"], reply_markup=make_mines_keyboard(user_id, game, "lose"), parse_mode="HTML")
            except: pass
            db_delete_mine_game(user_id) 
            return
        game["uncovered"].append(idx)
        mult = MINES_MULTIPLIERS[len(game["uncovered"])]
        
        text_step = (
            f"{mention}, вы начали игру минное поле!\n"
            f"💰Ставка: {fmt(game['bet'])}\n"
            f"💵Выигрыш: x{mult} | {fmt(int(game['bet'] * mult))} {CURRENCY}"
        )
        try: await bot.edit_message_text(text=text_step, chat_id=game["chat_id"], message_id=game["message_id"], reply_markup=make_mines_keyboard(user_id, game, "play"), parse_mode="HTML")
        except: pass
        db_save_mine_game(user_id, game)
        
    elif action == "claim":
        count = len(game["uncovered"])
        if count == 0: 
            update_user_balance(user_id, get_user_data(user_id)['balance'] + game["bet"])
            try: await bot.edit_message_text(text=f"{mention} Игра отменена", chat_id=game["chat_id"], message_id=game["message_id"], parse_mode="HTML")
            except: pass
            db_delete_mine_game(user_id)
            return
        mult = MINES_MULTIPLIERS[count]
        win_cash = int(game["bet"] * mult)
        update_user_balance(user_id, get_user_data(user_id)['balance'] + win_cash)
        update_user_stats(user_id, game["bet"], 0, win_cash)
        
        text_win = f"{mention}, вы забрали выигрыш!\n💰Сумма: {fmt(win_cash)} {CURRENCY}"
        try: await bot.edit_message_text(text=text_win, chat_id=game["chat_id"], message_id=game["message_id"], reply_markup=make_mines_keyboard(user_id, game, "win"), parse_mode="HTML")
        except: pass
        db_delete_mine_game(user_id)

@dp.message(F.text.cast(str).lower().startswith('п '))
async def transfer_currency(message: types.Message):
    sender_id = message.from_user.id if message.from_user else 0
    if not sender_id or is_user_banned(sender_id)[0]: return
    tokens = message.text.split()
    target_id, amount = None, 0
    if message.reply_to_message:
        target_id = message.reply_to_message.from_user.id
        try: amount = int(tokens[1])
        except: return
    else:
        if len(tokens) < 3: return
        try: 
            target_id = int(tokens[1])
            amount = int(tokens[2])
        except: return
    if sender_id == target_id or amount <= 0: return
    init_user(message.from_user)
    
    async with db_lock:
        if get_user_data(sender_id)['balance'] < amount: return
        update_user_balance(sender_id, get_user_data(sender_id)['balance'] - amount)
        update_user_balance(target_id, get_user_data(target_id)['balance'] + amount)
        log_transfer(sender_id, target_id, amount)
    await message.answer(f"{get_mention(sender_id)} перевел {fmt(amount)} {CURRENCY} для {get_mention(target_id)}", parse_mode="HTML")

@dp.message(F.reply_to_message, F.from_user.id == ADMIN_ID, F.text.startswith('+'))
async def add_balance_admin(message: types.Message):
    try:
        amount = int(message.text.replace('+', '').strip())
        target_user = message.reply_to_message.from_user
        init_user(target_user)
        update_user_balance(target_user.id, get_user_data(target_user.id)['balance'] + amount)
        await message.answer(f"✔️ Начислено {fmt(amount)} {CURRENCY}!", parse_mode="HTML")
    except: pass

# ==========================================
# 11. ПРОМОКОДЫ (СОЗДАНИЕ И АВТОРИЗАЦИЯ)
# ==========================================
async def process_promo_creation_logic(message: types.Message):
    if await check_ban_and_notify(message): return
    chat_id = message.chat.id
    tokens = message.text.split()
    if len(tokens) < 4: return
    code = tokens[1].upper().replace('/', '').replace('#', '')
    try: amount = int(tokens[2])
    except: return
    limit_or_time = tokens[3]
    max_uses = 999999999
    expires_at = ""
    time_parsed = parse_time_interval(limit_or_time)
    if time_parsed: expires_at = time_parsed
    else:
        try: max_uses = int(limit_or_time)
        except: return
    chat_title = message.chat.title if message.chat.title else "Канал/Чат"
    
    try: await bot.delete_message(chat_id, message.message_id)
    except: pass
    
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('INSERT INTO pending_promos (code, amount, max_uses, source_chat_id, source_chat_title, expires_at, status) VALUES (?, ?, ?, ?, ?, ?, \'pending\')', (code, amount, max_uses, chat_id, chat_title, expires_at))
        pending_id = cursor.lastrowid
        conn.commit()
        
    builder = InlineKeyboardBuilder()
    builder.row(
        types.InlineKeyboardButton(text="Да", callback_data=f"auth_promo_yes_{pending_id}", icon_custom_emoji_id=ID_GREEN),
        types.InlineKeyboardButton(text="Нет", callback_data=f"auth_promo_no_{pending_id}", icon_custom_emoji_id=ID_RED)
    )
    
    admin_notification = f"{M_WARN} <a>Попытка создания промокода: #{code}</a>\n{M_FIRE} <a>в канале {chat_title}</a>"
    await bot.send_message(ADMIN_ID, text=admin_notification, reply_markup=builder.as_markup(), parse_mode='HTML')

@dp.message(F.text.cast(str).lower().startswith('+промо'), F.from_user.id == ADMIN_ID)
async def chat_promo_request(message: types.Message): await process_promo_creation_logic(message)

@dp.channel_post(F.text.cast(str).lower().startswith('+промо'))
async def channel_promo_request(message: types.Message): await process_promo_creation_logic(message)

@dp.callback_query(F.data.startswith("auth_promo_"))
async def handle_promo_verification(call: types.CallbackQuery):
    if call.from_user.id != ADMIN_ID: return
    data_parts = call.data.split("_")
    decision = data_parts[2]
    pending_id = int(data_parts[3])
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT code, amount, max_uses, source_chat_id, source_chat_title, expires_at, status FROM pending_promos WHERE id = ?', (pending_id,))
        row = cursor.fetchone()
    if not row or row[6] != 'pending': return
    code, amount, max_uses, chat_id, chat_title, expires_at, _ = row
    if decision == "yes":
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("UPDATE pending_promos SET status = 'approved' WHERE id = ?", (pending_id,))
            cursor.execute('INSERT OR REPLACE INTO promocodes (code, amount, max_uses, current_uses, used_users, source_chat_id, source_chat_title, expires_at) VALUES (?, ?, ?, 0, \'\', ?, ?, ?)', (code, amount, max_uses, chat_id, chat_title, expires_at))
            conn.commit()
        
        promo_msg = f"{M_GIFT} <b>Новый промокод!</b>\n\n{M_FIRE} Промокод: #<code>{code}</code>\n{M_MONEY} Награда: <b>{fmt(amount)} {CURRENCY}</b>\n"
        if expires_at:
            try:
                dt = datetime.strptime(expires_at, "%Y-%m-%d %H:%M:%S")
                promo_msg += f"{M_WAIT} До: <b>{dt.strftime('%d.%m.%Y %H:%M')} МСК</b>\n"
            except: pass
        if max_uses < 999999999:
            promo_msg += f"{M_USER} Лимит: <b>{fmt(max_uses)} активаций</b>\n"
            
        try: await bot.send_message(chat_id, promo_msg, parse_mode='HTML')
        except: pass
        await bot.edit_message_text(text="✔️ Подтвержден!", chat_id=ADMIN_ID, message_id=call.message.message_id, parse_mode='HTML')
    elif decision == "no":
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("UPDATE pending_promos SET status = 'rejected' WHERE id = ?", (pending_id,))
            conn.commit()
        await bot.edit_message_text(text="❌ Отклонено.", chat_id=ADMIN_ID, message_id=call.message.message_id, parse_mode='HTML')

# ==========================================
# 12. СИСТЕМА КОНКУРСОВ И РОЗЫГРЫШЕЙ
# ==========================================
@dp.my_chat_member()
async def on_bot_added_to_channel(event: types.ChatMemberUpdated):
    if event.new_chat_member.status in ['administrator', 'creator']:
        cid = event.chat.id
        title = event.chat.title if event.chat.title else "Канал"
        username = event.chat.username if event.chat.username else ""
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('INSERT OR REPLACE INTO connected_channels (channel_id, title, username) VALUES (?, ?, ?)', (cid, title, username))
            conn.commit()
        try: await bot.send_message(ADMIN_ID, f"✔️ <b>{title}</b> успешно добавлено в систему конкурсов!", parse_mode="HTML")
        except: pass

@dp.message(F.chat.type == 'private', F.from_user.id == ADMIN_ID, F.text == "Создать конкурс")
async def start_giveaway_creation(message: types.Message):
    admin_states[ADMIN_ID] = {}
    builder = InlineKeyboardBuilder()
    builder.row(
        types.InlineKeyboardButton(text="VIR", callback_data="gv_type_VIR", icon_custom_emoji_id=ID_MONEY),
        types.InlineKeyboardButton(text="Другой бот", callback_data="gv_type_OTHER", icon_custom_emoji_id=ID_TOOLS)
    )
    await message.answer("Какую конкурс создаём?", reply_markup=builder.as_markup())

@dp.callback_query(F.data.startswith("gv_type_"))
async def process_giveaway_type(call: types.CallbackQuery):
    if call.from_user.id != ADMIN_ID: return
    gv_type = call.data.split("_")[2]
    admin_states[ADMIN_ID] = {"gv_type": gv_type, "step": "select_channel"}
    await show_channels_keyboard(call.message, "В каком канале будем опубликовать розыгрыш?")

async def show_channels_keyboard(message: types.Message, text: str):
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT channel_id, title FROM connected_channels')
        rows = cursor.fetchall()
    builder = InlineKeyboardBuilder()
    for row in rows:
        builder.row(types.InlineKeyboardButton(text=str(row[1]), callback_data=f"gv_chan_{row[0]}"))
    builder.row(types.InlineKeyboardButton(text="➕ Добавить новую канал", callback_data="gv_add_new_channel"))
    await message.edit_text(text=text, reply_markup=builder.as_markup())

@dp.callback_query(F.data == "gv_add_new_channel")
async def process_add_new_channel(call: types.CallbackQuery):
    if call.from_user.id != ADMIN_ID: return
    await call.message.edit_text("Добавьте бота в канале в качестве администратора. После добавления вам придет уведомление, затем нажмите кнопку ниже.")
    builder = InlineKeyboardBuilder()
    builder.row(types.InlineKeyboardButton(text="🎉 Создать конкурс", callback_data="gv_restart_creation"))
    await call.message.answer("Ожидание добавления...", reply_markup=builder.as_markup())

@dp.callback_query(F.data == "gv_restart_creation")
async def restart_giveaway_creation_btn(call: types.CallbackQuery):
    if call.from_user.id != ADMIN_ID: return
    await start_giveaway_creation(call.message)

@dp.callback_query(F.data.startswith("gv_chan_"))
async def process_giveaway_channel_select(call: types.CallbackQuery):
    if call.from_user.id != ADMIN_ID: return
    chan_id = int(call.data.split("_")[2])
    admin_states[ADMIN_ID]["target_channel"] = chan_id
    admin_states[ADMIN_ID]["step"] = "input_prize_pool"
    await call.message.edit_text("Напишите сколько VIR раздадим? (Введите число)")

@dp.message(F.chat.type == 'private', F.from_user.id == ADMIN_ID, lambda m: ADMIN_ID in admin_states and admin_states[ADMIN_ID].get("step") == "input_prize_pool")
async def process_input_prize_pool(message: types.Message):
    try:
        pool = int(message.text.strip())
        if pool <= 0: return
    except:
        await message.answer("Пожалуйста, введите корректное число.")
        return
    admin_states[ADMIN_ID]["prize_pool"] = pool
    admin_states[ADMIN_ID]["step"] = "input_winners_count"
    await message.answer("Сколько победителей выбираем?")

@dp.message(F.chat.type == 'private', F.from_user.id == ADMIN_ID, lambda m: ADMIN_ID in admin_states and admin_states[ADMIN_ID].get("step") == "input_winners_count")
async def process_input_winners_count(message: types.Message):
    try:
        w_count = int(message.text.strip())
        if w_count <= 0: return
    except:
        await message.answer("Пожалуйста, введите число победителей.")
        return
    admin_states[ADMIN_ID]["winners_count"] = w_count
    
    pool = admin_states[ADMIN_ID]["prize_pool"]
    opt1_each = int(pool / w_count)
    opt2_main = int(pool * 0.4) if pool >= 20000 else 20000
    opt2_rest = int((pool - opt2_main) / (w_count - 1)) if w_count > 1 else 0
    
    admin_states[ADMIN_ID]["opt1_distribution"] = f"each_{opt1_each}"
    admin_states[ADMIN_ID]["opt2_distribution"] = f"split_{opt2_main}_{opt2_rest}"
    
    builder = InlineKeyboardBuilder()
    builder.row(types.InlineKeyboardButton(text="1 список", callback_data="gv_dist_1"))
    builder.row(types.InlineKeyboardButton(text="2 список", callback_data="gv_dist_2"))
    builder.row(types.InlineKeyboardButton(text="Свой список", callback_data="gv_dist_custom"))
    
    msg_text = (
        f"Выберите распределение призов:\n"
        f"1) {w_count} победителя по {fmt(opt1_each)} {CURRENCY}\n"
        f"2) 1 победитель {fmt(opt2_main)} {CURRENCY}, остальные {w_count-1} по {fmt(opt2_rest)} {CURRENCY}"
    )
    await message.answer(msg_text, reply_markup=builder.as_markup())

@dp.callback_query(F.data.startswith("gv_dist_"))
async def process_giveaway_distribution(call: types.CallbackQuery):
    if call.from_user.id != ADMIN_ID: return
    dist_type = call.data.split("_")[2]
    if dist_type == "1":
        admin_states[ADMIN_ID]["prizes_distribution"] = admin_states[ADMIN_ID]["opt1_distribution"]
        await ask_end_condition_type(call.message)
    elif dist_type == "2":
        admin_states[ADMIN_ID]["prizes_distribution"] = admin_states[ADMIN_ID]["opt2_distribution"]
        await ask_end_condition_type(call.message)
    elif dist_type == "custom":
        admin_states[ADMIN_ID]["step"] = "input_custom_distribution"
        help_msg = "Пожалуйста напишите text в формате:\n<code>1 победитель 10000 2 победитель 5000 3 победитель 2000</code>\n\nИли вы можете скинуть вот так:\n1 победитель 20000 остальные пользователи по 5000"
        await call.message.edit_text(help_msg, parse_mode='HTML')

@dp.message(F.chat.type == 'private', F.from_user.id == ADMIN_ID, lambda m: ADMIN_ID in admin_states and admin_states[ADMIN_ID].get("step") == "input_custom_distribution")
async def process_input_custom_distribution(message: types.Message):
    text = message.text.strip()
    admin_states[ADMIN_ID]["prizes_distribution"] = f"custom_{text}"
    await ask_end_condition_type(message)

async def ask_end_condition_type(message: types.Message):
    builder = InlineKeyboardBuilder()
    builder.row(
        types.InlineKeyboardButton(text="По времени ⏳", callback_data="gv_endtype_time"),
        types.InlineKeyboardButton(text="По кол-ву участников 👥", callback_data="gv_endtype_users")
    )
    text = "Как подводить итоги конкурса?"
    if isinstance(message, types.Message): await message.answer(text, reply_markup=builder.as_markup())
    else: await message.edit_text(text, reply_markup=builder.as_markup())

@dp.callback_query(F.data.startswith("gv_endtype_"))
async def process_end_condition_type(call: types.CallbackQuery):
    if call.from_user.id != ADMIN_ID: return
    end_type = call.data.split("_")[2]
    admin_states[ADMIN_ID]["end_type"] = end_type
    
    if end_type == "time":
        admin_states[ADMIN_ID]["step"] = "input_end_time"
        await call.message.edit_text("Введите время проведения конкурса (например: <code>!10м</code> или <code>!2ч</code> или <code>!1д</code>):", parse_mode="HTML")
    elif end_type == "users":
        admin_states[ADMIN_ID]["step"] = "input_end_users"
        await call.message.edit_text("Введите количество участников, при достижении которого бот автоматически подведет итоги:")

@dp.message(F.chat.type == 'private', F.from_user.id == ADMIN_ID, lambda m: ADMIN_ID in admin_states and admin_states[ADMIN_ID].get("step") == "input_end_time")
async def process_input_end_time(message: types.Message):
    time_str = message.text.strip()
    parsed_date = parse_time_interval(time_str)
    if not parsed_date:
        await message.answer("Неверный формат времени! Используйте формат вида <code>!10м</code>.", parse_mode="HTML")
        return
    admin_states[ADMIN_ID]["end_value"] = parsed_date
    await ask_for_sponsors(message)

@dp.message(F.chat.type == 'private', F.from_user.id == ADMIN_ID, lambda m: ADMIN_ID in admin_states and admin_states[ADMIN_ID].get("step") == "input_end_users")
async def process_input_end_users(message: types.Message):
    try:
        users_limit = int(message.text.strip())
        if users_limit <= 0: raise ValueError
    except:
        await message.answer("Пожалуйста, введите корректное число участников.")
        return
    admin_states[ADMIN_ID]["end_value"] = str(users_limit)
    await ask_for_sponsors(message)

async def ask_for_sponsors(message: types.Message):
    admin_states[ADMIN_ID]["sponsors"] = []
    admin_states[ADMIN_ID]["step"] = "select_sponsors"
    await show_sponsors_keyboard(message)

async def show_sponsors_keyboard(message: types.Message):
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT channel_id, title FROM connected_channels')
        rows = cursor.fetchall()
    builder = InlineKeyboardBuilder()
    for row in rows:
        if row[0] != admin_states[ADMIN_ID]["target_channel"]:
            status_text = "✅ " if row[0] in admin_states[ADMIN_ID]["sponsors"] else ""
            builder.row(types.InlineKeyboardButton(text=f"{status_text}{row[1]}", callback_data=f"gv_spon_{row[0]}"))
    builder.row(types.InlineKeyboardButton(text="➕ Добавить новый канал", callback_data="gv_add_new_channel"))
    builder.row(types.InlineKeyboardButton(text="Далее ➡️", callback_data="gv_sponsors_done"))
    
    text = "Добавим спонсоров? Выберите каналы (нажмите повторно для отмены) и нажмите 'Далее'."
    if isinstance(message, types.Message): await message.answer(text, reply_markup=builder.as_markup())
    else: await message.edit_text(text, reply_markup=builder.as_markup())

@dp.callback_query(F.data.startswith("gv_spon_"))
async def process_toggle_sponsor(call: types.CallbackQuery):
    if call.from_user.id != ADMIN_ID: return
    spon_id = int(call.data.split("_")[2])
    
    try:
        member = await bot.get_chat_member(spon_id, bot.id)
        if member.status not in ['administrator', 'creator']:
            await call.answer("Пожалуйста добавьте меня в канале/группе в качестве администратора!", show_alert=True)
            return
    except:
        await call.answer("Пожалуйста добавьте меня в канале/группе в качестве администратора!", show_alert=True)
        return

    if spon_id in admin_states[ADMIN_ID]["sponsors"]: admin_states[ADMIN_ID]["sponsors"].remove(spon_id)
    else: admin_states[ADMIN_ID]["sponsors"].append(spon_id)
    await show_sponsors_keyboard(call.message)

@dp.callback_query(F.data == "gv_sponsors_done")
async def process_sponsors_done(call: types.CallbackQuery):
    if call.from_user.id != ADMIN_ID: return
    admin_states[ADMIN_ID]["step"] = "input_text_content"
    await call.message.edit_text("Пожалуйста напишите текст конкурса. Пример:\nКонкурс на 50000 VIR\n5 победителей по 10000 VIR\nИтоги автоматически")

@dp.message(F.chat.type == 'private', F.from_user.id == ADMIN_ID, lambda m: ADMIN_ID in admin_states and admin_states[ADMIN_ID].get("step") == "input_text_content")
async def process_input_text_content(message: types.Message):
    admin_states[ADMIN_ID]["text_content"] = message.text
    builder = InlineKeyboardBuilder()
    builder.row(types.InlineKeyboardButton(text="Да", callback_data="gv_publish_yes"), types.InlineKeyboardButton(text="Нет", callback_data="gv_publish_no"))
    await message.answer("Опубликовать конкурс?", reply_markup=builder.as_markup())

@dp.callback_query(F.data.startswith("gv_publish_"))
async def process_final_publishing(call: types.CallbackQuery):
    if call.from_user.id != ADMIN_ID: return
    decision = call.data.split("_")[2]
    if decision == "no":
        admin_states[ADMIN_ID] = {}
        await call.message.edit_text("Создание конкурса отменено.", reply_markup=get_virus_menu_keyboard())
        return
        
    data = admin_states[ADMIN_ID]
    sponsors_str = ",".join(map(str, data["sponsors"]))
    
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO giveaways (type, channel_id, prize_pool, winners_count, prizes_distribution, sponsors, text_content, status, end_type, end_value)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'active', ?, ?)
        ''', (data["gv_type"], data["target_channel"], data["prize_pool"], data["winners_count"], data["prizes_distribution"], sponsors_str, data["text_content"], data["end_type"], data["end_value"]))
        gv_id = cursor.lastrowid
        conn.commit()
        
    bot_info = await bot.get_me()
    join_url = f"https://t.me/{bot_info.username}?start=join_{gv_id}"
    
    builder = InlineKeyboardBuilder()
    builder.row(types.InlineKeyboardButton(text="Участвовать 🎉", url=join_url))
    
    try:
        sent_msg = await bot.send_message(chat_id=data["target_channel"], text=data["text_content"], reply_markup=builder.as_markup(), parse_mode="HTML")
        post_url = f"https://t.me/c/{str(data['target_channel']).replace('-100', '')}/{sent_msg.message_id}"
        try:
            chat_info = await bot.get_chat(data["target_channel"])
            if chat_info.username: post_url = f"https://t.me/{chat_info.username}/{sent_msg.message_id}"
        except: pass
        
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('UPDATE giveaways SET message_id = ?, post_url = ? WHERE id = ?', (sent_msg.message_id, post_url, gv_id))
            conn.commit()
            
        await call.message.edit_text("Розыгрыш успешно опубликован!")
    except Exception as e:
        await call.message.edit_text(f"Ошибка публикации в канал: {e}")
    admin_states[ADMIN_ID] = {}

async def process_user_direct_join(message: types.Message, gv_id: int):
    user_id = message.from_user.id
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT type, channel_id, sponsors, status, end_type, end_value FROM giveaways WHERE id = ?', (gv_id,))
        gv = cursor.fetchone()
        
    if not gv or gv[3] != 'active':
        await message.answer("❌ Данный конкурс уже завершен или не существует!")
        return
        
    gv_type, target_channel, sponsors_str, _, end_type, end_value = gv
    sponsors_list = [int(x) for x in sponsors_str.split(",") if x] if sponsors_str else []
    all_channels = [target_channel] + sponsors_list
    
    not_subscribed = []
    for cid in all_channels:
        try:
            member = await bot.get_chat_member(cid, user_id)
            if member.status not in ['creator', 'administrator', 'member']: not_subscribed.append(cid)
        except: not_subscribed.append(cid)
            
    if not_subscribed:
        builder = InlineKeyboardBuilder()
        lines = []
        idx = 1
        for cid in not_subscribed:
            try:
                chat_info = await bot.get_chat(cid)
                title = chat_info.title
                if chat_info.invite_link: url = chat_info.invite_link
                elif chat_info.username: url = f"https://t.me/{chat_info.username}"
                else: url = "https://t.me"
            except:
                title = f"Канал {cid}"
                url = "https://t.me"
            lines.append(f"{idx} <a href='{url}'>{title}</a>")
            idx += 1
            
        builder.row(types.InlineKeyboardButton(text="Проверить подписку ✅", callback_data=f"gv_check_sub_{gv_id}"))
        error_text = "Пожалуйста подпишитесь на все каналы проекта:\n" + "\n".join(lines)
        if len(not_subscribed) == 1: error_text = f"Пожалуйста подпишитесь на канал {lines[0]}, чтобы принять участие в конкурсе!"
            
        await message.answer(error_text, reply_markup=builder.as_markup(), parse_mode='HTML', disable_web_page_preview=True)
        return

    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('INSERT INTO giveaway_participants (giveaway_id, user_id) VALUES (?, ?)', (gv_id, user_id))
            conn.commit()
        await message.answer("🎉 Вы успешно зарегистрировались в конкурсе! Ожидайте подведения итогов.")
        
        if end_type == "users":
            with get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('SELECT COUNT(*) FROM giveaway_participants WHERE giveaway_id = ?', (gv_id,))
                current_count = cursor.fetchone()[0]
            if current_count >= int(end_value): await run_giveaway_completion(gv_id)
    except sqlite3.IntegrityError:
        await message.answer("Вы уже принимаете участие в этом конкурсе!")

@dp.callback_query(F.data.startswith("gv_check_sub_"))
async def user_check_subscription_btn(call: types.CallbackQuery):
    gv_id = int(call.data.split("_")[3])
    user_id = call.from_user.id
    
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT type, channel_id, sponsors, status, end_type, end_value FROM giveaways WHERE id = ?', (gv_id,))
        gv = cursor.fetchone()
    if not gv or gv[3] != 'active':
        await call.message.edit_text("Конкурс завершен.")
        return
        
    target_channel, sponsors_str, end_type, end_value = gv[1], gv[2], gv[4], gv[5]
    sponsors_list = [int(x) for x in sponsors_str.split(",") if x] if sponsors_str else []
    all_channels = [target_channel] + sponsors_list
    
    for cid in all_channels:
        try:
            member = await bot.get_chat_member(cid, user_id)
            if member.status not in ['creator', 'administrator', 'member']:
                await call.answer("Вы все еще не подписались на все каналы!", show_alert=True)
                return
        except:
            await call.answer("Вы все еще не подписались на все каналы!", show_alert=True)
            return
            
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('INSERT INTO giveaway_participants (giveaway_id, user_id) VALUES (?, ?)', (gv_id, user_id))
            conn.commit()
        await call.message.edit_text("Успешно! Вы теперь участвуете в конкурсе. 🎉", parse_mode="HTML")
        
        if end_type == "users":
            with get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('SELECT COUNT(*) FROM giveaway_participants WHERE giveaway_id = ?', (gv_id,))
                current_count = cursor.fetchone()[0]
            if current_count >= int(end_value): await run_giveaway_completion(gv_id)
    except sqlite3.IntegrityError:
        await call.message.edit_text("Вы уже участвуете в конкурсе.")

@dp.message(F.chat.type == 'private', F.from_user.id == ADMIN_ID, F.text == "РОЗЫГРЫШИ")
async def admin_giveaways_list(message: types.Message):
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id, prize_pool, status FROM giveaways WHERE status = 'active'")
        active_list = cursor.fetchall()
        
    if not active_list:
        await message.answer("На данный момент нет активных розыгрышей.", reply_markup=get_virus_menu_keyboard())
        return
        
    builder = InlineKeyboardBuilder()
    for gv in active_list:
        gv_id, pool, status = gv
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT COUNT(*) FROM giveaway_participants WHERE giveaway_id = ?', (gv_id,))
            participants_count = cursor.fetchone()[0]
        builder.row(types.InlineKeyboardButton(text=f"ID: {gv_id} | Приз: {pool} VIR (👥 {participants_count})", callback_data=f"adm_gv_view_{gv_id}"))
        
    builder.row(types.InlineKeyboardButton(text="Назад ⬅️", callback_data="adm_gv_menu_back"))
    await message.answer("📋 <b>Список активных розыгрышей:</b>", reply_markup=builder.as_markup(), parse_mode="HTML")

@dp.callback_query(F.data.startswith("adm_gv_"))
async def handle_admin_giveaway_management(call: types.CallbackQuery):
    if call.from_user.id != ADMIN_ID: return
    data_parts = call.data.split("_")
    action = data_parts[2]
    
    if action == "menu":
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id, prize_pool, status FROM giveaways WHERE status = 'active'")
            active_list = cursor.fetchall()
        if not active_list:
            await call.message.edit_text("На данный момент нет активных розыгрышей.")
            return
        builder = InlineKeyboardBuilder()
        for gv in active_list:
            gv_id, pool, status = gv
            cursor.execute('SELECT COUNT(*) FROM giveaway_participants WHERE giveaway_id = ?', (gv_id,))
            p_count = cursor.fetchone()[0]
            builder.row(types.InlineKeyboardButton(text=f"ID: {gv_id} | Приз: {pool} VIR (👥 {p_count})", callback_data=f"adm_gv_view_{gv_id}"))
        builder.row(types.InlineKeyboardButton(text="Назад ⬅️", callback_data="adm_gv_menu_back"))
        await call.message.edit_text("📋 <b>Список активных розыгрышей:</b>", reply_markup=builder.as_markup(), parse_mode="HTML")
        return

    if action == "back":
        try: await bot.delete_message(ADMIN_ID, call.message.message_id)
        except: pass
        await call.message.answer("Возврат в меню.", reply_markup=get_virus_menu_keyboard())
        return

    gv_id = int(data_parts[3])
    
    if action == "view":
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT prize_pool, winners_count, end_type, end_value, post_url FROM giveaways WHERE id = ?", (gv_id,))
            gv_info = cursor.fetchone()
            cursor.execute('SELECT COUNT(*) FROM giveaway_participants WHERE giveaway_id = ?', (gv_id,))
            p_count = cursor.fetchone()[0]
            
        pool, winners, end_type, end_value, url = gv_info
        cond_text = f"По времени ({end_value})" if end_type == "time" else f"По лимиту юзеров ({end_value})"
        
        info_msg = f"🎫 <b>Конкурс ID: {gv_id}</b>\n💰 Призовой фонд: <b>{fmt(pool)} {CURRENCY}</b>\n🏆 Победителей: <b>{winners}</b>\n👥 Участников: <b>{p_count}</b>\n⚙️ Условие конца: <b>{cond_text}</b>\n🔗 Ссылка: <a href='{url}'>Перейти к посту</a>"
        
        builder = InlineKeyboardBuilder()
        builder.row(types.InlineKeyboardButton(text="Завершить принудительно 🏁", callback_data=f"adm_gv_forcefinish_{gv_id}"), types.InlineKeyboardButton(text="Удалить конкурс ❌", callback_data=f"adm_gv_delete_{gv_id}"))
        builder.row(types.InlineKeyboardButton(text="Назад к списку ⬅️", callback_data="adm_gv_menu"))
        await call.message.edit_text(info_msg, reply_markup=builder.as_markup(), disable_web_page_preview=True, parse_mode="HTML")
        
    elif action == "delete":
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("UPDATE giveaways SET status = 'deleted' WHERE id = ?", (gv_id,))
            conn.commit()
        await call.answer("Розыгрыш успешно удален из базы данных!", show_alert=True)
        await handle_admin_giveaway_management(call)
        
    elif action == "forcefinish":
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT COUNT(*) FROM giveaway_participants WHERE giveaway_id = ?', (gv_id,))
            p_count = cursor.fetchone()[0]
            cursor.execute('SELECT winners_count FROM giveaways WHERE id = ?', (gv_id,))
            w_needed = cursor.fetchone()[0]
            
        if p_count < w_needed:
            await call.answer("Недостаточно участников для принудительного выбора победителей!", show_alert=True)
            return
            
        await call.answer("Запускаю досрочный расчет!", show_alert=True)
        await run_giveaway_completion(gv_id)
        try: await bot.delete_message(ADMIN_ID, call.message.message_id)
        except: pass
        await call.message.answer("Итоги подведены!", reply_markup=get_virus_menu_keyboard())

# --- ИЗОЛИРОВАННАЯ ФУНКЦИЯ ЗАВЕРШЕНИЯ РОЗЫГРЫШЕЙ С ОТРЕСТАВРИРОВАННЫМИ ОТЧЕТАМИ ---
async def run_giveaway_completion(gv_id: int):
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id, type, channel_id, prize_pool, winners_count, prizes_distribution, text_content, message_id, post_url, status FROM giveaways WHERE id = ?", (gv_id,))
            gv = cursor.fetchone()
        if not gv or gv[9] != 'active': return
        
        gv_id, gv_type, channel_id, prize_pool, winners_count, prizes_dist, text_content, msg_id, post_url, _ = gv
        
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT user_id FROM giveaway_participants WHERE giveaway_id = ?', (gv_id,))
            part_ids = [r[0] for r in cursor.fetchall()]
            
        if len(part_ids) < winners_count: 
            with get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("UPDATE giveaways SET status = 'failed' WHERE id = ?", (gv_id,))
                conn.commit()
            try: 
                await bot.send_message(channel_id, f"❌ Конкурс отменен. Не набралось нужного количества участников ({winners_count}).", parse_mode="HTML")
                await bot.send_message(ADMIN_ID, f"⚠️ Конкурс <a href='{post_url}'>VIR</a> отменен: участников меньше, чем призовых мест.", parse_mode="HTML")
            except: pass
            return  
        
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("UPDATE giveaways SET status = 'finished' WHERE id = ?", (gv_id,))
            conn.commit()
            
        chosen_winners = random.sample(part_ids, winners_count)
        
        # Распределяем призы
        if prizes_dist.startswith("each_"):
            val = int(prizes_dist.split("_")[1])
            prizes_list = [val] * winners_count
        elif prizes_dist.startswith("split_"):
            parts = prizes_dist.split("_")
            main, rest = int(parts[1]), int(parts[2])
            prizes_list = [main] + ([rest] * (winners_count - 1))
        else:
            prizes_list = calculate_prizes(prize_pool, winners_count)
            
        winners_data_for_reports = []
        for idx, w_id in enumerate(chosen_winners):
            udata = get_user_data(w_id)
            amt = prizes_list[idx]
            winners_data_for_reports.append((w_id, udata['name'], amt))
            
        if gv_type == "VIR":
            # Начисляем баланс
            async with db_lock:
                for w_id, _, amt in winners_data_for_reports:
                    udata = get_user_data(w_id)
                    update_user_balance(w_id, udata['balance'] + amt)
            
            # ИСПРАВЛЕНО: Для обычных конкурсов передаем show_amount=True
            await send_results_to_channel(channel_id, winners_data_for_reports, show_amount=True)
            
            admin_msg = f"Розыгрыш VIR <a href='{post_url}'>{text_content[:30]}...</a> завершён, победителям уже выдали призы."
            try: await bot.send_message(ADMIN_ID, admin_msg, parse_mode='HTML', disable_web_page_preview=True)
            except: pass
        else:
            # ИСПРАВЛЕНО: Для «Других ботов» передаем show_amount=False (убирает сумму в скобках)
            await send_results_to_channel(channel_id, winners_data_for_reports, show_amount=False)
            # Отчет админу (сплошной моношрифт до конца строки с эмодзи)
            await send_admin_report(ADMIN_ID, winners_data_for_reports)
    except Exception as e:
        print(f"Ошибка в run_giveaway_completion: {e}")

async def giveaway_scheduler():
    while True:
        await asyncio.sleep(15)  
        try:
            with get_db_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT id, end_type, end_value FROM giveaways WHERE status = 'active' AND end_type = 'time'")
                active_time_gvs = cursor.fetchall()
        except: continue
        
        for gv in active_time_gvs:
            gv_id, end_type, end_value = gv
            now_str = get_msk_now().strftime("%Y-%m-%d %H:%M:%S")
            if now_str >= end_value: await run_giveaway_completion(gv_id)

# ==========================================
# 13. ПРОМОКОДЫ (АКТИВАЦИЯ ПОЛЬЗОВАТЕЛЕМ)
# ==========================================
@dp.message(lambda m: m.text and not m.text.startswith('+промо') and not m.text.strip().startswith('!'))
async def check_and_activate_promo(message: types.Message):
    if await check_ban_and_notify(message): return
    
    code_cand = message.text.strip().upper().replace('/', '').replace('#', '')
    if not code_cand: return
    
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT code, amount, max_uses, current_uses, used_users, expires_at FROM promocodes WHERE code = ?', (code_cand,))
        row = cursor.fetchone()
        
    if not row: return
    init_user(message.from_user)
    user_id = message.from_user.id
    code, amount, max_uses, current_uses, used_users_str, expires_at = row
    
    used_users = used_users_str.split(",") if used_users_str else []
    if str(user_id) in used_users:
        await message.reply(f"{M_CANCEL} Вы уже активировали этот промокод!")
        return
        
    if current_uses >= max_uses:
        await message.reply(f"{M_CANCEL} К сожалению, лимит активаций этого промокода исчерпан.")
        return
        
    if expires_at:
        if get_msk_now().strftime("%Y-%m-%d %H:%M:%S") >= expires_at:
            await message.reply(f"{M_CANCEL} Срок действия промокода истёк.")
            return

    used_users.append(str(user_id))
    new_used_str = ",".join(used_users)
    
    async with db_lock:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('UPDATE promocodes SET current_uses = current_uses + 1, used_users = ? WHERE code = ?', (new_used_str, code))
            conn.commit()
        u_data = get_user_data(user_id)
        update_user_balance(user_id, u_data['balance'] + amount)
        
    await message.reply(f"{M_CHECK} Промокод успешно активирован!\n💵 Баланс пополнен на: <b>{fmt(amount)} {CURRENCY}</b>", parse_mode="HTML")

# ==========================================
# 14. ЗАПУСК БОТА
# ==========================================
async def main():
    download_db_from_supabase() # Скачиваем базу при старте
    init_db() 
    asyncio.create_task(auto_backup_loop()) # Запускаем авто-сохранение
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())