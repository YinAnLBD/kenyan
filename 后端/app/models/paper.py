"""论文相关Pydantic模型"""
from typing import List, Optional
from pydantic import BaseModel


class PaperResponse(BaseModel):
    id: str
    title: str
    filename: str
    status: str
    upload_time: str
    file_size: int
    tags: List[str] = []
    total_pages: Optional[int] = None
    favorite: bool = False
    note: str = ""


class TagsRequest(BaseModel):
    tags: List[str]


class NoteRequest(BaseModel):
    note: str = ""


class FavoriteRequest(BaseModel):
    favorite: bool


class CompareRequest(BaseModel):
    paper_ids: List[str]


class AnnotationRequest(BaseModel):
    page_num: int
    text: str = ""
    highlight: str = ""
    color: str = "#ffeb3b"
    note: str = ""
    bbox: Optional[List[float]] = None


class BookmarkRequest(BaseModel):
    page_num: int
    title: str = ""
    note: str = ""


class ReadingProgressRequest(BaseModel):
    current_page: int
    total_pages: int
    scroll_position: float = 0.0


class LearningNoteRequest(BaseModel):
    page_num: int = 0
    content: str
    tags: List[str] = []
