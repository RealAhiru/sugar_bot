# cogs/applications.py
import discord
from discord.ext import commands
from discord import app_commands
from datetime import datetime, timedelta
import asyncio
from config import (
    ACADEM_ROLE_ID, ADMIN_CHANNEL_ID, LOG_CHANNEL_ID, BOT_FOOTER,
    VOICE_CATEGORY_ID, VOICE_ACCESS_ROLE_ID, APPLICATION_MANAGER_ROLES,
    APPLICATIONS_CHANNEL_ID
)

# Глобальные переменные
bot = None
db = None
temp_channels = {}

def set_db(db_instance):
    global db
    db = db_instance

def set_bot(bot_instance):
    global bot
    bot = bot_instance

async def auto_delete_message(interaction: discord.Interaction, message: str, delete_after: int = 5):
    """Отправляет временное сообщение"""
    try:
        await interaction.response.send_message(message, ephemeral=True, delete_after=delete_after)
    except:
        try:
            await interaction.followup.send(message, ephemeral=True, delete_after=delete_after)
        except:
            pass

def has_application_permission(interaction: discord.Interaction) -> bool:
    """Проверяет, есть ли у пользователя права на обработку заявок"""
    if interaction.user.guild_permissions.administrator:
        return True
    user_roles = [role.id for role in interaction.user.roles]
    return any(role_id in user_roles for role_id in APPLICATION_MANAGER_ROLES)

def create_static_applications_embed() -> discord.Embed:
    """Создаёт статичный embed с инструкцией по подаче заявки"""
    embed = discord.Embed(
        title="🏴‍☠️ Семья Sugar",
        description=(
            "**Добро пожаловать в семью Sugar!**\n\n"
            "**📝 Как подать заявку:**\n"
            "• Нажми на кнопку **«Подать заявку»**\n"
            "• Заполни все поля формы\n\n"
            "**Заявки рассматриваются в течение 24 часов**\n\n"
            "**⚠️ Важно:**\n"
            "• Заполните форму нормально\n"
            "• Укажи реальные данные\n"
            "• Будь вежлив и честен"
        ),
        color=discord.Color.pink()
    )
    embed.set_footer(text=BOT_FOOTER)
    return embed

async def send_to_log_channel(guild, title: str, description: str, color: discord.Color) -> str:
    """Отправляет сообщение в канал логов и возвращает ссылку на него"""
    log_channel = guild.get_channel(LOG_CHANNEL_ID)
    if not log_channel:
        return None
    
    embed = discord.Embed(
        title=title,
        description=description,
        color=color,
        timestamp=datetime.now()
    )
    embed.set_footer(text=BOT_FOOTER)
    
    message = await log_channel.send(embed=embed)
    return f"https://discord.com/channels/{guild.id}/{LOG_CHANNEL_ID}/{message.id}"

async def get_previous_applications_text(user_id: int) -> str:
    """Возвращает текст со ссылками на предыдущие заявки (только принятые/отклонённые)"""
    history = await db.get_application_history_with_links(user_id, 5)
    
    if not history:
        return ""
    
    text = "\n\n**📜 Предыдущие заявки:**\n"
    for i, app in enumerate(history, 1):
        status_emoji = "✅" if app["status"] == "accepted" else "❌" if app["status"] == "rejected" else "⏳"
        date_str = app["timestamp"].strftime('%d.%m.%Y %H:%M')
        
        if app["log_message_link"]:
            text += f"{i}. {status_emoji} [От {date_str}]({app['log_message_link']})\n"
        else:
            text += f"{i}. {status_emoji} {date_str}\n"
    
    return text

class ApplicationModal(discord.ui.Modal, title="📝 Заявка в семью"):
    game_name = discord.ui.TextInput(label="Имя в игре (name_surname)", placeholder="Пример: Ivan_Ivanov", required=True, max_length=50)
    real_age = discord.ui.TextInput(label="Реальный возраст", placeholder="Введите число", required=True, max_length=3)
    hours = discord.ui.TextInput(label="Часов в GTA 5", placeholder="Пример: 500", required=True, max_length=10)
    real_name = discord.ui.TextInput(label="Реальное имя", placeholder="Введите ваше реальное имя", required=True, max_length=50)
    goal = discord.ui.TextInput(label="Цель вступления", placeholder="Напишите, зачем вы хотите вступить в семью", required=True, max_length=500, style=discord.TextStyle.paragraph)
    
    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        
        category = interaction.guild.get_channel(ADMIN_CHANNEL_ID)
        if not category or not isinstance(category, discord.CategoryChannel):
            await interaction.followup.send("❌ Категория для заявок не найдена!", ephemeral=True)
            return
        
        overwrites = {
            interaction.guild.default_role: discord.PermissionOverwrite(read_messages=False),
            interaction.user: discord.PermissionOverwrite(read_messages=True, send_messages=True, attach_files=True, embed_links=True),
            interaction.guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True)
        }
        
        for role_id in APPLICATION_MANAGER_ROLES:
            role = interaction.guild.get_role(role_id)
            if role:
                overwrites[role] = discord.PermissionOverwrite(read_messages=True, send_messages=True, manage_messages=True)
        
        channel_name = f"📋-заявка-{interaction.user.name}"
        channel = await interaction.guild.create_text_channel(name=channel_name, category=category, overwrites=overwrites)
        temp_channels[interaction.user.id] = channel.id
        
        # Отправляем упоминание ролей
        mention_roles = []
        for role_id in APPLICATION_MANAGER_ROLES:
            role = interaction.guild.get_role(role_id)
            if role:
                mention_roles.append(role.mention)
        
        if mention_roles:
            await channel.send(f"{' '.join(mention_roles)} 🔔 **Новая заявка!**\nПожалуйста, обратите внимание!")
        
        application_data = {
            "game_name": self.game_name.value,
            "real_age": self.real_age.value,
            "hours": self.hours.value,
            "real_name": self.real_name.value,
            "goal": self.goal.value
        }
        
        # Сохраняем в БД
        await db.save_application(
            user_id=interaction.user.id,
            user_name=interaction.user.name,
            data=application_data,
            channel_id=channel.id,
            log_message_id=0
        )
        
        # Сохраняем в историю со статусом "pending" (без ссылки)
        await db.save_application_history(
            user_id=interaction.user.id,
            data=application_data,
            status="pending",
            log_message_link=None
        )
        
        # Получаем историю заявок
        previous_text = await get_previous_applications_text(interaction.user.id)
        
        embed = discord.Embed(
            title=f"📝 Заявка от {interaction.user.name}",
            description=f"**Кандидат:** {interaction.user.mention}\n\n"
                       f"**📋 ИНФОРМАЦИЯ:**\n"
                       f"🎮 Имя в игре: **{self.game_name.value}**\n"
                       f"📖 Реальный возраст: **{self.real_age.value}**\n"
                       f"⏱️ Часов в GTA: **{self.hours.value}**\n"
                       f"👤 Реальное имя: **{self.real_name.value}**\n\n"
                       f"**🎯 ЦЕЛЬ ВСТУПЛЕНИЯ:**\n{self.goal.value}",
            color=discord.Color.blue(),
            timestamp=datetime.now()
        )
        
        if previous_text:
            embed.description += previous_text
        
        embed.set_footer(text="Заявка ожидает рассмотрения")
        
        view = ApplicationReviewView(interaction.user.id, interaction.user.mention, channel.id, application_data)
        await channel.send(embed=embed, view=view)
        await channel.send(f"{interaction.user.mention} 🔔 Добро пожаловать! Администрация скоро рассмотрит вашу заявку.")
        
        await update_applications_panel(interaction.guild)
        
        await interaction.followup.send(f"✅ Заявка создана!", ephemeral=True)

class ApplicationReviewView(discord.ui.View):
    def __init__(self, user_id: int, user_mention: str, channel_id: int, application_data: dict):
        super().__init__(timeout=None)
        self.user_id = user_id
        self.user_mention = user_mention
        self.channel_id = channel_id
        self.application_data = application_data
    
    async def check_permission(self, interaction: discord.Interaction) -> bool:
        if not has_application_permission(interaction):
            await auto_delete_message(interaction, "❌ У вас нет прав для этого действия!", 3)
            return False
        return True
    
    @discord.ui.button(label="✅ Принять", style=discord.ButtonStyle.success, custom_id="accept_app")
    async def accept_application(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await self.check_permission(interaction):
            return
        
        member = interaction.guild.get_member(self.user_id)
        if not member:
            await auto_delete_message(interaction, "❌ Пользователь не найден!", 3)
            return
        
        # Снимаем временную роль, если была
        temp_role = interaction.guild.get_role(VOICE_ACCESS_ROLE_ID)
        if temp_role and temp_role in member.roles:
            try:
                await member.remove_roles(temp_role, reason="Заявка принята, доступ больше не нужен")
            except:
                pass
        
        # Обновляем статус в БД (таблица applications)
        await db.update_application_status(self.user_id, "accepted")
        
        # Получаем историю заявок для лога
        previous_text = await get_previous_applications_text(self.user_id)
        
        # Отправляем в лог-канал
        log_description = (
            f"**Кандидат:** {member.mention}\n"
            f"**Модератор:** {interaction.user.mention}\n\n"
            f"**📋 Информация о кандидате:**\n"
            f"🎮 Имя в игре: **{self.application_data['game_name']}**\n"
            f"📖 Реальный возраст: **{self.application_data['real_age']}**\n"
            f"⏱️ Часов в GTA: **{self.application_data['hours']}**\n"
            f"👤 Реальное имя: **{self.application_data['real_name']}**\n\n"
            f"**🎯 Цель вступления:**\n{self.application_data['goal']}"
        )
        
        if previous_text:
            log_description += previous_text
        
        log_link = await send_to_log_channel(
            interaction.guild,
            "✅ ЗАЯВКА ПРИНЯТА",
            log_description,
            discord.Color.green()
        )
        
        # Обновляем статус в ИСТОРИИ (таблица applications_history)
        await db.update_application_history_status(
            user_id=self.user_id,
            status="accepted",
            log_message_link=log_link
        )
        
        # Выдаём роль academ
        academ_role = interaction.guild.get_role(ACADEM_ROLE_ID)
        if academ_role:
            await member.add_roles(academ_role)
        
        await auto_delete_message(interaction, f"✅ Заявка {member.mention} принята! Добро пожаловать в семью!", 4)
        
        # Удаляем временный канал
        channel_to_delete = interaction.guild.get_channel(self.channel_id)
        if channel_to_delete:
            try:
                await channel_to_delete.delete()
            except:
                pass
        
        
        
        accept_embed = discord.Embed(
            title="🎉 ЗАЯВКА ПРИНЯТА!",
            description="**Добро пожаловать в семью Sugar!**\n\nМы рады видеть вас в нашем составе. Вместе мы будем развиваться, учиться новому и достигать новых вершин!",
            color=discord.Color.green()
        )
        accept_embed.set_footer(text=BOT_FOOTER)
        await member.send(embed=accept_embed)
        
        await update_applications_panel(interaction.guild)
        temp_channels.pop(self.user_id, None)
    
    @discord.ui.button(label="📞 Вызвать на обзвон", style=discord.ButtonStyle.primary, custom_id="call_app")
    async def call_application(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await self.check_permission(interaction):
            return
        
        if self.user_id not in temp_channels:
            await auto_delete_message(interaction, "❌ Канал заявки не найден!", 3)
            return
        
        view = VoiceChannelView(self.user_id, self.user_mention, temp_channels[self.user_id], VOICE_CATEGORY_ID, interaction.client)
        await interaction.response.send_message("🎤 Выберите голосовой канал для обзвона:", view=view, ephemeral=True)
    
    @discord.ui.button(label="❌ Отклонить", style=discord.ButtonStyle.danger, custom_id="reject_app")
    async def reject_application(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await self.check_permission(interaction):
            return
        
        modal = RejectModal(self.user_id, self.user_mention, self.channel_id, self.application_data)
        await interaction.response.send_modal(modal)

class VoiceChannelSelect(discord.ui.Select):
    def __init__(self, user_id: int, user_mention: str, channel_id: int, voice_category_id: int, bot_instance):
        self.user_id = user_id
        self.user_mention = user_mention
        self.application_channel_id = channel_id
        self.voice_category_id = voice_category_id
        self.bot = bot_instance
        
        options = []
        for guild in self.bot.guilds:
            category = guild.get_channel(voice_category_id)
            if category and isinstance(category, discord.CategoryChannel):
                for ch in category.voice_channels:
                    options.append(discord.SelectOption(label=ch.name, value=str(ch.id)))
                break
        
        if not options:
            options.append(discord.SelectOption(label="Нет голосовых каналов", value="none"))
        
        options.append(discord.SelectOption(label="🔘 Другой канал", value="other"))
        
        super().__init__(placeholder="Выберите голосовой канал для обзвона", options=options, min_values=1, max_values=1)
    
    async def callback(self, interaction: discord.Interaction):
        if not has_application_permission(interaction):
            await interaction.response.send_message("❌ Нет прав для вызова на обзвон!", ephemeral=True)
            return
        
        if self.values[0] == "none":
            await interaction.response.send_message("❌ Нет доступных голосовых каналов!", ephemeral=True)
            return
        
        if self.values[0] == "other":
            modal = VoiceChannelModal(self.user_id, self.user_mention, self.application_channel_id)
            await interaction.response.send_modal(modal)
            return
        
        voice_channel_id = int(self.values[0])
        voice_channel = interaction.guild.get_channel(voice_channel_id)
        
        if not voice_channel or not isinstance(voice_channel, discord.VoiceChannel):
            await interaction.response.send_message("❌ Голосовой канал не найден!", ephemeral=True)
            return
        
        member = interaction.guild.get_member(self.user_id)
        if not member:
            await interaction.response.send_message("❌ Пользователь не найден!", ephemeral=True)
            return
        
        await interaction.response.defer(ephemeral=True)
        
        # Выдаём временную роль
        temp_role = interaction.guild.get_role(VOICE_ACCESS_ROLE_ID)
        if not temp_role:
            await interaction.followup.send("❌ Роль для доступа к голосовым каналам не настроена!", ephemeral=True)
            return
        
        try:
            await member.add_roles(temp_role)
        except Exception as e:
            await interaction.followup.send(f"❌ Ошибка выдачи роли: {str(e)}", ephemeral=True)
            return
        
        channel = interaction.guild.get_channel(self.application_channel_id)
        if channel:
            call_embed = discord.Embed(
                title="📞 ПРИГЛАШЕНИЕ НА ОБЗВОН",
                description=f"{member.mention}, вас пригласили на обзвон в канал {voice_channel.mention}!\n\n"
                           f"**Модератор:** {interaction.user.mention}\n"
                           f"⚠️ У вас есть **30 минут**, чтобы зайти в голосовой канал.",
                color=discord.Color.gold()
            )
            call_embed.set_footer(text=BOT_FOOTER)
            await channel.send(embed=call_embed)
        
        try:
            dm_embed = discord.Embed(
                title="📞 ПРИГЛАШЕНИЕ НА ОБЗВОН",
                description=f"Вас пригласили на голосовой обзвон!\n\n"
                           f"**Модератор:** {interaction.user.mention}\n"
                           f"**Голосовой канал:** {voice_channel.mention}\n\n"
                           f"⚠️ У вас есть **30 минут**, чтобы зайти в голосовой канал.",
                color=discord.Color.gold()
            )
            dm_embed.set_footer(text=BOT_FOOTER)
            await member.send(embed=dm_embed)
        except:
            pass
        
        await interaction.followup.send(f"✅ {member.mention} приглашён на обзвон", ephemeral=True)


class VoiceChannelModal(discord.ui.Modal, title="🎤 Выбор голосового канала"):
    channel_id = discord.ui.TextInput(label="ID голосового канала", placeholder="Введите ID канала", required=True, max_length=20)
    
    def __init__(self, user_id: int, user_mention: str, channel_id: int):
        super().__init__()
        self.user_id = user_id
        self.user_mention = user_mention
        self.application_channel_id = channel_id
    
    async def on_submit(self, interaction: discord.Interaction):
        if not has_application_permission(interaction):
            await interaction.response.send_message("❌ Нет прав!", ephemeral=True)
            return
        
        try:
            voice_channel_id = int(self.channel_id.value)
            voice_channel = interaction.guild.get_channel(voice_channel_id)
            if not voice_channel or not isinstance(voice_channel, discord.VoiceChannel):
                await interaction.response.send_message("❌ Канал не найден!", ephemeral=True)
                return
        except ValueError:
            await interaction.response.send_message("❌ Неверный ID!", ephemeral=True)
            return
        
        member = interaction.guild.get_member(self.user_id)
        if not member:
            await interaction.response.send_message("❌ Пользователь не найден!", ephemeral=True)
            return
        
        await interaction.response.defer(ephemeral=True)
        
        # Выдаём временную роль
        temp_role = interaction.guild.get_role(VOICE_ACCESS_ROLE_ID)
        if not temp_role:
            await interaction.followup.send("❌ Роль не настроена!", ephemeral=True)
            return
        
        try:
            await member.add_roles(temp_role)
        except Exception as e:
            await interaction.followup.send(f"❌ Ошибка: {str(e)}", ephemeral=True)
            return
        
        channel = interaction.guild.get_channel(self.application_channel_id)
        if channel:
            call_embed = discord.Embed(
                title="📞 ПРИГЛАШЕНИЕ НА ОБЗВОН",
                description=f"{member.mention}, вас пригласили на обзвон в канал {voice_channel.mention}!\n\n"
                           f"**Модератор:** {interaction.user.mention}",
                color=discord.Color.gold()
            )
            call_embed.set_footer(text=BOT_FOOTER)
            await channel.send(embed=call_embed)
        
        try:
            dm_embed = discord.Embed(
                title="📞 ПРИГЛАШЕНИЕ НА ОБЗВОН",
                description=f"Вас пригласили на голосовой обзвон!\n\n"
                           f"**Модератор:** {interaction.user.mention}\n"
                           f"**Голосовой канал:** {voice_channel.mention}",
                color=discord.Color.gold()
            )
            dm_embed.set_footer(text=BOT_FOOTER)
            await member.send(embed=dm_embed)
        except:
            pass
        
        await interaction.followup.send(f"✅ {member.mention} приглашён на обзвон", ephemeral=True)


class VoiceChannelView(discord.ui.View):
    def __init__(self, user_id: int, user_mention: str, channel_id: int, voice_category_id: int, bot_instance):
        super().__init__(timeout=60)
        self.add_item(VoiceChannelSelect(user_id, user_mention, channel_id, voice_category_id, bot_instance))


class RejectModal(discord.ui.Modal, title="❌ Причина отказа"):
    reason = discord.ui.TextInput(label="Причина отказа", placeholder="Напишите причину...", required=True, max_length=500, style=discord.TextStyle.paragraph)
    
    def __init__(self, user_id: int, user_mention: str, channel_id: int, application_data: dict):
        super().__init__()
        self.user_id = user_id
        self.user_mention = user_mention
        self.channel_id = channel_id
        self.application_data = application_data
    
    async def on_submit(self, interaction: discord.Interaction):
        if not has_application_permission(interaction):
            await interaction.response.send_message("❌ Нет прав!", ephemeral=True)
            return
        
        await interaction.response.defer(ephemeral=True)
        
        member = interaction.guild.get_member(self.user_id)
        
        # Снимаем временную роль
        temp_role = interaction.guild.get_role(VOICE_ACCESS_ROLE_ID)
        if temp_role and member and temp_role in member.roles:
            try:
                await member.remove_roles(temp_role, reason="Заявка отклонена")
            except:
                pass
        
        # Обновляем статус в БД (таблица applications)
        await db.update_application_status(self.user_id, "rejected")
        
        # Получаем историю заявок для лога
        previous_text = await get_previous_applications_text(self.user_id)
        
        # Отправляем в лог-канал
        log_description = (
            f"**Кандидат:** {member.mention if member else self.user_id}\n"
            f"**Модератор:** {interaction.user.mention}\n"
            f"**Причина отказа:** {self.reason.value}\n\n"
            f"**📋 Информация о кандидате:**\n"
            f"🎮 Имя в игре: **{self.application_data['game_name']}**\n"
            f"📖 Реальный возраст: **{self.application_data['real_age']}**\n"
            f"⏱️ Часов в GTA: **{self.application_data['hours']}**\n"
            f"👤 Реальное имя: **{self.application_data['real_name']}**\n\n"
            f"**🎯 Цель вступления:**\n{self.application_data['goal']}"
        )
        
        if previous_text:
            log_description += previous_text
        
        log_link = await send_to_log_channel(
            interaction.guild,
            "❌ ЗАЯВКА ОТКЛОНЕНА",
            log_description,
            discord.Color.red()
        )
        
        # Обновляем статус в ИСТОРИИ (таблица applications_history)
        await db.update_application_history_status(
            user_id=self.user_id,
            status="rejected",
            log_message_link=log_link
        )
        
        if member:
            reject_embed = discord.Embed(
                title="😔 ЗАЯВКА ОТКЛОНЕНА",
                description=f"**Причина отказа:** {self.reason.value}\n\nК сожалению, ваша заявка не была одобрена.\nВы можете подать новую заявку в любое время.",
                color=discord.Color.red()
            )
            reject_embed.set_footer(text=BOT_FOOTER)
            await member.send(embed=reject_embed)
        
        # 👇 СНАЧАЛА ОТВЕЧАЕМ ПОЛЬЗОВАТЕЛЮ (до удаления канала)
        await interaction.followup.send("❌ Заявка отклонена. Причина отправлена пользователю.", ephemeral=True)
        
        # 👇 ПОТОМ УДАЛЯЕМ КАНАЛ
        channel_to_delete = interaction.guild.get_channel(self.channel_id)
        if channel_to_delete:
            try:
                await channel_to_delete.delete()
            except:
                pass
        
        await update_applications_panel(interaction.guild)
        temp_channels.pop(self.user_id, None)


class ApplicationButton(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
    
    @discord.ui.button(label="📝 Подать заявку", style=discord.ButtonStyle.primary, custom_id="apply_button")
    async def apply_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(ApplicationModal())


async def create_applications_panel(channel):
    """Создаёт панель заявок в указанном канале"""
    print(f"📢 Создаю панель заявок в канале {channel.name}...")
    
    static_embed = create_static_applications_embed()
    
    view = ApplicationButton()
    message = await channel.send(embed=static_embed, view=view)
    
    # Сохраняем информацию о панели
    panels_info = await db.get_panels_info() or {}
    panels_info["applications_channel_id"] = channel.id
    panels_info["applications_message_id"] = message.id
    await db.save_panels_info(panels_info)
    
    print(f"✅ Панель заявок успешно создана!")
    return message


async def update_applications_panel(guild):
    """Обновляет панель заявок на сервере"""
    panels_info = await db.get_panels_info()
    
    if not panels_info or not panels_info.get("applications_channel_id"):
        # Если панель не сохранена, создаём в канале по умолчанию
        if APPLICATIONS_CHANNEL_ID:
            channel = guild.get_channel(APPLICATIONS_CHANNEL_ID)
            if channel:
                await create_applications_panel(channel)
        return
    
    channel = guild.get_channel(panels_info["applications_channel_id"])
    if not channel:
        return
    
    try:
        message = await channel.fetch_message(panels_info["applications_message_id"])
        static_embed = create_static_applications_embed()
        await message.edit(embed=static_embed, view=ApplicationButton())
    except:
        # Если сообщение не найдено, создаём новую панель
        await create_applications_panel(channel)


async def restore_applications_panel(bot_instance):
    """Восстанавливает панель заявок после перезапуска или создаёт при первом запуске"""
    global bot
    bot = bot_instance
    
    print("🔄 Проверка панели заявок...")
    
    # Получаем сохранённую информацию о панели
    panels_info = await db.get_panels_info()
    
    # Если есть сохранённая панель - восстанавливаем её
    if panels_info and panels_info.get("applications_channel_id"):
        channel = bot_instance.get_channel(panels_info["applications_channel_id"])
        if channel:
            try:
                message = await channel.fetch_message(panels_info["applications_message_id"])
                static_embed = create_static_applications_embed()
                await message.edit(embed=static_embed, view=ApplicationButton())
                print(f"✅ Панель заявок восстановлена в канале {channel.name}")
                return
            except:
                print(f"⚠️ Сообщение панели не найдено, создаю новое...")
    
    # Если панели нет - создаём новую
    if APPLICATIONS_CHANNEL_ID:
        channel = bot_instance.get_channel(APPLICATIONS_CHANNEL_ID)
        if channel:
            print(f"📢 Создаю панель заявок в канале {channel.name}")
            await create_applications_panel(channel)
            return
    
    # Если канал в конфиге не указан - ищем первый доступный
    for guild in bot_instance.guilds:
        for channel in guild.text_channels:
            if channel.permissions_for(guild.me).send_messages:
                print(f"📢 Создаю панель заявок в канале {channel.name}")
                await create_applications_panel(channel)
                return
    
    print("❌ Не удалось найти подходящий канал для панели заявок!")


async def setup_application_commands(bot_instance):
    global bot
    bot = bot_instance
    
    @bot.tree.command(name="setup_applications", description="Создать панель заявок")
    @app_commands.default_permissions(administrator=True)
    async def setup_applications(interaction: discord.Interaction):
        await create_applications_panel(interaction.channel)
        await interaction.response.send_message(f"✅ Панель заявок создана в канале {interaction.channel.mention}", ephemeral=True)
    
    @bot.tree.command(name="application_status", description="Проверить статус своей заявки")
    async def application_status(interaction: discord.Interaction):
        application = await db.get_application(interaction.user.id)
        if not application:
            await interaction.response.send_message("📝 У вас нет активных заявок.", ephemeral=True)
            return
        
        previous_text = await get_previous_applications_text(interaction.user.id)
        
        status_text = {
            "pending": "⏳ На рассмотрении",
            "accepted": "✅ Принята! Добро пожаловать в семью!",
            "rejected": "❌ Отклонена"
        }.get(application["status"], "⏳ На рассмотрении")
        
        message = f"**Статус вашей заявки:** {status_text}"
        if previous_text:
            message += previous_text
        
        await interaction.response.send_message(message, ephemeral=True)