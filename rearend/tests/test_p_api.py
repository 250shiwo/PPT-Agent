"""用户端 API 测试：token 鉴权、上传、生成、轮询、编辑保存、越权防护。"""

import io
from unittest.mock import AsyncMock, patch

from app.models import Deck
from app.services import token_service as ts


def _png_bytes():
    """构造一张合法 PNG 的字节流。"""
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (50, 50), "red").save(buf, format="PNG")
    return buf.getvalue()


def test_templates_list(client):
    """公开接口：模板列表包含 business_blue。"""
    r = client.get("/api/templates")
    assert r.status_code == 200
    assert any(t["id"] == "business_blue" for t in r.json())


def test_bad_token_404(client):
    """不存在的 token 返回 404（链接无效）。"""
    assert client.get("/api/p/notexist").status_code == 404


def test_full_flow(client, db_session, tmp_path, monkeypatch):
    """完整用户流程：进链接 → 新建 → 上传 → 生成 → 轮询 → 保存编辑。"""
    # 上传/输出目录指向临时目录
    monkeypatch.setattr("app.routers.p.UPLOAD_ROOT", tmp_path)
    monkeypatch.setattr("app.routers.p.PPTX_ROOT", tmp_path)

    t = ts.issue_token(db_session, max_uses=2, note="x")

    # 1. token 信息：余量正确、可生成
    r = client.get(f"/api/p/{t.token}")
    assert r.status_code == 200
    assert r.json()["remaining"] == 2
    assert r.json()["can_generate"] is True

    # 2. 新建 deck
    r = client.post(f"/api/p/{t.token}/decks")
    assert r.status_code == 200
    deck_id = r.json()["id"]

    # 3. 上传 txt（同步解析文本）
    r = client.post(f"/api/p/{t.token}/decks/{deck_id}/uploads",
                    files={"file": ("资料.txt", io.BytesIO("内容".encode()), "text/plain")})
    assert r.status_code == 200
    assert r.json()["kind"] == "txt"

    # 3b. 非法扩展名被拒
    r = client.post(f"/api/p/{t.token}/decks/{deck_id}/uploads",
                    files={"file": ("a.exe", io.BytesIO(b"x"), "application/octet-stream")})
    assert r.status_code == 400

    # 3c. 上传图片（VLM mock 掉）
    with patch("app.routers.p.describe_image", new=AsyncMock(return_value="红色方块图")):
        r = client.post(f"/api/p/{t.token}/decks/{deck_id}/uploads",
                        files={"file": ("图.png", io.BytesIO(_png_bytes()), "image/png")})
    assert r.status_code == 200
    assert r.json()["kind"] == "image"

    # 4. 触发生成（管线 mock：真实管线已有独立测试）
    with patch("app.routers.p.run_generation", new=AsyncMock(return_value=None)):
        r = client.post(f"/api/p/{t.token}/decks/{deck_id}/generate",
                        json={"prompt": "AI分享", "template_id": "business_blue"})
    assert r.status_code == 200
    db_session.expire_all()
    deck = db_session.get(Deck, deck_id)
    assert deck.status == "generating"

    # 5. 轮询 deck 详情
    r = client.get(f"/api/p/{t.token}/decks/{deck_id}")
    assert r.status_code == 200
    assert "deck_json" in r.json()

    # 6. 保存编辑（免费，不校验余量）
    r = client.put(f"/api/p/{t.token}/decks/{deck_id}/json",
                   json={"version": 1, "template_id": "business_blue",
                         "pages": [{"id": "p1", "layout": "cover", "elements": []}]})
    assert r.status_code == 200


def test_upload_too_large_400(client, db_session, tmp_path, monkeypatch):
    """超过单文件大小上限 -> 400。"""
    monkeypatch.setattr("app.routers.p.UPLOAD_ROOT", tmp_path)
    monkeypatch.setattr("app.routers.p.MAX_BYTES", 10)
    t = ts.issue_token(db_session, max_uses=1)
    r = client.post(f"/api/p/{t.token}/decks")
    deck_id = r.json()["id"]

    r = client.post(f"/api/p/{t.token}/decks/{deck_id}/uploads",
                    files={"file": ("big.txt", io.BytesIO(b"x" * 64), "text/plain")})
    assert r.status_code == 400


def test_upload_too_many_files_400(client, db_session, tmp_path, monkeypatch):
    """超过每 deck 文件数上限 -> 400。"""
    monkeypatch.setattr("app.routers.p.UPLOAD_ROOT", tmp_path)
    monkeypatch.setattr("app.routers.p.MAX_FILES_PER_DECK", 0)
    t = ts.issue_token(db_session, max_uses=1)
    r = client.post(f"/api/p/{t.token}/decks")
    deck_id = r.json()["id"]

    r = client.post(f"/api/p/{t.token}/decks/{deck_id}/uploads",
                    files={"file": ("a.txt", io.BytesIO(b"hi"), "text/plain")})
    assert r.status_code == 400


def test_ownership_protection(client, db_session):
    """越权防护：别人的 deck 通过自己的 token 访问 -> 403。"""
    t1 = ts.issue_token(db_session, max_uses=1)
    t2 = ts.issue_token(db_session, max_uses=1)
    deck = Deck(token_id=t1.id)
    db_session.add(deck)
    db_session.commit()
    # t2 试图访问 t1 的 deck
    assert client.get(f"/api/p/{t2.token}/decks/{deck.id}").status_code == 403


def test_generate_requires_quota(client, db_session):
    """次数用完：不能新建 deck（403），但还能浏览历史。"""
    t = ts.issue_token(db_session, max_uses=1)
    t.used_count = 1
    db_session.commit()

    assert client.post(f"/api/p/{t.token}/decks").status_code == 403

    # 浏览与编辑不受余量限制（体验保障：买过的一直能看/能下载）
    r = client.get(f"/api/p/{t.token}")
    assert r.status_code == 200
    assert r.json()["can_generate"] is False
