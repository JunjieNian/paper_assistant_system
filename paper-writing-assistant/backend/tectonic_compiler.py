"""
Tectonic LaTeX 编译器实现
基于 XeTeX 的现代 LaTeX 引擎，支持用户态安装和编译
无需 sudo 权限，自动下载所需宏包
"""
import os
import re
import tempfile
import shutil
import subprocess
import logging
import zipfile
import pathlib
import hashlib
from typing import Optional, Dict, Any, Tuple

logger = logging.getLogger(__name__)


def _safe_extract(zip_path: str, dest_dir: str):
    """
    安全解压 ZIP 文件，防止 Zip Slip 攻击

    Args:
        zip_path: ZIP 文件路径
        dest_dir: 目标目录
    """
    with zipfile.ZipFile(zip_path) as z:
        for member in z.namelist():
            member_path = pathlib.Path(dest_dir, member).resolve()
            dest_path = pathlib.Path(dest_dir).resolve()
            if not str(member_path).startswith(str(dest_path)):
                raise RuntimeError(f"Unsafe path in zip: {member}")
        z.extractall(dest_dir)


def _minted_to_listings(tex_content: str) -> Tuple[str, bool]:
    """
    自动将 minted 替换为 listings，避免 shell-escape 依赖

    Args:
        tex_content: LaTeX 源码

    Returns:
        (修改后的内容, 是否进行了替换)
    """
    modified = False

    if "\\usepackage{minted}" in tex_content or re.search(r"\\begin\{minted\}", tex_content):
        # 替换 usepackage
        tex_content = tex_content.replace("\\usepackage{minted}", "\\usepackage{listings}")

        # 替换 minted 环境为 lstlisting
        tex_content = re.sub(
            r"\\begin\{minted\}(\[.*?\])?\{(.*?)\}",
            r"\\begin{lstlisting}[language=\2]",
            tex_content
        )
        tex_content = tex_content.replace("\\end{minted}", "\\end{lstlisting}")

        # 替换内联 minted 命令
        tex_content = re.sub(r"\\mint\{(.*?)\}\{(.*?)\}", r"\\lstinline[language=\1]|\2|", tex_content)
        tex_content = re.sub(r"\\mintinline\{(.*?)\}\{(.*?)\}", r"\\lstinline[language=\1]|\2|", tex_content)

        modified = True
        logger.info("Converted minted to listings to avoid shell-escape requirement")

    return tex_content, modified


class TectonicCompiler:
    """
    Tectonic 编译器封装

    特点：
    - 单文件可执行，无需系统级安装
    - 自动下载所需宏包到用户目录
    - 默认禁用 shell-escape，安全性高
    - 支持 XeTeX，可处理中文
    """

    def __init__(self, bin_path: Optional[str] = None, timeout: int = 180,
                 enable_minted_fallback: bool = True):
        """
        初始化 Tectonic 编译器

        Args:
            bin_path: tectonic 可执行文件路径，如果为 None 则从 PATH 查找
            timeout: 编译超时时间（秒）
            enable_minted_fallback: 是否自动将 minted 转换为 listings
        """
        # 优先查找本地 bin/tectonic
        local_tectonic = os.path.join(os.path.dirname(__file__), "bin", "tectonic")

        if bin_path:
            self.bin = bin_path
        elif os.path.exists(local_tectonic) and os.access(local_tectonic, os.X_OK):
            self.bin = local_tectonic
        else:
            self.bin = shutil.which("tectonic")

        self.timeout = timeout
        self.enable_minted_fallback = enable_minted_fallback
        self.available = self.bin is not None and os.path.exists(self.bin) if self.bin else False

        if self.available:
            logger.info(f"Tectonic compiler found at: {self.bin}")
        else:
            logger.warning("Tectonic compiler not found in PATH or bin/ directory")

    def compile_zip(self, zip_path: str, main_tex: Optional[str] = None,
                   output_dir: str = "uploads/out", file_id: str = "demo") -> Dict[str, Any]:
        """
        编译 ZIP 压缩包中的 LaTeX 项目

        Args:
            zip_path: ZIP 文件路径
            main_tex: 主 .tex 文件名（可选，自动检测）
            output_dir: 输出目录
            file_id: 文件 ID

        Returns:
            编译结果字典
        """
        if not self.available:
            raise RuntimeError("Tectonic compiler is not available")

        os.makedirs(output_dir, exist_ok=True)

        with tempfile.TemporaryDirectory() as work_dir:
            try:
                # 安全解压
                _safe_extract(zip_path, work_dir)

                # 识别主文件
                tex_files = []
                for root, dirs, files in os.walk(work_dir):
                    for f in files:
                        if f.endswith('.tex'):
                            rel_path = os.path.relpath(os.path.join(root, f), work_dir)
                            tex_files.append(rel_path)

                if not main_tex:
                    # 尝试找到主文件
                    for tex_file in tex_files:
                        full_path = os.path.join(work_dir, tex_file)
                        with open(full_path, 'r', encoding='utf-8', errors='ignore') as f:
                            content = f.read()
                            if '\\documentclass' in content:
                                main_tex = tex_file
                                break

                    if not main_tex and tex_files:
                        main_tex = tex_files[0]

                if not main_tex:
                    raise RuntimeError("未找到 .tex 主文件")

                main_path = os.path.join(work_dir, main_tex)

                # 可选：自动 minted → listings
                if self.enable_minted_fallback:
                    with open(main_path, 'r', encoding='utf-8', errors='ignore') as f:
                        content = f.read()

                    new_content, modified = _minted_to_listings(content)

                    if modified:
                        with open(main_path, 'w', encoding='utf-8') as f:
                            f.write(new_content)

                # 调用 Tectonic 编译
                result = self._compile_file(main_path, work_dir)

                # 查找生成的 PDF
                pdf_name = os.path.splitext(os.path.basename(main_tex))[0] + '.pdf'
                pdf_path = os.path.join(work_dir, pdf_name)

                out_pdf = os.path.join(output_dir, f"{file_id}.pdf")
                out_log = os.path.join(output_dir, f"{file_id}.log")

                # 保存日志
                with open(out_log, 'w', encoding='utf-8') as f:
                    f.write(result['log'])

                if os.path.exists(pdf_path) and result['success']:
                    shutil.copy2(pdf_path, out_pdf)
                    return {
                        'success': True,
                        'pdf_path': out_pdf,
                        'log_path': out_log,
                        'compiler': 'tectonic',
                        'message': 'Compilation successful'
                    }
                elif os.path.exists(pdf_path):
                    # PDF 生成了但有警告
                    shutil.copy2(pdf_path, out_pdf)
                    return {
                        'success': True,
                        'pdf_path': out_pdf,
                        'log_path': out_log,
                        'compiler': 'tectonic',
                        'message': 'Compilation completed with warnings',
                        'warnings': result.get('warnings', [])
                    }
                else:
                    return {
                        'success': False,
                        'pdf_path': None,
                        'log_path': out_log,
                        'compiler': 'tectonic',
                        'message': 'Compilation failed',
                        'errors': result.get('errors', [])
                    }

            except Exception as e:
                logger.error(f"Tectonic compilation error: {e}")
                return {
                    'success': False,
                    'pdf_path': None,
                    'log_path': None,
                    'compiler': 'tectonic',
                    'message': f'Compilation error: {str(e)}',
                    'errors': [str(e)]
                }

    def compile_single_file(self, tex_content: str, output_dir: str = "uploads/out",
                           file_id: str = "demo") -> Dict[str, Any]:
        """
        编译单个 LaTeX 文件

        Args:
            tex_content: LaTeX 源码
            output_dir: 输出目录
            file_id: 文件 ID

        Returns:
            编译结果字典
        """
        if not self.available:
            raise RuntimeError("Tectonic compiler is not available")

        os.makedirs(output_dir, exist_ok=True)

        with tempfile.TemporaryDirectory() as work_dir:
            try:
                # 可选：自动 minted → listings
                if self.enable_minted_fallback:
                    tex_content, _ = _minted_to_listings(tex_content)

                # 写入临时文件
                tex_path = os.path.join(work_dir, "document.tex")
                with open(tex_path, 'w', encoding='utf-8') as f:
                    f.write(tex_content)

                # 编译
                result = self._compile_file(tex_path, work_dir)

                # 输出路径
                pdf_path = os.path.join(work_dir, "document.pdf")
                out_pdf = os.path.join(output_dir, f"{file_id}.pdf")
                out_log = os.path.join(output_dir, f"{file_id}.log")

                # 保存日志
                with open(out_log, 'w', encoding='utf-8') as f:
                    f.write(result['log'])

                if os.path.exists(pdf_path):
                    shutil.copy2(pdf_path, out_pdf)
                    return {
                        'success': True,
                        'pdf_path': out_pdf,
                        'log_path': out_log,
                        'compiler': 'tectonic',
                        'message': 'Compilation successful'
                    }
                else:
                    return {
                        'success': False,
                        'pdf_path': None,
                        'log_path': out_log,
                        'compiler': 'tectonic',
                        'message': 'Compilation failed',
                        'errors': result.get('errors', [])
                    }

            except Exception as e:
                logger.error(f"Tectonic single file compilation error: {e}")
                return {
                    'success': False,
                    'pdf_path': None,
                    'log_path': None,
                    'compiler': 'tectonic',
                    'message': f'Compilation error: {str(e)}',
                    'errors': [str(e)]
                }

    def _compile_file(self, tex_path: str, work_dir: str) -> Dict[str, Any]:
        """
        执行 Tectonic 编译

        Args:
            tex_path: .tex 文件路径
            work_dir: 工作目录

        Returns:
            编译结果
        """
        # Tectonic 命令
        cmd = [
            self.bin,
            "-X", "compile",              # 新版本 CLI
            os.path.basename(tex_path),
            "--outdir", work_dir,
            "--keep-logs",
            "--synctex"
        ]

        logger.info(f"Running Tectonic: {' '.join(cmd)}")

        try:
            proc = subprocess.run(
                cmd,
                cwd=work_dir,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=self.timeout,
                check=False,
                text=True
            )

            log = proc.stdout
            success = proc.returncode == 0

            # 解析错误和警告
            errors = []
            warnings = []

            for line in log.split('\n'):
                if 'error' in line.lower():
                    errors.append(line.strip())
                elif 'warning' in line.lower():
                    warnings.append(line.strip())

            return {
                'success': success,
                'log': log,
                'errors': errors,
                'warnings': warnings,
                'return_code': proc.returncode
            }

        except subprocess.TimeoutExpired:
            logger.error(f"Tectonic compilation timeout after {self.timeout}s")
            return {
                'success': False,
                'log': f"Compilation timeout after {self.timeout} seconds",
                'errors': [f"Timeout after {self.timeout}s"],
                'warnings': [],
                'return_code': -1
            }
        except Exception as e:
            logger.error(f"Tectonic execution error: {e}")
            return {
                'success': False,
                'log': str(e),
                'errors': [str(e)],
                'warnings': [],
                'return_code': -1
            }
