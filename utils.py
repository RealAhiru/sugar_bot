# utils.py
from datetime import datetime
import discord
from config import LOG_CHANNEL_ID, GUILD_ID, BOT_FOOTER

applications_history = {}
temp_channels = {}
events = {}
event_id_counter = 1

def get_previous_applications_text(user_id: int, current_log_message_id: int = None) -> str:
    if user_id not in applications_history or len(applications_history[user_id]) < 2:
        return ""
    text = "\n\n**📜 Предыдущие заявки:**\n"
    for i, app in enumerate(reversed(applications_history[user_id]), 1):
        if current_log_message_id and app.get("log_message_id") == current_log_message_id:
            continue
        date_str = app["timestamp"].strftime('%d.%m.%Y %H:%M')
        status_emoji = "✅" if app["status"] == "accepted" else "❌" if app["status"] == "rejected" else "⏳"
        link = f"https://discord.com/channels/{GUILD_ID}/{LOG_CHANNEL_ID}/{app['log_message_id']}"
        text += f"{i}. {status_emoji} [От {date_str}]({link})\n"
    return text

def save_application_to_history(user_id: int, log_message_id: int, data: dict, status: str = "pending"):
    if user_id not in applications_history:
        applications_history[user_id] = []
    applications_history[user_id].append({
        "log_message_id": log_message_id,
        "timestamp": datetime.now(),
        "game_name": data.get("game_name"),
        "real_age": data.get("real_age"),
        "hours": data.get("hours"),
        "real_name": data.get("real_name"),
        "goal": data.get("goal"),
        "status": status
    })

async def send_or_update_log_message(guild, title: str, description: str, color: discord.Color, message_id: int = None) -> int:
    log_channel = guild.get_channel(LOG_CHANNEL_ID)
    if not log_channel:
        return None
    embed = discord.Embed(title=title, description=description, color=color, timestamp=datetime.now())
    if message_id:
        try:
            message = await log_channel.fetch_message(message_id)
            await message.edit(embed=embed)
            return message_id
        except:
            message = await log_channel.send(embed=embed)
            return message.id
    else:
        message = await log_channel.send(embed=embed)
        return message.id

async def log_action(guild, title: str, description: str, color: discord.Color):
    log_channel = guild.get_channel(LOG_CHANNEL_ID)
    if log_channel:
        embed = discord.Embed(title=title, description=description, color=color, timestamp=datetime.now())
        await log_channel.send(embed=embed)