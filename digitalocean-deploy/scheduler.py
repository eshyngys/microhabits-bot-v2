import asyncio
import logging
from datetime import datetime, time
import pytz
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from models import User, SessionLocal
from content_loader import content_loader
from services.points import PointsService

logger = logging.getLogger(__name__)

class MicroHabitsScheduler:
    def __init__(self, bot=None):
        self.scheduler = AsyncIOScheduler(timezone=pytz.timezone('Asia/Almaty'))
        self.points_service = PointsService()
        self.bot = bot
    
    def set_bot(self, bot):
        """Set bot instance after initialization to avoid circular imports"""
        self.bot = bot
    
    def start(self):
        """Запускает планировщик"""
        # Утренние сообщения (08:00)
        self.scheduler.add_job(
            self.send_morning_tasks,
            CronTrigger(hour=8, minute=0),
            id='morning_tasks'
        )
        
        # Напоминания (19:00)
        self.scheduler.add_job(
            self.send_reminders,
            CronTrigger(hour=19, minute=0),
            id='reminders'
        )
        
        # Вечерняя мотивация (21:00)
        self.scheduler.add_job(
            self.send_evening_motivation,
            CronTrigger(hour=21, minute=0),
            id='evening_motivation'
        )
        
        # Проверка пропущенных дней (23:59)
        self.scheduler.add_job(
            self.check_missed_days,
            CronTrigger(hour=23, minute=59),
            id='check_missed_days'
        )
        
        # Переход на следующий день (00:00)
        self.scheduler.add_job(
            self.advance_days,
            CronTrigger(hour=0, minute=0),
            id='advance_days'
        )
        
        self.scheduler.start()
        logger.info("Scheduler started")
    
    def stop(self):
        """Останавливает планировщик"""
        self.scheduler.shutdown()
        logger.info("Scheduler stopped")
    
    async def send_morning_tasks(self):
        """Отправляет утренние задания активным пользователям"""
        try:
            db = SessionLocal()
            active_users = db.query(User).filter(
                User.user_status.like('day_%_active'),
                User.current_day <= 14
            ).all()
            
            for user in active_users:
                try:
                    day_content = content_loader.get_day_content(user.path, user.current_day)
                    if day_content:
                        task = day_content['task']
                        morning_text = f"""🌅 Доброе утро!

📅 День {user.current_day}/14 — {task['title']}

{task['instructions']}

⭐ Ваши баллы: {user.points}
🔥 Стрик: {user.streak_day} дней

Готовы к новому дню практики?"""
                        
                        await self.bot.send_message(
                            chat_id=user.tg_user_id,
                            text=morning_text
                        )
                        
                except Exception as e:
                    logger.error(f"Error sending morning task to user {user.tg_user_id}: {e}")
            
            db.close()
            logger.info(f"Morning tasks sent to {len(active_users)} users")
            
        except Exception as e:
            logger.error(f"Error in send_morning_tasks: {e}")
    
    async def send_reminders(self):
        """Отправляет напоминания пользователям, не выполнившим задание"""
        try:
            db = SessionLocal()
            
            # Получаем пользователей, которые не выполнили задание сегодня
            from models import DayLog
            
            active_users = db.query(User).filter(
                User.user_status.like('day_%_active'),
                User.current_day <= 14
            ).all()
            
            for user in active_users:
                try:
                    # Проверяем, выполнена ли задача сегодня
                    today_log = db.query(DayLog).filter(
                        DayLog.user_id == user.id,
                        DayLog.day == user.current_day,
                        DayLog.task_completed == True
                    ).first()
                    
                    if not today_log:
                        reminder_text = f"""🔔 Мягкое напоминание

Сегодняшнее задание еще ждет вас!

📅 День {user.current_day}/14
⏰ Осталось несколько часов до завершения дня

Помните: даже 5 минут практики лучше, чем ничего. 💪"""
                        
                        await self.bot.send_message(
                            chat_id=user.tg_user_id,
                            text=reminder_text
                        )
                        
                except Exception as e:
                    logger.error(f"Error sending reminder to user {user.tg_user_id}: {e}")
            
            db.close()
            logger.info("Reminders sent")
            
        except Exception as e:
            logger.error(f"Error in send_reminders: {e}")
    
    async def send_evening_motivation(self):
        """Отправляет вечерние мотивационные сообщения"""
        try:
            db = SessionLocal()
            active_users = db.query(User).filter(
                User.user_status.like('day_%_active'),
                User.current_day <= 14
            ).all()
            
            for user in active_users:
                try:
                    day_content = content_loader.get_day_content(user.path, user.current_day)
                    if day_content:
                        evening_text = f"""🌙 {day_content['evening_motivation']}

Спокойной ночи! Завтра нас ждет новый день практики. 💫"""
                        
                        await self.bot.send_message(
                            chat_id=user.tg_user_id,
                            text=evening_text
                        )
                        
                except Exception as e:
                    logger.error(f"Error sending evening motivation to user {user.tg_user_id}: {e}")
            
            db.close()
            logger.info(f"Evening motivation sent to {len(active_users)} users")
            
        except Exception as e:
            logger.error(f"Error in send_evening_motivation: {e}")
    
    async def check_missed_days(self):
        """Проверяет пропущенные дни и обнуляет стрики"""
        try:
            self.points_service.check_and_reset_missed_days()
            logger.info("Missed days checked")
        except Exception as e:
            logger.error(f"Error in check_missed_days: {e}")
    
    async def advance_days(self):
        """Переводит пользователей на следующий день"""
        try:
            db = SessionLocal()
            active_users = db.query(User).filter(
                User.user_status.like('day_%_active')
            ).all()
            
            for user in active_users:
                try:
                    if self.points_service.can_advance_to_next_day(user):
                        if self.points_service.advance_day(user):
                            if user.current_day > 14:
                                # Программа завершена
                                completion_text = """🎉 ПОЗДРАВЛЯЕМ!

Вы успешно завершили 14-дневную программу микропривычек!

✨ Ваши достижения:
• Сформировали устойчивые привычки
• Развили самодисциплину
• Получили ценные знания и навыки

Продолжайте практиковать то, что резонирует с вашей душой. Эти навыки останутся с вами навсегда!

Спасибо за это путешествие! 🙏"""
                                
                                await bot.send_message(
                                    chat_id=user.tg_user_id,
                                    text=completion_text
                                )
                            else:
                                # Переход на следующий день
                                new_day_text = f"""🌅 Новый день начался!

Добро пожаловать в день {user.current_day}/14!

Сегодня вас ждет новая практика. Готовы продолжить путешествие?"""
                                
                                await bot.send_message(
                                    chat_id=user.tg_user_id,
                                    text=new_day_text
                                )
                                
                except Exception as e:
                    logger.error(f"Error advancing day for user {user.tg_user_id}: {e}")
            
            db.close()
            logger.info("Days advanced")
            
        except Exception as e:
            logger.error(f"Error in advance_days: {e}")

# Глобальный экземпляр планировщика
scheduler = MicroHabitsScheduler()
