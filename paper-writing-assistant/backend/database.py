"""
数据库配置和模型定义
"""
from sqlalchemy import create_engine, Column, Integer, String, Text, DateTime, ForeignKey, Float, Date
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, relationship
from datetime import datetime, date
from passlib.context import CryptContext

# 数据库配置
SQLALCHEMY_DATABASE_URL = "sqlite:///./paper_assistant.db"
engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# 密码加密上下文
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


class User(Base):
    """用户模型"""
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, index=True, nullable=False)
    email = Column(String(100), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    created_at = Column(DateTime, default=datetime.now)

    # 关联收藏
    favorites = relationship("FavoritePaper", back_populates="user", cascade="all, delete-orphan")

    def verify_password(self, password: str) -> bool:
        """验证密码"""
        # 注意：bcrypt限制密码长度为72字节
        # 应在注册时验证密码长度，这里直接使用原密码
        return pwd_context.verify(password, self.hashed_password)

    @staticmethod
    def hash_password(password: str) -> str:
        """加密密码"""
        # 注意：bcrypt限制密码长度为72字节
        # 应在注册时验证密码长度，这里直接使用原密码
        return pwd_context.hash(password)


class FavoritePaper(Base):
    """收藏论文模型"""
    __tablename__ = "favorite_papers"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)

    # 论文信息
    arxiv_id = Column(String(50), nullable=False)
    title = Column(Text, nullable=False)
    authors = Column(Text)  # JSON string
    abstract = Column(Text)
    categories = Column(String(255))
    published = Column(String(50))
    updated = Column(String(50))
    pdf_url = Column(String(255))
    entry_id = Column(String(255))

    # 评分信息（JSON string）
    scores = Column(Text)
    final_score = Column(Float)

    # AI分析（缓存）
    analysis = Column(Text)  # 存储AI生成的详细分析

    # 收藏时间
    favorited_at = Column(DateTime, default=datetime.now)

    # 关联用户
    user = relationship("User", back_populates="favorites")


class DailyPaperCache(Base):
    """每日论文缓存模型"""
    __tablename__ = "daily_paper_cache"

    id = Column(Integer, primary_key=True, index=True)

    # 论文信息
    arxiv_id = Column(String(50), nullable=False, index=True)
    title = Column(Text, nullable=False)
    authors = Column(Text)  # JSON string
    abstract = Column(Text)
    categories = Column(String(255))
    published = Column(String(50))
    updated = Column(String(50))
    pdf_url = Column(String(255))
    entry_id = Column(String(255))

    # 评分信息（JSON string）
    scores = Column(Text)
    final_score = Column(Float, index=True)  # 添加索引以便快速排序

    # 详细分析（Markdown文本）
    analysis = Column(Text)
    analysis_generated_at = Column(DateTime)

    # 缓存日期
    cache_date = Column(Date, nullable=False, index=True, default=date.today)

    # 创建时间
    created_at = Column(DateTime, default=datetime.now)


def get_db():
    """获取数据库会话"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    """初始化数据库"""
    Base.metadata.create_all(bind=engine)
