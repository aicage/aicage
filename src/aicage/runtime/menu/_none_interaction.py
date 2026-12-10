from aicage.cli_types import ConfigUpdateArgs
from aicage.config.context import ConfigContext
from aicage.config.project_config import AgentConfig
from aicage.config.run_config import RunConfig
from aicage.config.run_config_draft import RunConfigDraft
from aicage.registry.ensure_image import ImageSetupPlan
from aicage.registry.ensure_util_image import UtilImageSetupAction
from aicage.registry.image_selection.interaction import (
    BaseChoiceRequest,
    ExtensionChoiceOption,
)
from aicage.registry.image_selection.selection import select_agent_image
from aicage.runtime.credential_agent.forwarding import CredentialPlan, CredentialSetup
from aicage.runtime.docker_args.mount_preferences import (
    apply_no_menu_cli_mount_preferences,
)
from aicage.runtime.menu._containers import ExecutionContainer
from aicage.runtime.menu._interaction_types import ConfigSelectionResult


class _NoneInteraction:
    def __init__(self, execution_container: ExecutionContainer) -> None:
        self._execution_container = execution_container

    @staticmethod
    def configure_run(
        draft: RunConfigDraft,
        context: ConfigContext,
        agent: str,
    ) -> ConfigSelectionResult:
        draft.apply_cli_base()
        extension_config = (
            draft.agent_cfg
            if isinstance(draft.parsed, ConfigUpdateArgs)
            else context.project_cfg.agents.setdefault(agent, AgentConfig())
        )
        draft.apply_cli_extensions(extension_config)
        draft.apply_cli_shares(extension_config)
        if isinstance(draft.parsed, ConfigUpdateArgs):
            draft.persist_docker_args()
            context.project_cfg.agents[agent] = draft.effective_agent_cfg
        selected_extensions = list(context.project_cfg.agents[agent].extensions)
        selection = select_agent_image(
            agent,
            context,
            _NonInteractiveSelectionInteraction(selected_extensions),
        )
        draft.apply_selection(selection)
        if isinstance(draft.parsed, ConfigUpdateArgs):
            apply_no_menu_cli_mount_preferences(draft, context)
        return ConfigSelectionResult(
            selection=selection,
            project_docker_args=draft.existing_project_docker_args,
        )

    @staticmethod
    def confirm_aicage_update(
        installed_version: str,
        latest_version: str,
    ) -> bool:
        del installed_version, latest_version
        return True

    @staticmethod
    def confirm_image_update(image_ref: str) -> bool:
        del image_ref
        return True

    def image_setup_plan(self, run_config: RunConfig) -> ImageSetupPlan:
        return self._execution_container.image_setup_operation().setup_plan(run_config)

    def execute_image_setup(
        self,
        run_config: RunConfig,
        update_approved: bool,
    ) -> None:
        self._execution_container.image_setup_operation().ensure(
            run_config, update_approved
        )

    def execute_utility_image_setup(
        self, image_ref: str, setup_action: UtilImageSetupAction
    ) -> None:
        self._execution_container.utility_image_operation().ensure(
            image_ref,
            setup_action=setup_action,
        )

    def prepare_credentials(
        self, plan: CredentialPlan, *, interactive: bool
    ) -> CredentialSetup:
        return self._execution_container.credential_agent_operation().prepare(
            plan,
            interactive=interactive,
        )


class _NonInteractiveSelectionInteraction:
    def __init__(self, extensions: list[str] | None = None) -> None:
        self._extensions = extensions or []

    @staticmethod
    def choose_base(request: BaseChoiceRequest) -> str:
        return request.default_base

    def choose_extensions(
        self,
        options: list[ExtensionChoiceOption],
    ) -> list[str]:
        del options
        return list(self._extensions)
