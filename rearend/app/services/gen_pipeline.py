"""生成管线：一次"提交生成"的完整执行流程（后台任务）。

四个阶段（对应前端进度条）：
    parsing    汇总上传资料全文（解析在上传时已完成，这里只是拼接）
    outlining  LLM 规划大纲（页面列表：版式 + 标题 + 要点提示）
    filling    LLM 分批并发填充每页详细内容（每批并发，避免长输出截断）
    rendering  版式引擎生成 DeckJSON -> python-pptx 渲染 -> 落盘

计次规则（核心）：只有 rendering 全部成功才扣减 Token；
任何阶段失败 -> job/deck 标记 failed + 错误信息，不扣次，用户可免费重试。
"""

import asyncio
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import settings
from app.db import SessionLocal
from app.models import Deck, GenJob, Upload
from app.schemas import DeckSemantic, Outline, SemanticPage
from app.services import llm, layout_engine, token_service
from app.services.pptx_renderer import render_deck

# pptx 输出目录（测试时会被 monkeypatch 替换）
PPTX_DIR = settings.pptx_dir
# 填充阶段单页 LLM 并发上限（防限流）
FILL_CONCURRENCY = 4

OUTLINE_SYSTEM = """你是资深PPT策划。根据用户提示词和资料，规划一份PPT。
输出JSON：{"title":"...","subtitle":"...","pages":[{"layout":"...","title":"...","hint":"..."}]}
规则：
1. layout 只能取：cover, toc, section, content, two_col, image_text, ending
2. 第一页必须是 cover；如有3个以上章节，第二页为 toc；每个章节前插入 section；最后一页 ending
3. 内容页在 content/two_col/image_text 之间合理搭配，image_text 仅当资料中确有图片时使用
4. 总页数默认 10-14 页（用户指定页数则遵守）
5. hint 用一句话说明该页要讲什么（30字内）"""

FILL_SYSTEM = """根据PPT大纲与资料，输出指定页面的详细内容JSON：
{"layout":"...","title":"...","bullets":["..."],"image_upload_id":null}
规则：bullets 每条不超过60字、不超过6条；title 不超过28字；语言与资料一致。"""


def _set_stage(db: Session, job: GenJob, deck: Deck, stage: str):
    """推进阶段：写库后前端轮询立刻能看到进度变化。"""
    job.stage = stage
    db.commit()


async def _fill_one(outline_user: str, page_dump: dict, uploads_info: list[dict]) -> dict:
    """填充单页内容（并发调用的单元）。"""
    user = outline_user + f"\n\n请输出这一页的详细内容：{page_dump}"
    if uploads_info:
        user += f"\n\n可用图片(仅 image_text 页可引用)：{uploads_info}"
    return await llm.chat_json(FILL_SYSTEM, user, validator=SemanticPage.model_validate)


async def run_generation(job_id: int, deck_id: int, prompt: str, template_id: str):
    """管线入口（由 FastAPI BackgroundTasks 调度）。

    注意：内部新建独立会话（后台任务不能用请求级会话，请求结束就关了）。
    """
    db: Session = SessionLocal()
    try:
        job = db.get(GenJob, job_id)
        deck = db.get(Deck, deck_id)
        if not job or not deck:
            return
        job.status, job.stage = "running", "parsing"
        db.commit()

        # ---------- ① parsing：拼接资料全文 ----------
        uploads = db.query(Upload).filter(Upload.deck_id == deck.id).all()
        material = "\n\n".join(
            f"【{u.filename}】\n{u.extracted_text or ''}".strip() for u in uploads
        ) or "（用户未上传资料）"
        # 可供 image_text 页引用的图片清单
        uploads_info = [{"id": u.id, "filename": u.filename}
                        for u in uploads if u.kind == "image"]

        # ---------- ② outlining：LLM 规划大纲 ----------
        _set_stage(db, job, deck, "outlining")
        outline_user = f"用户提示词：{prompt}\n\n参考资料：\n{material}"
        outline_data = await llm.chat_json(
            OUTLINE_SYSTEM, outline_user, validator=Outline.model_validate)
        outline = Outline.model_validate(outline_data)

        # ---------- ③ filling：分页并发填充 ----------
        _set_stage(db, job, deck, "filling")
        sem = asyncio.Semaphore(FILL_CONCURRENCY)

        async def fill_with_sem(pg):
            async with sem:
                return await _fill_one(outline_user, pg.model_dump(), uploads_info)

        results = await asyncio.gather(*[fill_with_sem(pg) for pg in outline.pages])
        pages = [SemanticPage.model_validate(r) for r in results]
        semantic = DeckSemantic(title=outline.title, subtitle=outline.subtitle, pages=pages)

        # ---------- ④ rendering：版式引擎 + pptx ----------
        _set_stage(db, job, deck, "rendering")
        deck_json = layout_engine.semantic_to_deck(semantic, template_id)

        # 过滤 LLM 幻觉出的无效图片引用（不存在的 upload_id）：
        # 删掉引用无效的图片元素，image_text 页随之降级为 content
        uid2path = {u.id: u.file_path for u in uploads}
        for pg in deck_json.pages:
            has_invalid = False
            for el in pg.elements:
                if el.type == "image" and el.image_upload_id not in uid2path:
                    has_invalid = True
            if has_invalid:
                pg.elements = [el for el in pg.elements
                               if not (el.type == "image"
                                       and el.image_upload_id not in uid2path)]
                if pg.layout == "image_text":
                    pg.layout = "content"

        out_dir = Path(PPTX_DIR)
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / f"deck_{deck.id}.pptx"
        render_deck(deck_json, str(out_path),
                    resolve_image=lambda uid: uid2path.get(uid, ""))

        # ---------- 成功：更新 deck + 原子扣次 ----------
        deck.title = outline.title or deck.title
        deck.template_id = template_id
        deck.deck_json = deck_json.model_dump()
        deck.pptx_path = str(out_path)
        deck.status, deck.error = "ready", None
        job.status, job.error = "success", None
        db.commit()
        # 扣次放在最后：任何前置失败都不会走到这里
        token_service.consume(db, deck.token_id)

    except Exception as e:
        # ---------- 失败：标记错误，绝不扣次 ----------
        db.rollback()
        job = db.get(GenJob, job_id)
        deck = db.get(Deck, deck_id)
        if job:
            job.status, job.error = "failed", str(e)[:500]
        if deck:
            deck.status, deck.error = "failed", str(e)[:500]
        db.commit()
    finally:
        db.close()
