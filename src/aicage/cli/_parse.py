import argparse
import sys
from collections.abc import Sequence
from typing import Literal

from aicage import __version__
from aicage._logging import get_logger
from aicage.cli._errors import CliError
from aicage.cli_types import (
    CliArgs,
    ConfigInfoArgs,
    ConfigRemoveArgs,
    ConfigScope,
    ConfigUpdateArgs,
    ParsedArgs,
)
from aicage.config.agent.loader import load_agents
from aicage.config.base.loader import load_bases
from aicage.config.errors import ConfigError

_MAX_CONFIG_TOKENS = 3
_INLINE_CONFIG_UPDATE_TOKENS = 2
_DRY_RUN_OPTION = "--dry-run"
_MENU_OPTION = "--menu"
_DOCKER_OPTION = "--docker"
_ACP_WSL_OPTION = "--acp-wsl"
_BASE_OPTION = "--base"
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
    _SHARE_OPTION,
    _EXTENSION_OPTION,
    _GIT_OPTION,
    _SSH_OPTION,
    _GPG_OPTION,
}
_TOGGLE_OPTIONS: set[str] = {_DOCKER_OPTION, _GIT_OPTION, _SSH_OPTION, _GPG_OPTION}
_ConfigAction = Literal["info", "remove", "global", "tree"]

_CONFIG_ACTION_ALIASES: dict[str, _ConfigAction] = {
    "print": "info",
}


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
            "[--share <path>]... [--extension <id>]... <agent> [<agent-args>]\n"
            "  aicage [--menu <mode>] [--dry-run] [--docker [on|off]] [--acp-wsl] [--base <id>] "
            "[--git [on|off]] [--ssh [on|off]] [--gpg [on|off]] "
            "[--share <path>]... [--extension <id>]... <docker-args> -- <agent>"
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
        parsed_config = _parse_config_command(config_tokens, opts, remaining, post_argv)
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
        opts.menu,
        extensions=opts.extension,
        git=opts.git,
        ssh=opts.ssh,
        gpg=opts.gpg,
        base=opts.base,
        acp_wsl=opts.acp_wsl,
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


def _normalize_config_action(action: str) -> _ConfigAction:
    match _CONFIG_ACTION_ALIASES.get(action, action):
        case "info" | "remove" | "global" | "tree" as normalized:
            return normalized
        case _:
            raise CliError(f"Unknown config action: {action}")


def _parse_config_command(
    config_tokens: list[str],
    opts: argparse.Namespace,
    remaining: list[str],
    post_argv: list[str] | None,
) -> CliArgs:
    if not config_tokens:
        config_tokens = ["info"]
    if len(config_tokens) > _MAX_CONFIG_TOKENS:
        raise CliError("Too many values for --config.")
    raw_action = config_tokens[0]
    config_action = _normalize_config_action(raw_action)
    if _is_config_update(config_action, config_tokens, post_argv):
        if post_argv is None or len(post_argv) != 1:
            raise CliError(
                "Configuration updates require exactly one agent after '--'."
            )
        update_scope = _config_scope(config_action)
        if update_scope is None:
            raise CliError("Configuration updates require a global or tree scope.")
        return _config_update_args(
            opts, " ".join(remaining).strip(), post_argv[0], update_scope
        )
    if (
        config_action in {"global", "tree"}
        and len(config_tokens) == 1
        and post_argv is None
        and len(remaining) == 1
    ):
        scope: ConfigScope = "global" if config_action == "global" else "tree"
        return _config_update_args(opts, "", remaining[0], scope)
    if (
        remaining
        or post_argv
        or opts.docker
        or opts.acp_wsl
        or opts.base is not None
        or opts.dry_run
        or opts.share
        or opts.extension
        or opts.git is not None
        or opts.ssh is not None
        or opts.gpg is not None
        or opts.menu != "ui"
    ) and not _is_inline_config_update(
        config_action, config_tokens, remaining, post_argv
    ):
        raise CliError("No additional arguments are allowed with --config.")
    if config_action == "remove":
        remove_agent, remove_scope = _remove_config_target(config_tokens[1:])
        return ConfigRemoveArgs(remove_agent, remove_scope)
    config_agent, config_scope = _config_target(config_action, config_tokens)
    if config_action == "info":
        return ConfigInfoArgs(config_scope)
    if config_agent is None:
        raise CliError(f"An agent is required with '--config {config_action}'.")
    return _config_update_args(opts, "", config_agent, config_action)


def _config_update_args(
    opts: argparse.Namespace,
    docker_args: str,
    agent: str,
    scope: ConfigScope,
) -> ConfigUpdateArgs:
    if opts.dry_run:
        raise CliError("--dry-run cannot be used when updating configuration.")
    if opts.acp_wsl:
        raise CliError("--acp-wsl cannot be used when updating configuration.")
    return ConfigUpdateArgs(
        opts.dry_run,
        docker_args,
        agent,
        [],
        opts.docker,
        opts.share,
        opts.menu,
        extensions=opts.extension,
        git=opts.git,
        ssh=opts.ssh,
        gpg=opts.gpg,
        base=opts.base,
        scope=scope,
    )


def _is_config_update(
    config_action: _ConfigAction,
    config_tokens: list[str],
    post_argv: list[str] | None,
) -> bool:
    return (
        config_action in {"global", "tree"}
        and len(config_tokens) == 1
        and post_argv is not None
    )


def _is_inline_config_update(
    config_action: _ConfigAction,
    config_tokens: list[str],
    remaining: list[str],
    post_argv: list[str] | None,
) -> bool:
    return (
        config_action in {"global", "tree"}
        and len(config_tokens) == _INLINE_CONFIG_UPDATE_TOKENS
        and not remaining
        and post_argv is None
    )


def _config_target(
    config_action: _ConfigAction,
    config_tokens: list[str],
) -> tuple[str | None, ConfigScope | None]:
    values = config_tokens[1:]
    if config_action in {"global", "tree"}:
        if len(values) != 1:
            raise CliError(f"An agent is required with '--config {config_action}'.")
        return values[0], None
    if config_action == "info":
        return _info_config_target(values)
    return _remove_config_target(values)


def _info_config_target(values: list[str]) -> tuple[None, ConfigScope | None]:
    if not values:
        return None, None
    scope = _config_scope(values[0]) if len(values) == 1 else None
    if scope is not None:
        return None, scope
    raise CliError("Use '--config info [global|tree]'.")


def _remove_config_target(values: list[str]) -> tuple[str, ConfigScope | None]:
    usage = "Use '--config remove <agent>' or '--config remove <global|tree> <agent>'."
    if not values:
        raise CliError(usage)
    scope = _config_scope(values[0])
    if scope is None:
        if len(values) == 1:
            return values[0], None
        raise CliError(usage)
    if len(values) == _MAX_CONFIG_TOKENS - 1:
        return values[1], scope
    raise CliError(usage)


def _config_scope(value: str) -> ConfigScope | None:
    if value == "global":
        return "global"
    if value == "tree":
        return "tree"
    return None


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
