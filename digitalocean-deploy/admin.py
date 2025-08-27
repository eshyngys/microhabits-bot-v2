import csv
import os
from datetime import datetime
import pytz
from typing import List, Dict

from models import User, DayLog, TestAnswer, SessionLocal
from content_loader import content_loader

class AdminService:
    def __init__(self):
        self.db = SessionLocal()
    
    def export_users_csv(self, filename: str = None) -> str:
        """Экспортирует данные пользователей в CSV"""
        if not filename:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"users_export_{timestamp}.csv"
        
        users = self.db.query(User).all()
        
        with open(filename, 'w', newline='', encoding='utf-8') as csvfile:
            fieldnames = [
                'user_id', 'tg_user_id', 'name', 'phone', 'city', 
                'marital_status', 'has_children', 'path', 'current_day', 
                'streak_day', 'points', 'last_activity_at', 'consent', 
                'user_status', 'created_at'
            ]
            
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()
            
            for user in users:
                writer.writerow({
                    'user_id': user.id,
                    'tg_user_id': user.tg_user_id,
                    'name': user.name,
                    'phone': user.phone,
                    'city': user.city,
                    'marital_status': user.marital_status,
                    'has_children': user.has_children,
                    'path': user.path,
                    'current_day': user.current_day,
                    'streak_day': user.streak_day,
                    'points': user.points,
                    'last_activity_at': user.last_activity_at,
                    'consent': user.consent,
                    'user_status': user.user_status,
                    'created_at': user.created_at
                })
        
        return filename
    
    def export_progress_csv(self, filename: str = None) -> str:
        """Экспортирует прогресс пользователей в CSV"""
        if not filename:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"progress_export_{timestamp}.csv"
        
        # Получаем всех пользователей с их логами
        users = self.db.query(User).all()
        
        with open(filename, 'w', newline='', encoding='utf-8') as csvfile:
            fieldnames = [
                'user_id', 'name', 'path', 'day', 'task_completed', 
                'points_earned', 'reflection_choice', 'reflection_text', 
                'completed_at'
            ]
            
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()
            
            for user in users:
                day_logs = self.db.query(DayLog).filter(DayLog.user_id == user.id).all()
                
                for log in day_logs:
                    writer.writerow({
                        'user_id': user.id,
                        'name': user.name,
                        'path': user.path,
                        'day': log.day,
                        'task_completed': log.task_completed,
                        'points_earned': log.points_earned,
                        'reflection_choice': log.reflection_choice,
                        'reflection_text': log.reflection_text,
                        'completed_at': log.completed_at
                    })
        
        return filename
    
    def get_user_stats(self) -> Dict:
        """Получает статистику пользователей"""
        total_users = self.db.query(User).count()
        active_users = self.db.query(User).filter(
            User.user_status.like('day_%_active')
        ).count()
        completed_users = self.db.query(User).filter(
            User.user_status == 'completed'
        ).count()
        
        # Статистика по путям
        path_stats = {}
        for path in ["Душа", "Тело", "Разум", "Отношения"]:
            count = self.db.query(User).filter(User.path == path).count()
            path_stats[path] = count
        
        # Статистика по дням
        day_stats = {}
        for day in range(1, 15):
            count = self.db.query(User).filter(User.current_day == day).count()
            day_stats[f"day_{day}"] = count
        
        return {
            "total_users": total_users,
            "active_users": active_users,
            "completed_users": completed_users,
            "path_distribution": path_stats,
            "day_distribution": day_stats
        }
    
    def get_user_details(self, tg_user_id: str) -> Dict:
        """Получает детальную информацию о пользователе"""
        user = self.db.query(User).filter(User.tg_user_id == tg_user_id).first()
        
        if not user:
            return {"error": "User not found"}
        
        # Получаем логи дней
        day_logs = self.db.query(DayLog).filter(DayLog.user_id == user.id).all()
        
        # Получаем ответы теста
        test_answers = self.db.query(TestAnswer).filter(TestAnswer.user_id == user.id).all()
        
        return {
            "user": {
                "id": user.id,
                "tg_user_id": user.tg_user_id,
                "name": user.name,
                "phone": user.phone,
                "city": user.city,
                "marital_status": user.marital_status,
                "has_children": user.has_children,
                "path": user.path,
                "current_day": user.current_day,
                "streak_day": user.streak_day,
                "points": user.points,
                "user_status": user.user_status,
                "created_at": user.created_at
            },
            "day_logs": [
                {
                    "day": log.day,
                    "task_completed": log.task_completed,
                    "points_earned": log.points_earned,
                    "reflection_choice": log.reflection_choice,
                    "reflection_text": log.reflection_text,
                    "completed_at": log.completed_at
                } for log in day_logs
            ],
            "test_answers": [
                {
                    "question_id": answer.question_id,
                    "answer_path": answer.answer_path,
                    "created_at": answer.created_at
                } for answer in test_answers
            ]
        }
    
    def force_advance_user_day(self, tg_user_id: str, new_day: int) -> bool:
        """Принудительно переводит пользователя на указанный день"""
        try:
            user = self.db.query(User).filter(User.tg_user_id == tg_user_id).first()
            if user and 1 <= new_day <= 14:
                user.current_day = new_day
                if new_day > 14:
                    user.user_status = "completed"
                else:
                    user.user_status = f"day_{new_day}_active"
                self.db.commit()
                return True
            return False
        except Exception as e:
            self.db.rollback()
            return False
    
    def reset_user_streak(self, tg_user_id: str, new_streak: int = 0) -> bool:
        """Сбрасывает стрик пользователя"""
        try:
            user = self.db.query(User).filter(User.tg_user_id == tg_user_id).first()
            if user:
                user.streak_day = new_streak
                self.db.commit()
                return True
            return False
        except Exception as e:
            self.db.rollback()
            return False
    
    def add_points_to_user(self, tg_user_id: str, points: int) -> bool:
        """Добавляет баллы пользователю"""
        try:
            user = self.db.query(User).filter(User.tg_user_id == tg_user_id).first()
            if user:
                user.points += points
                self.db.commit()
                return True
            return False
        except Exception as e:
            self.db.rollback()
            return False
    
    def reload_content(self) -> bool:
        """Перезагружает контент (очищает кеш)"""
        try:
            content_loader._test_data = None
            content_loader._path_data = {}
            return True
        except Exception as e:
            return False
    
    def __del__(self):
        self.db.close()

# Глобальный экземпляр
admin_service = AdminService()
