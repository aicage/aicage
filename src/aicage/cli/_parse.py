import argparse
import os
import sys
from collections.abc import Sequence

from aicage import __version__
from aicage._logging import get_logger
from aicage.cli._config_parse import parse_config_command
from aicage.cli._errors import CliError
from aicage.cli_types import (
    CliArgs,
    ConfigUpdateArgs,
    ParsedArgs,
)
from aicage.config.agent.loader import load_agents
from aicage.config.base.loader import load_bases
from aicage.config.errors import ConfigError

_DRY_RUN_OPTION = "--dry-run"
_MENU_OPTION = "--menu"
_DOCKER_OPTION = "--docker"
_ACP_WSL_OPTION = "--acp-wsl"
_BASE_OPTION = "--base"
_PATH_OPTION = "--path"
_PATH_ENV: str = "AICAGE_PATH"
_SHARE_OPTION = "--share"
_EXTENSION_OPTION = "--extension"
_GIT_OPTION = "--git"
_SSH_OPTION = "--ssh"
_GPG_OPTION = "--gpg"
_CONFIG_OPTION = "--config"
_HELP_SHORT_OPTION = "-h"
_HELP_OPTION = "--help"
_VERSION_SHORT_OPTION = "-v"
_VERSION_OPTION = "--version"
_OPTIONS_WITH_VALUES: set[str] = {
    _MENU_OPTION,
    _DOCKER_OPTION,
    _BASE_OPTION,
    _PATH_OPTION,
    _SHARE_OPTION,
    _EXTENSION_OPTION,
    _GIT_OPTION,
    _SSH_OPTION,
    _GPG_OPTION,
}
_TOGGLE_OPTIONS: set[str] = {_DOCKER_OPTION, _GIT_OPTION, _SSH_OPTION, _GPG_OPTION}


def parse_cli(argv: Sequence[str]) -> CliArgs:
    """
    Returns parsed CLI args.
    Docker args are captured as an opaque string; precedence is resolved later.
    """
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument(
        _DRY_RUN_OPTION,
        action="store_true",
        help="Print docker run command without executing.",
    )
    parser.add_argument(
        _MENU_OPTION,
        choices=["ui", "none"],
        default="ui",
        help="Select menu mode: ui or none.",
    )
    parser.add_argument(
        _DOCKER_OPTION,
        choices=["on", "off"],
        help="Mount the host Docker socket into the container.",
    )
    parser.add_argument(
        _ACP_WSL_OPTION,
        action="store_true",
        help="Translate ACP paths between Windows and WSL.",
    )
    parser.add_argument(
        _BASE_OPTION,
        help="Select the agent base image.",
    )
    parser.add_argument(
        _PATH_OPTION,
        help="Select the directory for Aicage's project and configuration context.",
    )
    parser.add_argument(
        _SHARE_OPTION,
        action="append",
        default=[],
        help="Mount a host directory into the container (repeatable).",
    )
    parser.add_argument(
        _EXTENSION_OPTION,
        action="append",
        default=[],
        help="Select an extension (repeatable).",
    )
    parser.add_argument(
        _GIT_OPTION,
        choices=["on", "off"],
        help="Enable or disable Git configuration and repository mounts.",
    )
    parser.add_argument(
        _SSH_OPTION,
        choices=["on", "off"],
        help="Enable or disable SSH credential forwarding.",
    )
    parser.add_argument(
        _GPG_OPTION,
        choices=["on", "off"],
        help="Enable or disable GnuPG credential forwarding.",
    )
    parser.add_argument(
        _CONFIG_OPTION,
        nargs="*",
        help="Perform config actions such as the default info or 'remove [agent]'.",
    )
    parser.add_argument(
        _HELP_SHORT_OPTION,
        _HELP_OPTION,
        action="store_true",
        help="Show help message and exit.",
    )
    pre_argv, post_argv = _split_argv(argv)
    pre_argv = _normalize_toggle_options(pre_argv)

    opts: argparse.Namespace
    remaining: list[str]
    if (
        len(pre_argv) == 1
        and pre_argv[0] in (_VERSION_SHORT_OPTION, _VERSION_OPTION)
        and post_argv is None
    ):
        print(__version__)
        get_logger().info("Displayed CLI version.")
        sys.exit(0)

    option_argv, agent_argv = _split_before_agent_args(pre_argv, post_argv)
    opts, remaining = parser.parse_known_args(option_argv)
    opts.path = opts.path or os.environ.get(_PATH_ENV) or os.getcwd()
    opts.docker = _toggle_value(opts.docker)
    opts.git = _toggle_value(opts.git)
    opts.ssh = _toggle_value(opts.ssh)
    opts.gpg = _toggle_value(opts.gpg)
    remaining.extend(agent_argv)
    if (
        opts.config is None
        and not sys.stdin.isatty()
        and _MENU_OPTION not in option_argv
    ):
        opts.menu = "none"

    if opts.help:
        usage: str = (
            "Usage:\n"
            "  aicage <agent>\n"
            "  aicage [--menu <mode>] [--dry-run] [--docker [on|off]] [--acp-wsl] [--base <id>] "
            "[--git [on|off]] [--ssh [on|off]] [--gpg [on|off]] "
            "[--share <path>]... [--extension <id>]... [--path <path>] <agent> [<agent-args>]\n"
            "  aicage [--menu <mode>] [--dry-run] [--docker [on|off]] [--acp-wsl] [--base <id>] "
            "[--git [on|off]] [--ssh [on|off]] [--gpg [on|off]] "
            "[--share <path>]... [--extension <id>]... [--path <path>] <docker-args> -- <agent>"
            " [<agent-args>]\n"
            "  aicage --config\n"
            "  aicage --config info\n"
            "  aicage --config info <global|tree>\n"
            "  aicage --config remove <agent>\n"
            "  aicage --config remove <global|tree> <agent>\n"
            "  aicage --config global <agent>\n"
            "  aicage --config tree <agent>\n"
            "  aicage [<options>] --config <global|tree> <agent>\n"
            "  aicage [<docker-args>] --config <global|tree> -- <agent>\n"
            "  aicage --version\n\n"
            "Arguments:\n"
            "  --dry-run            Print the generated docker run command and exit.\n"
            "  --menu <mode>        Choose menu mode: ui or none.\n"
            "  --docker [on|off]    Enable or disable the Docker socket; --docker means on.\n"
            "  --acp-wsl            Translate ACP paths between Windows and WSL.\n"
            "  --base <id>          Select the agent base image.\n"
            "  --path <path>        Select the project and configuration context directory.\n"
            "  --git [on|off]       Enable or disable Git configuration and repository mounts (default: on).\n"
            "  --ssh [on|off]       Enable or disable SSH credential forwarding; --ssh means on.\n"
            "  --gpg [on|off]       Enable or disable GnuPG credential forwarding; --gpg means on.\n"
            "  --share <path>       Mount a host path into the container. Repeatable.\n"
            "  --extension <id>     Select an extension. Repeatable.\n"
            "  --config [<command>] Inspect or change saved configuration; see usage above.\n"
            "  -v, --version        Print aicage version and exit.\n"
            "  -h, --help           Show this help and exit.\n\n"
            "Behavior:\n"
            "  - '--menu ui' uses the default config overview.\n"
            "  - '--menu none' skips menus and uses defaults.\n"
            "  - The default menu is 'ui' with a TTY and 'none' without one.\n"
            "  - Docker TTY allocation is enabled only when stdin is a TTY.\n"
            "  - aicage options are parsed only before <agent>.\n"
            "  - <docker-args> are forwarded verbatim to docker run.\n"
            "  - If docker args are present, use '--' before <agent>.\n"
            "  - <agent-args> are forwarded verbatim to the agent.\n"
        )
        print(usage)
        get_logger().info("Displayed CLI usage help.")
        sys.exit(0)

    if opts.config is not None:
        config_tokens: list[str] = opts.config
        parsed_config = parse_config_command(config_tokens, opts, remaining, post_argv)
        if (
            isinstance(parsed_config, ConfigUpdateArgs)
            and not sys.stdin.isatty()
            and _MENU_OPTION not in option_argv
        ):
            parsed_config.menu = "none"
        return parsed_config

    docker_args, agent, agent_args = _parse_agent_section(remaining, post_argv)

    if not agent:
        raise CliError("Agent name is required.")

    return ParsedArgs(
        opts.dry_run,
        docker_args,
        agent,
        agent_args,
        opts.docker,
        opts.share,
        menu=opts.menu,
        extensions=opts.extension,
        git=opts.git,
        ssh=opts.ssh,
        gpg=opts.gpg,
        base=opts.base,
        acp_wsl=opts.acp_wsl,
        path=opts.path,
    )


def _split_argv(argv: Sequence[str]) -> tuple[list[str], list[str] | None]:
    if "--" not in argv:
        return list(argv), None
    sep_index = argv.index("--")
    pre_argv = list(argv[:sep_index])
    post_argv = list(argv[sep_index + 1 :])
    return pre_argv, post_argv


def _normalize_toggle_options(argv: list[str]) -> list[str]:
    normalized: list[str] = []
    index = 0
    while index < len(argv):
        token = argv[index]
        if token not in _TOGGLE_OPTIONS:
            normalized.append(token)
            index += 1
            continue
        if index + 1 < len(argv) and argv[index + 1] in {"on", "off"}:
            normalized.extend((token, argv[index + 1]))
            index += 2
            continue
        normalized.append(f"{token}=on")
        index += 1
    return normalized


def _toggle_value(value: str | None) -> bool | None:
    if value is None:
        return None
    return value == "on"


def _split_before_agent_args(
    argv: list[str],
    post_argv: list[str] | None,
) -> tuple[list[str], list[str]]:
    if post_argv is not None:
        return argv, []
    index = 0
    while index < len(argv):
        token = argv[index]
        if token == _CONFIG_OPTION:
            return argv, []
        if token in _OPTIONS_WITH_VALUES:
            index += 2
            continue
        if _is_agent_token(token):
            return argv[:index], argv[index:]
        index += 1
    return argv, []


def _is_agent_token(token: str) -> bool:
    return not token.startswith("-") and "=" not in token


def _parse_agent_section(
    remaining: list[str],
    post_argv: list[str] | None,
) -> tuple[str, str, list[str]]:
    if post_argv is not None:
        if not post_argv:
            raise CliError("Missing agent after '--'.")
        docker_args = " ".join(remaining).strip()
        return docker_args, post_argv[0], post_argv[1:]
    if not remaining:
        raise CliError(_missing_agent_message())
    first: str = remaining[0]
    if first.startswith("-") or "=" in first:
        raise CliError("Docker args require '--' before the agent.")
    return "", first, remaining[1:]


def _missing_agent_message() -> str:
    message = "Missing argument. Provide an agent name."
    available_agents = _available_agents()
    if not available_agents:
        return message
    agent_list = ", ".join(available_agents)
    return f"{message} Available agents: {agent_list}."


def _available_agents() -> list[str]:
    try:
        return sorted(load_agents(load_bases()))
    except ConfigError:
        return []
