"""
Overleaf Community Edition集成
与本地Overleaf实例交互
"""
import os
import json
import requests
import tempfile
import zipfile
import logging
from typing import Optional, Dict, Any, List
from pathlib import Path
import base64

logger = logging.getLogger(__name__)


class OverleafLocalIntegration:
    """
    与本地Overleaf Community Edition实例集成
    """

    def __init__(self, overleaf_url: str = "http://localhost:8080"):
        """
        初始化Overleaf集成

        Args:
            overleaf_url: Overleaf实例的URL
        """
        self.overleaf_url = overleaf_url
        self.temp_dir = Path("./overleaf_temp")
        self.temp_dir.mkdir(exist_ok=True)

    def check_connection(self) -> bool:
        """
        检查Overleaf服务是否可用
        """
        try:
            response = requests.get(self.overleaf_url, timeout=5)
            return response.status_code == 200
        except Exception as e:
            logger.error(f"Cannot connect to Overleaf: {e}")
            return False

    def create_project_package(
        self,
        tex_content: str,
        project_name: str,
        additional_files: Optional[Dict[str, bytes]] = None
    ) -> str:
        """
        创建一个可以导入到Overleaf的项目包

        Args:
            tex_content: LaTeX源码
            project_name: 项目名称
            additional_files: 额外的文件（如图片）

        Returns:
            ZIP文件路径
        """
        try:
            # 创建临时目录
            project_dir = self.temp_dir / project_name
            project_dir.mkdir(exist_ok=True)

            # 写入主LaTeX文件
            main_tex = project_dir / "main.tex"
            with open(main_tex, 'w', encoding='utf-8') as f:
                f.write(tex_content)

            # 写入额外文件
            if additional_files:
                for filename, content in additional_files.items():
                    file_path = project_dir / filename
                    file_path.parent.mkdir(parents=True, exist_ok=True)
                    with open(file_path, 'wb') as f:
                        f.write(content)

            # 创建ZIP包
            zip_path = self.temp_dir / f"{project_name}.zip"
            with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
                for file_path in project_dir.rglob('*'):
                    if file_path.is_file():
                        arcname = file_path.relative_to(project_dir)
                        zipf.write(file_path, arcname)

            logger.info(f"Created project package: {zip_path}")
            return str(zip_path)

        except Exception as e:
            logger.error(f"Failed to create project package: {e}")
            raise

    def generate_import_url(self, project_name: str, tex_content: str) -> str:
        """
        生成Overleaf导入URL

        由于Overleaf CE不支持直接API导入，
        这里生成一个用户可以手动使用的导入指南
        """
        # 创建项目包
        zip_path = self.create_project_package(tex_content, project_name)

        # 生成说明
        import_instructions = {
            'overleaf_url': self.overleaf_url,
            'project_package': zip_path,
            'instructions': [
                f'1. 打开Overleaf: {self.overleaf_url}',
                '2. 登录您的账号',
                '3. 点击"New Project" > "Upload Project"',
                f'4. 选择文件: {zip_path}',
                '5. 点击"Upload"完成导入'
            ]
        }

        return json.dumps(import_instructions, ensure_ascii=False, indent=2)

    def create_edit_button_html(self, tex_content: str, project_name: str) -> str:
        """
        创建一个"在Overleaf中编辑"的HTML按钮

        Returns:
            HTML代码
        """
        # 创建项目包
        zip_path = self.create_project_package(tex_content, project_name)

        html = f"""
        <div style="margin: 20px 0;">
            <a href="{self.overleaf_url}" target="_blank"
               style="display: inline-block; padding: 10px 20px;
                      background-color: #4CAF50; color: white;
                      text-decoration: none; border-radius: 4px;">
                在Overleaf中编辑
            </a>
            <p style="margin-top: 10px; color: #666;">
                请在Overleaf中上传项目包：<br>
                <code>{zip_path}</code>
            </p>
        </div>
        """
        return html


class OverleafProjectSync:
    """
    Overleaf项目同步管理
    """

    def __init__(self, overleaf_url: str = "http://localhost:8080"):
        self.overleaf_url = overleaf_url
        self.projects_cache = {}

    def export_to_overleaf_format(
        self,
        file_id: str,
        upload_dir: str,
        output_dir: str
    ) -> Dict[str, Any]:
        """
        将paper-writing-assistant的项目导出为Overleaf格式

        Args:
            file_id: 文件ID
            upload_dir: 上传目录
            output_dir: 输出目录

        Returns:
            导出结果
        """
        try:
            project_dir = os.path.join(upload_dir, file_id)
            export_path = os.path.join(output_dir, f"{file_id}_overleaf.zip")

            # 创建ZIP包
            with zipfile.ZipFile(export_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
                if os.path.isdir(project_dir):
                    # 项目目录
                    for root, dirs, files in os.walk(project_dir):
                        for file in files:
                            file_path = os.path.join(root, file)
                            arc_path = os.path.relpath(file_path, project_dir)
                            zipf.write(file_path, arc_path)
                else:
                    # 单个文件
                    tex_file = os.path.join(upload_dir, f"{file_id}.tex")
                    if os.path.exists(tex_file):
                        zipf.write(tex_file, "main.tex")

            return {
                'success': True,
                'export_path': export_path,
                'overleaf_url': self.overleaf_url,
                'message': f'项目已导出，请在Overleaf中上传: {export_path}'
            }

        except Exception as e:
            logger.error(f"Export to Overleaf failed: {e}")
            return {
                'success': False,
                'error': str(e)
            }

    def get_import_instructions(self) -> Dict[str, Any]:
        """
        获取导入到Overleaf的说明
        """
        return {
            'method': 'manual',
            'steps': [
                {
                    'step': 1,
                    'action': '登录Overleaf',
                    'url': self.overleaf_url
                },
                {
                    'step': 2,
                    'action': '创建新项目',
                    'detail': '点击 "New Project" > "Upload Project"'
                },
                {
                    'step': 3,
                    'action': '上传ZIP文件',
                    'detail': '选择导出的项目ZIP文件'
                },
                {
                    'step': 4,
                    'action': '开始编辑',
                    'detail': '项目将自动打开，可以开始编辑和编译'
                }
            ],
            'features': [
                '实时预览',
                '协作编辑',
                '版本控制',
                '完整的LaTeX环境',
                '支持中文（XeLaTeX）'
            ]
        }


class OverleafCompileProxy:
    """
    Overleaf编译代理
    通过Overleaf进行LaTeX编译
    """

    def __init__(self, overleaf_url: str = "http://localhost:8080"):
        self.overleaf_url = overleaf_url
        self.integration = OverleafLocalIntegration(overleaf_url)

    def compile_via_overleaf(
        self,
        tex_content: str,
        project_name: str = "temp_project"
    ) -> Dict[str, Any]:
        """
        通过Overleaf编译LaTeX

        注意：由于Overleaf CE没有公开API，
        这里只能提供手动编译的指引
        """
        # 检查连接
        if not self.integration.check_connection():
            return {
                'success': False,
                'error': 'Cannot connect to Overleaf instance',
                'suggestion': f'请确保Overleaf正在运行: {self.overleaf_url}'
            }

        # 创建项目包
        zip_path = self.integration.create_project_package(
            tex_content,
            project_name
        )

        return {
            'success': True,
            'compile_method': 'manual',
            'project_package': zip_path,
            'overleaf_url': self.overleaf_url,
            'instructions': [
                f'1. 访问Overleaf: {self.overleaf_url}',
                '2. 上传项目包',
                '3. 点击"Recompile"编译',
                '4. 下载PDF结果'
            ]
        }


def setup_overleaf_integration(app):
    """
    设置Overleaf集成路由

    Args:
        app: FastAPI应用实例
    """
    from fastapi import HTTPException
    from fastapi.responses import FileResponse

    overleaf = OverleafLocalIntegration()
    sync = OverleafProjectSync()

    @app.get("/overleaf/status")
    async def check_overleaf_status():
        """检查Overleaf服务状态"""
        is_connected = overleaf.check_connection()
        return {
            'connected': is_connected,
            'url': overleaf.overleaf_url,
            'message': 'Overleaf is running' if is_connected else 'Overleaf is not accessible'
        }

    @app.post("/overleaf/export/{file_id}")
    async def export_to_overleaf(file_id: str):
        """导出项目到Overleaf格式"""
        from main import UPLOAD_DIR, RENDERED_DIR
        result = sync.export_to_overleaf_format(
            file_id,
            UPLOAD_DIR,
            RENDERED_DIR
        )
        if result['success']:
            return FileResponse(
                result['export_path'],
                media_type='application/zip',
                filename=f"{file_id}_overleaf.zip"
            )
        else:
            raise HTTPException(status_code=500, detail=result['error'])

    @app.get("/overleaf/import-guide")
    async def get_import_guide():
        """获取导入指南"""
        return sync.get_import_instructions()

    return app