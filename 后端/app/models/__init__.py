"""Pydantic data models"""
from app.models.paper import (
    PaperResponse, TagsRequest, NoteRequest, FavoriteRequest,
    CompareRequest, AnnotationRequest, BookmarkRequest,
    ReadingProgressRequest, LearningNoteRequest,
)
from app.models.user import LoginRequest, RegisterRequest, UserUpdateRequest
from app.models.report import QuestionRequest, ExportRequest
from app.models.common import SuccessResponse, ErrorResponse, PaginatedResponse
