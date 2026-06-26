"""
文本分块器 - 语义分块 + 元数据富化 + 质量过滤
"""
import re
from typing import List, Dict, Optional

from app.core.config import settings


class TextChunker:
    """语义文本分块器"""

    def __init__(self, chunk_size: int = None, chunk_overlap: int = None):
        self.chunk_size = chunk_size or settings.CHUNK_SIZE
        self.chunk_overlap = chunk_overlap or settings.CHUNK_OVERLAP

    def chunk_semantic(
        self,
        text: str,
        sections: List[Dict] = None,
        metadata: Dict = None,
    ) -> List[Dict]:
        """按语义段落分块"""
        chunks = []
        raw_paragraphs = text.split('\n\n')
        paragraphs = []

        for para in raw_paragraphs:
            clean = para.strip()
            if not clean:
                continue
            if re.match(r'^[\s\d\W_]+$', clean):
                continue
            if self._is_noise(clean):
                continue
            paragraphs.append(clean)

        if not paragraphs:
            return chunks

        current_chunk = ""
        current_char_count = 0
        section_ctx = self._find_nearest_section(0, sections) if sections else ""

        for i, para in enumerate(paragraphs):
            para_len = len(para)

            if sections:
                para_pos = text.find(para) if para in text else -1
                if para_pos >= 0:
                    new_ctx = self._find_nearest_section(para_pos, sections)
                    if new_ctx:
                        section_ctx = new_ctx

            if current_char_count + para_len < self.chunk_size:
                current_chunk += para + "\n\n"
                current_char_count += para_len + 2
            else:
                if current_chunk.strip():
                    chunks.append(self._build_chunk(current_chunk.strip(), section_ctx, metadata))
                current_chunk = para + "\n\n"
                current_char_count = para_len + 2

        if current_chunk.strip():
            chunks.append(self._build_chunk(current_chunk.strip(), section_ctx, metadata))

        chunks = [c for c in chunks if self._is_quality_chunk(c)]
        return chunks

    def _build_chunk(self, text: str, section: str, metadata: Dict = None) -> Dict:
        chunk_meta = {"type": "semantic_segment"}
        if section:
            chunk_meta["section"] = section
        if metadata:
            for key in ("title", "authors", "keywords", "doi"):
                if metadata.get(key):
                    chunk_meta[f"paper_{key}"] = metadata[key]

        preview = text[:80].replace('\n', ' ').strip()
        if len(text) > 80:
            preview += "..."

        return {
            "text": text,
            "metadata": chunk_meta,
            "preview": preview,
        }

    def _find_nearest_section(self, char_pos: int, sections: List[Dict]) -> str:
        best = ""
        for sec in sections:
            if sec.get("char_offset", 0) <= char_pos:
                best = sec.get("title", "")
            else:
                break
        return best

    def _is_noise(self, text: str) -> bool:
        noise_patterns = [
            r'^[A-Z](\s+[A-Z]){2,}$',
            r'^\d+$',
            r'^Page \d+',
            r'^[-\s_=]{10,}$',
            r'^contents lists? available',
            r'^journal home ?page',
            r'^www\.sciencedirect',
            r'^© \d{4}',
            r'^All rights reserved',
            r'^This is a preprint',
        ]
        text_lower = text.lower().strip()
        for pat in noise_patterns:
            if re.match(pat, text, re.IGNORECASE):
                return True
        if len(text) < 15 and not re.search(r'[\u4e00-\u9fff]', text):
            return True
        return False

    def _is_quality_chunk(self, chunk: Dict) -> bool:
        text = chunk.get("text", "")
        if len(text) < 30 and not re.search(r'[\u4e00-\u9fff]', text):
            return False
        ref_ratio = len(re.findall(r'\[\d+\]', text)) / max(len(text), 1)
        if ref_ratio > 0.05 and len(text) < 300:
            return False
        return True


##无重叠窗口逻辑：chunk_overlap 仅定义未使用，长上下文检索时会丢失段落交界处信息；
##超大段落无拆分：单段文字超过 chunk_size 时，会直接生成超尺寸块，超出向量模型输入限制；
##text.find(para) 效率低下：长文本多次 find 会耗时，可改用段落记录原始偏移；
##章节匹配强依赖 sections 有序：外部传入乱序章节列表会导致章节匹配错误；
##仅支持双换行分段：对 PDF 解析后换行混乱、单换行分段的文本适配差；
##参考文献统计只匹配 [数字]，不兼容上标、(1) 等其他引用格式。