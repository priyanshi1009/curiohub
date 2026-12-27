from sqlalchemy import create_engine, Column, Integer, String, Text
from sqlalchemy.orm import declarative_base, sessionmaker
from datetime import datetime

DATABASE_URL = "sqlite:///./curiohub.db"

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100))
    email = Column(String(150), unique=True, index=True)
    password = Column(String(200))
    phone = Column(String(30), default="")
    gender = Column(String(30), default="")
    avatar_url = Column(Text, default="")

class Article(Base):
    __tablename__ = "articles"
    id = Column(Integer, primary_key=True, index=True)
    category = Column(String(50), index=True)
    subTag = Column(String(100))
    tagClass = Column(String(50))
    title = Column(String(300))
    desc = Column(Text)
    img = Column(String(500))
    readTime = Column(String(30))
    fullBody = Column(Text)
    newsletter_url = Column(String(300), nullable=True)

class ActivityLog(Base):
    __tablename__ = "activity_logs"
    id = Column(Integer, primary_key=True, index=True)
    event_type = Column(String(50))
    detail = Column(String(300))
    user_email = Column(String(150), default="Guest")
    timestamp = Column(String(50), default=lambda: datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

def init_db():
    Base.metadata.create_all(bind=engine)