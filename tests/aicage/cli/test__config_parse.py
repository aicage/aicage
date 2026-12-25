import argparse
from unittest import TestCase

from aicage.cli._config_parse import parse_config_command
from aicage.cli._errors import CliError
from aicage.cli_types import (
    ConfigInfoArgs,
    ConfigRemoveArgs,
    ConfigScope,
    ConfigUpdateArgs,
)


class ConfigParseTests(TestCase):
    def test_parse_config_command_parses_info_commands(self) -> None:
        for config_tokens, scope in (
            ([], ConfigScope.PROJECT),
            (["info"], ConfigScope.PROJECT),
            (["print"], ConfigScope.PROJECT),
            (["info", "global"], ConfigScope.GLOBAL),
        ):
            with self.subTest(config_tokens=config_tokens):
                parsed = parse_config_command(config_tokens, _options(), [], None)

                assert isinstance(parsed, ConfigInfoArgs)
                self.assertEqual(scope, parsed.scope)

    def test_parse_config_command_parses_remove_commands(self) -> None:
        for config_tokens, scope in (
            (["remove", "codex"], ConfigScope.PROJECT),
            (["remove", "tree", "codex"], ConfigScope.TREE),
        ):
            with self.subTest(config_tokens=config_tokens):
                parsed = parse_config_command(config_tokens, _options(), [], None)

                assert isinstance(parsed, ConfigRemoveArgs)
                self.assertEqual("codex", parsed.agent)
                self.assertEqual(scope, parsed.scope)

    def test_parse_config_command_parses_update_with_docker_args(self) -> None:
        parsed = parse_config_command(
            ["global"],
            _options(
                docker=True,
                extension=["gh"],
                git=True,
                menu="none",
                share=["data"],
            ),
            ["-e", "GLOBAL_VAR=0"],
            ["codex"],
        )

        assert isinstance(parsed, ConfigUpdateArgs)
        self.assertEqual("global", parsed.scope)
        self.assertEqual("codex", parsed.agent)
        self.assertEqual("-e GLOBAL_VAR=0", parsed.docker_args)
        self.assertEqual("none", parsed.menu)
        self.assertTrue(parsed.docker_socket)
        self.assertEqual(["data"], parsed.shares)
        self.assertEqual(["gh"], parsed.extensions)
        self.assertTrue(parsed.git)

    def test_parse_config_command_parses_inline_update(self) -> None:
        parsed = parse_config_command(
            ["tree"], _options(extension=["gh"]), ["codex"], None
        )

        assert isinstance(parsed, ConfigUpdateArgs)
        self.assertEqual("tree", parsed.scope)
        self.assertEqual("codex", parsed.agent)
        self.assertEqual(["gh"], parsed.extensions)

    def test_parse_config_command_parses_update_with_options_after_agent(
        self,
    ) -> None:
        parsed = parse_config_command(
            ["tree", "codex"], _options(extension=["gh"]), [], None
        )

        assert isinstance(parsed, ConfigUpdateArgs)
        self.assertEqual("tree", parsed.scope)
        self.assertEqual("codex", parsed.agent)
        self.assertEqual(["gh"], parsed.extensions)

    def test_parse_config_command_rejects_invalid_targets(self) -> None:
        cases: tuple[tuple[list[str], list[str], list[str] | None, str], ...] = (
            (["info", "codex"], [], None, "Use '--config info [global|tree]'."),
            (
                ["remove"],
                [],
                None,
                "Use '--config remove <agent>' or '--config remove <global|tree> <agent>'.",
            ),
            (
                ["remove", "global"],
                [],
                None,
                "Use '--config remove <agent>' or '--config remove <global|tree> <agent>'.",
            ),
            (
                ["remove", "codex", "extra"],
                [],
                None,
                "Use '--config remove <agent>' or '--config remove <global|tree> <agent>'.",
            ),
            (
                ["tree"],
                [],
                ["codex", "exec"],
                "Configuration updates require exactly one agent after '--'.",
            ),
        )
        for config_tokens, remaining, post_argv, message in cases:
            with self.subTest(config_tokens=config_tokens):
                with self.assertRaises(CliError) as raised:
                    parse_config_command(
                        config_tokens, _options(), remaining, post_argv
                    )
                self.assertEqual(message, str(raised.exception))

    def test_parse_config_command_rejects_invalid_update_options(self) -> None:
        for options, message in (
            (
                _options(dry_run=True),
                "--dry-run cannot be used when updating configuration.",
            ),
            (
                _options(acp_wsl=True),
                "--acp-wsl cannot be used when updating configuration.",
            ),
        ):
            with self.subTest(options=options):
                with self.assertRaises(CliError) as raised:
                    parse_config_command(["global"], options, [], ["codex"])
                self.assertEqual(message, str(raised.exception))

    def test_parse_config_command_rejects_options_for_non_update_commands(
        self,
    ) -> None:
        for options in (
            _options(base="ubuntu"),
            _options(extension=["one"]),
            _options(git=False),
            _options(menu="none"),
            _options(share=["data"]),
            _options(ssh=False),
        ):
            with self.subTest(options=options):
                with self.assertRaises(CliError) as raised:
                    parse_config_command(["info"], options, [], None)
                self.assertEqual(
                    "No additional arguments are allowed with --config.",
                    str(raised.exception),
                )


def _options(**changes: object) -> argparse.Namespace:
    values: dict[str, object] = {
        "acp_wsl": False,
        "base": None,
        "docker": None,
        "dry_run": False,
        "extension": [],
        "git": None,
        "gpg": None,
        "menu": "ui",
        "path": None,
        "share": [],
        "ssh": None,
    }
    values.update(changes)
    return argparse.Namespace(**values)
