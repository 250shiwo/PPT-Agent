"""ORM 数据模型（4 张表）。

表关系：
    tokens 1 ──── N decks 1 ──── N uploads
                    │
                    └──── N gen_jobs（失败重试会产生多条 job）

计次规则（核心业务约束，务必保持）：
    - Token 只有在 PPTX 渲染"成功"时才扣减次数（原子 UPDATE，见 services/token_service.py）
    - 生成失败不扣次；在线编辑、重新导出、下载均免费
    - 一个 Token 可以对应多个 deck 项目（每次成功生成 = 新项目 + 扣 1 次）
"""

from datetime import datetime

from sqlalchemy import JSON, BigInteger, Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

# 主键列类型：MySQL 下用 BIGINT；SQLite 下变体为 INTEGER。
# 原因：SQLite 只有 INTEGER PRIMARY KEY 才支持自增，BIGINT PRIMARY KEY 插入会报
# "NOT NULL constraint failed"，而测试用的是 SQLite 内存库，故需此兼容处理。
BigIntPK = BigInteger().with_variant(Integer, "sqlite")


class TokenRecord(Base):
    """签发给买家的令牌：一个 Token 可生成 max_uses 份 PPT。"""

    __tablename__ = "tokens"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    # 随机 urlsafe 字符串，买家通过 /p/{token} 链接访问，token 本身就是访问凭证
    token: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    max_uses: Mapped[int] = mapped_column(Integer, default=1)  # 可生成次数（卖家签发时设定）
    used_count: Mapped[int] = mapped_column(Integer, default=0)  # 已用次数（成功才 +1）
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)  # 过期时间，空=永久
    note: Mapped[str | None] = mapped_column(String(255), nullable=True)  # 备注（如闲鱼订单号）
    disabled: Mapped[bool] = mapped_column(Boolean, default=False)  # 卖家手动禁用开关
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    # 反向关系：该 Token 下的所有 PPT 项目
    # 注意：没有配置级联删除（删除 Token 时需在 service 层先清理 decks 及其磁盘文件，
    # 避免孤儿文件；见管理端删除接口的实现）
    decks: Mapped[list["Deck"]] = relationship(back_populates="token_rec")

    @property
    def remaining(self) -> int:
        """剩余可用次数（不会为负）。"""
        return max(0, self.max_uses - self.used_count)


class Deck(Base):
    """PPT 项目：既是项目本体（deck_json / pptx_path），也承载生成状态。

    状态流转：
        draft（刚创建，填资料中）→ generating（管线执行中）
        → ready（完成，可编辑/下载）或 failed（失败，可重试，不扣次）
    """

    __tablename__ = "decks"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    token_id: Mapped[int] = mapped_column(ForeignKey("tokens.id"), index=True)
    title: Mapped[str] = mapped_column(String(255), default="未命名")  # PPT 标题（LLM 产出）
    template_id: Mapped[str] = mapped_column(String(50), default="")  # 模板 id（如 business_blue）

    # 核心数据：DeckJSON（960x540 坐标系的页面与元素），画布编辑器与 pptx 导出共用
    deck_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # 最新导出的 pptx 文件路径（编辑后重新导出会覆盖）
    pptx_path: Mapped[str | None] = mapped_column(String(500), nullable=True)

    status: Mapped[str] = mapped_column(String(20), default="draft")  # draft/generating/ready/failed
    error: Mapped[str | None] = mapped_column(Text, nullable=True)  # 失败原因（展示给用户）

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    token_rec: Mapped[TokenRecord] = relationship(back_populates="decks")
    # 级联删除：删 deck 时一并删掉 uploads 记录（磁盘文件由接口层清理）
    uploads: Mapped[list["Upload"]] = relationship(
        back_populates="deck", cascade="all, delete-orphan")


class Upload(Base):
    """用户上传的资料文件。上传时即完成文本提取（图片走 VLM 转文字描述）。"""

    __tablename__ = "uploads"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    deck_id: Mapped[int] = mapped_column(ForeignKey("decks.id"), index=True)
    filename: Mapped[str] = mapped_column(String(255))  # 原始文件名（展示用）
    kind: Mapped[str] = mapped_column(String(10))  # txt/md/docx/pdf/image
    file_path: Mapped[str] = mapped_column(String(500))  # 磁盘保存路径
    # 提取出的文本内容（生成管线直接拿来喂 LLM；图片存视觉模型生成的描述）
    extracted_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    deck: Mapped[Deck] = relationship(back_populates="uploads")


class GenJob(Base):
    """生成任务记录：跟踪一次"提交生成"的执行过程与进度阶段。

    一个 deck 可能有多条 job（失败重试会新建），前端轮询 deck 详情时
    取最新一条的 stage 展示进度。
    """

    __tablename__ = "gen_jobs"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    deck_id: Mapped[int] = mapped_column(ForeignKey("decks.id"), index=True)
    token_id: Mapped[int] = mapped_column(BigInteger, index=True)

    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending/running/success/failed
    stage: Mapped[str] = mapped_column(String(20), default="")  # parsing/outlining/filling/rendering
    error: Mapped[str | None] = mapped_column(Text, nullable=True)  # 失败原因
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
