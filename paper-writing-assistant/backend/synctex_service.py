"""
SyncTeX 服务
提供 LaTeX 源码与 PDF 之间的双向定位功能
"""
import os
import re
import subprocess
import logging
from typing import Optional, Dict, Any
from pathlib import Path

logger = logging.getLogger(__name__)


class SyncTexService:
    """SyncTeX 双向定位服务"""

    def __init__(self):
        """初始化 SyncTeX 服务"""
        # 检查 synctex 命令是否可用
        self.synctex_available = self._check_synctex()

    def _check_synctex(self) -> bool:
        """检查 synctex 命令是否可用"""
        try:
            result = subprocess.run(
                ['synctex', '--version'],
                capture_output=True,
                text=True,
                timeout=5
            )
            if result.returncode == 0:
                logger.info(f"SyncTeX available: {result.stdout.split()[0] if result.stdout else 'version unknown'}")
                return True
        except (FileNotFoundError, subprocess.TimeoutExpired) as e:
            logger.warning(f"SyncTeX not available: {e}")
        return False

    def forward_search(
        self,
        pdf_path: str,
        tex_file: str,
        line: int,
        column: int = 0
    ) -> Optional[Dict[str, Any]]:
        """
        正向搜索：从源码位置 → PDF 坐标

        Args:
            pdf_path: PDF 文件路径
            tex_file: TeX 源文件路径（相对于项目根目录）
            line: 源码行号（1-based）
            column: 源码列号（0-based，可选）

        Returns:
            包含 page, x, y, h 的字典，如果失败返回 None
        """
        if not self.synctex_available:
            logger.error("SyncTeX command not available")
            return None

        if not os.path.exists(pdf_path):
            logger.error(f"PDF file not found: {pdf_path}")
            return None

        try:
            # 使用绝对路径
            pdf_abs_path = os.path.abspath(pdf_path)
            pdf_dir = os.path.dirname(pdf_abs_path)

            # synctex view -i line:column:file -o output.pdf
            cmd = [
                'synctex', 'view',
                '-i', f'{line}:{column}:{tex_file}',
                '-o', pdf_abs_path
            ]

            logger.info(f"Running SyncTeX forward: {' '.join(cmd)}")
            logger.info(f"Working directory: {pdf_dir}")

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=10,
                cwd=pdf_dir
            )

            output = result.stdout + result.stderr

            # 解析输出
            # 示例输出：
            # Page:3
            # x:133.768356
            # y:720.096252
            # h:7.50002
            # W:469.754990
            # v:7.50002

            page_match = re.search(r'Page:(\d+)', output)
            x_match = re.search(r'x:([\d.]+)', output)
            y_match = re.search(r'y:([\d.]+)', output)
            h_match = re.search(r'h:([\d.]+)', output)

            if page_match and x_match and y_match:
                return {
                    'page': int(page_match.group(1)),
                    'x': float(x_match.group(1)),
                    'y': float(y_match.group(1)),
                    'h': float(h_match.group(1)) if h_match else 12.0
                }
            else:
                logger.warning(f"Failed to parse SyncTeX output: {output}")
                return None

        except subprocess.TimeoutExpired:
            logger.error("SyncTeX forward search timeout")
            return None
        except Exception as e:
            logger.error(f"SyncTeX forward search error: {e}")
            return None

    def _adjust_line_number(self, file_path: str, line_number: int, pdf_dir: str) -> int:
        """
        智能调整行号，跳过空行和特殊LaTeX命令

        Args:
            file_path: TeX 源文件路径（可能是相对路径或绝对路径）
            line_number: SyncTeX 返回的原始行号
            pdf_dir: PDF 所在目录（用于解析相对路径）

        Returns:
            调整后的行号
        """
        try:
            # 尝试多种路径解析方式
            possible_paths = [
                file_path,  # 原始路径
                os.path.join(pdf_dir, file_path),  # 相对于 PDF 目录
                os.path.abspath(file_path),  # 绝对路径
            ]

            tex_file_path = None
            for path in possible_paths:
                if os.path.exists(path):
                    tex_file_path = path
                    break

            if not tex_file_path:
                logger.warning(f"Cannot find TeX file: {file_path}, using original line number")
                return line_number

            # 读取文件内容
            with open(tex_file_path, 'r', encoding='utf-8', errors='ignore') as f:
                lines = f.readlines()

            # 跳过的行模式
            skip_patterns = [
                r'^\s*$',  # 空行
                r'^\s*%',  # 注释行
                r'^\s*\\newpage\s*$',  # \newpage
                r'^\s*\\clearpage\s*$',  # \clearpage
                r'^\s*\\pagebreak\s*$',  # \pagebreak
                r'^\s*\\vspace',  # 垂直间距命令
                r'^\s*\\hspace',  # 水平间距命令
            ]

            # 从当前行开始向下查找，最多查找6行
            max_offset = 6
            for offset in range(max_offset):
                adjusted_line = line_number + offset

                # 确保不越界
                if adjusted_line > len(lines):
                    break

                # 获取行内容（行号是1-based，列表是0-based）
                line_content = lines[adjusted_line - 1] if adjusted_line > 0 else ""

                # 检查是否应该跳过这一行
                should_skip = any(re.match(pattern, line_content) for pattern in skip_patterns)

                if not should_skip:
                    if offset > 0:
                        logger.info(f"Line adjusted: {line_number} -> {adjusted_line} (skipped {offset} lines)")
                    return adjusted_line

            # 如果所有行都被跳过，返回原始行号
            logger.warning(f"All lines skipped in range {line_number}-{line_number + max_offset}, using original line")
            return line_number

        except Exception as e:
            logger.error(f"Error adjusting line number: {e}")
            return line_number

    def reverse_search(
        self,
        pdf_path: str,
        page: int,
        x: float,
        y: float
    ) -> Optional[Dict[str, Any]]:
        """
        反向搜索：从 PDF 坐标 → 源码位置

        Args:
            pdf_path: PDF 文件路径
            page: PDF 页码（1-based）
            x: PDF 页面 X 坐标（pt）
            y: PDF 页面 Y 坐标（pt）

        Returns:
            包含 file, line, column 的字典，如果失败返回 None
        """
        if not self.synctex_available:
            logger.error("SyncTeX command not available")
            return None

        if not os.path.exists(pdf_path):
            logger.error(f"PDF file not found: {pdf_path}")
            return None

        try:
            # 使用绝对路径
            pdf_abs_path = os.path.abspath(pdf_path)
            pdf_dir = os.path.dirname(pdf_abs_path)

            # synctex edit -o page:x:y:output.pdf
            cmd = [
                'synctex', 'edit',
                '-o', f'{page}:{x}:{y}:{pdf_abs_path}'
            ]

            logger.info(f"Running SyncTeX reverse: {' '.join(cmd)}")
            logger.info(f"Working directory: {pdf_dir}")

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=10,
                cwd=pdf_dir
            )

            output = result.stdout + result.stderr

            # 解析输出
            # 示例输出：
            # Input:/path/to/file.tex
            # Line:42
            # Column:15

            input_match = re.search(r'Input:\s*(.+)', output)
            line_match = re.search(r'Line:(\d+)', output)
            column_match = re.search(r'Column:(\d+)', output)

            if input_match and line_match:
                file_path_abs = input_match.group(1).strip()
                original_line = int(line_match.group(1))

                # 🎯 智能调整行号（跳过空行和特殊命令）
                adjusted_line = self._adjust_line_number(file_path_abs, original_line, pdf_dir)

                # 转换为相对路径
                try:
                    file_path = os.path.relpath(file_path_abs, os.path.dirname(pdf_path))
                except ValueError:
                    # 如果无法转换为相对路径，使用basename
                    file_path = os.path.basename(file_path_abs)

                return {
                    'file': file_path,
                    'line': adjusted_line,
                    'column': int(column_match.group(1)) if column_match else 0
                }
            else:
                logger.warning(f"Failed to parse SyncTeX reverse output: {output}")
                return None

        except subprocess.TimeoutExpired:
            logger.error("SyncTeX reverse search timeout")
            return None
        except Exception as e:
            logger.error(f"SyncTeX reverse search error: {e}")
            return None

    def find_synctex_file(self, pdf_path: str) -> Optional[str]:
        """
        查找与 PDF 对应的 synctex.gz 文件

        Args:
            pdf_path: PDF 文件路径

        Returns:
            synctex.gz 文件路径，如果不存在返回 None
        """
        base_name = os.path.splitext(pdf_path)[0]
        synctex_gz = f"{base_name}.synctex.gz"
        synctex = f"{base_name}.synctex"

        if os.path.exists(synctex_gz):
            return synctex_gz
        elif os.path.exists(synctex):
            return synctex

        # 在同目录下搜索
        pdf_dir = os.path.dirname(pdf_path)
        for f in os.listdir(pdf_dir):
            if f.endswith('.synctex.gz') or f.endswith('.synctex'):
                return os.path.join(pdf_dir, f)

        return None

    def get_main_tex_file(self, pdf_path: str) -> Optional[str]:
        """
        从 synctex 文件中提取主 TeX 文件名

        Args:
            pdf_path: PDF 文件路径

        Returns:
            主 TeX 文件名（如 "main.tex" 或 "B.tex"），如果失败返回 None
        """
        synctex_file = self.find_synctex_file(pdf_path)
        if not synctex_file:
            return None

        try:
            import gzip
            open_func = gzip.open if synctex_file.endswith('.gz') else open

            with open_func(synctex_file, 'rt', encoding='utf-8', errors='ignore') as f:
                # 读取前几行查找 Input:1: 行（这是主文件）
                for line in f:
                    if line.startswith('Input:1:'):
                        # 格式: Input:1:/path/to/file.tex
                        file_path = line.split(':', 2)[2].strip()
                        # 提取文件名
                        file_name = os.path.basename(file_path)
                        logger.info(f"Detected main TeX file: {file_name}")
                        return file_name
                    if line.startswith('Input:2:'):
                        # 已经超过了主文件
                        break
        except Exception as e:
            logger.error(f"Failed to extract main TeX file: {e}")

        return None


# 全局单例
_synctex_service = None


def get_synctex_service() -> SyncTexService:
    """获取 SyncTeX 服务单例"""
    global _synctex_service
    if _synctex_service is None:
        _synctex_service = SyncTexService()
    return _synctex_service
