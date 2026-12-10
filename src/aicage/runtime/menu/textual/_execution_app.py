from typing import cast

from textual import work
from textual.app import ComposeResult

from aicage._execution_cleanup import (
    cancel_current_execution_cleanup,
    current_execution_cleanup,
)
from aicage.config.run_config import RunConfig
from aicage.registry.ensure_image import ensure_image
from aicage.registry.ensure_util_image import UtilImageSetupAction
from aicage.runtime.menu._containers import ExecutionContainer

from ._textual_app import TextualApp
from .services.execution_reporting import ExecutionReporter
from .views.execution_screen import ExecutionScreen


class ExecutionApp(TextualApp[BaseException | None]):
    def __init__(
        self,
        run_config: RunConfig | None,
        update_approved: bool,
        execution_container: ExecutionContainer,
        utility_image_setup: tuple[str, UtilImageSetupAction] | None = None,
    ) -> None:
        super().__init__("container setup")
        self._run_config = run_config
        self._update_approved = update_approved
        self._execution_container = execution_container
        self._reporter = cast(ExecutionReporter, execution_container.reporter())
        self._utility_image_setup = utility_image_setup

    def compose(self) -> ComposeResult:
        yield ExecutionScreen()

    def on_mount(self) -> None:
        self._run_execution()

    def action_cancel(self) -> None:
        self.query_one(ExecutionScreen).mark_cancelled()
        cancel_current_execution_cleanup()
        self.exit(KeyboardInterrupt())

    @work(thread=True, exclusive=True)
    def _run_execution(self) -> None:
        screen = self.query_one(ExecutionScreen)
        self._reporter.attach_screen(screen)
        error: BaseException | None = None
        try:
            with current_execution_cleanup():
                if self._utility_image_setup is not None:
                    image_ref, setup_action = self._utility_image_setup
                    self._execution_container.utility_image_operation().ensure(
                        image_ref,
                        setup_action=setup_action,
                    )
                else:
                    if self._run_config is None:
                        raise RuntimeError("Image setup requires a run configuration.")
                    ensure_image(
                        self._run_config,
                        update_approved=self._update_approved,
                        reporter=self._reporter,
                    )
        except BaseException as exc:
            error = exc
        self.call_from_thread(self.exit, error)
