from dataclasses import dataclass
from pathlib import Path

from aicage.config.extensions.loader import ExtensionMetadata
from aicage.config.project_config import MOUNT_GNUPG_KEY, MOUNT_SSH_KEY, AgentConfig
from aicage.gpg import has_gpg_keys, resolve_gpg_home
from aicage.runtime._ssh_agent import _has_ssh_keys

from .git_support import git_mount_defaults


@dataclass(frozen=True)
class _MountDefaultPrefs:
    git_mounts: set[str]
    credential_mounts: set[str]
    extension_mounts: dict[str, bool]


def resolve_mount_default_prefs(
    project_path: Path,
    agent_cfg: AgentConfig,
    available_extensions: dict[str, ExtensionMetadata],
) -> _MountDefaultPrefs | None:
    git_mounts = git_mount_defaults(project_path, agent_cfg.mounts)
    credential_mounts = _credential_mount_default_keys(agent_cfg)
    extension_mounts = _extension_mount_defaults(
        agent_cfg.extensions,
        agent_cfg.extension_mounts,
        available_extensions,
    )
    if not git_mounts and not credential_mounts and not extension_mounts:
        return None
    return _MountDefaultPrefs(
        git_mounts=git_mounts,
        credential_mounts=credential_mounts,
        extension_mounts=extension_mounts,
    )


def _extension_mount_defaults(
    selected_extensions: list[str],
    extension_mounts: dict[str, bool],
    available_extensions: dict[str, ExtensionMetadata],
) -> dict[str, bool]:
    defaults: dict[str, bool] = {}
    for extension_id in selected_extensions:
        if extension_id in extension_mounts:
            continue
        extension = available_extensions.get(extension_id)
        if extension is None or not extension.shares:
            continue
        defaults[extension_id] = True
    return defaults


def _credential_mount_default_keys(agent_cfg: AgentConfig) -> set[str]:
    defaults: set[str] = set()
    if agent_cfg.mounts.ssh is None and _has_ssh_keys():
        defaults.add(MOUNT_SSH_KEY)
    if agent_cfg.mounts.gnupg is None and has_gpg_keys():
        gpg_home = resolve_gpg_home()
        if gpg_home is not None:
            defaults.add(MOUNT_GNUPG_KEY)
    return defaults
