# online_latex_clients.py
"""
在线 LaTeX 编译客户端
支持多个在线编译服务: YtoTech, TeXLive.net, LaTeX.Online
"""
import base64, io, json, re, time, zipfile, chardet
import requests
from typing import Optional, Tuple, Dict, Any, List
import logging

logger = logging.getLogger(__name__)

# ---------- 通用工具 ----------

TEXT_EXTS = {".tex", ".bib", ".cls", ".sty", ".bst", ".cfg", ".bbx", ".cbx", ".def", ".rng"}
BIN_DEFAULT_CT = "application/octet-stream"

def _guess_is_text(name: str, b: bytes) -> bool:
    low = name.lower()
    if any(low.endswith(ext) for ext in TEXT_EXTS):
        return True
    res = chardet.detect(b or b"")
    return (res.get("confidence", 0) >= 0.6) and res.get("encoding") is not None

def _sanitize_minted(tex_text: str) -> str:
    if "\\usepackage{minted}" in tex_text or re.search(r"\\begin\{minted\}", tex_text):
        tex_text = tex_text.replace("\\usepackage{minted}", "\\usepackage{listings}")
        tex_text = re.sub(r"\\begin\{minted\}(\[.*?\])?\{.*?\}", "\\begin{lstlisting}", tex_text)
        tex_text = tex_text.replace("\\end{minted}", "\\end{lstlisting}")
    return tex_text

def _pick_main_tex(zipf: zipfile.ZipFile, hint: Optional[str]) -> str:
    names = [n for n in zipf.namelist() if not n.endswith("/")]
    if hint and hint in names:
        return hint
    # 优先 main.tex
    for cand in ["main.tex", "paper.tex", "root.tex"]:
        if cand in names: return cand
    # 找含 \documentclass 的 tex
    for n in names:
        if n.lower().endswith(".tex"):
            try:
                txt = zipf.read(n)
                if _guess_is_text(n, txt) and re.search(rb"\\documentclass", txt, re.I):
                    return n
            except Exception:
                pass
    # 兜底：第一份 .tex
    for n in names:
        if n.lower().endswith(".tex"):
            return n
    raise RuntimeError("未找到主 .tex 文件")

# ---------- Client 1: YtoTech LaTeX‑On‑HTTP ----------
class YtoTechClient:
    def __init__(self, base="https://latex.ytotech.com", timeout=(5, 25), proxies=None):
        self.base = base.rstrip("/")
        self.timeout = timeout
        self.proxies = proxies or {}

    def compile_zip(self, zip_bytes: bytes, main_tex: Optional[str] = None, engine="xelatex"
                    ) -> Tuple[Optional[bytes], str, Optional[str]]:
        start = time.time()
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
        main = _pick_main_tex(zf, main_tex)

        resources: List[Dict[str, Any]] = []
        for n in zf.namelist():
            if n.endswith("/"): continue
            data = zf.read(n)
            # 主文件尽量以 content 纯文本传，其他统一 base64
            if n == main and _guess_is_text(n, data):
                text = data.decode("utf-8", "ignore")
                text = _sanitize_minted(text)
                resources.append({"main": True, "path": n, "content": text})
            else:
                resources.append({"path": n, "file": base64.b64encode(data).decode("ascii")})

        payload = {"compiler": engine, "resources": resources}
        url = f"{self.base}/builds/sync"
        try:
            resp = requests.post(url, json=payload, timeout=self.timeout, proxies=self.proxies)
        except requests.RequestException as e:
            return None, "ytotech", f"[network] {e}"

        ct = resp.headers.get("Content-Type", "")
        if resp.ok and "application/pdf" in ct.lower():
            return resp.content, "ytotech", None
        else:
            # 文本日志或错误页
            err = resp.text if resp.text else f"HTTP {resp.status_code}"
            return None, "ytotech", err + f"\n[endpoint] {url} [elapsed_ms] {int((time.time()-start)*1000)}"


# ---------- Client 2: TeXLive.net latexcgi ----------
class TeXLiveNetClient:
    def __init__(self, base="https://texlive.net", timeout=(5, 25), proxies=None):
        self.base = base.rstrip("/")
        self.timeout = timeout
        self.proxies = proxies or {}

    def compile_zip(self, zip_bytes: bytes, main_tex: Optional[str] = None, engine="xelatex", want_log=False
                    ) -> Tuple[Optional[bytes], str, Optional[str]]:
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
        main = _pick_main_tex(zf, main_tex)

        # 规范：必须存在一个 filename[]=document.tex；因此把主文件改名为 document.tex 传输，其它保持原名
        data = {
            "engine": engine,     # 可选：pdflatex/xelatex/lualatex…
            "return": "pdf",      # 或 log
        }
        files = []
        filenames = []

        for n in zf.namelist():
            if n.endswith("/"): continue
            b = zf.read(n)
            # 主文件：重命名为 document.tex，并做 minted 兼容
            if n == main:
                txt = b.decode("utf-8", "ignore") if _guess_is_text(n, b) else ""
                if txt:
                    txt = _sanitize_minted(txt)
                    b = txt.encode("utf-8")
                filenames.append(("filename[]", "document.tex"))
                files.append(("filecontents[]", ("document.tex", b, BIN_DEFAULT_CT)))
            else:
                filenames.append(("filename[]", n))
                files.append(("filecontents[]", (n, b, BIN_DEFAULT_CT)))

        # 合并 data 与 filename[]
        multipart_data = list(data.items()) + filenames
        url = f"{self.base}/cgi-bin/latexcgi"
        try:
            resp = requests.post(url, data=multipart_data, files=files, timeout=self.timeout, proxies=self.proxies)
        except requests.RequestException as e:
            return None, "texlive.net", f"[network] {e}"

        ct = resp.headers.get("Content-Type", "")
        if resp.ok and "application/pdf" in ct.lower():
            return resp.content, "texlive.net", None

        # 若失败，尝试拿日志
        try:
            multipart_data_log = [("engine", engine), ("return", "log")] + filenames
            resp2 = requests.post(url, data=multipart_data_log, files=files, timeout=self.timeout, proxies=self.proxies)
            if resp2.ok:
                return None, "texlive.net", resp2.text
        except requests.RequestException:
            pass
        return None, "texlive.net", resp.text or f"HTTP {resp.status_code}"


# ---------- Client 3: LaTeX.Online (latexonline.cc) ----------
class LatexOnlineClient:
    def __init__(self, base="https://latexonline.cc", timeout=(5, 20), proxies=None):
        self.base = base.rstrip("/")
        self.timeout = timeout
        self.proxies = proxies or {}

    def compile_single_tex(self, tex_text: str) -> Tuple[Optional[bytes], str, Optional[str]]:
        tex_text = _sanitize_minted(tex_text)
        url = f"{self.base}/compile"
        params = {"text": tex_text}
        try:
            resp = requests.get(url, params=params, timeout=self.timeout, proxies=self.proxies)
        except requests.RequestException as e:
            return None, "latexonline.cc", f"[network] {e}"
        if resp.ok and "application/pdf" in resp.headers.get("Content-Type","").lower():
            return resp.content, "latexonline.cc", None
        return None, "latexonline.cc", resp.text or f"HTTP {resp.status_code}"


# ---------- 路由器：自动重试/降级 ----------
class OnlineLatexRouter:
    def __init__(self, proxies=None):
        self.yt = YtoTechClient(proxies=proxies)
        self.tl = TeXLiveNetClient(proxies=proxies)
        self.lo = LatexOnlineClient(proxies=proxies)

    def compile_zip(self, zip_bytes: bytes, main_tex: Optional[str] = None, engine="xelatex"
                    ) -> Dict[str, Any]:
        """
        编译ZIP文件，自动尝试多个在线服务

        Args:
            zip_bytes: ZIP文件的字节内容
            main_tex: 主tex文件名(可选)
            engine: LaTeX引擎(xelatex/pdflatex/lualatex)

        Returns:
            包含编译结果的字典
        """
        # 1) YtoTech
        logger.info("尝试使用 YtoTech 在线编译...")
        pdf, prov, err = self.yt.compile_zip(zip_bytes, main_tex, engine)
        if pdf:
            logger.info(f"YtoTech 编译成功 ({len(pdf)} bytes)")
            return {"ok": True, "provider": prov, "pdf": pdf, "log": None}
        logger.warning(f"YtoTech 编译失败: {err}")

        # 指数退避后 2) TeXLive.net
        time.sleep(0.6)
        logger.info("尝试使用 TeXLive.net 在线编译...")
        pdf, prov2, err2 = self.tl.compile_zip(zip_bytes, main_tex, engine)
        if pdf:
            logger.info(f"TeXLive.net 编译成功 ({len(pdf)} bytes)")
            return {"ok": True, "provider": prov2, "pdf": pdf, "log": None}
        logger.warning(f"TeXLive.net 编译失败: {err2}")

        # 3) 若 zip 仅含单个 tex，试 LaTeX.Online
        try:
            zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
            tex_files = [n for n in zf.namelist() if n.lower().endswith(".tex")]
            all_files = [n for n in zf.namelist() if not n.endswith("/")]
            if len(tex_files) == 1 and len(all_files) == 1:
                logger.info("尝试使用 LaTeX.Online 编译单文件...")
                text = zf.read(tex_files[0]).decode("utf-8", "ignore")
                pdf3, prov3, err3 = self.lo.compile_single_tex(text)
                if pdf3:
                    logger.info(f"LaTeX.Online 编译成功 ({len(pdf3)} bytes)")
                    return {"ok": True, "provider": prov3, "pdf": pdf3, "log": None}
                logger.warning(f"LaTeX.Online 编译失败: {err3}")
                return {"ok": False, "provider": prov3, "pdf": None, "log": err3}
        except Exception as e:
            logger.warning(f"LaTeX.Online 尝试失败: {e}")

        # 汇总错误
        combined_log = f"=== YtoTech ===\n{err or 'Unknown error'}\n\n=== TeXLive.net ===\n{err2 or 'Unknown error'}"
        logger.error(f"所有在线编译服务失败")
        return {"ok": False, "provider": "ytotech→texlive.net", "pdf": None, "log": combined_log}
