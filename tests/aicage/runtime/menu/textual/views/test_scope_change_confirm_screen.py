from unittest import TestCase, mock

from aicage.cli_types import ConfigScope
from aicage.runtime.menu.textual.views.scope_change_confirm_screen import (
    ScopeChangeConfirmScreen,
)


class ScopeChangeConfirmScreenTests(TestCase):
    def test_init_uses_source_and_target_scopes(self) -> None:
        screen = ScopeChangeConfirmScreen(ConfigScope.PROJECT, ConfigScope.GLOBAL)

        self.assertEqual(ConfigScope.PROJECT, screen._source_scope)
        self.assertEqual(ConfigScope.GLOBAL, screen._target_scope)

    def test_compose_builds_screen(self) -> None:
        screen = ScopeChangeConfirmScreen(ConfigScope.PROJECT, ConfigScope.GLOBAL)

        self.assertEqual(1, len(list(screen.compose())))

    @staticmethod
    def test_on_mount_focuses_ok_button() -> None:
        screen = ScopeChangeConfirmScreen(ConfigScope.PROJECT, ConfigScope.GLOBAL)
        ok_button = mock.Mock()

        with mock.patch.object(screen, "query_one", return_value=ok_button):
            screen.on_mount()

        ok_button.focus.assert_called_once_with()

    @staticmethod
    def test_on_button_pressed_confirms_scope_change() -> None:
        screen = ScopeChangeConfirmScreen(ConfigScope.PROJECT, ConfigScope.GLOBAL)
        event = mock.Mock()
        event.button.id = "ok"

        with mock.patch.object(screen, "dismiss") as dismiss_mock:
            screen.on_button_pressed(event)

        event.stop.assert_called_once_with()
        dismiss_mock.assert_called_once_with(True)

    @staticmethod
    def test_on_button_pressed_cancels_scope_change() -> None:
        screen = ScopeChangeConfirmScreen(ConfigScope.PROJECT, ConfigScope.GLOBAL)
        event = mock.Mock()
        event.button.id = "cancel"

        with mock.patch.object(screen, "dismiss") as dismiss_mock:
            screen.on_button_pressed(event)

        dismiss_mock.assert_called_once_with(None)
