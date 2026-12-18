from aicage.config.context import ConfigContext
from aicage.config.project_config import AgentConfig

from ._fresh_selection import fresh_selection
from ._metadata import require_agent_metadata, validate_base
from .extensions.refs import agent_image_ref, resolve_image_ref
from .interaction import _SelectionInteraction
from .models import ImageSelection


def select_agent_image(
    agent: str,
    context: ConfigContext,
    selection_interaction: _SelectionInteraction,
) -> ImageSelection:
    extensions = context.extensions
    agent_cfg = context.project_cfg.agents.setdefault(agent, AgentConfig())
    agent_metadata = require_agent_metadata(agent, context)
    base = agent_cfg.base

    if not base:
        return fresh_selection(agent, context, extensions, selection_interaction)

    validate_base(agent, base, context)
    return ImageSelection(
        image_ref=resolve_image_ref(
            agent_metadata, agent, base, agent_cfg.extensions, context
        ),
        base=base,
        extensions=list(agent_cfg.extensions),
        agent_image_ref=agent_image_ref(agent_metadata, agent, base, context),
    )
