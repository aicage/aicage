from aicage._logging import get_logger
from aicage.constants import IMAGE_REGISTRY, IMAGE_REPOSITORY
from aicage.docker.pull import PullOperation
from aicage.docker.query import cleanup_old_digest, get_local_repo_digest_for_repo
from aicage.registry._logs import pull_log_path
from aicage.registry._pull_decision import decide_pull
from aicage.registry._signature import SignatureVerificationOperation
from aicage.reporting import OperationReporter


class ImagePullOperation:
    def __init__(
        self,
        reporter: OperationReporter,
        signature_verification: SignatureVerificationOperation,
        pull_operation: PullOperation,
    ) -> None:
        self._reporter = reporter
        self._signature_verification = signature_verification
        self._pull_operation = pull_operation

    def pull(self, image_ref: str, update_approved: bool) -> None:
        logger = get_logger()
        repository = f"{IMAGE_REGISTRY}/{IMAGE_REPOSITORY}"
        if not decide_pull(image_ref, update_approved):
            logger.info("Image pull not required for %s", image_ref)
            return
        local_digest = get_local_repo_digest_for_repo(image_ref, repository)
        log_path = pull_log_path(image_ref)
        self._reporter.on_phase_started(
            "pull", f"Preparing image {image_ref}", log_path
        )
        self._reporter.on_phase_progress(
            "pull", "Resolving digest and verifying image signature", None, None
        )
        self._signature_verification.resolve_verified_digest(image_ref)
        self._pull_operation.pull(image_ref, log_path)
        cleanup_old_digest(repository, local_digest, image_ref)


def pull_image(
    image_ref: str, update_approved: bool, reporter: OperationReporter
) -> None:
    pull_operation = PullOperation(reporter)
    ImagePullOperation(
        reporter,
        SignatureVerificationOperation(pull_operation),
        pull_operation,
    ).pull(image_ref, update_approved)
