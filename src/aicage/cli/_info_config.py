from pathlib import Path

from aicage._logging import get_logger
from aicage.cli._config_scope import config_location
from aicage.cli_types import ConfigScope
from aicage.config.config_store import SettingsStore


def info_config(scope: ConfigScope, path: str) -> None:
    logger = get_logger()
    store = SettingsStore()
    project_path = Path(path).resolve()
    location = config_location(store, project_path, scope)
    logger.info("Printing %s config at %s", location.label.lower(), location.path)
    print(f"{location.label} config path:")
    print(location.path)
    print()
    print("Project config content:")
    if location.path.exists():
        contents = location.path.read_text(encoding="utf-8").rstrip()
        if contents:
            print(contents)
        else:
            print("(empty)")
    else:
        print("(missing)")
