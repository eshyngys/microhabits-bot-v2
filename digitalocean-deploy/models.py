from sqlalchemy import create_engine, Column, Integer, String, Boolean, Text, DateTime
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from datetime import datetime
import os
from dotenv import load_dotenv

load_dotenv()

Base = declarative_base()
DATABASE_URL = os.getenv('DATABASE_URL', 'sqlite:///./microhabits.db')

engine = create_engine(DATABASE_URL, echo=False)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

class User(Base):
    __tablename__ = 'users'
    
    id = Column(Integer, primary_key=True, index=True)
    tg_user_id = Column(String, unique=True, index=True)
    name = Column(String)
    phone = Column(String)
    city = Column(String)
    marital_status = Column(String)  # не замужем/замужем/в отношениях/разведена/другое
    has_children = Column(Boolean, default=False)
    consent = Column(Boolean, default=False)
    path = Column(String)  # Душа/Тело/Разум/Отношения
    current_day = Column(Integer, default=1)
    streak_day = Column(Integer, default=0)
    points = Column(Integer, default=0)
    last_activity_at = Column(String)  # ISO8601
    tz = Column(String, default='Asia/Almaty')
    user_status = Column(String, default='onboarding')  # onboarding/test/assigned_path/day_X_active/completed
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class TestAnswer(Base):
    __tablename__ = 'test_answers'
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, index=True)
    question_id = Column(Integer)
    answer_path = Column(String)  # к какому пути мапится ответ
    created_at = Column(String)

class DayLog(Base):
    __tablename__ = 'day_logs'
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, index=True)
    day = Column(Integer)  # 1..14
    task_completed = Column(Boolean, default=False)
    day_bonus_awarded = Column(Integer, default=0)
    points_earned = Column(Integer, default=0)
    reflection_text = Column(Text)
    reflection_choice = Column(String)
    completed_at = Column(String)
    created_at = Column(DateTime, default=datetime.utcnow)

def create_tables():
    Base.metadata.create_all(bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
