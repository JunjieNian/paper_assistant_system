"""
Overleaf LaTeX编译服务
使用Overleaf Community Edition API或Overleaf服务器实现完整的LaTeX编译
支持源码与预览的双向同步（SyncTeX）
"""
import os
import json
import time
import shutil
import tempfile
import requests
import zipfile
import hashlib
import logging
from typing import Optional, Dict, Any, List, Tuple
from pathlib import Path
import asyncio
import aiohttp
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class OverleafCompiler:
    """
    Overleaf编译器
    支持多种集成方式：
    1. Overleaf Server API（自托管）
    2. Overleaf.com API（需要Pro账号）
    3. ShareLaTeX Community Edition
    """

    def __init__(self, config: Dict[str, Any] = None):
        """
        初始化Overleaf编译器

        Args:
            config: 配置字典，包含：
                - server_url: Overleaf服务器地址
                - api_key: API密钥（如果需要）
                - compile_timeout: 编译超时时间
        """
        self.config = config or {}
        self.server_url = self.config.get('server_url', 'https://www.overleaf.com')
        self.api_key = self.config.get('api_key', '')
        self.compile_timeout = self.config.get('compile_timeout', 60)

        # 缓存目录
        self.cache_dir = Path("./overleaf_cache")
        self.cache_dir.mkdir(exist_ok=True)

        # 项目映射
        self.projects = {}

    def create_project(self, name: str, files: Dict[str, str]) -> Optional[str]:
        """
        创建Overleaf项目

        Args:
            name: 项目名称
            files: 文件字典 {文件路径: 内容}

        Returns:
            项目ID
        """
        try:
            # 创建项目请求
            project_data = {
                'name': name,
                'compiler': 'xelatex',  # 支持中文
                'rootDoc': 'main.tex'
            }

            # 这里需要根据实际的Overleaf API实现
            # 以下是示例代码
            headers = {'Authorization': f'Bearer {self.api_key}'} if self.api_key else {}

            # 创建项目
            response = requests.post(
                f'{self.server_url}/api/v1/projects',
                json=project_data,
                headers=headers
            )

            if response.status_code == 201:
                project_id = response.json().get('project_id')

                # 上传文件
                for filepath, content in files.items():
                    self.upload_file(project_id, filepath, content)

                self.projects[project_id] = {
                    'name': name,
                    'created_at': datetime.now(),
                    'files': list(files.keys())
                }

                return project_id

        except Exception as e:
            logger.error(f"Failed to create Overleaf project: {e}")

        return None

    def upload_file(self, project_id: str, filepath: str, content: str):
        """上传文件到项目"""
        try:
            headers = {'Authorization': f'Bearer {self.api_key}'} if self.api_key else {}

            response = requests.post(
                f'{self.server_url}/api/v1/projects/{project_id}/files',
                json={
                    'path': filepath,
                    'content': content
                },
                headers=headers
            )

            return response.status_code == 200

        except Exception as e:
            logger.error(f"Failed to upload file: {e}")
            return False

    def compile_project(self, project_id: str) -> Optional[bytes]:
        """
        编译项目

        Returns:
            PDF内容的字节数据
        """
        try:
            headers = {'Authorization': f'Bearer {self.api_key}'} if self.api_key else {}

            # 触发编译
            response = requests.post(
                f'{self.server_url}/api/v1/projects/{project_id}/compile',
                headers=headers,
                timeout=self.compile_timeout
            )

            if response.status_code == 200:
                compile_id = response.json().get('compile_id')

                # 等待编译完成
                pdf_url = self._wait_for_compilation(project_id, compile_id)

                if pdf_url:
                    # 下载PDF
                    pdf_response = requests.get(pdf_url, headers=headers)
                    if pdf_response.status_code == 200:
                        return pdf_response.content

        except Exception as e:
            logger.error(f"Compilation failed: {e}")

        return None

    def _wait_for_compilation(self, project_id: str, compile_id: str) -> Optional[str]:
        """等待编译完成"""
        headers = {'Authorization': f'Bearer {self.api_key}'} if self.api_key else {}

        start_time = time.time()
        while time.time() - start_time < self.compile_timeout:
            try:
                response = requests.get(
                    f'{self.server_url}/api/v1/projects/{project_id}/compiles/{compile_id}',
                    headers=headers
                )

                if response.status_code == 200:
                    data = response.json()
                    if data.get('status') == 'success':
                        return data.get('pdf_url')
                    elif data.get('status') == 'error':
                        logger.error(f"Compilation error: {data.get('error')}")
                        return None

            except Exception as e:
                logger.error(f"Status check failed: {e}")

            time.sleep(2)

        logger.error("Compilation timeout")
        return None

    def get_synctex_data(self, project_id: str) -> Optional[Dict]:
        """
        获取SyncTeX数据，用于源码与PDF位置映射

        Returns:
            包含映射信息的字典
        """
        try:
            headers = {'Authorization': f'Bearer {self.api_key}'} if self.api_key else {}

            response = requests.get(
                f'{self.server_url}/api/v1/projects/{project_id}/synctex',
                headers=headers
            )

            if response.status_code == 200:
                return response.json()

        except Exception as e:
            logger.error(f"Failed to get SyncTeX data: {e}")

        return None

    def sync_from_code(self, project_id: str, file: str, line: int, column: int) -> Optional[Dict]:
        """
        从源码位置同步到PDF位置

        Args:
            project_id: 项目ID
            file: 源文件路径
            line: 行号
            column: 列号

        Returns:
            PDF位置信息 {page, x, y}
        """
        try:
            headers = {'Authorization': f'Bearer {self.api_key}'} if self.api_key else {}

            response = requests.post(
                f'{self.server_url}/api/v1/projects/{project_id}/sync/code',
                json={
                    'file': file,
                    'line': line,
                    'column': column
                },
                headers=headers
            )

            if response.status_code == 200:
                return response.json()

        except Exception as e:
            logger.error(f"Sync from code failed: {e}")

        return None

    def sync_from_pdf(self, project_id: str, page: int, x: float, y: float) -> Optional[Dict]:
        """
        从PDF位置同步到源码位置

        Args:
            project_id: 项目ID
            page: PDF页码
            x: X坐标
            y: Y坐标

        Returns:
            源码位置信息 {file, line, column}
        """
        try:
            headers = {'Authorization': f'Bearer {self.api_key}'} if self.api_key else {}

            response = requests.post(
                f'{self.server_url}/api/v1/projects/{project_id}/sync/pdf',
                json={
                    'page': page,
                    'x': x,
                    'y': y
                },
                headers=headers
            )

            if response.status_code == 200:
                return response.json()

        except Exception as e:
            logger.error(f"Sync from PDF failed: {e}")

        return None


class OverleafAlternative:
    """
    Overleaf替代方案
    使用其他在线LaTeX服务或本地服务器
    """

    def __init__(self):
        self.services = {
            'swiftlatex': SwiftLaTeXCompiler(),
            'latexbase': LaTeXBaseCompiler(),
            'papeeria': PapeeriaCompiler()
        }

    def compile(self, tex_content: str, service: str = 'swiftlatex') -> Optional[bytes]:
        """使用指定服务编译"""
        compiler = self.services.get(service)
        if compiler:
            return compiler.compile(tex_content)
        return None


class SwiftLaTeXCompiler:
    """
    SwiftLaTeX编译器
    浏览器端LaTeX编译器，速度快
    """

    def __init__(self):
        self.base_url = "https://www.swiftlatex.com"

    def compile(self, tex_content: str) -> Optional[bytes]:
        """编译LaTeX内容"""
        try:
            # SwiftLaTeX使用WebAssembly在浏览器端编译
            # 这里可以通过API或Selenium自动化实现
            pass
        except Exception as e:
            logger.error(f"SwiftLaTeX compilation failed: {e}")
        return None


class LaTeXBaseCompiler:
    """
    LaTeX Base编译器
    RESTful API服务
    """

    def __init__(self):
        self.base_url = "https://latex.ytotech.com"

    def compile(self, tex_content: str) -> Optional[bytes]:
        """编译LaTeX内容"""
        try:
            response = requests.post(
                f"{self.base_url}/builds/sync",
                json={
                    "compiler": "xelatex",
                    "resources": [
                        {
                            "path": "main.tex",
                            "content": tex_content
                        }
                    ]
                },
                headers={"Content-Type": "application/json"}
            )

            if response.status_code == 200:
                result = response.json()
                if result.get("status") == "success":
                    pdf_base64 = result.get("pdf")
                    if pdf_base64:
                        import base64
                        return base64.b64decode(pdf_base64)

        except Exception as e:
            logger.error(f"LaTeX Base compilation failed: {e}")

        return None


class PapeeriaCompiler:
    """
    Papeeria编译器
    在线LaTeX编辑器API
    """

    def __init__(self):
        self.base_url = "https://www.papeeria.com"

    def compile(self, tex_content: str) -> Optional[bytes]:
        """编译LaTeX内容"""
        # Papeeria需要账号和API密钥
        pass


class OverleafProjectManager:
    """
    Overleaf项目管理器
    管理项目生命周期和缓存
    """

    def __init__(self, overleaf_compiler: OverleafCompiler):
        self.compiler = overleaf_compiler
        self.projects_db = Path("./overleaf_projects.json")
        self.load_projects()

    def load_projects(self):
        """加载项目数据库"""
        if self.projects_db.exists():
            with open(self.projects_db, 'r') as f:
                self.projects = json.load(f)
        else:
            self.projects = {}

    def save_projects(self):
        """保存项目数据库"""
        with open(self.projects_db, 'w') as f:
            json.dump(self.projects, f, indent=2)

    def create_from_zip(self, zip_path: str, project_name: str) -> Optional[str]:
        """从ZIP文件创建项目"""
        files = {}

        with zipfile.ZipFile(zip_path, 'r') as zf:
            for file_info in zf.filelist:
                if not file_info.is_dir() and file_info.filename.endswith('.tex'):
                    content = zf.read(file_info).decode('utf-8', errors='ignore')
                    files[file_info.filename] = content

        if files:
            project_id = self.compiler.create_project(project_name, files)
            if project_id:
                self.projects[project_id] = {
                    'name': project_name,
                    'created_at': datetime.now().isoformat(),
                    'zip_path': zip_path
                }
                self.save_projects()
                return project_id

        return None

    def compile_and_sync(self, project_id: str) -> Dict[str, Any]:
        """
        编译项目并返回同步信息

        Returns:
            {
                'pdf': bytes,
                'synctex': Dict,  # 源码与PDF映射
                'logs': List[str]  # 编译日志
            }
        """
        pdf_data = self.compiler.compile_project(project_id)
        synctex_data = self.compiler.get_synctex_data(project_id)

        return {
            'pdf': pdf_data,
            'synctex': synctex_data,
            'logs': []
        }

    def cleanup_old_projects(self, max_age_hours: int = 24):
        """清理过期项目"""
        now = datetime.now()
        to_delete = []

        for project_id, info in self.projects.items():
            created_at = datetime.fromisoformat(info['created_at'])
            if now - created_at > timedelta(hours=max_age_hours):
                to_delete.append(project_id)

        for project_id in to_delete:
            del self.projects[project_id]

        self.save_projects()
        return len(to_delete)


class SmartLatexCompiler:
    """
    智能LaTeX编译器
    自动选择最佳编译方案
    """

    def __init__(self):
        self.compilers = []
        self._init_compilers()

    def _init_compilers(self):
        """初始化所有可用编译器"""

        # 1. 尝试Overleaf
        try:
            overleaf = OverleafCompiler()
            self.compilers.append(('overleaf', overleaf))
        except:
            pass

        # 2. 尝试LaTeX Base
        try:
            latexbase = LaTeXBaseCompiler()
            self.compilers.append(('latexbase', latexbase))
        except:
            pass

        # 3. 尝试SwiftLaTeX
        try:
            swift = SwiftLaTeXCompiler()
            self.compilers.append(('swiftlatex', swift))
        except:
            pass

    def compile(self, tex_content: str, preferred: Optional[str] = None) -> Tuple[Optional[bytes], str]:
        """
        智能编译

        Returns:
            (PDF数据, 使用的编译器)
        """
        # 如果指定了首选编译器
        if preferred:
            for name, compiler in self.compilers:
                if name == preferred:
                    if hasattr(compiler, 'compile'):
                        result = compiler.compile(tex_content)
                        if result:
                            return result, name

        # 尝试所有编译器
        for name, compiler in self.compilers:
            try:
                if hasattr(compiler, 'compile'):
                    result = compiler.compile(tex_content)
                    if result:
                        return result, name
            except Exception as e:
                logger.warning(f"{name} failed: {e}")

        return None, 'none'