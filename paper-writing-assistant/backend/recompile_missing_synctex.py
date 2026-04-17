#!/usr/bin/env python3
"""
批量重新编译缺少 SyncTeX 的项目
使用本地编译器（Tectonic 或 TeX Live）重新编译，生成同源的 PDF 和 SyncTeX
"""
import os
import sys
import logging
from pathlib import Path
from compile_manager import CompileManager

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

UPLOAD_DIR = Path("./uploads")
RENDERED_DIR = Path("./rendered")

def find_missing_synctex():
    """查找缺少 SyncTeX 的 PDF 文件"""
    pdf_files = list(RENDERED_DIR.glob("*.pdf"))
    synctex_files = set(f.stem for f in RENDERED_DIR.glob("*.synctex.gz"))

    missing = []
    for pdf in pdf_files:
        file_id = pdf.stem
        if file_id not in synctex_files:
            missing.append(file_id)

    return missing

def recompile_project(file_id: str, cm: CompileManager, force_local: bool = True):
    """
    重新编译项目

    Args:
        file_id: 文件 ID
        cm: 编译管理器
        force_local: 是否强制使用本地编译（避免降级到在线）
    """
    logger.info(f"开始重新编译: {file_id}")

    # 查找源文件
    zip_path = UPLOAD_DIR / f"{file_id}.zip"
    project_dir = UPLOAD_DIR / file_id

    source = None
    source_type = "file"

    if zip_path.exists():
        source = str(zip_path)
        logger.info(f"  找到 ZIP 文件: {zip_path}")
    elif project_dir.exists() and project_dir.is_dir():
        # 需要打包成 ZIP
        import tempfile
        import zipfile

        with tempfile.NamedTemporaryFile(suffix='.zip', delete=False) as tmp:
            tmp_zip = tmp.name

        with zipfile.ZipFile(tmp_zip, 'w', zipfile.ZIP_DEFLATED) as zf:
            for root, dirs, files in os.walk(project_dir):
                for file in files:
                    file_path = os.path.join(root, file)
                    arcname = os.path.relpath(file_path, project_dir)
                    zf.write(file_path, arcname)

        source = tmp_zip
        logger.info(f"  从项目目录创建临时 ZIP: {project_dir}")
    else:
        logger.warning(f"  ❌ 未找到源文件: {file_id}")
        return {'success': False, 'reason': 'source_not_found'}

    try:
        # 优先使用本地编译
        if force_local:
            # 尝试 Tectonic
            if cm.available_compilers['tectonic']:
                result = cm.compile(
                    source=source,
                    output_dir=str(RENDERED_DIR),
                    file_id=file_id,
                    source_type='file',
                    preferred_compiler='tectonic'
                )
                if result['success']:
                    logger.info(f"  ✅ Tectonic 编译成功")
                    return result
                else:
                    logger.warning(f"  ⚠️  Tectonic 编译失败: {result.get('message')}")

            # 尝试 TeX Live
            if cm.available_compilers['texlive']:
                result = cm.compile(
                    source=source,
                    output_dir=str(RENDERED_DIR),
                    file_id=file_id,
                    source_type='file',
                    preferred_compiler='texlive'
                )
                if result['success']:
                    logger.info(f"  ✅ TeX Live 编译成功")
                    return result
                else:
                    logger.warning(f"  ⚠️  TeX Live 编译失败: {result.get('message')}")

            logger.error(f"  ❌ 本地编译失败，跳过（不使用在线编译）")
            return {'success': False, 'reason': 'local_compilation_failed'}
        else:
            # 允许降级
            result = cm.compile(
                source=source,
                output_dir=str(RENDERED_DIR),
                file_id=file_id,
                source_type='file'
            )
            return result

    finally:
        # 清理临时文件
        if source and source.startswith('/tmp/'):
            try:
                os.unlink(source)
            except:
                pass

def main():
    print("\n" + "="*60)
    print("批量重新编译缺少 SyncTeX 的项目")
    print("="*60)

    # 初始化编译管理器
    logger.info("初始化编译管理器...")
    cm = CompileManager()

    # 查找缺失的 SyncTeX 文件
    missing = find_missing_synctex()
    logger.info(f"\n找到 {len(missing)} 个缺少 SyncTeX 的 PDF 文件")

    if not missing:
        logger.info("✅ 所有 PDF 都有对应的 SyncTeX 文件，无需重新编译")
        return 0

    # 询问用户
    print(f"\n将重新编译以下 {len(missing)} 个项目:")
    for i, file_id in enumerate(missing[:10], 1):
        print(f"  {i}. {file_id}")
    if len(missing) > 10:
        print(f"  ... 及其他 {len(missing) - 10} 个项目")

    print("\n编译策略:")
    print("  • 优先使用 Tectonic")
    print("  • 失败则使用 TeX Live")
    print("  • 不使用在线编译（确保生成 SyncTeX）")

    response = input("\n是否继续? [y/N]: ").strip().lower()
    if response != 'y':
        logger.info("用户取消操作")
        return 0

    # 批量重新编译
    stats = {
        'total': len(missing),
        'success': 0,
        'failed': 0,
        'not_found': 0
    }

    print("\n" + "="*60)
    print("开始重新编译...")
    print("="*60)

    for i, file_id in enumerate(missing, 1):
        print(f"\n[{i}/{len(missing)}] 编译 {file_id}")

        result = recompile_project(file_id, cm, force_local=True)

        if result['success']:
            stats['success'] += 1

            # 检查是否生成了 SyncTeX
            synctex_path = RENDERED_DIR / f"{file_id}.synctex.gz"
            if synctex_path.exists():
                logger.info(f"  ✅ SyncTeX 已生成")
            else:
                logger.warning(f"  ⚠️  编译成功但未生成 SyncTeX")
        else:
            reason = result.get('reason', 'unknown')
            if reason == 'source_not_found':
                stats['not_found'] += 1
            else:
                stats['failed'] += 1

    # 输出统计
    print("\n" + "="*60)
    print("重新编译完成")
    print("="*60)
    print(f"总计: {stats['total']}")
    print(f"  ✅ 成功: {stats['success']}")
    print(f"  ❌ 失败: {stats['failed']}")
    print(f"  ⚠️  源文件未找到: {stats['not_found']}")

    # 再次检查
    remaining = find_missing_synctex()
    print(f"\n剩余缺失 SyncTeX: {len(remaining)} 个")

    if len(remaining) == 0:
        print("✅ 所有 PDF 现在都有对应的 SyncTeX 文件！")
    elif len(remaining) < len(missing):
        print(f"✅ 成功修复 {len(missing) - len(remaining)} 个项目")

    return 0

if __name__ == "__main__":
    sys.exit(main())
