# backend/fulltext_extractor.py
import os, io, re, time, pathlib, requests
from typing import Dict, Optional, Tuple, List
import logging

logger = logging.getLogger(__name__)

CACHE_DIR = pathlib.Path(os.environ.get("ARXIV_CACHE_DIR", "./cache/fulltext")).resolve()
CACHE_DIR.mkdir(parents=True, exist_ok=True)

def _cache_paths(arxiv_id: str) -> Tuple[pathlib.Path, pathlib.Path]:
    pdf = CACHE_DIR / f"{arxiv_id}.pdf"
    txt = CACHE_DIR / f"{arxiv_id}.txt"
    return pdf, txt

def download_pdf(pdf_url: str, arxiv_id: str, timeout: int = 20) -> pathlib.Path:
    pdf_path, _ = _cache_paths(arxiv_id)
    if pdf_path.exists() and pdf_path.stat().st_size > 1024:
        logger.info(f"[FullText] 使用缓存的PDF: {arxiv_id}")
        return pdf_path

    logger.info(f"[FullText] 下载PDF: {arxiv_id}")
    r = requests.get(pdf_url, timeout=timeout)
    r.raise_for_status()
    pdf_path.write_bytes(r.content)
    return pdf_path

def extract_text_from_pdf(pdf_path: pathlib.Path) -> str:
    # 优先 PyMuPDF；没有就返回空字符串（上层会 fallback）
    try:
        import fitz  # PyMuPDF
        doc = fitz.open(pdf_path)
        texts = []
        for page in doc:
            texts.append(page.get_text("text"))
        logger.info(f"[FullText] PyMuPDF 提取成功: {len(texts)} 页")
        return "\n".join(texts)
    except ImportError:
        logger.warning("[FullText] PyMuPDF 未安装，跳过 PDF 提取")
        return ""
    except Exception as e:
        logger.error(f"[FullText] PDF 提取失败: {e}")
        return ""

SECTION_PATTERNS = [
    (r"^\s*abstract\s*$", "abstract"),
    (r"^\s*\d+\s*\.?\s*introduction\s*$|^\s*introduction\s*$", "introduction"),
    (r"^\s*\d+\s*\.?\s*(method|approach|model|framework)s?\s*$", "method"),
    (r"^\s*\d+\s*\.?\s*(experiment|results|evaluation)s?\s*$", "results"),
    (r"^\s*\d+\s*\.?\s*(discussion|analysis)\s*$", "discussion"),
    (r"^\s*\d+\s*\.?\s*(conclusion|summary)\s*$", "conclusion"),
    (r"^\s*\d+\s*\.?\s*(limitation|broader impact|ethic)s?\s*$", "limitations"),
]

def segment_sections(raw_text: str) -> Dict[str, str]:
    lines = raw_text.splitlines()
    # 简易 heading 定位
    heads: List[Tuple[int, str]] = []
    for i, line in enumerate(lines):
        norm = re.sub(r"[^a-z0-9\s\.]", "", line.lower())
        for pat, name in SECTION_PATTERNS:
            if re.match(pat, norm):
                heads.append((i, name))
                break
    heads.sort()

    # 切片
    sections: Dict[str, str] = {}
    for idx, (start, name) in enumerate(heads):
        end = heads[idx+1][0] if idx+1 < len(heads) else len(lines)
        chunk = "\n".join(lines[start:end]).strip()
        if name in sections and len(chunk) > len(sections[name]):
            # 若出现重复 heading，取更长的
            sections[name] = chunk
        else:
            sections.setdefault(name, chunk)

    # 兜底：抽 Abstract 前 300 行、Intro 前 600 行
    if "abstract" not in sections:
        sections["abstract"] = "\n".join(lines[:300])
    if "introduction" not in sections and len(lines) > 400:
        sections["introduction"] = "\n".join(lines[:600])

    logger.info(f"[FullText] 提取到 {len(sections)} 个章节: {list(sections.keys())}")
    return sections

def select_context(sections: Dict[str, str], max_chars: int = 10000) -> str:
    # 重要性排序：摘要>引言>方法>实验结果>结论>局限/伦理
    order = ["abstract","introduction","method","results","conclusion","limitations"]
    parts = []
    for k in order:
        if k in sections:
            parts.append(f"## {k.upper()}\n{sections[k].strip()}\n")
    text = "\n".join(parts)

    # 控长
    if len(text) > max_chars:
        text = text[:max_chars] + "\n...[TRUNCATED]..."
        logger.info(f"[FullText] 文本已截断到 {max_chars} 字符")

    return text

def get_fulltext(arxiv_id: str, pdf_url: str, force: bool = False) -> Optional[str]:
    """获取论文全文（缓存优先）"""
    pdf_path, txt_path = _cache_paths(arxiv_id)

    # 使用缓存的文本
    if txt_path.exists() and not force:
        logger.info(f"[FullText] 使用缓存的全文: {arxiv_id}")
        return txt_path.read_text(encoding="utf-8", errors="ignore")

    try:
        # 下载 PDF
        pdf = download_pdf(pdf_url, arxiv_id)

        # 提取文本
        raw = extract_text_from_pdf(pdf)
        if not raw or len(raw) < 500:
            logger.warning(f"[FullText] PDF 提取文本太短或失败: {arxiv_id}")
            return None

        # 分段
        sections = segment_sections(raw)

        # 选择关键内容
        ctx = select_context(sections)

        # 缓存
        txt_path.write_text(ctx, encoding="utf-8")
        logger.info(f"[FullText] 全文提取完成并缓存: {arxiv_id}, {len(ctx)} 字符")

        return ctx
    except Exception as e:
        logger.error(f"[FullText] 获取全文失败 {arxiv_id}: {e}")
        return None
