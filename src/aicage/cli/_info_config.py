from pathlib import Path

from aicage._logging import get_logger
from aicage.cli._config_scope import config_location
from aicage.cli_types import ConfigScope
from aicage.config.agent.loader import load_agents
from aicage.config.base.filter import filter_bases
from aicage.config.base.loader import load_bases
from aicage.config.config_store import SettingsStore
from aicage.config.context import ConfigContext
from aicage.config.extensions.loader import load_extensions
from aicage.config.runtime_config import load_effective_scope_config
from aicage.registry.image_selection.extensions.refs import resolve_image_ref
from aicage.runtime.menu.default_base import resolve_default_base


def info_config(scope: ConfigScope, path: str) -> None:
    logger = get_logger()
    store = SettingsStore()
    project_path = Path(path).resolve()
    if scope == ConfigScope.TREE:
        _info_tree_configs(store, project_path)
        _print_effective_image_refs(store, project_path, scope)
        return
    location = config_location(store, project_path, scope)
    logger.info("Printing %s config at %s", location.label.lower(), location.path)
    print(f"{location.label} config path:")
    print(location.path)
    print()
    print("Project config content:")
    _print_contents(location.path)
    _print_effective_image_refs(store, project_path, scope)


def _print_effective_image_refs(
    store: SettingsStore, directory: Path, scope: ConfigScope
) -> None:
    config = load_effective_scope_config(store, directory, scope)
    if not config.agents:
        return
    bases = load_bases()
    context = ConfigContext(store, config, load_agents(bases), bases, load_extensions())
    print("\nEffective image references:")
    for agent, agent_cfg in sorted(config.agents.items()):
        metadata = context.agents.get(agent)
        if metadata is None:
            print(f"  {agent}: (agent unavailable)")
            continue
        available = sorted(filter_bases(context, metadata))
        base = agent_cfg.base or resolve_default_base(available)
        if base not in available or any(
            ext not in context.extensions for ext in agent_cfg.extensions
        ):
            print(f"  {agent}: (base or extension unavailable)")
            continue
        print(
            f"  {agent}: {resolve_image_ref(metadata, agent, base, agent_cfg.extensions, context)}"
        )


def _info_tree_configs(store: SettingsStore, directory: Path) -> None:
    found = False
    for tree_directory in (*reversed(directory.parents), directory):
        config_path = store.tree_config_path(tree_directory)
        if not config_path.exists():
            continue
        if found:
            print()
        found = True
        get_logger().info("Printing directory tree config at %s", config_path)
        print(f"Directory tree: {tree_directory}")
        print(f"Config path: {config_path}")
        print("Config content:")
        _print_contents(config_path)
    if not found:
        print("Directory tree configs: (missing)")


def _print_contents(path: Path) -> None:
    if path.exists():
        contents = path.read_text(encoding="utf-8").rstrip()
        if contents:
            print(contents)
        else:
            print("(empty)")
    else:
        print("(missing)")
