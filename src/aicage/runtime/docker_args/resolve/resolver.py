from itertools import chain
from pathlib import Path

from aicage.cli_types import ParsedArgs
from aicage.config.context import ConfigContext
from aicage.config.project_config import AgentConfig
from aicage.paths import container_project_path
from aicage.runtime.env_vars import _AICAGE_WORKSPACE
from aicage.runtime.mounts.safety import validate_home_mount
from aicage.runtime.run_args import BindMountSpec, EnvVar

from ..resolvers import (
    acp_wsl,
    agent_config,
    docker_socket,
    git_config,
    git_root,
    project,
    shares,
)
from ._mounts import map_mount_requests
from .resolver_types import MountRequest, ResolvedArgs, _Resolver


def resolve_docker_args(
    context: ConfigContext,
    agent: str,
    parsed: ParsedArgs,
    working_directory: Path,
) -> tuple[list[BindMountSpec], list[EnvVar]]:
    context.project_cfg.agents.setdefault(agent, AgentConfig())
    resolved = [
        _resolve_provider(provider, context, agent, parsed)
        for provider in _resolver_sequence()
    ]
    mount_requests = list(chain.from_iterable(item.mounts for item in resolved))
    mount_requests.append(MountRequest(host_path=working_directory))
    env = list(chain.from_iterable(item.env for item in resolved))
    mounts = map_mount_requests(mount_requests)
    _validate_home_mount_safety(mounts)
    workspace_path = container_project_path(working_directory)
    env.append(EnvVar(name=_AICAGE_WORKSPACE, value=workspace_path.as_posix()))
    return mounts, env


def _resolve_provider(
    provider: _Resolver,
    context: ConfigContext,
    agent: str,
    parsed: ParsedArgs,
) -> ResolvedArgs:
    return provider(context, agent, parsed)


def _resolver_sequence() -> tuple[_Resolver, ...]:
    return (
        project.resolve,
        agent_config.resolve,
        acp_wsl.resolve,
        git_config.resolve,
        git_root.resolve,
        docker_socket.resolve,
        shares.resolve,
    )


def _validate_home_mount_safety(mounts: list[BindMountSpec]) -> None:
    for mount in mounts:
        validate_home_mount(mount.host_path)
