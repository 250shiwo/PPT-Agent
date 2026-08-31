"""OpenAI 兼容 LLM 客户端。

通过 .env 的 LLM_BASE_URL / LLM_API_KEY / LLM_MODEL 可切换任意兼容厂商
（DeepSeek / 智谱 GLM / Kimi 等），代码零改动。
LLM_TEMPERATURE 留空则不向 API 传 temperature（兼容只允许默认值的推理模型）。

两个核心能力：
    chat_json     —— 强制 JSON 输出 + Pydantic 校验 + 自动重试（最多 3 次）
    describe_image—— 视觉模型理解图片（用户上传的图片资料转文字描述）
"""

import base64
import json
from pathlib import Path
from typing import Callable

from openai import AsyncOpenAI

from app.config import settings

# 最大尝试次数：首次 + 2 次重试
MAX_ATTEMPTS = 3


class LLMError(Exception):
    """LLM 调用/输出不可恢复的失败。管线层捕获后标记任务 failed（不扣次）。"""


_client: AsyncOpenAI | None = None


def _get_client() -> AsyncOpenAI:
    """懒加载全局客户端（避免 import 时就读配置）。"""
    global _client
    if _client is None:
        _client = AsyncOpenAI(base_url=settings.llm_base_url, api_key=settings.llm_api_key)
    return _client


def _client_completions():
    """返回 completions 资源对象。

    独立成函数是给测试留的注入口：monkeypatch 本函数即可 mock 掉全部 LLM 调用。
    """
    return _get_client().chat.completions


async def chat_json(system: str, user: str, validator: Callable | None = None,
                    temperature: float | None = None) -> dict:
    """调用 LLM 并要求返回 JSON 对象。

    Args:
        system: 系统提示词（角色与输出规则）
        user:   用户内容（提示词 + 资料）
        validator: 可选的 Pydantic 校验函数（如 Outline.model_validate），
                   校验失败会带着错误信息重试，让模型自我修正
        temperature: 本调用显式指定温度；None 则用 .env 的 LLM_TEMPERATURE，
                     若配置也为空则不向 API 传该参数（部分推理模型只允许默认值）
    Returns:
        解析后的 dict（已通过 validator 校验）
    Raises:
        LLMError: 重试耗尽仍无法产出合法 JSON
    """
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]
    # 温度优先级：显式参数 > .env 配置；都为 None 则不传
    temp = temperature if temperature is not None else settings.llm_temperature
    last_err = ""
    for _ in range(MAX_ATTEMPTS):
        # 重试时把上次的错误追加进对话，模型能针对性修正
        msgs = messages if not last_err else messages + [
            {"role": "user",
             "content": f"你上次的输出不合规：{last_err}。请重新输出合法 JSON。"}
        ]
        kwargs = dict(
            model=settings.llm_model,
            response_format={"type": "json_object"},  # 强制 JSON 模式（主流厂商均支持）
            messages=msgs,
        )
        if temp is not None:
            kwargs["temperature"] = temp
        resp = await _client_completions().create(**kwargs)
        content = resp.choices[0].message.content or ""
        try:
            data = json.loads(content)
            if validator is not None:
                validator(data)  # Pydantic model_validate(dict)，失败抛 ValidationError
            return data
        except Exception as e:  # JSON 解析失败或模型校验失败
            last_err = str(e)[:300]  # 截断防止错误信息爆炸
    raise LLMError(f"LLM 输出校验失败：{last_err}")


async def describe_image(path: str, prompt: str = "请详细描述这张图片的内容，用于制作PPT。") -> str:
    """用视觉模型理解图片，返回文字描述。

    图片转 base64 内嵌进多模态消息（OpenAI 兼容格式）。
    模型选择：优先 VLM_MODEL，未配置则复用 LLM_MODEL（需其本身支持视觉输入）。
    """
    p = Path(path)
    ext = p.suffix.lower().lstrip(".")
    mime = {"png": "image/png", "jpg": "image/jpeg",
            "jpeg": "image/jpeg", "webp": "image/webp"}[ext]
    b64 = base64.b64encode(p.read_bytes()).decode()

    resp = await _get_client().chat.completions.create(
        model=settings.vlm_model or settings.llm_model,
        messages=[{
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
            ],
        }],
    )
    return resp.choices[0].message.content or ""
