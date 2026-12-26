from dataclasses import dataclass
from pathlib import Path

from aicage._logging import get_logger
from aicage.cli_types import ConfigScope, ParsedArgs
from aicage.config._inheritance import (
    load_effective_project_config,
    merge_project_configs,
)
from aicage.config.agent.loader import load_agents
from aicage.config.agent.models import AgentMetadata
from aicage.config.base.filter import filter_bases
from aicage.config.base.loader import load_bases
from aicage.config.base.models import BaseMetadata
from aicage.config.config_store import SettingsStore
from aicage.config.context import ConfigContext
from aicage.config.extensions.loader import ExtensionMetadata, load_extensions
from aicage.config.image_refs import default_extended_image_ref
from aicage.config.project_config import AgentConfig, ProjectConfig
from aicage.config.run_config import RunConfig
from aicage.config.run_config_draft import _create_run_config_draft
from aicage.registry.errors import RegistryError
from aicage.runtime.docker_args.mount_preferences import (
    apply_no_menu_cli_mount_preferences,
    apply_no_menu_mount_defaults,
)
from aicage.runtime.docker_args.resolve.resolver import resolve_docker_args
from aicage.runtime.menu.default_base import resolve_default_base
from aicage.runtime.menu.interaction import RuntimeInteraction
from aicage.runtime.menu.scope_change import ConfigScopeChange


@dataclass(frozen=True)
class _ConfigScopeContext:
    store: SettingsStore
    directory_path: Path
    agent: str
    interaction: RuntimeInteraction
    bases: dict[str, BaseMetadata]
    agents: dict[str, AgentMetadata]
    extensions: dict[str, ExtensionMetadata]


def load_effective_scope_config(
    store: SettingsStore, directory: Path, scope: ConfigScope
) -> ProjectConfig:
    if scope == ConfigScope.GLOBAL:
        return store.load_global()
    if scope == ConfigScope.TREE:
        return merge_project_configs(
            [
                store.load_global(),
                *(
                    store.load_tree(path)
                    for path in (*reversed(directory.parents), directory)
                ),
            ],
            directory,
        )
    return load_effective_project_config(
        store, directory, store.load_project(directory)
    )


def load_run_config(
    agent: str,
    interaction: RuntimeInteraction,
    parsed: ParsedArgs,
) -> RunConfig | None:
    store = SettingsStore()
    working_directory = Path.cwd().resolve()
    project_path = Path(parsed.path).resolve()
    bases = load_bases()
    agents = load_agents(bases)
    _require_known_agent(agent, agents)
    local_project_cfg = store.load_project(project_path)
    inherited_project_cfg = load_effective_project_config(
        store, project_path, ProjectConfig(path=str(project_path))
    )
    draft = _create_run_config_draft(
        project_path, agent, local_project_cfg, parsed, inherited_project_cfg
    )
    extensions = load_extensions()
    _remove_missing_extensions(agent, draft.project_cfg, extensions)
    context = ConfigContext(
        store=store,
        project_cfg=load_effective_project_config(
            store, project_path, local_project_cfg
        ),
        agents=agents,
        bases=bases,
        extensions=extensions,
    )
    _remove_missing_extensions(agent, context.project_cfg, context.extensions)
    result = interaction.configure_run(draft, context, agent)
    if isinstance(result, ConfigScopeChange):
        _configure_scope(
            _ConfigScopeContext(
                store,
                project_path,
                agent,
                interaction,
                bases,
                agents,
                extensions,
            ),
            result.scope,
            parsed,
        )
        return None
    context.project_cfg = load_effective_project_config(
        store, project_path, draft.project_cfg
    )
    if parsed.menu == "none":
        draft.apply_cli_extensions(
            context.project_cfg.agents.setdefault(agent, AgentConfig())
        )
        draft.apply_cli_shares(
            context.project_cfg.agents.setdefault(agent, AgentConfig())
        )

        apply_no_menu_cli_mount_preferences(draft, context)
        apply_no_menu_mount_defaults(context, agent)
    mounts, env = resolve_docker_args(context, agent, parsed, working_directory)
    if parsed.menu != "none":
        _remove_redundant_base(draft.project_cfg, inherited_project_cfg, agent, context)
        store.save_project(project_path, draft.project_cfg)

    return RunConfig(
        project_path=project_path,
        working_directory=working_directory,
        agent=agent,
        context=context,
        selection=result.selection,
        project_docker_args=result.project_docker_args,
        mounts=mounts,
        env=env,
    )


def configure_inherited_config(
    scope: ConfigScope,
    agent: str,
    interaction: RuntimeInteraction,
    parsed: ParsedArgs,
) -> None:
    store = SettingsStore()
    directory_path = Path(parsed.path).resolve()
    bases = load_bases()
    agents = load_agents(bases)
    _require_known_agent(agent, agents)
    _configure_scope(
        _ConfigScopeContext(
            store,
            directory_path,
            agent,
            interaction,
            bases,
            agents,
            load_extensions(),
        ),
        scope,
        parsed=parsed,
    )


def _configure_scope(
    scope_context: _ConfigScopeContext,
    scope: ConfigScope,
    parsed: ParsedArgs,
) -> None:
    while True:
        config, inherited = _scope_config(
            scope_context.store, scope_context.directory_path, scope
        )
        draft = _create_run_config_draft(
            scope_context.directory_path,
            scope_context.agent,
            config,
            parsed,
            inherited,
        )
        draft.scope = scope
        context = ConfigContext(
            store=scope_context.store,
            project_cfg=merge_project_configs(
                [inherited, config], scope_context.directory_path
            ),
            agents=scope_context.agents,
            bases=scope_context.bases,
            extensions=scope_context.extensions,
        )
        result = scope_context.interaction.configure_run(
            draft, context, scope_context.agent
        )
        if not isinstance(result, ConfigScopeChange):
            _remove_redundant_base(
                draft.project_cfg, inherited, scope_context.agent, context
            )
            _save_scope_config(
                scope_context.store,
                scope_context.directory_path,
                scope,
                draft.project_cfg,
            )
            return
        scope = result.scope


def _remove_redundant_base(
    config: ProjectConfig, inherited: ProjectConfig, agent: str, context: ConfigContext
) -> None:
    local = config.agents.get(agent)
    if local is None or not local.base:
        return
    inherited_base = inherited.agents.get(agent, AgentConfig()).base
    if inherited_base is None:
        bases = sorted(filter_bases(context, context.agents[agent]))
        inherited_base = resolve_default_base(bases)
    if local.base == inherited_base:
        local.base = None


def _scope_config(
    store: SettingsStore,
    directory_path: Path,
    scope: ConfigScope,
) -> tuple[ProjectConfig, ProjectConfig]:
    if scope == ConfigScope.GLOBAL:
        config = store.load_global()
        return config, ProjectConfig(path=config.path)
    if scope == ConfigScope.TREE:
        config = store.load_tree(directory_path)
        inherited = merge_project_configs(
            [
                store.load_global(),
                *(store.load_tree(path) for path in reversed(directory_path.parents)),
            ],
            directory_path,
        )
        return config, inherited
    config = store.load_project(directory_path)
    inherited = load_effective_project_config(
        store,
        directory_path,
        ProjectConfig(path=str(directory_path)),
    )
    return config, inherited


def _save_scope_config(
    store: SettingsStore,
    directory_path: Path,
    scope: ConfigScope,
    config: ProjectConfig,
) -> None:
    if scope == ConfigScope.GLOBAL:
        store.save_global(config)
    elif scope == ConfigScope.TREE:
        store.save_tree(directory_path, config)
    else:
        store.save_project(directory_path, config)


def _require_known_agent(agent: str, agents: dict[str, AgentMetadata]) -> None:
    if agent in agents:
        return
    if agent == "config":
        raise RegistryError(
            _unknown_agent_message(
                "Unknown agent 'config'. Use '--config' for config commands.",
                agents,
            )
        )
    raise RegistryError(_unknown_agent_message(f"Unknown agent '{agent}'.", agents))


def _unknown_agent_message(
    message: str,
    agents: dict[str, AgentMetadata],
) -> str:
    if not agents:
        return message
    agent_list = ", ".join(sorted(agents))
    return f"{message} Available agents: {agent_list}."


def _remove_missing_extensions(
    agent: str,
    project_cfg: ProjectConfig,
    extensions: dict[str, ExtensionMetadata],
) -> None:
    agent_cfg = project_cfg.agents.get(agent)
    if not agent_cfg:
        return
    missing = [ext for ext in agent_cfg.extensions if ext not in extensions]
    if not missing:
        return
    get_logger().warning(
        "Removing unavailable extensions for agent %s: %s",
        agent,
        ", ".join(sorted(missing)),
    )
    _prune_agent_extensions(agent, agent_cfg, extensions)


def _prune_agent_extensions(
    agent: str,
    agent_cfg: AgentConfig,
    extensions: dict[str, ExtensionMetadata],
) -> None:
    remaining_extensions = [
        extension for extension in agent_cfg.extensions if extension in extensions
    ]
    agent_cfg.extensions = remaining_extensions
    agent_cfg.extension_mounts = {
        key: value
        for key, value in agent_cfg.extension_mounts.items()
        if key in remaining_extensions
    }
    if remaining_extensions and agent_cfg.base:
        agent_cfg.image_ref = default_extended_image_ref(
            agent,
            agent_cfg.base,
            remaining_extensions,
            extensions,
        )
        return
    agent_cfg.image_ref = None
