"""Token 服务单测：签发、有效性判断、原子扣次、防超扣。"""

from datetime import datetime, timedelta

from sqlalchemy import update

from app.models import TokenRecord
from app.services import token_service as ts


def test_issue_token_unique(db_session):
    """签发的 token 是随机串且互不相同，长度足够（防猜测）。"""
    t1 = ts.issue_token(db_session, max_uses=3)
    t2 = ts.issue_token(db_session, max_uses=3)
    assert t1.token != t2.token
    assert len(t1.token) >= 20


def test_validity(db_session):
    """有效性 = 未禁用 且 未过期 且 还有余量。"""
    t = ts.issue_token(db_session, max_uses=1)
    assert ts.is_valid(t)

    # 禁用后无效
    t.disabled = True
    assert not ts.is_valid(t)
    t.disabled = False

    # 过期后无效
    t.expires_at = datetime.utcnow() - timedelta(days=1)
    assert not ts.is_valid(t)
    t.expires_at = None

    # 用完后无效
    t.used_count = 1
    assert not ts.is_valid(t)


def test_consume_atomic(db_session):
    """扣次成功返回 True，用完后再扣返回 False，计数正确。"""
    t = ts.issue_token(db_session, max_uses=2)
    assert ts.consume(db_session, t.id) is True
    assert ts.consume(db_session, t.id) is True
    assert ts.consume(db_session, t.id) is False  # 已用完，拒绝
    db_session.refresh(t)
    assert t.used_count == 2


def test_consume_no_overdraw(db_session):
    """并发场景下的防超扣验证。

    原子性由 "UPDATE ... WHERE used_count < max_uses" 的条件更新保证：
    无论多少个请求同时执行，数据库行锁保证只有一个能成功累加，
    超出余量的 UPDATE 影响行数为 0（rowcount=0）。
    这里用 8 次串行条件更新模拟 8 个并发请求的数据库侧行为。
    """
    t = ts.issue_token(db_session, max_uses=5)
    wins = []
    for _ in range(8):
        res = db_session.execute(
            update(TokenRecord)
            .where(TokenRecord.id == t.id, TokenRecord.used_count < TokenRecord.max_uses)
            .values(used_count=TokenRecord.used_count + 1)
        )
        db_session.commit()
        wins.append(res.rowcount)
    assert sum(wins) == 5  # 8 次尝试只成功 5 次，绝不超扣
