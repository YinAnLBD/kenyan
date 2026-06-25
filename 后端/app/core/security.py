"""
认证与安全模块
- JWT 令牌签发/验证
- 密码哈希 (bcrypt 优先，hashlib 回退)
- FastAPI 依赖注入：require_login / require_admin
"""
import os
import time
import json
import hashlib
import hmac
import base64

from app.core.config import settings

# =========================================================================
# 密码哈希
# =========================================================================
try:
    import bcrypt as _bcrypt

    def hash_password(password: str) -> str:
        return _bcrypt.hashpw(password.encode("utf-8"), _bcrypt.gensalt()).decode("utf-8")

    def verify_password(password: str, hashed: str) -> bool:
        return _bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))

except ImportError:
    _iterations = 100_000

    def hash_password(password: str) -> str:
        salt = os.urandom(16)
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _iterations)
        return f"pbkdf2:sha256:{_iterations}${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"

    def verify_password(password: str, hashed: str) -> bool:
        try:
            algo_info, salt_b64, dk_b64 = hashed.split("$")
            algo, hash_name, iterations = algo_info.split(":")
            salt = base64.b64decode(salt_b64)
            expected = base64.b64decode(dk_b64)
            dk = hashlib.pbkdf2_hmac(hash_name, password.encode("utf-8"), salt, int(iterations))
            return hmac.compare_digest(dk, expected)
        except Exception:
            return False


# =========================================================================
# JWT (简化 HS256)
# =========================================================================
def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _b64url_decode(s: str) -> bytes:
    padding = 4 - len(s) % 4
    if padding != 4:
        s += "=" * padding
    return base64.urlsafe_b64decode(s)


def create_token(payload: dict) -> str:
    """签发 JWT"""
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {**payload, "iat": int(time.time()), "exp": int(time.time()) + settings.JWT_EXPIRE_SECONDS}
    header_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode())
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode())
    signature = hmac.new(
        settings.JWT_SECRET.encode(), f"{header_b64}.{payload_b64}".encode(), hashlib.sha256
    ).digest()
    return f"{header_b64}.{payload_b64}.{_b64url_encode(signature)}"


def verify_token(token: str) -> dict:
    """验证 JWT，返回 payload 或抛出异常"""
    parts = token.split(".")
    if len(parts) != 3:
        raise ValueError("无效的令牌格式")
    header_b64, payload_b64, sig_b64 = parts
    expected_sig = hmac.new(
        settings.JWT_SECRET.encode(), f"{header_b64}.{payload_b64}".encode(), hashlib.sha256
    ).digest()
    if not hmac.compare_digest(_b64url_decode(sig_b64), expected_sig):
        raise ValueError("令牌签名无效")
    payload = json.loads(_b64url_decode(payload_b64))
    if payload.get("exp", 0) < time.time():
        raise ValueError("令牌已过期")
    return payload
