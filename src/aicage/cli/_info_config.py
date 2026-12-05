from pathlib import Path

from aicage._logging import get_logger
from aicage.cli._config_scope import config_location
from aicage.cli_types import ConfigScope
from aicage.config.config_store import SettingsStore


def info_project_config(scope: ConfigScope | None = None) -> None:
    logger = get_logger()
    store = SettingsStore()
    project_path = Path.cwd().resolve()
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
