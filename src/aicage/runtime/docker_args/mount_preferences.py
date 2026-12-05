from pathlib import Path

from aicage.cli_types import ConfigUpdateArgs
from aicage.config.context import ConfigContext
from aicage.config.project_config import (
    MOUNT_GITCONFIG_KEY,
    MOUNT_GITROOT_KEY,
    MOUNT_GNUPG_KEY,
    MOUNT_SSH_KEY,
    AgentConfig,
)
from aicage.config.run_config_draft import RunConfigDraft

from .support.git_support import git_mount_defaults
from .support.mount_prompt import (
    resolve_mount_prompt_prefs,
    select_all_mounts,
)


def apply_no_menu_mount_defaults(
    context: ConfigContext,
    agent: str,
) -> None:
    agent_cfg = context.project_cfg.agents.setdefault(agent, AgentConfig())
    mount_prompt_prefs = resolve_mount_prompt_prefs(
        Path(context.project_cfg.path).resolve(),
        agent_cfg,
        context.extensions,
        select_all_mounts,
    )
    if mount_prompt_prefs is None:
        return
    for key in (
        MOUNT_GITCONFIG_KEY,
        MOUNT_GITROOT_KEY,
    ):
        if getattr(agent_cfg.mounts, key) is None:
            setattr(agent_cfg.mounts, key, key in mount_prompt_prefs.git_mounts)
    for key in (MOUNT_GNUPG_KEY, MOUNT_SSH_KEY):
        if getattr(agent_cfg.mounts, key) is None:
            setattr(
                agent_cfg.mounts,
                key,
                key in mount_prompt_prefs.credential_mounts,
            )
    agent_cfg.extension_mounts.update(mount_prompt_prefs.extension_mounts)


def apply_no_menu_cli_mount_preferences(
    draft: RunConfigDraft,
    context: ConfigContext,
) -> None:
    if draft.parsed is None:
        return
    agent_cfg = _cli_mount_agent_config(draft, context)
    locked_mounts = _locked_inherited_mounts(draft)
    _apply_cli_git_mount_preferences(draft, agent_cfg, locked_mounts)
    if draft.parsed.gpg is not None and MOUNT_GNUPG_KEY not in locked_mounts:
        agent_cfg.mounts.gnupg = draft.parsed.gpg
    if draft.parsed.ssh is not None and MOUNT_SSH_KEY not in locked_mounts:
        agent_cfg.mounts.ssh = draft.parsed.ssh
    if draft.parsed.docker_socket is None:
        return
    if isinstance(draft.parsed, ConfigUpdateArgs):
        agent_cfg.mounts.docker = True if draft.parsed.docker_socket else None
        return
    agent_cfg.mounts.docker = draft.parsed.docker_socket


def _cli_mount_agent_config(
    draft: RunConfigDraft,
    context: ConfigContext,
) -> AgentConfig:
    if isinstance(draft.parsed, ConfigUpdateArgs):
        return draft.agent_cfg
    return context.project_cfg.agents.setdefault(draft.agent, AgentConfig())


def _locked_inherited_mounts(draft: RunConfigDraft) -> set[str]:
    if not isinstance(draft.parsed, ConfigUpdateArgs):
        return set()
    local_mounts = draft.agent_cfg.mounts
    inherited_mounts = draft.inherited_project_cfg.agents.get(
        draft.agent, AgentConfig()
    ).mounts
    return {
        key
        for key in (
            MOUNT_GITCONFIG_KEY,
            MOUNT_GITROOT_KEY,
            MOUNT_GNUPG_KEY,
            MOUNT_SSH_KEY,
        )
        if (
            getattr(local_mounts, key) is None
            and getattr(inherited_mounts, key) is not None
        )
    }


def _apply_cli_git_mount_preferences(
    draft: RunConfigDraft,
    agent_cfg: AgentConfig,
    locked_mounts: set[str],
) -> None:
    if draft.parsed is None or draft.parsed.git is None:
        return
    if not draft.parsed.git:
        for key in (MOUNT_GITCONFIG_KEY, MOUNT_GITROOT_KEY):
            if key not in locked_mounts:
                setattr(agent_cfg.mounts, key, False)
        return
    for key in git_mount_defaults(
        draft.project_path,
        agent_cfg.mounts,
        override_existing=True,
    ):
        if key not in locked_mounts:
            setattr(agent_cfg.mounts, key, True)
