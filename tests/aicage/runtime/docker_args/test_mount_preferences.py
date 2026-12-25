from pathlib import Path
from unittest import TestCase, mock

from aicage.cli_types import ConfigScope, ConfigUpdateArgs, ParsedArgs
from aicage.config.context import ConfigContext
from aicage.config.project_config import (
    MOUNT_GITCONFIG_KEY,
    MOUNT_GNUPG_KEY,
    AgentConfig,
    ProjectConfig,
    _AgentMounts,
)
from aicage.config.run_config_draft import RunConfigDraft, _create_run_config_draft
from aicage.runtime.docker_args.mount_preferences import (
    apply_no_menu_cli_mount_preferences,
    apply_no_menu_mount_defaults,
)

_MODULE = "aicage.runtime.docker_args.mount_preferences"


class MountPreferencesTests(TestCase):
    def test_apply_no_menu_mount_defaults_applies_detected_mounts(self) -> None:
        agent_cfg = AgentConfig(mounts=_AgentMounts())
        context = _build_context(agent_cfg)

        with mock.patch(
            f"{_MODULE}.resolve_mount_default_prefs",
            return_value=mock.Mock(
                git_mounts={MOUNT_GITCONFIG_KEY},
                credential_mounts={MOUNT_GNUPG_KEY},
                extension_mounts={"marker": True},
            ),
        ):
            apply_no_menu_mount_defaults(context, "codex")

        self.assertTrue(agent_cfg.mounts.gitconfig)
        self.assertFalse(agent_cfg.mounts.gitroot)
        self.assertTrue(agent_cfg.mounts.gnupg)
        self.assertFalse(agent_cfg.mounts.ssh)
        self.assertEqual({"marker": True}, agent_cfg.extension_mounts)

    def test_apply_no_menu_cli_mount_preferences_updates_run_mounts(self) -> None:
        draft_agent_cfg = AgentConfig()
        run_agent_cfg = AgentConfig()
        draft = _build_draft(
            draft_agent_cfg, _build_parsed(git=True, ssh=False, gpg=True)
        )
        with mock.patch(
            f"{_MODULE}.git_mount_defaults", return_value={MOUNT_GITCONFIG_KEY}
        ):
            apply_no_menu_cli_mount_preferences(draft, _build_context(run_agent_cfg))

        self.assertFalse(run_agent_cfg.mounts.ssh)
        self.assertTrue(run_agent_cfg.mounts.gnupg)
        self.assertTrue(run_agent_cfg.mounts.gitconfig)
        self.assertIsNone(run_agent_cfg.mounts.gitroot)
        self.assertIsNone(draft_agent_cfg.mounts.gitconfig)
        self.assertIsNone(draft_agent_cfg.mounts.ssh)
        self.assertIsNone(draft_agent_cfg.mounts.gnupg)

    def test_apply_no_menu_cli_mount_preferences_overrides_docker_socket(self) -> None:
        agent_cfg = AgentConfig(mounts=_AgentMounts(docker=False))

        apply_no_menu_cli_mount_preferences(
            _build_draft(AgentConfig(), _build_parsed(docker_socket=True)),
            _build_context(agent_cfg),
        )

        self.assertTrue(agent_cfg.mounts.docker)

    def test_apply_no_menu_cli_mount_preferences_disables_docker_socket(self) -> None:
        agent_cfg = AgentConfig(mounts=_AgentMounts(docker=True))

        apply_no_menu_cli_mount_preferences(
            _build_draft(AgentConfig(), _build_parsed(docker_socket=False)),
            _build_context(agent_cfg),
        )

        self.assertFalse(agent_cfg.mounts.docker)

    def test_apply_no_menu_cli_mount_preferences_unsets_config_docker_socket(
        self,
    ) -> None:
        agent_cfg = AgentConfig(mounts=_AgentMounts(docker=True))
        parsed = ConfigUpdateArgs(
            False,
            "",
            "codex",
            [],
            False,
            [],
            menu="none",
            scope=ConfigScope.TREE,
            path=".",
        )

        apply_no_menu_cli_mount_preferences(
            _build_draft(agent_cfg, parsed), _build_context(agent_cfg)
        )

        self.assertIsNone(agent_cfg.mounts.docker)

    def test_apply_no_menu_cli_mount_preferences_disables_all_git_mounts(self) -> None:
        agent_cfg = AgentConfig()
        apply_no_menu_cli_mount_preferences(
            _build_draft(AgentConfig(), _build_parsed(git=False)),
            _build_context(agent_cfg),
        )

        self.assertFalse(agent_cfg.mounts.gitconfig)
        self.assertFalse(agent_cfg.mounts.gitroot)

    def test_apply_no_menu_cli_mount_preferences_leaves_unspecified_mounts_unset(
        self,
    ) -> None:
        agent_cfg = AgentConfig()
        apply_no_menu_cli_mount_preferences(
            _build_draft(AgentConfig(), _build_parsed()), _build_context(agent_cfg)
        )

        self.assertIsNone(agent_cfg.mounts.gitconfig)
        self.assertIsNone(agent_cfg.mounts.gitroot)
        self.assertIsNone(agent_cfg.mounts.ssh)
        self.assertIsNone(agent_cfg.mounts.gnupg)

    def test_apply_no_menu_cli_mount_preferences_preserves_unspecified_mounts(
        self,
    ) -> None:
        agent_cfg = AgentConfig(
            mounts=_AgentMounts(
                gitconfig=True,
                gitroot=False,
                ssh=True,
                gnupg=False,
            )
        )

        apply_no_menu_cli_mount_preferences(
            _build_draft(AgentConfig(), _build_parsed()), _build_context(agent_cfg)
        )

        self.assertTrue(agent_cfg.mounts.gitconfig)
        self.assertFalse(agent_cfg.mounts.gitroot)
        self.assertTrue(agent_cfg.mounts.ssh)
        self.assertFalse(agent_cfg.mounts.gnupg)

    def test_apply_no_menu_cli_mount_preferences_overrides_inherited_mounts(
        self,
    ) -> None:
        project_path = Path("/test-tmp/project")
        agent_cfg = AgentConfig()
        draft = _create_run_config_draft(
            project_path,
            "codex",
            ProjectConfig(path=str(project_path), agents={"codex": agent_cfg}),
            _build_parsed(git=False, ssh=True, gpg=False),
            ProjectConfig(
                path=str(project_path),
                agents={
                    "codex": AgentConfig(
                        mounts=_AgentMounts(
                            gitconfig=True,
                            gitroot=True,
                            ssh=False,
                            gnupg=True,
                        )
                    )
                },
            ),
        )

        run_agent_cfg = AgentConfig(
            mounts=_AgentMounts(
                gitconfig=True,
                gitroot=True,
                ssh=False,
                gnupg=True,
            )
        )
        apply_no_menu_cli_mount_preferences(draft, _build_context(run_agent_cfg))

        self.assertFalse(run_agent_cfg.mounts.gitconfig)
        self.assertFalse(run_agent_cfg.mounts.gitroot)
        self.assertTrue(run_agent_cfg.mounts.ssh)
        self.assertFalse(run_agent_cfg.mounts.gnupg)
        self.assertIsNone(agent_cfg.mounts.gitconfig)
        self.assertIsNone(agent_cfg.mounts.ssh)

    def test_apply_no_menu_cli_mount_preferences_respects_inherited_config_locks(
        self,
    ) -> None:
        project_path = Path("/test-tmp/project")
        draft = _create_run_config_draft(
            project_path,
            "codex",
            ProjectConfig(path=str(project_path), agents={}),
            ConfigUpdateArgs(
                False,
                "",
                "codex",
                [],
                False,
                [],
                menu="none",
                git=False,
                ssh=True,
                gpg=False,
                scope=ConfigScope.TREE,
                path=".",
            ),
            ProjectConfig(
                path=str(project_path),
                agents={
                    "codex": AgentConfig(
                        mounts=_AgentMounts(
                            gitconfig=True,
                            gitroot=False,
                            ssh=False,
                            gnupg=True,
                        )
                    )
                },
            ),
        )

        apply_no_menu_cli_mount_preferences(draft, _build_context(AgentConfig()))

        self.assertIsNone(draft.agent_cfg.mounts.gitconfig)
        self.assertIsNone(draft.agent_cfg.mounts.gitroot)
        self.assertIsNone(draft.agent_cfg.mounts.ssh)
        self.assertIsNone(draft.agent_cfg.mounts.gnupg)


def _build_context(agent_cfg: AgentConfig) -> ConfigContext:
    project_cfg = ProjectConfig(path="/test-tmp/project", agents={"codex": agent_cfg})
    return ConfigContext(
        store=mock.Mock(),
        project_cfg=project_cfg,
        agents={},
        bases={},
        extensions={},
    )


def _build_draft(agent_cfg: AgentConfig, parsed: ParsedArgs) -> RunConfigDraft:
    project_path = Path("/test-tmp/project")
    return _create_run_config_draft(
        project_path,
        "codex",
        ProjectConfig(path=str(project_path), agents={"codex": agent_cfg}),
        parsed,
    )


def _build_parsed(
    docker_socket: bool | None = None,
    git: bool | None = None,
    ssh: bool | None = None,
    gpg: bool | None = None,
) -> ParsedArgs:
    return ParsedArgs(
        False, "", "codex", [], docker_socket, [], git=git, ssh=ssh, gpg=gpg, path="."
    )
