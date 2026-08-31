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
