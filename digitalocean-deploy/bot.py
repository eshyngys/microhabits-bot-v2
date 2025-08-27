import asyncio
import os
import logging
from datetime import datetime
from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiohttp import web
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from dotenv import load_dotenv

from scheduler import MicroHabitsScheduler

load_dotenv()

# Настройка логирования
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Инициализация бота
BOT_TOKEN = os.getenv('BOT_TOKEN')
WEBHOOK_URL = os.getenv('WEBHOOK_URL')
WEBHOOK_SECRET = os.getenv('WEBHOOK_SECRET', 'microhabits_secret')

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())

# Инициализация сервисов
points_service = PointsService()
scheduler = MicroHabitsScheduler()
scheduler.set_bot(bot)

# Состояния FSM
class OnboardingStates(StatesGroup):
    waiting_consent = State()
    waiting_name = State()
    waiting_phone = State()
    waiting_city = State()
    waiting_marital_status = State()
    waiting_children = State()
    confirming_data = State()

class TestStates(StatesGroup):
    taking_test = State()

class DailyStates(StatesGroup):
    task_active = State()
    reflection_active = State()

# Клавиатуры
def get_consent_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Согласен", callback_data="consent_yes")],
        [InlineKeyboardButton(text="❌ Не согласен", callback_data="consent_no")]
    ])

def get_marital_status_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Не замужем", callback_data="marital_single")],
        [InlineKeyboardButton(text="Замужем", callback_data="marital_married")],
        [InlineKeyboardButton(text="В отношениях", callback_data="marital_relationship")],
        [InlineKeyboardButton(text="Разведена", callback_data="marital_divorced")],
        [InlineKeyboardButton(text="Другое", callback_data="marital_other")]
    ])

def get_children_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Есть дети", callback_data="children_yes")],
        [InlineKeyboardButton(text="❌ Нет детей", callback_data="children_no")]
    ])

def get_confirmation_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✏️ Изменить", callback_data="edit_data")],
        [InlineKeyboardButton(text="➡️ Продолжить к тесту", callback_data="start_test")]
    ])

def get_test_keyboard(question_data):
    keyboard = []
    for i, option in enumerate(question_data['options']):
        keyboard.append([InlineKeyboardButton(
            text=option['label'], 
            callback_data=f"test_{question_data['id']}_{i}"
        )])
    return InlineKeyboardMarkup(inline_keyboard=keyboard)

def get_task_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Выполнено", callback_data="task_completed")],
        [InlineKeyboardButton(text="⏭️ Пропустить сегодня", callback_data="task_skip")],
        [InlineKeyboardButton(text="❓ Помощь", callback_data="task_help")]
    ])

def get_reflection_keyboard(options):
    keyboard = []
    for option in options:
        keyboard.append([InlineKeyboardButton(
            text=option, 
            callback_data=f"reflection_{option}"
        )])
    keyboard.append([InlineKeyboardButton(text="✍️ Написать свой ответ", callback_data="reflection_custom")])
    return InlineKeyboardMarkup(inline_keyboard=keyboard)

def get_skip_confirmation_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Да, пропустить", callback_data="skip_confirmed")],
        [InlineKeyboardButton(text="❌ Нет, вернуться", callback_data="skip_cancelled")]
    ])

# Утилиты для работы с БД
def get_or_create_user(tg_user_id: str) -> User:
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.tg_user_id == tg_user_id).first()
        if not user:
            user = User(tg_user_id=tg_user_id)
            db.add(user)
            db.commit()
            db.refresh(user)
        return user
    finally:
        db.close()

def update_user(user_id: int, **kwargs):
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id).first()
        for key, value in kwargs.items():
            setattr(user, key, value)
        db.commit()
        return user
    finally:
        db.close()

# Команды
@dp.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext):
    user = get_or_create_user(str(message.from_user.id))
    
    if user.user_status == "onboarding":
        welcome_text = """🌸 Добро пожаловать в бот микропривычек!

Я помогу вам выстроить мягкую 14-дневную практику по одному из путей развития:
• 🧘‍♀️ Душа - внутренняя гармония
• 💪 Тело - физическое здоровье  
• 🧠 Разум - ментальная ясность
• 💕 Отношения - качественное общение

Каждый день всего 5 минут: задание → рефлексия → полезный факт → мини-материал → вечерняя мотивация.

За выполнение вы получаете баллы и растущий стрик!

Для начала мне нужно ваше согласие на обработку персональных данных."""
        
        await message.answer(welcome_text, reply_markup=get_consent_keyboard())
        await state.set_state(OnboardingStates.waiting_consent)
    
    elif user.user_status == "test":
        await start_test(message, user)
    
    elif user.user_status.startswith("day_"):
        await show_daily_status(message, user)
    
    elif user.user_status == "completed":
        await message.answer("🎉 Поздравляем! Вы успешно завершили 14-дневную программу!")

@dp.message(Command("profile"))
async def cmd_profile(message: Message):
    user = get_or_create_user(str(message.from_user.id))
    
    if user.name:
        profile_text = f"""👤 Ваш профиль:

📝 Имя: {user.name}
📞 Телефон: {user.phone}
🏙️ Город: {user.city}
💍 Семейное положение: {user.marital_status}
👶 Дети: {'Есть' if user.has_children else 'Нет'}
🛤️ Путь: {user.path or 'Не определен'}"""
        
        await message.answer(profile_text)
    else:
        await message.answer("❌ Профиль не заполнен. Используйте /start для начала.")

@dp.message(Command("progress"))
async def cmd_progress(message: Message):
    user = get_or_create_user(str(message.from_user.id))
    points_service = PointsService()
    
    if user.path:
        progress = points_service.get_user_progress(user)
        
        progress_text = f"""📊 Ваш прогресс:

🛤️ Путь: {progress['path']}
📅 День: {progress['current_day']}/{progress['total_days']}
✅ Выполнено дней: {progress['completed_days']}
⭐ Баллы: {progress['points']}
🔥 Стрик: {progress['streak_day']} дней

📈 Последние дни:"""
        
        for day_info in progress['last_3_days']:
            status = "✅" if day_info['completed'] else "❌"
            progress_text += f"\nДень {day_info['day']}: {status} (+{day_info['points']} баллов)"
        
        await message.answer(progress_text)
    else:
        await message.answer("❌ Сначала пройдите тест для определения пути. Используйте /start")

@dp.message(Command("help"))
async def cmd_help(message: Message):
    help_text = """❓ Помощь:

🔹 /start - начать или показать текущий статус
🔹 /profile - показать профиль
🔹 /progress - показать прогресс
🔹 /help - эта справка
🔹 /restart - начать заново (с подтверждением)

📞 Поддержка: @support_username"""
    
    await message.answer(help_text)

@dp.message(Command("admin"))
async def cmd_admin(message: Message):
    # Простая проверка админа (в продакшене должна быть более надежная)
    admin_ids = os.getenv('ADMIN_IDS', '').split(',')
    if str(message.from_user.id) not in admin_ids:
        await message.answer("❌ У вас нет прав администратора.")
        return
    
    stats = admin_service.get_user_stats()
    
    admin_text = f"""👑 Панель администратора

📊 Статистика:
• Всего пользователей: {stats['total_users']}
• Активных: {stats['active_users']}
• Завершили программу: {stats['completed_users']}

📈 По путям:
• Душа: {stats['path_distribution'].get('Душа', 0)}
• Тело: {stats['path_distribution'].get('Тело', 0)}
• Разум: {stats['path_distribution'].get('Разум', 0)}
• Отношения: {stats['path_distribution'].get('Отношения', 0)}

Команды:
/export_users - экспорт пользователей
/export_progress - экспорт прогресса
/user_info <telegram_id> - информация о пользователе
/reload_content - перезагрузить контент"""
    
    await message.answer(admin_text)

@dp.message(Command("export_users"))
async def cmd_export_users(message: Message):
    admin_ids = os.getenv('ADMIN_IDS', '').split(',')
    if str(message.from_user.id) not in admin_ids:
        await message.answer("❌ У вас нет прав администратора.")
        return
    
    try:
        filename = admin_service.export_users_csv()
        await message.answer(f"✅ Экспорт пользователей создан: {filename}")
        
        # Отправляем файл
        with open(filename, 'rb') as file:
            await message.answer_document(file, caption="📊 Экспорт пользователей")
        
        # Удаляем временный файл
        os.remove(filename)
        
    except Exception as e:
        await message.answer(f"❌ Ошибка экспорта: {e}")

@dp.message(Command("export_progress"))
async def cmd_export_progress(message: Message):
    admin_ids = os.getenv('ADMIN_IDS', '').split(',')
    if str(message.from_user.id) not in admin_ids:
        await message.answer("❌ У вас нет прав администратора.")
        return
    
    try:
        filename = admin_service.export_progress_csv()
        await message.answer(f"✅ Экспорт прогресса создан: {filename}")
        
        # Отправляем файл
        with open(filename, 'rb') as file:
            await message.answer_document(file, caption="📈 Экспорт прогресса")
        
        # Удаляем временный файл
        os.remove(filename)
        
    except Exception as e:
        await message.answer(f"❌ Ошибка экспорта: {e}")

@dp.message(Command("reload_content"))
async def cmd_reload_content(message: Message):
    admin_ids = os.getenv('ADMIN_IDS', '').split(',')
    if str(message.from_user.id) not in admin_ids:
        await message.answer("❌ У вас нет прав администратора.")
        return
    
    if admin_service.reload_content():
        await message.answer("✅ Контент перезагружен.")
    else:
        await message.answer("❌ Ошибка перезагрузки контента.")

@dp.message(Command("restart"))
async def cmd_restart(message: Message):
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Да, начать заново", callback_data="restart_confirmed")],
        [InlineKeyboardButton(text="❌ Нет, отмена", callback_data="restart_cancelled")]
    ])
    
    await message.answer(
        "⚠️ Вы уверены, что хотите начать заново? Весь прогресс будет потерян!",
        reply_markup=keyboard
    )

# Обработчики callback-ов
@dp.callback_query(F.data == "consent_yes")
async def process_consent_yes(callback: CallbackQuery, state: FSMContext):
    user = get_or_create_user(str(callback.from_user.id))
    update_user(user.id, consent=True)
    
    await callback.message.edit_text("✅ Спасибо за согласие!\n\nТеперь расскажите, как вас зовут?")
    await state.set_state(OnboardingStates.waiting_name)
    await callback.answer()

@dp.callback_query(F.data.startswith("test_"))
async def process_test_answer(callback: CallbackQuery, state: FSMContext):
    user = get_or_create_user(str(callback.from_user.id))
    
    # Парсим callback data: test_questionId_optionIndex
    parts = callback.data.split("_")
    question_id = int(parts[1])
    option_index = int(parts[2])
    
    # Получаем данные вопроса и ответа
    test_data = content_loader.load_test_questions()
    question = next(q for q in test_data['questions'] if q['id'] == question_id)
    selected_option = question['options'][option_index]
    
    # Сохраняем ответ
    db = SessionLocal()
    try:
        test_answer = TestAnswer(
            user_id=user.id,
            question_id=question_id,
            answer_path=selected_option['path'],
            created_at=datetime.now(pytz.timezone(user.tz)).isoformat()
        )
        db.add(test_answer)
        db.commit()
    finally:
        db.close()
    
    # Проверяем, есть ли следующий вопрос
    next_question_id = question_id + 1
    if next_question_id <= 7:
        next_question = next((q for q in test_data['questions'] if q['id'] == next_question_id), None)
        if next_question:
            question_text = f"""🧭 Тест для определения вашего пути

Вопрос {next_question_id} из 7:

{next_question['text']}"""
            
            keyboard = get_test_keyboard(next_question)
            await callback.message.edit_text(question_text, reply_markup=keyboard)
    else:
        # Тест завершен, определяем путь
        await finish_test(callback.message, user)
    
    await callback.answer()

async def finish_test(message: Message, user: User):
    # Получаем все ответы пользователя
    db = SessionLocal()
    try:
        answers = db.query(TestAnswer).filter(TestAnswer.user_id == user.id).all()
        answer_paths = [answer.answer_path for answer in answers]
    finally:
        db.close()
    
    # Определяем путь
    determined_path = content_loader.calculate_path_from_answers(answer_paths)
    
    # Обновляем пользователя
    update_user(user.id, path=determined_path, user_status=f"day_1_active")
    
    # Показываем результат
    path_descriptions = {
        "Душа": "🧘‍♀️ **Путь Души** — внутренняя гармония и эмоциональный баланс\n\nВы будете изучать техники медитации, работы с эмоциями, самосострадания и внутреннего покоя.",
        "Тело": "💪 **Путь Тела** — физическое здоровье и энергия\n\nВы будете развивать здоровые привычки движения, питания, дыхания и заботы о физическом благополучии.",
        "Разум": "🧠 **Путь Разума** — ментальная ясность и продуктивность\n\nВы будете изучать техники концентрации, управления вниманием, критического мышления и интеллектуального развития.",
        "Отношения": "💕 **Путь Отношений** — качественное общение и связи\n\nВы будете развивать навыки эмпатии, коммуникации, построения здоровых границ и глубоких связей."
    }
    
    result_text = f"""✨ Ваш путь определен!

{path_descriptions[determined_path]}

Готовы начать 14-дневное путешествие трансформации?"""
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🚀 Начать 14 дней", callback_data="start_journey")]
    ])
    
    await message.edit_text(result_text, reply_markup=keyboard, parse_mode="Markdown")

@dp.callback_query(F.data == "start_journey")
async def start_journey(callback: CallbackQuery):
    user = get_or_create_user(str(callback.from_user.id))
    
    await callback.message.edit_text("🎉 Отлично! Ваше путешествие начинается!")
    await show_daily_status(callback.message, user)
    await callback.answer()

@dp.callback_query(F.data == "consent_no")
async def process_consent_no(callback: CallbackQuery, state: FSMContext):
    await callback.message.edit_text("❌ К сожалению, без согласия на обработку данных я не могу продолжить работу.")
    await state.clear()
    await callback.answer()

# Обработчики состояний онбординга
@dp.message(OnboardingStates.waiting_name)
async def process_name(message: Message, state: FSMContext):
    user = get_or_create_user(str(message.from_user.id))
    update_user(user.id, name=message.text.strip())
    
    await message.answer("📞 Отлично! Теперь укажите ваш номер телефона в международном формате (например: +7 777 123 45 67):")
    await state.set_state(OnboardingStates.waiting_phone)

@dp.message(OnboardingStates.waiting_phone)
async def process_phone(message: Message, state: FSMContext):
    user = get_or_create_user(str(message.from_user.id))
    update_user(user.id, phone=message.text.strip())
    
    await message.answer("🏙️ Укажите ваш город:")
    await state.set_state(OnboardingStates.waiting_city)

@dp.message(OnboardingStates.waiting_city)
async def process_city(message: Message, state: FSMContext):
    user = get_or_create_user(str(message.from_user.id))
    update_user(user.id, city=message.text.strip())
    
    await message.answer("💍 Укажите ваше семейное положение:", reply_markup=get_marital_status_keyboard())
    await state.set_state(OnboardingStates.waiting_marital_status)

@dp.callback_query(OnboardingStates.waiting_marital_status, F.data.startswith("marital_"))
async def process_marital_status(callback: CallbackQuery, state: FSMContext):
    user = get_or_create_user(str(callback.from_user.id))
    
    status_map = {
        "marital_single": "не замужем",
        "marital_married": "замужем", 
        "marital_relationship": "в отношениях",
        "marital_divorced": "разведена",
        "marital_other": "другое"
    }
    
    status = status_map.get(callback.data)
    update_user(user.id, marital_status=status)
    
    await callback.message.edit_text("👶 Есть ли у вас дети?", reply_markup=get_children_keyboard())
    await state.set_state(OnboardingStates.waiting_children)
    await callback.answer()

@dp.callback_query(OnboardingStates.waiting_children, F.data.startswith("children_"))
async def process_children(callback: CallbackQuery, state: FSMContext):
    user = get_or_create_user(str(callback.from_user.id))
    
    has_children = callback.data == "children_yes"
    update_user(user.id, has_children=has_children)
    
    # Показываем данные для подтверждения
    user = get_or_create_user(str(callback.from_user.id))  # Обновляем данные
    
    confirmation_text = f"""📋 Проверьте ваши данные:

📝 Имя: {user.name}
📞 Телефон: {user.phone}
🏙️ Город: {user.city}
💍 Семейное положение: {user.marital_status}
👶 Дети: {'Есть' if user.has_children else 'Нет'}

Все верно?"""
    
    await callback.message.edit_text(confirmation_text, reply_markup=get_confirmation_keyboard())
    await state.set_state(OnboardingStates.confirming_data)
    await callback.answer()

@dp.callback_query(OnboardingStates.confirming_data, F.data == "start_test")
async def start_test_from_onboarding(callback: CallbackQuery, state: FSMContext):
    user = get_or_create_user(str(callback.from_user.id))
    update_user(user.id, user_status="test")
    
    await start_test(callback.message, user, edit=True)
    await state.clear()
    await callback.answer()

async def start_test(message: Message, user: User, edit: bool = False):
    test_data = content_loader.load_test_questions()
    first_question = test_data['questions'][0]
    
    question_text = f"""🧭 Тест для определения вашего пути

Вопрос 1 из 7:

{first_question['text']}"""
    
    keyboard = get_test_keyboard(first_question)
    
    if edit:
        await message.edit_text(question_text, reply_markup=keyboard)
    else:
        await message.answer(question_text, reply_markup=keyboard)

@dp.callback_query(F.data.startswith("task_"))
async def process_task_action(callback: CallbackQuery):
    user = get_or_create_user(str(callback.from_user.id))
    points_service = PointsService()
    
    if callback.data == "task_completed":
        result = points_service.complete_task(user)
        
        if result["status"] == "success":
            await callback.message.edit_text(
                f"🎉 Отлично! Задача выполнена!\n\n"
                f"⭐ Получено баллов: {result['points_earned']}\n"
                f"🔥 Стрик: {result['streak_day']} дней\n"
                f"💎 Всего баллов: {result['total_points']}\n\n"
                f"Теперь время для рефлексии..."
            )
            
            # Показываем рефлексию
            await show_reflection(callback.message, user)
        
        elif result["status"] == "already_completed":
            await callback.answer("✅ Задача уже выполнена сегодня!", show_alert=True)
        
        else:
            await callback.answer("❌ Произошла ошибка. Попробуйте позже.", show_alert=True)
    
    elif callback.data == "task_skip":
        await callback.message.edit_text(
            "⚠️ Вы уверены, что хотите пропустить сегодняшнее задание?\n\n"
            "При пропуске стрик обнулится.",
            reply_markup=get_skip_confirmation_keyboard()
        )
    
    elif callback.data == "task_help":
        help_text = """❓ Помощь с заданием:

• Выполните задание в удобное время
• Уделите этому 5 минут внимания
• Не стремитесь к идеальности
• Главное - регулярность

Если задание кажется сложным, адаптируйте его под себя. Важен сам факт действия, а не идеальное выполнение."""
        
        await callback.answer(help_text, show_alert=True)

@dp.callback_query(F.data.startswith("reflection_"))
async def process_reflection(callback: CallbackQuery, state: FSMContext):
    user = get_or_create_user(str(callback.from_user.id))
    points_service = PointsService()
    
    if callback.data == "reflection_custom":
        await callback.message.edit_text("✍️ Напишите свои мысли о сегодняшней практике:")
        await state.set_state(DailyStates.reflection_active)
    else:
        # Быстрый ответ
        reflection_choice = callback.data.replace("reflection_", "")
        points_service.add_reflection(user, reflection_choice=reflection_choice)
        
        await callback.message.edit_text(f"✅ Спасибо за рефлексию: '{reflection_choice}'")
        
        # Показываем факт и материал
        await show_fact_and_reading(callback.message, user)
    
    await callback.answer()

@dp.message(DailyStates.reflection_active)
async def process_custom_reflection(message: Message, state: FSMContext):
    user = get_or_create_user(str(message.from_user.id))
    points_service = PointsService()
    
    points_service.add_reflection(user, reflection_text=message.text)
    
    await message.answer("✅ Спасибо за развернутую рефлексию!")
    await show_fact_and_reading(message, user)
    await state.clear()

async def show_fact_and_reading(message: Message, user: User):
    day_content = content_loader.get_day_content(user.path, user.current_day)
    
    if day_content:
        # Показываем научную основу
        if 'scientific_basis' in day_content:
            scientific_text = f"🧬 **Научная основа:**\n\n{day_content['scientific_basis']}"
            await message.answer(scientific_text, parse_mode="Markdown")
        
        # Показываем факт
        fact_text = f"💡 **Полезный факт:**\n\n{day_content['fact']}"
        await message.answer(fact_text, parse_mode="Markdown")
        
        # Показываем материал для чтения
        reading_text = f"📖 **Мини-материал:**\n\n{day_content['reading']}"
        await message.answer(reading_text, parse_mode="Markdown")
        
        # Информация о вечерней мотивации
        await message.answer(
            "🌙 Вечером вас ждет мотивационное сообщение!\n\n"
            "До встречи завтра для нового дня практики! 🌅"
        )

@dp.callback_query(F.data == "skip_confirmed")
async def process_skip_confirmed(callback: CallbackQuery):
    user = get_or_create_user(str(callback.from_user.id))
    points_service = PointsService()
    
    result = points_service.skip_day(user)
    
    if result["status"] == "skipped":
        await callback.message.edit_text(
            "😔 День пропущен.\n\n"
            "🔥 Стрик обнулен, но не расстраивайтесь!\n"
            "Завтра новый день и новая возможность начать заново.\n\n"
            "Увидимся завтра! 🌅"
        )
    else:
        await callback.answer("❌ Произошла ошибка. Попробуйте позже.", show_alert=True)
    
    await callback.answer()

@dp.callback_query(F.data == "skip_cancelled")
async def process_skip_cancelled(callback: CallbackQuery):
    user = get_or_create_user(str(callback.from_user.id))
    await show_daily_status(callback.message, user)
    await callback.answer()

@dp.callback_query(F.data == "restart_confirmed")
async def process_restart_confirmed(callback: CallbackQuery, state: FSMContext):
    user = get_or_create_user(str(callback.from_user.id))
    
    # Очищаем все данные пользователя
    db = SessionLocal()
    try:
        # Удаляем ответы теста и логи дней
        db.query(TestAnswer).filter(TestAnswer.user_id == user.id).delete()
        db.query(DayLog).filter(DayLog.user_id == user.id).delete()
        
        # Сбрасываем пользователя
        user.user_status = "onboarding"
        user.path = None
        user.current_day = 1
        user.streak_day = 0
        user.points = 0
        user.name = None
        user.phone = None
        user.city = None
        user.marital_status = None
        user.has_children = False
        user.consent = False
        
        db.commit()
    finally:
        db.close()
    
    await callback.message.edit_text("🔄 Данные сброшены. Начинаем заново!")
    await cmd_start(callback.message, state)
    await callback.answer()

@dp.callback_query(F.data == "restart_cancelled")
async def process_restart_cancelled(callback: CallbackQuery):
    await callback.message.edit_text("✅ Отмена. Продолжаем путешествие!")
    await callback.answer()

async def show_reflection(message: Message, user: User):
    day_content = content_loader.get_day_content(user.path, user.current_day)
    reflection = day_content['reflection']
    
    reflection_text = f"🤔 Рефлексия дня:\n\n{reflection['question']}"
    
    # Создаем клавиатуру с быстрыми вариантами ответов
    keyboard = get_reflection_keyboard(reflection['quickOptions'])
    
    # Добавляем информацию о возможности свободного ответа
    if reflection.get('freeTextAllowed', False):
        reflection_text += "\n\n💬 Вы можете выбрать вариант выше или написать свой ответ."
    
    await message.answer(reflection_text, reply_markup=keyboard)

async def show_daily_status(message: Message, user: User):
    day_content = content_loader.get_day_content(user.path, user.current_day)
    
    if day_content:
        task = day_content['task']
        daily_text = f"""🌅 День {user.current_day}/14 — {task['title']}

{task['instructions']}

⭐ Баллы: {user.points}
🔥 Стрик: {user.streak_day} дней"""
        
        await message.answer(daily_text, reply_markup=get_task_keyboard())
    else:
        await message.answer("❌ Контент для этого дня не найден.")

# Webhook setup
async def on_startup():
    try:
        create_tables()
        logger.info("Database tables created")
        
        # Start scheduler first (faster)
        scheduler.start()
        logger.info("Scheduler started")
        
        # Set webhook with timeout
        webhook_url = f"{WEBHOOK_URL}/webhook/{WEBHOOK_SECRET}"
        await asyncio.wait_for(bot.set_webhook(webhook_url), timeout=10.0)
        logger.info(f"Webhook set to {webhook_url}")
        
    except asyncio.TimeoutError:
        logger.warning("Webhook setup timed out, but server will continue running")
    except Exception as e:
        logger.error(f"Startup error: {e}, but server will continue running")

async def on_shutdown():
    await bot.delete_webhook()
    scheduler.stop()
    await bot.session.close()
    logger.info("Bot shutdown complete")

def create_app():
    app = web.Application()
    
    webhook_requests_handler = SimpleRequestHandler(
        dispatcher=dp,
        bot=bot,
        secret_token=WEBHOOK_SECRET
    )
    
    webhook_requests_handler.register(app, path=f"/webhook/{WEBHOOK_SECRET}")
    
    # Health check endpoint
    async def health_check(request):
        return web.Response(text="OK")
    
    app.router.add_get("/healthz", health_check)
    
    setup_application(app, dp, bot=bot)
    
    return app

if __name__ == "__main__":
    try:
        app = create_app()
        port = int(os.getenv("PORT", 8080))
        logger.info(f"Starting server on port {port}")
        
        # Запуск приложения
        web.run_app(
            app,
            host="0.0.0.0",
            port=port,
            access_log=logger
        )
    except Exception as e:
        logger.error(f"Failed to start server: {e}")
        raise
