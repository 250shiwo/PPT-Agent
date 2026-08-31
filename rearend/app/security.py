"""管理端鉴权：密码登录换 JWT，受保护接口校验 JWT。

令牌内容：{"sub": "admin", "exp": 24小时后}
签名算法：HS256，密钥来自 .env 的 JWT_SECRET。
"""

import time

import jwt as pyjwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import settings

# auto_error=False：没有 Authorization 头时不自动抛 403，由我们自己抛 401
bearer = HTTPBearer(auto_error=False)

TOKEN_TTL_SECONDS = 86400  # 24 小时


def create_access_token() -> str:
    """签发管理端 JWT。"""
    payload = {"sub": "admin", "exp": time.time() + TOKEN_TTL_SECONDS}
    return pyjwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def require_admin(cred: HTTPAuthorizationCredentials | None = Depends(bearer)):
    """FastAPI 依赖：校验请求头中的 JWT，无效/缺失则 401。

    用法：@router.get("/xxx", dependencies=[Depends(require_admin)])
    """
    if cred is None:
        raise HTTPException(401, "missing token")
    try:
        payload = pyjwt.decode(cred.credentials, settings.jwt_secret, algorithms=["HS256"])
        if payload.get("sub") != "admin":
            raise HTTPException(401, "invalid token")
    except pyjwt.PyJWTError:
        raise HTTPException(401, "invalid token")
