from pathlib import Path
from unittest import IsolatedAsyncioTestCase, mock

from aicage.cli_types import ParsedArgs
from aicage.config.project_config import AgentConfig, ProjectConfig
from aicage.config.run_config_draft import _create_run_config_draft
from aicage.runtime.menu.textual._models import (
    BuiltInShareSource,
    BuiltInShareValue,
    CustomShareValue,
    DockerOptionValue,
    HostAccessConfirmValues,
)
from aicage.runtime.menu.textual.services import host_access_flow

from ..._test_support import _build_draft


class HostAccessFlowTests(IsolatedAsyncioTestCase):
    async def test_confirm_and_apply_host_access_does_not_prompt_for_inherited_extension(
        self,
    ) -> None:
        path = Path("/test-tmp/project")
        draft = _create_run_config_draft(
            path,
            "codex",
            ProjectConfig(path=str(path)),
            ParsedArgs(False, "", "codex", [], None, [], path=str(path)),
            ProjectConfig(
                path=str(path), agents={"codex": AgentConfig(extensions=["gh"])}
            ),
        )
        share = BuiltInShareValue(
            BuiltInShareSource.EXTENSION,
            "gh",
            "GitHub",
            "/gh",
            True,
            True,
            inherited=True,
        )
        confirm = mock.AsyncMock()

        accepted, _ = await host_access_flow.confirm_and_apply_host_access(
            draft, [share], [], [], confirm
        )

        self.assertTrue(accepted)
        confirm.assert_not_called()

    async def test_confirm_and_apply_host_access_prompts_for_new_extension_shares(
        self,
    ) -> None:
        draft = _build_draft(
            AgentConfig(extensions=["existing"]),
            ParsedArgs(False, "", "codex", [], False, [], path="."),
        )
        draft.agent_cfg.extensions.append("gh")
        existing = BuiltInShareValue(
            BuiltInShareSource.EXTENSION,
            "existing",
            "Existing",
            "/existing",
            True,
            True,
            inherited=True,
        )
        new = BuiltInShareValue(
            BuiltInShareSource.EXTENSION,
            "gh",
            "GitHub",
            "/gh",
            True,
            True,
            inherited=True,
        )
        confirm = mock.AsyncMock(
            return_value=HostAccessConfirmValues([], [], [], [new])
        )

        accepted, current = await host_access_flow.confirm_and_apply_host_access(
            draft, [existing, new], [], [], confirm
        )

        self.assertTrue(accepted)
        self.assertEqual([existing, new], current)
        assert confirm.await_args is not None
        self.assertEqual([new], confirm.await_args.args[0].extension_shares)
        self.assertEqual({}, draft.agent_cfg.extension_mounts)

    async def test_confirm_and_apply_host_access_keeps_new_extension_when_cancelled(
        self,
    ) -> None:
        draft = _build_draft(
            AgentConfig(), ParsedArgs(False, "", "codex", [], False, [], path=".")
        )
        draft.agent_cfg.extensions = ["gh"]
        share = BuiltInShareValue(
            BuiltInShareSource.EXTENSION,
            "gh",
            "GitHub",
            "/gh",
            True,
            True,
            inherited=True,
        )
        confirm = mock.AsyncMock(return_value=None)

        accepted, _ = await host_access_flow.confirm_and_apply_host_access(
            draft, [share], [], [], confirm
        )

        self.assertFalse(accepted)
        self.assertEqual(["gh"], draft.agent_cfg.extensions)

    async def test_confirm_and_apply_host_access_applies_without_prompt_when_already_persisted(
        self,
    ) -> None:
        draft = _build_draft(
            AgentConfig(), ParsedArgs(False, "", "codex", [], False, [], path=".")
        )
        built_in_shares = [
            BuiltInShareValue(
                BuiltInShareSource.CREDENTIALS,
                "ssh",
                "SSH",
                "/test-tmp/.ssh",
                True,
                True,
            ),
        ]
        docker_options = [
            DockerOptionValue("docker", "Docker socket", None, True, True)
        ]

        async def confirm_host_access(_values: object) -> None:
            raise AssertionError("confirmation should not be requested")

        accepted, current = await host_access_flow.confirm_and_apply_host_access(
            draft,
            built_in_shares,
            [CustomShareValue("/test-tmp/logs")],
            docker_options,
            confirm_host_access,
        )

        self.assertTrue(accepted)
        self.assertEqual(built_in_shares, current)
        self.assertEqual(["/test-tmp/logs"], draft.agent_cfg.shares)
