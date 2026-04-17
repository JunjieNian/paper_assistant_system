"""
LaTeX编译器模块
用于将LaTeX源码编译为PDF
"""
import os
import shutil
import tempfile
import subprocess
import logging
from typing import Optional, Dict, Any
import json

logger = logging.getLogger(__name__)


class LatexCompiler:
    """LaTeX编译器"""

    def __init__(self):
        self.check_compilers()

    def check_compilers(self):
        """检查可用的LaTeX编译器"""
        # 首先检查 PATH 中的编译器
        self.compilers = {
            'xelatex': shutil.which('xelatex'),
            'pdflatex': shutil.which('pdflatex'),
            'lualatex': shutil.which('lualatex'),
            'latex': shutil.which('latex')
        }

        # 如果 PATH 中没有找到，检查用户安装的 TeX Live
        if not any(self.compilers.values()):
            texlive_bin = os.getenv('TEXLIVE_BIN', os.path.expanduser('~/texlive/2024/bin/x86_64-linux'))
            if os.path.exists(texlive_bin):
                for compiler_name in ['xelatex', 'pdflatex', 'lualatex', 'latex']:
                    compiler_path = os.path.join(texlive_bin, compiler_name)
                    if os.path.exists(compiler_path) and os.access(compiler_path, os.X_OK):
                        self.compilers[compiler_name] = compiler_path
                        # 将 TeX Live bin 目录添加到 PATH
                        if texlive_bin not in os.environ.get('PATH', ''):
                            os.environ['PATH'] = texlive_bin + ':' + os.environ.get('PATH', '')
                        logger.info(f"Found user-installed LaTeX: {compiler_name} at {compiler_path}")

        self.available_compiler = None
        for compiler, path in self.compilers.items():
            if path:
                self.available_compiler = compiler
                logger.info(f"Using LaTeX compiler: {compiler} at {path}")
                break

        if not self.available_compiler:
            logger.warning("No LaTeX compiler found. PDF compilation will not be available.")

    def compile_project(self, project_dir: str, main_tex: str, output_dir: str, file_id: str) -> Optional[str]:
        """
        编译LaTeX项目为PDF

        Args:
            project_dir: 项目目录
            main_tex: 主.tex文件路径（相对于project_dir）
            output_dir: 输出目录
            file_id: 文件ID

        Returns:
            PDF文件路径，如果编译失败返回None
        """
        if not self.available_compiler:
            # 如果没有编译器，尝试查找已存在的PDF
            for root, dirs, files in os.walk(project_dir):
                for f in files:
                    if f.endswith('.pdf'):
                        pdf_src = os.path.join(root, f)
                        pdf_dst = os.path.join(output_dir, f"{file_id}.pdf")
                        try:
                            shutil.copy2(pdf_src, pdf_dst)
                            logger.info(f"Copied existing PDF from {pdf_src} to {pdf_dst}")
                            return pdf_dst
                        except Exception as e:
                            logger.error(f"Failed to copy PDF: {e}")
            return None

        # 创建临时编译目录
        with tempfile.TemporaryDirectory() as temp_dir:
            try:
                # 复制整个项目到临时目录
                temp_project = os.path.join(temp_dir, "project")
                shutil.copytree(project_dir, temp_project)

                # 找到主tex文件的完整路径
                main_tex_path = os.path.join(temp_project, main_tex)

                # 确定工作目录（主tex文件所在目录）
                work_dir = os.path.dirname(main_tex_path)
                tex_filename = os.path.basename(main_tex_path)

                # 编译命令
                if self.available_compiler == 'xelatex':
                    # XeLaTeX支持中文
                    cmd = ['xelatex', '-synctex=1', '-interaction=nonstopmode', '-halt-on-error', tex_filename]
                else:
                    cmd = [self.available_compiler, '-synctex=1', '-interaction=nonstopmode', '-halt-on-error', tex_filename]

                logger.info(f"Compiling with command: {' '.join(cmd)}")
                logger.info(f"Working directory: {work_dir}")
                logger.info(f"Main tex file: {tex_filename}")

                # 运行编译（通常需要运行两次以生成正确的引用）
                for i in range(2):
                    logger.info(f"Running LaTeX compilation (pass {i+1}/2)...")
                    result = subprocess.run(
                        cmd,
                        cwd=work_dir,
                        capture_output=True,
                        text=True,
                        timeout=60
                    )

                    logger.info(f"LaTeX return code: {result.returncode}")
                    if result.returncode != 0:
                        logger.error(f"LaTeX compilation failed (stderr): {result.stderr[:1000]}")
                        logger.error(f"LaTeX compilation failed (stdout): {result.stdout[:1000]}")
                        # 检查.log文件
                        log_file = os.path.join(work_dir, tex_filename.replace('.tex', '.log'))
                        if os.path.exists(log_file):
                            try:
                                with open(log_file, 'r', encoding='utf-8', errors='ignore') as f:
                                    log_content = f.read()
                                    logger.error(f"LaTeX .log file (last 2000 chars): {log_content[-2000:]}")
                            except Exception as e:
                                logger.error(f"Could not read .log file: {e}")
                        # 即使编译失败，也尝试查找生成的PDF

                # 查找生成的PDF
                pdf_name = tex_filename.replace('.tex', '.pdf')
                pdf_path = os.path.join(work_dir, pdf_name)

                if os.path.exists(pdf_path):
                    # 复制 PDF 到输出目录
                    output_path = os.path.join(output_dir, f"{file_id}.pdf")
                    shutil.copy2(pdf_path, output_path)

                    # 同时复制 SyncTeX 文件（如果存在）
                    synctex_name = tex_filename.replace('.tex', '.synctex.gz')
                    synctex_path = os.path.join(work_dir, synctex_name)
                    if os.path.exists(synctex_path):
                        synctex_output = os.path.join(output_dir, f"{file_id}.synctex.gz")
                        shutil.copy2(synctex_path, synctex_output)
                        logger.info(f"SyncTeX file copied: {synctex_output}")
                    else:
                        logger.warning(f"SyncTeX file not found: {synctex_path}")

                    logger.info(f"PDF compiled successfully: {output_path}")
                    return output_path
                else:
                    logger.error(f"PDF not found after compilation: {pdf_path}")
                    # 尝试查找任何生成的PDF
                    for f in os.listdir(work_dir):
                        if f.endswith('.pdf'):
                            pdf_src = os.path.join(work_dir, f)
                            output_path = os.path.join(output_dir, f"{file_id}.pdf")
                            shutil.copy2(pdf_src, output_path)
                            logger.info(f"Found and copied PDF: {output_path}")
                            return output_path

            except subprocess.TimeoutExpired:
                logger.error("LaTeX compilation timed out")
            except Exception as e:
                logger.error(f"LaTeX compilation error: {e}")

        return None

    def compile_single_file(self, tex_content: str, output_dir: str, file_id: str) -> Optional[str]:
        """
        编译单个LaTeX文件为PDF

        Args:
            tex_content: LaTeX源码内容
            output_dir: 输出目录
            file_id: 文件ID

        Returns:
            PDF文件路径，如果编译失败返回None
        """
        if not self.available_compiler:
            logger.warning("No LaTeX compiler available")
            return None

        with tempfile.TemporaryDirectory() as temp_dir:
            try:
                # 写入临时tex文件
                tex_path = os.path.join(temp_dir, "document.tex")
                with open(tex_path, 'w', encoding='utf-8') as f:
                    f.write(tex_content)

                # 编译命令
                if self.available_compiler == 'xelatex':
                    cmd = ['xelatex', '-synctex=1', '-interaction=nonstopmode', '-halt-on-error', 'document.tex']
                else:
                    cmd = [self.available_compiler, '-synctex=1', '-interaction=nonstopmode', '-halt-on-error', 'document.tex']

                # 运行编译
                for i in range(2):
                    result = subprocess.run(
                        cmd,
                        cwd=temp_dir,
                        capture_output=True,
                        text=True,
                        timeout=30
                    )

                    if result.returncode != 0:
                        logger.error(f"LaTeX compilation failed: {result.stderr[:500]}")

                # 查找生成的PDF
                pdf_path = os.path.join(temp_dir, "document.pdf")
                if os.path.exists(pdf_path):
                    output_path = os.path.join(output_dir, f"{file_id}.pdf")
                    shutil.copy2(pdf_path, output_path)

                    # 同时复制 SyncTeX 文件（如果存在）
                    synctex_path = os.path.join(temp_dir, "document.synctex.gz")
                    if os.path.exists(synctex_path):
                        synctex_output = os.path.join(output_dir, f"{file_id}.synctex.gz")
                        shutil.copy2(synctex_path, synctex_output)
                        logger.info(f"SyncTeX file copied: {synctex_output}")

                    logger.info(f"Single file PDF compiled: {output_path}")
                    return output_path

            except Exception as e:
                logger.error(f"Single file compilation error: {e}")

        return None

    def extract_sections_with_positions(self, tex_content: str) -> Dict[str, Any]:
        """
        提取LaTeX源码中的章节和位置信息
        用于源码与PDF的映射

        Returns:
            包含章节信息和位置的字典
        """
        sections = []
        lines = tex_content.split('\n')

        section_commands = [
            r'\chapter', r'\section', r'\subsection',
            r'\subsubsection', r'\paragraph', r'\subparagraph'
        ]

        for i, line in enumerate(lines):
            for cmd in section_commands:
                if cmd in line and '{' in line and '}' in line:
                    # 提取章节标题
                    start = line.find('{') + 1
                    end = line.find('}', start)
                    if end > start:
                        title = line[start:end]
                        sections.append({
                            'line': i + 1,
                            'type': cmd[1:],  # 去掉反斜杠
                            'title': title,
                            'content_start': i + 1
                        })

        # 计算每个章节的内容范围
        for i in range(len(sections) - 1):
            sections[i]['content_end'] = sections[i + 1]['line'] - 1
        if sections:
            sections[-1]['content_end'] = len(lines)

        return {
            'sections': sections,
            'total_lines': len(lines)
        }