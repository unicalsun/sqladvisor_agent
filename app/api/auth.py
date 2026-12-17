"""认证 API：登录 / 登出 / 会话状态，及管理员依赖。"""
from fastapi import APIRouter, Cookie, HTTPException, Response
from pydantic import BaseModel

from ..services import auth_service

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginRequest(BaseModel):
    username: str
    password: str


def require_admin(sqladvisor_session: str | None = Cookie(None)) -> None:
    """管理员依赖：校验会话 cookie，未登录/无效则 401。"""
    if not sqladvisor_session or not auth_service.verify_session_token(sqladvisor_session):
        raise HTTPException(status_code=401, detail="未登录或会话已过期，请先登录管理后台")


@router.post("/login")
def login(req: LoginRequest, response: Response):
    """固定账号登录，成功则下发签名会话 cookie。"""
    if not auth_service.verify_login(req.username, req.password):
        raise HTTPException(status_code=401, detail="账号或密码错误")
    token = auth_service.create_session_token()
    response.set_cookie(
        auth_service.COOKIE_NAME, token,
        httponly=True, samesite="lax", max_age=3600 * 24 * 7,
    )
    return {"message": "登录成功", "user": req.username}


@router.post("/logout")
def logout(response: Response):
    """登出：清除会话 cookie。"""
    response.delete_cookie(auth_service.COOKIE_NAME)
    return {"message": "已登出"}


@router.get("/status")
def status(sqladvisor_session: str | None = Cookie(None)):
    """当前会话是否为管理员。"""
    ok = bool(sqladvisor_session and auth_service.verify_session_token(sqladvisor_session))
    return {"admin": ok}
