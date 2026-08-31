"""管理端 API 测试：登录鉴权、Token 增删改查、统计。"""

import time

import jwt as pyjwt

from app.config import settings
from app.services import token_service as ts


def auth_headers():
    """直接用 JWT_SECRET 造一个合法管理端令牌（绕过登录接口）。"""
    return {"Authorization": "Bearer " + pyjwt.encode(
        {"sub": "admin", "exp": time.time() + 3600}, settings.jwt_secret, algorithm="HS256")}


def test_login(client):
    """正确密码换到 JWT，错误密码 401。"""
    r = client.post("/api/admin/login", json={"password": settings.admin_password})
    assert r.status_code == 200
    assert "access_token" in r.json()

    r = client.post("/api/admin/login", json={"password": "wrong"})
    assert r.status_code == 401


def test_tokens_crud_flow(client, db_session):
    """Token 完整生命周期：创建 → 列表 → 禁用 → 统计 → 删除。"""
    h = auth_headers()

    # 未带 JWT 访问受保护接口 → 401
    assert client.get("/api/admin/tokens").status_code == 401

    # 创建：返回 token 与拼接好的链接
    r = client.post("/api/admin/tokens", json={"max_uses": 3, "note": "闲鱼订单A"}, headers=h)
    assert r.status_code == 200
    data = r.json()
    assert data["max_uses"] == 3
    assert data["link"].endswith(data["token"])

    # 列表：能看到刚创建的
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


def test_delete_token_cascades_decks(client, db_session):
    """删除 Token 时连带删除其名下 decks/uploads/gen_jobs 记录（防外键约束报错）。"""
    h = auth_headers()
    from app.models import Deck, GenJob, Upload

    t = ts.issue_token(db_session, max_uses=1)
    deck = Deck(token_id=t.id, title="d", status="ready")
    db_session.add(deck)
    db_session.commit()
    db_session.add(Upload(deck_id=deck.id, filename="a.txt", kind="txt", file_path="x"))
    db_session.add(GenJob(deck_id=deck.id, token_id=t.id))
    db_session.commit()

    assert client.delete(f"/api/admin/tokens/{t.id}", headers=h).status_code == 200
    assert db_session.query(Deck).count() == 0
    assert db_session.query(Upload).count() == 0
    assert db_session.query(GenJob).count() == 0
