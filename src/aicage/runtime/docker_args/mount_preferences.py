from pathlib import Path

from aicage.config.context import ConfigContext
from aicage.config.project_config import (
    MOUNT_DOCKER_KEY,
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


def apply_cli_mount_preferences(draft: RunConfigDraft) -> None:
    if draft.parsed is None:
        return
    _apply_cli_git_mount_preferences(draft)
    if draft.parsed.gpg is not None:
        draft.agent_cfg.mounts.gnupg = draft.parsed.gpg
    if draft.parsed.ssh is not None:
        draft.agent_cfg.mounts.ssh = draft.parsed.ssh
    if draft.parsed.docker_socket:
        setattr(draft.agent_cfg.mounts, MOUNT_DOCKER_KEY, True)


def _apply_cli_git_mount_preferences(draft: RunConfigDraft) -> None:
    if draft.parsed is None or draft.parsed.git is None:
        return
    if not draft.parsed.git:
        draft.agent_cfg.mounts.gitconfig = False
        draft.agent_cfg.mounts.gitroot = False
        return
    for key in git_mount_defaults(
        draft.project_path,
        draft.agent_cfg.mounts,
        override_existing=True,
    ):
        setattr(draft.agent_cfg.mounts, key, True)
