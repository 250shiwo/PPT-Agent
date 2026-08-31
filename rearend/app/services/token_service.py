"""Token 服务：签发、查询、有效性判断、原子扣次。

计次安全是这个项目的商业核心（按次卖钱），扣次必须原子化：
    UPDATE tokens SET used_count = used_count + 1
    WHERE id = ? AND used_count < max_uses
条件更新由数据库行锁保证串行执行，任何并发下都不会超扣。
"""

import secrets
from datetime import datetime, timedelta

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models import TokenRecord


def issue_token(db: Session, max_uses: int, expires_days: int | None = None,
                note: str | None = None) -> TokenRecord:
    """签发一个新 Token。

    Args:
        max_uses: 可生成 PPT 的次数（卖家设定，如买单次=1）
        expires_days: 有效期天数，None 表示永久有效
        note: 备注（如闲鱼订单号，方便售后对账）
    """
    rec = TokenRecord(
        token=secrets.token_urlsafe(18),  # 24 字符左右的 URL 安全随机串
        max_uses=max_uses,
        expires_at=datetime.utcnow() + timedelta(days=expires_days) if expires_days else None,
        note=note,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec


def get_by_token(db: Session, token: str) -> TokenRecord | None:
    """按 token 字符串查记录（用户端链接访问的入口）。"""
    return db.query(TokenRecord).filter(TokenRecord.token == token).first()


def is_valid(t: TokenRecord) -> bool:
    """判断 Token 是否可以"发起新生成"。

    注意区分两个概念：
    - is_valid（本函数）：能否新建 deck / 触发生成 → 需要余量
    - 存在且未禁用：能否浏览历史项目、编辑、下载 → 不需要余量
    """
    if t.disabled:
        return False
    if t.expires_at and t.expires_at < datetime.utcnow():
        return False
    return t.used_count < t.max_uses


def consume(db: Session, token_id: int) -> bool:
    """扣减一次使用次数（仅在 PPTX 渲染成功后调用）。

    原子操作：WHERE 条件保证只在还有余量时才 +1。
    返回 False 说明并发下被别人先扣完了（本轮生成作废处理）。
    """
    res = db.execute(
        update(TokenRecord)
        .where(TokenRecord.id == token_id, TokenRecord.used_count < TokenRecord.max_uses)
        .values(used_count=TokenRecord.used_count + 1)
    )
    db.commit()
    return res.rowcount == 1
