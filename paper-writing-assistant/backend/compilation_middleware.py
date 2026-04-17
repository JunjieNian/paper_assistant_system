
"""
编译策略中间件
在编译前检查和强制执行编译策略
"""
import logging
import json
from pathlib import Path

logger = logging.getLogger(__name__)

# 加载配置
CONFIG_PATH = Path("./config/compilation.json")
if CONFIG_PATH.exists():
    with open(CONFIG_PATH) as f:
        COMPILATION_CONFIG = json.load(f)
else:
    COMPILATION_CONFIG = {
        "compilation": {
            "default_strategy": "local_first",
            "require_synctex": True,
            "log_compilation_choices": True
        }
    }

def enforce_compilation_strategy(compile_func):
    """装饰器：强制执行编译策略"""
    def wrapper(source, output_dir, file_id, **kwargs):
        strategy = COMPILATION_CONFIG["compilation"]["default_strategy"]

        # 根据策略调整 preferred_compiler
        if strategy == "local_only":
            # 只允许本地编译
            if kwargs.get("preferred_compiler") in [None, "online"]:
                # 优先 Tectonic，然后 TeX Live
                kwargs["preferred_compiler"] = "tectonic"

            logger.info(f"[编译策略] local_only: 强制使用本地编译器 ({kwargs.get('preferred_compiler')})")

        elif strategy == "local_first":
            # 本地优先，允许降级
            if kwargs.get("preferred_compiler") == "online":
                logger.warning(f"[编译策略] 用户请求在线编译，但策略为 local_first，将先尝试本地")
                kwargs["preferred_compiler"] = None  # 让编译管理器决定

        # 记录编译选择
        if COMPILATION_CONFIG["compilation"]["log_compilation_choices"]:
            logger.info(f"[编译] file_id={file_id}, preferred={kwargs.get('preferred_compiler')}, strategy={strategy}")

        # 执行编译
        result = compile_func(source, output_dir, file_id, **kwargs)

        # 检查 SyncTeX
        if COMPILATION_CONFIG["compilation"]["require_synctex"]:
            if result.get("success") and result.get("pdf_path"):
                import os
                synctex_path = result["pdf_path"].replace(".pdf", ".synctex.gz")
                if not os.path.exists(synctex_path):
                    logger.warning(f"[SyncTeX] ⚠️  编译成功但未生成 SyncTeX: {file_id}")
                    logger.warning(f"[SyncTeX] 编译器: {result.get('compiler')}")

                    if COMPILATION_CONFIG["compilation"]["warnings"]["warn_on_missing_synctex"]:
                        result["warnings"] = result.get("warnings", [])
                        result["warnings"].append({
                            "type": "missing_synctex",
                            "message": "PDF 生成成功，但缺少 SyncTeX 文件（可能影响源码-PDF 同步功能）",
                            "recommendation": "请使用本地编译器重新编译"
                        })

        return result

    return wrapper

# 使用示例（在 compile_manager.py 中应用）:
# from compilation_middleware import enforce_compilation_strategy
#
# class CompileManager:
#     @enforce_compilation_strategy
#     def compile(self, source, output_dir, file_id, **kwargs):
#         ...
