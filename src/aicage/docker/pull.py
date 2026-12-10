import json
import time
from pathlib import Path

from aicage._execution_cleanup import register_cleanup
from aicage._logging import get_logger
from aicage.docker.execution import client as _docker_client
from aicage.docker.image.progress import PullProgress
from aicage.reporting import OperationReporter


class PullOperation:
    def __init__(self, reporter: OperationReporter) -> None:
        self._reporter = reporter

    def pull(self, image_ref: str, log_path: Path) -> None:
        logger = get_logger()
        progress = PullProgress()
        log_path.parent.mkdir(parents=True, exist_ok=True)
        self._reporter.on_phase_started("pull", f"Pulling image {image_ref}", log_path)
        logger.info("Pulling image %s (logs: %s)", image_ref, log_path)

        client = _docker_client.get_docker_pull_client()
        register_cleanup(client.close)
        with log_path.open("w", encoding="utf-8") as log_handle:
            for event in client.api.pull(image_ref, stream=True, decode=True):
                line = _format_pull_event(event)
                log_handle.write(f"{line}\n")
                log_handle.flush()
                progress.consume_event(event, time.monotonic())
                self._reporter.on_phase_log("pull", line)
                _report_progress(self._reporter, progress, event)

        progress.finish()
        self._reporter.on_phase_finished("pull", f"Pull finished for {image_ref}")

        logger.info("Image pull succeeded for %s", image_ref)


def run_pull(image_ref: str, log_path: Path, reporter: OperationReporter) -> None:
    PullOperation(reporter).pull(image_ref, log_path)


def _format_pull_event(event: object) -> str:
    if isinstance(event, bytes):
        return event.decode("utf-8", errors="replace").rstrip("\n")
    if isinstance(event, str):
        return event.rstrip("\n")
    if isinstance(event, dict):
        return json.dumps(event, ensure_ascii=True)
    return f"Unrecognized Docker pull event ({type(event).__name__})."


def _report_progress(
    reporter: OperationReporter, progress: PullProgress, event: object
) -> None:
    if not isinstance(event, dict):
        return
    status = event.get("status")
    if not isinstance(status, str):
        return
    reporter.on_phase_progress(
        "pull",
        progress.progress_details() or progress.progress_status(),
        progress.progress_current(),
        progress.progress_total(),
    )
