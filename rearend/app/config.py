"""全局配置模块。

通过 pydantic-settings 从 .env 文件读取配置，字段都有默认值，
未配置时也能启动（方便本地开发）。敏感信息（数据库密码、LLM Key）
只放在 .env 中，该文件已被 .gitignore 排除，绝不入库。
"""

from functools import lru_cache
from pathlib import Path
from urllib.parse import quote_plus

from pydantic import field_validator
from pydantic_settings import BaseSettings

# .env 的绝对路径：锚定到 rearend/ 目录（本文件在 rearend/app/ 下）。
# 不用相对路径是因为：如果从仓库根目录启动 uvicorn，相对路径会指向错误位置，
# 且 pydantic-settings 找不到文件时会"静默"使用默认值，连错数据库都不报错。
ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


class Settings(BaseSettings):
    """全部可配置项。字段名对应 .env 中的大写键名（大小写不敏感）。"""

    # ---------- MySQL 数据库连接 ----------
    db_user: str = "root"
    db_password: str = ""
    db_host: str = "127.0.0.1"
    db_port: int = 3306
    db_name: str = "pptagent"

    # ---------- LLM（OpenAI 兼容接口，可切换任意厂商）----------
    # 例：DeepSeek -> https://api.deepseek.com/v1 + deepseek-chat
    #     智谱   -> https://open.bigmodel.cn/api/paas/v4 + glm-4.6
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = ""
    # 视觉模型（用于理解用户上传的图片资料），留空则复用 llm_model
    vlm_model: str = ""
    # 生成温度。留空（LLM_TEMPERATURE=）则不向 API 传 temperature 参数——
    # 部分推理模型只允许默认值（如 temperature=1），显式传值会被 400 拒绝
    llm_temperature: float | None = 0.3

    @field_validator("llm_temperature", mode="before")
    @classmethod
    def _empty_str_to_none(cls, v):
        """.env 里写 LLM_TEMPERATURE=（空字符串）时按 None 处理，而非校验报错。"""
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        return v

    # ---------- 管理端 ----------
    admin_password: str = "change-me"  # 管理后台登录密码
    # JWT 签名密钥，部署时务必改成自己的随机串（需 ≥32 字节，否则 pyjwt 会告警）
    jwt_secret: str = "change-me-secret-please-use-32-bytes-or-longer"

    # ---------- 存储 ----------
    upload_dir: str = "uploads"  # 用户上传资料保存目录（相对于 rearend/）
    pptx_dir: str = "pptx_outputs"  # 生成的 PPT 文件目录
    max_upload_mb: int = 20  # 单文件上传大小上限（MB）
    cors_origins: str = "http://localhost:5173"  # 允许的前端来源，多个用英文逗号分隔

    @property
    def database_url(self) -> str:
        """拼接 SQLAlchemy 连接串。

        用户名/密码用 quote_plus 编码：密码里若有 @ : / 等特殊字符，
        不编码会破坏 URL 结构，报出误导性的连接错误。
        """
        return (
            f"mysql+pymysql://{quote_plus(self.db_user)}:{quote_plus(self.db_password)}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}?charset=utf8mb4"
        )


@lru_cache  # 进程内只加载一次，避免每次请求都重读 .env
def get_settings() -> Settings:
    return Settings(_env_file=ENV_FILE)


# 模块级单例：业务代码直接 `from app.config import settings` 使用
settings = get_settings()
