from windseek.utils.config_handler import prompts_conf
from windseek.utils.logger_handler import logger
from windseek.utils.path_tools import get_abs_path


def load_system_prompt():
    try:
        system_prompt_path = get_abs_path(prompts_conf["main_prompt_path"])
    except KeyError:
        logger.error("[load_system_prompt]解析系统提示词文件路径失败。")
        raise

    try:
        return open(system_prompt_path, "r", encoding="utf-8").read()
    except FileNotFoundError as e:
        logger.error(f"[load_system_prompt]系统提示词文件{system_prompt_path}不存在. {e!s}")
        raise
    except Exception as e:
        logger.error(f"[load_system_prompt]解析系统提示词{system_prompt_path}失败. {e!s}")
        raise

