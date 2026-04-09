#!/usr/bin/env python3
"""
Dialog Chat Server - Исправленная версия
"""

import os
import json
import hashlib
import time
from datetime import datetime
from aiohttp import web
import aiohttp
import sqlite3

# ========== ПУТЬ К БАЗЕ ДАННЫХ ==========
DB_PATH = os.path.join(os.path.dirname(__file__), 'dialog_chat.db')
print(f"📁 База данных: {DB_PATH}")

# ========== ИНИЦИАЛИЗАЦИЯ БАЗЫ ДАННЫХ (ПРАВИЛЬНАЯ) ==========
conn = sqlite3.connect(DB_PATH, check_same_thread=False)
c = conn.cursor()

# Таблица пользователей (БЕЗ status, БЕЗ avatar - упрощаем)
c.execute('''
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
''')

# Таблица сообщений
c.execute('''
    CREATE TABLE IF NOT EXISTS messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        from_user TEXT NOT NULL,
        to_user TEXT NOT NULL,
        text TEXT NOT NULL,
        is_read BOOLEAN DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
''')

# Таблица каналов
c.execute('''
    CREATE TABLE IF NOT EXISTS channels (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE NOT NULL,
        description TEXT DEFAULT '',
        is_official BOOLEAN DEFAULT 0,
        created_by TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
''')

# Таблица подписчиков каналов
c.execute('''
    CREATE TABLE IF NOT EXISTS channel_subscribers (
        channel_name TEXT NOT NULL,
        username TEXT NOT NULL,
        joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (channel_name, username)
    )
''')

conn.commit()

# Проверяем, есть ли колонка status, и удаляем если есть (чтобы не было ошибок)
try:
    c.execute("ALTER TABLE users DROP COLUMN status")
    conn.commit()
except:
    pass  # Колонки нет - хорошо

try:
    c.execute("ALTER TABLE users DROP COLUMN avatar")
    conn.commit()
except:
    pass

# Создаём официальный канал Atom
c.execute("SELECT * FROM channels WHERE name = 'atom_official'")
if not c.fetchone():
    c.execute("INSERT INTO channels (name, description, is_official, created_by) VALUES (?, ?, ?, ?)",
              ('atom_official', 'Официальный канал компании Atom', 1, 'system'))
    conn.commit()
    print("✅ Создан официальный канал Atom")

print("✅ База данных инициализирована")

# Показываем существующих пользователей
c.execute("SELECT username FROM users")
users = c.fetchall()
print(f"👥 Существующие пользователи: {[u[0] for u in users]}")

# ========== ХРАНИЛИЩА ==========
active_connections = {}  # username -> websocket
sessions = {}            # token -> username

# ========== ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ==========
def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

def generate_token(username):
    return hashlib.sha256(f"{username}{time.time()}{username}".encode()).hexdigest()

# ========== HTTP ЭНДПОИНТЫ ==========

# Корневой эндпоинт
async def index(request):
    return web.Response(text="Dialog Chat Server v2.0 - Working!", content_type="text/plain")

# Регистрация
async def register(request):
    try:
        data = await request.json()
        username = data.get('username', '').strip()
        password = data.get('password', '')
        
        print(f"📝 Регистрация: {username}")
        
        if not username or not password:
            return web.json_response({'error': 'Заполните все поля'}, status=400)
        
        if len(username) < 3:
            return web.json_response({'error': 'Имя слишком короткое (мин. 3 символа)'}, status=400)
        
        password_hash = hash_password(password)
        
        try:
            c.execute("INSERT INTO users (username, password) VALUES (?, ?)", (username, password_hash))
            conn.commit()
            print(f"✅ Пользователь {username} зарегистрирован")
            return web.json_response({'status': 'ok', 'message': 'Регистрация успешна'})
        except sqlite3.IntegrityError:
            print(f"❌ Пользователь {username} уже существует")
            return web.json_response({'error': 'Пользователь уже существует'}, status=400)
    except Exception as e:
        print(f"❌ Ошибка регистрации: {e}")
        return web.json_response({'error': str(e)}, status=500)

# Вход
async def login(request):
    try:
        data = await request.json()
        username = data.get('username', '').strip()
        password = data.get('password', '')
        
        print(f"🔐 Вход: {username}")
        
        password_hash = hash_password(password)
        
        c.execute("SELECT * FROM users WHERE username = ? AND password = ?", (username, password_hash))
        user = c.fetchone()
        
        if user:
            token = generate_token(username)
            sessions[token] = username
            
            print(f"✅ {username} вошёл в систему")
            return web.json_response({
                'status': 'ok',
                'token': token,
                'username': username,
                'message': 'Вход выполнен'
            })
        
        print(f"❌ Неверный логин/пароль для {username}")
        return web.json_response({'error': 'Неверное имя или пароль'}, status=401)
    except Exception as e:
        print(f"❌ Ошибка входа: {e}")
        return web.json_response({'error': str(e)}, status=500)

# Получить всех пользователей
async def get_users(request):
    c.execute("SELECT username FROM users ORDER BY username")
    users = [{'username': row[0], 'status': 'online', 'avatar': '👤'} for row in c.fetchall()]
    return web.json_response({'users': users})

# Получить список чатов
async def get_chats(request):
    username = request.match_info['username']
    
    c.execute("""
        SELECT DISTINCT 
            CASE 
                WHEN from_user = ? THEN to_user
                ELSE from_user
            END as other_user,
            MAX(created_at) as last_time,
            (SELECT text FROM messages m2 
             WHERE (m2.from_user = ? AND m2.to_user = other_user) 
                OR (m2.from_user = other_user AND m2.to_user = ?)
             ORDER BY m2.created_at DESC LIMIT 1) as last_msg
        FROM messages 
        WHERE from_user = ? OR to_user = ?
        GROUP BY other_user
        ORDER BY last_time DESC
    """, (username, username, username, username, username))
    
    chats = []
    for row in c.fetchall():
        if row[0]:
            chats.append({
                'with': row[0],
                'last_msg': row[2] if row[2] else '',
                'last_time': row[1]
            })
    
    return web.json_response({'chats': chats})

# Получить сообщения
async def get_messages(request):
    username = request.match_info['username']
    with_user = request.match_info['with']
    
    c.execute("""
        SELECT from_user, text, created_at FROM messages 
        WHERE (from_user = ? AND to_user = ?) OR (from_user = ? AND to_user = ?)
        ORDER BY created_at ASC LIMIT 200
    """, (username, with_user, with_user, username))
    
    messages = []
    for row in c.fetchall():
        messages.append({
            'from': row[0],
            'text': row[1],
            'time': row[2][11:16] if row[2] else ''
        })
    
    # Отмечаем как прочитанные
    c.execute("""
        UPDATE messages SET is_read = 1 
        WHERE from_user = ? AND to_user = ? AND is_read = 0
    """, (with_user, username))
    conn.commit()
    
    return web.json_response({'messages': messages})

# Отправить сообщение
async def send_message(request):
    try:
        data = await request.json()
        from_user = data.get('from')
        to_user = data.get('to')
        text = data.get('text', '')
        
        if not from_user or not to_user or not text:
            return web.json_response({'error': 'Недостаточно данных'}, status=400)
        
        c.execute("""
            INSERT INTO messages (from_user, to_user, text, created_at) 
            VALUES (?, ?, ?, ?)
        """, (from_user, to_user, text, datetime.now().isoformat()))
        conn.commit()
        
        return web.json_response({'status': 'ok', 'id': c.lastrowid})
    except Exception as e:
        return web.json_response({'error': str(e)}, status=500)

# Получить каналы
async def get_channels(request):
    c.execute("""
        SELECT name, description, is_official, created_by
        FROM channels
        ORDER BY is_official DESC, name
    """)
    
    channels = []
    for row in c.fetchall():
        channels.append({
            'name': row[0],
            'description': row[1] if row[1] else '',
            'is_official': bool(row[2]),
            'created_by': row[3]
        })
    
    return web.json_response({'channels': channels})

# ========== ЗАПУСК СЕРВЕРА ==========
app = web.Application()

# Маршруты
app.router.add_get('/', index)
app.router.add_post('/register', register)
app.router.add_post('/login', login)
app.router.add_get('/users', get_users)
app.router.add_get('/chats/{username}', get_chats)
app.router.add_get('/messages/{username}/{with}', get_messages)
app.router.add_post('/send', send_message)
app.router.add_get('/channels', get_channels)

print("=" * 50)
print("🚀 DIALOG CHAT SERVER v2.0 (ИСПРАВЛЕННЫЙ)")
print("=" * 50)
print(f"📁 База данных: {DB_PATH}")
print(f"📡 HTTP сервер: http://0.0.0.0:8000")
print("=" * 50)
print("Доступные эндпоинты:")
print("  POST /register - регистрация")
print("  POST /login - вход")
print("  GET /users - список пользователей")
print("  POST /send - отправить сообщение")
print("=" * 50)

web.run_app(app, host='0.0.0.0', port=8000)