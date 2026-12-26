import io
import tempfile
from pathlib import Path
from unittest import TestCase, mock

from aicage.cli import _info_config as info_config
from aicage.cli_types import ConfigScope
from aicage.config.project_config import _PROJECT_AGENTS_KEY, AgentConfig, ProjectConfig


class InfoConfigTests(TestCase):
    def setUp(self) -> None:
        patcher = mock.patch("aicage.cli._info_config._print_effective_image_refs")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_info_config_tree_uses_selected_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            directory = Path(tmp_dir).resolve()
            store = mock.Mock()
            store.tree_config_path.return_value = directory / "missing"
            with (
                mock.patch("aicage.cli._info_config.SettingsStore", return_value=store),
                mock.patch("sys.stdout", new_callable=io.StringIO),
            ):
                info_config.info_config(ConfigScope.TREE, str(directory))
            self.assertEqual(
                [mock.call(path) for path in (*reversed(directory.parents), directory)],
                store.tree_config_path.call_args_list,
            )

    def test_info_config_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            config_path = Path(tmp_dir) / "project.yml"
            store = mock.Mock()
            store.project_config_path.return_value = config_path
            with (
                mock.patch("aicage.cli._info_config.SettingsStore", return_value=store),
                mock.patch("sys.stdout", new_callable=io.StringIO) as stdout,
            ):
                info_config.info_config(ConfigScope.PROJECT, str(Path.cwd()))

        output = stdout.getvalue()
        self.assertIn("Project config path:", output)
        self.assertIn(str(config_path), output)
        self.assertIn("(missing)", output)

    def test_info_config_empty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            config_path = Path(tmp_dir) / "project.yml"
            config_path.write_text("", encoding="utf-8")
            store = mock.Mock()
            store.project_config_path.return_value = config_path
            with (
                mock.patch("aicage.cli._info_config.SettingsStore", return_value=store),
                mock.patch("sys.stdout", new_callable=io.StringIO) as stdout,
            ):
                info_config.info_config(ConfigScope.PROJECT, str(Path.cwd()))

        self.assertIn("(empty)", stdout.getvalue())

    def test_info_config_contents(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            config_path = Path(tmp_dir) / "project.yml"
            config_path.write_text(f"{_PROJECT_AGENTS_KEY}: {{}}", encoding="utf-8")
            store = mock.Mock()
            store.project_config_path.return_value = config_path
            with (
                mock.patch("aicage.cli._info_config.SettingsStore", return_value=store),
                mock.patch("sys.stdout", new_callable=io.StringIO) as stdout,
            ):
                info_config.info_config(ConfigScope.PROJECT, str(Path.cwd()))

        self.assertIn(f"{_PROJECT_AGENTS_KEY}: {{}}", stdout.getvalue())

    def test_info_config_global(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            config_path = Path(tmp_dir) / "global.yml"
            store = mock.Mock()
            store.global_config_path.return_value = config_path
            with (
                mock.patch("aicage.cli._info_config.SettingsStore", return_value=store),
                mock.patch("sys.stdout", new_callable=io.StringIO) as stdout,
            ):
                info_config.info_config(ConfigScope.GLOBAL, str(Path.cwd()))

        self.assertIn("Global config path:", stdout.getvalue())
        self.assertIn(str(config_path), stdout.getvalue())


class EffectiveImageInfoTests(TestCase):
    def test_info_config_uses_default_base_for_effective_image(self) -> None:
        directory = Path("/project")
        store = mock.Mock()
        store.load_global.return_value = ProjectConfig(
            path="/", agents={"codex": AgentConfig()}
        )
        with (
            mock.patch("aicage.cli._info_config.load_bases", return_value={}),
            mock.patch(
                "aicage.cli._info_config.load_agents",
                return_value={"codex": mock.Mock()},
            ),
            mock.patch("aicage.cli._info_config.load_extensions", return_value={}),
            mock.patch("aicage.cli._info_config.filter_bases", return_value={"ubuntu"}),
            mock.patch(
                "aicage.cli._info_config.resolve_image_ref", return_value="base-image"
            ) as resolve,
            mock.patch("sys.stdout", new_callable=io.StringIO) as stdout,
        ):
            info_config._print_effective_image_refs(
                store, directory, ConfigScope.GLOBAL
            )
        self.assertIn("codex: base-image", stdout.getvalue())
        self.assertEqual("ubuntu", resolve.call_args.args[2])
        self.assertEqual([], resolve.call_args.args[3])

    def test_info_config_tree_prints_effective_image_for_each_agent(self) -> None:
        directory = Path("/work/project")
        store = mock.Mock()
        store.load_global.return_value = ProjectConfig(
            path="/", agents={"codex": AgentConfig(base="ubuntu", extensions=["gh"])}
        )
        store.load_tree.side_effect = lambda path: ProjectConfig(
            path=str(path),
            agents={"codex": AgentConfig(base="fedora")} if path == directory else {},
        )
        with (
            mock.patch("aicage.cli._info_config.load_bases", return_value={}),
            mock.patch(
                "aicage.cli._info_config.load_agents",
                return_value={"codex": mock.Mock()},
            ),
            mock.patch(
                "aicage.cli._info_config.load_extensions",
                return_value={"gh": mock.Mock()},
            ),
            mock.patch(
                "aicage.cli._info_config.filter_bases",
                return_value={"fedora", "ubuntu"},
            ),
            mock.patch(
                "aicage.cli._info_config.resolve_image_ref",
                return_value="computed-image",
            ) as resolve,
            mock.patch("sys.stdout", new_callable=io.StringIO) as stdout,
        ):
            info_config._print_effective_image_refs(store, directory, ConfigScope.TREE)
        self.assertIn("codex: computed-image", stdout.getvalue())
        self.assertEqual("fedora", resolve.call_args.args[2])
        self.assertEqual(["gh"], resolve.call_args.args[3])
