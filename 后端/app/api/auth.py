"""
认证路由 - /auth/*
"""
from fastapi import APIRouter, HTTPException, Depends
from app.models.user import LoginRequest, RegisterRequest
from app.core.security import hash_password, verify_password, create_token
from app.repositories.user_repo import UserRepository
from app.api.deps import get_current_user, require_admin

router = APIRouter(prefix="/auth", tags=["认证"])


@router.post("/login")
async def login(request: LoginRequest):
    """用户登录，返回 JWT 令牌"""
    user = UserRepository().get_by_username(request.username)
    if not user:
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    if not verify_password(request.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="用户名或密码错误")

    token = create_token({
        "user_id": user["id"],
        "username": user["username"],
        "role": user["role"],
    })
    return {
        "status": "success",
        "token": token,
        "user": {
            "user_id": user["id"],
            "username": user["username"],
            "role": user["role"],
            "display_name": user.get("display_name", user["username"]),
            "email": user.get("email", ""),
        },
    }


@router.post("/register")
async def register(request: RegisterRequest, current_user: dict = Depends(require_admin)):
    """注册新用户（仅管理员可操作）"""
    repo = UserRepository()
    existing = repo.get_by_username(request.username)
    if existing:
        raise HTTPException(status_code=400, detail="用户名已存在")
    if len(request.password) < 6:
        raise HTTPException(status_code=400, detail="密码长度不能少于6位")

    user_id = repo.create(
        username=request.username,
        password_hash=hash_password(request.password),
        role=request.role if request.role in ("admin", "researcher") else "researcher",
        email=request.email,
        display_name=request.display_name or request.username,
    )
    return {"status": "success", "user_id": user_id, "message": f"用户 {request.username} 创建成功"}


@router.get("/me")
async def get_me(user: dict = Depends(get_current_user)):
    """获取当前登录用户信息"""
    return {"status": "success", "user": user}
