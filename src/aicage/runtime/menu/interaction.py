from typing import Protocol

from aicage.cli_types import MenuMode
from aicage.config.context import ConfigContext
from aicage.config.run_config import RunConfig
from aicage.config.run_config_draft import RunConfigDraft
from aicage.registry.ensure_image import ImageSetupPlan
from aicage.registry.ensure_util_image import UtilImageSetupAction
from aicage.runtime.credential_agent.forwarding import CredentialPlan, CredentialSetup
from aicage.runtime.menu._containers import ApplicationContainer
from aicage.runtime.menu._interaction_types import ConfigSelectionResult
from aicage.runtime.menu._none_interaction import _NoneInteraction
from aicage.runtime.menu.scope_change import ConfigScopeChange
from aicage.runtime.menu.textual.interaction import TextualInteraction


class RuntimeInteraction(Protocol):
    def configure_run(
        self,
        draft: RunConfigDraft,
        context: ConfigContext,
        agent: str,
    ) -> ConfigSelectionResult | ConfigScopeChange: ...

    def confirm_aicage_update(
        self,
        installed_version: str,
        latest_version: str,
    ) -> bool: ...

    def confirm_image_update(self, image_ref: str) -> bool: ...

    def image_setup_plan(self, run_config: RunConfig) -> ImageSetupPlan: ...

    def execute_image_setup(
        self, run_config: RunConfig, update_approved: bool
    ) -> None: ...

    def execute_utility_image_setup(
        self, image_ref: str, setup_action: UtilImageSetupAction
    ) -> None: ...

    def prepare_credentials(
        self, plan: CredentialPlan, *, interactive: bool
    ) -> CredentialSetup: ...


def create_runtime_interaction(menu: MenuMode) -> RuntimeInteraction:
    application_container = ApplicationContainer()
    if menu == "none":
        return _NoneInteraction(
            application_container.execution_container(
                reporter=application_container.console_reporter()
            )
        )
    return TextualInteraction(application_container)
