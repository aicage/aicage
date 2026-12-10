from pathlib import Path

from aicage._logging import get_logger
from aicage.docker.run import run_builder_version_check
from aicage.registry._errors import RegistryError
from aicage.registry._logs import pull_log_path
from aicage.registry.ensure_util_image import _UtilityImageOperation

from ._command import _CommandResult, _from_process


class VersionCheckImageOperation:
    def __init__(self, utility_image_operation: _UtilityImageOperation) -> None:
        self._utility_image_operation = utility_image_operation

    def _ensure(self, image_ref: str) -> None:
        logger = get_logger()
        try:
            self._utility_image_operation.ensure(image_ref)
        except RegistryError:
            logger.warning(
                "Version check image pull failed; using local image (logs: %s).",
                pull_log_path(image_ref),
            )

    def run(self, image_ref: str, definition_dir: Path) -> _CommandResult:
        try:
            self._ensure(image_ref)
        except Exception as exc:
            get_logger().warning("Version check image preparation failed: %s", exc)
            return _CommandResult(success=False, output="", error=str(exc))
        process = run_builder_version_check(image_ref, definition_dir)
        return _from_process(process, "version check image")
