"""生成管线测试：LLM 全部 mock，验证四阶段流转与计次规则。

核心验证点：
    1. 成功路径：draft 素材 -> 大纲 -> 填充 -> DeckJSON -> pptx，Token 扣 1 次
    2. 失败路径：LLM 挂掉 -> job/deck 标记 failed，Token 不扣
"""

import json

import pytest

import app.services.llm as llm_mod
from app.models import Deck, GenJob, Upload
from app.services import token_service as ts
from app.services.gen_pipeline import run_generation

# mock 的 LLM 大纲响应（3 页：封面/内容/结尾）
OUTLINE = {
    "title": "AI 分享", "subtitle": "2026",
    "pages": [
        {"layout": "cover", "title": "AI 分享", "hint": ""},
        {"layout": "content", "title": "市场", "hint": "讲市场"},
        {"layout": "ending", "title": "谢谢", "hint": ""},
    ],
}

# mock 的 LLM 单页填充响应
FILL = {"layout": "content", "title": "市场", "bullets": ["增速快", "需求大"]}


class FakeCompletions:
    """按 user 内容区分大纲/填充请求，返回对应 mock JSON。"""

    async def create(self, **kw):
        class R: pass
        class C: pass
        class M: pass
        r, c, m = R(), C(), M()
        user = kw["messages"][-1]["content"]
        m.content = json.dumps(OUTLINE if "详细内容" not in user else FILL)
        c.message = m
        r.choices = [c]
        return r


@pytest.fixture
def deck_env(db_engine, db_session, tmp_path, monkeypatch):
    """搭好管线运行所需的全部环境（mock LLM + 测试库会话 + 临时输出目录）。"""
    from sqlalchemy.orm import sessionmaker

    Testing = sessionmaker(bind=db_engine, autoflush=False)

    # mock LLM 调用（不发真实请求）
    monkeypatch.setattr(llm_mod, "_client_completions", lambda: FakeCompletions())
    # 管线内部新建的会话也走测试内存库（默认会连生产 MySQL）
    monkeypatch.setattr("app.services.gen_pipeline.SessionLocal", Testing)
    # pptx 输出到临时目录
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


def _run(db, deck, job):
    """同步驱动管线（生产中由 FastAPI BackgroundTasks 调度）。"""
    import asyncio
    asyncio.run(run_generation(job.id, deck.id, prompt="做一份AI分享PPT",
                               template_id="business_blue"))


def test_pipeline_success(db_session, deck_env):
    """成功路径：deck ready、job success、deck_json 生成、pptx 落盘、Token 扣 1 次。"""
    db, t, deck, job = deck_env
    _run(db, deck, job)

    db.refresh(deck)
    db.refresh(job)
    db.refresh(t)

    assert deck.status == "ready"
    assert job.status == "success"
    assert job.stage == "rendering"
    assert deck.deck_json and len(deck.deck_json["pages"]) == 3
    assert deck.pptx_path and deck.pptx_path.endswith(".pptx")
    assert t.used_count == 1  # 成功才扣次


def test_pipeline_llm_fail_no_consume(db_session, deck_env, monkeypatch):
    """LLM 挂掉：任务失败、deck failed 带错误信息、Token 一分不扣。"""

    async def boom(**kw):
        raise llm_mod.LLMError("api down")

    monkeypatch.setattr(llm_mod, "chat_json", boom)
    db, t, deck, job = deck_env
    _run(db, deck, job)

    db.refresh(deck)
    db.refresh(job)
    db.refresh(t)

    assert deck.status == "failed"
    assert job.status == "failed"
    assert deck.error  # 错误信息落库，前端展示
    assert t.used_count == 0  # 失败不扣
