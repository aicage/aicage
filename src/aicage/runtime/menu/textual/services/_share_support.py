from pathlib import Path

from aicage.config.extensions.loader import ExtensionMetadata
from aicage.config.project_config import (
    MOUNT_GITCONFIG_KEY,
    MOUNT_GITROOT_KEY,
    MOUNT_GNUPG_KEY,
    MOUNT_SSH_KEY,
    AgentConfig,
)
from aicage.config.run_config_draft import RunConfigDraft
from aicage.gpg import has_gpg_keys, resolve_gpg_home
from aicage.runtime._errors import RuntimeExecutionError
from aicage.runtime._ssh_agent import _has_ssh_keys
from aicage.runtime.docker_args.support.git_support import (
    resolve_git_config_path,
    resolve_git_root,
)
from aicage.runtime.mounts.shares import (
    ShareSpec,
    merge_share_values,
    resolve_share_specs,
)

from .._models import BuiltInShareSource, BuiltInShareValue
from .._mount_display import credential_label, extension_label, git_support_label


def normalize_shares_from_editor(
    draft: RunConfigDraft, raw_shares: list[str], existing_shares: list[str]
) -> list[str]:
    try:
        return merge_share_values(raw_shares, existing_shares, draft.project_path)[1]
    except RuntimeExecutionError:
        raise
    except Exception as exc:
        raise RuntimeExecutionError(str(exc)) from exc


def built_in_share_values(
    draft: RunConfigDraft,
    available_extensions: dict[str, ExtensionMetadata],
) -> list[BuiltInShareValue]:
    mounts_cfg = draft.effective_agent_cfg.mounts
    inherited_agent_cfg = draft.inherited_project_cfg.agents.get(
        draft.agent, AgentConfig()
    )
    project_path = draft.project_path
    built_in_shares: list[BuiltInShareValue] = []

    git_config = resolve_git_config_path()
    if git_config and git_config.exists():
        built_in_shares.append(
            BuiltInShareValue(
                source=BuiltInShareSource.GIT_SUPPORT,
                key=MOUNT_GITCONFIG_KEY,
                label=git_support_label(MOUNT_GITCONFIG_KEY),
                path=str(git_config),
                persisted=mounts_cfg.gitconfig,
                enabled=_built_in_share_enabled(mounts_cfg.gitconfig),
                inherited=inherited_agent_cfg.locks_inherited_mount(
                    MOUNT_GITCONFIG_KEY
                ),
            )
        )

    git_root = resolve_git_root(project_path)
    if git_root and git_root != project_path:
        built_in_shares.append(
            BuiltInShareValue(
                source=BuiltInShareSource.GIT_SUPPORT,
                key=MOUNT_GITROOT_KEY,
                label=git_support_label(MOUNT_GITROOT_KEY),
                path=str(git_root),
                persisted=mounts_cfg.gitroot,
                enabled=_built_in_share_enabled(mounts_cfg.gitroot),
                inherited=inherited_agent_cfg.locks_inherited_mount(MOUNT_GITROOT_KEY),
            )
        )

    if _has_ssh_keys():
        built_in_shares.append(
            BuiltInShareValue(
                source=BuiltInShareSource.CREDENTIALS,
                key=MOUNT_SSH_KEY,
                label=credential_label(MOUNT_SSH_KEY),
                path="SSH socket",
                persisted=mounts_cfg.ssh,
                enabled=_built_in_share_enabled(mounts_cfg.ssh),
                inherited=inherited_agent_cfg.locks_inherited_mount(MOUNT_SSH_KEY),
            )
        )

    if has_gpg_keys():
        gpg_home = resolve_gpg_home()
        if gpg_home:
            built_in_shares.append(
                BuiltInShareValue(
                    source=BuiltInShareSource.CREDENTIALS,
                    key=MOUNT_GNUPG_KEY,
                    label=credential_label(MOUNT_GNUPG_KEY),
                    path="GnuPG socket",
                    persisted=mounts_cfg.gnupg,
                    enabled=_built_in_share_enabled(mounts_cfg.gnupg),
                    inherited=inherited_agent_cfg.locks_inherited_mount(
                        MOUNT_GNUPG_KEY
                    ),
                )
            )

    built_in_shares.extend(
        _extension_share_values(draft, project_path, available_extensions)
    )
    return built_in_shares


def _extension_share_values(
    draft: RunConfigDraft,
    project_path: Path,
    available_extensions: dict[str, ExtensionMetadata],
) -> list[BuiltInShareValue]:
    items: list[BuiltInShareValue] = []
    agent_cfg = draft.effective_agent_cfg
    inherited_agent_cfg = draft.inherited_project_cfg.agents.get(
        draft.agent, AgentConfig()
    )
    for extension_id in agent_cfg.extensions:
        extension = available_extensions.get(extension_id)
        if extension is None or not extension.shares:
            continue
        specs = resolve_share_specs(extension.shares, project_path)
        if not specs:
            continue
        persisted = agent_cfg.extension_mounts.get(extension_id)
        row_keys = _extension_row_keys(extension_id, specs)
        for spec, row_key in zip(specs, row_keys, strict=True):
            items.append(
                BuiltInShareValue(
                    source=BuiltInShareSource.EXTENSION,
                    key=extension_id,
                    label=extension_label(extension_id),
                    path=_format_share_value(spec),
                    persisted=persisted,
                    enabled=_built_in_share_enabled(persisted),
                    row_key=row_key,
                    inherited=inherited_agent_cfg.locks_inherited_extension_mount(
                        extension_id
                    ),
                )
            )
    return items


def _extension_row_keys(extension_id: str, specs: list[ShareSpec]) -> list[str | None]:
    if len(specs) == 1:
        return [None]
    # TODO or to tbd: PyCharm here warns: Expected type 'list[str | None]', got 'list[str]' instead
    return [f"{extension_id}:{_format_share_value(spec)}" for spec in specs]


def _format_share_value(spec: ShareSpec) -> str:
    host_value = str(spec.host_path)
    return f"{host_value}:ro" if spec.read_only else host_value


def _built_in_share_enabled(persisted: bool | None) -> bool:
    if persisted is not None:
        return persisted
    return True
