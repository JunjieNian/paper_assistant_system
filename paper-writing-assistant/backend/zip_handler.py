"""
ZIP文件处理模块
用于解压论文项目压缩包并提取相关文件
"""
import os
import zipfile
import shutil
import logging
from typing import Dict, Any, List, Optional

# PyMuPDF 作为可选依赖
try:
    import fitz  # PyMuPDF
    HAS_PYMUPDF = True
except ImportError:
    HAS_PYMUPDF = False

logger = logging.getLogger(__name__)


class ZipHandler:
    """ZIP文件处理器"""

    def __init__(self):
        self.supported_extensions = {
            'tex': ['.tex'],
            'pdf': ['.pdf'],
            'image': ['.png', '.jpg', '.jpeg', '.eps', '.svg'],
            'bib': ['.bib'],
            'style': ['.sty', '.cls']
        }

    def extract_zip(self, zip_path: str, extract_dir: str) -> Dict[str, Any]:
        """
        解压ZIP文件并分类文件

        Args:
            zip_path: ZIP文件路径
            extract_dir: 解压目标目录

        Returns:
            包含文件分类信息的字典
        """
        try:
            # 创建解压目录
            os.makedirs(extract_dir, exist_ok=True)

            # 解压文件
            with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                zip_ref.extractall(extract_dir)

            # 分类文件
            files_info = self._classify_files(extract_dir)

            logger.info(f"成功解压ZIP文件，共{files_info['total_files']}个文件")

            return {
                'success': True,
                'extract_dir': extract_dir,
                **files_info
            }

        except Exception as e:
            logger.error(f"ZIP文件解压失败: {e}")
            return {
                'success': False,
                'error': str(e)
            }

    def _classify_files(self, directory: str) -> Dict[str, Any]:
        """分类目录中的文件"""
        classified = {
            'tex_files': [],
            'pdf_files': [],
            'image_files': [],
            'bib_files': [],
            'style_files': [],
            'other_files': [],
            'total_files': 0
        }

        for root, dirs, files in os.walk(directory):
            # 跳过隐藏目录和__MACOSX
            dirs[:] = [d for d in dirs if not d.startswith('.') and d != '__MACOSX']

            for file in files:
                # 跳过隐藏文件
                if file.startswith('.'):
                    continue

                file_path = os.path.join(root, file)
                rel_path = os.path.relpath(file_path, directory)
                ext = os.path.splitext(file)[1].lower()

                classified['total_files'] += 1

                if ext in self.supported_extensions['tex']:
                    classified['tex_files'].append(rel_path)
                elif ext in self.supported_extensions['pdf']:
                    classified['pdf_files'].append(rel_path)
                elif ext in self.supported_extensions['image']:
                    classified['image_files'].append(rel_path)
                elif ext in self.supported_extensions['bib']:
                    classified['bib_files'].append(rel_path)
                elif ext in self.supported_extensions['style']:
                    classified['style_files'].append(rel_path)
                else:
                    classified['other_files'].append(rel_path)

        return classified

    def find_main_tex(self, tex_files: List[str], extract_dir: str) -> Optional[str]:
        """
        找到主.tex文件（包含\\documentclass的文件）

        Args:
            tex_files: .tex文件列表
            extract_dir: 解压目录

        Returns:
            主.tex文件的路径
        """
        for tex_file in tex_files:
            tex_path = os.path.join(extract_dir, tex_file)
            try:
                with open(tex_path, 'r', encoding='utf-8', errors='ignore') as f:
                    content = f.read(1000)  # 只读前1000字符
                    if '\\documentclass' in content:
                        return tex_file
            except:
                continue

        # 如果没找到，返回第一个.tex文件
        return tex_files[0] if tex_files else None

    def extract_pdf_text(self, pdf_path: str) -> str:
        """
        从PDF文件提取文本内容

        Args:
            pdf_path: PDF文件路径

        Returns:
            提取的文本内容
        """
        if not HAS_PYMUPDF:
            logger.warning("PyMuPDF 未安装，无法提取 PDF 文本")
            return ""

        try:
            doc = fitz.open(pdf_path)
            text = ""
            for page in doc:
                text += page.get_text()
            doc.close()
            return text
        except Exception as e:
            logger.error(f"PDF文本提取失败: {e}")
            return ""

    def get_pdf_page_count(self, pdf_path: str) -> int:
        """获取PDF页数"""
        if not HAS_PYMUPDF:
            logger.warning("PyMuPDF 未安装，无法获取 PDF 页数")
            return 0

        try:
            doc = fitz.open(pdf_path)
            count = len(doc)
            doc.close()
            return count
        except:
            return 0

    def cleanup_extract_dir(self, extract_dir: str):
        """清理解压目录"""
        try:
            if os.path.exists(extract_dir):
                shutil.rmtree(extract_dir)
                logger.info(f"清理解压目录: {extract_dir}")
        except Exception as e:
            logger.error(f"清理目录失败: {e}")
