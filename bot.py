"""
Бонусный бот для кофейни
Оптимизирован для bothost.ru
"""

import sqlite3
from datetime import datetime, timedelta
import json
import time
import os
import sys
import urllib.request
import urllib.parse

# ============= НАСТРОЙКИ =============
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
ADMIN_IDS = [711547379]  # ID администраторов
DB_NAME = "coffee_bonus.db"

if not BOT_TOKEN:
    print("❌ Ошибка: Установите переменную окружения BOT_TOKEN")
    sys.exit(1)
# =====================================

# Меню кофейни
MENU = {
    "☕ Кофе": {
        "Эспрессо": {"маленький": 120, "большой": 150},
        "Американо": {"маленький": 130, "большой": 160},
        "Капучино": {"маленький": 150, "большой": 180},
        "Латте": {"маленький": 160, "большой": 190}
    },
    "🍵 Чай": {
        "Зеленый чай": {"маленький": 100, "большой": 130},
        "Черный чай": {"маленький": 100, "большой": 130}
    },
    "🍰 Десерты": {
        "Круассан": {"стандарт": 120},
        "Маффин": {"стандарт": 110},
        "Чизкейк": {"стандарт": 180}
    }
}

# Временные данные
user_carts = {}
last_update_id = 0


def send_message(chat_id, text, keyboard=None):
    """Отправка сообщения через Telegram API"""
    try:
        url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
        data = {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML"
        }
        if keyboard:
            data["reply_markup"] = json.dumps({"inline_keyboard": keyboard})
        
        req = urllib.request.Request(
            url,
            data=json.dumps(data).encode('utf-8'),
            headers={'Content-Type': 'application/json'}
        )
        urllib.request.urlopen(req, timeout=10)
        return True
    except Exception as e:
        print(f"Ошибка отправки: {e}")
        return False


def get_updates(offset=None):
    """Получение обновлений от Telegram"""
    try:
        url = f"https://api.telegram.org/bot{BOT_TOKEN}/getUpdates"
        if offset:
            url += f"?offset={offset}&limit=100"
        
        req = urllib.request.Request(url)
        response = urllib.request.urlopen(req, timeout=30)
        data = json.loads(response.read().decode())
        return data.get("result", [])
    except Exception as e:
        print(f"Ошибка получения обновлений: {e}")
        return []


def init_db():
    """Инициализация базы данных"""
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    
    # Таблица пользователей
    c.execute('''CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        username TEXT,
        full_name TEXT,
        phone TEXT,
        birthday TEXT,
        balance INTEGER DEFAULT 0,
        total_spent INTEGER DEFAULT 0,
        registration_date TIMESTAMP,
        last_activity TIMESTAMP,
        level TEXT DEFAULT 'Новичок'
    )''')
    
    # Таблица транзакций
    c.execute('''CREATE TABLE IF NOT EXISTS transactions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        amount INTEGER,
        type TEXT,
        description TEXT,
        date TIMESTAMP
    )''')
    
    # Таблица заказов
    c.execute('''CREATE TABLE IF NOT EXISTS orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        user_name TEXT,
        items TEXT,
        total_amount INTEGER,
        bonus_used INTEGER DEFAULT 0,
        status TEXT DEFAULT 'pending',
        order_date TIMESTAMP
    )''')
    
    # Таблица промокодов
    c.execute('''CREATE TABLE IF NOT EXISTS promo_codes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        code TEXT UNIQUE,
        bonus_amount INTEGER,
        max_uses INTEGER,
        used_count INTEGER DEFAULT 0
    )''')
    
    # Добавляем стандартные промокоды
    c.execute('SELECT COUNT(*) FROM promo_codes')
    if c.fetchone()[0] == 0:
        promos = [("COFFEE100", 100, 100), ("WELCOME50", 50, 200), ("BONUS200", 200, 50)]
        for code, bonus, max_uses in promos:
            c.execute('INSERT INTO promo_codes (code, bonus_amount, max_uses) VALUES (?,?,?)',
                      (code, bonus, max_uses))
    
    conn.commit()
    conn.close()
    print("✅ База данных готова")


def register_user(user_id, username, full_name):
    """Регистрация нового пользователя"""
    try:
        conn = sqlite3.connect(DB_NAME)
        c = conn.cursor()
        c.execute('''INSERT OR IGNORE INTO users 
                     (user_id, username, full_name, registration_date, last_activity) 
                     VALUES (?,?,?,?,?)''',
                  (user_id, username, full_name, datetime.now(), datetime.now()))
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"Ошибка регистрации: {e}")


def get_user_by_id(user_id):
    """Поиск пользователя по ID"""
    try:
        conn = sqlite3.connect(DB_NAME)
        c = conn.cursor()
        c.execute('SELECT user_id, full_name, balance, level, phone, total_spent FROM users WHERE user_id = ?', (user_id,))
        result = c.fetchone()
        conn.close()
        return result
    except Exception:
        return None


def get_user_by_phone(phone):
    """Поиск пользователя по телефону"""
    try:
        conn = sqlite3.connect(DB_NAME)
        c = conn.cursor()
        c.execute('SELECT user_id, full_name, balance, level FROM users WHERE phone = ?', (phone,))
        result = c.fetchone()
        conn.close()
        return result
    except Exception:
        return None


def get_user_by_name(name):
    """Поиск пользователя по имени"""
    try:
        conn = sqlite3.connect(DB_NAME)
        c = conn.cursor()
        c.execute('SELECT user_id, full_name, balance, level FROM users WHERE full_name LIKE ?', (f'%{name}%',))
        result = c.fetchall()
        conn.close()
        return result
    except Exception:
        return []


def get_all_users():
    """Получение всех пользователей"""
    try:
        conn = sqlite3.connect(DB_NAME)
        c = conn.cursor()
        c.execute('SELECT user_id, full_name, balance, level FROM users')
        result = c.fetchall()
        conn.close()
        return result
    except Exception:
        return []


def get_balance(user_id):
    """Получение баланса"""
    try:
        conn = sqlite3.connect(DB_NAME)
        c = conn.cursor()
        c.execute('SELECT balance FROM users WHERE user_id = ?', (user_id,))
        result = c.fetchone()
        conn.close()
        return result[0] if result else 0
    except Exception:
        return 0


def get_user_level(user_id):
    """Определение уровня по сумме покупок"""
    try:
        conn = sqlite3.connect(DB_NAME)
        c = conn.cursor()
        c.execute('SELECT total_spent FROM users WHERE user_id = ?', (user_id,))
        result = c.fetchone()
        conn.close()
        
        if result and result[0]:
            total = result[0]
            if total >= 15000:
                return "Гурман"
            elif total >= 5000:
                return "Знаток"
        return "Новичок"
    except Exception:
        return "Новичок"


def get_cashback_percent(level):
    """Процент кешбэка по уровню"""
    return {"Новичок": 5, "Знаток": 7, "Гурман": 10}.get(level, 5)


def add_bonus(user_id, amount, description):
    """Начисление бонусов"""
    try:
        conn = sqlite3.connect(DB_NAME)
        c = conn.cursor()
        c.execute('UPDATE users SET balance = balance + ?, last_activity = ? WHERE user_id = ?',
                  (amount, datetime.now(), user_id))
        c.execute('INSERT INTO transactions (user_id, amount, type, description, date) VALUES (?,?,?,?,?)',
                  (user_id, amount, "earn", description, datetime.now()))
        conn.commit()
        conn.close()
        return True
    except Exception as e:
        print(f"Ошибка начисления: {e}")
        return False


def spend_bonus(user_id, amount, description):
    """Списание бонусов"""
    try:
        conn = sqlite3.connect(DB_NAME)
        c = conn.cursor()
        c.execute('UPDATE users SET balance = balance - ?, last_activity = ? WHERE user_id = ?',
                  (amount, datetime.now(), user_id))
        c.execute('INSERT INTO transactions (user_id, amount, type, description, date) VALUES (?,?,?,?,?)',
                  (user_id, amount, "spend", description, datetime.now()))
        conn.commit()
        conn.close()
        return True
    except Exception:
        return False


def add_bonus_by_purchase(user_id, purchase_amount):
    """Начисление бонусов за покупку (кешбэк)"""
    level = get_user_level(user_id)
    percent = get_cashback_percent(level)
    bonus = int(purchase_amount * percent / 100)
    
    try:
        conn = sqlite3.connect(DB_NAME)
        c = conn.cursor()
        c.execute('UPDATE users SET balance = balance + ?, total_spent = total_spent + ?, last_activity = ? WHERE user_id = ?',
                  (bonus, purchase_amount, datetime.now(), user_id))
        c.execute('INSERT INTO transactions (user_id, amount, type, description, date) VALUES (?,?,?,?,?)',
                  (user_id, bonus, "earn", f"Покупка на {purchase_amount}₽ ({percent}% кешбэк)", datetime.now()))
        conn.commit()
        conn.close()
        
        # Обновляем уровень
        update_level(user_id)
        return bonus, percent
    except Exception as e:
        print(f"Ошибка: {e}")
        return 0, 0


def update_level(user_id):
    """Обновление уровня пользователя"""
    try:
        conn = sqlite3.connect(DB_NAME)
        c = conn.cursor()
        c.execute('SELECT total_spent FROM users WHERE user_id = ?', (user_id,))
        result = c.fetchone()
        
        if result and result[0]:
            total = result[0]
            if total >= 15000:
                level = "Гурман"
            elif total >= 5000:
                level = "Знаток"
            else:
                level = "Новичок"
            c.execute('UPDATE users SET level = ? WHERE user_id = ?', (level, user_id))
            conn.commit()
        conn.close()
    except Exception:
        pass


def get_transactions(user_id, limit=10):
    """История операций"""
    try:
        conn = sqlite3.connect(DB_NAME)
        c = conn.cursor()
        c.execute('SELECT amount, type, description, date FROM transactions WHERE user_id = ? ORDER BY date DESC LIMIT ?',
                  (user_id, limit))
        result = c.fetchall()
        conn.close()
        return result
    except Exception:
        return []


def add_order(user_id, user_name, items, total, bonus_used=0):
    """Создание заказа"""
    try:
        conn = sqlite3.connect(DB_NAME)
        c = conn.cursor()
        c.execute('''INSERT INTO orders (user_id, user_name, items, total_amount, bonus_used, status, order_date)
                     VALUES (?,?,?,?,?,?,?)''',
                  (user_id, user_name, json.dumps(items), total, bonus_used, "pending", datetime.now()))
        order_id = c.lastrowid
        conn.commit()
        conn.close()
        return order_id
    except Exception as e:
        print(f"Ошибка создания заказа: {e}")
        return None


def get_order(order_id):
    """Получение заказа по ID"""
    try:
        conn = sqlite3.connect(DB_NAME)
        c = conn.cursor()
        c.execute('SELECT id, user_id, user_name, items, total_amount, bonus_used, status FROM orders WHERE id = ?', (order_id,))
        result = c.fetchone()
        conn.close()
        return result
    except Exception:
        return None


def get_pending_orders():
    """Список ожидающих заказов"""
    try:
        conn = sqlite3.connect(DB_NAME)
        c = conn.cursor()
        c.execute('SELECT id, user_id, user_name, total_amount, order_date FROM orders WHERE status = "pending" ORDER BY order_date DESC')
        result = c.fetchall()
        conn.close()
        return result
    except Exception:
        return []


def update_order_status(order_id, status):
    """Обновление статуса заказа"""
    try:
        conn = sqlite3.connect(DB_NAME)
        c = conn.cursor()
        c.execute('UPDATE orders SET status = ? WHERE id = ?', (status, order_id))
        conn.commit()
        conn.close()
        return True
    except Exception:
        return False


def apply_promo_code(user_id, code):
    """Применение промокода"""
    try:
        conn = sqlite3.connect(DB_NAME)
        c = conn.cursor()
        c.execute('SELECT bonus_amount, max_uses, used_count FROM promo_codes WHERE code = ?', (code.upper(),))
        promo = c.fetchone()
        
        if not promo:
            return False, "Промокод не найден"
        
        bonus, max_uses, used = promo
        
        if used >= max_uses:
            return False, "Промокод исчерпан"
        
        # Проверяем, использовал ли уже
        c.execute('SELECT id FROM transactions WHERE user_id = ? AND description LIKE ?', (user_id, f'%{code}%'))
        if c.fetchone():
            return False, "Вы уже использовали этот промокод"
        
        # Начисляем
        add_bonus(user_id, bonus, f"Промокод {code}")
        c.execute('UPDATE promo_codes SET used_count = used_count + 1 WHERE code = ?', (code.upper(),))
        conn.commit()
        conn.close()
        return True, f"Начислено {bonus} бонусов!"
    except Exception as e:
        return False, f"Ошибка: {e}"


def get_stats():
    """Статистика"""
    try:
        conn = sqlite3.connect(DB_NAME)
        c = conn.cursor()
        
        c.execute('SELECT COUNT(*) FROM users')
        users = c.fetchone()[0]
        
        c.execute('SELECT SUM(balance) FROM users')
        balance = c.fetchone()[0] or 0
        
        c.execute('SELECT COUNT(*) FROM orders WHERE status = "pending"')
        orders = c.fetchone()[0]
        
        c.execute('SELECT COUNT(*) FROM users WHERE level = "Новичок"')
        novices = c.fetchone()[0]
        
        c.execute('SELECT COUNT(*) FROM users WHERE level = "Знаток"')
        experts = c.fetchone()[0]
        
        c.execute('SELECT COUNT(*) FROM users WHERE level = "Гурман"')
        gourmets = c.fetchone()[0]
        
        conn.close()
        return {
            'users': users,
            'balance': balance,
            'orders': orders,
            'novices': novices,
            'experts': experts,
            'gourmets': gourmets
        }
    except Exception:
        return None


def send_broadcast(message):
    """Рассылка всем пользователям"""
    users = get_all_users()
    success = 0
    for user_id, name, balance, level in users:
        try:
            send_message(user_id, f"📢 <b>Уведомление от кофейни</b>\n\n{message}")
            success += 1
            time.sleep(0.1)
        except Exception:
            pass
    return success


def escape_html(text):
    """Экранирование HTML-символов"""
    if not text:
        return ""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# ============ ОБРАБОТЧИКИ КОМАНД ============

def handle_start(chat_id, user_id, username, full_name):
    """Команда /start"""
    register_user(user_id, username, full_name)
    
    balance = get_balance(user_id)
    level = get_user_level(user_id)
    percent = get_cashback_percent(level)
    
    text = f"""☕ <b>Добро пожаловать в кофейню!</b>

Привет, <b>{escape_html(full_name)}</b>!

👤 ID: <code>{user_id}</code>
👑 Уровень: <b>{level}</b>
💰 Баланс: <b>{balance}</b> бонусов
🎁 Кешбэк: <b>{percent}%</b>

Покажите ID кассиру для начисления бонусов!"""
    
    keyboard = [
        [{"text": "💰 Мой баланс", "callback_data": "balance"}],
        [{"text": "📜 История", "callback_data": "history"}],
        [{"text": "🎫 Промокод", "callback_data": "promo"}],
        [{"text": "📊 Мой уровень", "callback_data": "level"}],
        [{"text": "☕ Сделать заказ", "callback_data": "order"}]
    ]
    
    send_message(chat_id, text, keyboard)


def handle_admin(chat_id, user_id):
    """Админ-панель"""
    if user_id not in ADMIN_IDS:
        send_message(chat_id, "⛔ У вас нет прав")
        return
    
    text = "👑 <b>Панель администратора</b>\n\nВыберите действие:"
    
    keyboard = [
        [{"text": "🔍 Найти по ID", "callback_data": "admin_find_id"}],
        [{"text": "📞 Найти по телефону", "callback_data": "admin_find_phone"}],
        [{"text": "👤 Найти по имени", "callback_data": "admin_find_name"}],
        [{"text": "💰 Начислить бонусы", "callback_data": "admin_add_bonus"}],
        [{"text": "📋 Заказы", "callback_data": "admin_orders"}],
        [{"text": "📊 Статистика", "callback_data": "admin_stats"}],
        [{"text": "📢 Рассылка", "callback_data": "admin_broadcast"}]
    ]
    
    send_message(chat_id, text, keyboard)


def handle_find_id(chat_id, user_id, target_id):
    """Поиск по ID"""
    if user_id not in ADMIN_IDS:
        return
    
    try:
        target_id = int(target_id)
    except ValueError:
        send_message(chat_id, "❌ Введите числовой ID")
        return
    
    user = get_user_by_id(target_id)
    if user:
        uid, name, balance, level, phone, spent = user
        text = f"""👤 <b>Клиент найден</b>

🆔 ID: <code>{uid}</code>
👤 Имя: {escape_html(name)}
💰 Баланс: {balance} бонусов
👑 Уровень: {level}
📞 Телефон: {phone or 'не указан'}
💎 Потрачено: {spent or 0}₽"""
        
        keyboard = [[{"text": "💰 Начислить бонусы", "callback_data": f"add_bonus_{uid}"}]]
        send_message(chat_id, text, keyboard)
    else:
        send_message(chat_id, "❌ Клиент не найден")


def handle_find_phone(chat_id, user_id, phone):
    """Поиск по телефону"""
    if user_id not in ADMIN_IDS:
        return
    
    user = get_user_by_phone(phone)
    if user:
        uid, name, balance, level = user
        text = f"""👤 <b>Клиент</b>

🆔 ID: <code>{uid}</code>
👤 Имя: {escape_html(name)}
💰 Баланс: {balance} бонусов
👑 Уровень: {level}"""
        keyboard = [[{"text": "💰 Начислить бонусы", "callback_data": f"add_bonus_{uid}"}]]
        send_message(chat_id, text, keyboard)
    else:
        send_message(chat_id, "❌ Клиент не найден")


def handle_find_name(chat_id, user_id, name):
    """Поиск по имени"""
    if user_id not in ADMIN_IDS:
        return
    
    users = get_user_by_name(name)
    if users:
        text = f"👥 <b>Найдено {len(users)} клиентов:</b>\n\n"
        for uid, full_name, balance, level in users[:10]:
            text += f"🆔 <code>{uid}</code> — {escape_html(full_name)}\n   💰 {balance} бонусов, {level}\n\n"
        send_message(chat_id, text)
    else:
        send_message(chat_id, "❌ Клиенты не найдены")


def handle_earn(chat_id, user_id, parts):
    """Начисление бонусов (админ)"""
    if user_id not in ADMIN_IDS:
        return
    
    if len(parts) < 3:
        send_message(chat_id, "📝 Формат: <code>/earn ID сумма_покупки</code>\n\nПример: <code>/earn 123456789 500</code>")
        return
    
    try:
        target_id = int(parts[1])
        amount = int(parts[2])
    except ValueError:
        send_message(chat_id, "❌ Введите числа")
        return
    
    user = get_user_by_id(target_id)
    if not user:
        send_message(chat_id, "❌ Клиент не найден")
        return
    
    bonus, percent = add_bonus_by_purchase(target_id, amount)
    
    if bonus > 0:
        # Сообщение админу
        text = f"""✅ <b>Бонусы начислены!</b>

👤 Клиент: {escape_html(user[1])}
🆔 ID: <code>{target_id}</code>
👑 Уровень: {user[3]}
💰 Сумма покупки: {amount}₽
🎁 Начислено: {bonus} бонусов ({percent}%)
💎 Новый баланс: {get_balance(target_id)}"""
        send_message(chat_id, text)
        
        # Сообщение клиенту
        client_text = f"""🎉 <b>Бонусы начислены!</b>

За покупку на {amount}₽
Вам начислено <b>{bonus} бонусов</b> ({percent}% кешбэк)!
💰 Ваш баланс: {get_balance(target_id)} бонусов"""
        send_message(target_id, client_text)
    else:
        send_message(chat_id, "❌ Ошибка начисления")


def handle_order_menu(chat_id, user_id):
    """Меню заказа"""
    user_carts[user_id] = []
    
    text = "☕ <b>Меню кофейни</b>\n\nВыберите категорию:"
    keyboard = [[{"text": cat, "callback_data": f"cat_{cat}"}] for cat in MENU.keys()]
    
    send_message(chat_id, text, keyboard)


def handle_callback(chat_id, data, user_id, username, full_name):
    """Обработка callback-кнопок"""
    
    # Админ-кнопки
    if user_id in ADMIN_IDS:
        if data == "admin_find_id":
            send_message(chat_id, "🔍 Введите ID клиента:\n<code>/findid 123456789</code>")
            return
        elif data == "admin_find_phone":
            send_message(chat_id, "📞 Введите телефон:\n<code>/findphone +79001234567</code>")
            return
        elif data == "admin_find_name":
            send_message(chat_id, "👤 Введите имя:\n<code>/findname Иван</code>")
            return
        elif data == "admin_add_bonus":
            send_message(chat_id, "💰 Формат:\n<code>/earn ID сумма_покупки</code>")
            return
        elif data == "admin_stats":
            stats = get_stats()
            if stats:
                text = f"""📊 <b>Статистика</b>

👥 Клиентов: {stats['users']}
💰 Бонусов в системе: {stats['balance']}
📦 Ожидает заказов: {stats['orders']}

Уровни:
☕ Новички: {stats['novices']}
🌟 Знатоки: {stats['experts']}
👑 Гурманы: {stats['gourmets']}"""
                send_message(chat_id, text)
            return
        elif data == "admin_orders":
            orders = get_pending_orders()
            if not orders:
                send_message(chat_id, "📭 Нет активных заказов")
                return
            for order_id, uid, name, total, date in orders:
                text = f"""📦 <b>Заказ #{order_id}</b>

👤 {escape_html(name)}
🆔 ID: <code>{uid}</code>
💰 Сумма: {total}₽
🕐 {date}"""
                keyboard = [
                    [{"text": "✅ Готов", "callback_data": f"ready_{order_id}"},
                     {"text": "❌ Отмена", "callback_data": f"cancel_{order_id}"}]
                ]
                send_message(chat_id, text, keyboard)
            return
        elif data == "admin_broadcast":
            send_message(chat_id, "📢 Введите сообщение:\n<code>/broadcast Текст сообщения</code>")
            return
        elif data.startswith("add_bonus_"):
            target = data.replace("add_bonus_", "")
            send_message(chat_id, f"💰 Введите:\n<code>/earn {target} сумма_покупки</code>")
            return
        elif data.startswith("ready_"):
            order_id = int(data.replace("ready_", ""))
            order = get_order(order_id)
            if order:
                update_order_status(order_id, "ready")
                send_message(chat_id, f"✅ Заказ #{order_id} готов!")
                send_message(order[1], f"✅ <b>Ваш заказ #{order_id} готов!</b>\n\nЗаберите в кофейне!")
            return
        elif data.startswith("cancel_"):
            order_id = int(data.replace("cancel_", ""))
            order = get_order(order_id)
            if order:
                # Возвращаем бонусы
                if order[5] > 0:  # bonus_used
                    add_bonus(order[1], order[5], f"Возврат за отмененный заказ #{order_id}")
                update_order_status(order_id, "cancelled")
                send_message(chat_id, f"❌ Заказ #{order_id} отменен")
                send_message(order[1], f"❌ <b>Заказ #{order_id} отменен</b>")
            return
    
    # Пользовательские кнопки
    if data == "balance":
        balance = get_balance(user_id)
        level = get_user_level(user_id)
        send_message(chat_id, f"💰 <b>Баланс:</b> {balance} бонусов\n👑 <b>Уровень:</b> {level}")
    
    elif data == "history":
        trans = get_transactions(user_id)
        if not trans:
            send_message(chat_id, "📭 История пуста")
        else:
            text = "📜 <b>История операций:</b>\n\n"
            for amount, typ, desc, date in trans:
                emoji = "➕" if typ == "earn" else "➖"
                text += f"{emoji} <b>{amount}</b> — {desc}\n"
            send_message(chat_id, text)
    
    elif data == "promo":
        send_message(chat_id, "🎫 <b>Промокоды:</b> COFFEE100, WELCOME50, BONUS200\n\nВведите:\n<code>/promo КОД</code>")
    
    elif data == "level":
        balance = get_balance(user_id)
        level = get_user_level(user_id)
        percent = get_cashback_percent(level)
        text = f"📊 <b>Ваш уровень:</b> {level}\n💰 <b>Кешбэк:</b> {percent}%\n💎 <b>Баланс:</b> {balance} бонусов"
        send_message(chat_id, text)
    
    elif data == "order":
        handle_order_menu(chat_id, user_id)
    
    elif data.startswith("cat_"):
        category = data.replace("cat_", "")
        text = f"📋 <b>{category}</b>\n\nВыберите:"
        keyboard = [[{"text": item, "callback_data": f"item_{category}_{item}"}] for item in MENU[category].keys()]
        keyboard.append([{"text": "🔙 Назад", "callback_data": "back_cats"}])
        send_message(chat_id, text, keyboard)
    
    elif data.startswith("item_"):
        parts = data.split("_", 2)
        category = parts[1]
        item = parts[2]
        text = f"☕ <b>{item}</b>\n\nВыберите размер:"
        keyboard = []
        for size, price in MENU[category][item].items():
            keyboard.append([{"text": f"{size} — {price}₽", "callback_data": f"add_{item}_{size}_{price}"}])
        keyboard.append([{"text": "🔙 Назад", "callback_data": f"cat_{category}"}])
        send_message(chat_id, text, keyboard)
    
    elif data.startswith("add_"):
        parts = data.split("_")
        item = parts[1]
        size = parts[2]
        price = int(parts[3])
        
        if user_id not in user_carts:
            user_carts[user_id] = []
        
        user_carts[user_id].append({"item": f"{item} ({size})", "price": price})
        total = sum(x["price"] for x in user_carts[user_id])
        
        text = f"✅ Добавлено: {item} ({size}) — {price}₽\n\n🛒 <b>Корзина:</b>\n"
        for i, it in enumerate(user_carts[user_id], 1):
            text += f"{i}. {it['item']} — {it['price']}₽\n"
        text += f"\n💰 <b>Итого:</b> {total}₽"
        
        keyboard = [
            [{"text": "➕ Добавить еще", "callback_data": "back_cats"}],
            [{"text": "✅ Оформить заказ", "callback_data": "checkout"}],
            [{"text": "🗑 Очистить", "callback_data": "clear_cart"}]
        ]
        send_message(chat_id, text, keyboard)
    
    elif data == "back_cats":
        text = "☕ <b>Меню</b>\n\nВыберите категорию:"
        keyboard = [[{"text": cat, "callback_data": f"cat_{cat}"}] for cat in MENU.keys()]
        send_message(chat_id, text, keyboard)
    
    elif data == "clear_cart":
        user_carts[user_id] = []
        send_message(chat_id, "🗑 Корзина очищена")
    
    elif data == "checkout":
        if user_id not in user_carts or not user_carts[user_id]:
            send_message(chat_id, "🛒 Корзина пуста!")
            return
        
        total = sum(x["price"] for x in user_carts[user_id])
        balance = get_balance(user_id)
        max_bonus = min(balance, int(total * 0.5))  # Макс 50% от суммы
        
        text = f"💰 <b>Оформление заказа</b>\n\n"
        text += f"💰 Сумма: {total}₽\n"
        text += f"🎫 Ваши бонусы: {balance}\n"
        text += f"💎 Можно списать: {max_bonus}\n\n"
        text += f"Использовать бонусы?"
        
        keyboard = [
            [{"text": f"✅ Да, списать {max_bonus}", "callback_data": f"pay_{max_bonus}"}],
            [{"text": "❌ Нет", "callback_data": "pay_0"}]
        ]
        send_message(chat_id, text, keyboard)
    
    elif data.startswith("pay_"):
        bonus_used = int(data.replace("pay_", ""))
        total = sum(x["price"] for x in user_carts[user_id])
        final = total - bonus_used
        
        if bonus_used > 0:
            spend_bonus(user_id, bonus_used, f"Оплата заказа")
        
        # Начисляем кешбэк за фактически оплаченную сумму
        if final > 0:
            add_bonus_by_purchase(user_id, final)
        
        # Создаем заказ
        order_id = add_order(user_id, full_name, user_carts[user_id], total, bonus_used)
        
        # Формируем текст заказа
        text = f"✅ <b>Заказ #{order_id} оформлен!</b>\n\n"
        text += "🛒 <b>Состав:</b>\n"
        for it in user_carts[user_id]:
            text += f"• {it['item']} — {it['price']}₽\n"
        text += f"\n💰 Сумма: {total}₽\n"
        if bonus_used > 0:
            text += f"🎫 Списано бонусов: {bonus_used}\n"
        text += f"💵 К оплате: {final}₽\n\n"
        text += f"🆔 <b>Ваш ID:</b> <code>{user_id}</code>\n"
        text += f"Покажите ID администратору!"
        
        send_message(chat_id, text)
        
        # Уведомляем админов
        for admin_id in ADMIN_IDS:
            admin_text = f"🆕 <b>НОВЫЙ ЗАКАЗ #{order_id}</b>\n\n"
            admin_text += f"👤 Клиент: {escape_html(full_name)}\n"
            admin_text += f"🆔 ID: <code>{user_id}</code>\n\n"
            admin_text += "🛒 <b>Состав:</b>\n"
            for it in user_carts[user_id]:
                admin_text += f"• {it['item']} — {it['price']}₽\n"
            admin_text += f"\n💰 Сумма: {total}₽\n"
            if bonus_used > 0:
                admin_text += f"🎫 Бонусов: {bonus_used}\n"
            admin_text += f"💵 К оплате: {final}₽"
            
            keyboard = [
                [{"text": "✅ Готов", "callback_data": f"ready_{order_id}"},
                 {"text": "❌ Отмена", "callback_data": f"cancel_{order_id}"}]
            ]
            send_message(admin_id, admin_text, keyboard)
        
        # Очищаем корзину
        user_carts[user_id] = []


def handle_text(chat_id, text, user_id, username, full_name):
    """Обработка текстовых сообщений"""
    text = text.strip()
    parts = text.split()
    cmd = parts[0].lower()
    
    # Команды для всех
    if cmd == "/start":
        handle_start(chat_id, user_id, username, full_name)
    
    elif cmd == "/help":
        help_text = """📚 <b>Команды бота</b>

<b>Для клиентов:</b>
/start — главное меню
/bonus — проверить баланс
/promo КОД — активировать промокод
/order — сделать заказ
/setphone НОМЕР — сохранить телефон
/history — история операций
/id — мой ID

<b>Для администратора:</b>
/admin — панель управления
/earn ID СУММА — начислить бонусы
/findid ID — найти по ID
/findphone ТЕЛ — найти по телефону
/findname ИМЯ — найти по имени
/orders — список заказов
/stats — статистика
/broadcast ТЕКСТ — рассылка"""
        send_message(chat_id, help_text)
    
    elif cmd == "/bonus":
        balance = get_balance(user_id)
        level = get_user_level(user_id)
        send_message(chat_id, f"💰 <b>Баланс:</b> {balance} бонусов\n👑 <b>Уровень:</b> {level}")
    
    elif cmd == "/id":
        send_message(chat_id, f"🆔 <b>Ваш ID:</b> <code>{user_id}</code>")
    
    elif cmd == "/order":
        handle_order_menu(chat_id, user_id)
    
    elif cmd == "/history":
        trans = get_transactions(user_id)
        if not trans:
            send_message(chat_id, "📭 История пуста")
        else:
            text = "📜 <b>История операций:</b>\n\n"
            for amount, typ, desc, date in trans:
                emoji = "➕" if typ == "earn" else "➖"
                text += f"{emoji} <b>{amount}</b> — {desc}\n"
            send_message(chat_id, text)
    
    elif cmd == "/promo":
        if len(parts) < 2:
            send_message(chat_id, "🎫 Введите:\n<code>/promo КОД</code>")
            return
        ok, msg = apply_promo_code(user_id, parts[1])
        send_message(chat_id, msg)
    
    elif cmd == "/setphone":
        if len(parts) < 2:
            send_message(chat_id, "📞 Введите:\n<code>/setphone +79001234567</code>")
            return
        try:
            conn = sqlite3.connect(DB_NAME)
            c = conn.cursor()
            c.execute('UPDATE users SET phone = ? WHERE user_id = ?', (parts[1], user_id))
            conn.commit()
            conn.close()
            send_message(chat_id, f"✅ Телефон сохранен: {parts[1]}")
        except Exception:
            send_message(chat_id, "❌ Ошибка")
    
    # Админ-команды
    elif cmd == "/admin":
        handle_admin(chat_id, user_id)
    
    elif cmd == "/earn":
        handle_earn(chat_id, user_id, parts)
    
    elif cmd == "/findid":
        if user_id not in ADMIN_IDS:
            send_message(chat_id, "⛔ Нет прав")
            return
        if len(parts) < 2:
            send_message(chat_id, "🔍 Введите:\n<code>/findid 123456789</code>")
            return
        handle_find_id(chat_id, user_id, parts[1])
    
    elif cmd == "/findphone":
        if user_id not in ADMIN_IDS:
            send_message(chat_id, "⛔ Нет прав")
            return
        if len(parts) < 2:
            send_message(chat_id, "📞 Введите:\n<code>/findphone +79001234567</code>")
            return
        handle_find_phone(chat_id, user_id, parts[1])
    
    elif cmd == "/findname":
        if user_id not in ADMIN_IDS:
            send_message(chat_id, "⛔ Нет прав")
            return
        if len(parts) < 2:
            send_message(chat_id, "👤 Введите:\n<code>/findname Иван</code>")
            return
        handle_find_name(chat_id, user_id, " ".join(parts[1:]))
    
    elif cmd == "/orders":
        if user_id not in ADMIN_IDS:
            send_message(chat_id, "⛔ Нет прав")
            return
        orders = get_pending_orders()
        if not orders:
            send_message(chat_id, "📭 Нет активных заказов")
        else:
            for order_id, uid, name, total, date in orders:
                text = f"""📦 <b>Заказ #{order_id}</b>

👤 {escape_html(name)}
🆔 ID: <code>{uid}</code>
💰 Сумма: {total}₽
🕐 {date}"""
                keyboard = [
                    [{"text": "✅ Готов", "callback_data": f"ready_{order_id}"},
                     {"text": "❌ Отмена", "callback_data": f"cancel_{order_id}"}]
                ]
                send_message(chat_id, text, keyboard)
    
    elif cmd == "/stats":
        if user_id not in ADMIN_IDS:
            send_message(chat_id, "⛔ Нет прав")
            return
        stats = get_stats()
        if stats:
            text = f"""📊 <b>Статистика</b>

👥 Клиентов: {stats['users']}
💰 Бонусов в системе: {stats['balance']}
📦 Ожидает заказов: {stats['orders']}

Уровни:
☕ Новички: {stats['novices']}
🌟 Знатоки: {stats['experts']}
👑 Гурманы: {stats['gourmets']}"""
            send_message(chat_id, text)
    
    elif cmd == "/broadcast":
        if user_id not in ADMIN_IDS:
            send_message(chat_id, "⛔ Нет прав")
            return
        if len(parts) < 2:
            send_message(chat_id, "📢 Введите:\n<code>/broadcast Текст сообщения</code>")
            return
        message = " ".join(parts[1:])
        sent = send_broadcast(message)
        send_message(chat_id, f"✅ Отправлено: {sent} пользователям")
    
    else:
        send_message(chat_id, "❓ Неизвестная команда. Используйте /help")


def main():
    """Главный цикл бота"""
    global last_update_id
    
    print("=" * 50)
    print("☕ БОНУСНЫЙ БОТ ДЛЯ КОФЕЙНИ")
    print("=" * 50)
    
    init_db()
    
    print("✅ Бот запущен!")
    print("=" * 50)
    
    while True:
        try:
            updates = get_updates(last_update_id + 1)
            
            for update in updates:
                if "message" in update:
                    msg = update["message"]
                    chat_id = msg["chat"]["id"]
                    text = msg.get("text", "")
                    user = msg["from"]
                    user_id = user["id"]
                    username = user.get("username", "")
                    full_name = user.get("first_name", "")
                    
                    if text:
                        print(f"📩 {full_name}: {text[:30]}")
                        handle_text(chat_id, text, user_id, username, full_name)
                
                elif "callback_query" in update:
                    cb = update["callback_query"]
                    chat_id = cb["message"]["chat"]["id"]
                    data = cb["data"]
                    user = cb["from"]
                    user_id = user["id"]
                    username = user.get("username", "")
                    full_name = user.get("first_name", "")
                    
                    # Отвечаем на callback
                    try:
                        url = f"https://api.telegram.org/bot{BOT_TOKEN}/answerCallbackQuery"
                        req = urllib.request.Request(
                            url,
                            data=json.dumps({"callback_query_id": cb["id"]}).encode(),
                            headers={'Content-Type': 'application/json'}
                        )
                        urllib.request.urlopen(req, timeout=5)
                    except Exception:
                        pass
                    
                    handle_callback(chat_id, data, user_id, username, full_name)
                
                last_update_id = update["update_id"]
            
            time.sleep(1)
            
        except KeyboardInterrupt:
            print("\n🛑 Бот остановлен")
            break
        except Exception as e:
            print(f"❌ Ошибка: {e}")
            time.sleep(5)


if __name__ == "__main__":
    main()
