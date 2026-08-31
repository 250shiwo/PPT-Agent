from datetime import datetime

from sqlalchemy import JSON, BigInteger, Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

# MySQL 用 BIGINT；SQLite 用 INTEGER（仅 INTEGER PRIMARY KEY 才能自增）
BigIntPK = BigInteger().with_variant(Integer, "sqlite")


class TokenRecord(Base):
    __tablename__ = "tokens"
    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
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
    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    token_id: Mapped[int] = mapped_column(ForeignKey("tokens.id"), index=True)
    title: Mapped[str] = mapped_column(String(255), default="未命名")
    template_id: Mapped[str] = mapped_column(String(50), default="")
    deck_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    pptx_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="draft")
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    token_rec: Mapped[TokenRecord] = relationship(back_populates="decks")
    uploads: Mapped[list["Upload"]] = relationship(back_populates="deck", cascade="all, delete-orphan")


class Upload(Base):
    __tablename__ = "uploads"
    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    deck_id: Mapped[int] = mapped_column(ForeignKey("decks.id"), index=True)
    filename: Mapped[str] = mapped_column(String(255))
    kind: Mapped[str] = mapped_column(String(10))
    file_path: Mapped[str] = mapped_column(String(500))
    extracted_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    deck: Mapped[Deck] = relationship(back_populates="uploads")


class GenJob(Base):
    __tablename__ = "gen_jobs"
    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    deck_id: Mapped[int] = mapped_column(ForeignKey("decks.id"), index=True)
    token_id: Mapped[int] = mapped_column(BigInteger, index=True)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    stage: Mapped[str] = mapped_column(String(20), default="")
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
