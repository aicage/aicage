from unittest import TestCase

from aicage.cli_types import (
    ConfigInfoArgs,
    ConfigRemoveArgs,
    ConfigScope,
    ConfigUpdateArgs,
    ParsedArgs,
)


class ParsedArgsTests(TestCase):
    def test_parsed_args_fields(self) -> None:
        parsed = ParsedArgs(
            dry_run=True,
            docker_args="--net=host",
            agent="codex",
            agent_args=["--flag"],
            docker_socket=False,
            shares=["/test-tmp/one", "/test-tmp/two:ro"],
            path=".",
        )

        self.assertTrue(parsed.dry_run)
        self.assertEqual("--net=host", parsed.docker_args)
        self.assertEqual("codex", parsed.agent)
        self.assertEqual(["--flag"], parsed.agent_args)
        self.assertFalse(parsed.docker_socket)
        self.assertEqual(["/test-tmp/one", "/test-tmp/two:ro"], parsed.shares)
        self.assertEqual("ui", parsed.menu)
        self.assertFalse(parsed.acp_wsl)

    def test_config_command_shapes(self) -> None:
        self.assertEqual(
            ConfigScope.PROJECT, ConfigInfoArgs(ConfigScope.PROJECT, path=".").scope
        )
        self.assertEqual(
            ConfigScope.PROJECT,
            ConfigRemoveArgs("codex", ConfigScope.PROJECT, path=".").scope,
        )
        self.assertEqual(
            "global",
            ConfigUpdateArgs(
                False, "", "codex", [], False, [], scope=ConfigScope.GLOBAL, path="."
            ).scope,
        )


class ConfigScopeTests(TestCase):
    def test_configuration_title_returns_scope_configuration_title(self) -> None:
        self.assertEqual(
            "project configuration", ConfigScope.PROJECT.configuration_title
        )
        self.assertEqual("global configuration", ConfigScope.GLOBAL.configuration_title)
        self.assertEqual(
            "directory tree configuration", ConfigScope.TREE.configuration_title
        )

    def test_label_returns_scope_label(self) -> None:
        self.assertEqual("Project", ConfigScope.PROJECT.label)
        self.assertEqual("Global", ConfigScope.GLOBAL.label)
        self.assertEqual("Directory tree", ConfigScope.TREE.label)
