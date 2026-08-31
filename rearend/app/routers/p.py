"""用户端 API（/api/p/{token}）：买家通过链接使用的一组接口。

鉴权模型：token 即凭证（URL 携带），分两个层级：
    - 存在且未禁用：可浏览历史项目、编辑、下载（买过的一直能用）
    - is_valid（还有余量）：才能新建 deck / 触发生成

安全边界：
    - 归属校验：所有 deck 操作验证 deck.token_id 与 URL token 匹配（防越权）
    - 上传限制：扩展名白名单 + 单文件大小上限 + 每 deck 文件数上限
"""

import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models import Deck, GenJob, TokenRecord, Upload
from app.schemas import DeckJSON
from app.services import token_service as ts
from app.services.gen_pipeline import run_generation
from app.services.llm import describe_image
from app.services.parsing import MAX_FILES_PER_DECK, detect_kind, extract_text
from app.services.pptx_renderer import render_deck

router = APIRouter(prefix="/api/p", tags=["p"])

# 上传文件与 pptx 输出根目录（测试时可替换）
UPLOAD_ROOT = Path(settings.upload_dir)
PPTX_ROOT = Path(settings.pptx_dir)
MAX_BYTES = settings.max_upload_mb * 1024 * 1024


def _get_token(token: str, db: Session) -> TokenRecord:
    """校验 token 存在且未禁用（不过期判断——过期仍可看历史）。"""
    rec = ts.get_by_token(db, token)
    if not rec or rec.disabled:
        raise HTTPException(404, "链接无效")
    return rec


def _get_deck(deck_id: int, rec: TokenRecord, db: Session) -> Deck:
    """取 deck 并校验归属（防越权访问他人项目）。"""
    deck = db.get(Deck, deck_id)
    if not deck or deck.token_id != rec.id:
        raise HTTPException(403, "无权访问该项目")
    return deck


@router.get("/{token}")
def token_info(token: str, db: Session = Depends(get_db)):
    """进入链接后的首页数据：余量信息 + 历史项目列表。"""
    rec = _get_token(token, db)
    decks = db.query(Deck).filter(Deck.token_id == rec.id).order_by(Deck.id.desc()).all()
    return {
        "remaining": rec.remaining,
        "max_uses": rec.max_uses,
        "can_generate": ts.is_valid(rec),  # 有余量才能新建/生成
        "decks": [{
            "id": d.id, "title": d.title, "status": d.status,
            "template_id": d.template_id,
            "created_at": d.created_at.isoformat(),
        } for d in decks],
    }


@router.post("/{token}/decks")
def create_deck(token: str, db: Session = Depends(get_db)):
    """新建草稿项目（消耗余量的前提动作，本身不扣次）。"""
    rec = _get_token(token, db)
    if not ts.is_valid(rec):
        raise HTTPException(403, "生成次数已用完或已过期")
    deck = Deck(token_id=rec.id)
    db.add(deck)
    db.commit()
    db.refresh(deck)
    return {"id": deck.id}


@router.post("/{token}/decks/{deck_id}/uploads")
async def upload_file(token: str, deck_id: int, file: UploadFile,
                      db: Session = Depends(get_db)):
    """上传一份资料：保存文件 + 立即解析（文本提取 / 图片 VLM 转述）。"""
    rec = _get_token(token, db)
    deck = _get_deck(deck_id, rec, db)

    # 三个限制：数量、类型、大小
    count = db.query(Upload).filter(Upload.deck_id == deck.id).count()
    if count >= MAX_FILES_PER_DECK:
        raise HTTPException(400, f"最多上传{MAX_FILES_PER_DECK}个文件")
    kind = detect_kind(file.filename or "")
    if not kind:
        raise HTTPException(400, "不支持的文件类型")
    data = await file.read()
    if len(data) > MAX_BYTES:
        raise HTTPException(400, f"文件超过{settings.max_upload_mb}MB")

    # 存盘：uploads/{deck_id}/{随机前缀}_{原文件名}（随机前缀防重名覆盖）
    ddir = UPLOAD_ROOT / str(deck.id)
    ddir.mkdir(parents=True, exist_ok=True)
    fname = f"{uuid.uuid4().hex[:12]}_{Path(file.filename).name}"
    fpath = ddir / fname
    fpath.write_bytes(data)

    # 立即解析：图片走视觉模型（慢一点但上传时完成，生成阶段零等待）
    if kind == "image":
        try:
            text = await describe_image(str(fpath))
        except Exception:
            text = "（图片解析失败）"
    else:
        try:
            text = extract_text(str(fpath), kind)
        except Exception:
            text = "（文件解析失败）"

    up = Upload(deck_id=deck.id, filename=file.filename, kind=kind,
                file_path=str(fpath), extracted_text=text)
    db.add(up)
    db.commit()
    db.refresh(up)
    return {"id": up.id, "filename": up.filename, "kind": kind,
            "file_url": f"/uploads/{deck.id}/{fname}"}


class GenerateIn(BaseModel):
    """提交生成的请求体。"""
    prompt: str  # 用户提示词
    template_id: str  # 选择的模板


@router.post("/{token}/decks/{deck_id}/generate")
def generate(token: str, deck_id: int, body: GenerateIn,
             background: BackgroundTasks, db: Session = Depends(get_db)):
    """触发生成：创建 job + 调度后台任务，立即返回（前端转轮询）。"""
    rec = _get_token(token, db)
    deck = _get_deck(deck_id, rec, db)
    if not ts.is_valid(rec):
        raise HTTPException(403, "生成次数已用完或已过期")
    if deck.status not in ("draft", "failed"):
        raise HTTPException(400, "当前状态不可生成")
    if not body.prompt.strip():
        raise HTTPException(400, "提示词不能为空")

    job = GenJob(deck_id=deck.id, token_id=rec.id, status="pending")
    deck.status, deck.error = "generating", None
    db.add(job)
    db.commit()
    db.refresh(job)

    # 后台任务执行管线（独立会话，见 gen_pipeline）
    background.add_task(run_generation, job.id, deck.id, body.prompt, body.template_id)
    return {"job_id": job.id}


@router.get("/{token}/decks/{deck_id}")
def deck_detail(token: str, deck_id: int, db: Session = Depends(get_db)):
    """deck 详情：前端 2 秒轮询此接口拿进度/内容。"""
    rec = _get_token(token, db)
    deck = _get_deck(deck_id, rec, db)
    job = (db.query(GenJob).filter(GenJob.deck_id == deck.id)
           .order_by(GenJob.id.desc()).first())
    uploads = [{
        "id": u.id, "filename": u.filename, "kind": u.kind,
        "file_url": f"/uploads/{deck.id}/{Path(u.file_path).name}",
    } for u in deck.uploads]
    return {
        "id": deck.id,
        "title": deck.title,
        "status": deck.status,          # generating/ready/failed/draft
        "stage": job.stage if job else "",  # 进度阶段（前端进度条）
        "error": deck.error,            # 失败原因展示
        "template_id": deck.template_id,
        "deck_json": deck.deck_json,    # 画布编辑器的数据
        "has_pptx": bool(deck.pptx_path),
        "uploads": uploads,             # 图片元素 URL 映射用
        "remaining": rec.remaining,
    }


@router.put("/{token}/decks/{deck_id}/json")
def save_json(token: str, deck_id: int, body: dict, db: Session = Depends(get_db)):
    """保存画布编辑结果（免费、不限次、不需要余量）。"""
    rec = _get_token(token, db)
    deck = _get_deck(deck_id, rec, db)
    try:
        # 先校验结构合法再入库，防止前端 bug 存坏数据
        DeckJSON.model_validate(body)
    except Exception as e:
        raise HTTPException(400, f"数据格式错误：{e}")
    deck.deck_json = body
    db.commit()
    return {"ok": True}


@router.post("/{token}/decks/{deck_id}/export")
def export(token: str, deck_id: int, db: Session = Depends(get_db)):
    """按当前 deck_json 重新渲染 pptx（编辑后导出，免费）。"""
    rec = _get_token(token, db)
    deck = _get_deck(deck_id, rec, db)
    if not deck.deck_json or deck.status != "ready":
        raise HTTPException(400, "尚未生成完成")

    deck_json = DeckJSON.model_validate(deck.deck_json)
    uid2path = {u.id: u.file_path for u in deck.uploads}
    out_dir = Path(PPTX_ROOT)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"deck_{deck.id}.pptx"
    render_deck(deck_json, str(out_path), resolve_image=lambda uid: uid2path.get(uid, ""))

    deck.pptx_path = str(out_path)
    db.commit()
    return {"ok": True}


@router.get("/{token}/decks/{deck_id}/download")
def download(token: str, deck_id: int, db: Session = Depends(get_db)):
    """下载 pptx（不限次数）。"""
    rec = _get_token(token, db)
    deck = _get_deck(deck_id, rec, db)
    if not deck.pptx_path or not Path(deck.pptx_path).exists():
        raise HTTPException(404, "文件不存在，请先导出")
    # 文件名用 deck 标题（FileResponse 自动处理中文文件名的 RFC 编码）
    return FileResponse(deck.pptx_path, filename=f"{deck.title}.pptx")


@router.delete("/{token}/decks/{deck_id}")
def delete_deck(token: str, deck_id: int, db: Session = Depends(get_db)):
    """删除项目：清理数据库记录 + 磁盘文件（uploads/pptx）。"""
    rec = _get_token(token, db)
    deck = _get_deck(deck_id, rec, db)

    if deck.pptx_path:
        Path(deck.pptx_path).unlink(missing_ok=True)
    for u in deck.uploads:
        Path(u.file_path).unlink(missing_ok=True)
    db.query(GenJob).filter(GenJob.deck_id == deck.id).delete()
    db.delete(deck)  # uploads 配了级联删除
    db.commit()
    return {"ok": True}
