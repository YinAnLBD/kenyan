"""
LLM客户端 - DeepSeek优先 → Qwen回退 → 本地回退
统一所有LLM调用的入口
"""
import os
import json
from typing import Optional, Dict, List

from app.core.config import settings


class LLMClient:
    """LLM调用统一客户端"""

    def __init__(self):
        self.api_key = settings.LLM_API_KEY
        self.api_base = settings.LLM_API_BASE.rstrip("/")
        self.model = settings.LLM_MODEL
        self.dashscope_key = settings.DASHSCOPE_API_KEY

    def chat(
        self,
        system: str = "",
        user: str = "",
        messages: List[Dict] = None,
        temperature: float = 0.3,
        max_tokens: int = 1024,
        timeout: int = 60,
    ) -> Optional[str]:
        """对话：自动重试+回退"""
        if messages is None:
            messages = []
            if system:
                messages.append({"role": "system", "content": system})
            if user:
                messages.append({"role": "user", "content": user})

        # 1. DeepSeek (OpenAI compatible)
        result = self._call_openai(messages, temperature, max_tokens, timeout)
        if result:
            return result

        # 2. Qwen (DashScope)
        result = self._call_dashscope(messages, temperature, max_tokens, timeout)
        if result:
            return result

        return None

    def extract(self, text: str, schema: Dict = None, title: str = "") -> Optional[Dict]:
        """结构化信息提取"""
        prompt = self._build_extraction_prompt(text, title)
        result = self.chat(user=prompt, temperature=0.2, max_tokens=1200, timeout=60)
        if result:
            return self._parse_extraction(result)
        return None

    # ---- 内部实现 ----
    def _call_openai(self, messages: List[Dict], temperature: float, max_tokens: int, timeout: int) -> Optional[str]:
        if not self.api_key:
            return None

        import requests
        base = self.api_base
        if not base.endswith("/v1"):
            base += "/v1"

        try:
            resp = requests.post(
                f"{base}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": self.model,
                    "messages": messages,
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                },
                timeout=timeout,
            )
            if resp.status_code == 200:
                data = resp.json()
                choices = data.get("choices", [])
                if choices:
                    msg = choices[0].get("message", {})
                    return msg.get("content") or msg.get("reasoning_content", "")
        except Exception:
            pass
        return None

    def _call_dashscope(self, messages: List[Dict], temperature: float, max_tokens: int, timeout: int) -> Optional[str]:
        if not self.dashscope_key:
            return None

        import requests
        try:
            resp = requests.post(
                "https://dashscope.aliyuncs.com/api/v1/services/aigc/text-generation/generation",
                headers={
                    "Authorization": f"Bearer {self.dashscope_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": "qwen-turbo",
                    "input": {"messages": messages},
                    "parameters": {"temperature": temperature, "max_tokens": max_tokens},
                },
                timeout=timeout,
            )
            if resp.status_code == 200:
                return resp.json()["output"]["text"]
        except Exception:
            pass
        return None

    def _build_extraction_prompt(self, text: str, title: str = "") -> str:
        text_sample = text[:len(text) * 6 // 10] if len(text) > 5000 else text[:8000]
        return f"""你是科研论文分析专家。请从以下内容提取结构化信息，按格式输出（每个字段200字以内，无法提取则标注"未提及"）：

论文标题: {title}

【研究背景】: 背景与动机？
【研究问题】: 核心问题？
【方法流程】: 方法/模型/算法？
【实验设计】: 数据集与评价指标？
【主要结果】: 最重要的发现？
【创新点】: 主要贡献？
【局限性】: 不足与未来方向？

论文内容:
{text_sample[:6000]}"""

    def _parse_extraction(self, raw: str) -> Dict:
        import re
        field_map = {
            "研究背景": "research_background", "研究问题": "research_question",
            "方法流程": "method", "实验设计": "experiment",
            "主要结果": "result", "创新点": "innovation", "局限性": "limitation",
        }
        result = {}
        for label, key in field_map.items():
            m = re.search(rf'【{label}】[：:]*\s*(.+?)(?=\n【|\Z)', raw, re.DOTALL)
            val = (m.group(1).strip() if m else "")
            result[key] = val[:800] if val and val != "未提及" else ""
        return result
