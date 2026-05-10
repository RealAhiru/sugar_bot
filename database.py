# database.py
import aiosqlite
from datetime import datetime
import json

class DatabaseManager:
    def __init__(self, db_path: str = "bot_data.db"):
        self.db_path = db_path

    async def init_db(self):
        """Создаёт все таблицы при запуске"""
        async with aiosqlite.connect(self.db_path) as db:
            # Таблица для информации о панелях
            await db.execute("""
                CREATE TABLE IF NOT EXISTS panels (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    applications_channel_id INTEGER,
                    applications_message_id INTEGER,
                    events_channel_id INTEGER,
                    events_message_id INTEGER,
                    tasks_channel_id INTEGER,
                    tasks_message_id INTEGER
                )
            """)
            
            # Таблица для заявок
            await db.execute("""
                CREATE TABLE IF NOT EXISTS applications (
                    user_id INTEGER PRIMARY KEY,
                    user_name TEXT NOT NULL,
                    game_name TEXT,
                    real_age TEXT,
                    hours TEXT,
                    real_name TEXT,
                    goal TEXT,
                    status TEXT DEFAULT 'pending',
                    channel_id INTEGER,
                    log_message_id INTEGER,
                    created_at TIMESTAMP
                )
            """)
            
            # Таблица для мероприятий
            await db.execute("""
                CREATE TABLE IF NOT EXISTS events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    time TIMESTAMP NOT NULL,
                    main_players TEXT DEFAULT '[]',
                    reserve_players TEXT DEFAULT '[]',
                    closed INTEGER DEFAULT 0,
                    main_slots INTEGER,
                    message_id INTEGER,
                    channel_id INTEGER,
                    reminder_sent INTEGER DEFAULT 0
                )
            """)
            
            # Таблица для заданий
            await db.execute("""
                CREATE TABLE IF NOT EXISTS user_tasks (
                    user_id INTEGER PRIMARY KEY,
                    tasks TEXT NOT NULL,
                    channel_id INTEGER,
                    proofs TEXT DEFAULT '[]',
                    submitted INTEGER DEFAULT 0,
                    last_take TIMESTAMP,
                    status TEXT DEFAULT 'pending'
                )
            """)
            
            # Таблица для истории заявок
            await db.execute("""
                CREATE TABLE IF NOT EXISTS applications_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    game_name TEXT,
                    real_age TEXT,
                    hours TEXT,
                    real_name TEXT,
                    goal TEXT,
                    status TEXT,
                    log_message_link TEXT,
                    timestamp TIMESTAMP
                )
            """)
            
            await db.commit()
            print("✅ База данных инициализирована")

    # ========== МЕТОДЫ ДЛЯ ПАНЕЛЕЙ ==========
    
    async def save_panels_info(self, data: dict):
        """Сохраняет информацию о всех панелях"""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                INSERT OR REPLACE INTO panels (id, applications_channel_id, applications_message_id, 
                events_channel_id, events_message_id, tasks_channel_id, tasks_message_id)
                VALUES (1, ?, ?, ?, ?, ?, ?)
            """, (
                data.get("applications_channel_id"),
                data.get("applications_message_id"),
                data.get("events_channel_id"),
                data.get("events_message_id"),
                data.get("tasks_channel_id"),
                data.get("tasks_message_id")
            ))
            await db.commit()

    async def get_panels_info(self):
        """Получает информацию о всех панелях"""
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT * FROM panels WHERE id = 1") as cursor:
                row = await cursor.fetchone()
                if row:
                    return {
                        "applications_channel_id": row[1],
                        "applications_message_id": row[2],
                        "events_channel_id": row[3],
                        "events_message_id": row[4],
                        "tasks_channel_id": row[5],
                        "tasks_message_id": row[6]
                    }
                return None

    # ========== МЕТОДЫ ДЛЯ ЗАЯВОК ==========
    
    async def save_application(self, user_id: int, user_name: str, data: dict, channel_id: int, log_message_id: int):
        """Сохраняет заявку в БД"""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                INSERT OR REPLACE INTO applications 
                (user_id, user_name, game_name, real_age, hours, real_name, goal, status, channel_id, log_message_id, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                user_id, user_name, data.get("game_name"), data.get("real_age"),
                data.get("hours"), data.get("real_name"), data.get("goal"),
                "pending", channel_id, log_message_id, datetime.now().isoformat()
            ))
            await db.commit()

    async def get_application(self, user_id: int):
        """Получает заявку пользователя"""
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT * FROM applications WHERE user_id = ?", (user_id,)) as cursor:
                row = await cursor.fetchone()
                if row:
                    return {
                        "user_id": row[0], "user_name": row[1], "game_name": row[2],
                        "real_age": row[3], "hours": row[4], "real_name": row[5],
                        "goal": row[6], "status": row[7], "channel_id": row[8],
                        "log_message_id": row[9], "created_at": datetime.fromisoformat(row[10])
                    }
                return None

    async def get_all_applications(self):
        """Получает все заявки"""
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT user_id, user_name, status, created_at FROM applications") as cursor:
                rows = await cursor.fetchall()
                applications = []
                for row in rows:
                    applications.append({
                        "user_id": row[0],
                        "user_name": row[1],
                        "status": row[2],
                        "created_at": datetime.fromisoformat(row[3]) if row[3] else None
                    })
                return applications

    async def update_application_status(self, user_id: int, status: str):
        """Обновляет статус заявки"""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("UPDATE applications SET status = ? WHERE user_id = ?", (status, user_id))
            await db.commit()

    async def delete_application(self, user_id: int):
        """Удаляет заявку"""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("DELETE FROM applications WHERE user_id = ?", (user_id,))
            await db.commit()

    async def save_application_history(self, user_id: int, data: dict, status: str, log_message_link: str = None):
        """Сохраняет заявку в историю с ссылкой на лог"""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                INSERT INTO applications_history 
                (user_id, game_name, real_age, hours, real_name, goal, status, log_message_link, timestamp)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                user_id, data.get("game_name"), data.get("real_age"),
                data.get("hours"), data.get("real_name"), data.get("goal"),
                status, log_message_link, datetime.now().isoformat()
            ))
            await db.commit()

    async def get_application_history(self, user_id: int, limit: int = 5):
        """Получает историю заявок пользователя с ссылками"""
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT status, timestamp, log_message_link FROM applications_history WHERE user_id = ? ORDER BY timestamp DESC LIMIT ?",
                (user_id, limit)
            ) as cursor:
                rows = await cursor.fetchall()
                history = []
                for row in rows:
                    history.append({
                        "status": row[0],
                        "timestamp": datetime.fromisoformat(row[1]),
                        "log_message_link": row[2]
                    })
                return history

    async def get_application_history_with_links(self, user_id: int, limit: int = 5):
        """Получает историю заявок пользователя с ссылками (только принятые/отклонённые)"""
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT status, timestamp, log_message_link FROM applications_history WHERE user_id = ? AND status != 'pending' ORDER BY timestamp DESC LIMIT ?",
                (user_id, limit)
            ) as cursor:
                rows = await cursor.fetchall()
                history = []
                for row in rows:
                    history.append({
                        "status": row[0],
                        "timestamp": datetime.fromisoformat(row[1]),
                        "log_message_link": row[2]
                    })
                return history

    async def update_application_history_status(self, user_id: int, status: str, log_message_link: str):
        """Обновляет статус последней заявки в истории"""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                UPDATE applications_history 
                SET status = ?, log_message_link = ? 
                WHERE user_id = ? AND id = (
                    SELECT id FROM applications_history 
                    WHERE user_id = ? 
                    ORDER BY timestamp DESC LIMIT 1
                )
            """, (status, log_message_link, user_id, user_id))
            await db.commit()

    # ========== МЕТОДЫ ДЛЯ МЕРОПРИЯТИЙ ==========
    
    async def save_event(self, event_id: int, name: str, time: datetime, main_slots: int, channel_id: int, message_id: int):
        """Сохраняет мероприятие в БД"""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                INSERT OR REPLACE INTO events 
                (event_id, name, time, main_players, reserve_players, closed, main_slots, message_id, channel_id, reminder_sent)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                event_id, name, time.isoformat(), "[]", "[]", 0, main_slots, message_id, channel_id, 0
            ))
            await db.commit()

    async def get_all_events(self):
        """Получает все мероприятия"""
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT * FROM events") as cursor:
                rows = await cursor.fetchall()
                events = {}
                for row in rows:
                    # Обрабатываем main_players
                    main_players = row[3]
                    if isinstance(main_players, str):
                        main_players = json.loads(main_players)
                    elif not isinstance(main_players, list):
                        main_players = []
                    
                    # Обрабатываем reserve_players
                    reserve_players = row[4]
                    if isinstance(reserve_players, str):
                        reserve_players = json.loads(reserve_players)
                    elif not isinstance(reserve_players, list):
                        reserve_players = []
                    
                    events[row[0]] = {
                        "id": row[0],
                        "name": row[1],
                        "time": datetime.fromisoformat(row[2]) if isinstance(row[2], str) else row[2],
                        "main_players": main_players,
                        "reserve_players": reserve_players,
                        "closed": bool(row[5]),
                        "main_slots": row[6],
                        "message_id": row[7],
                        "channel_id": row[8],
                        "reminder_sent": bool(row[9])
                    }
                return events

    async def update_event_main_players(self, event_id: int, main_players: list):
        """Обновляет основной состав"""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("UPDATE events SET main_players = ? WHERE event_id = ?", (json.dumps(main_players), event_id))
            await db.commit()

    async def update_event_reserve_players(self, event_id: int, reserve_players: list):
        """Обновляет резервный состав"""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("UPDATE events SET reserve_players = ? WHERE event_id = ?", (json.dumps(reserve_players), event_id))
            await db.commit()

    async def update_event_closed(self, event_id: int, closed: bool):
        """Обновляет статус закрытия мероприятия"""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("UPDATE events SET closed = ? WHERE event_id = ?", (1 if closed else 0, event_id))
            await db.commit()

    async def update_event_time(self, event_id: int, time: str):
        """Обновляет время мероприятия"""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("UPDATE events SET time = ? WHERE event_id = ?", (time, event_id))
            await db.commit()

    async def update_event_message_id(self, event_id: int, message_id: int):
        """Обновляет ID сообщения мероприятия"""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("UPDATE events SET message_id = ? WHERE event_id = ?", (message_id, event_id))
            await db.commit()

    async def update_event_reminder_sent(self, event_id: int, sent: bool):
        """Обновляет статус отправки напоминания"""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("UPDATE events SET reminder_sent = ? WHERE event_id = ?", (1 if sent else 0, event_id))
            await db.commit()

    async def delete_event(self, event_id: int):
        """Удаляет мероприятие"""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("DELETE FROM events WHERE event_id = ?", (event_id,))
            await db.commit()

    # ========== МЕТОДЫ ДЛЯ ЗАДАНИЙ ==========
    
    async def save_user_tasks(self, user_id: int, tasks: list, channel_id: int):
        """Сохраняет задания пользователя"""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                INSERT OR REPLACE INTO user_tasks 
                (user_id, tasks, channel_id, proofs, submitted, last_take, status)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                user_id, json.dumps(tasks), channel_id, "[]", 0, datetime.now().isoformat(), "pending"
            ))
            await db.commit()

    async def get_user_tasks(self, user_id: int):
        """Получает задания пользователя"""
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute("SELECT * FROM user_tasks WHERE user_id = ?", (user_id,)) as cursor:
                row = await cursor.fetchone()
                if row:
                    return {
                        "user_id": row[0], "tasks": json.loads(row[1]), "channel_id": row[2],
                        "proofs": json.loads(row[3]), "submitted": bool(row[4]),
                        "last_take": datetime.fromisoformat(row[5]), "status": row[6]
                    }
                return None

    async def update_user_tasks_submitted(self, user_id: int, submitted: bool, proofs: list = None):
        """Обновляет статус сдачи заданий"""
        async with aiosqlite.connect(self.db_path) as db:
            if proofs is not None:
                await db.execute(
                    "UPDATE user_tasks SET submitted = ?, proofs = ? WHERE user_id = ?",
                    (1 if submitted else 0, json.dumps(proofs), user_id)
                )
            else:
                await db.execute(
                    "UPDATE user_tasks SET submitted = ? WHERE user_id = ?",
                    (1 if submitted else 0, user_id)
                )
            await db.commit()

    async def delete_user_tasks(self, user_id: int):
        """Удаляет задания пользователя"""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("DELETE FROM user_tasks WHERE user_id = ?", (user_id,))
            await db.commit()

    async def clear_expired_tasks(self):
        """Очищает просроченные задания (старше 24 часов с момента последнего взятия)"""
        from datetime import timedelta
        expiry_time = (datetime.now() - timedelta(hours=24)).isoformat()
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("DELETE FROM user_tasks WHERE last_take <= ? AND submitted = 0", (expiry_time,))
            await db.commit()

    async def close(self):
        """Закрывает соединение с БД"""
        pass