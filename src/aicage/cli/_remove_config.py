from pathlib import Path

from aicage._logging import get_logger
from aicage.cli._config_scope import config_location
from aicage.cli_types import ConfigScope
from aicage.config.config_store import SettingsStore
from aicage.config.project_config import ProjectConfig


def remove_agent_config(agent: str, scope: ConfigScope, path: str) -> None:
    logger = get_logger()
    store = SettingsStore()
    project_path = Path(path).resolve()
    location = config_location(store, project_path, scope)
    logger.info("Removing agent config '%s' from %s", agent, location.path)
    if not location.path.exists():
        print(f"{location.label} config not found:")
        print(location.path)
        return
    config = _load_config(store, project_path, scope)
    if agent not in config.agents:
        print("Agent config not found:")
        print(agent)
        return
    del config.agents[agent]
    _save_config(store, project_path, config, scope)
    print("Agent config removed:")
    print(agent)
    print(f"{location.label} config updated:")
    print(location.path)


def _load_config(
    store: SettingsStore,
    project_path: Path,
    scope: ConfigScope,
) -> ProjectConfig:
    if scope == ConfigScope.GLOBAL:
        return store.load_global()
    if scope == ConfigScope.TREE:
        return store.load_tree(project_path)
    return store.load_project(project_path)


def _save_config(
    store: SettingsStore,
    project_path: Path,
    config: ProjectConfig,
    scope: ConfigScope,
) -> None:
    if scope == ConfigScope.GLOBAL:
        store.save_global(config)
    elif scope == ConfigScope.TREE:
        store.save_tree(project_path, config)
    else:
        store.save_project(project_path, config)
