"""数据库引擎与会话管理。

生产环境连接 MySQL（见 config.database_url）；
测试环境通过覆盖 get_db 依赖注入 SQLite 内存库（见 tests/conftest.py），
因此本文件不需要感知测试。
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import settings

# pool_pre_ping=True：每次取连接前先 ping 一下，自动丢弃 MySQL 8 小时断开的死连接
# pool_recycle=3600：连接最多复用 1 小时后强制重建，双保险防 stale connection
engine = create_engine(settings.database_url, pool_pre_ping=True, pool_recycle=3600)

# 会话工厂：autoflush=False 表示查询前不自动 flush，行为更可控
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    """所有 ORM 模型的声明基类（SQLAlchemy 2.0 风格）。"""


def get_db():
    """FastAPI 依赖：为每个请求提供一个独立会话，请求结束自动关闭。

    路由中用法：
        db: Session = Depends(get_db)
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
