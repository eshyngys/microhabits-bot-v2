import json
import os
from typing import Dict, List, Optional

class ContentLoader:
    def __init__(self, content_dir: str = "content"):
        self.content_dir = content_dir
        self._test_data = None
        self._path_data = {}
    
    def load_test_questions(self) -> Dict:
        """Загружает вопросы теста из test.json"""
        if self._test_data is None:
            test_file = os.path.join(self.content_dir, "test.json")
            try:
                with open(test_file, 'r', encoding='utf-8') as f:
                    self._test_data = json.load(f)
            except FileNotFoundError:
                raise FileNotFoundError(f"Test file not found: {test_file}")
        return self._test_data
    
    def load_path_content(self, path: str) -> Dict:
        """Загружает контент для определенного пути (Душа/Тело/Разум/Отношения)"""
        if path not in self._path_data:
            path_file = os.path.join(self.content_dir, "paths", f"{path}.json")
            try:
                with open(path_file, 'r', encoding='utf-8') as f:
                    self._path_data[path] = json.load(f)
            except FileNotFoundError:
                raise FileNotFoundError(f"Path content file not found: {path_file}")
        return self._path_data[path]
    
    def get_day_content(self, path: str, day: int) -> Optional[Dict]:
        """Получает контент для определенного дня пути"""
        path_content = self.load_path_content(path)
        for day_data in path_content.get('days', []):
            if day_data.get('day') == day:
                return day_data
        return None
    
    def get_test_question(self, question_id: int) -> Optional[Dict]:
        """Получает вопрос теста по ID"""
        test_data = self.load_test_questions()
        for question in test_data.get('questions', []):
            if question.get('id') == question_id:
                return question
        return None
    
    def calculate_path_from_answers(self, answers: List[str]) -> str:
        """Определяет путь на основе ответов теста"""
        path_counts = {"Душа": 0, "Тело": 0, "Разум": 0, "Отношения": 0}
        
        for answer_path in answers:
            if answer_path in path_counts:
                path_counts[answer_path] += 1
        
        # Находим максимум
        max_count = max(path_counts.values())
        max_paths = [path for path, count in path_counts.items() if count == max_count]
        
        # Тайбрейк: приоритет Душа > Тело > Разум > Отношения
        priority_order = ["Душа", "Тело", "Разум", "Отношения"]
        for path in priority_order:
            if path in max_paths:
                return path
        
        return "Душа"  # fallback

# Глобальный экземпляр
content_loader = ContentLoader()
