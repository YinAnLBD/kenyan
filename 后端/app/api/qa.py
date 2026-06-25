"""
问答路由 - /qa, /qa/stream
"""
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from app.models.report import QuestionRequest
from app.services.qa_service import QAService

router = APIRouter(prefix="/qa", tags=["智能问答"])


@router.post("")
async def ask_question(request: QuestionRequest):
    """智能问答"""
    service = QAService()
    result = service.ask(request.question, paper_id=request.paper_id)
    return result


@router.post("/stream")
async def ask_question_stream(request: QuestionRequest):
    """流式问答"""
    async def generate():
        service = QAService()
        result = service.ask(request.question, paper_id=request.paper_id)
        import json
        yield f"data: {json.dumps(result, ensure_ascii=False)}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache"},
    )
