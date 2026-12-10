from typing import cast

from dependency_injector import containers, providers

from aicage.docker.pull import PullOperation
from aicage.registry.ensure_image import ImageSetupOperation
from aicage.registry.operation_services import (
    create_agent_version_checker,
    create_image_pull_operation,
    create_signature_verification_operation,
    create_utility_image_operation,
)
from aicage.reporting import ConsoleOperationReporter, OperationReporter

from .textual.services.execution_reporting import ExecutionReporter


class ExecutionContainer(containers.DeclarativeContainer):
    reporter: providers.Dependency[OperationReporter] = cast(
        providers.Dependency[OperationReporter],
        providers.Dependency(),
    )
    pull_operation = providers.Factory(PullOperation, reporter=reporter)
    signature_verification_operation = providers.Factory(
        create_signature_verification_operation,
        reporter=reporter,
    )
    utility_image_operation = providers.Factory(
        create_utility_image_operation,
        reporter=reporter,
    )
    image_pull_operation = providers.Factory(
        create_image_pull_operation,
        reporter=reporter,
    )
    agent_version_checker = providers.Factory(
        create_agent_version_checker,
        reporter=reporter,
    )
    image_setup_operation = providers.Factory(ImageSetupOperation, reporter=reporter)


class ApplicationContainer(containers.DeclarativeContainer):
    console_reporter = providers.Factory(ConsoleOperationReporter)
    textual_reporter = providers.Factory(ExecutionReporter)
    execution_container = providers.Factory(ExecutionContainer)
