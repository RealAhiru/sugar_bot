# bot.py
import discord
from discord.ext import commands
import os
from dotenv import load_dotenv
from database import DatabaseManager

load_dotenv()

intents = discord.Intents.default()
intents.message_content = True
intents.members = True

class SugarBot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix="!", intents=intents)
        self.db = DatabaseManager()
    
    async def setup_hook(self):
        # Инициализируем базу данных
        await self.db.init_db()
        
        # ========== ЗАЯВКИ ==========
        from cogs.applications import (
            setup_application_commands, set_db as set_app_db, 
            set_bot as set_app_bot, restore_applications_panel
        )
        set_app_db(self.db)
        set_app_bot(self)
        await setup_application_commands(self)
        
        # ========== СОБЫТИЯ ==========
        from cogs.events import (
            setup_event_commands, set_db as set_events_db,
            set_bot as set_events_bot, restore_events_panel, check_events
        )
        set_events_db(self.db)
        set_events_bot(self)
        await setup_event_commands(self)
        
        # ========== ЗАДАНИЯ ==========
        # from cogs.tasks import (
        #     setup_task_commands, set_db as set_tasks_db,
        #     set_bot as set_tasks_bot, restore_tasks_panel, check_tasks_expiry
        # )
        # set_tasks_db(self.db)
        # set_tasks_bot(self)
        # await setup_task_commands(self))
        
        print("✅ Бот настроен, все команды зарегистрированы")
    
    async def on_ready(self):
        print(f"✅ Бот {self.user} запущен!")
        print(f"ID бота: {self.user.id}")
        print(f"На серверах: {[guild.name for guild in self.guilds]}")
        
        # Синхронизация команд
        synced = await self.tree.sync()
        print(f"✅ Глобально синхронизировано {len(synced)} команд")
        for cmd in synced:
            print(f"   /{cmd.name}")
        
        # ========== ВОССТАНАВЛИВАЕМ ПАНЕЛИ ==========
        from cogs.applications import restore_applications_panel
        from cogs.events import restore_events_panel, check_events
        # from cogs.tasks import restore_tasks_panel, check_tasks_expiry
        
        await restore_applications_panel(self)
        await restore_events_panel(self)
        # await restore_tasks_panel(self)
        
        # ========== ЗАПУСКАЕМ ФОНОВЫЕ ЗАДАЧИ ==========
        check_events.start()
        # check_tasks_expiry.start()
        
        print("🚀 Бот готов!")

bot = SugarBot()
bot.run(os.getenv("DISCORD_TOKEN"))