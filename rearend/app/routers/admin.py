"""管理端 API（/api/admin）：卖家自己用的后台。

全部接口（除登录外）都需要 JWT 鉴权（见 security.require_admin）。
"""

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models import Deck, GenJob, TokenRecord, Upload
from app.security import create_access_token, require_admin
from app.services import token_service as ts

router = APIRouter(prefix="/api/admin", tags=["admin"])


class LoginIn(BaseModel):
    """登录请求体。"""
    password: str


class TokenIn(BaseModel):
    """创建 Token 的请求体。"""
    max_uses: int = Field(ge=1, le=999)  # 可生成次数：1~999
    expires_days: int | None = Field(None, ge=1, le=3650)  # 有效期天数，None=永久
    note: str | None = Field(None, max_length=255)  # 备注（闲鱼订单号等）


@router.post("/login")
def login(body: LoginIn):
    """密码登录，成功返回 JWT。"""
    if body.password != settings.admin_password:
        raise HTTPException(401, "密码错误")
    return {"access_token": create_access_token()}


@router.post("/tokens", dependencies=[Depends(require_admin)])
def create_token(body: TokenIn, db: Session = Depends(get_db)):
    """签发新 Token，返回 token 串与拼接好的用户访问链接。"""
    rec = ts.issue_token(db, body.max_uses, body.expires_days, body.note)
    return {
        "id": rec.id,
        "token": rec.token,
        "max_uses": rec.max_uses,
        "used_count": rec.used_count,
        "note": rec.note,
        "disabled": rec.disabled,
        "link": f"/p/{rec.token}",  # 前端复制完整链接：{域名}/p/{token}
    }


@router.get("/tokens", dependencies=[Depends(require_admin)])
def list_tokens(page: int = 1, size: int = 20, db: Session = Depends(get_db)):
    """Token 列表（按创建时间倒序，分页）。"""
    q = db.query(TokenRecord).order_by(TokenRecord.id.desc())
    total = q.count()
    items = q.offset((page - 1) * size).limit(size).all()
    return {"total": total, "items": [{
        "id": t.id,
        "token": t.token,
        "max_uses": t.max_uses,
        "used_count": t.used_count,
        "expires_at": t.expires_at.isoformat() if t.expires_at else None,
        "note": t.note,
        "disabled": t.disabled,
        "created_at": t.created_at.isoformat(),
        "deck_count": len(t.decks),  # 名下项目数（一对多）
    } for t in items]}


@router.patch("/tokens/{tid}", dependencies=[Depends(require_admin)])
def toggle_token(tid: int, body: dict, db: Session = Depends(get_db)):
    """禁用/启用 Token（body: {"disabled": true/false}）。"""
    rec = db.get(TokenRecord, tid)
    if not rec:
        raise HTTPException(404, "not found")
    if "disabled" in body:
        rec.disabled = bool(body["disabled"])
    db.commit()
    return {"ok": True}


@router.delete("/tokens/{tid}", dependencies=[Depends(require_admin)])
def delete_token(tid: int, db: Session = Depends(get_db)):
    """删除 Token 及其名下全部数据（decks/gen_jobs/uploads 记录 + 磁盘文件）。

    ORM 关系上 Token→decks 没配级联（decks.token_id 非空，直接删会报外键错误），
    所以这里手动按顺序清理：job 记录 → 上传记录与文件 → pptx 文件 → deck → token。
    """
    rec = db.get(TokenRecord, tid)
    if not rec:
        raise HTTPException(404, "not found")

    decks = db.query(Deck).filter(Deck.token_id == tid).all()
    for deck in decks:
        # 删除生成任务记录
        db.query(GenJob).filter(GenJob.deck_id == deck.id).delete()
        # 删除上传记录 + 磁盘文件（文件不存在时忽略）
        for up in db.query(Upload).filter(Upload.deck_id == deck.id).all():
            Path(up.file_path).unlink(missing_ok=True)
            db.delete(up)
        # 删除已生成的 pptx 文件
        if deck.pptx_path:
            Path(deck.pptx_path).unlink(missing_ok=True)
        db.delete(deck)  # uploads 已配 cascade，但上面已手动删干净了

    db.delete(rec)
    db.commit()
    return {"ok": True}


@router.get("/stats", dependencies=[Depends(require_admin)])
def stats(db: Session = Depends(get_db)):
    """管理端首页统计卡片。"""
    return {
        "tokens_total": db.query(TokenRecord).count(),
        "decks_total": db.query(Deck).count(),
        "gen_success": db.query(GenJob).filter(GenJob.status == "success").count(),
        "gen_failed": db.query(GenJob).filter(GenJob.status == "failed").count(),
    }
