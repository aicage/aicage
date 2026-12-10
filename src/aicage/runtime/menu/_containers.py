from typing import cast

from dependency_injector import containers, providers

from aicage.registry.agent_build.ensure import AgentBuildOperation
from aicage.registry.ensure_image import ImageSetupOperation
from aicage.registry.ensure_util_image import UtilityImageOperation
from aicage.registry.image_pull import ImagePullOperation
from aicage.reporting import ConsoleOperationReporter, OperationReporter
from aicage.runtime.credential_agent.forwarding import CredentialAgentOperation

from .textual.services.execution_reporting import ExecutionReporter


class ExecutionContainer(containers.DeclarativeContainer):
    reporter: providers.Dependency[OperationReporter] = cast(
        providers.Dependency[OperationReporter],
        providers.Dependency(),
    )
    utility_image_operation = providers.Factory(
        UtilityImageOperation,
        reporter=reporter,
    )
    image_pull_operation = providers.Factory(
        ImagePullOperation,
        reporter=reporter,
    )
    agent_build_operation = providers.Factory(
        AgentBuildOperation,
        reporter=reporter,
    )
    image_setup_operation = providers.Factory(
        ImageSetupOperation,
        reporter=reporter,
        agent_build_operation=agent_build_operation,
        image_pull_operation=image_pull_operation,
    )
    credential_agent_operation = providers.Factory(
        CredentialAgentOperation,
    )


class ApplicationContainer(containers.DeclarativeContainer):
    console_reporter = providers.Factory(ConsoleOperationReporter)
    textual_reporter = providers.Factory(ExecutionReporter)
    execution_container = providers.Factory(ExecutionContainer)
