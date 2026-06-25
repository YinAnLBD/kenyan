"""论文对比路由 - /compare"""
from fastapi import APIRouter
from app.models.paper import CompareRequest
from app.services.paper_service import PaperService

router = APIRouter(tags=["论文对比"])


@router.post("/compare")
async def compare_papers(request: CompareRequest):
    """对比多篇论文"""
    service = PaperService()
    result = {"papers": [], "common_keywords": [], "differences": []}

    all_keywords = []
    all_titles = []
    for pid in request.paper_ids:
        paper = service.get_paper(pid)
        if paper:
            result["papers"].append({
                "id": pid,
                "title": paper.get("title", ""),
                "status": paper.get("status", ""),
                "total_pages": paper.get("total_pages", 0),
            })
            all_titles.append(paper.get("title", ""))

            # 收集关键词
            parse_result = paper.get("parse_result_json", {})
            if isinstance(parse_result, dict):
                kw = parse_result.get("metadata", {}).get("keywords", "")
                if isinstance(kw, list):
                    all_keywords.extend(kw)
                elif isinstance(kw, str) and kw:
                    all_keywords.extend([k.strip() for k in kw.split(",")])

    # 关键词交集
    from collections import Counter
    keyword_counts = Counter(all_keywords)
    result["common_keywords"] = [k for k, c in keyword_counts.items() if c >= len(request.paper_ids)]

    result["differences"] = [
        {"field": "标题", "values": all_titles},
    ]

    return result
