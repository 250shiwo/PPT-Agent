"""pytest 全局 fixture。

核心思路：测试不碰真实 MySQL，用 SQLite 内存库替代。
- db_engine：建好表结构的内存库引擎
- db_session：直接操作数据库的会话（service 层单测用）
- client：TestClient，把 FastAPI 的 get_db 依赖替换为测试库，
  这样接口测试的数据全部落在内存库，测试之间互不干扰。
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.main import app

# 异步测试统一走 asyncio 后端（test_llm.py 等异步用例需要）
pytest_plugins = ("anyio",)


@pytest.fixture(scope="session")
def anyio_backend():
    return "asyncio"


@pytest.fixture
def db_engine():
    """SQLite 内存库引擎。

    关键点 poolclass=StaticPool：
    默认的线程本地连接池会让"每个线程各拿一条连接"，
    而内存库的每条连接是互相独立的空库——TestClient 的请求跑在
    另一个线程上，会拿到没建过表的新库，报 "no such table"。
    StaticPool 强制所有线程共享同一条连接，即同一个内存库。
    """
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},  # 允许跨线程使用连接
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)  # 按模型建全部表
    yield engine
    engine.dispose()


@pytest.fixture
def db_session(db_engine):
    """给 service 层单测用的会话（绕过 FastAPI 直接操作 ORM）。"""
    Testing = sessionmaker(bind=db_engine, autoflush=False)
    s = Testing()
    try:
        yield s
    finally:
        s.close()


@pytest.fixture
def client(db_engine):
    """API 测试客户端：覆盖 get_db 依赖，让接口读写测试内存库。"""
    Testing = sessionmaker(bind=db_engine, autoflush=False)

    def _override():
        db = Testing()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override
    with TestClient(app) as c:
        yield c
    # 用 pop 而非 clear：只清掉自己加的覆盖，不影响其他测试可能叠加的覆盖
    app.dependency_overrides.pop(get_db, None)
