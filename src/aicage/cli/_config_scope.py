from dataclasses import dataclass
from pathlib import Path

from aicage.cli_types import ConfigLabel, ConfigScope
from aicage.config.config_store import SettingsStore


@dataclass(frozen=True)
class _ConfigLocation:
    path: Path
    label: ConfigLabel


def config_location(
    store: SettingsStore,
    project_path: Path,
    scope: ConfigScope | None,
) -> _ConfigLocation:
    if scope == ConfigScope.GLOBAL:
        return _ConfigLocation(store.global_config_path(), "Global")
    if scope == ConfigScope.TREE:
        return _ConfigLocation(store.tree_config_path(project_path), "Directory tree")
    return _ConfigLocation(store.project_config_path(project_path), "Project")
