"""FastAPI依赖注入：认证与用户"""
from fastapi import Request, HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from app.core.security import verify_token

security = HTTPBearer(auto_error=False)


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> dict:
    """从 Authorization header 提取当前用户"""
    token = None
    if credentials:
        token = credentials.credentials
    if not token:
        token = request.cookies.get("token")
    if not token:
        raise HTTPException(status_code=401, detail="请先登录")

    try:
        payload = verify_token(token)
    except ValueError as e:
        raise HTTPException(status_code=401, detail=f"登录已过期: {e}")

    # 从数据库获取用户最新状态
    from app.repositories.user_repo import UserRepository
    user = UserRepository().get_by_id(payload.get("user_id"))
    if not user or not user.get("is_active"):
        raise HTTPException(status_code=401, detail="用户已被禁用或不存在")
    return {
        "user_id": user["id"],
        "username": user["username"],
        "role": user["role"],
        "display_name": user.get("display_name", user["username"]),
        "email": user.get("email", ""),
    }


def require_admin(user: dict = Depends(get_current_user)) -> dict:
    """要求管理员角色"""
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="需要管理员权限")
    return user
