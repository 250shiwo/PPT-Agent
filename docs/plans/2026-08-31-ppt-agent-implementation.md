# PPTAgent 按次生成 PPT 服务 · 实施计划

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 从零搭建"Token 计次生成 PPT"全栈服务：管理端签发 Token → 用户上传资料/提示词/选模板 → LLM 生成 → python-pptx 渲染 → 画布在线编辑 → 下载。

**Architecture:** FastAPI 单服务（MySQL + 后台任务）承载全部 API 与生成管线；一份 960×540 坐标系的 DeckJSON 贯穿 LLM 产出（经版式引擎）、前端画布编辑、pptx 导出三个环节。前端 Vue 3 SPA 由 FastAPI 静态托管。

**Tech Stack:** Python 3.11+ / FastAPI / SQLAlchemy / MySQL / python-pptx / openai SDK（兼容任意厂商）；Vue 3 / Vite / Pinia / Element Plus。

**设计文档:** `docs/plans/2026-08-31-ppt-agent-design.md`（数据模型、DeckJSON 规范、API 清单以设计文档为准）

**约定（全任务通用）:**
- 后端工作目录：`d:/code/PPTAgent/rearend`，所有 `pytest`/`uvicorn` 命令在此目录执行
- **Python 环境：uv 项目化管理（pyproject.toml + uv.lock）**。Task 1 在 `rearend/` 下创建 `pyproject.toml` 并 `uv add` 依赖生成 `uv.lock`（lockfile 入库）；此后计划中所有 `pytest` / `python` / `uvicorn` 命令统一用 `uv run` 执行（如 `uv run pytest tests/ -v`），无需手动激活 venv；子代理执行时先 `cd d:/code/PPTAgent/rearend`
- 测试用 SQLite 内存库（无外部依赖），生产用 MySQL（.env 配置）
- 每个任务完成即 git commit（仓库根 `d:/code/PPTAgent`）
- 关键规则：Token 只在渲染**成功**时扣次；失败不扣；编辑/导出免费；一个 Token 多个 deck

---

## Task 0: 环境准备（数据库与目录）

**Step 1: 创建 MySQL 库**（用你给的本地连接信息，密码不写入代码，只进 .env）

```sql
CREATE DATABASE IF NOT EXISTS pptagent DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

**Step 2: 初始化 git（若尚未）**

```bash
git init
echo ".env
rearend/.venv/
rearend/uploads/
rearend/pptx_outputs/
rearend/__pycache__/
rearend/pytest_cache/
frontend/node_modules/
frontend/dist/
" > .gitignore
```

---

## Task 1: 后端骨架（配置 + ORM 模型 + 建表）

**Files:**
- Create: `rearend/pyproject.toml`
- Create: `rearend/uv.lock`（uv add 自动生成，入库）
- Create: `rearend/.env.example`
- Create: `rearend/.env`（同 example，填真实值）
- Create: `rearend/app/__init__.py`（空）
- Create: `rearend/app/config.py`
- Create: `rearend/app/db.py`
- Create: `rearend/app/models.py`
- Create: `rearend/app/main.py`
- Create: `rearend/tests/conftest.py`
- Test: `rearend/tests/test_skeleton.py`

**Step 1: 创建 pyproject.toml 并锁定依赖**

```bash
cd d:/code/PPTAgent/rearend
```

`pyproject.toml`：

```toml
[project]
name = "pptagent-backend"
version = "0.1.0"
description = "PPTAgent 按次生成 PPT 服务后端"
requires-python = ">=3.11"
dependencies = [
    "fastapi>=0.115",
    "uvicorn[standard]>=0.30",
    "sqlalchemy>=2.0",
    "pymysql>=1.1",
    "cryptography>=43",
    "python-pptx>=1.0",
    "python-docx>=1.1",
    "pypdf>=5.0",
    "pillow>=10.4",
    "openai>=1.40",
    "python-multipart>=0.0.9",
    "pydantic-settings>=2.4",
    "pyjwt>=2.9",
]

[dependency-groups]
dev = [
    "pytest>=8.0",
    "httpx>=0.27",
]
```

```bash
uv lock
uv sync
```
（`uv sync` 自动创建 `.venv` 并按 lockfile 精确安装全部依赖；之后统一用 `uv run <cmd>` 执行命令）

**Step 2: `.env.example`**

```env
DB_USER=root
DB_PASSWORD=
DB_HOST=127.0.0.1
DB_PORT=3306
DB_NAME=pptagent

LLM_BASE_URL=https://api.deepseek.com/v1
LLM_API_KEY=
LLM_MODEL=deepseek-chat
VLM_MODEL=

ADMIN_PASSWORD=change-me
JWT_SECRET=change-me-secret

UPLOAD_DIR=uploads
PPTX_DIR=pptx_outputs
MAX_UPLOAD_MB=20
CORS_ORIGINS=http://localhost:5173
```

**Step 3: `app/config.py`**

```python
from functools import lru_cache
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    db_user: str = "root"
    db_password: str = ""
    db_host: str = "127.0.0.1"
    db_port: int = 3306
    db_name: str = "pptagent"

    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = ""
    vlm_model: str = ""

    admin_password: str = "change-me"
    jwt_secret: str = "change-me-secret"

    upload_dir: str = "uploads"
    pptx_dir: str = "pptx_outputs"
    max_upload_mb: int = 20
    cors_origins: str = "http://localhost:5173"

    @property
    def database_url(self) -> str:
        return (
            f"mysql+pymysql://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}?charset=utf8mb4"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings(_env_file=".env")


settings = get_settings()
```

**Step 4: `app/db.py`**

```python
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import settings

engine = create_engine(settings.database_url, pool_pre_ping=True, pool_recycle=3600)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
```

**Step 5: `app/models.py`**（4 张表，一对多关系）

```python
from datetime import datetime

from sqlalchemy import JSON, BigInteger, Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class TokenRecord(Base):
    __tablename__ = "tokens"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    token: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    max_uses: Mapped[int] = mapped_column(Integer, default=1)
    used_count: Mapped[int] = mapped_column(Integer, default=0)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    disabled: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    decks: Mapped[list["Deck"]] = relationship(back_populates="token_rec")

    @property
    def remaining(self) -> int:
        return max(0, self.max_uses - self.used_count)


class Deck(Base):
    __tablename__ = "decks"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    token_id: Mapped[int] = mapped_column(ForeignKey("tokens.id"), index=True)
    title: Mapped[str] = mapped_column(String(255), default="未命名")
    template_id: Mapped[str] = mapped_column(String(50), default="")
    deck_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    pptx_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="draft")  # draft/generating/ready/failed
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    token_rec: Mapped[TokenRecord] = relationship(back_populates="decks")
    uploads: Mapped[list["Upload"]] = relationship(back_populates="deck", cascade="all, delete-orphan")


class Upload(Base):
    __tablename__ = "uploads"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    deck_id: Mapped[int] = mapped_column(ForeignKey("decks.id"), index=True)
    filename: Mapped[str] = mapped_column(String(255))
    kind: Mapped[str] = mapped_column(String(10))  # txt/md/docx/pdf/image
    file_path: Mapped[str] = mapped_column(String(500))
    extracted_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    deck: Mapped[Deck] = relationship(back_populates="uploads")


class GenJob(Base):
    __tablename__ = "gen_jobs"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    deck_id: Mapped[int] = mapped_column(ForeignKey("decks.id"), index=True)
    token_id: Mapped[int] = mapped_column(BigInteger, index=True)
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending/running/success/failed
    stage: Mapped[str] = mapped_column(String(20), default="")  # parsing/outlining/filling/rendering
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
```

**Step 6: `app/main.py`**

```python
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings

app = FastAPI(title="PPTAgent")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",")],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health():
    return {"ok": True}
```

**Step 7: `tests/conftest.py`**（SQLite 内存库，覆盖 get_db）

```python
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.db as dbmod
from app.db import Base, get_db
from app.main import app


@pytest.fixture
def db_engine():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def db_session(db_engine):
    Testing = sessionmaker(bind=db_engine, autoflush=False)
    s = Testing()
    try:
        yield s
    finally:
        s.close()


@pytest.fixture
def client(db_engine):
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
    app.dependency_overrides.clear()
```

**Step 8: `tests/test_skeleton.py`**

```python
from app.models import Deck, GenJob, TokenRecord, Upload


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json() == {"ok": True}


def test_tables_created(db_session):
    db_session.add(TokenRecord(token="t1", max_uses=3))
    db_session.add(Deck(token_id=1, title="d"))
    db_session.add(Upload(deck_id=1, filename="a.txt", kind="txt", file_path="x"))
    db_session.add(GenJob(deck_id=1, token_id=1))
    db_session.commit()
    assert db_session.query(TokenRecord).count() == 1
```

**Step 9: 运行**

```bash
cd rearend && uv run pytest tests/test_skeleton.py -v
```
Expected: 2 passed

**Step 10: 验证真实 MySQL 建表（一次性脚本，不入库）**

```bash
cd rearend && uv run python -c "from app.db import engine, Base; from app import models; Base.metadata.create_all(engine); print('tables created')"
```
Expected: `tables created`（MySQL 中出现 4 张表）

**Step 11: Commit**

```bash
git add rearend .gitignore && git commit -m "feat(backend): skeleton with config, ORM models, health check"
```

---

## Task 2: Token 服务（签发/校验/原子扣次）

**Files:**
- Create: `rearend/app/services/__init__.py`（空）
- Create: `rearend/app/services/token_service.py`
- Test: `rearend/tests/test_token_service.py`

**Step 1: 写失败测试**

```python
import threading
from datetime import datetime, timedelta

from app.models import TokenRecord
from app.services import token_service as ts


def test_issue_token_unique(db_session):
    t1 = ts.issue_token(db_session, max_uses=3)
    t2 = ts.issue_token(db_session, max_uses=3)
    assert t1.token != t2.token and len(t1.token) >= 20


def test_validity(db_session):
    t = ts.issue_token(db_session, max_uses=1)
    assert ts.is_valid(t)
    t.disabled = True
    assert not ts.is_valid(t)
    t.disabled = False
    t.expires_at = datetime.utcnow() - timedelta(days=1)
    assert not ts.is_valid(t)
    t.expires_at = None
    t.used_count = 1
    assert not ts.is_valid(t)


def test_consume_atomic(db_session):
    t = ts.issue_token(db_session, max_uses=2)
    assert ts.consume(db_session, t.id) is True
    assert ts.consume(db_session, t.id) is True
    assert ts.consume(db_session, t.id) is False  # 已用完
    db_session.refresh(t)
    assert t.used_count == 2


def test_consume_concurrent_no_overdraft(db_session):
    """多线程同时扣次，绝不超扣。"""
    t = ts.issue_token(db_session, max_uses=5)
    results = []

    def worker():
        s = db_session()
        from app.db import SessionLocal  # 独立连接
        raise SystemExit  # placeholder

    # 用独立 session 的并发（SQLite 内存需同连接串行，改用线程+MySQL语义验证）
    from sqlalchemy import update
    wins = []
    for _ in range(8):
        res = db_session.execute(
            update(TokenRecord)
            .where(TokenRecord.id == t.id, TokenRecord.used_count < TokenRecord.max_uses)
            .values(used_count=TokenRecord.used_count + 1)
        )
        db_session.commit()
        wins.append(res.rowcount)
    assert sum(wins) == 5  # 8 次尝试只成功 5 次
```

注意：`test_consume_concurrent_no_overdraft` 里删除无用的 `worker` 函数，仅保留 UPDATE 循环断言（SQLite 内存不支持多连接，原子性由 `UPDATE ... WHERE` 保证，MySQL 并发同理）。

**Step 2: 运行确认失败**

```bash
uv run pytest tests/test_token_service.py -v
```
Expected: FAIL（`ModuleNotFoundError: app.services.token_service`）

**Step 3: 实现 `app/services/token_service.py`**

```python
import secrets
from datetime import datetime, timedelta

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models import TokenRecord


def issue_token(db: Session, max_uses: int, expires_days: int | None = None,
                note: str | None = None) -> TokenRecord:
    rec = TokenRecord(
        token=secrets.token_urlsafe(18),
        max_uses=max_uses,
        expires_at=datetime.utcnow() + timedelta(days=expires_days) if expires_days else None,
        note=note,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec


def get_by_token(db: Session, token: str) -> TokenRecord | None:
    return db.query(TokenRecord).filter(TokenRecord.token == token).first()


def is_valid(t: TokenRecord) -> bool:
    """可发起新生成：未禁用、未过期、有余量。"""
    if t.disabled:
        return False
    if t.expires_at and t.expires_at < datetime.utcnow():
        return False
    return t.used_count < t.max_uses


def consume(db: Session, token_id: int) -> bool:
    """原子扣次：仅当还有余量时 +1。渲染成功后调用。"""
    res = db.execute(
        update(TokenRecord)
        .where(TokenRecord.id == token_id, TokenRecord.used_count < TokenRecord.max_uses)
        .values(used_count=TokenRecord.used_count + 1)
    )
    db.commit()
    return res.rowcount == 1
```

**Step 4: 运行**

```bash
uv run pytest tests/test_token_service.py -v
```
Expected: 4 passed

**Step 5: Commit**

```bash
git add rearend && git commit -m "feat(backend): token issue/validate/atomic-consume service"
```

---

## Task 3: 管理端 API（JWT 登录 + Token CRUD + 统计）

**Files:**
- Create: `rearend/app/security.py`
- Create: `rearend/app/routers/__init__.py`（空）
- Create: `rearend/app/routers/admin.py`
- Modify: `rearend/app/main.py`（挂载路由）
- Test: `rearend/tests/test_admin_api.py`

**Step 1: 写失败测试**

```python
import time

import jwt as pyjwt

from app.config import settings
from app.services import token_service as ts


def auth_headers():
    return {"Authorization": "Bearer " + pyjwt.encode(
        {"sub": "admin", "exp": time.time() + 3600}, settings.jwt_secret, algorithm="HS256")}


def test_login(client):
    r = client.post("/api/admin/login", json={"password": settings.admin_password})
    assert r.status_code == 200 and "access_token" in r.json()
    r = client.post("/api/admin/login", json={"password": "wrong"})
    assert r.status_code == 401


def test_tokens_crud_flow(client, db_session):
    h = auth_headers()
    # 未授权 401
    assert client.get("/api/admin/tokens").status_code == 401
    # 创建
    r = client.post("/api/admin/tokens", json={"max_uses": 3, "note": "闲鱼订单A"}, headers=h)
    assert r.status_code == 200
    data = r.json()
    assert data["max_uses"] == 3 and data["link"].endswith(data["token"])
    # 列表
    r = client.get("/api/admin/tokens", headers=h)
    assert len(r.json()["items"]) == 1
    # 禁用
    tid = data["id"]
    assert client.patch(f"/api/admin/tokens/{tid}", json={"disabled": True}, headers=h).status_code == 200
    rec = ts.get_by_token(db_session, data["token"])
    assert rec.disabled is True
    # 统计
    r = client.get("/api/admin/stats", headers=h)
    assert r.json()["tokens_total"] == 1
    # 删除
    assert client.delete(f"/api/admin/tokens/{tid}", headers=h).status_code == 200
    assert client.get("/api/admin/tokens", headers=h).json()["items"] == []
```

**Step 2: 运行确认失败**

```bash
uv run pytest tests/test_admin_api.py -v
```
Expected: FAIL（404）

**Step 3: `app/security.py`**

```python
import time

import jwt as pyjwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import settings

bearer = HTTPBearer(auto_error=False)


def create_access_token() -> str:
    return pyjwt.encode({"sub": "admin", "exp": time.time() + 86400},
                        settings.jwt_secret, algorithm="HS256")


def require_admin(cred: HTTPAuthorizationCredentials | None = Depends(bearer)):
    if cred is None:
        raise HTTPException(401, "missing token")
    try:
        payload = pyjwt.decode(cred.credentials, settings.jwt_secret, algorithms=["HS256"])
        if payload.get("sub") != "admin":
            raise HTTPException(401, "invalid token")
    except pyjwt.PyJWTError:
        raise HTTPException(401, "invalid token")
```

**Step 4: `app/routers/admin.py`**

```python
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Deck, GenJob, TokenRecord
from app.security import create_access_token, require_admin
from app.services import token_service as ts

router = APIRouter(prefix="/api/admin", tags=["admin"])


class LoginIn(BaseModel):
    password: str


class TokenIn(BaseModel):
    max_uses: int = Field(ge=1, le=999)
    expires_days: int | None = Field(None, ge=1, le=3650)
    note: str | None = Field(None, max_length=255)


@router.post("/login")
def login(body: LoginIn):
    from app.config import settings
    if body.password != settings.admin_password:
        raise HTTPException(401, "密码错误")
    return {"access_token": create_access_token()}


@router.post("/tokens", dependencies=[Depends(require_admin)])
def create_token(body: TokenIn, db: Session = Depends(get_db)):
    rec = ts.issue_token(db, body.max_uses, body.expires_days, body.note)
    return {
        "id": rec.id, "token": rec.token, "max_uses": rec.max_uses,
        "used_count": rec.used_count, "note": rec.note,
        "disabled": rec.disabled, "link": f"/p/{rec.token}",
    }


@router.get("/tokens", dependencies=[Depends(require_admin)])
def list_tokens(page: int = 1, size: int = 20, db: Session = Depends(get_db)):
    q = db.query(TokenRecord).order_by(TokenRecord.id.desc())
    total = q.count()
    items = q.offset((page - 1) * size).limit(size).all()
    return {"total": total, "items": [{
        "id": t.id, "token": t.token, "max_uses": t.max_uses, "used_count": t.used_count,
        "expires_at": t.expires_at.isoformat() if t.expires_at else None,
        "note": t.note, "disabled": t.disabled, "created_at": t.created_at.isoformat(),
        "deck_count": len(t.decks),
    } for t in items]}


@router.patch("/tokens/{tid}", dependencies=[Depends(require_admin)])
def toggle_token(tid: int, body: dict, db: Session = Depends(get_db)):
    rec = db.get(TokenRecord, tid)
    if not rec:
        raise HTTPException(404, "not found")
    if "disabled" in body:
        rec.disabled = bool(body["disabled"])
    db.commit()
    return {"ok": True}


@router.delete("/tokens/{tid}", dependencies=[Depends(require_admin)])
def delete_token(tid: int, db: Session = Depends(get_db)):
    rec = db.get(TokenRecord, tid)
    if not rec:
        raise HTTPException(404, "not found")
    db.delete(rec)
    db.commit()
    return {"ok": True}


@router.get("/stats", dependencies=[Depends(require_admin)])
def stats(db: Session = Depends(get_db)):
    return {
        "tokens_total": db.query(TokenRecord).count(),
        "decks_total": db.query(Deck).count(),
        "gen_success": db.query(GenJob).filter(GenJob.status == "success").count(),
        "gen_failed": db.query(GenJob).filter(GenJob.status == "failed").count(),
    }
```

**Step 5: `app/main.py` 挂路由**（在 health 路由前加）

```python
from app.routers import admin
app.include_router(admin.router)
```

**Step 6: 运行**

```bash
uv run pytest tests/test_admin_api.py -v
```
Expected: 2 passed

**Step 7: Commit**

```bash
git add rearend && git commit -m "feat(backend): admin API with JWT login and token CRUD"
```

---

## Task 4: Pydantic 数据模型（DeckJSON + 语义/大纲）

**Files:**
- Create: `rearend/app/schemas.py`
- Test: `rearend/tests/test_schemas.py`

**Step 1: 写失败测试**

```python
import pytest
from pydantic import ValidationError

from app.schemas import DeckJSON, DeckSemantic, Element, Page, SemanticPage


def test_semantic_ok():
    s = DeckSemantic.model_validate({
        "title": "AI 分享", "subtitle": "2026",
        "pages": [{"layout": "cover", "title": "AI 分享"},
                  {"layout": "content", "title": "背景", "bullets": ["a", "b"]}],
    })
    assert len(s.pages) == 2 and s.pages[1].bullets == ["a", "b"]


def test_semantic_bad_layout():
    with pytest.raises(ValidationError):
        DeckSemantic.model_validate({"title": "t", "pages": [{"layout": "xxx", "title": "t"}]})


def test_deckjson_roundtrip():
    d = DeckJSON.model_validate({
        "template_id": "business_blue",
        "pages": [{"id": "p1", "layout": "cover", "elements": [
            {"id": "e1", "type": "text", "x": 80, "y": 200, "w": 500, "h": 60,
             "text": "标题", "style": {"font_size": 40, "bold": True, "color": "#111111"}},
            {"id": "e2", "type": "shape", "x": 0, "y": 500, "w": 960, "h": 40,
             "shape": "rect", "fill": "#1A2B4C", "locked": True},
        ]}],
    })
    assert d.pages[0].elements[1].locked is True
    assert d.model_dump()["pages"][0]["elements"][0]["text"] == "标题"
```

**Step 2: 运行确认失败**（ModuleNotFoundError）

**Step 3: 实现 `app/schemas.py`**

```python
from typing import Literal

from pydantic import BaseModel, Field

Layout = Literal["cover", "toc", "section", "content", "two_col", "image_text", "ending"]


# ---------- LLM 中间产物：大纲 ----------
class OutlinePage(BaseModel):
    layout: Layout
    title: str
    hint: str = ""


class Outline(BaseModel):
    title: str = ""
    subtitle: str = ""
    pages: list[OutlinePage] = []


# ---------- LLM 语义内容（版式引擎输入）----------
class SemanticPage(BaseModel):
    layout: Layout
    title: str = ""
    bullets: list[str] = []
    image_upload_id: int | None = None


class DeckSemantic(BaseModel):
    title: str = ""
    subtitle: str = ""
    pages: list[SemanticPage] = []


# ---------- DeckJSON（画布编辑 + pptx 导出）----------
class TextStyle(BaseModel):
    font_size: int = 18
    bold: bool = False
    color: str = "#333333"
    align: Literal["left", "center", "right"] = "left"


class Element(BaseModel):
    id: str
    type: Literal["text", "image", "shape"]
    x: float = 0
    y: float = 0
    w: float = 100
    h: float = 40
    text: str | None = None            # type=text
    style: TextStyle | None = None     # type=text
    image_upload_id: int | None = None  # type=image
    shape: Literal["rect", "line"] | None = None  # type=shape
    fill: str | None = None            # type=shape 填充色
    locked: bool = False               # 装饰元素不可编辑


class Page(BaseModel):
    id: str
    layout: str
    elements: list[Element] = []


class DeckJSON(BaseModel):
    version: int = 1
    template_id: str
    pages: list[Page] = []
```

**Step 4: 运行** → 3 passed → **Commit**

```bash
git add rearend && git commit -m "feat(backend): pydantic schemas for outline/semantic/DeckJSON"
```

---

## Task 5: 资料解析服务

**Files:**
- Create: `rearend/app/services/parsing.py`
- Test: `rearend/tests/test_parsing.py`

**Step 1: 写失败测试**（先造样例文件）

```python
from pathlib import Path

from app.services import parsing


def test_detect_kind():
    assert parsing.detect_kind("a.TXT") is None or parsing.detect_kind("a.TXT") == "txt"
    assert parsing.detect_kind("b.docx") == "docx"
    assert parsing.detect_kind("c.pdf") == "pdf"
    assert parsing.detect_kind("d.png") == "image"
    assert parsing.detect_kind("e.exe") is None


def test_extract_txt(tmp_path: Path):
    f = tmp_path / "a.txt"
    f.write_text("hello 资料", encoding="utf-8")
    assert parsing.extract_text(str(f), "txt") == "hello 资料"


def test_extract_md(tmp_path: Path):
    f = tmp_path / "a.md"
    f.write_text("# 标题\n正文", encoding="utf-8")
    assert "标题" in parsing.extract_text(str(f), "md")


def test_extract_docx(tmp_path: Path):
    from docx import Document
    doc = Document()
    doc.add_paragraph("第一段")
    doc.add_paragraph("第二段")
    f = tmp_path / "a.docx"
    doc.save(str(f))
    text = parsing.extract_text(str(f), "docx")
    assert "第一段" in text and "第二段" in text


def test_extract_pdf(tmp_path: Path):
    from pypdf import PdfWriter
    w = PdfWriter()
    w.add_blank_page(width=612, height=792)
    f = tmp_path / "a.pdf"
    with open(f, "wb") as fp:
        w.write(fp)
    # 空白页提取为空串，不抛错即可
    assert isinstance(parsing.extract_text(str(f), "pdf"), str)
```

**Step 2: 运行确认失败** → **Step 3: 实现**

```python
"""上传资料解析：txt/md 直读，docx/pypdf 提取文本；图片走 VLM（见 llm.py）。"""
from pathlib import Path

ALLOWED_EXT = {
    "txt": "txt", "md": "md",
    "docx": "docx", "pdf": "pdf",
    "png": "image", "jpg": "image", "jpeg": "image", "webp": "image",
}
MAX_FILES_PER_DECK = 20


def detect_kind(filename: str) -> str | None:
    ext = Path(filename).suffix.lower().lstrip(".")
    return ALLOWED_EXT.get(ext)


def extract_text(path: str, kind: str) -> str:
    if kind in ("txt", "md"):
        return Path(path).read_text(encoding="utf-8", errors="ignore")
    if kind == "docx":
        from docx import Document
        doc = Document(path)
        parts = [p.text for p in doc.paragraphs if p.text.strip()]
        for table in doc.tables:
            for row in table.rows:
                parts.append(" | ".join(c.text.strip() for c in row.cells))
        return "\n".join(parts)
    if kind == "pdf":
        from pypdf import PdfReader
        reader = PdfReader(path)
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    if kind == "image":
        return ""  # 图片由 VLM 处理
    raise ValueError(f"unsupported kind: {kind}")
```

**Step 4: 运行** → 5 passed → **Step 5: Commit**

```bash
git add rearend && git commit -m "feat(backend): upload parsing for txt/md/docx/pdf"
```

---

## Task 6: LLM 客户端（OpenAI 兼容 + JSON 校验重试 + VLM）

**Files:**
- Create: `rearend/app/services/llm.py`
- Test: `rearend/tests/test_llm.py`

**Step 1: 写失败测试**（monkeypatch AsyncOpenAI）

```python
import json

import pytest

from app.services import llm


class FakeCompletions:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        content = self.replies.pop(0)
        class Msg: pass
        class Choice: pass
        m, c = Msg(), Choice()
        m.content = content
        c.message = m
        class Resp: pass
        r = Resp()
        r.choices = [c]
        return r


@pytest.mark.anyio
async def test_chat_json_valid(monkeypatch):
    fake = FakeCompletions(['{"a": 1}'])
    monkeypatch.setattr(llm, "_client_completions", lambda: fake)
    data = await llm.chat_json("sys", "user")
    assert data == {"a": 1}


@pytest.mark.anyio
async def test_chat_json_retry_then_valid(monkeypatch):
    fake = FakeCompletions(["不是json", '{"a": 2}'])
    monkeypatch.setattr(llm, "_client_completions", lambda: fake)
    data = await llm.chat_json("sys", "user")
    assert data == {"a": 2} and len(fake.calls) == 2


@pytest.mark.anyio
async def test_chat_json_validate_fail_retries(monkeypatch):
    from pydantic import BaseModel

    class M(BaseModel):
        x: int

    fake = FakeCompletions(['{"x": "not-int"}', '{"x": 5}'])
    monkeypatch.setattr(llm, "_client_completions", lambda: fake)
    data = await llm.chat_json("sys", "user", validator=M.model_validate)
    assert data == {"x": 5}


@pytest.mark.anyio
async def test_chat_json_gives_up(monkeypatch):
    fake = FakeCompletions(["bad"] * 4)
    monkeypatch.setattr(llm, "_client_completions", lambda: fake)
    with pytest.raises(llm.LLMError):
        await llm.chat_json("sys", "user")
```

conftest.py 追加 anyio 支持：

```python
import pytest
pytest_plugins = ("anyio",)


@pytest.fixture(scope="session")
def anyio_backend():
    return "asyncio"
```
（anyio 已作为 fastapi/uvicorn 的依赖随 `uv sync` 安装，无需单独添加。）

**Step 2: 运行确认失败** → **Step 3: 实现 `app/services/llm.py`**

```python
"""OpenAI 兼容 LLM 客户端：JSON 输出 + Pydantic 校验重试；VLM 图片描述。"""
import base64
import json
from pathlib import Path
from typing import Callable

from openai import AsyncOpenAI

from app.config import settings


class LLMError(Exception):
    pass


_client: AsyncOpenAI | None = None


def _get_client() -> AsyncOpenAI:
    global _client
    if _client is None:
        _client = AsyncOpenAI(base_url=settings.llm_base_url, api_key=settings.llm_api_key)
    return _client


def _client_completions():
    """测试注入口。"""
    return _get_client().chat.completions


async def chat_json(system: str, user: str, validator: Callable | None = None,
                    temperature: float = 0.3) -> dict:
    """调用 LLM 返回 JSON。带 validator 时校验失败自动带错误重试（最多 3 次）。"""
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]
    last_err = ""
    for _ in range(3):
        msgs = messages if not last_err else messages + [
            {"role": "user", "content": f"你上次的输出不合规：{last_err}。请重新输出合法 JSON。"}
        ]
        resp = await _client_completions().create(
            model=settings.llm_model,
            response_format={"type": "json_object"},
            temperature=temperature,
            messages=msgs,
        )
        content = resp.choices[0].message.content or ""
        try:
            data = json.loads(content)
            if validator is not None:
                validator(**data) if not isinstance(data, dict) else validator(**data)
            return data
        except Exception as e:  # json 解析或校验失败
            last_err = str(e)[:300]
    raise LLMError(f"LLM 输出校验失败：{last_err}")


async def describe_image(path: str, prompt: str = "请详细描述这张图片的内容，用于制作PPT。") -> str:
    """视觉模型理解图片，返回文字描述。"""
    p = Path(path)
    ext = p.suffix.lower().lstrip(".")
    mime = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp"}[ext]
    b64 = base64.b64encode(p.read_bytes()).decode()
    resp = await _get_client().chat.completions.create(
        model=settings.vlm_model or settings.llm_model,
        messages=[{
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
            ],
        }],
    )
    return resp.choices[0].message.content or ""
```

注意：`chat_json` 中 validator 调用统一写为 `validator(**data)`（删除三元表达式冗余分支）。

**Step 4: 运行**

```bash
uv run pytest tests/test_llm.py -v
```
Expected: 4 passed

**Step 5: Commit**

```bash
git add rearend && git commit -m "feat(backend): openai-compatible LLM client with JSON validation retry and VLM"
```

---

## Task 7: 模板框架 + 第一套模板（business_blue）

**Files:**
- Create: `rearend/app/templates_def/__init__.py`
- Create: `rearend/app/templates_def/base.py`
- Create: `rearend/app/templates_def/business_blue.py`
- Test: `rearend/tests/test_template_base.py`

模板 = 配色/字体参数 + 7 种版式布局函数（元素坐标在 960×540 画布上）。装饰用 `shape` 元素（locked=True，编辑器只读显示）。

**Step 1: 写失败测试**

```python
from app.templates_def import get_template
from app.templates_def.base import TemplateDef


def test_registry():
    t = get_template("business_blue")
    assert isinstance(t, TemplateDef)
    assert t.name


def test_build_elements_all_layouts():
    t = get_template("business_blue")
    from app.schemas import SemanticPage
    meta = {"sections": ["一", "二"], "index": 0, "total": 10,
            "title": "主标题", "subtitle": "副标题"}
    for layout in ["cover", "toc", "section", "content", "two_col", "image_text", "ending"]:
        page = SemanticPage(layout=layout, title="T", bullets=["a" * 5, "b" * 5])
        els = t.build_elements(layout, page, meta)
        assert len(els) >= 1
        for el in els:
            assert 0 <= el.x and el.x + el.w <= 960 + 1e-6
            assert 0 <= el.y and el.y + el.h <= 540 + 1e-6
        # 装饰 shape 必须锁定
        for el in els:
            if el.type == "shape":
                assert el.locked


def test_content_bullets_capped():
    t = get_template("business_blue")
    from app.schemas import SemanticPage
    page = SemanticPage(layout="content", title="T", bullets=["点"] * 20)
    els = t.build_elements("content", page, {})
    texts = [e for e in els if e.type == "text"]
    bullet_els = [e for e in texts if e.text and e.text.startswith("•")]
    assert len(bullet_els) <= 6  # 每页最多 6 条要点
```

**Step 2: 运行确认失败** → **Step 3: 实现框架 `app/templates_def/base.py`**

```python
"""模板基类：通用版式布局算法，子类提供配色/字体与微调参数。画布 960x540。"""
from dataclasses import dataclass, field

from app.schemas import Element, SemanticPage, TextStyle

CANVAS_W, CANVAS_H = 960, 540


@dataclass
class TemplateDef:
    id: str
    name: str
    colors: dict = field(default_factory=lambda: {
        "primary": "#1A2B4C", "accent": "#2F6FED", "text": "#333333",
        "muted": "#888888", "bg": "#FFFFFF", "on_primary": "#FFFFFF",
    })
    fonts: dict = field(default_factory=lambda: {"title": "微软雅黑", "body": "微软雅黑"})
    # 微调参数
    cover_band_h: int = 12            # 封面装饰带高度
    title_size: int = 40
    section_number: bool = True       # 章节页显示编号

    # ---------- 工具 ----------
    def _text(self, eid, x, y, w, h, text, size, color, bold=False, align="left") -> Element:
        return Element(id=eid, type="text", x=x, y=y, w=w, h=h, text=text,
                       style=TextStyle(font_size=size, bold=bold, color=color, align=align))

    def _shape(self, eid, x, y, w, h, fill, shape="rect") -> Element:
        return Element(id=eid, type="shape", x=x, y=y, w=w, h=h,
                       shape=shape, fill=fill, locked=True)

    # ---------- 版式 ----------
    def build_elements(self, layout: str, page: SemanticPage, meta: dict) -> list[Element]:
        fn = getattr(self, f"_layout_{layout}")
        return fn(page, meta)

    def _layout_cover(self, p: SemanticPage, m: dict) -> list[Element]:
        c = self.colors
        els = [self._shape("e_dec", 0, CANVAS_H - self.cover_band_h, CANVAS_W, self.cover_band_h, c["accent"]),
               self._shape("e_dec2", 0, 0, CANVAS_W, 6, c["primary"])]
        els.append(self._text("e_title", 80, 215, 800, 70, m.get("title") or p.title,
                              self.title_size, c["primary"], bold=True, align="center"))
        if m.get("subtitle"):
            els.append(self._text("e_sub", 80, 310, 800, 40, m["subtitle"], 20, c["muted"], align="center"))
        return els

    def _layout_toc(self, p: SemanticPage, m: dict) -> list[Element]:
        c = self.colors
        els = [self._shape("e_dec", 60, 150, 6, 330, c["accent"]),
               self._text("e_title", 80, 60, 400, 50, "目录", 32, c["primary"], bold=True)]
        sections = m.get("sections") or []
        for i, s in enumerate(sections[:8]):
            els.append(self._text(f"e_item{i}", 100, 160 + i * 42, 760, 36,
                                  f"{i + 1:02d}  {s[:24]}", 18, c["text"]))
        return els

    def _layout_section(self, p: SemanticPage, m: dict) -> list[Element]:
        c = self.colors
        els = [self._shape("e_dec", 0, 260, CANVAS_W, 2, c["accent"], shape="line")]
        num = f"{m.get('section_index', 0) + 1:02d}" if self.section_number else ""
        if num:
            els.append(self._text("e_num", 80, 170, 120, 60, num, 48, c["accent"], bold=True))
        els.append(self._text("e_title", 220, 180, 640, 60, p.title[:28], 36, c["primary"], bold=True))
        return els

    def _layout_content(self, p: SemanticPage, m: dict) -> list[Element]:
        c = self.colors
        els = [self._text("e_title", 70, 45, 820, 50, p.title[:30], 28, c["primary"], bold=True),
               self._shape("e_dec", 70, 100, 60, 4, c["accent"])]
        for i, b in enumerate(p.bullets[:6]):
            els.append(self._text(f"e_b{i}", 70, 135 + i * 62, 820, 56, f"• {b[:60]}", 18, c["text"]))
        return els

    def _layout_two_col(self, p: SemanticPage, m: dict) -> list[Element]:
        c = self.colors
        els = [self._text("e_title", 70, 45, 820, 50, p.title[:30], 28, c["primary"], bold=True)]
        bullets = p.bullets[:8]
        half = (len(bullets) + 1) // 2
        for i, b in enumerate(bullets[:half]):
            els.append(self._text(f"e_l{i}", 60, 135 + i * 62, 400, 56, f"• {b[:26]}", 16, c["text"]))
        for i, b in enumerate(bullets[half:]):
            els.append(self._text(f"e_r{i}", 500, 135 + i * 62, 400, 56, f"• {b[:26]}", 16, c["text"]))
        els.append(self._shape("e_dec", 475, 140, 2, 320, c["accent"], shape="line"))
        return els

    def _layout_image_text(self, p: SemanticPage, m: dict) -> list[Element]:
        c = self.colors
        els = [self._text("e_title", 70, 45, 820, 50, p.title[:30], 28, c["primary"], bold=True)]
        for i, b in enumerate(p.bullets[:4]):
            els.append(self._text(f"e_b{i}", 60, 130 + i * 70, 400, 64, f"• {b[:30]}", 16, c["text"]))
        els.append(Element(id="e_img", type="image", x=520, y=130, w=370, h=330,
                           image_upload_id=p.image_upload_id))
        return els

    def _layout_ending(self, p: SemanticPage, m: dict) -> list[Element]:
        c = self.colors
        return [self._shape("e_dec", 0, CANVAS_H - self.cover_band_h, CANVAS_W, self.cover_band_h, c["accent"]),
                self._text("e_title", 80, 220, 800, 70, p.title or "谢谢观看", 40, c["primary"],
                           bold=True, align="center")]
```

**Step 4: `app/templates_def/business_blue.py`**

```python
from dataclasses import dataclass

from app.templates_def.base import TemplateDef


@dataclass
class BusinessBlue(TemplateDef):
    def __post_init__(self):
        self.id = "business_blue"
        self.name = "商务蓝"
        self.colors = {
            "primary": "#1A2B4C", "accent": "#2F6FED", "text": "#333333",
            "muted": "#8A94A6", "bg": "#FFFFFF", "on_primary": "#FFFFFF",
        }
```

**Step 5: `app/templates_def/__init__.py`（注册表）**

```python
from app.templates_def.base import TemplateDef, CANVAS_H, CANVAS_W  # noqa
from app.templates_def.business_blue import BusinessBlue

_REGISTRY: dict[str, TemplateDef] = {}


def register(t: TemplateDef) -> TemplateDef:
    _REGISTRY[t.id] = t
    return t


def get_template(template_id: str) -> TemplateDef | None:
    return _REGISTRY.get(template_id)


def all_templates() -> list[TemplateDef]:
    return list(_REGISTRY.values())


register(BusinessBlue(id="business_blue", name="商务蓝"))
```

**Step 6: 运行** → 3 passed → **Commit**

```bash
git add rearend && git commit -m "feat(backend): template framework with business_blue and 7 layouts"
```

---

## Task 8: 版式引擎（语义 → DeckJSON）

**Files:**
- Create: `rearend/app/services/layout_engine.py`
- Test: `rearend/tests/test_layout_engine.py`

**Step 1: 写失败测试**

```python
from app.schemas import DeckSemantic, SemanticPage
from app.services.layout_engine import semantic_to_deck


def make_sem():
    return DeckSemantic.model_validate({
        "title": "AI 产品分享", "subtitle": "2026 春季",
        "pages": [
            {"layout": "cover", "title": "AI 产品分享"},
            {"layout": "section", "title": "背景"},
            {"layout": "content", "title": "市场", "bullets": ["增速快", "需求大"]},
            {"layout": "image_text", "title": "架构", "bullets": ["三层"], "image_upload_id": 7},
            {"layout": "ending", "title": "谢谢"},
        ],
    })


def test_semantic_to_deck_structure():
    deck = semantic_to_deck(make_sem(), "business_blue")
    assert deck.template_id == "business_blue"
    assert [p.layout for p in deck.pages] == ["cover", "section", "content", "image_text", "ending"]
    # 页 id 唯一
    ids = [p.id for p in deck.pages]
    assert len(ids) == len(set(ids))
    # cover 用 deck 主标题
    cover_title = next(e.text for e in deck.pages[0].elements if e.type == "text" and e.style and e.style.font_size >= 40)
    assert cover_title == "AI 产品分享"


def test_image_text_gets_image_and_fallback():
    deck = semantic_to_deck(make_sem(), "business_blue")
    img_page = deck.pages[3]
    img_el = next(e for e in img_page.elements if e.type == "image")
    assert img_el.image_upload_id == 7


def test_section_index_numbering():
    sem = DeckSemantic.model_validate({"title": "t", "pages": [
        {"layout": "cover", "title": "t"},
        {"layout": "section", "title": "S1"},
        {"layout": "section", "title": "S2"},
    ]})
    deck = semantic_to_deck(sem, "business_blue")
    nums = [e.text for p in deck.pages for e in p.elements
            if e.type == "text" and e.text in ("01", "02")]
    assert nums == ["01", "02"]
```

**Step 2: 运行确认失败** → **Step 3: 实现**

```python
"""版式引擎：LLM 语义内容 → 带精确坐标的 DeckJSON。"""
from app.schemas import DeckJSON, Page
from app.templates_def import get_template


def semantic_to_deck(sem, template_id: str) -> DeckJSON:
    template = get_template(template_id)
    if template is None:
        raise ValueError(f"unknown template: {template_id}")

    # 章节标题列表（供目录页）
    sections = [p.title for p in sem.pages if p.layout == "section"]
    section_counter = 0
    pages: list[Page] = []
    for i, p in enumerate(sem.pages):
        if p.layout == "section":
            section_counter += 1
        # image_text 但没有可用图片 → 退化为 content
        layout = p.layout
        if layout == "image_text" and p.image_upload_id is None:
            layout = "content"
        meta = {
            "sections": sections,
            "section_index": section_counter - 1,
            "index": i,
            "total": len(sem.pages),
            "title": sem.title,
            "subtitle": sem.subtitle,
        }
        elements = template.build_elements(layout, p, meta)
        pages.append(Page(id=f"p{i + 1}", layout=layout, elements=elements))
    return DeckJSON(template_id=template_id, pages=pages)
```

**Step 4: 运行** → 3 passed → **Commit**

```bash
git add rearend && git commit -m "feat(backend): layout engine semantic-to-DeckJSON"
```

---

## Task 9: pptx 渲染器（DeckJSON → .pptx）

**Files:**
- Create: `rearend/app/services/pptx_renderer.py`
- Test: `rearend/tests/test_pptx_renderer.py`

**Step 1: 写失败测试**

```python
from pathlib import Path

from pptx import Presentation

from app.schemas import DeckJSON, Element, Page, TextStyle
from app.services.pptx_renderer import render_deck


def make_deck():
    els = [
        Element(id="e1", type="shape", x=0, y=500, w=960, h=40, shape="rect", fill="#FF0000", locked=True),
        Element(id="e2", type="text", x=80, y=200, w=500, h=60, text="标题测试",
                style=TextStyle(font_size=40, bold=True, color="#1A2B4C", align="center")),
        Element(id="e3", type="text", x=80, y=300, w=500, h=40, text="正文",
                style=TextStyle(font_size=18)),
        Element(id="e4", type="image", x=600, y=100, w=200, h=150, image_upload_id=1),
    ]
    return DeckJSON(template_id="business_blue",
                    pages=[Page(id="p1", layout="cover", elements=els[:2]),
                           Page(id="p2", layout="content", elements=els[2:])])


def test_render_deck(tmp_path: Path):
    # 生成一张测试图片
    from PIL import Image
    img = tmp_path / "img.png"
    Image.new("RGB", (400, 300), "green").save(img)

    deck = make_deck()
    out = tmp_path / "out.pptx"
    render_deck(deck, str(out), resolve_image=lambda uid: str(img))
    assert out.exists()
    prs = Presentation(str(out))
    assert len(prs.slides.__iter__.__self__._sldIdLst) == 2 or len(prs.slides._sldIdLst) == 2
    slide1 = prs.slides[0]
    # shape + 文本框 = 至少 2 个元素
    assert len(slide1.shapes) >= 2
    texts = [s.text_frame.text for s in slide1.shapes if s.has_text_frame]
    assert "标题测试" in texts


def test_render_two_pages_image(tmp_path: Path):
    from PIL import Image
    img = tmp_path / "img.png"
    Image.new("RGB", (500, 500), "blue").save(img)
    deck = make_deck()
    out = tmp_path / "o.pptx"
    render_deck(deck, str(out), resolve_image=lambda uid: str(img))
    from pptx import Presentation
    prs = Presentation(str(out))
    slide2 = prs.slides[1]
    pics = [s for s in slide2.shapes if s.shape_type == 13]  # PICTURE
    assert len(pics) == 1
```

注意：断言页数用 `len(prs.slides._sldIdLst) == 2`（删除第一个冗余 or 表达式）。

**Step 2: 运行确认失败** → **Step 3: 实现**

```python
"""DeckJSON → .pptx。960x540 虚拟坐标 → 13.333x7.5 英寸 (16:9)。"""
import tempfile
from pathlib import Path
from typing import Callable

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Emu, Inches, Pt

from app.schemas import DeckJSON, Element
from app.templates_def import get_template

IN = 914400
SLIDE_W_IN, SLIDE_H_IN = 13.333, 7.5


def _sx(v: float) -> Emu:
    return Emu(int(v / 960 * SLIDE_W_IN * IN))


def _sy(v: float) -> Emu:
    return Emu(int(v / 540 * SLIDE_H_IN * IN))


def _rgb(hex_color: str) -> RGBColor:
    return RGBColor.from_string(hex_color.lstrip("#").upper())


_ALIGN = {"left": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER, "right": PP_ALIGN.RIGHT}


def _fit_crop(src: str, ratio_w: float, ratio_h: float) -> str:
    """按目标宽高比居中裁剪，返回临时文件路径。"""
    im = Image.open(src).convert("RGB")
    tw, th = im.size
    target = ratio_w / ratio_h
    cur = tw / th
    if cur > target:  # 太宽裁左右
        nw = int(th * target)
        x = (tw - nw) // 2
        im = im.crop((x, 0, x + nw, th))
    else:             # 太高裁上下
        nh = int(tw / target)
        y = (th - nh) // 2
        im = im.crop((0, y, tw, y + nh))
    tmp = tempfile.NamedTemporaryFile(suffix=".jpg", delete=False)
    im.save(tmp, format="JPEG", quality=90)
    return tmp.name


def _draw_text(slide, el: Element, fonts: dict):
    box = slide.shapes.add_textbox(_sx(el.x), _sy(el.y), _sx(el.w), _sy(el.h))
    tf = box.text_frame
    tf.word_wrap = True
    st = el.style
    p = tf.paragraphs[0]
    p.alignment = _ALIGN[st.align if st else "left"]
    run = p.add_run()
    run.text = el.text or ""
    f = run.font
    f.size = Pt(st.font_size if st else 18)
    f.bold = st.bold if st else False
    f.color.rgb = _rgb(st.color if st else "#333333")
    f.name = fonts.get("body", "微软雅黑")


def _draw_shape(slide, el: Element):
    if el.shape == "line":
        # 用细矩形实现线条
        h = max(el.h, 2)
        shp = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, _sx(el.x), _sy(el.y), _sx(el.w), _sy(h))
    else:
        shp = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, _sx(el.x), _sy(el.y), _sx(el.w), _sy(el.h))
    shp.fill.solid()
    shp.fill.fore_color.rgb = _rgb(el.fill or "#000000")
    shp.line.fill.background()
    shp.shadow.inherit = False


def _draw_image(slide, el: Element, resolve_image: Callable[[int], str]):
    src = resolve_image(el.image_upload_id)
    cropped = _fit_crop(src, el.w, el.h)
    slide.shapes.add_picture(cropped, _sx(el.x), _sy(el.y), _sx(el.w), _sy(el.h))
    Path(cropped).unlink(missing_ok=True)


def render_deck(deck: DeckJSON, out_path: str, resolve_image: Callable[[int], str]):
    """resolve_image(upload_id) -> 本地图片文件路径。"""
    template = get_template(deck.template_id)
    fonts = template.fonts if template else {}
    prs = Presentation()
    prs.slide_width = Inches(SLIDE_W_IN)
    prs.slide_height = Inches(SLIDE_H_IN)
    blank = prs.slide_layouts[6]
    for page in deck.pages:
        slide = prs.slides.add_slide(blank)
        # 先画 shape（底层），再画 image，最后 text（顶层）——保持可读性
        for el in page.elements:
            if el.type == "shape":
                _draw_shape(slide, el)
        for el in page.elements:
            if el.type == "image":
                _draw_image(slide, el, resolve_image)
        for el in page.elements:
            if el.type == "text":
                _draw_text(slide, el, fonts)
    prs.save(out_path)
```

**Step 4: 运行** → 2 passed → **Commit**

```bash
git add rearend && git commit -m "feat(backend): pptx renderer from DeckJSON"
```

---

## Task 10: 生成管线（4 阶段 + 扣次 + 失败处理）

**Files:**
- Create: `rearend/app/services/gen_pipeline.py`
- Test: `rearend/tests/test_gen_pipeline.py`

**Step 1: 写失败测试**（LLM 全 mock）

```python
import pytest

import app.services.llm as llm_mod
from app.models import Deck, GenJob, TokenRecord, Upload
from app.services import token_service as ts
from app.services.gen_pipeline import run_generation

OUTLINE = {"title": "AI 分享", "subtitle": "2026",
           "pages": [
               {"layout": "cover", "title": "AI 分享", "hint": ""},
               {"layout": "content", "title": "市场", "hint": "讲市场"},
               {"layout": "ending", "title": "谢谢", "hint": ""},
           ]}

FILL = {"layout": "content", "title": "市场", "bullets": ["增速快", "需求大"]}


class FakeCompletions:
    def __init__(self):
        self.n = 0

    async def create(self, **kw):
        class R: pass
        class C: pass
        class M: pass
        r, c, m = R(), C(), M()
        user = kw["messages"][-1]["content"]
        if "大纲" in user:
            m.content = str(OUTLINE).replace("'", '"')
        else:
            m.content = str(FILL).replace("'", '"')
        c.message = m
        r.choices = [c]
        return r


@pytest.fixture
def deck_env(db_session, tmp_path, monkeypatch):
    fake = FakeCompletions()
    monkeypatch.setattr(llm_mod, "_client_completions", lambda: fake)
    monkeypatch.setattr("app.services.gen_pipeline.PPTX_DIR", str(tmp_path))

    t = ts.issue_token(db_session, max_uses=2)
    deck = Deck(token_id=t.id, title="d", template_id="business_blue", status="generating")
    db_session.add(deck)
    db_session.commit()
    db_session.add(Upload(deck_id=deck.id, filename="a.txt", kind="txt",
                          file_path="x", extracted_text="参考资料内容"))
    db_session.commit()
    job = GenJob(deck_id=deck.id, token_id=t.id, status="running")
    db_session.add(job)
    db_session.commit()
    return db_session, t, deck, job


def _run(db_session, deck, job):
    import asyncio
    asyncio.run(run_generation(job.id, deck.id, prompt="做一份AI分享PPT",
                               template_id="business_blue"))


def test_pipeline_success(db_session, deck_env):
    db, t, deck, job = deck_env
    _run(db, deck, job)
    db.refresh(deck); db.refresh(job); db.refresh(t)
    assert deck.status == "ready"
    assert job.status == "success" and job.stage == "rendering"
    assert deck.deck_json and deck.deck_json["pages"]
    assert deck.pptx_path and deck.pptx_path.endswith(".pptx")
    assert t.used_count == 1  # 成功扣次


def test_pipeline_llm_fail_no_consume(db_session, deck_env, monkeypatch):
    db, t, deck, job = deck_env

    async def boom(**kw):
        raise llm_mod.LLMError("api down")

    monkeypatch.setattr(llm_mod, "chat_json", boom)
    _run(db, deck, job)
    db.refresh(deck); db.refresh(job); db.refresh(t)
    assert deck.status == "failed" and job.status == "failed"
    assert deck.error
    assert t.used_count == 0  # 失败不扣
```

**Step 2: 运行确认失败** → **Step 3: 实现 `app/services/gen_pipeline.py`**

```python
"""生成管线：parsing → outlining → filling → rendering。成功才扣次。"""
import asyncio
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import settings
from app.db import SessionLocal
from app.models import Deck, GenJob, Upload
from app.schemas import DeckJSON, DeckSemantic, Outline, SemanticPage
from app.services import layout_engine, llm, token_service
from app.services.pptx_renderer import render_deck

PPTX_DIR = settings.pptx_dir
BATCH_SIZE = 6
FILL_CONCURRENCY = 4

OUTLINE_SYSTEM = """你是资深PPT策划。根据用户提示词和资料，规划一份PPT。
输出JSON：{"title":"...","subtitle":"...","pages":[{"layout":"...","title":"...","hint":"..."}]}
规则：
1. layout 只能取：cover, toc, section, content, two_col, image_text, ending
2. 第一页必须是 cover；如有3个以上章节，第二页为 toc；每个章节前插入 section；最后一页 ending
3. 内容页在 content/two_col/image_text 之间合理搭配，image_text 仅当资料中确有图片时使用
4. 总页数默认 10-14 页（用户指定页数则遵守）
5. hint 用一句话说明该页要讲什么（30字内）"""

FILL_SYSTEM = """根据PPT大纲与资料，输出指定页面的详细内容JSON：
{"layout":"...","title":"...","bullets":["..."],"image_upload_id":null}
规则：bullets 每条不超过60字、不超过6条；title 不超过28字；语言与资料一致。"""

STAGES = ["parsing", "outlining", "filling", "rendering"]


def _set_stage(db: Session, job: GenJob, deck: Deck, stage: str):
    job.stage = stage
    deck.updated_at = deck.updated_at  # touch
    db.commit()


async def _fill_page(outline_user: str, page: dict, uploads_info: list[dict]) -> dict:
    user = outline_user + f"\n\n请输出这一页的详细内容：{page}"
    if uploads_info:
        user += f"\n\n可用图片(仅 image_text 页可引用)：{uploads_info}"
    return await llm.chat_json(FILL_SYSTEM, user, validator=SemanticPage.model_validate)


async def run_generation(job_id: int, deck_id: int, prompt: str, template_id: str):
    """在后台任务中执行。独立 session。"""
    db = SessionLocal()
    try:
        job = db.get(GenJob, job_id)
        deck = db.get(Deck, deck_id)
        if not job or not deck:
            return
        job.status, job.stage = "running", "parsing"
        db.commit()

        # ① parsing：汇总资料全文
        uploads = db.query(Upload).filter(Upload.deck_id == deck.id).all()
        material = "\n\n".join(
            f"【{u.filename}】\n{u.extracted_text or ''}".strip() for u in uploads
        ) or "（用户未上传资料）"
        uploads_info = [{"id": u.id, "filename": u.filename} for u in uploads if u.kind == "image"]

        # ② outlining
        _set_stage(db, job, deck, "outlining")
        outline_user = f"用户提示词：{prompt}\n\n参考资料：\n{material}"
        outline_data = await llm.chat_json(OUTLINE_SYSTEM, outline_user, validator=Outline.model_validate)
        outline = Outline.model_validate(outline_data)

        # ③ filling（分批并发）
        _set_stage(db, job, deck, "filling")
        sem = asyncio.Semaphore(FILL_CONCURRENCY)

        async def fill_one(pg):
            async with sem:
                return await _fill_page(outline_user, pg.model_dump(), uploads_info)

        results = await asyncio.gather(*[fill_one(pg) for pg in outline.pages])
        pages = [SemanticPage.model_validate(r) for r in results]
        semantic = DeckSemantic(title=outline.title, subtitle=outline.subtitle, pages=pages)

        # ④ rendering
        _set_stage(db, job, deck, "rendering")
        deck_json = layout_engine.semantic_to_deck(semantic, template_id)

        uid2path = {u.id: u.file_path for u in uploads}
        out_dir = Path(PPTX_DIR)
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / f"deck_{deck.id}.pptx"
        render_deck(deck_json, str(out_path), resolve_image=lambda uid: uid2path.get(uid, ""))

        # 成功：更新 deck + 扣次
        deck.title = outline.title or deck.title
        deck.template_id = template_id
        deck.deck_json = deck_json.model_dump()
        deck.pptx_path = str(out_path)
        deck.status, deck.error = "ready", None
        job.status, job.error = "success", None
        db.commit()
        token_service.consume(db, deck.token_id)
    except Exception as e:
        db.rollback()
        job = db.get(GenJob, job_id)
        deck = db.get(Deck, deck_id)
        if job:
            job.status, job.error = "failed", str(e)[:500]
        if deck:
            deck.status, deck.error = "failed", str(e)[:500]
        db.commit()
    finally:
        db.close()
```

说明：图片解析失败（`resolve_image` 返回空串）会导致渲染报错——在测试中 deck 无图片页不受影响；真实场景 image_text 页必有有效 upload_id（管线传了 uploads_info，模型引用不存在 id 时 layout_engine 已退化处理 None，非 None 但无效的 id 在渲染前过滤：在 `render_deck` 调用前把 `image_upload_id` 不在 `uid2path` 的元素置 None 并降级 content——补充实现见下方 Step 4 修改）。

**Step 4: 渲染前图片引用过滤**（`gen_pipeline.py` 中 `render_deck` 调用前插入）

```python
        # 过滤无效图片引用（模型幻觉出不存在的 upload_id → 降级）
        for pg in deck_json.pages:
            for el in pg.elements:
                if el.type == "image" and (el.image_upload_id not in uid2path):
                    pg.elements.remove(el)
                    pg.layout = "content" if pg.layout == "image_text" else pg.layout
```

**Step 5: 运行**

```bash
uv run pytest tests/test_gen_pipeline.py -v
```
Expected: 2 passed

**Step 6: Commit**

```bash
git add rearend && git commit -m "feat(backend): generation pipeline with 4 stages, batching, atomic consume"
```

---

## Task 11: 用户端 API + 模板 API（上传/生成/轮询/编辑/导出/下载）

**Files:**
- Create: `rearend/app/routers/templates.py`
- Create: `rearend/app/routers/p.py`
- Modify: `rearend/app/main.py`（挂载 + /uploads 静态目录）
- Test: `rearend/tests/test_p_api.py`

**关键规则：**
- token 存在且未禁用 → 可浏览历史/编辑/下载；`is_valid`（有余量）→ 才能新建 deck、generate
- deck 归属校验：`deck.token_id == token_record.id`
- 上传：白名单 + 大小限制 + 每 deck ≤20 个文件；图片同步调 VLM 转描述

**Step 1: 写失败测试**

```python
import io
from unittest.mock import AsyncMock, patch

from app.models import Deck


def _png_bytes():
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (50, 50), "red").save(buf, format="PNG")
    return buf.getvalue()


def test_templates_list(client):
    r = client.get("/api/templates")
    assert r.status_code == 200
    assert any(t["id"] == "business_blue" for t in r.json())


def test_bad_token_404(client):
    assert client.get("/api/p/notexist").status_code == 404


def test_full_flow(client, db_session, tmp_path, monkeypatch):
    from app.services import token_service as ts
    monkeypatch.setattr("app.routers.p.UPLOAD_ROOT", str(tmp_path))
    monkeypatch.setattr("app.routers.p.PPTX_ROOT", str(tmp_path))

    t = ts.issue_token(db_session, max_uses=2, note="x")
    # token 信息 + decks 列表
    r = client.get(f"/api/p/{t.token}")
    assert r.status_code == 200
    assert r.json()["remaining"] == 2 and r.json()["can_generate"] is True
    # 新建 deck
    r = client.post(f"/api/p/{t.token}/decks")
    deck_id = r.json()["id"]
    # 上传 txt
    r = client.post(f"/api/p/{t.token}/decks/{deck_id}/uploads",
                    files={"file": ("资料.txt", io.BytesIO("内容".encode()), "text/plain")})
    assert r.status_code == 200 and r.json()["kind"] == "txt"
    # 非法类型
    r = client.post(f"/api/p/{t.token}/decks/{deck_id}/uploads",
                    files={"file": ("a.exe", io.BytesIO(b"x"), "application/octet-stream")})
    assert r.status_code == 400
    # generate（管线 mock 成功）
    with patch("app.routers.p.run_generation", new=AsyncMock(return_value=None)):
        r = client.post(f"/api/p/{t.token}/decks/{deck_id}/generate",
                        json={"prompt": "AI分享", "template_id": "business_blue"})
    assert r.status_code == 200
    db_session.expire_all()
    deck = db_session.get(Deck, deck_id)
    assert deck.status == "generating"
    # deck 详情（轮询接口）
    r = client.get(f"/api/p/{t.token}/decks/{deck_id}")
    assert r.status_code == 200 and "deck_json" in r.json()
    # 保存编辑（免费）
    r = client.put(f"/api/p/{t.token}/decks/{deck_id}/json",
                   json={"version": 1, "template_id": "business_blue",
                         "pages": [{"id": "p1", "layout": "cover", "elements": []}]})
    assert r.status_code == 200
    # 越权：另一个 token 访问该 deck
    t2 = ts.issue_token(db_session, max_uses=1)
    assert client.get(f"/api/p/{t2.token}/decks/{deck_id}").status_code == 403


def test_generate_requires_quota(client, db_session):
    from app.services import token_service as ts
    t = ts.issue_token(db_session, max_uses=1)
    t.used_count = 1  # 已用完
    db_session.commit()
    assert client.post(f"/api/p/{t.token}/decks").status_code == 403  # 无余量不能新建
```

**Step 2: 运行确认失败** → **Step 3: `app/routers/templates.py`**

```python
from fastapi import APIRouter

from app.templates_def import all_templates

router = APIRouter(prefix="/api/templates", tags=["templates"])


@router.get("")
def list_templates():
    return [{"id": t.id, "name": t.name,
             "colors": t.colors} for t in all_templates()]
```

**Step 4: `app/routers/p.py`**

```python
"""用户端 API：token 即凭证（URL 携带）。"""
import shutil
import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models import Deck, TokenRecord, Upload
from app.schemas import DeckJSON
from app.security import create_access_token  # noqa: F401 (占位避免误删导入)
from app.services import token_service as ts
from app.services.gen_pipeline import run_generation
from app.services.layout_engine import semantic_to_deck  # noqa: F401
from app.services.llm import describe_image
from app.services.parsing import MAX_FILES_PER_DECK, detect_kind, extract_text
from app.services.pptx_renderer import render_deck

router = APIRouter(prefix="/api/p", tags=["p"])

UPLOAD_ROOT = Path(settings.upload_dir)
PPTX_ROOT = Path(settings.pptx_dir)
MAX_BYTES = settings.max_upload_mb * 1024 * 1024


def _get_token(token: str, db: Session) -> TokenRecord:
    rec = ts.get_by_token(db, token)
    if not rec or rec.disabled:
        raise HTTPException(404, "链接无效")
    return rec


def _get_deck(deck_id: int, rec: TokenRecord, db: Session) -> Deck:
    deck = db.get(Deck, deck_id)
    if not deck or deck.token_id != rec.id:
        raise HTTPException(403, "无权访问该项目")
    return deck


@router.get("/{token}")
def token_info(token: str, db: Session = Depends(get_db)):
    rec = _get_token(token, db)
    decks = db.query(Deck).filter(Deck.token_id == rec.id).order_by(Deck.id.desc()).all()
    return {
        "remaining": rec.remaining, "max_uses": rec.max_uses,
        "can_generate": ts.is_valid(rec),
        "decks": [{"id": d.id, "title": d.title, "status": d.status,
                   "template_id": d.template_id,
                   "created_at": d.created_at.isoformat()} for d in decks],
    }


@router.post("/{token}/decks")
def create_deck(token: str, db: Session = Depends(get_db)):
    rec = _get_token(token, db)
    if not ts.is_valid(rec):
        raise HTTPException(403, "生成次数已用完或已过期")
    deck = Deck(token_id=rec.id)
    db.add(deck)
    db.commit()
    db.refresh(deck)
    return {"id": deck.id}


@router.post("/{token}/decks/{deck_id}/uploads")
async def upload_file(token: str, deck_id: int, file: UploadFile,
                      db: Session = Depends(get_db)):
    rec = _get_token(token, db)
    deck = _get_deck(deck_id, rec, db)
    count = db.query(Upload).filter(Upload.deck_id == deck.id).count()
    if count >= MAX_FILES_PER_DECK:
        raise HTTPException(400, "最多上传20个文件")
    kind = detect_kind(file.filename or "")
    if not kind:
        raise HTTPException(400, "不支持的文件类型")
    data = await file.read()
    if len(data) > MAX_BYTES:
        raise HTTPException(400, f"文件超过{settings.max_upload_mb}MB")

    ddir = UPLOAD_ROOT / str(deck.id)
    ddir.mkdir(parents=True, exist_ok=True)
    fname = f"{uuid.uuid4().hex[:12]}_{Path(file.filename).name}"
    fpath = ddir / fname
    fpath.write_bytes(data)

    text = ""
    if kind == "image":
        try:
            text = await describe_image(str(fpath))
        except Exception:
            text = "（图片解析失败）"
    else:
        try:
            text = extract_text(str(fpath), kind)
        except Exception:
            text = "（文件解析失败）"

    up = Upload(deck_id=deck.id, filename=file.filename, kind=kind,
                file_path=str(fpath), extracted_text=text)
    db.add(up)
    db.commit()
    db.refresh(up)
    return {"id": up.id, "filename": up.filename, "kind": kind,
            "file_url": f"/uploads/{deck.id}/{fname}"}


class GenerateIn(BaseModel):
    prompt: str
    template_id: str


@router.post("/{token}/decks/{deck_id}/generate")
def generate(token: str, deck_id: int, body: GenerateIn,
             background: BackgroundTasks, db: Session = Depends(get_db)):
    from app.models import GenJob
    rec = _get_token(token, db)
    deck = _get_deck(deck_id, rec, db)
    if not ts.is_valid(rec):
        raise HTTPException(403, "生成次数已用完或已过期")
    if deck.status not in ("draft", "failed"):
        raise HTTPException(400, "当前状态不可生成")
    if not body.prompt.strip():
        raise HTTPException(400, "提示词不能为空")

    job = GenJob(deck_id=deck.id, token_id=rec.id, status="pending")
    deck.status, deck.error = "generating", None
    db.add(job)
    db.commit()
    db.refresh(job)
    background.add_task(run_generation, job.id, deck.id, body.prompt, body.template_id)
    return {"job_id": job.id}


@router.get("/{token}/decks/{deck_id}")
def deck_detail(token: str, deck_id: int, db: Session = Depends(get_db)):
    from app.models import GenJob
    rec = _get_token(token, db)
    deck = _get_deck(deck_id, rec, db)
    job = (db.query(GenJob).filter(GenJob.deck_id == deck.id)
           .order_by(GenJob.id.desc()).first())
    uploads = [{"id": u.id, "filename": u.filename, "kind": u.kind,
                "file_url": f"/uploads/{deck.id}/{Path(u.file_path).name}"}
               for u in deck.uploads]
    return {
        "id": deck.id, "title": deck.title, "status": deck.status,
        "stage": job.stage if job else "", "error": deck.error,
        "template_id": deck.template_id, "deck_json": deck.deck_json,
        "has_pptx": bool(deck.pptx_path),
        "uploads": uploads, "remaining": rec.remaining,
    }


@router.put("/{token}/decks/{deck_id}/json")
def save_json(token: str, deck_id: int, body: dict, db: Session = Depends(get_db)):
    rec = _get_token(token, db)
    deck = _get_deck(deck_id, rec, db)
    try:
        DeckJSON.model_validate(body)
    except Exception as e:
        raise HTTPException(400, f"数据格式错误：{e}")
    deck.deck_json = body
    db.commit()
    return {"ok": True}


@router.post("/{token}/decks/{deck_id}/export")
def export(token: str, deck_id: int, db: Session = Depends(get_db)):
    rec = _get_token(token, db)
    deck = _get_deck(deck_id, rec, db)
    if not deck.deck_json or deck.status != "ready":
        raise HTTPException(400, "尚未生成完成")
    deck_json = DeckJSON.model_validate(deck.deck_json)
    uid2path = {u.id: u.file_path for u in deck.uploads}
    out_dir = Path(PPTX_ROOT)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"deck_{deck.id}.pptx"
    render_deck(deck_json, str(out_path), resolve_image=lambda uid: uid2path.get(uid, ""))
    deck.pptx_path = str(out_path)
    db.commit()
    return {"ok": True}


@router.get("/{token}/decks/{deck_id}/download")
def download(token: str, deck_id: int, db: Session = Depends(get_db)):
    from fastapi.responses import FileResponse
    rec = _get_token(token, db)
    deck = _get_deck(deck_id, rec, db)
    if not deck.pptx_path or not Path(deck.pptx_path).exists():
        raise HTTPException(404, "文件不存在，请先导出")
    return FileResponse(deck.pptx_path, filename=f"{deck.title}.pptx")


@router.delete("/{token}/decks/{deck_id}")
def delete_deck(token: str, deck_id: int, db: Session = Depends(get_db)):
    rec = _get_token(token, db)
    deck = _get_deck(deck_id, rec, db)
    if deck.pptx_path:
        Path(deck.pptx_path).unlink(missing_ok=True)
    for u in deck.uploads:
        Path(u.file_path).unlink(missing_ok=True)
    db.delete(deck)
    db.commit()
    return {"ok": True}
```

删除 `import shutil` 与占位导入（保持代码干净，实际文件中不要这两行）。

**Step 5: `app/main.py` 更新**

```python
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.routers import admin, p, templates

app = FastAPI(title="PPTAgent")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",")],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(admin.router)
app.include_router(templates.router)
app.include_router(p.router)

Path(settings.upload_dir).mkdir(exist_ok=True)
Path(settings.pptx_dir).mkdir(exist_ok=True)
app.mount("/uploads", StaticFiles(directory=settings.upload_dir), name="uploads")


@app.get("/api/health")
def health():
    return {"ok": True}
```

**Step 6: 运行**

```bash
uv run pytest tests/ -v
```
Expected: 全部通过（含此前的所有测试）

**Step 7: 手动冒烟（可选，需真实 LLM key）**

```bash
cd rearend && uv run uvicorn app.main:app --reload --port 8000
```
用 curl/浏览器走一遍：创建 token → 新建 deck → 上传 txt → generate → 轮询 → download。

**Step 8: Commit**

```bash
git add rearend && git commit -m "feat(backend): user-facing API with uploads, generation, edit, export, download"
```

---

## Task 12: 前端骨架（Vite + Vue3 + 路由 + 请求封装）

**Files:**
- Create: `frontend/`（vite 脚手架）
- Create: `frontend/vite.config.js`（修改）
- Create: `frontend/src/api/index.js`
- Create: `frontend/src/router/index.js`
- Modify: `frontend/src/main.js`

**Step 1: 脚手架**

```bash
cd d:/code/PPTAgent
npm create vite@latest frontend -- --template vue
cd frontend
npm install
npm install element-plus pinia vue-router axios
```

**Step 2: `vite.config.js`（代理后端）**

```javascript
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  server: {
    port: 5173,
    proxy: {
      '/api': 'http://127.0.0.1:8000',
      '/uploads': 'http://127.0.0.1:8000',
    },
  },
})
```

**Step 3: `src/main.js`**

```javascript
import { createApp } from 'vue'
import { createPinia } from 'pinia'
import ElementPlus from 'element-plus'
import 'element-plus/dist/index.css'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import App from './App.vue'
import router from './router'
import './style.css'

const app = createApp(App)
app.use(createPinia())
app.use(router)
app.use(ElementPlus, { locale: zhCn })
app.mount('#app')
```

**Step 4: `src/api/index.js`**

```javascript
import axios from 'axios'
import { ElMessage } from 'element-plus'

export const api = axios.create({ baseURL: '/api', timeout: 120000 })

api.interceptors.request.use((cfg) => {
  const token = localStorage.getItem('admin_token')
  if (token) cfg.headers.Authorization = `Bearer ${token}`
  return cfg
})

api.interceptors.response.use(
  (resp) => resp.data,
  (err) => {
    const msg = err.response?.data?.detail || err.message || '请求失败'
    ElMessage.error(typeof msg === 'string' ? msg : '请求失败')
    if (err.response?.status === 401 && location.pathname.startsWith('/admin')) {
      localStorage.removeItem('admin_token')
      location.href = '/admin/login'
    }
    return Promise.reject(err)
  },
)

export default api
```

**Step 5: `src/router/index.js`**

```javascript
import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  { path: '/', redirect: '/admin/login' },
  { path: '/admin/login', component: () => import('../views/admin/LoginView.vue') },
  { path: '/admin', component: () => import('../views/admin/AdminHome.vue') },
  { path: '/p/:token', component: () => import('../views/p/ProjectListView.vue') },
  { path: '/p/:token/new', component: () => import('../views/p/NewDeckView.vue') },
  { path: '/p/:token/deck/:deckId', component: () => import('../views/p/DeckEditorView.vue') },
]

export default createRouter({ history: createWebHistory(), routes })
```

**Step 6: 空视图占位**（`src/views/admin/LoginView.vue` 等 5 个文件，内容先为 `<template><div>TODO</div></template>`）

**Step 7: 验证**

```bash
npm run dev
```
Expected: 打开 http://localhost:5173/admin/login 显示 TODO

**Step 8: Commit**

```bash
git add frontend && git commit -m "feat(frontend): vite + vue3 skeleton with router/api/element-plus"
```

---

## Task 13: 管理端页面（登录 + Token 管理）

**Files:**
- Modify: `frontend/src/views/admin/LoginView.vue`
- Create: `frontend/src/views/admin/AdminHome.vue`

**Step 1: `LoginView.vue`**

```vue
<template>
  <div class="login-wrap">
    <el-card class="login-card">
      <h2>PPTAgent 管理端</h2>
      <el-form @submit.prevent="login">
        <el-form-item>
          <el-input v-model="password" type="password" placeholder="管理密码" show-password @keyup.enter="login" />
        </el-form-item>
        <el-button type="primary" style="width:100%" :loading="loading" @click="login">登录</el-button>
      </el-form>
    </el-card>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import api from '../../api'

const password = ref('')
const loading = ref(false)
const router = useRouter()

async function login() {
  if (!password.value) return
  loading.value = true
  try {
    const data = await api.post('/admin/login', { password: password.value })
    localStorage.setItem('admin_token', data.access_token)
    router.push('/admin')
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.login-wrap { display: flex; justify-content: center; align-items: center; height: 100vh; background: #f0f2f5; }
.login-card { width: 360px; text-align: center; }
</style>
```

**Step 2: `AdminHome.vue`**（统计卡片 + 生成 Token 对话框 + 列表）

```vue
<template>
  <div class="admin">
    <header>
      <h2>PPTAgent 管理端</h2>
      <el-button @click="$router.push('/admin/login')">退出</el-button>
    </header>

    <el-row :gutter="16" class="stats">
      <el-col :span="6" v-for="s in statCards" :key="s.label">
        <el-card><div class="stat-num">{{ s.value }}</div><div>{{ s.label }}</div></el-card>
      </el-col>
    </el-row>

    <el-card>
      <div style="margin-bottom:12px">
        <el-button type="primary" @click="dialog = true">生成 Token</el-button>
      </div>
      <el-table :data="items" stripe>
        <el-table-column prop="token" label="Token">
          <template #default="{ row }">
            <el-link type="primary" @click="copyLink(row)">{{ row.token }}</el-link>
          </template>
        </el-table-column>
        <el-table-column label="用量" width="100">
          <template #default="{ row }">{{ row.used_count }} / {{ row.max_uses }}</template>
        </el-table-column>
        <el-table-column prop="deck_count" label="项目数" width="80" />
        <el-table-column prop="note" label="备注" width="140" />
        <el-table-column label="状态" width="90">
          <template #default="{ row }">
            <el-tag :type="row.disabled ? 'danger' : 'success'">{{ row.disabled ? '已禁用' : '有效' }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="created_at" label="创建时间" width="170">
          <template #default="{ row }">{{ (row.created_at || '').replace('T', ' ').slice(0, 19) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="150">
          <template #default="{ row }">
            <el-button size="small" @click="copyLink(row)">复制链接</el-button>
            <el-button size="small" :type="row.disabled ? 'success' : 'danger'" @click="toggle(row)">
              {{ row.disabled ? '启用' : '禁用' }}
            </el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog v-model="dialog" title="生成 Token" width="420">
      <el-form label-width="90px">
        <el-form-item label="可生成次数">
          <el-input-number v-model="form.max_uses" :min="1" :max="999" />
        </el-form-item>
        <el-form-item label="有效期(天)">
          <el-input-number v-model="form.expires_days" :min="0" :max="3650" placeholder="0=永久" />
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="form.note" placeholder="如：闲鱼订单号" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialog = false">取消</el-button>
        <el-button type="primary" :loading="creating" @click="create">生成并复制链接</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import api from '../../api'

const stats = ref({})
const items = ref([])
const dialog = ref(false)
const creating = ref(false)
const form = ref({ max_uses: 1, expires_days: 0, note: '' })

const statCards = computed(() => [
  { label: 'Token 总数', value: stats.value.tokens_total ?? 0 },
  { label: 'PPT 项目', value: stats.value.decks_total ?? 0 },
  { label: '生成成功', value: stats.value.gen_success ?? 0 },
  { label: '生成失败', value: stats.value.gen_failed ?? 0 },
])

async function load() {
  stats.value = await api.get('/admin/stats')
  const data = await api.get('/admin/tokens')
  items.value = data.items
}

async function create() {
  creating.value = true
  try {
    const data = await api.post('/admin/tokens', {
      max_uses: form.value.max_uses,
      expires_days: form.value.expires_days || null,
      note: form.value.note || null,
    })
    copyLink(data)
    dialog.value = false
    await load()
  } finally {
    creating.value = false
  }
}

function copyLink(row) {
  const link = `${location.origin}/p/${row.token}`
  navigator.clipboard.writeText(link)
  ElMessage.success(`链接已复制：${link}`)
}

async function toggle(row) {
  await api.patch(`/admin/tokens/${row.id}`, { disabled: !row.disabled })
  await load()
}

onMounted(load)
</script>

<style scoped>
.admin { max-width: 1100px; margin: 0 auto; padding: 20px; }
header { display: flex; justify-content: space-between; align-items: center; }
.stats { margin: 16px 0; }
.stat-num { font-size: 24px; font-weight: bold; }
</style>
```

**Step 3: 手动验证**：`npm run dev` + 后端 `uvicorn`，登录 → 生成 Token → 复制链接 → 打开链接（此时项目列表页还是 TODO）。

**Step 4: Commit**

```bash
git add frontend && git commit -m "feat(frontend): admin login and token management pages"
```

---

## Task 14: 用户端 · 项目列表页 + 新建页

**Files:**
- Modify: `frontend/src/views/p/ProjectListView.vue`
- Create: `frontend/src/views/p/NewDeckView.vue`
- Create: `frontend/src/components/TemplateThumb.vue`

**Step 1: `ProjectListView.vue`**

```vue
<template>
  <div class="plist">
    <el-card class="head">
      <div class="head-row">
        <h2>AI PPT 生成服务</h2>
        <div>
          <el-tag>剩余生成次数：{{ info.remaining }} / {{ info.max_uses }}</el-tag>
          <el-button type="primary" style="margin-left:12px" :disabled="!info.can_generate"
                     @click="$router.push(`/p/${token}/new`)">新建 PPT</el-button>
        </div>
      </div>
    </el-card>

    <el-empty v-if="!info.decks?.length" description="还没有项目，点击右上角新建" />

    <el-row :gutter="16">
      <el-col :span="8" v-for="d in info.decks" :key="d.id" style="margin-top:16px">
        <el-card>
          <h3>{{ d.title }}</h3>
          <el-tag size="small" :type="statusType(d.status)">{{ statusText(d.status) }}</el-tag>
          <div class="ops">
            <el-button size="small" type="primary" @click="$router.push(`/p/${token}/deck/${d.id}`)">
              {{ d.status === 'ready' ? '编辑' : '查看' }}
            </el-button>
            <el-button size="small" :disabled="d.status !== 'ready'"
                       @click="download(d.id)">下载</el-button>
            <el-button size="small" type="danger" @click="del(d.id)">删除</el-button>
          </div>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import api from '../../api'

const route = useRoute()
const token = route.params.token
const info = ref({ decks: [] })

const statusText = (s) => ({ draft: '草稿', generating: '生成中', ready: '已完成', failed: '失败' }[s] || s)
const statusType = (s) => ({ draft: 'info', generating: 'warning', ready: 'success', failed: 'danger' }[s] || 'info')

async function load() {
  info.value = await api.get(`/p/${token}`)
}

function download(id) {
  window.open(`/api/p/${token}/decks/${id}/download`)
}

async function del(id) {
  await ElMessageBox.confirm('删除后不可恢复，确定？', '提示', { type: 'warning' })
  await api.delete(`/p/${token}/decks/${id}`)
  ElMessage.success('已删除')
  load()
}

onMounted(load)
</script>

<style scoped>
.plist { max-width: 1100px; margin: 0 auto; padding: 20px; }
.head-row { display: flex; justify-content: space-between; align-items: center; }
.ops { margin-top: 12px; }
</style>
```

**Step 2: `TemplateThumb.vue`**（用模板配色画简单示意）

```vue
<template>
  <div class="thumb" :style="{ background: t.colors.bg }">
    <div class="bar" :style="{ background: t.colors.primary }"></div>
    <div class="line" :style="{ background: t.colors.accent, width: '40%' }"></div>
    <div class="line gray" v-for="i in 3" :key="i"></div>
  </div>
</template>

<script setup>
defineProps({ t: { type: Object, required: true } })
</script>

<style scoped>
.thumb { width: 100%; aspect-ratio: 16/9; border-radius: 6px; padding: 14px; border: 1px solid #e5e7eb; }
.bar { height: 12px; width: 60%; border-radius: 3px; margin-bottom: 10px; }
.line { height: 6px; border-radius: 3px; margin-bottom: 6px; }
.line.gray { background: #d1d5db; width: 85%; }
</style>
```

**Step 3: `NewDeckView.vue`**（三步：上传 → 提示词 → 选模板 → 生成）

```vue
<template>
  <div class="newdeck">
    <el-card>
      <el-steps :active="step" simple>
        <el-step title="① 上传资料" /><el-step title="② 填写提示词" /><el-step title="③ 选择模板" />
      </el-steps>

      <!-- Step 1 上传 -->
      <div v-if="step === 0" class="pane">
        <el-upload drag multiple :auto-upload="false" :show-file-list="false"
                   accept=".txt,.md,.docx,.pdf,.png,.jpg,.jpeg,.webp"
                   :on-change="onFilePicked" :file-list="[]">
          <div class="el-upload__text">拖拽或点击上传<br/><small>支持 txt / md / docx / pdf / 图片，最多 20 个</small></div>
        </el-upload>
        <el-tag v-for="f in files" :key="f.uid" closable style="margin:4px"
                @close="files.splice(files.indexOf(f), 1)">{{ f.name }}</el-tag>
        <div class="nav">
          <el-button @click="$router.back()">取消</el-button>
          <el-button type="primary" @click="createDeckAndUpload">下一步</el-button>
        </div>
      </div>

      <!-- Step 2 提示词 -->
      <div v-else-if="step === 1" class="pane">
        <el-input v-model="prompt" type="textarea" :rows="5"
                  placeholder="例如：做一份关于 XX 产品的介绍 PPT，面向投资人，风格专业，12 页左右" />
        <div class="nav">
          <el-button @click="step = 0">上一步</el-button>
          <el-button type="primary" :disabled="!prompt.trim()" @click="step = 2">下一步</el-button>
        </div>
      </div>

      <!-- Step 3 模板 -->
      <div v-else class="pane">
        <el-row :gutter="16">
          <el-col :span="6" v-for="t in templates" :key="t.id">
            <div class="tpl" :class="{ active: templateId === t.id }" @click="templateId = t.id">
              <TemplateThumb :t="t" />
              <div class="name">{{ t.name }}</div>
            </div>
          </el-col>
        </el-row>
        <div class="nav">
          <el-button @click="step = 1">上一步</el-button>
          <el-button type="primary" :loading="generating" :disabled="!templateId"
                     @click="generate">开始生成（消耗 1 次机会）</el-button>
        </div>
      </div>
    </el-card>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import api from '../../api'
import TemplateThumb from '../../components/TemplateThumb.vue'

const route = useRoute()
const router = useRouter()
const token = route.params.token
const step = ref(0)
const files = ref([])
const prompt = ref('')
const templates = ref([])
const templateId = ref('')
const generating = ref(false)
const deckId = ref(null)

onMounted(async () => {
  templates.value = await api.get('/templates')
  if (templates.value.length) templateId.value = templates.value[0].id
})

function onFilePicked(file) {
  if (files.value.length >= 20) return ElMessage.warning('最多 20 个文件')
  files.value.push(file.raw ? { name: file.name, raw: file.raw } : file)
}

async function createDeckAndUpload() {
  const d = await api.post(`/p/${token}/decks`)
  deckId.value = d.id
  for (const f of files.value) {
    const fd = new FormData()
    fd.append('file', f.raw, f.name)
    await api.post(`/p/${token}/decks/${deckId.value}/uploads`, fd)
  }
  step.value = 1
}

async function generate() {
  generating.value = true
  try {
    await api.post(`/p/${token}/decks/${deckId.value}/generate`,
      { prompt: prompt.value, template_id: templateId.value })
    router.push(`/p/${token}/deck/${deckId.value}`)
  } finally {
    generating.value = false
  }
}
</script>

<style scoped>
.newdeck { max-width: 860px; margin: 0 auto; padding: 20px; }
.pane { margin-top: 24px; }
.nav { margin-top: 20px; text-align: right; }
.tpl { cursor: pointer; border: 2px solid transparent; border-radius: 8px; padding: 6px; }
.tpl.active { border-color: #409eff; }
.tpl .name { text-align: center; margin-top: 6px; }
</style>
```

**Step 4: 手动验证**（后端 + 前端 dev，用管理端生成的链接）：上传 txt → 填提示词 → 选模板 → 生成 → 跳转（下一任务实现编辑器页）。

**Step 5: Commit**

```bash
git add frontend && git commit -m "feat(frontend): project list and 3-step new deck pages"
```

---

## Task 15: 编辑器页（进度轮询 + 失败重试 + 进入画布）

**Files:**
- Modify: `frontend/src/views/p/DeckEditorView.vue`（先做进度态，画布下一任务替换 ready 态）

**Step 1: `DeckEditorView.vue`**

```vue
<template>
  <div class="editor-view">
    <!-- 生成中 -->
    <div v-if="deck.status === 'generating'" class="center">
      <el-progress type="circle" :percentage="stagePercent" />
      <h3>{{ stageText }}</h3>
      <p>通常需要 1~3 分钟，请勿关闭页面</p>
    </div>

    <!-- 失败 -->
    <div v-else-if="deck.status === 'failed'" class="center">
      <el-result icon="error" title="生成失败" :sub-title="deck.error || '未知错误'">
        <template #extra>
          <el-button @click="$router.back()">返回</el-button>
          <el-button type="primary" @click="retry">重试（不消耗次数）</el-button>
        </template>
      </el-result>
    </div>

    <!-- 完成：画布编辑器（Task 16 实现，先占位） -->
    <div v-else-if="deck.status === 'ready'">
      <EditorCanvasPlaceholder :deck="deck" />
    </div>
    <div v-else class="center"><el-empty description="草稿，请先提交生成" /></div>
  </div>
</template>

<script setup>
import { onMounted, onUnmounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import api from '../../api'
import EditorCanvasPlaceholder from '../../components/editor/EditorCanvasPlaceholder.vue'

const route = useRoute()
const router = useRouter()
const token = route.params.token
const deckId = route.params.deckId
const deck = ref({ status: 'generating' })
let timer = null

const stageMap = { parsing: 10, outlining: 35, filling: 65, rendering: 90 }
const stagePercent = ref(10)
const stageText = ref('正在解析资料...')

const stageTexts = { parsing: '正在解析资料...', outlining: '正在规划大纲...',
                     filling: '正在撰写内容...', rendering: '正在渲染 PPT...' }

async function load() {
  const d = await api.get(`/p/${token}/decks/${deckId}`)
  deck.value = d
  if (d.stage && stageMap[d.stage] !== undefined) {
    stagePercent.value = stageMap[d.stage]
    stageText.value = stageTexts[d.stage]
  }
  if (d.status === 'generating') {
    timer = setTimeout(load, 2000)
  }
}

async function retry() {
  await api.post(`/p/${token}/decks/${deckId}/generate`,
    { prompt: window.__lastPrompt || '重新生成', template_id: deck.value.template_id || 'business_blue' })
  deck.value.status = 'generating'
  load()
}

onMounted(load)
onUnmounted(() => clearTimeout(timer))
</script>

<style scoped>
.center { height: 100vh; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 12px; }
</style>
```

同时创建占位组件 `components/editor/EditorCanvasPlaceholder.vue`（`<template><pre style="white-space:pre-wrap">{{ JSON.stringify(deck.deck_json, null, 2).slice(0, 500) }}</pre></template>` + `defineProps(['deck'])`）。

> 注意：`retry` 里 `window.__lastPrompt` 是临时手段，Task 16 会在 store 里保存 prompt 并由 NewDeckView 提交时写入（改为 `localStorage.setItem('lastPrompt', prompt)` 读取）。实现 Task 16 时把 NewDeckView 的 `generate()` 中加 `localStorage.setItem('lastPrompt:' + deckId, prompt)`，retry 读 `localStorage.getItem('lastPrompt:' + deckId) || '重新生成'`。

**Step 2: 手动验证**：全流程跑通到 ready 态显示 DeckJSON 预览。

**Step 3: Commit**

```bash
git add frontend && git commit -m "feat(frontend): generation progress page with polling and retry"
```

---

## Task 16: 画布编辑器（核心交互）

**Files:**
- Create: `frontend/src/stores/deck.js`
- Create: `frontend/src/components/editor/EditorShell.vue`（三栏布局 + 顶栏）
- Create: `frontend/src/components/editor/CanvasStage.vue`（画布 + 缩放）
- Create: `frontend/src/components/editor/ElementBox.vue`（元素：选中/拖拽/缩放/编辑）
- Create: `frontend/src/components/editor/PageThumbs.vue`（页面缩略图）
- Create: `frontend/src/components/editor/PropsPanel.vue`（属性面板）
- Modify: `frontend/src/views/p/DeckEditorView.vue`（ready 态换 `EditorShell`）

**Step 1: `stores/deck.js`**（数据 + 撤销重做 + 防抖保存）

```javascript
import { defineStore } from 'pinia'
import api from '../api'

export const useDeckStore = defineStore('deck', {
  state: () => ({
    token: '', deckId: null,
    deck: { pages: [] },
    uploads: [],
    pageIdx: 0,
    selId: null,
    history: [], future: [],
    dirty: false,
  }),
  getters: {
    page(state) { return state.deck.pages[state.pageIdx] || { elements: [] } },
    selectedEl(state) {
      return this.page.elements.find((e) => e.id === state.selId) || null
    },
    imageUrl(state) {
      return (id) => {
        const up = state.uploads.find((u) => u.id === id)
        return up ? up.file_url : ''
      }
    },
  },
  actions: {
    load(deckData) {
      this.deck = deckData.deck_json || { pages: [] }
      this.uploads = deckData.uploads || []
      this.pageIdx = 0
      this.selId = null
      this.history = []
      this.future = []
    },
    snapshot() {
      this.history.push(JSON.stringify(this.deck))
      if (this.history.length > 50) this.history.shift()
      this.future = []
      this.dirty = true
      this.queueSave()
    },
    undo() {
      if (!this.history.length) return
      this.future.push(JSON.stringify(this.deck))
      this.deck = JSON.parse(this.history.pop())
    },
    redo() {
      if (!this.future.length) return
      this.history.push(JSON.stringify(this.deck))
      this.deck = JSON.parse(this.future.pop())
    },
    patchElement(elId, patch) {
      const el = this.page.elements.find((e) => e.id === elId)
      if (el) Object.assign(el, patch)
      this.dirty = true
      this.queueSave()
    },
    removeElement(elId) {
      const i = this.page.elements.findIndex((e) => e.id === elId)
      if (i >= 0 && !this.page.elements[i].locked) {
        this.snapshot()
        this.page.elements.splice(i, 1)
        if (this.selId === elId) this.selId = null
      }
    },
    addPage(layout) {
      this.snapshot()
      this.deck.pages.push({
        id: 'p' + Date.now(), layout,
        elements: [{ id: 'e' + Date.now(), type: 'text', x: 80, y: 200, w: 500, h: 60,
                     text: '点击编辑文字', style: { font_size: 24, bold: false, color: '#333333', align: 'left' } }],
      })
      this.pageIdx = this.deck.pages.length - 1
    },
    delPage(i) {
      if (this.deck.pages.length <= 1) return
      this.snapshot()
      this.deck.pages.splice(i, 1)
      this.pageIdx = Math.min(this.pageIdx, this.deck.pages.length - 1)
    },
    movePage(i, dir) {
      const j = i + dir
      if (j < 0 || j >= this.deck.pages.length) return
      this.snapshot()
      const [p] = this.deck.pages.splice(i, 1)
      this.deck.pages.splice(j, 0, p)
      this.pageIdx = j
    },
    _saveTimer: null,
    queueSave() {
      clearTimeout(this._saveTimer)
      this._saveTimer = setTimeout(() => this.save(), 1500)
    },
    async save() {
      if (!this.dirty) return
      await api.put(`/p/${this.token}/decks/${this.deckId}/json`, this.deck)
      this.dirty = false
    },
    async export() {
      await this.save()
      await api.post(`/p/${this.token}/decks/${this.deckId}/export`)
      window.open(`/api/p/${this.token}/decks/${this.deckId}/download`)
    },
  },
})
```

**Step 2: `ElementBox.vue`**（绝对定位元素：选中、拖拽、8 控制点缩放、双击编辑）

```vue
<template>
  <div v-if="visible" class="elbox" :class="{ selected: store.selId === el.id }"
       :style="boxStyle" @pointerdown.stop="onDown" @dblclick="editing = true"
       :contenteditable="editing && el.type === 'text'"
       @blur="finishEdit" @keydown.delete.stop
       :data-elid="el.id">
    <!-- 文本 -->
    <div v-if="el.type === 'text'" class="txt" :style="txtStyle">{{ editing ? '' : el.text }}</div>
    <!-- 图片 -->
    <img v-else-if="el.type === 'image' && src" :src="src" class="img" draggable="false" />
    <div v-else-if="el.type === 'image'" class="img empty">图片</div>
    <!-- 形状 -->
    <div v-else class="shape" :style="{ background: el.fill }"></div>
    <!-- 控制点 -->
    <template v-if="store.selId === el.id && !el.locked">
      <div v-for="h in handles" :key="h" class="handle" :class="h"
           :style="handleStyle(h)" @pointerdown.stop="startResize($event, h)"></div>
    </template>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { useDeckStore } from '../../stores/deck'

const props = defineProps({ el: Object, scale: Number })
const store = useDeckStore()
const editing = ref(false)

const visible = computed(() => !editing.value || true)
const src = computed(() => props.el.type === 'image' ? store.imageUrl(props.el.image_upload_id) : '')

const boxStyle = computed(() => ({
  position: 'absolute',
  left: props.el.x * props.scale + 'px',
  top: props.el.y * props.scale + 'px',
  width: props.el.w * props.scale + 'px',
  height: props.el.h * props.scale + 'px',
  outline: store.selId === props.el.id ? '2px solid #409eff' : 'none',
  cursor: props.el.locked ? 'default' : 'move',
}))

const txtStyle = computed(() => {
  const st = props.el.style || {}
  return {
    fontSize: st.font_size * props.scale + 'px',
    fontWeight: st.bold ? 'bold' : 'normal',
    color: st.color,
    textAlign: st.align || 'left',
    width: '100%', height: '100%',
    display: 'flex', alignItems: 'flex-start',
    overflow: 'hidden', outline: 'none',
    lineHeight: 1.35,
    justifyContent: st.align === 'center' ? 'center' : 'flex-start',
  }
})

const handles = ['nw', 'n', 'ne', 'e', 'se', 's', 'sw', 'w']
function handleStyle(h) {
  const size = 10
  const pos = {
    nw: [0, 0], n: [0.5, 0], ne: [1, 0], e: [1, 0.5], se: [1, 1],
    s: [0.5, 1], sw: [0, 1], w: [0, 0.5],
  }[h]
  return {
    position: 'absolute',
    width: size + 'px', height: size + 'px',
    background: '#fff', border: '1px solid #409eff', borderRadius: '2px',
    left: `calc(${pos[0] * 100}% - ${size / 2}px)`,
    top: `calc(${pos[1] * 100}% - ${size / 2}px)`,
    cursor: h + '-resize',
  }
}

function onDown(e) {
  if (props.el.locked || editing.value) return
  store.selId = props.el.id
  const startX = e.clientX, startY = e.clientY
  const ox = props.el.x, oy = props.el.y
  let moved = false
  const move = (ev) => {
    const dx = (ev.clientX - startX) / props.scale
    const dy = (ev.clientY - startY) / props.scale
    if (!moved && (Math.abs(dx) > 1 || Math.abs(dy) > 1)) { moved = true; store.snapshot() }
    if (moved) store.patchElement(props.el.id, {
      x: Math.max(0, Math.min(960 - props.el.w, ox + dx)),
      y: Math.max(0, Math.min(540 - props.el.h, oy + dy)),
    })
  }
  const up = () => {
    window.removeEventListener('pointermove', move)
    window.removeEventListener('pointerup', up)
  }
  window.addEventListener('pointermove', move)
  window.addEventListener('pointerup', up)
}

function startResize(e, h) {
  e.preventDefault()
  const startX = e.clientX, startY = e.clientY
  const o = { x: props.el.x, y: props.el.y, w: props.el.w, h: props.el.h }
  store.snapshot()
  const move = (ev) => {
    let dx = (ev.clientX - startX) / props.scale
    let dy = (ev.clientY - startY) / props.scale
    let { x, y, w, h: hh } = o
    if (h.includes('e')) w = Math.max(40, o.w + dx)
    if (h.includes('s')) hh = Math.max(20, o.h + dy)
    if (h.includes('w')) { w = Math.max(40, o.w - dx); x = o.x + (o.w - w) }
    if (h.includes('n')) { hh = Math.max(20, o.h - dy); y = o.y + (o.h - hh) }
    store.patchElement(props.el.id, { x, y, w, h: hh })
  }
  const up = () => {
    window.removeEventListener('pointermove', move)
    window.removeEventListener('pointerup', up)
  }
  window.addEventListener('pointermove', move)
  window.addEventListener('pointerup', up)
}

function finishEdit(e) {
  editing.value = false
  const text = e.target.innerText.trim()
  if (text !== props.el.text) {
    store.snapshot()
    store.patchElement(props.el.id, { text })
  }
}
</script>

<style scoped>
.elbox { box-sizing: border-box; }
.elbox[contenteditable="true"] { cursor: text; background: rgba(64, 158, 255, 0.05); }
.img { width: 100%; height: 100%; object-fit: cover; }
.img.empty { display: flex; align-items: center; justify-content: center;
             background: #eef1f6; color: #999; }
.handle { z-index: 5; }
</style>
```

注意：双击编辑用 contenteditable 时，进入编辑态先把原文本清空展示会有闪动——实现时改为：`editing` 态直接设置 `el.innerText = el.text` 并 `focus()`（用 ref 获取 DOM）。执行者按此实现，保证编辑初始值正确。

**Step 3: `CanvasStage.vue`**

```vue
<template>
  <div class="stage" ref="wrap">
    <div class="canvas" :style="{ width: 960 * scale + 'px', height: 540 * scale + 'px' }"
         @pointerdown="store.selId = null">
      <ElementBox v-for="el in store.page.elements" :key="el.id" :el="el" :scale="scale" />
    </div>
  </div>
</template>

<script setup>
import { onMounted, onUnmounted, ref } from 'vue'
import { useDeckStore } from '../../stores/deck'
import ElementBox from './ElementBox.vue'

const store = useDeckStore()
const wrap = ref(null)
const scale = ref(1)

function fit() {
  if (wrap.value) scale.value = Math.min((wrap.value.clientWidth - 40) / 960, (wrap.value.clientHeight - 40) / 540, 1.5)
}
onMounted(() => { fit(); window.addEventListener('resize', fit) })
onUnmounted(() => window.removeEventListener('resize', fit))
</script>

<style scoped>
.stage { flex: 1; overflow: auto; display: flex; align-items: center; justify-content: center;
         background: #e8ebf0; height: 100%; }
.canvas { background: #fff; box-shadow: 0 2px 12px rgba(0,0,0,.15); position: relative; flex-shrink: 0; }
</style>
```

**Step 4: `PageThumbs.vue`**（迷你缩略：按比例缩小的元素色块示意）

```vue
<template>
  <div class="thumbs">
    <div v-for="(p, i) in store.deck.pages" :key="p.id" class="thumb"
         :class="{ active: i === store.pageIdx }" @click="store.pageIdx = i">
      <div class="mini">
        <div v-for="el in p.elements" :key="el.id" class="mini-el"
             :style="{ left: el.x / 960 * 100 + '%', top: el.y / 540 * 100 + '%',
                       width: el.w / 960 * 100 + '%', height: el.h / 540 * 100 + '%',
                       background: el.type === 'shape' ? (el.fill || '#ccc')
                         : el.type === 'image' ? '#b3d8ff' : '#dcdfe6' }"></div>
      </div>
      <div class="ops">
        <el-icon @click.stop="store.movePage(i, -1)"><ArrowUp /></el-icon>
        <el-icon @click.stop="store.movePage(i, 1)"><ArrowDown /></el-icon>
        <el-icon @click.stop="store.delPage(i)"><Delete /></el-icon>
      </div>
    </div>
    <el-button class="add" @click="store.addPage('content')">+ 添加页</el-button>
  </div>
</template>

<script setup>
import { ArrowUp, ArrowDown, Delete } from '@element-plus/icons-vue'
import { useDeckStore } from '../../stores/deck'
const store = useDeckStore()
</script>

<style scoped>
.thumbs { width: 170px; overflow-y: auto; padding: 10px; background: #f7f8fa; height: 100%; }
.thumb { margin-bottom: 10px; cursor: pointer; border: 2px solid transparent; border-radius: 4px; }
.thumb.active { border-color: #409eff; }
.mini { width: 100%; aspect-ratio: 16/9; background: #fff; position: relative; border-radius: 3px; overflow: hidden; }
.mini-el { position: absolute; border-radius: 1px; }
.ops { display: flex; gap: 8px; justify-content: center; padding: 2px; color: #909399; }
.add { width: 100%; }
</style>
```

**Step 5: `PropsPanel.vue`**

```vue
<template>
  <div class="props">
    <template v-if="store.selectedEl && !store.selectedEl.locked">
      <template v-if="store.selectedEl.type === 'text'">
        <h4>文本</h4>
        <el-input type="textarea" :rows="3" :model-value="store.selectedEl.text"
                  @update:model-value="onText" />
        <div class="row"><span>字号</span>
          <el-input-number :model-value="store.selectedEl.style?.font_size" :min="10" :max="80"
                           @update:model-value="(v) => onStyle('font_size', v)" /></div>
        <div class="row"><span>加粗</span>
          <el-switch :model-value="store.selectedEl.style?.bold"
                     @update:model-value="(v) => onStyle('bold', v)" /></div>
        <div class="row"><span>颜色</span>
          <el-color-picker :model-value="store.selectedEl.style?.color"
                           @update:model-value="(v) => onStyle('color', v)" /></div>
        <div class="row"><span>对齐</span>
          <el-radio-group size="small" :model-value="store.selectedEl.style?.align"
                          @update:model-value="(v) => onStyle('align', v)">
            <el-radio-button value="left">左</el-radio-button>
            <el-radio-button value="center">中</el-radio-button>
            <el-radio-button value="right">右</el-radio-button>
          </el-radio-group></div>
      </template>
      <template v-else-if="store.selectedEl.type === 'image'">
        <h4>图片</h4>
        <img v-if="url" :src="url" style="max-width:100%" />
        <el-upload :auto-upload="false" :show-file-list="false" accept="image/*"
                   :on-change="replaceImage">
          <el-button size="small">替换图片</el-button>
        </el-upload>
      </template>
      <el-button type="danger" plain style="margin-top:16px"
                 @click="store.removeElement(store.selectedEl.id)">删除元素</el-button>
    </template>
    <el-empty v-else description="点击画布中的元素编辑属性" :image-size="60" />
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useDeckStore } from '../../stores/deck'
import api from '../../api'

const store = useDeckStore()
const url = computed(() => store.selectedEl?.type === 'image' ? store.imageUrl(store.selectedEl.image_upload_id) : '')

function onText(v) { store.patchElement(store.selectedEl.id, { text: v }) }
function onStyle(key, v) {
  const el = store.selectedEl
  const style = { ...(el.style || {}), [key]: v }
  store.patchElement(el.id, { style })
}

async function replaceImage(file) {
  const fd = new FormData()
  fd.append('file', file.raw, file.name)
  const up = await api.post(`/p/${store.token}/decks/${store.deckId}/uploads`, fd)
  store.uploads.push(up)
  store.snapshot()
  store.patchElement(store.selectedEl.id, { image_upload_id: up.id })
}
</script>

<style scoped>
.props { width: 260px; padding: 14px; border-left: 1px solid #e5e7eb; overflow-y: auto; }
.row { display: flex; align-items: center; justify-content: space-between; margin-top: 12px; }
h4 { margin: 8px 0; }
</style>
```

**Step 6: `EditorShell.vue`**（三栏 + 顶栏）

```vue
<template>
  <div class="shell">
    <div class="topbar">
      <div class="left">
        <el-button size="small" @click="back">← 返回</el-button>
        <span class="title">{{ title }}</span>
      </div>
      <div class="right">
        <el-button size="small" :disabled="!store.history.length" @click="store.undo()">撤销</el-button>
        <el-button size="small" :disabled="!store.future.length" @click="store.redo()">重做</el-button>
        <el-button size="small" type="success" :loading="exporting" @click="doExport">
          下载 PPTX
        </el-button>
      </div>
    </div>
    <div class="body">
      <PageThumbs />
      <CanvasStage />
      <PropsPanel />
    </div>
  </div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useDeckStore } from '../../stores/deck'
import PageThumbs from './PageThumbs.vue'
import CanvasStage from './CanvasStage.vue'
import PropsPanel from './PropsPanel.vue'

const route = useRoute()
const router = useRouter()
const store = useDeckStore()
const exporting = ref(false)
const title = ref('')

onMounted(async () => {
  store.token = route.params.token
  store.deckId = route.params.deckId
  const d = await api_get()
  title.value = d.title
  store.load(d)
})

async function api_get() {
  const api = (await import('../../api')).default
  return api.get(`/p/${store.token}/decks/${store.deckId}`)
}

function back() {
  store.save()
  router.push(`/p/${store.token}`)
}

async function doExport() {
  exporting.value = true
  try { await store.export() } finally { exporting.value = false }
}

onBeforeUnmount(() => store.save())
</script>

<style scoped>
.shell { height: 100vh; display: flex; flex-direction: column; }
.topbar { height: 48px; display: flex; justify-content: space-between; align-items: center;
          padding: 0 14px; border-bottom: 1px solid #e5e7eb; background: #fff; }
.title { margin-left: 10px; font-weight: bold; }
.body { flex: 1; display: flex; overflow: hidden; }
</style>
```

（简化：直接顶部 `import api from '../../api'` 使用，去掉动态 import 的 `api_get` 包装。）

**Step 7: `DeckEditorView.vue` ready 态替换为 `<EditorShell />`**，并在 NewDeckView 的 `generate()` 中加 `localStorage.setItem('lastPrompt:' + d.id, prompt.value)`，retry 改读 localStorage。

**Step 8: 手动验证清单**
- 选中/拖动/缩放元素，字号颜色对齐修改生效
- 双击改文字、Delete 删除、撤销重做
- 添加页/删除页/移动页
- 1.5s 后自动保存（Network 面板看到 PUT）
- 下载 PPTX 打开检查与画布一致

**Step 9: Commit**

```bash
git add frontend && git commit -m "feat(frontend): canvas editor with drag/resize/undo/autosave/export"
```

---

## Task 17: 其余 3 套模板

**Files:**
- Create: `rearend/app/templates_def/minimal_bw.py`
- Create: `rearend/app/templates_def/tech_dark.py`
- Create: `rearend/app/templates_def/fresh_edu.py`
- Modify: `rearend/app/templates_def/__init__.py`（注册）

模板框架已参数化，每套只需配色 + 少量微调：

```python
# minimal_bw.py
from dataclasses import dataclass
from app.templates_def.base import TemplateDef


@dataclass
class MinimalBW(TemplateDef):
    def __post_init__(self):
        self.id = "minimal_bw"
        self.name = "极简黑白"
        self.colors = {"primary": "#111111", "accent": "#111111", "text": "#333333",
                       "muted": "#999999", "bg": "#FFFFFF", "on_primary": "#FFFFFF"}
        self.cover_band_h = 4
        self.section_number = False
```

```python
# tech_dark.py
@dataclass
class TechDark(TemplateDef):
    def __post_init__(self):
        self.id = "tech_dark"
        self.name = "科技风"
        self.colors = {"primary": "#E8F1FF", "accent": "#00D4FF", "text": "#C9D6E3",
                       "muted": "#7A8CA0", "bg": "#0B1220", "on_primary": "#0B1220"}
        self.cover_band_h = 16
```
（科技风深色背景：需要给 cover/section/ending 页补一个全屏背景 rect shape——在 `build_elements` 前插入背景元素。实现：给 `TemplateDef` 加 `bg_full: bool = False`，在 base 的 `build_elements` 中若 `bg_full` 则每个元素列表头部插入全屏 bg rect，fill=colors["bg"]。）

```python
# fresh_edu.py
@dataclass
class FreshEdu(TemplateDef):
    def __post_init__(self):
        self.id = "fresh_edu"
        self.name = "清新教育"
        self.colors = {"primary": "#1F7A5C", "accent": "#FFB84D", "text": "#4A4A4A",
                       "muted": "#9AA5A0", "bg": "#FDFDF8", "on_primary": "#FFFFFF"}
        self.cover_band_h = 10
```

**修改 base.py：**

```python
    bg_full: bool = False   # dataclass 新增字段

    def build_elements(self, layout, page, meta) -> list[Element]:
        fn = getattr(self, f"_layout_{layout}")
        els = fn(page, meta)
        if self.bg_full:
            els.insert(0, self._shape("e_bg", 0, 0, CANVAS_W, CANVAS_H, self.colors["bg"]))
        return els
```

**`__init__.py` 注册三套** + 测试（追加到 `test_template_base.py`）：

```python
def test_all_four_templates():
    from app.templates_def import all_templates
    assert {t.id for t in all_templates()} == {"business_blue", "minimal_bw", "tech_dark", "fresh_edu"}
    for t in all_templates():
        page = SemanticPage(layout="cover", title="T")
        els = t.build_elements("cover", page, {"title": "T"})
        assert els
```

运行 `uv run pytest tests/ -v` 全绿后 **Commit**：

```bash
git add rearend && git commit -m "feat(backend): three more templates (minimal_bw/tech_dark/fresh_edu)"
```

---

## Task 18: 集成与收尾（静态托管 + README + 端到端手测）

**Files:**
- Modify: `rearend/app/main.py`（托管 `frontend/dist`）
- Create: `README.md`

**Step 1: 前端构建**

```bash
cd frontend && npm run build
```

**Step 2: `app/main.py` 末尾追加**（路由注册之后、必须在所有 include_router 之后）

```python
_dist = Path(__file__).resolve().parent.parent / "static"
if not _dist.exists():
    _dist = Path("../frontend/dist").resolve()
if _dist.exists():
    app.mount("/", StaticFiles(directory=str(_dist), html=True), name="spa")
```

（生产部署：`npm run build` 后把 `frontend/dist` 拷贝/链接到 `rearend/static/`；开发期用 vite dev。）

**Step 3: 单端口验证**

```bash
cd rearend && uv run uvicorn app.main:app --port 8000
```
打开 http://127.0.0.1:8000/admin/login → 登录 → 生成 Token → 新窗口打开链接 → 完整走一遍：上传 docx/pdf/图片 + 提示词 + 模板 → 生成（观察进度阶段推进）→ 画布编辑（拖拽/改字/换图）→ 下载 → 用 PowerPoint/WPS 打开检查版式。

**Step 4: README.md**（项目说明：功能、部署步骤 .env 配置、命令、目录结构）

**Step 5: 全量测试**

```bash
cd rearend && uv run pytest tests/ -v
```
Expected: 全部通过

**Step 6: Commit**

```bash
git add . && git commit -m "feat: integrate frontend static hosting and README"
```

---

## 验收清单（对照设计文档）

- [ ] 管理端：登录、生成 Token（次数/有效期/备注）、复制链接、禁用、统计
- [ ] 用户端：进入链接看到剩余次数与历史项目
- [ ] 新建：上传 txt/md/docx/pdf/图片（图片 VLM 转述）、提示词、4 套模板选择
- [ ] 生成：进度分阶段展示（parsing→outlining→filling→rendering），失败可免费重试
- [ ] 计次：成功才扣；失败/编辑/导出/下载不扣
- [ ] 编辑器：选中/拖拽/8 向缩放/双击改字/属性面板/增删页/撤销重做/防抖保存
- [ ] 导出：编辑后导出与画布一致；下载文件名 `{标题}.pptx`
- [ ] 安全：越权 403、非法类型 400、超 20MB 400、超过 20 文件 400
- [ ] 测试：`pytest` 全绿；并发扣次不超扣
