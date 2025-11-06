import os
import logging
import json
import sqlite3
import re
from datetime import datetime, timedelta
from collections import defaultdict
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters, ContextTypes

# Настройка логирования
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO,
    handlers=[
        logging.FileHandler("bot.log", encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# Конфигурация
BOT_TOKEN = "8436201087:AAFwGdzv7YCqG3CM7ooZ5qHX3dhzgOuXhS0"
# ADMIN_IDS теперь загружается из файла
PASSWORD = "38474"
ADMIN_PASSWORD = "Rolex154321"
PHOTO_PATH = "/storage/emulated/0/Notifications/1759686176219.jpg"
NEW_USER_ADMIN_ID = 7633680254  # Администратор для заявок новых пользователей

# Файлы для хранения данных
DATA_FILE = "bot_data.json"
DB_FILE = "bot_database.db"
SURRENDER_LOG_FILE = "surrender_numbers.txt"  # Файл для номеров на сдачу

# Глобальные переменные
news_text = "Новостей пока что нет... :("
reviews_text = "Отзывов пока что нет... :("
report_text = "Отчётов пока что нет... :("
team_text = "Состав команды будет обновлен в ближайшее время... 👥"
user_states = {}

# Система статусов заявок
REQUEST_STATUS = {
    'pending': "⏳ В обработке",
    'approved': "✅ Одобрено", 
    'rejected': "❌ Отклонено",
    'completed': "🎉 Завершено"
}

# Anti-spam защита
spam_protection = {
    'max_requests_per_minute': 5,
    'block_duration': 300
}
user_requests = defaultdict(list)

# Инициализация базы данных
def init_database():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    
    # Таблица пользователей
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            first_name TEXT,
            last_name TEXT,
            role TEXT DEFAULT 'worker',
            registration_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            last_activity TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            is_active BOOLEAN DEFAULT TRUE
        )
    ''')
    
    # Таблица заявок
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            request_type TEXT,
            phone_number TEXT,
            status TEXT DEFAULT 'pending',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            processed_at TIMESTAMP,
            admin_id INTEGER,
            FOREIGN KEY (user_id) REFERENCES users (user_id)
        )
    ''')
    
    # Таблица активности
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS activity (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            action TEXT,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            details TEXT
        )
    ''')
    
    conn.commit()
    conn.close()
    logger.info("База данных инициализирована")

# Функция для записи номера на сдачу в файл
def log_surrender_number(phone_number, username, user_id):
    try:
        current_date = datetime.now().strftime("%d.%m.%Y")
        current_time = datetime.now().strftime("%H:%M")
        
        # Проверяем существует ли файл
        file_exists = os.path.exists(SURRENDER_LOG_FILE)
        
        with open(SURRENDER_LOG_FILE, "a", encoding="utf-8") as f:
            # Если файл пустой или нужно добавить новую дату
            if not file_exists or os.path.getsize(SURRENDER_LOG_FILE) == 0:
                f.write(f"=== {current_date} ===\n")
            else:
                # Читаем последнюю строку чтобы проверить дату
                with open(SURRENDER_LOG_FILE, "r", encoding="utf-8") as fr:
                    lines = fr.readlines()
                    if lines:
                        last_line = lines[-1].strip()
                        # Если последняя строка не содержит текущую дату, добавляем новую дату
                        if current_date not in last_line:
                            f.write(f"\n=== {current_date} ===\n")
            
            # Записываем заявку
            user_display = f"@{username}" if username else f"ID:{user_id}"
            f.write(f"{phone_number} - {user_display} ({current_time})\n")
        
        logger.info(f"Номер {phone_number} записан в файл сдачи")
        return True
    except Exception as e:
        logger.error(f"Ошибка записи номера в файл: {e}")
        return False

# Загрузка данных из файла
def load_data():
    global news_text, reviews_text, report_text, team_text
    try:
        with open(DATA_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
            news_text = data.get('news_text', news_text)
            reviews_text = data.get('reviews_text', reviews_text)
            report_text = data.get('report_text', report_text)
            team_text = data.get('team_text', team_text)
            logger.info("Данные успешно загружены из файла")
            return data
    except FileNotFoundError:
        logger.warning("Файл данных не найден, используются значения по умолчанию")
        return {}
    except Exception as e:
        logger.error(f"Ошибка при загрузке данных: {e}")
        return {}

# Сохранение данных в файл
def save_data(context):
    try:
        data = {
            'news_text': news_text,
            'reviews_text': reviews_text,
            'report_text': report_text,
            'team_text': team_text,
            'admin_ids': context.bot_data.get('admin_ids', {
                "surrender_admin": 7633680254,
                "registration_admin": 5980879937
            }),
            'authorized_users': list(context.bot_data.get('authorized_users', set())),
            'blocked_users': list(context.bot_data.get('blocked_users', set())),
            'password': context.bot_data.get('password', PASSWORD),
            'admin_password': context.bot_data.get('admin_password', ADMIN_PASSWORD)
        }
        with open(DATA_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        logger.info("Данные успешно сохранены")
    except Exception as e:
        logger.error(f"Ошибка при сохранении данных: {e}")

# Инициализация данных при запуске
def initialize_data(application):
    data = load_data()
    application.bot_data['authorized_users'] = set(data.get('authorized_users', []))
    application.bot_data['blocked_users'] = set(data.get('blocked_users', []))
    application.bot_data['password'] = data.get('password', PASSWORD)
    application.bot_data['admin_password'] = data.get('admin_password', ADMIN_PASSWORD)
    application.bot_data['admin_ids'] = data.get('admin_ids', {
        "surrender_admin": 7633680254,
        "registration_admin": 5980879937
    })
    logger.info("Данные инициализированы")

# Экранирование специальных символов для Markdown
def escape_markdown(text):
    if not text:
        return text
    escape_chars = r'_*[]()~`>#+-=|{}.!'
    return ''.join(['\\' + char if char in escape_chars else char for char in text])

# Валидация телефонного номера
def validate_phone_number(phone):
    patterns = [
        r'^\+7\d{10}$',
        r'^8\d{10}$',
        r'^7\d{10}$'
    ]
    return any(re.match(pattern, phone) for pattern in patterns)

# Anti-spam проверка
def check_spam(user_id):
    now = datetime.now()
    user_requests[user_id] = [req_time for req_time in user_requests[user_id] 
                             if now - req_time < timedelta(minutes=1)]
    
    if len(user_requests[user_id]) >= spam_protection['max_requests_per_minute']:
        return False
    user_requests[user_id].append(now)
    return True

# Запись активности в БД
def log_activity(user_id, action, details=""):
    try:
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO activity (user_id, action, details) VALUES (?, ?, ?)",
            (user_id, action, details)
        )
        conn.commit()
        conn.close()
    except Exception as e:
        logger.error(f"Ошибка записи активности: {e}")

# Регистрация пользователя в БД
def register_user(user_id, username, first_name, last_name):
    try:
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        cursor.execute('''
            INSERT OR REPLACE INTO users (user_id, username, first_name, last_name, last_activity)
            VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
        ''', (user_id, username, first_name, last_name))
        conn.commit()
        conn.close()
    except Exception as e:
        logger.error(f"Ошибка регистрации пользователя: {e}")

# Получение статистики
def get_statistics():
    try:
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        
        # Общая статистика
        cursor.execute("SELECT COUNT(*) FROM users WHERE is_active = TRUE")
        total_users = cursor.fetchone()[0]
        
        cursor.execute("SELECT COUNT(*) FROM requests WHERE date(created_at) = date('now')")
        today_requests = cursor.fetchone()[0]
        
        cursor.execute('''
            SELECT COUNT(*) FROM requests 
            WHERE created_at >= datetime('now', '-7 days')
        ''')
        week_requests = cursor.fetchone()[0]
        
        cursor.execute('''
            SELECT COUNT(DISTINCT user_id) FROM activity 
            WHERE timestamp >= datetime('now', '-1 day')
        ''')
        active_today = cursor.fetchone()[0]
        
        conn.close()
        
        return {
            'total_users': total_users,
            'today_requests': today_requests,
            'week_requests': week_requests,
            'active_today': active_today
        }
    except Exception as e:
        logger.error(f"Ошибка получения статистики: {e}")
        return {}

# Универсальная функция отправки сообщений админам
async def send_admin_notification(context, message_text, admin_type="all", reply_markup=None):
    success_count = 0
    failed_count = 0
    
    admin_ids = context.bot_data.get('admin_ids', {})
    
    if admin_type == "surrender":
        target_admins = [admin_ids.get("surrender_admin")]
    elif admin_type == "registration":
        target_admins = [admin_ids.get("registration_admin")]
    elif admin_type == "new_user":
        target_admins = [NEW_USER_ADMIN_ID]  # Строго для новых пользователей
    else:
        target_admins = [admin_ids.get("surrender_admin"), admin_ids.get("registration_admin")]
    
    for admin_id in target_admins:
        if admin_id:
            try:
                await context.bot.send_message(
                    chat_id=int(admin_id),
                    text=message_text,
                    parse_mode='Markdown',
                    reply_markup=reply_markup
                )
                success_count += 1
            except Exception as e:
                failed_count += 1
                logger.error(f"Ошибка отправки админу {admin_id}: {e}")
    
    return success_count, failed_count

# Отправка заявки нового пользователя администратору
async def send_new_user_notification(context, user_info):
    message_text = f"""
👤 *НОВЫЙ ПОЛЬЗОВАТЕЛЬ БОТА*

📋 Информация о пользователе:
• Имя: {user_info['first_name']}
• Фамилия: {user_info.get('last_name', 'Не указана')}
• Username: @{user_info.get('username', 'Не указан')}
• ID: `{user_info['id']}`
• Дата регистрации: {datetime.now().strftime('%d.%m.%Y %H:%M')}

📊 Статистика:
• Всего пользователей: {get_statistics().get('total_users', 0)}
• Активных за сегодня: {get_statistics().get('active_today', 0)}
"""
    
    keyboard = [
        [
            InlineKeyboardButton("✅ Одобрить", callback_data=f"approve_user_{user_info['id']}"),
            InlineKeyboardButton("❌ Отклонить", callback_data=f"reject_user_{user_info['id']}")
        ],
        [
            InlineKeyboardButton("💬 Написать пользователю", callback_data=f"message_user_{user_info['id']}")
        ]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    try:
        await context.bot.send_message(
            chat_id=NEW_USER_ADMIN_ID,
            text=message_text,
            parse_mode='Markdown',
            reply_markup=reply_markup
        )
        logger.info(f"Заявка нового пользователя {user_info['id']} отправлена администратору")
        return True
    except Exception as e:
        logger.error(f"Ошибка отправки заявки нового пользователя: {e}")
        return False

# Команда /start
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    username = update.effective_user.username or f"{update.effective_user.first_name}"
    
    logger.info(f"Пользователь {username} (ID: {user_id}) запустил бота")
    register_user(user_id, username, update.effective_user.first_name, update.effective_user.last_name)
    log_activity(user_id, "start_bot")
    
    # Отправляем заявку администратору о новом пользователе
    user_info = {
        'id': user_id,
        'username': update.effective_user.username,
        'first_name': update.effective_user.first_name,
        'last_name': update.effective_user.last_name
    }
    await send_new_user_notification(context, user_info)
    
    if user_id in context.bot_data.get('blocked_users', set()):
        await update.message.reply_text("❌ Вы заблокированы и не можете использовать бота.")
        return
    
    if user_id in context.bot_data.get('authorized_users', set()):
        await show_main_menu(update, context, username)
        return
    
    try:
        if os.path.exists(PHOTO_PATH):
            with open(PHOTO_PATH, 'rb') as photo:
                keyboard = [[InlineKeyboardButton("Далее", callback_data="next_welcome")]]
                reply_markup = InlineKeyboardMarkup(keyboard)
                await update.message.reply_photo(
                    photo=photo,
                    caption="*Добро пожаловать в команду Rolex✅*",
                    parse_mode='Markdown',
                    reply_markup=reply_markup
                )
        else:
            raise FileNotFoundError
    except FileNotFoundError:
        keyboard = [[InlineKeyboardButton("Далее", callback_data="next_welcome")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await update.message.reply_text(
            "*Добро пожаловать в команду Rolex✅*",
            parse_mode='Markdown',
            reply_markup=reply_markup
        )

# Обработчик инлайн кнопок
async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    data = query.data
    user_id = query.from_user.id
    username = query.from_user.username or f"{query.from_user.first_name}"
    
    logger.info(f"Пользователь {username} (ID: {user_id}) нажал кнопку: {data}")
    log_activity(user_id, "button_click", data)
    
    if user_id in context.bot_data.get('blocked_users', set()):
        await query.edit_message_text("❌ Вы заблокированы и не можете использовать бота.")
        return
    
    # Всегда удаляем предыдущее сообщение при нажатии на кнопку
    try:
        await query.message.delete()
    except Exception as e:
        logger.warning(f"Не удалось удалить сообщение: {e}")
    
    handlers = {
        "next_welcome": lambda: show_enter_message(query, context),
        "main_menu": lambda: show_main_menu(query, context, username),
        "surrender_whatsapp": lambda: request_phone_number(query, context, "surrender"),
        "new_simcard": lambda: request_phone_number(query, context, "new_sim"),
        "manuals": lambda: show_manuals(query, context),
        "news": lambda: show_news(query, context),
        "reviews": lambda: show_reviews(query, context),
        "write_review": lambda: request_review(query, context),
        "report": lambda: show_report(query, context),
        "team": lambda: show_team(query, context),
        "cancel": lambda: show_main_menu(query, context, username),
        "admin_panel": lambda: show_admin_panel(query, context),
        "edit_news": lambda: request_edit_content(query, context, "news"),
        "edit_reviews": lambda: request_edit_content(query, context, "reviews"),
        "edit_report": lambda: request_edit_content(query, context, "report"),
        "edit_team": lambda: request_edit_content(query, context, "team"),
        "change_password": lambda: request_change_password(query, context),
        "block_user": lambda: request_block_user(query, context),
        "send_notification": lambda: request_notification(query, context),
        "admin_back": lambda: show_main_menu(query, context, username),
        "show_stats": lambda: show_statistics(query, context),
        "unblock_user": lambda: request_unblock_user(query, context),
        "change_admin_ids": lambda: show_change_admin_menu(query, context),
        "change_surrender_admin": lambda: request_change_admin_id(query, context, "surrender"),
        "change_registration_admin": lambda: request_change_admin_id(query, context, "registration")
    }
    
    # Обработка кнопок для заявок новых пользователей
    if data.startswith("approve_user_"):
        await approve_new_user(query, context, data.replace("approve_user_", ""))
    elif data.startswith("reject_user_"):
        await reject_new_user(query, context, data.replace("reject_user_", ""))
    elif data.startswith("message_user_"):
        await request_message_to_user(query, context, data.replace("message_user_", ""))
    elif data in handlers:
        await handlers[data]()

# Одобрение нового пользователя
async def approve_new_user(query, context, user_id_str):
    try:
        user_id = int(user_id_str)
        if 'authorized_users' not in context.bot_data:
            context.bot_data['authorized_users'] = set()
        
        context.bot_data['authorized_users'].add(user_id)
        save_data(context)
        
        # Уведомляем пользователя
        try:
            await context.bot.send_message(
                chat_id=user_id,
                text="🎉 *Поздравляем! Ваша заявка одобрена!*\n\nТеперь вы можете пользоваться всеми функциями бота. Выберите действие в главном меню:",
                parse_mode='Markdown'
            )
        except Exception as e:
            logger.error(f"Не удалось уведомить пользователя {user_id}: {e}")
        
        await query.edit_message_text(
            f"✅ Пользователь с ID `{user_id}` одобрен и добавлен в авторизованные",
            parse_mode='Markdown'
        )
        logger.info(f"Пользователь {user_id} одобрен администратором")
        
    except ValueError:
        await query.answer("❌ Ошибка: неверный ID пользователя")

# Отклонение нового пользователя
async def reject_new_user(query, context, user_id_str):
    try:
        user_id = int(user_id_str)
        if 'blocked_users' not in context.bot_data:
            context.bot_data['blocked_users'] = set()
        
        context.bot_data['blocked_users'].add(user_id)
        save_data(context)
        
        # Уведомляем пользователя
        try:
            await context.bot.send_message(
                chat_id=user_id,
                text="❌ *Ваша заявка отклонена*\n\nК сожалению, вы не прошли проверку. Если это ошибка, свяжитесь с администрацией.",
                parse_mode='Markdown'
            )
        except Exception as e:
            logger.error(f"Не удалось уведомить пользователя {user_id}: {e}")
        
        await query.edit_message_text(
            f"❌ Пользователь с ID `{user_id}` отклонен и заблокирован",
            parse_mode='Markdown'
        )
        logger.info(f"Пользователь {user_id} отклонен администратором")
        
    except ValueError:
        await query.answer("❌ Ошибка: неверный ID пользователя")

# Запрос на отправку сообщения пользователю
async def request_message_to_user(query, context, user_id_str):
    try:
        user_id = int(user_id_str)
        user_states[query.from_user.id] = f"message_user_{user_id}"
        
        await query.edit_message_text(
            f"✍️ *Отправьте сообщение для пользователя {user_id}:*",
            parse_mode='Markdown'
        )
        logger.info(f"Администратор запросил отправку сообщения пользователю {user_id}")
        
    except ValueError:
        await query.answer("❌ Ошибка: неверный ID пользователя")

# Показать сообщение о входе
async def show_enter_message(query, context):
    keyboard = [[InlineKeyboardButton("Администрация", url="https://t.me/rolex_https")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await context.bot.send_message(
        chat_id=query.from_user.id,
        text="*Введите пароль: (38775)*",
        parse_mode='Markdown',
        reply_markup=reply_markup
    )

# Главное меню
async def show_main_menu(update, context, username=""):
    keyboard = [
        [InlineKeyboardButton("Сдать WhatsApp🤝", callback_data="surrender_whatsapp")],
        [
            InlineKeyboardButton("Новая SIM-карта➕", callback_data="new_simcard"),
            InlineKeyboardButton("Новости🗞️", callback_data="news")
        ],
        [
            InlineKeyboardButton("Инструкции👨🏿‍🏫", callback_data="manuals"),
            InlineKeyboardButton("Отзывы💬", callback_data="reviews")
        ],
        [
            InlineKeyboardButton("Последний отчёт💸", callback_data="report"),
            InlineKeyboardButton("Состав команды⚔️", callback_data="team")
        ]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    safe_username = escape_markdown(username)
    user_tag = f" @{safe_username}" if safe_username and safe_username != "None" else ""
    text = f"*Выберите действие:*{user_tag}"
    
    if hasattr(update, 'message'):
        await update.message.reply_text(text, parse_mode='Markdown', reply_markup=reply_markup)
    else:
        await context.bot.send_message(chat_id=update.from_user.id, text=text, parse_mode='Markdown', reply_markup=reply_markup)

# Админ-панель
async def show_admin_panel(query, context):
    keyboard = [
        [InlineKeyboardButton("Статистика📊", callback_data="show_stats")],
        [InlineKeyboardButton("Изменить ID администраторов", callback_data="change_admin_ids")],
        [InlineKeyboardButton("Изменить новости", callback_data="edit_news")],
        [InlineKeyboardButton("Изменить отзывы", callback_data="edit_reviews")],
        [InlineKeyboardButton("Изменить отчёты", callback_data="edit_report")],
        [InlineKeyboardButton("Изменить состав команды", callback_data="edit_team")],
        [InlineKeyboardButton("Поменять пароль", callback_data="change_password")],
        [InlineKeyboardButton("Заблокировать пользователя", callback_data="block_user")],
        [InlineKeyboardButton("Разблокировать пользователя", callback_data="unblock_user")],
        [InlineKeyboardButton("Оповещения", callback_data="send_notification")],
        [InlineKeyboardButton("Назад", callback_data="admin_back")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await context.bot.send_message(
        chat_id=query.from_user.id,
        text="*Админ-панель - Выберите действие:*",
        parse_mode='Markdown',
        reply_markup=reply_markup
    )

# Меню изменения ID администраторов
async def show_change_admin_menu(query, context):
    admin_ids = context.bot_data.get('admin_ids', {})
    surrender_admin = admin_ids.get("surrender_admin", "Не установлен")
    registration_admin = admin_ids.get("registration_admin", "Не установлен")
    
    menu_text = f"""
*Изменение ID администраторов*

Текущие настройки:
👤 Админ сдачи WhatsApp: `{surrender_admin}`
👤 Админ регистрации SIM: `{registration_admin}`

Выберите какого администратора изменить:
"""
    
    keyboard = [
        [InlineKeyboardButton("Изменить админа сдачи WhatsApp", callback_data="change_surrender_admin")],
        [InlineKeyboardButton("Изменить админа регистрации SIM", callback_data="change_registration_admin")],
        [InlineKeyboardButton("Назад", callback_data="admin_panel")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await context.bot.send_message(
        chat_id=query.from_user.id,
        text=menu_text,
        parse_mode='Markdown',
        reply_markup=reply_markup
    )

# Запрос на изменение ID администратора
async def request_change_admin_id(query, context, admin_type):
    admin_names = {
        "surrender": "сдачи WhatsApp",
        "registration": "регистрации SIM-карт"
    }
    
    user_states[query.from_user.id] = f"change_admin_{admin_type}"
    keyboard = [[InlineKeyboardButton("Отмена", callback_data="change_admin_ids")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await context.bot.send_message(
        chat_id=query.from_user.id,
        text=f"*Введите новый ID администратора для {admin_names[admin_type]}:*\n\nID должен быть числом (например: 123456789)",
        parse_mode='Markdown',
        reply_markup=reply_markup
    )

# Показать статистику
async def show_statistics(query, context):
    stats = get_statistics()
    admin_ids = context.bot_data.get('admin_ids', {})
    
    stats_text = f"""
📊 *Статистика бота*

👥 Пользователи:
• Всего пользователей: {stats.get('total_users', 0)}
• Активных за сегодня: {stats.get('active_today', 0)}
• Авторизованных: {len(context.bot_data.get('authorized_users', set()))}
• Заблокированных: {len(context.bot_data.get('blocked_users', set()))}

📈 Активность:
• Заявок сегодня: {stats.get('today_requests', 0)}
• Заявок за неделю: {stats.get('week_requests', 0)}

👤 Администраторы:
• Сдача WhatsApp: `{admin_ids.get('surrender_admin', 'Не установлен')}`
• Регистрация SIM: `{admin_ids.get('registration_admin', 'Не установлен')}`
• Новые пользователи: `{NEW_USER_ADMIN_ID}`

💾 Файл номеров: `{SURRENDER_LOG_FILE}`
"""
    keyboard = [[InlineKeyboardButton("Назад", callback_data="admin_panel")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await context.bot.send_message(
        chat_id=query.from_user.id,
        text=stats_text,
        parse_mode='Markdown',
        reply_markup=reply_markup
    )

# Запрос на разблокировку пользователя
async def request_unblock_user(query, context):
    user_states[query.from_user.id] = "unblock_user"
    keyboard = [[InlineKeyboardButton("Отмена", callback_data="admin_panel")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await context.bot.send_message(
        chat_id=query.from_user.id,
        text="*Введите ID пользователя для разблокировки:*",
        parse_mode='Markdown',
        reply_markup=reply_markup
    )

# Остальные функции
async def request_notification(query, context):
    user_states[query.from_user.id] = "send_notification"
    keyboard = [[InlineKeyboardButton("Отмена", callback_data="admin_panel")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await context.bot.send_message(
        chat_id=query.from_user.id,
        text="*Введите текст оповещения для всех пользователей:*",
        parse_mode='Markdown',
        reply_markup=reply_markup
    )

async def request_edit_content(query, context, content_type):
    user_states[query.from_user.id] = f"edit_{content_type}"
    keyboard = [[InlineKeyboardButton("Отмена", callback_data="admin_panel")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    text_map = {"news": "новости", "reviews": "отзывы", "report": "отчёты", "team": "состав команды"}
    await context.bot.send_message(
        chat_id=query.from_user.id,
        text=f"*Введите новые {text_map[content_type]}:*",
        parse_mode='Markdown',
        reply_markup=reply_markup
    )

async def request_change_password(query, context):
    user_states[query.from_user.id] = "change_password"
    keyboard = [[InlineKeyboardButton("Отмена", callback_data="admin_panel")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await context.bot.send_message(
        chat_id=query.from_user.id,
        text="*Введите новый пароль для пользователей:*",
        parse_mode='Markdown',
        reply_markup=reply_markup
    )

async def request_block_user(query, context):
    user_states[query.from_user.id] = "block_user"
    keyboard = [[InlineKeyboardButton("Отмена", callback_data="admin_panel")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await context.bot.send_message(
        chat_id=query.from_user.id,
        text="*Введите ID пользователя для блокировки:*\n\nЧтобы получить ID пользователя, попроси его написать боту @userinfobot",
        parse_mode='Markdown',
        reply_markup=reply_markup
    )

async def request_phone_number(query, context, request_type):
    if not check_spam(query.from_user.id):
        await context.bot.send_message(
            chat_id=query.from_user.id,
            text="❌ Слишком много запросов. Подождите 5 минут.",
            parse_mode='Markdown'
        )
        return
    
    user_states[query.from_user.id] = request_type
    keyboard = [[InlineKeyboardButton("Отмена❌", callback_data="cancel")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    text = "*Введите номер для сдачи начиная с (+7):*" if request_type == "surrender" else "*Введите номер начиная с (+7):*"
    await context.bot.send_message(
        chat_id=query.from_user.id,
        text=text,
        parse_mode='Markdown',
        reply_markup=reply_markup
    )

async def show_manuals(query, context):
    keyboard = [
        [InlineKeyboardButton("Основной WhatsApp🟢", url="https://telegra.ph/MANUAL-FOR-WHATSAPP-10-04-2")],
        [InlineKeyboardButton("Как сдать WhatsApp?🤝", url="https://telegra.ph/SDAT-WhatsApp-10-05")],
        [InlineKeyboardButton("Если аккаунт СЛЕТЕЛ?😕", url="https://telegra.ph/SLYOT-AKKAUNTA-10-05")],
        [InlineKeyboardButton("Назад", callback_data="cancel")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await context.bot.send_message(
        chat_id=query.from_user.id,
        text="*Выберите инструкцию:*",
        parse_mode='Markdown',
        reply_markup=reply_markup
    )

async def show_news(query, context):
    global news_text
    keyboard = [[InlineKeyboardButton("Назад", callback_data="cancel")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await context.bot.send_message(
        chat_id=query.from_user.id,
        text=f"*{news_text}*",
        parse_mode='Markdown',
        reply_markup=reply_markup
    )

async def show_reviews(query, context):
    global reviews_text
    keyboard = [
        [InlineKeyboardButton("Написать отзыв✍🏿", callback_data="write_review")],
        [InlineKeyboardButton("Назад", callback_data="cancel")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await context.bot.send_message(
        chat_id=query.from_user.id,
        text=f"_{reviews_text}_",
        parse_mode='Markdown',
        reply_markup=reply_markup
    )

# НОВАЯ ФУНКЦИЯ - Показать состав команды
async def show_team(query, context):
    global team_text
    keyboard = [[InlineKeyboardButton("Назад", callback_data="cancel")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await context.bot.send_message(
        chat_id=query.from_user.id,
        text=f"*{team_text}*",
        parse_mode='Markdown',
        reply_markup=reply_markup
    )

async def request_review(query, context):
    user_states[query.from_user.id] = "waiting_review"
    keyboard = [[InlineKeyboardButton("Отмена❌", callback_data="cancel")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await context.bot.send_message(
        chat_id=query.from_user.id,
        text="*Напишите отзыв:*",
        parse_mode='Markdown',
        reply_markup=reply_markup
    )

async def show_report(query, context):
    global report_text
    keyboard = [[InlineKeyboardButton("Назад", callback_data="cancel")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await context.bot.send_message(
        chat_id=query.from_user.id,
        text=f"*{report_text}*",
        parse_mode='Markdown',
        reply_markup=reply_markup
    )

# Обработчик текстовых сообщений
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    username = update.effective_user.username or f"{update.effective_user.first_name}"
    message_text = update.message.text
    
    logger.info(f"Пользователь {username} (ID: {user_id}) отправил сообщение: {message_text}")
    log_activity(user_id, "send_message", message_text[:100])
    
    if user_id in context.bot_data.get('blocked_users', set()):
        await update.message.reply_text("❌ Вы заблокированы и не можете использовать бота.")
        return
    
    if user_id not in context.bot_data.get('authorized_users', set()):
        if message_text == context.bot_data.get('password', PASSWORD):
            if 'authorized_users' not in context.bot_data:
                context.bot_data['authorized_users'] = set()
            context.bot_data['authorized_users'].add(user_id)
            save_data(context)
            logger.info(f"Пользователь {username} (ID: {user_id}) успешно авторизовался")
            await show_main_menu(update, context, username)
        else:
            await update.message.reply_text("Неверный пароль. Попробуйте снова.")
            logger.warning(f"Неверный пароль от пользователя {username} (ID: {user_id}): {message_text}")
        return
    
    if message_text == context.bot_data.get('admin_password', ADMIN_PASSWORD):
        await show_admin_panel_message(update, context)
        logger.info(f"Пользователь {username} (ID: {user_id}) вошел в админ-панель")
        return
    
    if user_id in user_states:
        state = user_states[user_id]
        
        if state in ["surrender", "new_sim"]:
            if validate_phone_number(message_text):
                await process_phone_submission(update, context, state, message_text)
                if user_id in user_states:
                    del user_states[user_id]
            else:
                await update.message.reply_text("*❌ Неверный формат номера. Введите номер начиная с (+7):*", parse_mode='Markdown')
        
        elif state == "waiting_review":
            await process_review_submission(update, context, message_text)
            if user_id in user_states:
                del user_states[user_id]
        
        elif state.startswith("edit_"):
            content_type = state.replace("edit_", "")
            await process_edit_content(update, context, content_type, message_text)
            if user_id in user_states:
                del user_states[user_id]
        
        elif state == "change_password":
            await process_change_password(update, context, message_text)
            if user_id in user_states:
                del user_states[user_id]
        
        elif state == "block_user":
            await process_block_user(update, context, message_text)
            if user_id in user_states:
                del user_states[user_id]
        
        elif state == "unblock_user":
            await process_unblock_user(update, context, message_text)
            if user_id in user_states:
                del user_states[user_id]
        
        elif state == "send_notification":
            await process_send_notification(update, context, message_text)
            if user_id in user_states:
                del user_states[user_id]
        
        elif state.startswith("change_admin_"):
            admin_type = state.replace("change_admin_", "")
            await process_change_admin_id(update, context, admin_type, message_text)
            if user_id in user_states:
                del user_states[user_id]
        
        elif state.startswith("message_user_"):
            target_user_id = state.replace("message_user_", "")
            await process_send_message_to_user(update, context, target_user_id, message_text)
            if user_id in user_states:
                del user_states[user_id]
        
        return
    
    await show_main_menu(update, context, username)

# Обработка отправки сообщения пользователю
async def process_send_message_to_user(update, context, target_user_id, message_text):
    try:
        user_id_int = int(target_user_id)
        admin_name = update.effective_user.username or f"{update.effective_user.first_name}"
        
        # Отправляем сообщение пользователю
        try:
            await context.bot.send_message(
                chat_id=user_id_int,
                text=f"💬 *Сообщение от администратора:*\n\n{message_text}",
                parse_mode='Markdown'
            )
            
            await update.message.reply_text(
                f"✅ Сообщение успешно отправлено пользователю `{user_id_int}`",
                parse_mode='Markdown'
            )
            logger.info(f"Администратор {admin_name} отправил сообщение пользователю {user_id_int}")
            
        except Exception as e:
            await update.message.reply_text(
                f"❌ Не удалось отправить сообщение пользователю `{user_id_int}`. Возможно, пользователь заблокировал бота.",
                parse_mode='Markdown'
            )
            logger.error(f"Ошибка отправки сообщения пользователю {user_id_int}: {e}")
        
        await show_admin_panel_message(update, context)
        
    except ValueError:
        await update.message.reply_text("❌ Ошибка: неверный ID пользователя")

# Обработка изменения ID администратора
async def process_change_admin_id(update, context, admin_type, new_admin_id):
    try:
        admin_id_int = int(new_admin_id)
        admin_names = {
            "surrender": "сдачи WhatsApp",
            "registration": "регистрации SIM-карт"
        }
        
        if 'admin_ids' not in context.bot_data:
            context.bot_data['admin_ids'] = {}
        
        context.bot_data['admin_ids'][f"{admin_type}_admin"] = admin_id_int
        save_data(context)
        
        await update.message.reply_text(
            f"✅ ID администратора для {admin_names[admin_type]} успешно изменен на: `{admin_id_int}`", 
            parse_mode='Markdown'
        )
        logger.info(f"ID администратора {admin_type} изменен на: {admin_id_int}")
        
        await show_change_admin_menu_message(update, context)
        
    except ValueError:
        await update.message.reply_text(
            "❌ Неверный формат ID. Введите числовой ID (например: 123456789).",
            parse_mode='Markdown'
        )
        logger.warning(f"Неверный формат ID администратора: {new_admin_id}")

# Показать меню изменения админов после операции
async def show_change_admin_menu_message(update, context):
    admin_ids = context.bot_data.get('admin_ids', {})
    surrender_admin = admin_ids.get("surrender_admin", "Не установлен")
    registration_admin = admin_ids.get("registration_admin", "Не установлен")
    
    menu_text = f"""
*Изменение ID администраторов*

Текущие настройки:
👤 Админ сдачи WhatsApp: `{surrender_admin}`
👤 Админ регистрации SIM: `{registration_admin}`

Выберите какого администратора изменить:
"""
    
    keyboard = [
        [InlineKeyboardButton("Изменить админа сдачи WhatsApp", callback_data="change_surrender_admin")],
        [InlineKeyboardButton("Изменить админа регистрации SIM", callback_data="change_registration_admin")],
        [InlineKeyboardButton("Назад", callback_data="admin_panel")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    if hasattr(update, 'message'):
        await update.message.reply_text(menu_text, parse_mode='Markdown', reply_markup=reply_markup)
    else:
        await context.bot.send_message(
            chat_id=update.from_user.id, 
            text=menu_text, 
            parse_mode='Markdown', 
            reply_markup=reply_markup
        )

# Обработка отправки массового оповещения
async def process_send_notification(update, context, notification_text):
    authorized_users = context.bot_data.get('authorized_users', set())
    sent_count = 0
    failed_count = 0
    
    keyboard = [[InlineKeyboardButton("Закрыть🚫", callback_data="close_notification")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    notification_message = f"*Приказ от ROLEX*\n\n{notification_text}"
    
    for user_id in authorized_users:
        try:
            await context.bot.send_message(
                chat_id=user_id,
                text=notification_message,
                parse_mode='Markdown',
                reply_markup=reply_markup
            )
            sent_count += 1
            log_activity(user_id, "notification_received")
        except Exception as e:
            failed_count += 1
            logger.error(f"Не удалось отправить оповещение пользователю {user_id}: {e}")
    
    report_text = f"✅ Оповещение отправлено!\n\n📊 Статистика:\n• Успешно отправлено: {sent_count}\n• Не удалось отправить: {failed_count}"
    await update.message.reply_text(report_text, parse_mode='Markdown')
    logger.info(f"Оповещение отправлено. Успешно: {sent_count}, Ошибки: {failed_count}")
    await show_admin_panel_message(update, context)

# Обработка изменения контента
async def process_edit_content(update, context, content_type, new_text):
    global news_text, reviews_text, report_text, team_text
    
    if content_type == "news":
        news_text = new_text
        await update.message.reply_text("✅ Новости успешно обновлены!")
        logger.info(f"Новости обновлены: {new_text[:50]}...")
    elif content_type == "reviews":
        reviews_text = new_text
        await update.message.reply_text("✅ Отзывы успешно обновлены!")
        logger.info(f"Отзывы обновлены: {new_text[:50]}...")
    elif content_type == "report":
        report_text = new_text
        await update.message.reply_text("✅ Отчёты успешно обновлены!")
        logger.info(f"Отчеты обновлены: {new_text[:50]}...")
    elif content_type == "team":
        team_text = new_text
        await update.message.reply_text("✅ Состав команды успешно обновлен!")
        logger.info(f"Состав команды обновлен: {new_text[:50]}...")
    
    save_data(context)
    await show_admin_panel_message(update, context)

# Обработка смены пароля
async def process_change_password(update, context, new_password):
    context.bot_data['password'] = new_password
    save_data(context)
    await update.message.reply_text(f"✅ Пароль успешно изменен на: `{new_password}`", parse_mode='Markdown')
    logger.info(f"Пароль изменен на: {new_password}")
    await show_admin_panel_message(update, context)

# Обработка блокировки пользователя
async def process_block_user(update, context, user_id_str):
    try:
        user_id_to_block = int(user_id_str)
        if 'blocked_users' not in context.bot_data:
            context.bot_data['blocked_users'] = set()
        
        context.bot_data['blocked_users'].add(user_id_to_block)
        
        if user_id_to_block in context.bot_data.get('authorized_users', set()):
            context.bot_data['authorized_users'].remove(user_id_to_block)
        
        save_data(context)
        await update.message.reply_text(f"✅ Пользователь с ID `{user_id_to_block}` заблокирован", parse_mode='Markdown')
        logger.info(f"Пользователь {user_id_to_block} заблокирован")
    except ValueError:
        await update.message.reply_text("❌ Неверный формат ID. Введите числовой ID.")
        logger.warning(f"Неверный формат ID для блокировки: {user_id_str}")
    
    await show_admin_panel_message(update, context)

# Обработка разблокировки пользователя
async def process_unblock_user(update, context, user_id_str):
    try:
        user_id_to_unblock = int(user_id_str)
        if user_id_to_unblock in context.bot_data.get('blocked_users', set()):
            context.bot_data['blocked_users'].remove(user_id_to_unblock)
            save_data(context)
            await update.message.reply_text(f"✅ Пользователь с ID `{user_id_to_unblock}` разблокирован", parse_mode='Markdown')
            logger.info(f"Пользователь {user_id_to_unblock} разблокирован")
        else:
            await update.message.reply_text("❌ Пользователь не найден в списке заблокированных")
    except ValueError:
        await update.message.reply_text("❌ Неверный формат ID. Введите числовой ID.")
    
    await show_admin_panel_message(update, context)

# Показать админ-панель после операции
async def show_admin_panel_message(update, context):
    keyboard = [
        [InlineKeyboardButton("Статистика📊", callback_data="show_stats")],
        [InlineKeyboardButton("Изменить ID администраторов", callback_data="change_admin_ids")],
        [InlineKeyboardButton("Изменить новости", callback_data="edit_news")],
        [InlineKeyboardButton("Изменить отзывы", callback_data="edit_reviews")],
        [InlineKeyboardButton("Изменить отчёты", callback_data="edit_report")],
        [InlineKeyboardButton("Изменить состав команды", callback_data="edit_team")],
        [InlineKeyboardButton("Поменять пароль", callback_data="change_password")],
        [InlineKeyboardButton("Заблокировать пользователя", callback_data="block_user")],
        [InlineKeyboardButton("Разблокировать пользователя", callback_data="unblock_user")],
        [InlineKeyboardButton("Оповещения", callback_data="send_notification")],
        [InlineKeyboardButton("Назад", callback_data="admin_back")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    if hasattr(update, 'message'):
        await update.message.reply_text("*Админ-панель - Выберите действие:*", parse_mode='Markdown', reply_markup=reply_markup)
    else:
        await context.bot.send_message(chat_id=update.from_user.id, text="*Админ-панель - Выберите действие:*", parse_mode='Markdown', reply_markup=reply_markup)

# Обработка отправки номера телефона - ТЕПЕРЬ С ЗАПИСЬЮ В ФАЙЛ
async def process_phone_submission(update, context, request_type, phone_number):
    user = update.effective_user
    username = user.username or f"{user.first_name} {user.last_name or ''}"
    current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    await update.message.reply_text("*Принято✅*\n_Ожидайте вам напишут_", parse_mode='Markdown')
    
    # Сохраняем заявку в БД
    try:
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO requests (user_id, request_type, phone_number, status)
            VALUES (?, ?, ?, ?)
        ''', (user.id, request_type, phone_number, 'pending'))
        conn.commit()
        conn.close()
        log_activity(user.id, "submit_request", f"{request_type}: {phone_number}")
    except Exception as e:
        logger.error(f"Ошибка сохранения заявки в БД: {e}")
    
    # ЗАПИСЫВАЕМ В ФАЙЛ ТОЛЬКО ЕСЛИ ЭТО СДАЧА WHATSAPP
    if request_type == "surrender":
        log_surrender_number(phone_number, username, user.id)
    
    if request_type == "surrender":
        notification_text = f"*📱 НОВАЯ ЗАЯВКА НА СДАЧУ WHATSAPP*\n\n👤 Воркер: @{username}\n🆔 ID: {user.id}\n⏰ Время: {current_time}\n📞 Номер: `{phone_number}`\n\n💎 *Требует немедленного внимания!*"
        admin_type = "surrender"
    else:
        notification_text = f"*🆕 РЕГИСТРАЦИЯ НОВОЙ SIM-КАРТЫ*\n\n👤 Воркер: @{username}\n🆔 ID: {user.id}\n⏰ Время: {current_time}\n📞 Номер: `{phone_number}`\n\n✅ *Готов к обработке*"
        admin_type = "registration"
    
    success_count, failed_count = await send_admin_notification(context, notification_text, admin_type)
    admin_name = "сдачи WhatsApp" if admin_type == "surrender" else "регистрации SIM-карт"
    
    if success_count > 0:
        logger.info(f"Заявка от {username} отправлена админу {admin_name}")
    else:
        logger.error(f"Не удалось отправить заявку от {username} админу {admin_name}")
    
    await show_main_menu(update, context, username)

# Обработка отправки отзыва
async def process_review_submission(update, context, review_text):
    user = update.effective_user
    username = user.username or f"{user.first_name} {user.last_name or ''}"
    current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    await update.message.reply_text("*Спасибо за отзыв😘*\n_В скором времени он появится на доске отзывов✅_", parse_mode='Markdown')
    
    notification_text = f"*💬 НОВЫЙ ОТЗЫВ*\n\n👤 Воркер: @{username}\n🆔 ID: {user.id}\n⏰ Время: {current_time}\n📝 Отзыв: {review_text}"
    
    success_count, failed_count = await send_admin_notification(context, notification_text, "all")
    logger.info(f"Отзыв от {username}. Успешно отправлено админам: {success_count}, ошибок: {failed_count}")
    log_activity(user.id, "submit_review", review_text[:100])
    
    await show_main_menu(update, context, username)

def main():
    try:
        # Инициализация базы данных
        init_database()
        
        application = Application.builder().token(BOT_TOKEN).build()
        initialize_data(application)
        
        application.add_handler(CommandHandler("start", start))
        application.add_handler(CallbackQueryHandler(button_handler))
        application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
        
        print("Бот запущен...")
        print(f"📁 Файл с номерами для сдачи: {SURRENDER_LOG_FILE}")
        print(f"👤 Администратор новых пользователей: {NEW_USER_ADMIN_ID}")
        logger.info("Бот успешно запущен")
        application.run_polling()
        
    except Exception as e:
        logger.error(f"Критическая ошибка при запуске бота: {e}")
        print(f"Ошибка запуска: {e}")

if __name__ == "__main__":
    main()