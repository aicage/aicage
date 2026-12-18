from pathlib import Path
from unittest import TestCase, mock

from aicage.cli_types import ParsedArgs
from aicage.config.project_config import AgentConfig, ProjectConfig
from aicage.config.run_config_draft import _create_run_config_draft
from aicage.runtime.menu.textual.services import base_support

from ..._test_support import _build_context, _build_draft


class BaseSupportTests(TestCase):
    def test_base_metadata_for_draft_returns_available_bases(self) -> None:
        draft = _build_draft(
            agent_cfg=AgentConfig(base="ubuntu"),
            parsed=ParsedArgs(False, "", "codex", [], False, [], path="."),
        )

        options = base_support.base_metadata_for_draft(draft, _build_context())

        self.assertEqual(["alpine", "ubuntu"], sorted(options))

    def test_ensure_base_default_sets_default_base(self) -> None:
        draft = _build_draft(
            agent_cfg=AgentConfig(),
            parsed=ParsedArgs(False, "", "codex", [], False, [], path="."),
        )

        base_support.ensure_base_default(draft, _build_context())
        self.assertEqual("ubuntu", draft.agent_cfg.base)

    def test_ensure_base_default_keeps_inherited_base_unset_locally(self) -> None:
        project_path = Path("/test-tmp/project")
        draft = _create_run_config_draft(
            project_path,
            "codex",
            ProjectConfig(path=str(project_path), agents={"codex": AgentConfig()}),
            ParsedArgs(False, "", "codex", [], False, [], path="."),
            ProjectConfig(
                path=str(project_path),
                agents={"codex": AgentConfig(base="alpine")},
            ),
        )

        with mock.patch(
            "aicage.runtime.menu.textual.services.base_support.resolve_default_base"
        ) as resolve_default_base:
            base_support.ensure_base_default(draft, _build_context())

        resolve_default_base.assert_not_called()
        self.assertIsNone(draft.agent_cfg.base)
        self.assertEqual("alpine", draft.effective_agent_cfg.base)
