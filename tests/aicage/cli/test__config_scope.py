from pathlib import Path
from unittest import TestCase, mock

from aicage.cli._config_scope import _ConfigLocation, config_location
from aicage.cli_types import ConfigScope


class ConfigScopeTests(TestCase):
    def test_config_location_returns_project_path_and_label(self) -> None:
        path = Path("project.yml")
        store = mock.Mock()
        store.project_config_path.return_value = path

        result = config_location(store, Path("project"), ConfigScope.PROJECT)

        self.assertEqual(_ConfigLocation(path, "Project"), result)

    def test_config_location_returns_global_path_and_label(self) -> None:
        path = Path("global.yml")
        store = mock.Mock()
        store.global_config_path.return_value = path

        result = config_location(store, Path("project"), ConfigScope.GLOBAL)

        self.assertEqual(_ConfigLocation(path, "Global"), result)

    def test_config_location_returns_tree_path_and_label(self) -> None:
        project_path = Path("project")
        path = Path("tree.yml")
        store = mock.Mock()
        store.tree_config_path.return_value = path

        result = config_location(store, project_path, ConfigScope.TREE)

        self.assertEqual(_ConfigLocation(path, "Directory tree"), result)
        store.tree_config_path.assert_called_once_with(project_path)
