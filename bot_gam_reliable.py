from telegram import ReplyKeyboardMarkup, ReplyKeyboardRemove, InputFile
from telegram.ext import Application, CommandHandler, MessageHandler, filters
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from datetime import datetime, timedelta
import os
import asyncio
import logging
import requests

# ========== ТВОИ НАСТРОЙКИ ==========
TOKEN = "8506013460:AAHWqsc6uclZj64cIuwFBhVbOq32VTWtJMM"
VOICE_FILE = "приветствие.ogg"
PDF_FILE = "Маршруты_автобусов_FM.pdf"
APPS_SCRIPT_URL = "https://script.google.com/macros/s/AKfycbyNuaSeMkub9kCLpAjODBkOJi2xRJT_zVTPEFriaGUCEsbZ-tq2R8O4iQG_toumXw0mCQ/exec"
YOUR_TELEGRAM_ID = 447720347

# Настройка логирования
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Проверяем файлы
if not os.path.exists(VOICE_FILE):
    print(f"❌ Файл {VOICE_FILE} не найден!")
    input("Нажмите Enter для выхода...")
    exit()

# ========== ФУНКЦИИ ДЛЯ ГУГЛ ТАБЛИЦЫ ==========

def get_data_from_zayavka(data_type="shifts"):
    """Получает данные с листа Заявка (смены или обучение)"""
    try:
        print(f"📡 Запрашиваю данные: {data_type}")
        params = {'type': data_type}
        response = requests.get(APPS_SCRIPT_URL, params=params, timeout=60)
        
        if response.status_code == 200:
            data = response.json()
            
            if isinstance(data, dict) and "error" in data:
                print(f"❌ Ошибка: {data['error']}")
                return None
            
            print("✅ Данные получены")
            return data
        else:
            print(f"❌ Ошибка HTTP: {response.status_code}")
            return None
            
    except Exception as e:
        print(f"❌ Ошибка: {e}")
        return None

def format_phone_with_plus(phone):
    """Добавляет + к номеру телефона"""
    if not phone:
        return ""
    
    phone_str = str(phone).strip()
    
    # Если уже есть +, оставляем как есть
    if phone_str.startswith('+'):
        return phone_str
    
    # Очищаем от всего кроме цифр
    clean_digits = ''.join(filter(str.isdigit, phone_str))
    if clean_digits:
        return f"+{clean_digits}"
    
    return phone_str

def format_shifts_message(data):
    """Форматирует данные из заявки (смены)"""
    if not data:
        return "❌ Нет данных"
    
    night = data.get('night', {})
    day_golden = data.get('dayGolden', {})
    day_metro = data.get('dayMetro', {})
    night2 = data.get('night2', {})
    
    shifts = [
        {"name": "🌙 НОЧЬ (Золотое яблоко)", "data": night},
        {"name": "☀️ ДЕНЬ (Золотое яблоко)", "data": day_golden},
        {"name": "☀️ ДЕНЬ (МЕТРО)", "data": day_metro},
        {"name": "🌙 НОЧЬ (Золотое яблоко)", "data": night2}
    ]
    
    message = ""
    found = False
    
    for shift in shifts:
        shift_data = shift["data"]
        shift_date = shift_data.get('date', '')
        staff_list = shift_data.get('staff', [])
        
        if staff_list and len(staff_list) > 0:
            found = True
            message += f"📆 {shift_date}\n"
            message += f"{shift['name']}\n\n"
            
            for i, name in enumerate(staff_list, 1):
                if name and str(name).strip():
                    message += f"{i}. {name}\n"
            
            message += "\n--\n\n"
    
    if not found:
        return "❌ Смен нет"
    
    return message.strip()

def format_training_message(data):
    """Форматирует данные обучения"""
    if not data:
        return "❌ Нет данных"
    
    training_date = data.get('date', '')
    staff_list = data.get('staff', [])
    
    if not staff_list or len(staff_list) == 0:
        return "❌ Обучения нет"
    
    message = f"📆 {training_date}\n"
    message += "📚 Обучение\n\n"
    
    for i, person in enumerate(staff_list, 1):
        if isinstance(person, list) and len(person) >= 2:
            name, phone = person[0], person[1]
            message += f"{i}. {name}\n"
            if phone:
                formatted_phone = format_phone_with_plus(phone)
                message += f"   {formatted_phone}\n"
        else:
            message += f"{i}. {person}\n"
    
    return message.strip()

async def get_shifts_report():
    """Получает отчёт по сменам"""
    try:
        data = get_data_from_zayavka("shifts")
        if data is None:
            return "❌ Ошибка таблицы"
        return format_shifts_message(data)
    except Exception as e:
        logger.error(f"Ошибка: {e}")
        return "❌ Ошибка"

async def get_training_report():
    """Получает отчёт по обучению"""
    try:
        data = get_data_from_zayavka("training")
        if data is None:
            return "❌ Ошибка таблицы"
        return format_training_message(data)
    except Exception as e:
        logger.error(f"Ошибка: {e}")
        return "❌ Ошибка"

# ========== ВСЕ ФУНКЦИИ БОТА ==========

async def start_command(update, context):
    keyboard = [
        ['🧚🏻‍♀️ Горничная'],
        ['🚀 Сборщик'],
        ['👷🏻 Грузчик'],
        ['🦺 Разнорабочий']
    ]
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
    await update.message.reply_text(
        "👋 Добро пожаловать в компанию GAM Персонал!\n\n"
        "✅ Выберите интересующую вас вакансию:",
        reply_markup=reply_markup
    )

async def send_voice_with_retry(update, context, max_retries=2):
    chat_id = update.message.chat_id
    for attempt in range(max_retries):
        try:
            print(f"🔄 Попытка {attempt + 1} отправки голосового...")
            loading_msg = await context.bot.send_message(
                chat_id=chat_id,
                text="⏳ Пожалуйста подождите 10-30 секунд, отправляется голосовое сообщение..."
            )
            await asyncio.sleep(3)
            await loading_msg.delete()
            
            with open(VOICE_FILE, 'rb') as voice_file:
                await context.bot.send_voice(
                    chat_id=chat_id,
                    voice=voice_file,
                    caption="🎧 Слушайте внимательно!",
                    read_timeout=60,
                    write_timeout=60,
                    connect_timeout=60
                )
            print("✅ Голосовое отправлено успешно!")
            return True
        except asyncio.TimeoutError:
            print(f"⏱️ Таймаут на попытке {attempt + 1}")
            if attempt < max_retries - 1:
                await asyncio.sleep(2)
            continue
        except Exception as e:
            print(f"❌ Ошибка на попытке {attempt + 1}: {e}")
            return False
    return False

async def handle_vacancy(update, context):
    text = update.message.text
    
    if '🚀 Сборщик' in text:
        user_id = update.message.from_user.id
        print(f"👤 Пользователь {user_id} выбрал 'Сборщик'")
        
        voice_sent = await send_voice_with_retry(update, context)
        
        if not voice_sent:
            print("❌ Голосовое не удалось отправить")
            await update.message.reply_text(
                "❌ Техническая ошибка при отправке голосового.\n"
                "Попробуйте позже или свяжитесь с отделом кадров."
            )
        
        await update.message.reply_text(
            "📋 Информация для кандидата:\n\n"
            "📝 Заполнить анкету для пропуска\n"
            "Ссылка на анкету: https://forms.gle/A6aVEUH8yxLUnR957\n\n"
            "👨‍💼 Ваш бригадир будет Михаил\n"
            "📞 Телефон: +7 (988) 949-09-11\n\n"
            "💡 Важный лайфхак: ему лучше писать в мессенджере MAX — он там постоянно и отвечает оперативно."
        )
        
        if os.path.exists(PDF_FILE):
            try:
                with open(PDF_FILE, 'rb') as pdf:
                    await update.message.reply_document(
                        document=pdf,
                        filename="Маршруты_автобусов_FM.pdf",
                        caption="📄 Расписание автобусов FM Logistic",
                        read_timeout=60,
                        write_timeout=60
                    )
            except:
                pass
        
        keyboard = [['Вернуться к вакансиям']]
        reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
        await update.message.reply_text(
            "Если у вас остались вопросы, задавайте их менеджеру @GAMpersonal",
            reply_markup=reply_markup
        )
    else:
        if '🧚🏻‍♀️' in text:
            emoji, name = '🧚🏻‍♀️', 'Горничная'
        elif '👷🏻' in text:
            emoji, name = '👷🏻', 'Грузчик'
        else:
            emoji, name = '🦺', 'Разнорабочий'
        
        keyboard = [['Вернуться к вакансиям']]
        reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
        await update.message.reply_text(
            f"Извините😇\n\nВакансия \"{name}\" {emoji} временно закрыта.\n\nВыберите другую вакансию❤️",
            reply_markup=reply_markup
        )

async def handle_return_to_vacancies(update, context):
    return await start_command(update, context)

async def gornichnaya_command(update, context):
    keyboard = [['Вернуться к вакансиям']]
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
    await update.message.reply_text(
        "Извините😇\n\nВакансия \"Горничная\" 🧚🏻‍♀️ временно закрыта.\n\nВыберите другую вакансию❤️",
        reply_markup=reply_markup
    )

async def sborschik_command(update, context):
    return await start_command(update, context)

async def gruzchik_command(update, context):
    keyboard = [['Вернуться к вакансиям']]
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
    await update.message.reply_text(
        "Извините😇\n\nВакансия \"Грузчик\" 👷🏻 временно закрыта.\n\nВыберите другую вакансию❤️",
        reply_markup=reply_markup
    )

async def raznorabochiy_command(update, context):
    keyboard = [['Вернуться к вакансиям']]
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
    await update.message.reply_text(
        "Извините😇\n\nВакансия \"Разнорабочий\" 🦺 временно закрыта.\n\nВыберите другую вакансию❤️",
        reply_markup=reply_markup
    )

async def marshruty_command(update, context):
    keyboard = [['Вернуться к вакансиям']]
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
    
    if os.path.exists(PDF_FILE):
        try:
            with open(PDF_FILE, 'rb') as pdf:
                await update.message.reply_document(
                    document=pdf,
                    filename="Маршруты_автобусов_FM.pdf",
                    caption="📄 Расписание автобусов FM Logistic",
                    read_timeout=60,
                    write_timeout=60
                )
        except:
            await update.message.reply_text("Файл с расписанием временно недоступен.")
    else:
        await update.message.reply_text("Файл с расписанием не найден.")
    
    await update.message.reply_text(
        "Если у вас остались вопросы, задавайте их менеджеру @GAMpersonal",
        reply_markup=reply_markup
    )

async def shifts_command(update, context):
    """Команда для получения смен (/shifts или /s)"""
    await update.message.reply_text("🔍 Проверяю...")
    report = await get_shifts_report()
    await update.message.reply_text(report)

async def training_command(update, context):
    """Команда для получения обучения (/training или /o)"""
    await update.message.reply_text("🔍 Проверяю...")
    report = await get_training_report()
    await update.message.reply_text(report)

async def help_command(update, context):
    keyboard = [['Вернуться к вакансиям']]
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
    await update.message.reply_text(
        "📞 Отдел кадров GAM Персонал\n\n"
        "Команды:\n"
        "/start - выбор вакансии\n"
        "/marshruty - расписание автобусов\n"
        "/s - смены\n"
        "/o - обучение\n"
        "/help - помощь\n\n"
        "@GAMpersonal",
        reply_markup=reply_markup
    )

async def send_daily_shifts_report(app):
    """Ежедневная рассылка смен в 8:00"""
    print(f"⏰ [{datetime.now().strftime('%H:%M:%S')}] Рассылка смен")
    try:
        report = await get_shifts_report()
        await app.bot.send_message(
            chat_id=YOUR_TELEGRAM_ID,
            text=report
        )
        print(f"✅ Отправлено")
    except Exception as e:
        print(f"❌ Ошибка: {e}")

async def send_daily_training_report(app):
    """Ежедневная рассылка обучения в 8:05"""
    print(f"⏰ [{datetime.now().strftime('%H:%M:%S')}] Рассылка обучения")
    try:
        report = await get_training_report()
        await app.bot.send_message(
            chat_id=YOUR_TELEGRAM_ID,
            text=report
        )
        print(f"✅ Отправлено")
    except Exception as e:
        print(f"❌ Ошибка: {e}")

# ========== ЗАПУСК ==========

def main():
    print("=" * 60)
    print("🤖 БОТ GAM ПЕРСОНАЛ")
    print("=" * 60)
    
    if os.path.exists(VOICE_FILE):
        print(f"✅ Голосовой файл: {VOICE_FILE}")
    else:
        print(f"❌ Нет голосового файла")
    
    if os.path.exists(PDF_FILE):
        print(f"✅ PDF файл: {PDF_FILE}")
    
    print(f"✅ Твой Telegram ID: {YOUR_TELEGRAM_ID}")
    print("=" * 60)
    
    # Создаем приложение с увеличенными таймаутами
    app = (
        Application.builder()
        .token(TOKEN)
        .connect_timeout(60)
        .read_timeout(60)
        .write_timeout(60)
        .build()
    )
    
    # Добавляем обработчики команд
    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("gornichnaya", gornichnaya_command))
    app.add_handler(CommandHandler("sborschik", sborschik_command))
    app.add_handler(CommandHandler("gruzchik", gruzchik_command))
    app.add_handler(CommandHandler("raznorabochiy", raznorabochiy_command))
    app.add_handler(CommandHandler("marshruty", marshruty_command))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("shifts", shifts_command))
    app.add_handler(CommandHandler("s", shifts_command))
    app.add_handler(CommandHandler("training", training_command))
    app.add_handler(CommandHandler("o", training_command))
    
    # Добавляем обработчики кнопок
    app.add_handler(MessageHandler(
        filters.Text(['🧚🏻‍♀️ Горничная', '🚀 Сборщик', '👷🏻 Грузчик', '🦺 Разнорабочий']),
        handle_vacancy
    ))
    app.add_handler(MessageHandler(
        filters.Text(['Вернуться к вакансиям']),
        handle_return_to_vacancies
    ))
    
    # Настраиваем ежедневную рассылку
    try:
        scheduler = AsyncIOScheduler()
        
        scheduler.add_job(
            send_daily_shifts_report,
            trigger=CronTrigger(hour=8, minute=0),
            args=[app],
            id="daily_shifts"
        )
        
        scheduler.add_job(
            send_daily_training_report,
            trigger=CronTrigger(hour=8, minute=5),
            args=[app],
            id="daily_training"
        )
        
        scheduler.start()
        print("⏰ Рассылка смен в 8:00")
        print("⏰ Рассылка обучения в 8:05")
    except Exception as e:
        print(f"⚠️ Не удалось настроить рассылку: {e}")
    
    print("=" * 60)
    print("🚀 БОТ ЗАПУЩЕН!")
    print("=" * 60)
    print("Команды:")
    print("  /s - смены")
    print("  /o - обучение")
    print("=" * 60)
    
    app.run_polling()

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"❌ ОШИБКА ПРИ ЗАПУСКЕ БОТА: {e}")
        print("\nВозможные причины:")
        print("1. Не установлен python-telegram-bot версии 20.x")
        print("2. Неправильный токен в коде")
        print("3. Проблемы с интернетом")
        input("\nPress any key to continue . . .")