from unittest import TestCase, mock

from dependency_injector import providers

from aicage.docker.pull import PullOperation
from aicage.registry._signature import SignatureVerificationOperation
from aicage.registry.agent_build.agent_version.checker import AgentVersionChecker
from aicage.registry.ensure_util_image import _UtilityImageOperation
from aicage.runtime.menu._containers import ApplicationContainer, ExecutionContainer


class ExecutionContainerTests(TestCase):
    def test_operation_services_receive_the_execution_reporter(self) -> None:
        reporter = mock.Mock()
        container = ExecutionContainer(reporter=reporter)

        pull_operation = container.pull_operation()
        signature_operation = container.signature_verification_operation()
        utility_operation = container.utility_image_operation()
        agent_version_checker = container.agent_version_checker()

        self.assertIsInstance(pull_operation, PullOperation)
        self.assertIs(reporter, pull_operation._reporter)
        self.assertIsInstance(signature_operation, SignatureVerificationOperation)
        self.assertIsInstance(utility_operation, _UtilityImageOperation)
        self.assertIsInstance(agent_version_checker, AgentVersionChecker)

    def test_reporter_is_isolated_per_execution_container(self) -> None:
        first_reporter = mock.Mock()
        second_reporter = mock.Mock()

        first_container = ExecutionContainer(reporter=first_reporter)
        second_container = ExecutionContainer(reporter=second_reporter)

        self.assertIs(first_reporter, first_container.reporter())
        self.assertIs(second_reporter, second_container.reporter())


class ApplicationContainerTests(TestCase):
    def test_console_reporter_can_be_overridden_for_test_construction(self) -> None:
        application_container = ApplicationContainer()
        reporter = mock.Mock()

        with application_container.console_reporter.override(
            providers.Object(reporter)
        ):
            execution_container = application_container.execution_container(
                reporter=application_container.console_reporter()
            )

        self.assertIs(reporter, execution_container.reporter())
