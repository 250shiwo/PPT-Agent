"""骨架冒烟测试：健康检查接口 + 4 张表能正常建表写入。"""

from app.models import Deck, GenJob, TokenRecord, Upload


def test_health(client):
    """GET /api/health 返回 {"ok": true}。"""
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"ok": True}


def test_tables_created(db_session):
    """四张表都能插入并提交成功（隐式验证建表与字段定义无误）。"""
    db_session.add(TokenRecord(token="t1", max_uses=3))
    db_session.add(Deck(token_id=1, title="d"))
    db_session.add(Upload(deck_id=1, filename="a.txt", kind="txt", file_path="x"))
    db_session.add(GenJob(deck_id=1, token_id=1))
    db_session.commit()

    assert db_session.query(TokenRecord).count() == 1
    assert db_session.query(Deck).count() == 1
    assert db_session.query(Upload).count() == 1
    assert db_session.query(GenJob).count() == 1

    # 关系往返：token 能查到名下的 deck 列表
    t = db_session.query(TokenRecord).first()
    assert len(t.decks) == 1
