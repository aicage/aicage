import io
import os
from collections.abc import Sequence
from unittest import TestCase, mock

from aicage import __version__
from aicage.cli._errors import CliError
from aicage.cli._parse import parse_cli
from aicage.cli_types import (
    ConfigInfoArgs,
    ConfigRemoveArgs,
    ConfigUpdateArgs,
    ParsedArgs,
)
from aicage.config.errors import ConfigError


def _parse_run(argv: Sequence[str]) -> ParsedArgs:
    parsed = parse_cli(argv)
    if not isinstance(parsed, ParsedArgs):
        raise AssertionError(
            f"Expected a runnable command, got {type(parsed).__name__}."
        )
    return parsed


class ParseCliTests(TestCase):
    def test_parse_cli_path_defaults_to_cwd(self) -> None:
        with mock.patch.dict("os.environ", {"AICAGE_PATH": ""}):
            for argv in (
                ["codex"],
                ["--config", "info"],
                ["--config", "remove", "codex"],
            ):
                with self.subTest(argv=argv):
                    self.assertEqual(os.getcwd(), parse_cli(argv).path)

    def test_parse_cli_path_environment(self) -> None:
        with mock.patch.dict("os.environ", {"AICAGE_PATH": "/tmp/project"}):
            self.assertEqual("/tmp/project", _parse_run(["codex"]).path)
            self.assertEqual(
                "/tmp/other", _parse_run(["--path", "/tmp/other", "codex"]).path
            )

    def test_parse_cli_path(self) -> None:
        parsed = _parse_run(["--path", "/tmp/project", "codex"])
        self.assertEqual("/tmp/project", parsed.path)

    def test_parse_cli_path_for_config_commands(self) -> None:
        info = parse_cli(["--path", "/tmp/tree", "--config", "info", "tree"])
        remove = parse_cli(
            ["--path", "/tmp/tree", "--config", "remove", "tree", "codex"]
        )
        update = parse_cli(["--path", "/tmp/tree", "--config", "tree", "codex"])
        self.assertIsInstance(info, ConfigInfoArgs)
        self.assertIsInstance(remove, ConfigRemoveArgs)
        self.assertIsInstance(update, ConfigUpdateArgs)
        assert isinstance(info, ConfigInfoArgs)
        assert isinstance(remove, ConfigRemoveArgs)
        assert isinstance(update, ConfigUpdateArgs)
        self.assertEqual("/tmp/tree", info.path)
        self.assertEqual("/tmp/tree", remove.path)
        self.assertEqual("/tmp/tree", update.path)

    def test_parse_cli_path_environment_for_config(self) -> None:
        with mock.patch.dict("os.environ", {"AICAGE_PATH": "/tmp/tree"}):
            parsed = parse_cli(["--config", "info", "tree"])
        self.assertIsInstance(parsed, ConfigInfoArgs)
        assert isinstance(parsed, ConfigInfoArgs)
        self.assertEqual("/tmp/tree", parsed.path)

    def test_parse_cli_project_is_forwarded_to_docker(self) -> None:
        parsed = _parse_run(["--project", "value", "--", "codex"])
        self.assertEqual("--project value", parsed.docker_args)

    def test_parse_cli_docker_toggle(self) -> None:
        self.assertTrue(_parse_run(["--docker", "codex"]).docker_socket)
        self.assertFalse(_parse_run(["--docker", "off", "codex"]).docker_socket)

    def test_parse_cli_with_docker_args(self) -> None:
        with self.assertRaises(CliError) as ctx:
            parse_cli(["--dry-run", "--network=host", "codex", "--foo"])
        self.assertEqual(
            "Docker args require '--' before the agent.", str(ctx.exception)
        )

    def test_parse_cli_with_separator(self) -> None:
        with mock.patch("sys.stdin.isatty", return_value=True):
            parsed = _parse_run(["--dry-run", "--", "codex", "--bar"])
        self.assertTrue(parsed.dry_run)
        self.assertEqual("ui", parsed.menu)
        self.assertEqual("", parsed.docker_args)
        self.assertEqual("codex", parsed.agent)
        self.assertEqual(["--bar"], parsed.agent_args)
        self.assertEqual([], parsed.shares)

    def test_parse_cli_with_separator_and_docker_args(self) -> None:
        with mock.patch("sys.stdin.isatty", return_value=True):
            parsed = _parse_run(
                [
                    "--dry-run",
                    "-v",
                    "/run/docker.sock:/run/docker.sock",
                    "--",
                    "codex",
                    "--bar",
                ]
            )
        self.assertTrue(parsed.dry_run)
        self.assertEqual("ui", parsed.menu)
        self.assertEqual("-v /run/docker.sock:/run/docker.sock", parsed.docker_args)
        self.assertEqual("codex", parsed.agent)
        self.assertEqual(["--bar"], parsed.agent_args)
        self.assertFalse(parsed.docker_socket)
        self.assertEqual([], parsed.shares)
        self.assertIsInstance(parsed, ParsedArgs)

    def test_parse_cli_without_docker_args(self) -> None:
        with mock.patch("sys.stdin.isatty", return_value=True):
            parsed = _parse_run(["codex", "--flag"])
        self.assertFalse(parsed.dry_run)
        self.assertEqual("ui", parsed.menu)
        self.assertEqual("", parsed.docker_args)
        self.assertEqual("codex", parsed.agent)
        self.assertEqual(["--flag"], parsed.agent_args)
        self.assertFalse(parsed.docker_socket)
        self.assertEqual([], parsed.shares)
        self.assertIsInstance(parsed, ParsedArgs)

    def test_parse_cli_agent_config_flag_after_agent(self) -> None:
        parsed = _parse_run(
            [
                "--menu",
                "none",
                "codex",
                "exec",
                "--config",
                "model_supports_reasoning_summaries=true",
            ]
        )
        self.assertEqual("none", parsed.menu)
        self.assertEqual("codex", parsed.agent)
        self.assertEqual(
            [
                "exec",
                "--config",
                "model_supports_reasoning_summaries=true",
            ],
            parsed.agent_args,
        )
        self.assertIsInstance(parsed, ParsedArgs)

    def test_parse_cli_flags_after_agent_are_agent_args(self) -> None:
        with mock.patch("sys.stdin.isatty", return_value=True):
            parsed = _parse_run(["codex", "--foo", "--menu", "none"])
        self.assertEqual("ui", parsed.menu)
        self.assertEqual("codex", parsed.agent)
        self.assertEqual(["--foo", "--menu", "none"], parsed.agent_args)

    def test_parse_cli_unknown_agent_preserves_config_flag_after_agent(self) -> None:
        parsed = _parse_run(["forge", "exec", "--config", "custom=true"])
        self.assertEqual("forge", parsed.agent)
        self.assertEqual(["exec", "--config", "custom=true"], parsed.agent_args)
        self.assertIsInstance(parsed, ParsedArgs)

    def test_parse_cli_uses_no_menu_without_tty(self) -> None:
        with mock.patch("sys.stdin.isatty", return_value=False):
            parsed = _parse_run(["codex"])

        self.assertEqual("none", parsed.menu)

    def test_parse_config_update_uses_no_menu_without_tty(self) -> None:
        with mock.patch("sys.stdin.isatty", return_value=False):
            parsed = _parse_run(["--config", "global", "--", "codex"])

        self.assertIsInstance(parsed, ConfigUpdateArgs)
        self.assertEqual("none", parsed.menu)

    def test_parse_cli_preserves_explicit_ui_menu_without_tty(self) -> None:
        with mock.patch("sys.stdin.isatty", return_value=False):
            parsed = _parse_run(["--menu", "ui", "codex"])

        self.assertEqual("ui", parsed.menu)

    def test_parse_cli_help_exits(self) -> None:
        with mock.patch("sys.stdout", new_callable=io.StringIO) as stdout:
            with self.assertRaises(SystemExit) as ctx:
                parse_cli(["--help"])
        self.assertEqual(0, ctx.exception.code)
        self.assertIn("Usage:", stdout.getvalue())

    def test_parse_cli_version_exits(self) -> None:
        with mock.patch("sys.stdout", new_callable=io.StringIO) as stdout:
            with self.assertRaises(SystemExit) as ctx:
                parse_cli(["--version"])
        self.assertEqual(0, ctx.exception.code)
        self.assertEqual(f"{__version__}\n", stdout.getvalue())

    def test_parse_cli_short_version_exits(self) -> None:
        with mock.patch("sys.stdout", new_callable=io.StringIO) as stdout:
            with self.assertRaises(SystemExit) as ctx:
                parse_cli(["-v"])
        self.assertEqual(0, ctx.exception.code)
        self.assertEqual(f"{__version__}\n", stdout.getvalue())

    def test_parse_cli_requires_arguments(self) -> None:
        with self.assertRaises(CliError) as ctx:
            parse_cli([])
        self.assertIn("Missing argument. Provide an agent name", str(ctx.exception))
        self.assertIn("Available agents:", str(ctx.exception))

    def test_parse_cli_requires_agent_after_separator(self) -> None:
        with self.assertRaises(CliError):
            parse_cli(["--"])

    def test_parse_cli_requires_agent_name(self) -> None:
        with self.assertRaises(CliError):
            parse_cli([""])

    def test_parse_cli_requires_arguments_without_agent_list_on_config_error(
        self,
    ) -> None:
        with mock.patch(
            "aicage.cli._parse.load_bases", side_effect=ConfigError("broken")
        ):
            with self.assertRaises(CliError) as ctx:
                parse_cli([])
        self.assertEqual(
            "Missing argument. Provide an agent name.",
            str(ctx.exception),
        )

    def test_parse_cli_requires_separator_for_docker_args(self) -> None:
        with self.assertRaises(CliError) as ctx:
            parse_cli(["-v", "/test-tmp/folder:/test-tmp/folder", "codex"])
        self.assertEqual(
            "Docker args require '--' before the agent.", str(ctx.exception)
        )

    def test_parse_cli_accepts_git_for_agent(self) -> None:
        parsed = _parse_run(["--git", "--", "codex"])

        self.assertEqual("codex", parsed.agent)
        self.assertTrue(parsed.git)

    def test_parse_cli_accepts_bare_git_for_agent(self) -> None:
        parsed = _parse_run(["--git", "codex"])

        self.assertEqual("codex", parsed.agent)
        self.assertTrue(parsed.git)

    def test_parse_cli_accepts_git_off_for_agent(self) -> None:
        parsed = _parse_run(["--git", "off", "codex"])

        self.assertEqual("codex", parsed.agent)
        self.assertFalse(parsed.git)

    def test_parse_cli_leaves_git_unset_without_option(self) -> None:
        parsed = _parse_run(["codex"])

        self.assertIsNone(parsed.git)

    def test_parse_cli_accepts_bare_ssh_for_agent(self) -> None:
        parsed = _parse_run(["--ssh", "codex"])

        self.assertEqual("codex", parsed.agent)
        self.assertTrue(parsed.ssh)

    def test_parse_cli_accepts_ssh_off_for_agent(self) -> None:
        parsed = _parse_run(["--ssh", "off", "codex"])

        self.assertEqual("codex", parsed.agent)
        self.assertFalse(parsed.ssh)

    def test_parse_cli_accepts_bare_gpg_for_agent(self) -> None:
        parsed = _parse_run(["--gpg", "codex"])

        self.assertEqual("codex", parsed.agent)
        self.assertTrue(parsed.gpg)

    def test_parse_cli_accepts_gpg_off_for_agent(self) -> None:
        parsed = _parse_run(["--gpg", "off", "codex"])

        self.assertEqual("codex", parsed.agent)
        self.assertFalse(parsed.gpg)

    def test_parse_cli_leaves_credentials_unset_without_options(self) -> None:
        parsed = _parse_run(["codex"])

        self.assertIsNone(parsed.ssh)
        self.assertIsNone(parsed.gpg)

    def test_parse_cli_flags_before_separator(self) -> None:
        parsed = _parse_run(
            [
                "--docker",
                "--dry-run",
                "--",
                "codex",
            ]
        )
        self.assertTrue(parsed.dry_run)
        self.assertTrue(parsed.docker_socket)
        self.assertEqual("", parsed.docker_args)
        self.assertEqual("codex", parsed.agent)
        self.assertEqual([], parsed.shares)

    def test_parse_cli_with_share(self) -> None:
        parsed = _parse_run(
            ["--share", "data", "--share", "/test-tmp/one:ro", "--", "codex"]
        )
        self.assertEqual(["data", "/test-tmp/one:ro"], parsed.shares)

    def test_parse_cli_with_extensions(self) -> None:
        parsed = _parse_run(["--extension", "one", "--extension", "two", "--", "codex"])

        self.assertEqual(["one", "two"], parsed.extensions)

    def test_parse_cli_with_acp_wsl(self) -> None:
        parsed = _parse_run(["--acp-wsl", "--", "codex"])

        self.assertTrue(parsed.acp_wsl)

    def test_parse_cli_with_base(self) -> None:
        parsed = _parse_run(["--base", "ubuntu", "--", "codex"])

        self.assertEqual("ubuntu", parsed.base)

    def test_parse_cli_with_menu_none(self) -> None:
        parsed = _parse_run(["--menu", "none", "codex"])
        self.assertEqual("none", parsed.menu)
        self.assertEqual("codex", parsed.agent)

    def test_parse_cli_rejects_simple_menu(self) -> None:
        with self.assertRaises(SystemExit) as ctx:
            parse_cli(["--menu", "simple", "codex"])

        self.assertEqual(2, ctx.exception.code)

    def test_parse_cli_help_shows_config_default(self) -> None:
        with mock.patch("sys.stdout", new_callable=io.StringIO) as stdout:
            with self.assertRaises(SystemExit):
                parse_cli(["--help"])

        output = stdout.getvalue()
        self.assertIn("aicage --config\n", output)
        self.assertIn(
            "--config [<command>] Inspect or change saved configuration; see usage above.",
            output,
        )
        self.assertIn("--menu <mode>", output)
        self.assertIn("[--git [on|off]]", output)
        self.assertIn("[--ssh [on|off]]", output)
        self.assertIn("[--gpg [on|off]]", output)
        self.assertIn("[--base <id>]", output)
        self.assertIn("[--extension <id>]...", output)
        self.assertIn("--base <id>          Select the agent base image.", output)
        self.assertIn(
            "--git [on|off]       Enable or disable Git configuration and repository mounts (default: on).",
            output,
        )
        self.assertIn(
            "--ssh [on|off]       Enable or disable SSH credential forwarding; --ssh means on.",
            output,
        )
        self.assertIn(
            "--gpg [on|off]       Enable or disable GnuPG credential forwarding; --gpg means on.",
            output,
        )
        self.assertNotIn("simple", output)
        self.assertNotIn("--stdio", output)
