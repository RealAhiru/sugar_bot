# cogs/tasks.py
import discord
from discord.ext import commands, tasks
from discord import app_commands
from datetime import datetime, timedelta
import asyncio
import random
from config import LOG_CHANNEL_ID, BOT_FOOTER, APPLICATION_MANAGER_ROLES, TASKS_CATEGORY_ID, TASKS_LOG_CHANNEL_ID

# Хранилище заданий
user_tasks = {}  # {user_id: {"tasks": list, "channel_id": int, "proofs": list, "last_take": datetime, "submitted": bool, "log_message_id": int}}
TASK_REWARD = 15000  # Награда за ВСЕ задания

task_templates = [
    "🏆 Выполнить 3 контракта для семьи",
    "🔫 Забрать точку на капте",
    "🚗 Угнать 5 спортивных машин",
    "💰 Заработать 50000 на доставках",
    "👥 Собрать команду из 4 человек на капт",
    "📸 Сделать фото с участником семьи у достопримечательности",
    "🎯 Попасть в топ-3 по стрельбе на арене",
    "🤝 Помочь новому игроку освоиться в игре",
    "🏁 Победить в гонке",
    "🔧 Отремонтировать 10 машин",
    "📦 Перевезти 15 грузов",
    "⚡ Убить 20 полицейских",
    "🏢 Ограбить банк",
    "🚁 Уничтожить 3 полицейских вертолёта",
    "💎 Украсть алмаз из музея"
]

def get_random_tasks(count: int = 3) -> list:
    """Возвращает список случайных заданий"""
    return random.sample(task_templates, min(count, len(task_templates)))

def can_take_tasks(user_id: int) -> tuple:
    """Проверяет, может ли пользователь взять задания"""
    if user_id not in user_tasks:
        return True, None
    
    last_take = user_tasks[user_id].get("last_take")
    if not last_take:
        return True, None
    
    time_passed = datetime.now() - last_take
    if time_passed < timedelta(hours=24):
        hours_left = 24 - time_passed.total_seconds() / 3600
        minutes_left = int((hours_left % 1) * 60)
        return False, f"{int(hours_left)}ч {minutes_left}мин"
    
    return True, None

class TaskSubmitModal(discord.ui.Modal, title="📋 Сдача заданий"):
    """Модальное окно для сдачи ВСЕХ заданий сразу"""
    
    proof1 = discord.ui.TextInput(
        label="Доказательство задания 1",
        placeholder="Вставьте ссылку на скриншот или видео",
        required=True,
        max_length=500,
        style=discord.TextStyle.paragraph
    )
    
    proof2 = discord.ui.TextInput(
        label="Доказательство задания 2",
        placeholder="Вставьте ссылку на скриншот или видео",
        required=True,
        max_length=500,
        style=discord.TextStyle.paragraph
    )
    
    proof3 = discord.ui.TextInput(
        label="Доказательство задания 3",
        placeholder="Вставьте ссылку на скриншот или видео",
        required=True,
        max_length=500,
        style=discord.TextStyle.paragraph
    )
    
    def __init__(self, user_id: int, tasks: list):
        super().__init__()
        self.user_id = user_id
        self.tasks = tasks
    
    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        
        if self.user_id not in user_tasks:
            await interaction.followup.send("❌ У вас нет активных заданий!", ephemeral=True)
            return
        
        # Сохраняем доказательства
        proofs = [
            {"task": self.tasks[0], "proof": self.proof1.value},
            {"task": self.tasks[1], "proof": self.proof2.value},
            {"task": self.tasks[2], "proof": self.proof3.value}
        ]
        
        user_tasks[self.user_id]["proofs"] = proofs
        user_tasks[self.user_id]["submitted"] = True
        
        # Обновляем embed в канале пользователя
        channel = interaction.guild.get_channel(user_tasks[self.user_id]["channel_id"])
        if channel:
            async for msg in channel.history(limit=5):
                if msg.embeds and msg.author == interaction.guild.me:
                    embed = msg.embeds[0]
                    embed.color = discord.Color.orange()
                    embed.set_footer(text="⏳ Задания на проверке у модератора")
                    await msg.edit(embed=embed)
                    break
        
        # Отправляем embed для проверки МОДЕРАТОРАМ в КАНАЛ ЛОГОВ ЗАДАНИЙ
        log_channel = interaction.guild.get_channel(TASKS_LOG_CHANNEL_ID)
        if log_channel:
            tasks_text = ""
            for i, task in enumerate(self.tasks, 1):
                proof = getattr(self, f"proof{i}").value
                tasks_text += f"**📋 Задание {i}:** {task}\n**Доказательство:** [Ссылка]({proof})\n\n"
            
            log_embed = discord.Embed(
                title="📝 НОВАЯ СДАЧА ЗАДАНИЙ",
                description=f"**Участник:** {interaction.user.mention}\n\n{tasks_text}**💰 Награда:** {TASK_REWARD}$",
                color=discord.Color.orange(),
                timestamp=datetime.now()
            )
            log_embed.set_footer(text=BOT_FOOTER)
            
            # Кнопки для модератора
            view = ReviewTasksView(self.user_id, self.tasks, proofs, TASK_REWARD)
            message = await log_channel.send(embed=log_embed, view=view)
            user_tasks[self.user_id]["log_message_id"] = message.id
        else:
            await interaction.followup.send(f"❌ Канал логов заданий не настроен!", ephemeral=True)
            return
        
        await interaction.followup.send(f"✅ Все задания отправлены на проверку! Ожидайте ответа модератора.", ephemeral=True)

class ReviewTasksView(discord.ui.View):
    """Кнопки для модератора (принять/отклонить ВСЕ задания)"""
    
    def __init__(self, user_id: int, tasks: list, proofs: list, reward: int):
        super().__init__(timeout=None)
        self.user_id = user_id
        self.tasks = tasks
        self.proofs = proofs
        self.reward = reward
    
    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if not interaction.user.guild_permissions.administrator:
            user_roles = [role.id for role in interaction.user.roles]
            if not any(role_id in user_roles for role_id in APPLICATION_MANAGER_ROLES):
                await interaction.response.send_message("❌ У вас нет прав для этого действия!", ephemeral=True)
                return False
        return True
    
    @discord.ui.button(label="✅ Принять все задания", style=discord.ButtonStyle.success, custom_id="approve_all_tasks")
    async def approve_all(self, interaction: discord.Interaction, button: discord.ui.Button):
        member = interaction.guild.get_member(self.user_id)
        
        # Отправляем уведомление пользователю в ЛС (без ссылок)
        try:
            user_embed = discord.Embed(
                title="✅ ЗАДАНИЯ ВЫПОЛНЕНЫ",
                description=f"**Участник:** {member.mention}\n\n"
                           f"**📋 Выполненные задания:**\n"
                           f"1️⃣ {self.tasks[0]}\n"
                           f"2️⃣ {self.tasks[1]}\n"
                           f"3️⃣ {self.tasks[2]}\n\n"
                           f"**Модератор:** {interaction.user.mention}\n"
                           f"**💰 Награда:** {self.reward}$",
                color=discord.Color.green(),
                timestamp=datetime.now()
            )
            user_embed.set_footer(text=BOT_FOOTER)
            await member.send(embed=user_embed)
        except:
            pass
        
        # Отправляем результат в КАНАЛ ЛОГОВ ЗАДАНИЙ (с ссылками)
        log_channel = interaction.guild.get_channel(TASKS_LOG_CHANNEL_ID)
        if log_channel:
            tasks_with_proofs = ""
            for i, (task, proof_data) in enumerate(zip(self.tasks, self.proofs), 1):
                tasks_with_proofs += f"{i}. {task}\n   📎 [Доказательство]({proof_data['proof']})\n"
            
            log_embed = discord.Embed(
                title="✅ ЗАДАНИЯ ВЫПОЛНЕНЫ",
                description=f"**Участник:** {member.mention}\n"
                           f"**Модератор:** {interaction.user.mention}\n\n"
                           f"**📋 Выполненные задания:**\n{tasks_with_proofs}\n"
                           f"**💰 Награда выдана:** {self.reward}$",
                color=discord.Color.green(),
                timestamp=datetime.now()
            )
            log_embed.set_footer(text=BOT_FOOTER)
            await log_channel.send(embed=log_embed)
        
        # Удаляем временный канал пользователя
        if self.user_id in user_tasks:
            channel = interaction.guild.get_channel(user_tasks[self.user_id]["channel_id"])
            if channel:
                try:
                    await channel.delete()
                except:
                    pass
        
        # Удаляем сообщение из канала логов
        try:
            message_id = user_tasks[self.user_id].get("log_message_id")
            if message_id and log_channel:
                msg = await log_channel.fetch_message(message_id)
                await msg.delete()
        except:
            pass
        
        # Очищаем данные пользователя
        if self.user_id in user_tasks:
            user_tasks.pop(self.user_id)
        
        await interaction.response.send_message(f"✅ Задания {member.mention} приняты! Награда {self.reward}$", ephemeral=True)
    
    @discord.ui.button(label="❌ Отклонить все задания", style=discord.ButtonStyle.danger, custom_id="reject_all_tasks")
    async def reject_all(self, interaction: discord.Interaction, button: discord.ui.Button):
        member = interaction.guild.get_member(self.user_id)
        
        # Отправляем уведомление пользователю в ЛС
        try:
            embed = discord.Embed(
                title="❌ ЗАДАНИЯ ОТКЛОНЕНЫ",
                description=f"Ваши задания были отклонены.\n\n"
                           f"**Причина:** Недостаточно качественные доказательства\n\n"
                           f"Пожалуйста, предоставьте более качественные доказательства "
                           f"и отправьте задания заново.",
                color=discord.Color.red()
            )
            embed.set_footer(text=BOT_FOOTER)
            await member.send(embed=embed)
        except:
            pass
        
        # Отправляем результат отказа в КАНАЛ ЛОГОВ ЗАДАНИЙ
        log_channel = interaction.guild.get_channel(TASKS_LOG_CHANNEL_ID)
        if log_channel:
            log_embed = discord.Embed(
                title="❌ ЗАДАНИЯ ОТКЛОНЕНЫ",
                description=f"**Участник:** {member.mention}\n"
                           f"**Модератор:** {interaction.user.mention}\n\n"
                           f"**📋 Задания:**\n"
                           f"1️⃣ {self.tasks[0]}\n"
                           f"2️⃣ {self.tasks[1]}\n"
                           f"3️⃣ {self.tasks[2]}\n\n"
                           f"**Причина:** Недостаточно качественные доказательства",
                color=discord.Color.red(),
                timestamp=datetime.now()
            )
            log_embed.set_footer(text=BOT_FOOTER)
            await log_channel.send(embed=log_embed)
        
        # Сбрасываем статус сдачи
        if self.user_id in user_tasks:
            user_tasks[self.user_id]["submitted"] = False
            user_tasks[self.user_id]["proofs"] = []
        
        # Обновляем embed в канале пользователя (возвращаем кнопку)
        channel = interaction.guild.get_channel(user_tasks[self.user_id]["channel_id"])
        if channel:
            async for msg in channel.history(limit=5):
                if msg.embeds and msg.author == interaction.guild.me:
                    embed = msg.embeds[0]
                    embed.color = discord.Color.gold()
                    embed.set_footer(text=BOT_FOOTER)
                    await msg.edit(embed=embed)
                    break
            
            # Возвращаем кнопку сдачи
            async for msg in channel.history(limit=5):
                if msg.author == interaction.guild.me and not msg.embeds:
                    view = SubmitTasksView(self.user_id, user_tasks[self.user_id]["tasks"])
                    await msg.edit(view=view)
                    break
        
        # Удаляем сообщение из канала логов
        try:
            message_id = user_tasks[self.user_id].get("log_message_id")
            if message_id and log_channel:
                msg = await log_channel.fetch_message(message_id)
                await msg.delete()
        except:
            pass
        
        await interaction.response.send_message(f"❌ Задания {member.mention} отклонены!", ephemeral=True)

class SubmitTasksView(discord.ui.View):
    """Одна кнопка для сдачи всех заданий"""
    
    def __init__(self, user_id: int, tasks: list):
        super().__init__(timeout=None)
        self.user_id = user_id
        self.tasks = tasks
    
    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("❌ Это задание не ваше!", ephemeral=True)
            return False
        return True
    
    @discord.ui.button(label="📤 Сдать все задания", style=discord.ButtonStyle.success, custom_id="submit_all_tasks")
    async def submit_all(self, interaction: discord.Interaction, button: discord.ui.Button):
        # Проверяем, не сданы ли уже задания
        if self.user_id in user_tasks and user_tasks[self.user_id].get("submitted"):
            await interaction.response.send_message("❌ Вы уже сдали задания! Ожидайте проверки.", ephemeral=True)
            return
        
        await interaction.response.send_modal(TaskSubmitModal(self.user_id, self.tasks))

class TaskPanelView(discord.ui.View):
    """Панель для взятия заданий"""
    
    def __init__(self):
        super().__init__(timeout=None)
    
    @discord.ui.button(label="🎯 ВЗЯТЬ ЗАДАНИЯ", style=discord.ButtonStyle.primary, custom_id="take_daily_tasks")
    async def take_tasks_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        
        user_id = interaction.user.id
        
        # Проверяем, можно ли взять задания
        can_take, time_left = can_take_tasks(user_id)
        if not can_take:
            await interaction.followup.send(f"❌ Вы уже брали задания сегодня!\nСледующий раз можно будет через {time_left}.", ephemeral=True)
            return
        
        # Проверяем, есть ли уже активные задания
        if user_id in user_tasks:
            # Если есть активные задания (не завершённые и не сданные)
            if not user_tasks[user_id].get("submitted"):
                await interaction.followup.send("❌ У вас есть активные задания! Выполните их сначала.", ephemeral=True)
                return
            
            # Если всё выполнено, удаляем старый канал
            old_channel = interaction.guild.get_channel(user_tasks[user_id]["channel_id"])
            if old_channel:
                try:
                    await old_channel.delete()
                except:
                    pass
            user_tasks.pop(user_id)
        
        # Получаем категорию
        category = interaction.guild.get_channel(TASKS_CATEGORY_ID)
        if not category or not isinstance(category, discord.CategoryChannel):
            await interaction.followup.send("❌ Категория для заданий не настроена!", ephemeral=True)
            return
        
        # Выбираем 3 задания
        tasks = get_random_tasks(3)
        tasks_data = [task for task in tasks]
        
        # Создаём канал
        overwrites = {
            interaction.guild.default_role: discord.PermissionOverwrite(read_messages=False),
            interaction.user: discord.PermissionOverwrite(read_messages=True, send_messages=True, attach_files=True, embed_links=True),
            interaction.guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True)
        }
        
        for role_id in APPLICATION_MANAGER_ROLES:
            role = interaction.guild.get_role(role_id)
            if role:
                overwrites[role] = discord.PermissionOverwrite(read_messages=True, send_messages=True, manage_messages=True)
        
        channel_name = f"📋-задания-{interaction.user.name}"
        channel = await interaction.guild.create_text_channel(name=channel_name, category=category, overwrites=overwrites)
        
        # Сохраняем
        user_tasks[user_id] = {
            "tasks": tasks_data,
            "channel_id": channel.id,
            "proofs": [],
            "last_take": datetime.now(),
            "submitted": False,
            "log_message_id": None
        }
        
        # Создаём embed
        tasks_desc = ""
        for i, task in enumerate(tasks_data, 1):
            tasks_desc += f"{i}. 🔄 {task}\n"
        
        embed = discord.Embed(
            title="📋 ВАШИ ЗАДАНИЯ",
            description=f"**Участник:** {interaction.user.mention}\n\n"
                       f"**📋 СПИСОК ЗАДАНИЙ:**\n{tasks_desc}\n\n"
                       f"**💰 Награда за выполнение ВСЕХ заданий:** {TASK_REWARD}$\n\n"
                       f"**Как выполнить?**\n"
                       f"1. Выполните все 3 задания в игре\n"
                       f"2. Сделайте скриншоты или видео\n"
                       f"3. Нажмите кнопку **«Сдать все задания»**\n"
                       f"4. Приложите ссылки на доказательства\n\n"
                       f"⚠️ Все задания должны быть выполнены качественно!",
            color=discord.Color.gold()
        )
        embed.set_footer(text=BOT_FOOTER)
        
        await channel.send(embed=embed)
        
        # Кнопка сдачи заданий (одна)
        view = SubmitTasksView(user_id, tasks_data)
        await channel.send(f"{interaction.user.mention} 🔔 Выполните все задания и нажмите кнопку ниже для сдачи:", view=view)
        
        await interaction.followup.send(f"✅ Задания созданы! Перейдите в канал {channel.mention}", ephemeral=True)

async def setup_task_commands(bot):
    """Регистрация команд для заданий"""
    
    @bot.tree.command(name="setup_tasks", description="Отправить панель для ежедневных заданий")
    @app_commands.default_permissions(administrator=True)
    async def setup_tasks(interaction: discord.Interaction):
        embed = discord.Embed(
            title="📋 ЕЖЕДНЕВНЫЕ ЗАДАНИЯ",
            description=(
                "**Здесь вы можете получить 3 ежедневных задания!**\n\n"
                "**📌 Как получить задания:**\n"
                "1. Нажми на кнопку **«ВЗЯТЬ ЗАДАНИЯ»**\n"
                "2. Вам будет создан персональный канал\n"
                "3. Выполните **все 3 задания** в игре\n"
                "4. Нажмите **«Сдать все задания»**\n"
                "5. Приложите доказательства\n"
                "6. Ожидайте проверки модератором\n\n"
                f"**💰 Награда за выполнение ВСЕХ заданий:** {TASK_REWARD}$\n\n"
                "**⚠️ Важно:**\n"
                "• Задания можно брать **1 раз в 24 часа**\n"
                "• Доказательства должны быть качественными\n"
                "• Все задания нужно выполнить для получения награды"
            ),
            color=discord.Color.blue()
        )
        embed.set_footer(text=BOT_FOOTER)
        await interaction.response.send_message(embed=embed, view=TaskPanelView())
    
    @bot.tree.command(name="reset_user_tasks", description="Сбросить задания пользователя (админ)")
    @app_commands.default_permissions(administrator=True)
    @app_commands.describe(user="Пользователь")
    async def reset_user_tasks(interaction: discord.Interaction, user: discord.Member):
        if user.id in user_tasks:
            channel = interaction.guild.get_channel(user_tasks[user.id]["channel_id"])
            if channel:
                try:
                    await channel.delete()
                except:
                    pass
            user_tasks.pop(user.id)
            await interaction.response.send_message(f"✅ Задания пользователя {user.mention} сброшены!", ephemeral=True)
        else:
            await interaction.response.send_message(f"❌ У пользователя {user.mention} нет активных заданий!", ephemeral=True)
    
    @bot.tree.command(name="tasks_info", description="Показать информацию о своих заданиях")
    async def tasks_info(interaction: discord.Interaction):
        user_id = interaction.user.id
        if user_id not in user_tasks:
            await interaction.response.send_message("📭 У вас нет активных заданий. Используйте `/setup_tasks` и нажмите «ВЗЯТЬ ЗАДАНИЯ».", ephemeral=True)
            return
        
        can_take, time_left = can_take_tasks(user_id)
        tasks = user_tasks[user_id]["tasks"]
        submitted = user_tasks[user_id].get("submitted", False)
        
        embed = discord.Embed(
            title="📊 ИНФОРМАЦИЯ О ЗАДАНИЯХ",
            description=f"**Участник:** {interaction.user.mention}\n\n"
                       f"**Статус:** {'✅ Сданы на проверку' if submitted else '⏳ Ожидают выполнения'}\n"
                       f"**💰 Награда за все задания:** {TASK_REWARD}$\n"
                       f"**Следующие задания можно взять:** {time_left if not can_take else 'доступно уже сейчас'}\n\n"
                       f"**📋 Ваши задания:**",
            color=discord.Color.blue()
        )
        
        for i, task in enumerate(tasks, 1):
            embed.add_field(name=f"{i}. 🔄 {task}", value="Ожидает выполнения", inline=False)
        
        embed.set_footer(text=BOT_FOOTER)
        await interaction.response.send_message(embed=embed, ephemeral=True)