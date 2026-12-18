from pathlib import Path
from unittest import TestCase, mock

from dependency_injector import providers

from aicage.cli_types import ConfigScope, ConfigUpdateArgs, ParsedArgs
from aicage.config.project_config import AgentConfig
from aicage.registry.image_selection.interaction import (
    BaseChoiceRequest,
    ExtensionChoiceOption,
)
from aicage.runtime.menu import _none_interaction

from ._test_support import _build_context, _build_draft, _build_execution_container


class NoneInteractionTests(TestCase):
    def test_init(self) -> None:
        resolved = _none_interaction._NoneInteraction(
            _build_execution_container(mock.Mock())
        )

        self.assertEqual("_NoneInteraction", resolved.__class__.__name__)


class ConfigureRunTests(TestCase):
    def test_configure_run(self) -> None:
        resolved = _none_interaction._NoneInteraction(
            _build_execution_container(mock.Mock())
        )
        draft = _build_draft(
            AgentConfig(base="ubuntu"),
            ParsedArgs(
                False,
                "--cli",
                "codex",
                [],
                False,
                ["logs"],
                menu="none",
                extensions=["extra"],
                path=".",
            ),
        )
        selection = mock.Mock()
        selection.base = "ubuntu"

        with (
            mock.patch(
                "aicage.runtime.menu._none_interaction.select_agent_image",
                return_value=selection,
            ) as select_mock,
            mock.patch.object(draft, "apply_selection") as apply_mock,
            mock.patch.object(draft, "persist_docker_args") as persist_docker_args_mock,
        ):
            context = _build_context()
            result = resolved.configure_run(draft, context, "codex")

        self.assertIs(selection, result.selection)
        selection_interaction = select_mock.call_args.args[2]
        self.assertEqual(
            ["extra"],
            selection_interaction.choose_extensions([]),
        )
        self.assertEqual(["extra"], context.project_cfg.agents["codex"].extensions)
        self.assertEqual(
            [str((Path("/test-tmp/project") / "logs").resolve())],
            context.project_cfg.agents["codex"].shares,
        )
        self.assertEqual([], draft.agent_cfg.extensions)
        apply_mock.assert_called_once_with(selection)
        persist_docker_args_mock.assert_not_called()

    def test_configure_run_skips_implicit_mounts_for_config_update(self) -> None:
        resolved = _none_interaction._NoneInteraction(
            _build_execution_container(mock.Mock())
        )
        draft = _build_draft(
            AgentConfig(base="ubuntu", extensions=["gh"]),
            ConfigUpdateArgs(
                False,
                "--cli",
                "codex",
                [],
                False,
                [],
                menu="none",
                extensions=["gcloud"],
                scope=ConfigScope.GLOBAL,
                path=".",
            ),
        )
        selection = mock.Mock()
        selection.base = "ubuntu"

        with (
            mock.patch(
                "aicage.runtime.menu._none_interaction.select_agent_image",
                return_value=selection,
            ),
            mock.patch.object(draft, "apply_selection"),
        ):
            context = _build_context()
            resolved.configure_run(draft, context, "codex")

        self.assertEqual(["gcloud"], draft.agent_cfg.extensions)
        self.assertEqual(["gcloud"], context.project_cfg.agents["codex"].extensions)
        self.assertEqual({}, draft.agent_cfg.extension_mounts)
        self.assertEqual("--cli", draft.agent_cfg.docker_args)

    def test_configure_run_does_not_apply_cli_mount_preferences_for_run(self) -> None:
        resolved = _none_interaction._NoneInteraction(
            _build_execution_container(mock.Mock())
        )
        draft = _build_draft(
            AgentConfig(base="ubuntu"),
            ParsedArgs(
                False, "", "codex", [], False, [], menu="none", git=True, path="."
            ),
        )
        selection = mock.Mock()
        selection.base = "ubuntu"

        with (
            mock.patch(
                "aicage.runtime.menu._none_interaction.select_agent_image",
                return_value=selection,
            ),
            mock.patch.object(draft, "apply_selection"),
        ):
            resolved.configure_run(draft, _build_context(), "codex")

        self.assertIsNone(draft.agent_cfg.mounts.gitconfig)

    def test_configure_run_selects_configured_extensions_without_cli_extensions(
        self,
    ) -> None:
        resolved = _none_interaction._NoneInteraction(
            _build_execution_container(mock.Mock())
        )
        draft = _build_draft(
            AgentConfig(base="ubuntu"),
            ParsedArgs(False, "", "codex", [], False, [], menu="none", path="."),
        )
        selection = mock.Mock()
        selection.base = "ubuntu"
        context = _build_context()
        context.project_cfg.agents["codex"] = AgentConfig(
            base="ubuntu", extensions=["gh"]
        )

        with (
            mock.patch(
                "aicage.runtime.menu._none_interaction.select_agent_image",
                return_value=selection,
            ) as select_mock,
            mock.patch.object(draft, "apply_selection"),
        ):
            resolved.configure_run(draft, context, "codex")

        selection_interaction = select_mock.call_args.args[2]
        self.assertEqual(["gh"], selection_interaction.choose_extensions([]))

    def test_configure_run_does_not_apply_cli_mount_preferences_for_git_off(
        self,
    ) -> None:
        resolved = _none_interaction._NoneInteraction(
            _build_execution_container(mock.Mock())
        )
        draft = _build_draft(
            AgentConfig(base="ubuntu"),
            ParsedArgs(
                False, "", "codex", [], False, [], menu="none", git=False, path="."
            ),
        )
        selection = mock.Mock()
        selection.base = "ubuntu"

        with (
            mock.patch(
                "aicage.runtime.menu._none_interaction.select_agent_image",
                return_value=selection,
            ),
            mock.patch.object(draft, "apply_selection"),
        ):
            resolved.configure_run(draft, _build_context(), "codex")

        self.assertIsNone(draft.agent_cfg.mounts.gitconfig)

    def test_configure_run_does_not_apply_cli_credential_preferences(self) -> None:
        resolved = _none_interaction._NoneInteraction(
            _build_execution_container(mock.Mock())
        )
        draft = _build_draft(
            AgentConfig(base="ubuntu"),
            ParsedArgs(
                False,
                "",
                "codex",
                [],
                False,
                [],
                menu="none",
                ssh=True,
                gpg=False,
                path=".",
            ),
        )
        selection = mock.Mock()
        selection.base = "ubuntu"

        with (
            mock.patch(
                "aicage.runtime.menu._none_interaction.select_agent_image",
                return_value=selection,
            ),
            mock.patch.object(draft, "apply_selection"),
        ):
            resolved.configure_run(draft, _build_context(), "codex")

        self.assertIsNone(draft.agent_cfg.mounts.ssh)
        self.assertIsNone(draft.agent_cfg.mounts.gnupg)


class ExecuteImageSetupTests(TestCase):
    @staticmethod
    def test_image_setup_plan() -> None:
        operation = mock.Mock()
        execution_container = _build_execution_container(mock.Mock())
        execution_container.image_setup_operation.override(providers.Object(operation))

        _none_interaction._NoneInteraction(execution_container).image_setup_plan(
            mock.Mock()
        )

        operation.setup_plan.assert_called_once()

    @staticmethod
    def test_execute_image_setup() -> None:
        reporter = mock.Mock()
        image_setup_operation = mock.Mock()
        execution_container = _build_execution_container(reporter)
        execution_container.image_setup_operation.override(
            providers.Object(image_setup_operation)
        )
        resolved = _none_interaction._NoneInteraction(execution_container)
        run_config = mock.Mock()

        resolved.execute_image_setup(run_config, update_approved=True)

        image_setup_operation.ensure.assert_called_once_with(run_config, True)


class ExecuteUtilityImageSetupTests(TestCase):
    @staticmethod
    def test_execute_utility_image_setup() -> None:
        utility_image_operation = mock.Mock()
        execution_container = _build_execution_container(mock.Mock())
        execution_container.utility_image_operation.override(
            providers.Object(utility_image_operation)
        )
        resolved = _none_interaction._NoneInteraction(execution_container)

        resolved.execute_utility_image_setup("image:tag", mock.Mock())

        utility_image_operation.ensure.assert_called_once_with(
            "image:tag",
            setup_action=mock.ANY,
        )


class CredentialAgentOperationTests(TestCase):
    @staticmethod
    def test_prepare_credentials() -> None:
        credential_agent_operation = mock.Mock()
        execution_container = _build_execution_container(mock.Mock())
        execution_container.credential_agent_operation.override(
            providers.Object(credential_agent_operation)
        )
        plan = mock.Mock()

        _none_interaction._NoneInteraction(execution_container).prepare_credentials(
            plan,
            interactive=False,
        )

        credential_agent_operation.prepare.assert_called_once_with(
            plan, interactive=False
        )


class RuntimeUpdateTests(TestCase):
    def test_confirm_aicage_update(self) -> None:
        resolved = _none_interaction._NoneInteraction(
            _build_execution_container(mock.Mock())
        )

        self.assertTrue(resolved.confirm_aicage_update("1.0.0", "1.1.0"))

    def test_confirm_image_update(self) -> None:
        resolved = _none_interaction._NoneInteraction(
            _build_execution_container(mock.Mock())
        )

        self.assertTrue(resolved.confirm_image_update("repo:tag"))


class NonInteractiveSelectionInteractionTests(TestCase):
    def test_choose_base(self) -> None:
        resolved = _none_interaction._NonInteractiveSelectionInteraction()

        choice = resolved.choose_base(
            BaseChoiceRequest(
                agent="codex",
                context=_build_context(),
                agent_metadata=mock.Mock(),
                default_base="ubuntu",
            )
        )

        self.assertEqual("ubuntu", choice)

    def test_choose_extensions(self) -> None:
        resolved = _none_interaction._NonInteractiveSelectionInteraction(["gh"])

        choice = resolved.choose_extensions(
            [ExtensionChoiceOption(name="gh", description="GitHub CLI")]
        )

        self.assertEqual(["gh"], choice)
