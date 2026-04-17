"""
在线LaTeX编译服务
集成多个可用的在线LaTeX编译API
实现源码与预览的实时同步
"""
import os
import json
import time
import base64
import shutil
import tempfile
import requests
import zipfile
import logging
import hashlib
from typing import Optional, Dict, Any, List, Tuple
from pathlib import Path
from urllib.parse import quote

logger = logging.getLogger(__name__)


class LatexOnlineCompiler:
    """
    LaTeX.Online服务
    免费、无需注册的在线LaTeX编译
    """

    def __init__(self):
        self.base_url = "https://latexonline.cc"
        self.cache_dir = Path("./latex_online_cache")
        self.cache_dir.mkdir(exist_ok=True)

    def compile_from_text(self, tex_content: str, output_path: str) -> bool:
        """
        编译LaTeX文本

        Args:
            tex_content: LaTeX源码
            output_path: 输出PDF路径

        Returns:
            是否成功
        """
        try:
            # LaTeX.Online需要通过URL或GitHub gist提供内容
            # 这里使用创建临时Gist的方式

            # 方法1: 使用command参数直接编译（有长度限制）
            if len(tex_content) < 2000:
                # 对于短文档，可以直接通过URL参数传递
                encoded_content = quote(tex_content)
                compile_url = f"{self.base_url}/compile?text={encoded_content}"

                response = requests.get(compile_url, timeout=60, stream=True)
                if response.status_code == 200:
                    with open(output_path, 'wb') as f:
                        for chunk in response.iter_content(chunk_size=8192):
                            f.write(chunk)
                    logger.info(f"PDF compiled successfully: {output_path}")
                    return True

            # 方法2: 使用GitHub Gist（需要token，这里作为示例）
            # gist_url = self._create_gist(tex_content)
            # if gist_url:
            #     compile_url = f"{self.base_url}/compile?git={gist_url}"
            #     ...

        except Exception as e:
            logger.error(f"LaTeX.Online compilation failed: {e}")

        return False

    def compile_from_url(self, tex_url: str, output_path: str) -> bool:
        """
        从URL编译LaTeX文件

        Args:
            tex_url: .tex文件的URL
            output_path: 输出PDF路径
        """
        try:
            compile_url = f"{self.base_url}/compile?url={quote(tex_url)}"
            response = requests.get(compile_url, timeout=60, stream=True)

            if response.status_code == 200:
                with open(output_path, 'wb') as f:
                    for chunk in response.iter_content(chunk_size=8192):
                        f.write(chunk)
                return True

        except Exception as e:
            logger.error(f"URL compilation failed: {e}")

        return False


class LatexCGICompiler:
    """
    LaTeX CGI服务
    另一个免费的在线LaTeX编译服务
    """

    def __init__(self):
        self.base_url = "https://latex.ytotech.com"

    def compile(self, tex_content: str) -> Optional[bytes]:
        """编译LaTeX内容，返回PDF字节"""
        try:
            # 准备请求数据
            compile_data = {
                "compiler": "xelatex",  # 支持中文
                "resources": [
                    {
                        "path": "main.tex",
                        "content": tex_content
                    }
                ]
            }

            # 发送编译请求
            response = requests.post(
                f"{self.base_url}/builds/sync",
                json=compile_data,
                headers={"Content-Type": "application/json"},
                timeout=60
            )

            if response.status_code == 200:
                result = response.json()
                if result.get("status") == "success":
                    # 获取base64编码的PDF
                    pdf_base64 = result.get("pdf")
                    if pdf_base64:
                        return base64.b64decode(pdf_base64)
                else:
                    logger.error(f"Compilation error: {result.get('error')}")

        except Exception as e:
            logger.error(f"LaTeX CGI compilation failed: {e}")

        return None


class QuickLatexCompiler:
    """
    QuickLaTeX服务
    主要用于数学公式，但也可以编译小文档
    """

    def __init__(self):
        self.base_url = "https://quicklatex.com"

    def compile_formula(self, formula: str) -> Optional[str]:
        """
        编译数学公式，返回图片URL

        适合快速预览数学公式
        """
        try:
            data = {
                "formula": formula,
                "fsize": "17px",
                "fcolor": "000000",
                "mode": "0",
                "out": "1",
                "remhost": "quicklatex.com"
            }

            response = requests.post(
                f"{self.base_url}/latex3.f",
                data=data,
                timeout=30
            )

            if response.status_code == 200:
                # 解析响应获取图片URL
                lines = response.text.strip().split('\n')
                if len(lines) > 1 and lines[0] == '0':
                    return lines[1].split()[0]

        except Exception as e:
            logger.error(f"QuickLaTeX compilation failed: {e}")

        return None


class TexRendererService:
    """
    Tex渲染服务
    集成多个在线服务，提供统一接口
    """

    def __init__(self):
        self.latex_online = LatexOnlineCompiler()
        self.latex_cgi = LatexCGICompiler()
        self.quick_latex = QuickLatexCompiler()
        self.cache_dir = Path("./tex_renderer_cache")
        self.cache_dir.mkdir(exist_ok=True)

    def render_document(
        self,
        tex_content: str,
        output_dir: str,
        file_id: str,
        service: str = "auto"
    ) -> Dict[str, Any]:
        """
        渲染LaTeX文档

        Args:
            tex_content: LaTeX源码
            output_dir: 输出目录
            file_id: 文件ID
            service: 指定服务或"auto"自动选择

        Returns:
            {
                'success': bool,
                'pdf_path': str,
                'service': str,
                'sync_data': dict  # 源码映射数据
            }
        """
        output_path = os.path.join(output_dir, f"{file_id}.pdf")

        # 检查缓存
        cache_key = hashlib.md5(tex_content.encode()).hexdigest()
        cached_pdf = self.cache_dir / f"{cache_key}.pdf"

        if cached_pdf.exists():
            shutil.copy2(cached_pdf, output_path)
            logger.info(f"Using cached PDF: {output_path}")
            return {
                'success': True,
                'pdf_path': output_path,
                'service': 'cache',
                'sync_data': self._generate_sync_data(tex_content)
            }

        # 尝试不同的服务
        services = []

        if service == "auto" or service == "latex_online":
            services.append(("latex_online", self._try_latex_online))

        if service == "auto" or service == "latex_cgi":
            services.append(("latex_cgi", self._try_latex_cgi))

        for service_name, compile_func in services:
            try:
                logger.info(f"Trying {service_name}...")
                success = compile_func(tex_content, output_path)

                if success:
                    # 缓存结果
                    if os.path.exists(output_path):
                        shutil.copy2(output_path, cached_pdf)

                    return {
                        'success': True,
                        'pdf_path': output_path,
                        'service': service_name,
                        'sync_data': self._generate_sync_data(tex_content)
                    }

            except Exception as e:
                logger.warning(f"{service_name} failed: {e}")
                continue

        return {
            'success': False,
            'pdf_path': None,
            'service': None,
            'sync_data': None
        }

    def _try_latex_online(self, tex_content: str, output_path: str) -> bool:
        """尝试使用LaTeX.Online"""
        return self.latex_online.compile_from_text(tex_content, output_path)

    def _try_latex_cgi(self, tex_content: str, output_path: str) -> bool:
        """尝试使用LaTeX CGI"""
        pdf_data = self.latex_cgi.compile(tex_content)
        if pdf_data:
            with open(output_path, 'wb') as f:
                f.write(pdf_data)
            return True
        return False

    def _generate_sync_data(self, tex_content: str) -> Dict[str, Any]:
        """
        生成源码与PDF的映射数据

        这是一个简化版本，实际的SyncTeX需要编译器支持
        """
        lines = tex_content.split('\n')
        sections = []
        current_page = 1
        lines_per_page = 40  # 估算每页行数

        # 查找章节标记
        section_commands = [
            r'\chapter', r'\section', r'\subsection',
            r'\subsubsection', r'\paragraph'
        ]

        for i, line in enumerate(lines):
            for cmd in section_commands:
                if cmd in line and '{' in line and '}' in line:
                    # 提取标题
                    start = line.find('{') + 1
                    end = line.find('}', start)
                    if end > start:
                        title = line[start:end]
                        estimated_page = (i // lines_per_page) + 1

                        sections.append({
                            'line': i + 1,
                            'title': title,
                            'type': cmd[1:],
                            'page': estimated_page,
                            'y_position': (i % lines_per_page) * 20  # 估算Y坐标
                        })

        return {
            'sections': sections,
            'total_lines': len(lines),
            'estimated_pages': (len(lines) // lines_per_page) + 1
        }


class SourcePreviewSync:
    """
    源码与预览同步管理器
    实现双向跳转功能
    """

    def __init__(self):
        self.sync_cache = {}

    def register_document(self, file_id: str, tex_content: str, sync_data: Dict):
        """注册文档同步信息"""
        self.sync_cache[file_id] = {
            'content': tex_content,
            'sync_data': sync_data,
            'lines': tex_content.split('\n')
        }

    def source_to_preview(self, file_id: str, line: int, column: int = 0) -> Dict:
        """
        从源码位置跳转到预览位置

        Returns:
            {'page': int, 'x': float, 'y': float}
        """
        if file_id not in self.sync_cache:
            return {'page': 1, 'x': 0, 'y': 0}

        doc = self.sync_cache[file_id]
        sync_data = doc['sync_data']

        # 查找最近的章节
        sections = sync_data.get('sections', [])
        page = 1
        y_position = 0

        for section in sections:
            if section['line'] <= line:
                page = section['page']
                # 估算Y位置
                lines_in_page = line - section['line']
                y_position = section['y_position'] + (lines_in_page * 20)
            else:
                break

        # 估算X位置（基于列）
        x_position = column * 7  # 假设每个字符7像素

        return {
            'page': page,
            'x': x_position,
            'y': y_position,
            'highlight': True
        }

    def preview_to_source(self, file_id: str, page: int, x: float, y: float) -> Dict:
        """
        从预览位置跳转到源码位置

        Returns:
            {'file': str, 'line': int, 'column': int}
        """
        if file_id not in self.sync_cache:
            return {'file': 'main.tex', 'line': 1, 'column': 0}

        doc = self.sync_cache[file_id]
        sync_data = doc['sync_data']

        # 根据页码和Y坐标估算行号
        lines_per_page = 40
        estimated_line = (page - 1) * lines_per_page + int(y / 20)

        # 查找最近的章节以获得更准确的位置
        sections = sync_data.get('sections', [])
        for i, section in enumerate(sections):
            if section['page'] == page:
                # 在该章节内估算
                if i + 1 < len(sections):
                    next_section = sections[i + 1]
                    if estimated_line > next_section['line']:
                        estimated_line = next_section['line'] - 1

        # 确保行号在有效范围内
        total_lines = len(doc['lines'])
        estimated_line = max(1, min(estimated_line, total_lines))

        # 估算列号（基于X坐标）
        estimated_column = int(x / 7)

        return {
            'file': 'main.tex',
            'line': estimated_line,
            'column': estimated_column,
            'highlight': True
        }

    def get_outline(self, file_id: str) -> List[Dict]:
        """获取文档大纲"""
        if file_id not in self.sync_cache:
            return []

        sync_data = self.sync_cache[file_id]['sync_data']
        sections = sync_data.get('sections', [])

        outline = []
        for section in sections:
            outline.append({
                'title': section['title'],
                'type': section['type'],
                'line': section['line'],
                'page': section['page'],
                'level': self._get_section_level(section['type'])
            })

        return outline

    def _get_section_level(self, section_type: str) -> int:
        """获取章节级别"""
        levels = {
            'chapter': 1,
            'section': 2,
            'subsection': 3,
            'subsubsection': 4,
            'paragraph': 5
        }
        return levels.get(section_type, 6)