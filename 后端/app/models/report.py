"""报告与问答相关Pydantic模型"""
from typing import List, Optional
from pydantic import BaseModel


class QuestionRequest(BaseModel):
    question: str
    paper_id: Optional[str] = None


class ExportRequest(BaseModel):
    format: str = "json"  # json | docx | txt
    sections: Optional[List[str]] = None
