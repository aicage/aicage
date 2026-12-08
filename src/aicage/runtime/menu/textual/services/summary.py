from aicage.config.context import ConfigContext
from aicage.config.project_config import AgentConfig
from aicage.config.run_config_draft import RunConfigDraft

from .._models import ExtrasValues, SharesValues
from ._share_support import built_in_share_values


def shares_values(draft: RunConfigDraft, context: ConfigContext) -> SharesValues:
    return SharesValues(
        shares=list(draft.effective_agent_cfg.shares),
        built_in_shares=built_in_share_values(draft, context.extensions),
    )


def extras_values(draft: RunConfigDraft) -> ExtrasValues:
    return ExtrasValues(
        docker_args=draft.agent_cfg.docker_args,
        inherited_docker_args=(
            draft.inherited_project_cfg.agents.get(
                draft.agent, AgentConfig()
            ).docker_args
        ),
    )


def extensions_summary(selected_extensions: list[str]) -> str:
    if not selected_extensions:
        return "none"
    if len(selected_extensions) == 1:
        return "1 selected"
    return f"{len(selected_extensions)} selected"


def extras_summary(values: ExtrasValues) -> str:
    return "yes" if values.docker_args or values.inherited_docker_args else "none"
