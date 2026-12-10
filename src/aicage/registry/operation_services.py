from aicage.docker.pull import PullOperation
from aicage.registry._image_pull import ImagePullOperation
from aicage.registry._signature import SignatureVerificationOperation
from aicage.registry.agent_build.agent_version.checker import (
    AgentVersionChecker,
)
from aicage.registry.agent_build.agent_version.checker import (
    create_agent_version_checker as _create_agent_version_checker,
)
from aicage.registry.ensure_util_image import _UtilityImageOperation
from aicage.reporting import OperationReporter


def create_signature_verification_operation(
    reporter: OperationReporter,
) -> SignatureVerificationOperation:
    return SignatureVerificationOperation(PullOperation(reporter))


def create_utility_image_operation(
    reporter: OperationReporter,
) -> _UtilityImageOperation:
    pull_operation = PullOperation(reporter)
    return _UtilityImageOperation(
        SignatureVerificationOperation(pull_operation),
        pull_operation,
    )


def create_image_pull_operation(reporter: OperationReporter) -> ImagePullOperation:
    pull_operation = PullOperation(reporter)
    return ImagePullOperation(
        reporter,
        SignatureVerificationOperation(pull_operation),
        pull_operation,
    )


def create_agent_version_checker(reporter: OperationReporter) -> AgentVersionChecker:
    return _create_agent_version_checker(create_utility_image_operation(reporter))
