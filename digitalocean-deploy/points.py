from datetime import datetime, timedelta
from typing import Optional
import pytz
from models import User, DayLog, SessionLocal

class PointsService:
    def __init__(self):
        self.db = SessionLocal()
    
    def complete_task(self, user: User) -> dict:
        """Завершает задачу дня и начисляет баллы"""
        try:
            # Проверяем, не была ли задача уже выполнена сегодня
            today = self._get_user_today(user)
            existing_log = self.db.query(DayLog).filter(
                DayLog.user_id == user.id,
                DayLog.day == user.current_day,
                DayLog.task_completed == True
            ).first()
            
            if existing_log:
                return {"status": "already_completed", "message": "Задача уже выполнена сегодня"}
            
            # Начисляем 10 баллов за выполнение
            task_points = 10
            
            # Рассчитываем стрик
            if self._completed_yesterday(user):
                user.streak_day = min(user.streak_day + 1, 14)
            else:
                user.streak_day = 1
            
            # Бонус за стрик: 5 * день_стрика (максимум 70)
            streak_bonus = min(5 * user.streak_day, 70)
            
            total_points = task_points + streak_bonus
            user.points += total_points
            
            # Создаем лог дня
            day_log = DayLog(
                user_id=user.id,
                day=user.current_day,
                task_completed=True,
                day_bonus_awarded=streak_bonus,
                points_earned=total_points,
                completed_at=datetime.now(pytz.timezone(user.tz)).isoformat()
            )
            
            self.db.add(day_log)
            user.last_activity_at = datetime.now(pytz.timezone(user.tz)).isoformat()
            
            self.db.commit()
            
            return {
                "status": "success",
                "points_earned": total_points,
                "task_points": task_points,
                "streak_bonus": streak_bonus,
                "streak_day": user.streak_day,
                "total_points": user.points
            }
            
        except Exception as e:
            self.db.rollback()
            return {"status": "error", "message": str(e)}
    
    def skip_day(self, user: User) -> dict:
        """Пропускает день (обнуляет стрик)"""
        try:
            # Создаем лог пропущенного дня
            day_log = DayLog(
                user_id=user.id,
                day=user.current_day,
                task_completed=False,
                day_bonus_awarded=0,
                points_earned=0,
                completed_at=datetime.now(pytz.timezone(user.tz)).isoformat()
            )
            
            self.db.add(day_log)
            
            # Обнуляем стрик
            user.streak_day = 0
            user.last_activity_at = datetime.now(pytz.timezone(user.tz)).isoformat()
            
            self.db.commit()
            
            return {
                "status": "skipped",
                "message": "День пропущен. Стрик обнулен.",
                "streak_day": 0
            }
            
        except Exception as e:
            self.db.rollback()
            return {"status": "error", "message": str(e)}
    
    def add_reflection(self, user: User, reflection_choice: str = None, reflection_text: str = None) -> bool:
        """Добавляет рефлексию к последнему выполненному дню"""
        try:
            day_log = self.db.query(DayLog).filter(
                DayLog.user_id == user.id,
                DayLog.day == user.current_day,
                DayLog.task_completed == True
            ).first()
            
            if day_log:
                day_log.reflection_choice = reflection_choice
                day_log.reflection_text = reflection_text
                self.db.commit()
                return True
            return False
            
        except Exception as e:
            self.db.rollback()
            return False
    
    def can_advance_to_next_day(self, user: User) -> bool:
        """Проверяет, можно ли перейти к следующему дню"""
        if user.current_day >= 14:
            return False
        
        # Проверяем, выполнен ли текущий день
        completed_today = self.db.query(DayLog).filter(
            DayLog.user_id == user.id,
            DayLog.day == user.current_day,
            DayLog.task_completed == True
        ).first()
        
        return completed_today is not None
    
    def advance_day(self, user: User) -> bool:
        """Переводит пользователя на следующий день"""
        try:
            if self.can_advance_to_next_day(user):
                user.current_day += 1
                if user.current_day > 14:
                    user.user_status = "completed"
                self.db.commit()
                return True
            return False
        except Exception as e:
            self.db.rollback()
            return False
    
    def get_user_progress(self, user: User) -> dict:
        """Получает прогресс пользователя"""
        completed_days = self.db.query(DayLog).filter(
            DayLog.user_id == user.id,
            DayLog.task_completed == True
        ).count()
        
        last_3_days = self.db.query(DayLog).filter(
            DayLog.user_id == user.id
        ).order_by(DayLog.day.desc()).limit(3).all()
        
        return {
            "path": user.path,
            "current_day": user.current_day,
            "total_days": 14,
            "completed_days": completed_days,
            "points": user.points,
            "streak_day": user.streak_day,
            "last_3_days": [
                {
                    "day": log.day,
                    "completed": log.task_completed,
                    "points": log.points_earned
                } for log in last_3_days
            ]
        }
    
    def _get_user_today(self, user: User) -> datetime:
        """Получает сегодняшнюю дату в часовом поясе пользователя"""
        tz = pytz.timezone(user.tz)
        return datetime.now(tz).date()
    
    def _completed_yesterday(self, user: User) -> bool:
        """Проверяет, была ли выполнена задача вчера"""
        if user.current_day <= 1:
            return False
        
        yesterday_log = self.db.query(DayLog).filter(
            DayLog.user_id == user.id,
            DayLog.day == user.current_day - 1,
            DayLog.task_completed == True
        ).first()
        
        return yesterday_log is not None
    
    def check_and_reset_missed_days(self):
        """Проверяет пропущенные дни и обнуляет стрики (запускается планировщиком)"""
        try:
            # Получаем всех активных пользователей
            active_users = self.db.query(User).filter(
                User.user_status.like('day_%_active')
            ).all()
            
            for user in active_users:
                today = self._get_user_today(user)
                
                # Проверяем, была ли выполнена задача сегодня
                today_log = self.db.query(DayLog).filter(
                    DayLog.user_id == user.id,
                    DayLog.day == user.current_day,
                    DayLog.task_completed == True
                ).first()
                
                if not today_log:
                    # День пропущен, обнуляем стрик
                    user.streak_day = 0
                    self.db.commit()
                    
        except Exception as e:
            self.db.rollback()
            print(f"Error checking missed days: {e}")
    
    def __del__(self):
        self.db.close()
