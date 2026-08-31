"""LLM 客户端测试：全部 mock，不发起真实网络请求。

验证点：
- JSON 输出解析
- 输出非法 JSON 时自动重试
- Pydantic validator 校验失败时带错误信息重试
- 重试耗尽抛 LLMError
"""

import pytest

from app.services import llm

# 本文件所有测试都是异步函数，统一标记 anyio（后端在 conftest 中指定为 asyncio）
pytestmark = pytest.mark.anyio


class FakeCompletions:
    """假的单例 completions 对象：按预设队列依次返回内容。"""

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []  # 记录每次调用的参数，便于断言重试次数

    async def create(self, **kwargs):
        self.calls.append(kwargs)

        class Msg:  # noqa: 模拟 openai 返回结构
            pass

        class Choice:
            pass

        m, c = Msg(), Choice()
        m.content = self.replies.pop(0)
        c.message = m

        class Resp:
            pass

        r = Resp()
        r.choices = [c]
        return r


@pytest.fixture
def patch_llm(monkeypatch):
    """注入假 completions，返回可追加应答的 FakeCompletions 工厂。"""
    def _patch(*replies):
        fake = FakeCompletions(replies)
        monkeypatch.setattr(llm, "_client_completions", lambda: fake)
        return fake
    return _patch


async def test_chat_json_valid(patch_llm):
    """合法 JSON 一次成功。"""
    fake = patch_llm('{"a": 1}')
    data = await llm.chat_json("sys", "user")
    assert data == {"a": 1}
    assert len(fake.calls) == 1


async def test_chat_json_retry_then_valid(patch_llm):
    """第一次返回非 JSON，重试第二次成功。"""
    fake = patch_llm("不是json", '{"a": 2}')
    data = await llm.chat_json("sys", "user")
    assert data == {"a": 2}
    assert len(fake.calls) == 2  # 确认重试发生了


async def test_chat_json_validate_fail_retries(patch_llm):
    """validator 校验失败（类型错误）→ 携错误信息重试 → 第二次合法。"""
    from pydantic import BaseModel

    class M(BaseModel):
        x: int

    fake = patch_llm('{"x": "not-int"}', '{"x": 5}')
    data = await llm.chat_json("sys", "user", validator=M.model_validate)
    assert data == {"x": 5}
    assert len(fake.calls) == 2


async def test_chat_json_gives_up(patch_llm):
    """连续 3 次都非法，抛 LLMError（管线层捕获后标记任务失败，不扣次）。"""
    patch_llm("bad", "bad", "bad")
    with pytest.raises(llm.LLMError):
        await llm.chat_json("sys", "user")


async def test_chat_json_omits_temperature_when_disabled(patch_llm, monkeypatch):
    """llm_temperature 配置为空时，请求不携带 temperature 参数。

    部分推理模型只允许 temperature=1，显式传值会被 400 拒绝。
    """
    fake = patch_llm('{"a": 1}')
    monkeypatch.setattr(llm.settings, "llm_temperature", None)
    await llm.chat_json("sys", "user")
    assert "temperature" not in fake.calls[0]


async def test_chat_json_sends_configured_temperature(patch_llm, monkeypatch):
    """配置了数值时，按配置传递 temperature。"""
    fake = patch_llm('{"a": 1}')
    monkeypatch.setattr(llm.settings, "llm_temperature", 0.7)
    await llm.chat_json("sys", "user")
    assert fake.calls[0]["temperature"] == 0.7


def test_llm_temperature_empty_string_becomes_none():
    """.env 中 LLM_TEMPERATURE=（空）应解析为 None，而不是校验报错。"""
    from app.config import Settings
    assert Settings(llm_temperature="").llm_temperature is None
    assert Settings(llm_temperature="  ").llm_temperature is None
    assert Settings(llm_temperature="0.5").llm_temperature == 0.5
