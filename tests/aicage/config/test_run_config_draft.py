from pathlib import Path
from unittest import TestCase

from aicage.cli_types import ParsedArgs
from aicage.config.project_config import AgentConfig, ProjectConfig
from aicage.config.run_config_draft import RunConfigDraft, _create_run_config_draft
from aicage.registry.image_selection.models import ImageSelection


class RunConfigDraftTests(TestCase):
    def test_create_run_config_draft_tracks_loaded_agent_config(self) -> None:
        path = Path("/project")
        for config, expected in (
            (ProjectConfig(path=str(path)), False),
            (
                ProjectConfig(
                    path=str(path), agents={"codex": AgentConfig(image_ref="legacy")}
                ),
                False,
            ),
            (
                ProjectConfig(
                    path=str(path), agents={"codex": AgentConfig(base="ubuntu")}
                ),
                True,
            ),
            (
                ProjectConfig(
                    path=str(path), agents={"other": AgentConfig(base="ubuntu")}
                ),
                False,
            ),
        ):
            with self.subTest(config=config):
                draft = _create_run_config_draft(path, "codex", config, _build_parsed())
                self.assertEqual(expected, draft.was_loaded)

    def test_create_run_config_draft_removes_inherited_extensions(self) -> None:
        path = Path("/test-tmp/project")
        project = ProjectConfig(
            path=str(path),
            agents={
                "codex": AgentConfig(extensions=["foo", "bar"]),
                "other": AgentConfig(extensions=["foo"]),
            },
        )
        inherited = ProjectConfig(
            path=str(path), agents={"codex": AgentConfig(extensions=["foo"])}
        )

        draft = _create_run_config_draft(
            path, "codex", project, _build_parsed(), inherited
        )

        self.assertEqual(["bar"], draft.agent_cfg.extensions)
        self.assertEqual(["foo", "bar"], draft.effective_agent_cfg.extensions)
        self.assertEqual(["foo", "bar"], draft.initial_extensions)
        self.assertEqual(["foo"], inherited.agents["codex"].extensions)
        self.assertEqual(["foo"], project.agents["other"].extensions)

    def test_create_run_config_draft_removes_matching_inherited_shares(self) -> None:
        project_path = Path("/test-tmp/project")
        project_cfg = ProjectConfig(
            path=str(project_path),
            agents={
                "codex": AgentConfig(
                    shares=["/same", "/same-ro:ro", "/different:ro", "/local"]
                ),
                "other": AgentConfig(shares=["/same"]),
            },
        )
        inherited_cfg = ProjectConfig(
            path=str(project_path),
            agents={
                "codex": AgentConfig(shares=["/same", "/same-ro:ro", "/different"])
            },
        )

        draft = _create_run_config_draft(
            project_path, "codex", project_cfg, _build_parsed(), inherited_cfg
        )

        self.assertEqual(["/different:ro", "/local"], draft.agent_cfg.shares)
        self.assertEqual(["/same"], draft.project_cfg.agents["other"].shares)
        self.assertEqual(
            ["/same", "/same-ro:ro", "/different"],
            inherited_cfg.agents["codex"].shares,
        )

    def test_create_run_config_draft_reads_existing_docker_args(self) -> None:
        project_cfg = ProjectConfig(
            path="/test-tmp/project",
            agents={"codex": AgentConfig(docker_args="--existing")},
        )

        draft = _create_run_config_draft(
            Path("/test-tmp/project"),
            "codex",
            project_cfg,
            _build_parsed(),
        )

        self.assertEqual("--existing", draft.existing_project_docker_args)

    def test_apply_selection_sets_base_when_missing(self) -> None:
        draft = _build_draft(AgentConfig())

        draft.apply_selection(_selection(base="ubuntu"))

        self.assertEqual("ubuntu", draft.agent_cfg.base)

    def test_apply_selection_keeps_existing_base(self) -> None:
        draft = _build_draft(AgentConfig(base="debian"))

        draft.apply_selection(_selection(base="ubuntu"))

        self.assertEqual("debian", draft.agent_cfg.base)

    def test_agent_cfg_recreates_config_after_agent_reset(self) -> None:
        draft = _build_draft(AgentConfig(base="ubuntu"))

        draft.project_cfg.agents.pop("codex")

        self.assertIsInstance(draft.agent_cfg, AgentConfig)
        self.assertEqual({}, draft.agent_cfg.to_mapping())

    def test_effective_agent_cfg_merges_inherited_config(self) -> None:
        project_path = Path("/test-tmp/project")
        draft = _create_run_config_draft(
            project_path,
            "codex",
            ProjectConfig(
                path=str(project_path), agents={"codex": AgentConfig(shares=["local"])}
            ),
            _build_parsed(),
            ProjectConfig(
                path=str(project_path), agents={"codex": AgentConfig(base="ubuntu")}
            ),
        )

        config = draft.effective_agent_cfg

        self.assertEqual("ubuntu", config.base)
        self.assertEqual(["local"], config.shares)

    def test_persist_docker_args_updates_config(self) -> None:
        draft = _build_draft(AgentConfig(docker_args="--existing"), docker_args="--new")

        draft.persist_docker_args()
        self.assertEqual("--new", draft.agent_cfg.docker_args)

    def test_persist_docker_args_keeps_config_without_cli_args(self) -> None:
        draft = _build_draft(AgentConfig(docker_args="--existing"))

        draft.persist_docker_args()
        self.assertEqual("--existing", draft.agent_cfg.docker_args)

    def test_apply_cli_shares_replaces_and_normalizes_shares(self) -> None:
        draft = _build_draft(
            AgentConfig(shares=["/repo/existing"]),
            shares=["new:ro", "new"],
            project_path=Path("/repo"),
        )

        target = AgentConfig(shares=["/repo/existing"])
        draft.apply_cli_shares(target)

        self.assertEqual([f"{Path('/repo/new').resolve()}:ro"], target.shares)
        self.assertEqual(["/repo/existing"], draft.agent_cfg.shares)

    def test_apply_cli_extensions_replaces_extensions_and_resets_image(self) -> None:
        draft = _build_draft(
            AgentConfig(
                extensions=["existing"],
                image_ref="aicage:existing",
                extension_mounts={"existing": True},
            ),
            extensions=["one", "two"],
        )

        target = AgentConfig(
            extensions=["existing"],
            image_ref="aicage:existing",
            extension_mounts={"existing": True},
        )

        draft.apply_cli_extensions(target)

        self.assertEqual(["one", "two"], target.extensions)
        self.assertIsNone(target.image_ref)
        self.assertEqual({}, target.extension_mounts)
        self.assertEqual(["existing"], draft.agent_cfg.extensions)

    def test_apply_cli_base_replaces_base_and_resets_extension_image(self) -> None:
        draft = _build_draft(
            AgentConfig(
                base="debian",
                image_ref="aicage:existing",
                extensions=["one"],
                extension_mounts={"one": True},
            ),
        )
        parsed = draft.parsed
        parsed.base = "ubuntu"

        draft.apply_cli_base()

        self.assertEqual("ubuntu", draft.agent_cfg.base)
        self.assertIsNone(draft.agent_cfg.image_ref)
        self.assertEqual({"one": True}, draft.agent_cfg.extension_mounts)

    def test_consume_overview_prefill_clears_cli_runtime_values(self) -> None:
        draft = _build_draft(AgentConfig(), docker_args="--new", shares=["logs"])
        parsed = draft.parsed
        parsed.docker_socket = True

        draft.consume_overview_prefill()

        self.assertEqual("", parsed.docker_args)
        self.assertEqual([], parsed.shares)
        self.assertFalse(parsed.docker_socket)

    def test_image_selection_changed_detects_base_extension_change(self) -> None:
        draft = _build_draft(
            AgentConfig(
                base="ubuntu", image_ref="aicage:codex-ubuntu", extensions=["marker"]
            ),
        )

        self.assertFalse(draft.image_selection_changed())
        draft.agent_cfg.extensions = []
        self.assertTrue(draft.image_selection_changed())

    def test_reset_extension_image_clears_image_ref_and_removed_mounts(self) -> None:
        draft = _build_draft(
            AgentConfig(
                base="ubuntu",
                image_ref="aicage:custom",
                extensions=["one"],
                extension_mounts={"one": True, "two": False},
            )
        )

        draft.reset_extension_image()

        self.assertIsNone(draft.agent_cfg.image_ref)
        self.assertEqual({"one": True}, draft.agent_cfg.extension_mounts)


def _build_draft(
    agent_cfg: AgentConfig,
    docker_args: str = "",
    shares: list[str] | None = None,
    extensions: list[str] | None = None,
    project_path: Path = Path("/test-tmp/project"),
) -> RunConfigDraft:
    return _create_run_config_draft(
        project_path,
        "codex",
        ProjectConfig(path=str(project_path), agents={"codex": agent_cfg}),
        _build_parsed(
            docker_args=docker_args,
            shares=shares or [],
            extensions=extensions or [],
        ),
    )


def _build_parsed(
    docker_args: str = "",
    shares: list[str] | None = None,
    extensions: list[str] | None = None,
    base: str | None = None,
) -> ParsedArgs:
    return ParsedArgs(
        dry_run=False,
        docker_args=docker_args,
        agent="codex",
        agent_args=[],
        docker_socket=False,
        shares=shares or [],
        extensions=extensions or [],
        base=base,
        path=".",
    )


def _selection(base: str) -> ImageSelection:
    return ImageSelection(
        image_ref=f"aicage:codex-{base}",
        base=base,
        extensions=[],
        agent_image_ref=f"aicage:codex-{base}",
    )
