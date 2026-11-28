import os


def get_project_root() -> str:
    """
    获取工程根目录（无论脚本在哪个目录运行，都能返回正确的根目录）

    原理：从当前文件所在目录向上查找包含 pyproject.toml 的目录。
    这样兼容 src/ 布局（当前文件位于 src/windseek/utils/）。
    """
    probe = os.path.dirname(os.path.abspath(__file__))
    while True:
        if os.path.exists(os.path.join(probe, "pyproject.toml")):
            return probe
        parent = os.path.dirname(probe)
        if parent == probe:  # 到达文件系统根仍未找到，退回旧逻辑
            return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        probe = parent

def get_abs_path(relative_path: str) -> str:
    """
    将工程内的相对路径转为绝对路径（统一路径基准）
    :param relative_path: 相对于工程根目录的路径，如 "config/chroma.yml"
    :return: 绝对路径
    """
    project_root = get_project_root()
    return os.path.join(project_root, relative_path)
