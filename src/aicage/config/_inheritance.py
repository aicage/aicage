from copy import deepcopy
from pathlib import Path

from aicage.runtime.mounts.shares import deduplicate_share_values

from .config_store import SettingsStore
from .project_config import AgentConfig, ProjectConfig, _AgentMounts


def load_effective_project_config(
    store: SettingsStore,
    project_path: Path,
    local_config: ProjectConfig,
) -> ProjectConfig:
    configs = [store.load_global()]
    configs.extend(
        store.load_tree(path)
        for path in [*reversed(project_path.parents), project_path]
    )
    return merge_project_configs([*configs, local_config], project_path)


def merge_project_configs(
    configs: list[ProjectConfig],
    project_path: Path,
) -> ProjectConfig:
    result = ProjectConfig(path=str(project_path))
    for config in configs:
        for agent, agent_config in config.agents.items():
            result.agents[agent] = _merge_agent_configs(
                result.agents.get(agent), agent_config, project_path
            )
    return result


def _merge_agent_configs(
    inherited: AgentConfig | None,
    local: AgentConfig,
    project_path: Path,
) -> AgentConfig:
    result = deepcopy(inherited) if inherited is not None else AgentConfig()
    if local.base is not None:
        result.base = local.base
        result.image_ref = None
    if local.docker_args:
        result.docker_args = " ".join(
            value for value in [result.docker_args, local.docker_args] if value
        )
    result.mounts = _merge_mounts(result.mounts, local.mounts)
    if local.image_ref is not None:
        result.image_ref = local.image_ref
    result.extensions = _merge_extension_ids(result.extensions, local.extensions)
    if local.extensions and local.image_ref is None:
        result.image_ref = None
    result.shares = deduplicate_share_values(
        [*result.shares, *local.shares], project_path
    )
    result.extension_mounts.update(local.extension_mounts)
    return result


def _merge_mounts(
    inherited: _AgentMounts,
    local: _AgentMounts,
) -> _AgentMounts:
    return _AgentMounts(
        **{
            name: (
                getattr(local, name)
                if getattr(local, name) is not None
                else getattr(inherited, name)
            )
            for name in ("gitconfig", "gitroot", "gnupg", "ssh", "docker")
        }
    )


def _merge_extension_ids(
    inherited: list[str],
    local: list[str],
) -> list[str]:
    return list(dict.fromkeys([*inherited, *local]))
