from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Container, Horizontal
from textual.widgets import Button, Header, Static

from aicage.cli_types import ConfigScope

from ._cancelable_screen import CancelableScreen


class ScopeChangeConfirmScreen(CancelableScreen[bool | None]):
    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def __init__(self, source_scope: ConfigScope, target_scope: ConfigScope) -> None:
        super().__init__()
        self._source_scope = source_scope
        self._target_scope = target_scope

    def compose(self) -> ComposeResult:
        yield Container(
            Container(
                Header(show_clock=False, classes="app_header"),
                Static("Switch Configuration", classes="screen_title"),
                Static(
                    f"Switching from {self._source_scope.label.lower()} to "
                    f"{self._target_scope.label.lower()} configuration will discard "
                    "any unsaved changes.",
                    classes="screen_hint",
                ),
                Horizontal(
                    Button("Cancel", id="cancel", variant="default"),
                    Button("OK", id="ok", variant="primary"),
                    classes="screen_actions",
                ),
                classes="confirm_shell",
            ),
            classes="screen_frame",
        )

    def on_mount(self) -> None:
        self.query_one("#ok", Button).focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        if event.button.id == "ok":
            self.dismiss(True)
        elif event.button.id == "cancel":
            self.dismiss(None)
