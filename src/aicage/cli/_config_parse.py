import argparse
from enum import StrEnum

from aicage.cli._errors import CliError
from aicage.cli_types import (
    CliArgs,
    ConfigInfoArgs,
    ConfigRemoveArgs,
    ConfigScope,
    ConfigUpdateArgs,
)

_MAX_CONFIG_TOKENS = 3
_INLINE_CONFIG_UPDATE_TOKENS = 2


class _ConfigAction(StrEnum):
    INFO = "info"
    REMOVE = "remove"
    GLOBAL = "global"
    TREE = "tree"


_CONFIG_ACTION_SCOPES: dict[_ConfigAction, ConfigScope] = {
    _ConfigAction.GLOBAL: ConfigScope.GLOBAL,
    _ConfigAction.TREE: ConfigScope.TREE,
}

_CONFIG_ACTION_ALIASES: dict[str, _ConfigAction] = {
    "print": _ConfigAction.INFO,
}


def parse_config_command(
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
        return _config_update_args(
            opts,
            " ".join(remaining).strip(),
            post_argv[0],
            _CONFIG_ACTION_SCOPES[config_action],
        )
    if (
        config_action in _CONFIG_ACTION_SCOPES
        and len(config_tokens) == 1
        and post_argv is None
        and len(remaining) == 1
    ):
        return _config_update_args(
            opts, "", remaining[0], _CONFIG_ACTION_SCOPES[config_action]
        )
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
    if config_action == _ConfigAction.REMOVE:
        remove_agent, remove_scope = _remove_config_target(config_tokens[1:])
        return ConfigRemoveArgs(remove_agent, remove_scope)
    config_agent, config_scope = _config_target(config_action, config_tokens)
    if config_action == _ConfigAction.INFO:
        return ConfigInfoArgs(config_scope)
    if config_agent is None:
        raise CliError(f"An agent is required with '--config {config_action}'.")
    update_scope = _config_scope(config_action)
    if update_scope is None:
        raise CliError("Configuration updates require a global or tree scope.")
    return _config_update_args(opts, "", config_agent, update_scope)


def _normalize_config_action(action: str) -> _ConfigAction:
    alias = _CONFIG_ACTION_ALIASES.get(action)
    if alias is not None:
        return alias
    try:
        return _ConfigAction(action)
    except ValueError:
        raise CliError(f"Unknown config action: {action}") from None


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
        config_action in _CONFIG_ACTION_SCOPES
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
        config_action in _CONFIG_ACTION_SCOPES
        and len(config_tokens) == _INLINE_CONFIG_UPDATE_TOKENS
        and not remaining
        and post_argv is None
    )


def _config_target(
    config_action: _ConfigAction,
    config_tokens: list[str],
) -> tuple[str | None, ConfigScope | None]:
    values = config_tokens[1:]
    if config_action in _CONFIG_ACTION_SCOPES:
        if len(values) != 1:
            raise CliError(f"An agent is required with '--config {config_action}'.")
        return values[0], None
    if config_action == _ConfigAction.INFO:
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
    try:
        return _CONFIG_ACTION_SCOPES.get(_ConfigAction(value))
    except ValueError:
        return None
