# cogs/events.py
import discord
from discord.ext import tasks
from discord import app_commands
from datetime import datetime, timedelta
import asyncio
import json
from config import (
    BOT_FOOTER, EVENT_MANAGER_ROLES, EVENTS_CHANNEL_ID, 
    EVENTS_CREATION_CHANNEL_ID, LOG_CHANNEL_ID
)

# Глобальные переменные
bot = None
db = None
event_id_counter = 1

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

def has_event_permission(interaction: discord.Interaction) -> bool:
    """Проверяет права на управление мероприятиями"""
    if interaction.user.guild_permissions.administrator:
        return True
    user_roles = [role.id for role in interaction.user.roles]
    return any(role_id in user_roles for role_id in EVENT_MANAGER_ROLES)

def create_static_events_embed() -> discord.Embed:
    """Создаёт статичный embed с инструкцией по созданию мероприятий"""
    embed = discord.Embed(
        title="🎯 Управление мероприятиями",
        description=(
            "**Здесь вы можете создавать и управлять мероприятиями семьи!**\n\n"
            "**📌 Как создать мероприятие:**\n"
            "1️⃣ Нажми на кнопку **«Создать мероприятие»**\n"
            "2️⃣ Заполните форму:\n"
            "   • Название мероприятия\n"
            "   • Дату (ДД.ММ)\n"
            "   • Время (ЧЧ:ММ)\n"
            "   • Количество основных мест\n\n"
            "**📌 Участники могут:**\n"
            "• Присоединиться к мероприятию\n"
            "• Покинуть мероприятие\n\n"
            "**📌 Администраторы могут:**\n"
            "• Перемещать игроков между составами\n"
            "• Изменить время мероприятия\n"
            "• Закрыть/открыть запись\n"
            "• Удалить мероприятие\n\n"
            "**⚠️ Важно:**\n"
            "• За 3 минуты до начала запись автоматически закрывается\n"
            "• Участники с высоким приоритетом попадают в основной состав"
        ),
        color=discord.Color.dark_gray()
    )
    embed.set_footer(text=BOT_FOOTER)
    return embed

# ID ролей для сортировки
PRIORITY_ROLES = {
    "high_tier": 1499104360028704909,
    "mid_tier": 1499103484161687582,
    "low_tier": 1499102864260337684,
}

# Эмодзи для ролей
ROLE_EMOJIS = {
    "high_tier": "🥇",
    "mid_tier": "🥈",
    "low_tier": "🥉",
    "other": "💩"
}

def get_user_priority(user_id: int, guild) -> int:
    member = guild.get_member(user_id)
    if not member:
        return 999
    high_role = guild.get_role(PRIORITY_ROLES["high_tier"])
    mid_role = guild.get_role(PRIORITY_ROLES["mid_tier"])
    low_role = guild.get_role(PRIORITY_ROLES["low_tier"])
    if high_role and high_role in member.roles:
        return 1
    elif mid_role and mid_role in member.roles:
        return 2
    elif low_role and low_role in member.roles:
        return 3
    return 4

def sort_players_by_priority(players: list, guild) -> list:
    return sorted(players, key=lambda uid: get_user_priority(uid, guild))

def get_player_emoji(user_id: int, guild) -> str:
    member = guild.get_member(user_id) if guild else None
    if not member:
        return ROLE_EMOJIS["other"]
    high_role = guild.get_role(PRIORITY_ROLES["high_tier"])
    mid_role = guild.get_role(PRIORITY_ROLES["mid_tier"])
    low_role = guild.get_role(PRIORITY_ROLES["low_tier"])
    if high_role and high_role in member.roles:
        return ROLE_EMOJIS["high_tier"]
    elif mid_role and mid_role in member.roles:
        return ROLE_EMOJIS["mid_tier"]
    elif low_role and low_role in member.roles:
        return ROLE_EMOJIS["low_tier"]
    else:
        return ROLE_EMOJIS["other"]

class EditEventModal(discord.ui.Modal, title="✏️ РЕДАКТИРОВАНИЕ МЕРОПРИЯТИЯ"):
    new_date = discord.ui.TextInput(label="📅 НОВАЯ ДАТА (ДД.ММ)", placeholder="15.05", required=True, max_length=5)
    new_time = discord.ui.TextInput(label="⏰ НОВОЕ ВРЕМЯ (ЧЧ:ММ)", placeholder="20:00", required=True, max_length=5)
    
    def __init__(self, event_id: int):
        super().__init__()
        self.event_id = event_id
    
    async def on_submit(self, interaction: discord.Interaction):
        if not has_event_permission(interaction):
            await auto_delete_message(interaction, "❌ Нет прав!", 3)
            return
        
        try:
            day, month = map(int, self.new_date.value.split('.'))
            hour, minute = map(int, self.new_time.value.split(':'))
            current_year = datetime.now().year
            event_time = datetime(current_year, month, day, hour, minute)
            if event_time < datetime.now():
                event_time = datetime(current_year + 1, month, day, hour, minute)
        except ValueError:
            await auto_delete_message(interaction, "❌ Неверный формат!", 3)
            return
        
        events = await db.get_all_events()
        event = events.get(self.event_id)
        if not event:
            await auto_delete_message(interaction, "❌ Мероприятие не найдено!", 3)
            return
        
        old_time = event["time"]
        
        if event["closed"] and old_time <= datetime.now():
            await db.update_event_closed(self.event_id, False)
        
        await db.update_event_time(self.event_id, event_time.isoformat())
        
        channel = interaction.guild.get_channel(event["channel_id"])
        if channel and event["message_id"]:
            try:
                message = await channel.fetch_message(event["message_id"])
                embed = await create_event_embed(self.event_id, interaction.guild)
                await message.edit(embed=embed, view=EventControlView(self.event_id))
            except:
                pass
        
        await auto_delete_message(interaction, f"✅ Время изменено!", 3)

class CreateEventModal(discord.ui.Modal, title="🎯 СОЗДАНИЕ МЕРОПРИЯТИЯ"):
    name = discord.ui.TextInput(label="📌 НАЗВАНИЕ", placeholder="КАПТ", required=True, max_length=100)
    date = discord.ui.TextInput(label="📅 ДАТА (ДД.ММ)", placeholder="15.05", required=True, max_length=5)
    time = discord.ui.TextInput(label="⏰ ВРЕМЯ (ЧЧ:ММ)", placeholder="20:00", required=True, max_length=5)
    main_slots = discord.ui.TextInput(label="🟢 КОЛИЧЕСТВО МЕСТ", placeholder="10", required=True, max_length=3, default="10")
    
    async def on_submit(self, interaction: discord.Interaction):
        if not has_event_permission(interaction):
            await auto_delete_message(interaction, "❌ Нет прав для создания мероприятий!", 3)
            return
        
        global event_id_counter
        try:
            day, month = map(int, self.date.value.split('.'))
            hour, minute = map(int, self.time.value.split(':'))
            current_year = datetime.now().year
            event_time = datetime(current_year, month, day, hour, minute)
            if event_time < datetime.now():
                event_time = datetime(current_year + 1, month, day, hour, minute)
            main_slots = int(self.main_slots.value)
        except ValueError:
            await auto_delete_message(interaction, "❌ Неверный формат! Используйте ДД.ММ и ЧЧ:ММ", 3)
            return
        
        events_channel = interaction.guild.get_channel(EVENTS_CREATION_CHANNEL_ID)
        if not events_channel:
            await auto_delete_message(interaction, "❌ Канал для публикации мероприятий не найден!", 3)
            return
        
        event_id = event_id_counter
        event_id_counter += 1
        
        await db.save_event(
            event_id=event_id,
            name=self.name.value.upper(),
            time=event_time,
            main_slots=main_slots,
            channel_id=events_channel.id,
            message_id=0
        )
        
        embed = await create_event_embed(event_id, interaction.guild)
        view = EventControlView(event_id)
        
        message = await events_channel.send("@everyone", embed=embed, view=view)
        await db.update_event_message_id(event_id, message.id)
        
        await auto_delete_message(interaction, f"✅ Мероприятие **{self.name.value.upper()}** создано!", 4)

class DeleteEventView(discord.ui.View):
    """Подтверждение удаления мероприятия"""
    def __init__(self, event_id: int):
        super().__init__(timeout=30)
        self.event_id = event_id
    
    @discord.ui.button(label="✅ Да, удалить", style=discord.ButtonStyle.danger, custom_id="confirm_delete")
    async def confirm_delete(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not has_event_permission(interaction):
            await auto_delete_message(interaction, "❌ Нет прав!", 3)
            return
        
        events = await db.get_all_events()
        event = events.get(self.event_id)
        if not event:
            await auto_delete_message(interaction, "❌ Мероприятие не найдено!", 3)
            return
        
        channel = interaction.guild.get_channel(event["channel_id"])
        if channel and event["message_id"]:
            try:
                message = await channel.fetch_message(event["message_id"])
                await message.delete()
            except:
                pass
        
        await db.delete_event(self.event_id)
        
        await interaction.response.send_message("✅ Мероприятие удалено!", ephemeral=True)
    
    @discord.ui.button(label="❌ Отмена", style=discord.ButtonStyle.secondary, custom_id="cancel_delete")
    async def cancel_delete(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message("❌ Удаление отменено", ephemeral=True)

async def create_event_embed(event_id: int, guild=None) -> discord.Embed:
    """Создаёт embed для мероприятия"""
    events = await db.get_all_events()
    event = events.get(event_id)
    if not event:
        return discord.Embed(title="Ошибка", description="Мероприятие не найдено")
    
    time = event["time"] if isinstance(event["time"], datetime) else datetime.fromisoformat(event["time"])
    main_players = event["main_players"]
    reserve_players = event["reserve_players"]
    closed = event["closed"]
    main_slots = event["main_slots"]
    
    now = datetime.now()
    time_left = time - now
    
    if time_left.total_seconds() > 0:
        hours = int(time_left.total_seconds() // 3600)
        minutes = int((time_left.total_seconds() % 3600) // 60)
        if hours > 24:
            days = hours // 24
            time_status = f"⏰ ДО НАЧАЛА: {days}д {hours % 24}ч {minutes}мин"
        elif hours > 0:
            time_status = f"⏰ ДО НАЧАЛА: {hours}ч {minutes}мин"
        else:
            time_status = f"⏰ ДО НАЧАЛА: {minutes}мин"
        color = discord.Color.green()
    else:
        time_status = "🔴 МЕРОПРИЯТИЕ НАЧАЛОСЬ"
        color = discord.Color.red()
    
    icon = "⚔️"
    
    if guild:
        sorted_main = sort_players_by_priority(main_players, guild)
        sorted_reserve = sort_players_by_priority(reserve_players, guild)
    else:
        sorted_main = main_players
        sorted_reserve = reserve_players
    
    main_list = ""
    if sorted_main:
        for i, uid in enumerate(sorted_main, 1):
            emoji = get_player_emoji(uid, guild)
            main_list += f"{i}. {emoji} <@{uid}>\n"
    else:
        main_list = "*Пока никого нет*"
    
    reserve_list = ""
    if sorted_reserve:
        for i, uid in enumerate(sorted_reserve, 1):
            emoji = get_player_emoji(uid, guild)
            reserve_list += f"{i}. {emoji} <@{uid}>\n"
    else:
        reserve_list = "*Пока никого нет*"
    
    description = f"**📅 {time.strftime('%d.%m.%Y')} в {time.strftime('%H:%M')}**\n{time_status}\n\n"
    
    embed = discord.Embed(title=f"{icon} {event['name']} {icon}", description=description, color=color)
    embed.add_field(name=f"🟢 ОСНОВНОЙ СОСТАВ ({len(main_players)}/{main_slots})", value=main_list, inline=True)
    embed.add_field(name=f"🟡 РЕЗЕРВ ({len(reserve_players)})", value=reserve_list, inline=True)
    embed.add_field(name="", value="", inline=False)
    
    if closed:
        embed.add_field(name="ㅤ", value="🔒 ЗАПИСЬ ЗАКРЫТА", inline=False)
    else:
        embed.add_field(name="ㅤ", value="🔓 ЗАПИСЬ ОТКРЫТА", inline=False)
    
    embed.set_footer(text=BOT_FOOTER)
    return embed

class EventControlView(discord.ui.View):
    def __init__(self, event_id: int):
        super().__init__(timeout=None)
        self.event_id = event_id
        
        # Кнопки первой строки (для всех)
        join_button = discord.ui.Button(label="➕ ПРИСОЕДИНИТЬСЯ", style=discord.ButtonStyle.success, custom_id=f"event_join_{event_id}", row=0)
        join_button.callback = self.join_callback
        self.add_item(join_button)
        
        leave_button = discord.ui.Button(label="❌ ПОКИНУТЬ", style=discord.ButtonStyle.danger, custom_id=f"event_leave_{event_id}", row=0)
        leave_button.callback = self.leave_callback
        self.add_item(leave_button)
        
        # Кнопки второй строки (только для админов)
        manage_button = discord.ui.Button(label="🔄 УПРАВЛЕНИЕ", style=discord.ButtonStyle.secondary, custom_id=f"event_manage_{event_id}", row=1)
        manage_button.callback = self.manage_callback
        self.add_item(manage_button)
        
        edit_time_button = discord.ui.Button(label="✏️ ИЗМЕНИТЬ ВРЕМЯ", style=discord.ButtonStyle.secondary, custom_id=f"event_edit_{event_id}", row=1)
        edit_time_button.callback = self.edit_time_callback
        self.add_item(edit_time_button)
        
        delete_button = discord.ui.Button(label="🗑️ УДАЛИТЬ", style=discord.ButtonStyle.danger, custom_id=f"event_delete_{event_id}", row=1)
        delete_button.callback = self.delete_callback
        self.add_item(delete_button)
        
        toggle_label = "🔒 ЗАКРЫТЬ ЗАПИСЬ"
        toggle_style = discord.ButtonStyle.secondary
        toggle_button = discord.ui.Button(label=toggle_label, style=toggle_style, custom_id=f"event_toggle_{event_id}", row=1)
        toggle_button.callback = self.toggle_callback
        self.add_item(toggle_button)
    
    async def update_toggle_button(self):
        events = await db.get_all_events()
        event = events.get(self.event_id)
        if not event:
            return
        
        for child in self.children:
            if child.custom_id == f"event_toggle_{self.event_id}":
                if event["closed"]:
                    child.label = "🔓 ОТКРЫТЬ ЗАПИСЬ"
                    child.style = discord.ButtonStyle.success
                else:
                    child.label = "🔒 ЗАКРЫТЬ ЗАПИСЬ"
                    child.style = discord.ButtonStyle.secondary
                break
    
    async def update_message(self, interaction: discord.Interaction):
        embed = await create_event_embed(self.event_id, interaction.guild)
        await self.update_toggle_button()
        await interaction.message.edit(embed=embed, view=self)
    
    async def join_callback(self, interaction: discord.Interaction):
        events = await db.get_all_events()
        event = events.get(self.event_id)
        if not event or event["closed"]:
            await auto_delete_message(interaction, "❌ Запись закрыта!", 3)
            return
        
        user_id = interaction.user.id
        user_name = interaction.user.display_name
        main_players = event["main_players"]
        reserve_players = event["reserve_players"]
        main_slots = event["main_slots"]
        
        if user_id in main_players or user_id in reserve_players:
            await auto_delete_message(interaction, f"❌ {user_name}, вы уже записаны!", 3)
            return
        
        if len(main_players) < main_slots:
            main_players.append(user_id)
            await db.update_event_main_players(self.event_id, main_players)
            await auto_delete_message(interaction, f"✅ {user_name}, вы записаны в ОСНОВНОЙ состав!", 3)
        else:
            reserve_players.append(user_id)
            await db.update_event_reserve_players(self.event_id, reserve_players)
            await auto_delete_message(interaction, f"✅ {user_name}, вы записаны в РЕЗЕРВ!", 3)
        
        await self.update_message(interaction)
    
    async def leave_callback(self, interaction: discord.Interaction):
        events = await db.get_all_events()
        event = events.get(self.event_id)
        if not event:
            await auto_delete_message(interaction, "❌ Мероприятие не найдено!", 3)
            return
        
        if event["closed"]:
            await auto_delete_message(interaction, "❌ Запись закрыта! Нельзя отписаться.", 3)
            return
        
        user_id = interaction.user.id
        user_name = interaction.user.display_name
        main_players = event["main_players"]
        reserve_players = event["reserve_players"]
        
        if user_id in main_players:
            main_players.remove(user_id)
            await db.update_event_main_players(self.event_id, main_players)
            await auto_delete_message(interaction, f"❌ {user_name}, вы удалены из ОСНОВНОГО состава!", 3)
        elif user_id in reserve_players:
            reserve_players.remove(user_id)
            await db.update_event_reserve_players(self.event_id, reserve_players)
            await auto_delete_message(interaction, f"❌ {user_name}, вы удалены из РЕЗЕРВА!", 3)
        else:
            await auto_delete_message(interaction, f"❌ {user_name}, вы не записаны!", 3)
            return
        
        await self.update_message(interaction)
    
    async def manage_callback(self, interaction: discord.Interaction):
        if not has_event_permission(interaction):
            await auto_delete_message(interaction, "❌ Нет прав для управления!", 3)
            return
        
        events = await db.get_all_events()
        event = events.get(self.event_id)
        if not event:
            await interaction.response.send_message("❌ Мероприятие не найдено!", ephemeral=True)
            return
        
        if not event["main_players"] and not event["reserve_players"]:
            await interaction.response.send_message("❌ Нет участников для управления!", ephemeral=True)
            return
        
        view = ManagePlayersView(self.event_id, event, interaction.guild)
        await interaction.response.send_message("🔄 Управление участниками:", view=view, ephemeral=True)
    
    async def edit_time_callback(self, interaction: discord.Interaction):
        if not has_event_permission(interaction):
            await auto_delete_message(interaction, "❌ Нет прав для изменения времени!", 3)
            return
        
        await interaction.response.send_modal(EditEventModal(self.event_id))
    
    async def delete_callback(self, interaction: discord.Interaction):
        if not has_event_permission(interaction):
            await auto_delete_message(interaction, "❌ Нет прав для удаления!", 3)
            return
        
        view = DeleteEventView(self.event_id)
        await interaction.response.send_message("⚠️ **Вы уверены, что хотите удалить мероприятие?**", view=view, ephemeral=True)
    
    async def toggle_callback(self, interaction: discord.Interaction):
        if not has_event_permission(interaction):
            await auto_delete_message(interaction, "❌ Нет прав для управления записью!", 3)
            return
        
        events = await db.get_all_events()
        event = events.get(self.event_id)
        if not event:
            return
        
        new_closed = not event["closed"]
        await db.update_event_closed(self.event_id, new_closed)
        await self.update_toggle_button()
        await self.update_message(interaction)
        
        if new_closed:
            await auto_delete_message(interaction, "✅ Запись ЗАКРЫТА!", 3)
        else:
            await auto_delete_message(interaction, "✅ Запись ОТКРЫТА!", 3)

class PlayerSelect(discord.ui.Select):
    def __init__(self, event_id: int, main_players: list, reserve_players: list, guild):
        self.event_id = event_id
        options = []
        
        for uid in main_players:
            member = guild.get_member(uid)
            label = f"🟢 {member.display_name}" if member else f"🟢 Пользователь {uid}"
            options.append(discord.SelectOption(label=label[:100], value=f"main_{uid}"))
        
        for uid in reserve_players:
            member = guild.get_member(uid)
            label = f"🟡 {member.display_name}" if member else f"🟡 Пользователь {uid}"
            options.append(discord.SelectOption(label=label[:100], value=f"reserve_{uid}"))
        
        if not options:
            options.append(discord.SelectOption(label="Нет участников", value="none"))
        
        super().__init__(placeholder="Выберите игрока", options=options, min_values=1, max_values=1)
    
    async def callback(self, interaction: discord.Interaction):
        await interaction.response.defer()

class ManagePlayersView(discord.ui.View):
    def __init__(self, event_id: int, event, guild):
        super().__init__(timeout=120)
        self.event_id = event_id
        self.event = event
        self.guild = guild
        
        self.add_item(PlayerSelect(event_id, event["main_players"], event["reserve_players"], guild))
        
        to_reserve = discord.ui.Button(label="➡️ В РЕЗЕРВ", style=discord.ButtonStyle.primary, custom_id=f"to_reserve_{event_id}", row=1)
        to_reserve.callback = self.move_to_reserve
        self.add_item(to_reserve)
        
        to_main = discord.ui.Button(label="⬅️ В ОСНОВНОЙ", style=discord.ButtonStyle.primary, custom_id=f"to_main_{event_id}", row=1)
        to_main.callback = self.move_to_main
        self.add_item(to_main)
        
        close_button = discord.ui.Button(label="❌ ЗАКРЫТЬ", style=discord.ButtonStyle.secondary, custom_id=f"close_{event_id}", row=1)
        close_button.callback = self.close_panel
        self.add_item(close_button)
    
    async def close_panel(self, interaction: discord.Interaction):
        await interaction.message.delete()
    
    async def get_selected_user(self, interaction: discord.Interaction):
        for child in self.children:
            if isinstance(child, PlayerSelect) and child.values:
                val = child.values[0]
                if val != "none" and "_" in val:
                    return val.split("_")[1], val.split("_")[0]
        return None, None
    
    async def refresh_view(self, interaction: discord.Interaction):
        events = await db.get_all_events()
        event = events.get(self.event_id)
        if event:
            self.event = event
            for child in self.children[:]:
                if isinstance(child, PlayerSelect):
                    self.remove_item(child)
            self.add_item(PlayerSelect(self.event_id, event["main_players"], event["reserve_players"], self.guild))
            await interaction.edit_original_response(view=self)
    
    async def move_to_reserve(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        
        user_id, user_type = await self.get_selected_user(interaction)
        if not user_id:
            await interaction.followup.send("❌ Сначала выберите игрока!", ephemeral=True)
            return
        
        events = await db.get_all_events()
        event = events.get(self.event_id)
        if not event:
            await interaction.followup.send("❌ Мероприятие не найдено!", ephemeral=True)
            return
        
        member = self.guild.get_member(int(user_id))
        user_name = member.display_name if member else f"Пользователь {user_id}"
        
        if user_type == "main":
            main_players = event["main_players"]
            reserve_players = event["reserve_players"]
            main_players.remove(int(user_id))
            reserve_players.append(int(user_id))
            await db.update_event_main_players(self.event_id, main_players)
            await db.update_event_reserve_players(self.event_id, reserve_players)
            await interaction.followup.send(f"✅ {user_name} перемещён в РЕЗЕРВ!", ephemeral=True)
        else:
            await interaction.followup.send(f"ℹ️ {user_name} уже в резерве!", ephemeral=True)
            return
        
        await self.update_main_message(interaction)
        await self.refresh_view(interaction)
    
    async def move_to_main(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        
        user_id, user_type = await self.get_selected_user(interaction)
        if not user_id:
            await interaction.followup.send("❌ Сначала выберите игрока!", ephemeral=True)
            return
        
        events = await db.get_all_events()
        event = events.get(self.event_id)
        if not event:
            await interaction.followup.send("❌ Мероприятие не найдено!", ephemeral=True)
            return
        
        member = self.guild.get_member(int(user_id))
        user_name = member.display_name if member else f"Пользователь {user_id}"
        
        if user_type == "reserve":
            main_players = event["main_players"]
            reserve_players = event["reserve_players"]
            main_slots = event["main_slots"]
            
            if len(main_players) >= main_slots:
                await interaction.followup.send(f"❌ Основной состав заполнен! Сначала освободите место.", ephemeral=True)
                return
            
            reserve_players.remove(int(user_id))
            main_players.append(int(user_id))
            await db.update_event_main_players(self.event_id, main_players)
            await db.update_event_reserve_players(self.event_id, reserve_players)
            await interaction.followup.send(f"✅ {user_name} перемещён в ОСНОВНОЙ состав!", ephemeral=True)
        else:
            await interaction.followup.send(f"ℹ️ {user_name} уже в основном составе!", ephemeral=True)
            return
        
        await self.update_main_message(interaction)
        await self.refresh_view(interaction)
    
    async def update_main_message(self, interaction):
        channel = interaction.guild.get_channel(self.event["channel_id"])
        if channel and self.event["message_id"]:
            try:
                message = await channel.fetch_message(self.event["message_id"])
                embed = await create_event_embed(self.event_id, self.guild)
                await message.edit(embed=embed, view=EventControlView(self.event_id))
            except:
                pass

class EventSetupView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        create_button = discord.ui.Button(label="🎯 СОЗДАТЬ МЕРОПРИЯТИЕ", style=discord.ButtonStyle.primary, custom_id="create_event_button", row=0)
        create_button.callback = self.create_event_button
        self.add_item(create_button)
    
    async def create_event_button(self, interaction: discord.Interaction):
        if not has_event_permission(interaction):
            await auto_delete_message(interaction, "❌ У вас нет прав для создания мероприятий!", 4)
            return
        
        await interaction.response.send_modal(CreateEventModal())

async def create_events_panel(channel):
    """Создаёт панель мероприятий в указанном канале"""
    print(f"📢 Создаю панель мероприятий в канале {channel.name}...")
    
    static_embed = create_static_events_embed()
    view = EventSetupView()
    message = await channel.send(embed=static_embed, view=view)
    
    panels_info = await db.get_panels_info() or {}
    panels_info["events_channel_id"] = channel.id
    panels_info["events_message_id"] = message.id
    await db.save_panels_info(panels_info)
    
    print(f"✅ Панель мероприятий успешно создана!")
    return message

async def restore_events_panel(bot_instance):
    """Восстанавливает панель мероприятий после перезапуска или создаёт при первом запуске"""
    global bot
    bot = bot_instance
    
    print("🔄 Проверка панели мероприятий...")
    
    panels_info = await db.get_panels_info()
    
    if panels_info and panels_info.get("events_channel_id"):
        channel = bot_instance.get_channel(panels_info["events_channel_id"])
        if channel:
            try:
                message = await channel.fetch_message(panels_info["events_message_id"])
                static_embed = create_static_events_embed()
                await message.edit(embed=static_embed, view=EventSetupView())
                print(f"✅ Панель мероприятий восстановлена в канале {channel.name}")
                return
            except:
                print(f"⚠️ Сообщение панели не найдено, создаю новое...")
    
    if EVENTS_CHANNEL_ID:
        channel = bot_instance.get_channel(EVENTS_CHANNEL_ID)
        if channel:
            print(f"📢 Создаю панель мероприятий в канале {channel.name}")
            await create_events_panel(channel)
            return
    
    for guild in bot_instance.guilds:
        for channel in guild.text_channels:
            if channel.permissions_for(guild.me).send_messages:
                print(f"📢 Создаю панель мероприятий в канале {channel.name}")
                await create_events_panel(channel)
                return
    
    print("❌ Не удалось найти подходящий канал для панели мероприятий!")

@tasks.loop(minutes=1)
async def check_events():
    """Каждую минуту проверяет мероприятия и обновляет их статус"""
    events = await db.get_all_events()
    now = datetime.now()
    
    for event_id, event in events.items():
        event_time = event["time"] if isinstance(event["time"], datetime) else datetime.fromisoformat(event["time"])
        time_left = (event_time - now).total_seconds()
        
        if 0 < time_left <= 180 and not event["closed"]:
            await db.update_event_closed(event_id, True)
            
            channel = bot.get_channel(event["channel_id"])
            if channel and event["message_id"]:
                try:
                    message = await channel.fetch_message(event["message_id"])
                    embed = await create_event_embed(event_id, channel.guild)
                    await message.edit(embed=embed, view=EventControlView(event_id))
                except:
                    pass

async def setup_event_commands(bot_instance):
    """Регистрация команд для мероприятий"""
    global bot
    bot = bot_instance
    
    @bot.tree.command(name="setup_events", description="Создать панель мероприятий")
    @app_commands.default_permissions(administrator=True)
    async def setup_events(interaction: discord.Interaction):
        await create_events_panel(interaction.channel)
        await interaction.response.send_message(f"✅ Панель мероприятий создана в канале {interaction.channel.mention}", ephemeral=True)