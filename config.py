# config.py
import os
from dotenv import load_dotenv

load_dotenv()

# ID каналов для панелей
APPLICATIONS_CHANNEL_ID = 1345682571861950555    # ID канала для панели заявок
EVENTS_CHANNEL_ID = 1499792487525650462          # ID канала для панели событий
TASKS_CHANNEL_ID = 1499886433778008276           # ID канала для панели заданий

# ID категорий
ADMIN_CHANNEL_ID = 1243890714203525172           # ID категории для временных каналов заявок
VOICE_CATEGORY_ID = 1274090992269787166          # ID категории с голосовыми каналами
TASKS_CATEGORY_ID = 1499727616532418630          # ID категории для заданий

# ID каналов для логов
LOG_CHANNEL_ID = 1345682686123053137             # ID канал для логов заявок
TASKS_LOG_CHANNEL_ID = 1500084853817741342       # ID канала для логов заданий

# События
EVENTS_CREATION_CHANNEL_ID = 1499804101939040296  # ID КАНАЛА ДЛЯ МЕРОПРИЯТИЙ

# ID ролей
ACADEM_ROLE_ID = 1292916303341813871             # ID роли academ
VOICE_ACCESS_ROLE_ID = 1499872177657483274       # ID роли для доступа к голосовым каналам

# Роли для управления
APPLICATION_MANAGER_ROLES = [1244300549675946007, 1244302312877330432, 1244307696505585724] # ID ролей для обработки заявок
EVENT_MANAGER_ROLES = [1244300549675946007, 1244302312877330432]       # ID ролей для управления событиями

# Настройки бота
BOT_FOOTER = "Семья Sugar | Majestic"
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")