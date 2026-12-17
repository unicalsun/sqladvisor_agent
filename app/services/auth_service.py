"""认证服务：固定账号登录 + 签名 cookie 会话（无数据库依赖）。

- 账号密码通过 .env 配置（ADMIN_USER / ADMIN_PASSWORD），未配置时用默认 admin/admin123
- 会话 token = 过期时间戳的 HMAC 签名，无需服务端存储
"""
import hashlib
import hmac
import time

from ..config import ADMIN_PASSWORD, ADMIN_SESSION_HOURS, ADMIN_USER, SESSION_SECRET

COOKIE_NAME = "sqladvisor_session"
_ts = lambda: int(time.time())


def verify_login(user: str, password: str) -> bool:
    """校验固定账号登录。"""
    return hmac.compare_digest(user, ADMIN_USER) and hmac.compare_digest(password, ADMIN_PASSWORD)


def _sign(payload: str) -> str:
    return hmac.new(SESSION_SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()


def create_session_token() -> str:
    """生成会话 token：{过期时间戳}.{HMAC签名}。"""
    expire = str(_ts() + ADMIN_SESSION_HOURS * 3600)
    return f"{expire}.{_sign(expire)}"


def verify_session_token(token: str) -> bool:
    """校验会话 token：签名正确且未过期。"""
    try:
        expire, sig = token.split(".", 1)
        if not hmac.compare_digest(_sign(expire), sig):
            return False
        return int(expire) > _ts()
    except (ValueError, AttributeError):
        return False
