"""
改进版PDF-LaTeX同步映射服务（三段式精配准）
Phase 1: SyncTeX 初定位
Phase 2: 模糊文本匹配精修
Phase 3: 可选锚点回退
"""

import re
import subprocess
import os
import logging
from typing import Dict, Optional, List, Any, Tuple
from rapidfuzz import fuzz
from pathlib import Path

logger = logging.getLogger(__name__)


def normalize_text(s: str) -> str:
    """
    归一化文本：去除LaTeX命令、数学公式、花括号，用于公平匹配
    """
    # 去除行内数学公式 $...$
    s = re.sub(r'\$[^$]*\$', '', s)
    # 去除行间数学公式 \[...\] 和 $$...$$
    s = re.sub(r'\\\[.*?\\\]', '', s, flags=re.DOTALL)
    s = re.sub(r'\$\$.*?\$\$', '', s, flags=re.DOTALL)
    # 去除LaTeX命令 \command{...} 或 \command
    s = re.sub(r'\\[a-zA-Z]+\{[^}]*\}', '', s)
    s = re.sub(r'\\[a-zA-Z]+', '', s)
    # 去除花括号
    s = s.replace('{', '').replace('}', '')
    # 去除多余空白
    s = re.sub(r'\s+', ' ', s)
    return s.strip()


def synctex_forward(src_path: str, line: int, column: int = 0) -> Dict[str, Any]:
    """
    Phase 1: 源码行 → PDF坐标

    Args:
        src_path: .tex源文件路径
        line: 源码行号
        column: 列号（默认0）

    Returns:
        {"page": int, "x": float, "y": float, "h": float, "v": float}
    """
    tex_dir = Path(src_path).parent
    tex_name = Path(src_path).stem
    synctex_file = tex_dir / f"{tex_name}.synctex.gz"

    if not synctex_file.exists():
        return {"error": "synctex文件不存在"}

    try:
        cmd = [
            "synctex", "view",
            "-i", f"{line}:{column}:{src_path}",
            "-o", str(tex_dir / f"{tex_name}.pdf")
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=5)

        if result.returncode != 0:
            return {"error": f"synctex命令失败: {result.stderr}"}

        # 解析输出
        output = result.stdout
        page_match = re.search(r'Page:(\d+)', output)
        x_match = re.search(r'x:([\d.]+)', output)
        y_match = re.search(r'y:([\d.]+)', output)
        h_match = re.search(r'h:([\d.]+)', output)
        v_match = re.search(r'v:([\d.]+)', output)

        if page_match and x_match and y_match:
            return {
                "page": int(page_match.group(1)),
                "x": float(x_match.group(1)),
                "y": float(y_match.group(1)),
                "h": float(h_match.group(1)) if h_match else 0,
                "v": float(v_match.group(1)) if v_match else 0
            }
        else:
            return {"error": "无法解析synctex输出"}

    except Exception as e:
        return {"error": f"synctex执行异常: {str(e)}"}


def synctex_reverse(pdf_path: str, page: int, x: float, y: float) -> Dict[str, Any]:
    """
    Phase 1: PDF坐标 → 源码文件+行号

    Args:
        pdf_path: PDF文件路径
        page: PDF页码
        x: PDF x坐标
        y: PDF y坐标

    Returns:
        {"file": str, "line": int, "column": int}
    """
    try:
        cmd = [
            "synctex", "edit",
            "-o", f"{page}:{x}:{y}:{pdf_path}"
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=5)

        if result.returncode != 0:
            return {"error": f"synctex命令失败: {result.stderr}"}

        # 解析输出
        output = result.stdout
        file_match = re.search(r'Input:(.*)', output)
        line_match = re.search(r'Line:(\d+)', output)
        col_match = re.search(r'Column:(\d+)', output)

        if file_match and line_match:
            return {
                "file": file_match.group(1).strip(),
                "line": int(line_match.group(1)),
                "column": int(col_match.group(1)) if col_match else 0
            }
        else:
            return {"error": "无法解析synctex输出"}

    except Exception as e:
        return {"error": f"synctex执行异常: {str(e)}"}


def refine_by_fuzzy(
    src_path: str,
    line0: int,
    pdf_snippet: Optional[str] = None,
    window: int = 80
) -> Dict[str, Any]:
    """
    Phase 2: 模糊文本匹配精修
    在 L0 ± window 范围内搜索，找到与pdf_snippet最匹配的行范围

    Args:
        src_path: 源文件路径
        line0: SyncTeX初定位行号
        pdf_snippet: PDF选中文本片段（可选）
        window: 搜索窗口大小（默认±80行）

    Returns:
        {"start_line": int, "end_line": int, "confidence": float}
    """
    if not pdf_snippet:
        # 无PDF片段，直接返回初定位
        return {
            "start_line": line0,
            "end_line": line0,
            "confidence": 0.0
        }

    try:
        with open(src_path, 'r', encoding='utf-8') as f:
            lines = f.readlines()

        total_lines = len(lines)
        start_idx = max(0, line0 - 1 - window)
        end_idx = min(total_lines, line0 + window)

        # 归一化PDF片段
        norm_pdf = normalize_text(pdf_snippet)

        best_score = 0
        best_start = line0
        best_end = line0

        # 滑动窗口匹配（1-3行范围）
        for span in range(1, 4):
            for i in range(start_idx, end_idx - span + 1):
                candidate = ' '.join(lines[i:i+span])
                norm_candidate = normalize_text(candidate)

                # 使用token_set_ratio（对词序不敏感）
                score = fuzz.token_set_ratio(norm_pdf, norm_candidate)

                if score > best_score:
                    best_score = score
                    best_start = i + 1  # 转为1-based行号
                    best_end = i + span

        return {
            "start_line": best_start,
            "end_line": best_end,
            "confidence": best_score / 100.0
        }

    except Exception as e:
        return {
            "error": f"模糊匹配失败: {str(e)}",
            "start_line": line0,
            "end_line": line0,
            "confidence": 0.0
        }


# FastAPI路由端点
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter(prefix="/map", tags=["Sync Mapping"])


class PdfToSourceRequest(BaseModel):
    pdf_path: str
    page: int
    x: float
    y: float
    pdf_snippet: Optional[str] = None
    window: int = 80


class SourceToPdfRequest(BaseModel):
    src_path: str
    line: int
    column: int = 0


@router.post("/pdf-to-source")
async def pdf_to_source(req: PdfToSourceRequest):
    """
    PDF选区 → 源码行范围（三段式精配准）
    """
    # 如果pdf_path是URL，提取file_id并构建文件系统路径
    pdf_path = req.pdf_path
    file_id = None
    if pdf_path.startswith('http'):
        # 从URL提取file_id: http://host:port/paper/{file_id}/preview?format=pdf
        import re
        match = re.search(r'/paper/([^/]+)/preview', pdf_path)
        if match:
            file_id = match.group(1)
            # 构建实际PDF文件路径
            base_dir = Path(__file__).parent
            pdf_path = str(base_dir / 'rendered' / f'{file_id}.pdf')
            logger.info(f"Resolved URL to filesystem path: {pdf_path}")
        else:
            raise HTTPException(status_code=400, detail="Invalid PDF URL format")
    else:
        # 从文件系统路径中提取file_id
        # 例如: /path/to/rendered/file_id.pdf
        match = re.search(r'/rendered/([^/]+)\.pdf$', pdf_path)
        if match:
            file_id = match.group(1)

    # Phase 1: SyncTeX反向定位
    sync_result = synctex_reverse(pdf_path, req.page, req.x, req.y)

    if "error" in sync_result:
        raise HTTPException(status_code=500, detail=sync_result["error"])

    line0 = sync_result["line"]
    src_file = sync_result["file"]

    # 将临时目录路径转换为uploads目录路径
    # 临时路径格式: /tmp/tmpXXXXXX/project/xxx/file.tex
    # 目标路径格式: /path/to/uploads/file_id/file.tex
    if file_id and '/tmp/' in src_file:
        # 提取文件名（相对于project目录）
        # 例如: /tmp/tmpXXX/project/thesis/B.tex -> thesis/B.tex
        if '/project/' in src_file:
            rel_path = src_file.split('/project/')[1]
            # 去除开头的 ./
            rel_path = rel_path.lstrip('./')
            # 构建uploads目录中的实际路径
            base_dir = Path(__file__).parent
            uploads_path = base_dir / 'uploads' / file_id / rel_path
            if uploads_path.exists():
                src_file = str(uploads_path)
                logger.info(f"Converted temp path to uploads path: {src_file}")
            else:
                # 尝试查找主tex文件
                uploads_dir = base_dir / 'uploads' / file_id
                if uploads_dir.exists():
                    # 查找第一个.tex文件
                    tex_files = list(uploads_dir.glob('**/*.tex'))
                    if tex_files:
                        src_file = str(tex_files[0])
                        logger.info(f"Using first tex file in uploads: {src_file}")
                else:
                    logger.warning(f"Could not find uploads directory: {uploads_dir}")

    # Phase 2: 模糊匹配精修
    if req.pdf_snippet:
        refine_result = refine_by_fuzzy(
            src_file,
            line0,
            req.pdf_snippet,
            req.window
        )

        if "error" in refine_result:
            # 精修失败，回退到Phase 1结果
            return {
                "file": src_file,
                "start_line": line0,
                "end_line": line0,
                "confidence": 0.0,
                "method": "synctex_only"
            }

        return {
            "file": src_file,
            "start_line": refine_result["start_line"],
            "end_line": refine_result["end_line"],
            "confidence": refine_result["confidence"],
            "method": "fuzzy_refined"
        }
    else:
        return {
            "file": src_file,
            "start_line": line0,
            "end_line": line0,
            "confidence": 0.0,
            "method": "synctex_only"
        }


@router.post("/source-to-pdf")
async def source_to_pdf(req: SourceToPdfRequest):
    """
    源码行 → PDF坐标
    """
    result = synctex_forward(req.src_path, req.line, req.column)

    if "error" in result:
        raise HTTPException(status_code=500, detail=result["error"])

    return result
