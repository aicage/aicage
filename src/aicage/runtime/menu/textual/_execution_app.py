from typing import cast

from textual import work
from textual.app import ComposeResult

from aicage._execution_cleanup import (
    cancel_current_execution_cleanup,
    current_execution_cleanup,
)
from aicage.config.run_config import RunConfig
from aicage.registry.ensure_util_image import UtilImageSetupAction
from aicage.runtime.menu._containers import ExecutionContainer

from ._textual_app import TextualApp
from .services.execution_reporting import ExecutionReporter
from .views.execution_screen import ExecutionScreen


class _ExecutionApp(TextualApp[BaseException | None]):
    def __init__(
        self,
        execution_container: ExecutionContainer,
    ) -> None:
        super().__init__("container setup")
        self._execution_container = execution_container
        self._reporter = cast(ExecutionReporter, execution_container.reporter())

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
                self._run_operation()
        except BaseException as exc:
            error = exc
        self.call_from_thread(self.exit, error)

    def _run_operation(self) -> None:
        raise NotImplementedError


class ImageSetupApp(_ExecutionApp):
    def __init__(
        self,
        run_config: RunConfig,
        update_approved: bool,
        execution_container: ExecutionContainer,
    ) -> None:
        super().__init__(execution_container)
        self._run_config = run_config
        self._update_approved = update_approved

    def _run_operation(self) -> None:
        self._execution_container.image_setup_operation().ensure(
            self._run_config, self._update_approved
        )


class UtilityImageSetupApp(_ExecutionApp):
    def __init__(
        self,
        image_ref: str,
        setup_action: UtilImageSetupAction,
        execution_container: ExecutionContainer,
    ) -> None:
        super().__init__(execution_container)
        self._image_ref = image_ref
        self._setup_action = setup_action

    def _run_operation(self) -> None:
        self._execution_container.utility_image_operation().ensure(
            self._image_ref,
            setup_action=self._setup_action,
        )
