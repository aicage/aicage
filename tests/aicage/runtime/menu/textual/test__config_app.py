import asyncio
import tempfile
from pathlib import Path
from unittest import IsolatedAsyncioTestCase, TestCase, mock

from textual.widgets import SelectionList

from aicage.cli_types import ConfigScope, ParsedArgs
from aicage.config.project_config import AgentConfig, ProjectConfig
from aicage.config.run_config_draft import _create_run_config_draft
from aicage.runtime.menu._interaction_types import ConfigSelectionResult
from aicage.runtime.menu.scope_change import ConfigScopeChange
from aicage.runtime.menu.textual import _config_app
from aicage.runtime.menu.textual._models import (
    BuiltInShareSource,
    BuiltInShareValue,
    CustomShareValue,
    DockerOptionValue,
    HostAccessConfirmValues,
    ShareEditorResult,
)
from aicage.runtime.menu.textual.services.execution_reporting import ExecutionReporter
from aicage.runtime.menu.textual.views.overview.view import Overview

from .._test_support import _build_context, _build_draft
from ._test_support import _call_work_async


class ConfigAppTests(TestCase):
    def test_initial_state_shows_matching_inherited_share_once(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir).resolve()
            share = str(path / "shared")
            draft = _create_run_config_draft(
                path,
                "codex",
                ProjectConfig(
                    path=str(path), agents={"codex": AgentConfig(shares=[share])}
                ),
                None,
                ProjectConfig(
                    path=str(path), agents={"codex": AgentConfig(shares=[share])}
                ),
            )
            app = _config_app.ConfigApp(draft, _build_context(), ExecutionReporter())

            self.assertEqual(
                [CustomShareValue(share, inherited=True)],
                app._initial_state().custom_shares,
            )

    def test_init_ignores_cli_mount_preferences(self) -> None:
        app = _build_app(git=False)

        self.assertIsNone(app._draft.agent_cfg.mounts.gitconfig)
        self.assertIsNone(app._draft.agent_cfg.mounts.gitroot)
        self.assertIsNone(app._draft.agent_cfg.mounts.gnupg)
        self.assertIsNone(app._draft.agent_cfg.mounts.ssh)

    def test_init_ignores_cli_credential_preferences(self) -> None:
        draft = _build_draft(
            AgentConfig(base="ubuntu"),
            ParsedArgs(False, "", "codex", [], False, [], ssh=False, gpg=True),
            project_path=Path.cwd(),
        )
        app = _config_app.ConfigApp(draft, _build_context(), ExecutionReporter())

        self.assertIsNone(app._draft.agent_cfg.mounts.ssh)
        self.assertIsNone(app._draft.agent_cfg.mounts.gnupg)

    def test_command_palette_is_disabled(self) -> None:
        self.assertFalse(_config_app.ConfigApp.ENABLE_COMMAND_PALETTE)

    def test_inline_padding_is_disabled(self) -> None:
        self.assertEqual(0, _config_app.ConfigApp.INLINE_PADDING)

    def test_compose_builds_overview(self) -> None:
        app = _build_app()

        widgets = list(app.compose())

        self.assertEqual(1, len(widgets))
        self.assertIsInstance(widgets[0], Overview)

    def test_init_sets_project_config_subtitle(self) -> None:
        app = _build_app()

        self.assertEqual("project configuration", app.sub_title)

    def test_init_marks_auto_git_mounts_pending_for_new_global_configuration(
        self,
    ) -> None:
        app = _build_app(scope=ConfigScope.GLOBAL, scope_config_exists=False)

        self.assertEqual(
            {"gitconfig", "gitroot"},
            app._draft.pending_git_mounts,
        )
        self.assertEqual(
            {"gnupg", "ssh"},
            app._draft.pending_credential_mounts,
        )

    def test_on_overview_host_access_changed_saves_value_and_marks_new_access_pending(
        self,
    ) -> None:
        app = _build_app(scope=ConfigScope.GLOBAL)

        app.on_overview_host_access_changed(
            Overview.HostAccessChanged(
                BuiltInShareSource.GIT_SUPPORT, "gitconfig", True
            )
        )

        self.assertTrue(app._draft.agent_cfg.mounts.gitconfig)
        self.assertEqual({"gitconfig"}, app._draft.pending_git_mounts)

    def test_on_overview_host_access_changed_marks_auto_value_pending(self) -> None:
        app = _build_app(scope=ConfigScope.GLOBAL)
        app._draft.agent_cfg.mounts.gitconfig = False

        app.on_overview_host_access_changed(
            Overview.HostAccessChanged(
                BuiltInShareSource.GIT_SUPPORT, "gitconfig", None
            )
        )

        self.assertIsNone(app._draft.agent_cfg.mounts.gitconfig)
        self.assertEqual({"gitconfig"}, app._draft.pending_git_mounts)

    def test__pending_git_shares_uses_pathless_values(self) -> None:
        app = _build_app(scope=ConfigScope.GLOBAL)
        app._draft.agent_cfg.mounts.ssh = True
        app._draft.pending_credential_mounts.add("ssh")

        shares = app._pending_mount_shares(
            BuiltInShareSource.CREDENTIALS,
            ("ssh", "gnupg"),
            app._draft.pending_credential_mounts,
            _config_app.credential_config_label,
        )

        self.assertEqual(
            [
                BuiltInShareValue(
                    BuiltInShareSource.CREDENTIALS,
                    "ssh",
                    "SSH keys : SSH socket",
                    None,
                    None,
                    True,
                )
            ],
            shares,
        )

    def test__pending_git_shares_labels_auto_values(self) -> None:
        app = _build_app(scope=ConfigScope.GLOBAL)
        app._draft.pending_credential_mounts.add("ssh")

        shares = app._pending_mount_shares(
            BuiltInShareSource.CREDENTIALS,
            ("ssh", "gnupg"),
            app._draft.pending_credential_mounts,
            _config_app.credential_config_label,
        )

        self.assertEqual(
            [
                BuiltInShareValue(
                    BuiltInShareSource.CREDENTIALS,
                    "ssh",
                    "(Auto) SSH keys : SSH socket",
                    None,
                    None,
                    True,
                )
            ],
            shares,
        )

    def test_format_title_bolds_app_name_and_dims_subtitle(self) -> None:
        app = _build_app()

        title = app.format_title("aicage", "container config")

        self.assertEqual("aicage — container config", str(title))

    @staticmethod
    def test_on_mount_populates_table() -> None:
        app = _build_app()
        overview = mock.Mock()

        with (
            mock.patch.object(app, "_overview", return_value=overview),
            mock.patch.object(app, "_apply_shell_width") as apply_shell_width_mock,
            mock.patch.object(app, "_refresh_sections") as refresh_sections_mock,
        ):
            app.on_mount()

        apply_shell_width_mock.assert_called_once_with()
        refresh_sections_mock.assert_called_once_with()
        overview.refresh_scope.assert_called_once_with("project")
        overview.focus_default.assert_called_once_with()

    def test_on_mount_uses_default_base_resolution_when_base_missing(self) -> None:
        app = _build_app(agent_cfg=AgentConfig())

        with (
            mock.patch.object(app, "_overview", return_value=mock.Mock()),
            mock.patch.object(app, "_apply_shell_width"),
            mock.patch.object(app, "_refresh_sections"),
            mock.patch(
                "aicage.runtime.menu.textual.services.base_support.resolve_default_base",
                return_value="ubuntu",
            ),
        ):
            app.on_mount()

        self.assertEqual("ubuntu", app._draft.agent_cfg.base)

    @staticmethod
    def test_action_accept_dispatches_async_accept() -> None:
        app = _build_app()

        with mock.patch.object(app, "_accept") as accept_mock:
            app.action_accept()

        accept_mock.assert_called_once_with()

    @staticmethod
    def test_action_cancel_exits_none() -> None:
        app = _build_app()

        with mock.patch.object(app, "_finish") as finish_mock:
            app.action_cancel()

        finish_mock.assert_called_once_with(None)

    @staticmethod
    def test_accept_finishes_when_host_access_confirmed() -> None:
        app = _build_app()

        with (
            mock.patch.object(
                app,
                "_confirm_undecided_built_in_shares",
                new=mock.AsyncMock(return_value=True),
            ),
            mock.patch.object(app, "_finish") as finish_mock,
        ):
            _call_work_async(app, "_accept")

        finish_mock.assert_called_once()

    @staticmethod
    def test_accept_stops_when_host_access_rejected() -> None:
        app = _build_app()

        with (
            mock.patch.object(
                app,
                "_confirm_undecided_built_in_shares",
                new=mock.AsyncMock(return_value=False),
            ),
            mock.patch.object(app, "_finish") as finish_mock,
        ):
            _call_work_async(app, "_accept")

        finish_mock.assert_not_called()

    @staticmethod
    def test_on_overview_accept_requested_dispatches_ok() -> None:
        app = _build_app()

        with mock.patch.object(app, "action_accept") as accept_mock:
            app.on_overview_accept_requested(Overview.AcceptRequested())

        accept_mock.assert_called_once_with()

    @staticmethod
    def test_on_overview_cancel_requested_dispatches_cancel() -> None:
        app = _build_app()

        with mock.patch.object(app, "action_cancel") as cancel_mock:
            app.on_overview_cancel_requested(Overview.CancelRequested())

        cancel_mock.assert_called_once_with()

    @staticmethod
    def test_on_overview_add_share_requested_dispatches_add_share() -> None:
        app = _build_app()

        with mock.patch.object(app, "_add_share") as add_share_mock:
            app.on_overview_add_share_requested(Overview.AddShareRequested())

        add_share_mock.assert_called_once_with()

    @staticmethod
    def test_on_overview_edit_section_requested_dispatches_section_edit() -> None:
        app = _build_app()

        with mock.patch.object(app, "_edit_section") as edit_mock:
            app.on_overview_edit_section_requested(
                Overview.EditSectionRequested("base")
            )

        edit_mock.assert_called_once_with("base")

    @staticmethod
    def test_on_overview_edit_custom_share_requested_opens_custom_share_editor() -> (
        None
    ):
        app = _build_app(
            agent_cfg=AgentConfig(base="ubuntu", shares=["/test-tmp/project/logs"])
        )

        with mock.patch.object(app, "_edit_custom_share") as edit_mock:
            app.on_overview_edit_custom_share_requested(
                Overview.EditCustomShareRequested("/test-tmp/project/logs")
            )

        edit_mock.assert_called_once_with("/test-tmp/project/logs")

    @staticmethod
    def test_on_overview_scope_change_requested_changes_scope() -> None:
        app = _build_app()

        with mock.patch.object(app, "_change_scope") as change_scope_mock:
            app.on_overview_scope_change_requested(
                Overview.ScopeChangeRequested(ConfigScope.GLOBAL)
            )

        change_scope_mock.assert_called_once_with(ConfigScope.GLOBAL)

    @staticmethod
    def test_change_scope_finishes_with_requested_scope_when_config_exists() -> None:
        app = _build_app()
        app._draft.scope_config_exists = {ConfigScope.GLOBAL: True}

        with (
            mock.patch.object(app, "_apply_current_host_access") as apply_mock,
            mock.patch.object(app, "_finish") as finish_mock,
        ):
            _call_work_async(app, "_change_scope", ConfigScope.GLOBAL)

        apply_mock.assert_called_once_with()
        finish_mock.assert_called_once_with(ConfigScopeChange(ConfigScope.GLOBAL))

    def test_change_scope_confirms_discarding_unsaved_changes(self) -> None:
        app = _build_app()
        app._draft.agent_cfg.docker_args = "--changed"

        with (
            mock.patch.object(app, "_apply_current_host_access"),
            mock.patch.object(
                app, "_push_view", new=mock.AsyncMock(return_value=True)
            ) as push_view_mock,
            mock.patch.object(app, "_finish") as finish_mock,
        ):
            _call_work_async(app, "_change_scope", ConfigScope.GLOBAL)

        screen = push_view_mock.call_args.args[0]
        self.assertEqual(ConfigScope.PROJECT, screen._source_scope)
        self.assertEqual(ConfigScope.GLOBAL, screen._target_scope)
        finish_mock.assert_called_once_with(ConfigScopeChange(ConfigScope.GLOBAL))

    def test_change_scope_keeps_unsaved_changes_when_discarding_cancels(self) -> None:
        app = _build_app()
        app._draft.agent_cfg.docker_args = "--changed"

        with (
            mock.patch.object(app, "_apply_current_host_access"),
            mock.patch.object(app, "_push_view", new=mock.AsyncMock(return_value=None)),
            mock.patch.object(app, "_finish") as finish_mock,
        ):
            _call_work_async(app, "_change_scope", ConfigScope.GLOBAL)

        self.assertEqual("--changed", app._draft.agent_cfg.docker_args)
        finish_mock.assert_not_called()

    def test_apply_current_host_access_preserves_pending_docker_socket(self) -> None:
        app = _build_app()
        app._draft.agent_cfg.mounts.docker = True
        app._draft.pending_docker_socket = True
        overview = mock.Mock()
        overview.current_built_in_shares.return_value = []
        overview.current_custom_shares.return_value = []
        overview.current_host_options.return_value = [
            DockerOptionValue("docker", "Docker socket", None, None, True)
        ]

        with mock.patch.object(app, "_overview", return_value=overview):
            app._apply_current_host_access()

        self.assertTrue(app._draft.pending_docker_socket)
        self.assertIsNone(overview.current_host_options.call_args.args[0])

    def test_add_share_updates_custom_shares(self) -> None:
        app = _build_app()

        with (
            mock.patch.object(
                app,
                "_push_view",
                new=mock.AsyncMock(return_value=ShareEditorResult("logs", False)),
            ),
            mock.patch.object(app, "_apply_shell_width") as apply_shell_width_mock,
            mock.patch.object(app, "_refresh_sections") as refresh_mock,
        ):
            _call_work_async(app, "_add_share")

        self.assertEqual(
            [CustomShareValue(str((Path.cwd() / "logs").resolve()))],
            app._state.custom_shares,
        )
        apply_shell_width_mock.assert_called_once_with()
        refresh_mock.assert_called_once_with()

    def test_confirm_undecided_built_in_shares_persists_enabled_mount_and_custom_shares(
        self,
    ) -> None:
        built_in_share = BuiltInShareValue(
            BuiltInShareSource.GIT_SUPPORT,
            "gitconfig",
            "Git config",
            "/test-tmp/gitconfig",
            None,
            True,
        )
        app = _build_app(built_in_shares=[built_in_share])
        overview = mock.Mock()
        overview.current_built_in_shares.return_value = [built_in_share]
        overview.current_custom_shares.return_value = [
            CustomShareValue("/test-tmp/project/logs"),
            CustomShareValue("/test-tmp/project/data"),
        ]
        overview.current_host_options.return_value = [
            DockerOptionValue("docker", "Docker socket", None, None, True)
        ]

        with (
            mock.patch.object(app, "_overview", return_value=overview),
            mock.patch.object(
                app,
                "_push_view",
                new=mock.AsyncMock(
                    return_value=HostAccessConfirmValues(
                        docker_options=[
                            DockerOptionValue(
                                "docker", "Docker socket", None, None, True
                            )
                        ],
                        git_shares=[built_in_share],
                        credential_shares=[],
                        extension_shares=[],
                    )
                ),
            ),
        ):
            accepted = asyncio.run(app._confirm_undecided_built_in_shares())

        self.assertTrue(accepted)
        self.assertTrue(app._draft.agent_cfg.mounts.gitconfig)
        self.assertTrue(app._draft.agent_cfg.mounts.docker)
        self.assertEqual(
            ["/test-tmp/project/logs", "/test-tmp/project/data"],
            app._draft.agent_cfg.shares,
        )

    def test_confirm_undecided_built_in_shares_preserves_confirmed_auto_git_mount(
        self,
    ) -> None:
        app = _build_app(scope=ConfigScope.GLOBAL)
        app._draft.pending_git_mounts.add("gitconfig")
        auto_git_mount = BuiltInShareValue(
            BuiltInShareSource.GIT_SUPPORT,
            "gitconfig",
            "(Auto) Git configuration (identity, aliases, and settings)",
            None,
            None,
            True,
        )
        overview = mock.Mock()
        overview.current_built_in_shares.return_value = []
        overview.current_custom_shares.return_value = []
        overview.current_host_options.return_value = []

        with (
            mock.patch.object(app, "_overview", return_value=overview),
            mock.patch.object(
                app,
                "_push_view",
                new=mock.AsyncMock(
                    return_value=HostAccessConfirmValues(
                        docker_options=[],
                        git_shares=[auto_git_mount],
                        credential_shares=[],
                        extension_shares=[],
                    )
                ),
            ),
        ):
            accepted = asyncio.run(app._confirm_undecided_built_in_shares())

        self.assertTrue(accepted)
        self.assertIsNone(app._draft.agent_cfg.mounts.gitconfig)

    def test_confirm_undecided_built_in_shares_persists_deselected_docker_socket_from_popup(
        self,
    ) -> None:
        app = _build_app()
        overview = mock.Mock()
        overview.current_built_in_shares.return_value = []
        overview.current_custom_shares.return_value = []
        overview.current_host_options.return_value = [
            DockerOptionValue("docker", "Docker socket", None, None, True)
        ]

        with (
            mock.patch.object(app, "_overview", return_value=overview),
            mock.patch.object(
                app,
                "_push_view",
                new=mock.AsyncMock(
                    return_value=HostAccessConfirmValues(
                        docker_options=[
                            DockerOptionValue(
                                "docker", "Docker socket", None, None, False
                            )
                        ],
                        git_shares=[],
                        credential_shares=[],
                        extension_shares=[],
                    )
                ),
            ),
        ):
            accepted = asyncio.run(app._confirm_undecided_built_in_shares())

        self.assertTrue(accepted)
        self.assertFalse(app._draft.agent_cfg.mounts.docker)

    def test_confirm_undecided_built_in_shares_returns_false_when_confirmation_cancels(
        self,
    ) -> None:
        built_in_share = BuiltInShareValue(
            BuiltInShareSource.GIT_SUPPORT,
            "gitconfig",
            "Git config",
            "/test-tmp/gitconfig",
            None,
            True,
        )
        app = _build_app(built_in_shares=[built_in_share])
        overview = mock.Mock()
        overview.current_built_in_shares.return_value = [built_in_share]
        overview.current_custom_shares.return_value = []
        overview.current_host_options.return_value = [
            DockerOptionValue("docker", "Docker socket", None, None, False)
        ]

        with (
            mock.patch.object(app, "_overview", return_value=overview),
            mock.patch.object(app, "_push_view", new=mock.AsyncMock(return_value=None)),
        ):
            accepted = asyncio.run(app._confirm_undecided_built_in_shares())

        self.assertFalse(accepted)

    def test_confirm_undecided_built_in_shares_persists_extension_share_selection(
        self,
    ) -> None:
        extension_share = BuiltInShareValue(
            BuiltInShareSource.EXTENSION,
            "gh",
            "Extension gh",
            str(Path.home().resolve() / ".config/gh"),
            None,
            True,
        )
        app = _build_app(
            agent_cfg=AgentConfig(base="ubuntu", extensions=["gh"]),
            built_in_shares=[extension_share],
        )
        overview = mock.Mock()
        overview.current_built_in_shares.return_value = [extension_share]
        overview.current_custom_shares.return_value = []
        overview.current_host_options.return_value = [
            DockerOptionValue("docker", "Docker socket", None, None, False)
        ]

        with (
            mock.patch.object(app, "_overview", return_value=overview),
            mock.patch.object(
                app,
                "_push_view",
                new=mock.AsyncMock(
                    return_value=HostAccessConfirmValues(
                        docker_options=[],
                        git_shares=[],
                        credential_shares=[],
                        extension_shares=[extension_share],
                    )
                ),
            ),
        ):
            accepted = asyncio.run(app._confirm_undecided_built_in_shares())

        self.assertTrue(accepted)
        self.assertEqual({"gh": True}, app._draft.agent_cfg.extension_mounts)

    def test_edit_custom_share_removes_share(self) -> None:
        app = _build_app(
            agent_cfg=AgentConfig(
                base="ubuntu",
                shares=["/test-tmp/project/logs", "/test-tmp/project/data"],
            )
        )

        with (
            mock.patch.object(
                app,
                "_push_view",
                new=mock.AsyncMock(
                    return_value=ShareEditorResult("/test-tmp/project/logs", True)
                ),
            ),
            mock.patch.object(app, "_apply_shell_width") as apply_shell_width_mock,
            mock.patch.object(app, "_refresh_sections") as refresh_mock,
        ):
            _call_work_async(app, "_edit_custom_share", "/test-tmp/project/logs")

        self.assertEqual(
            [CustomShareValue("/test-tmp/project/data")], app._state.custom_shares
        )
        apply_shell_width_mock.assert_called_once_with()
        refresh_mock.assert_called_once_with()

    def test_edit_custom_share_replaces_share(self) -> None:
        app = _build_app(
            agent_cfg=AgentConfig(base="ubuntu", shares=["/test-tmp/project/logs"])
        )

        with (
            mock.patch.object(
                app,
                "_push_view",
                new=mock.AsyncMock(return_value=ShareEditorResult("data", False)),
            ),
            mock.patch.object(app, "_apply_shell_width") as apply_shell_width_mock,
            mock.patch.object(app, "_refresh_sections") as refresh_mock,
        ):
            _call_work_async(app, "_edit_custom_share", "/test-tmp/project/logs")

        self.assertEqual(
            [CustomShareValue(str((Path.cwd() / "data").resolve()))],
            app._state.custom_shares,
        )
        apply_shell_width_mock.assert_called_once_with()
        refresh_mock.assert_called_once_with()

    @staticmethod
    def test_push_view_restores_focus_to_launching_section() -> None:
        app = _build_app()
        app._state.last_section_id = "base"
        overview = mock.Mock()

        with (
            mock.patch.object(app, "_overview", return_value=overview),
            mock.patch.object(app, "_focus_last_section") as focus_last_section_mock,
            mock.patch.object(
                app, "push_screen_wait", new=mock.AsyncMock(return_value=None)
            ),
        ):
            asyncio.run(app._push_view(mock.Mock()))

        overview.hide_shell.assert_called_once_with()
        overview.show_shell.assert_called_once_with()
        overview.refresh_scope.assert_called_once_with("project")
        focus_last_section_mock.assert_called_once_with()

    @staticmethod
    def test_finish_exits_with_result() -> None:
        app = _build_app()
        result = ConfigSelectionResult(
            selection=mock.Mock(),
            project_docker_args="--project",
        )

        with mock.patch.object(app, "exit") as exit_mock:
            app._finish(result)

        exit_mock.assert_called_once_with(result)

    @staticmethod
    def test_focus_last_section_focuses_default_when_no_last_section() -> None:
        app = _build_app()
        app._state.last_section_id = None
        overview = mock.Mock()

        with mock.patch.object(app, "_overview", return_value=overview):
            app._focus_last_section()

        overview.focus_default.assert_called_once_with()
        overview.focus_section.assert_not_called()

    @staticmethod
    def test_focus_last_section_focuses_last_section_when_present() -> None:
        app = _build_app()
        app._state.last_section_id = "extensions"
        overview = mock.Mock()

        with mock.patch.object(app, "_overview", return_value=overview):
            app._focus_last_section()

        overview.focus_default.assert_not_called()
        overview.focus_section.assert_called_once_with("extensions")


class ConfigAppAsyncTests(IsolatedAsyncioTestCase):
    async def test_on_mount_clears_scope_highlight(self) -> None:
        app = _build_app()

        async with app.run_test():
            selection_list = app.query_one("#scope_overview_list", SelectionList)

            self.assertIsNone(selection_list.highlighted)


def _build_app(
    agent_cfg: AgentConfig | None = None,
    built_in_shares: list[BuiltInShareValue] | None = None,
    git: bool | None = None,
    scope: ConfigScope | str = ConfigScope.PROJECT,
    scope_config_exists: bool = True,
) -> _config_app.ConfigApp:
    with mock.patch(
        "aicage.runtime.menu.textual.services.summary.built_in_share_values",
        return_value=built_in_shares or [],
    ):
        draft = _build_draft(
            agent_cfg or AgentConfig(base="ubuntu"),
            ParsedArgs(False, "", "codex", [], False, [], git=git),
            project_path=Path.cwd(),
        )
        config_scope = ConfigScope(scope)
        draft.scope = config_scope
        draft.scope_config_exists = {config_scope: scope_config_exists}
        return _config_app.ConfigApp(draft, _build_context(), ExecutionReporter())
