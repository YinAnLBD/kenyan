"""通用响应模型"""
from typing import Any, List, Optional
from pydantic import BaseModel


class SuccessResponse(BaseModel):
    status: str = "success"
    message: str = ""
    data: Any = None


class ErrorResponse(BaseModel):
    status: str = "error"
    detail: str


class PaginatedResponse(BaseModel):
    items: List[Any]
    total: int
    page: int = 1
    page_size: int = 20
