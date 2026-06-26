"""
问答服务 - RAG检索增强问答
"""
from typing import List, Dict, Optional
from app.vectordb.retriever import VectorRetriever
from app.llm.client import LLMClient


class QAService:
    """问答业务逻辑"""

    def __init__(self):
        self.retriever = VectorRetriever()
        self.llm = LLMClient()
        self.conversation_history: List[Dict] = []
        self.max_history = 10

    def ask(self, question: str, paper_id: Optional[str] = None,
            threshold: float = 0.3) -> Dict:
        """问答：检索 + LLM生成 (threshold过滤低相似度噪声)"""
        # 问题改写
        rewritten = self._rewrite_question(question)

        # 向量检索 (带阈值过滤, 排除无关片段)
        retrieved_docs = self.retriever.search(
            rewritten, top_k=5, paper_id=paper_id, threshold=threshold
        )

        # 意图识别
        intent = self._extract_intent(question)

        # 构建上下文
        context_parts = []
        sources = []
        for i, doc in enumerate(retrieved_docs):
            context_parts.append(f"[片段{i+1}] {doc['text']}")
            sources.append({
                "text": doc["text"][:100] + "..." if len(doc["text"]) > 100 else doc["text"],
                "score": doc.get("score", 0),
            })

        context = "\n".join(context_parts)

        # LLM生成
        answer = self.llm.chat(
            system="你是科研文献分析助手。请基于提供的论文片段回答问题。如果片段信息不足，请如实说明。",
            user=f"论文片段：\n{context}\n\n问题：{question}",
            temperature=0.3,
            max_tokens=1024,
        )

        if not answer:
            answer = self._fallback_answer(question, retrieved_docs)

        # 保存历史
        self.conversation_history.append({
            "question": question,
            "answer": answer[:500],
        })
        if len(self.conversation_history) > self.max_history:
            self.conversation_history = self.conversation_history[-self.max_history:]

        return {
            "question": question,
            "answer": answer,
            "sources": sources,
            "intent": intent,
        }

    def _rewrite_question(self, question: str) -> str:
        if not self.conversation_history:
            return question
        context = self.conversation_history[-1].get("answer", "")
        if any(w in question for w in ["它", "这个", "那个", "上述", "该方法", "这个模型"]):
            if context:
                return f"{question}（参考上文：{context[:100]}）"
        return question

    def _extract_intent(self, question: str) -> str:
        q = question.lower()
        if any(w in q for w in ["是什么", "什么是", "定义", "解释"]):
            return "definition"
        elif any(w in q for w in ["怎么", "如何", "方法", "步骤"]):
            return "method"
        elif any(w in q for w in ["为什么", "原因", "为何"]):
            return "reason"
        elif any(w in q for w in ["对比", "区别", "不同", "差异"]):
            return "comparison"
        elif any(w in q for w in ["总结", "概括", "摘要"]):
            return "summary"
        return "general"

    def _fallback_answer(self, question: str, retrieved_docs: List[Dict]) -> str:
        if not retrieved_docs:
            return "未找到相关论文内容，请尝试上传更多论文或换个问题。"

        best = retrieved_docs[0]
        text = best["text"]

        sentences = text.replace('\n', ' ').split('。')
        question_words = set(question.lower().split())
        relevant = []
        for sent in sentences:
            sent = sent.strip()
            if not sent:
                continue
            overlap = len(question_words & set(sent.lower().split()))
            if overlap > 0:
                relevant.append((sent, overlap))

        if relevant:
            relevant.sort(key=lambda x: x[1], reverse=True)
            top = [s[0] for s in relevant[:3]]
            answer = "根据论文内容：\n" + "\n".join(f"- {s}。" for s in top)
        else:
            answer = f"根据论文内容：\n{text[:300]}..."

        if len(retrieved_docs) > 1:
            answer += f"\n\n（共检索到 {len(retrieved_docs)} 个相关片段）"
        return answer
