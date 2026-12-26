import tempfile
from pathlib import Path, PurePosixPath
from types import SimpleNamespace
from unittest import TestCase, mock

from aicage.cli_types import ConfigScope, ConfigUpdateArgs, ParsedArgs
from aicage.config.agent.models import AgentMetadata
from aicage.config.base.models import BaseMetadata
from aicage.config.config_store import SettingsStore
from aicage.config.context import ConfigContext
from aicage.config.extensions.loader import ExtensionMetadata
from aicage.config.image_refs import default_extended_image_ref
from aicage.config.project_config import AgentConfig, ProjectConfig, _AgentMounts
from aicage.config.run_config_draft import RunConfigDraft
from aicage.config.runtime_config import (
    RunConfig,
    _remove_redundant_base,
    _save_scope_config,
    _scope_config,
    configure_inherited_config,
    load_effective_scope_config,
    load_run_config,
)
from aicage.registry.errors import RegistryError
from aicage.registry.image_selection.models import ImageSelection
from aicage.runtime.menu.interaction import create_runtime_interaction
from aicage.runtime.menu.scope_change import ConfigScopeChange
from aicage.runtime.run_args import BindMountSpec, EnvVar


class RuntimeConfigTests(TestCase):
    def test_remove_redundant_base(self) -> None:
        context = mock.Mock(spec=ConfigContext)
        context.agents = {"codex": mock.Mock()}
        for local, inherited, expected in (
            ("ubuntu", None, None),
            ("ubuntu", "ubuntu", None),
            ("ubuntu", "debian", "ubuntu"),
            ("debian", None, "debian"),
        ):
            with self.subTest(local=local, inherited=inherited):
                config = ProjectConfig(
                    path="/", agents={"codex": AgentConfig(base=local)}
                )
                parent = ProjectConfig(
                    path="/", agents={"codex": AgentConfig(base=inherited)}
                )
                with (
                    mock.patch(
                        "aicage.config.runtime_config.filter_bases",
                        return_value={"ubuntu", "debian"},
                    ),
                    mock.patch(
                        "aicage.config.runtime_config.resolve_default_base",
                        return_value="ubuntu",
                    ),
                ):
                    _remove_redundant_base(config, parent, "codex", context)
                self.assertEqual(expected, config.agents["codex"].base)

    def test_configure_inherited_config_uses_selected_path(self) -> None:
        path = Path("/test-tmp/selected").resolve()
        parsed = ParsedArgs(False, "", "codex", [], False, [], path=str(path))
        interaction = mock.Mock()
        with (
            mock.patch("aicage.config.runtime_config.SettingsStore"),
            mock.patch(
                "aicage.config.runtime_config.load_bases",
                return_value=self._get_bases(),
            ),
            mock.patch(
                "aicage.config.runtime_config.load_agents",
                return_value=self._get_agents(),
            ),
            mock.patch("aicage.config.runtime_config.load_extensions", return_value={}),
            mock.patch("aicage.config.runtime_config._configure_scope") as configure,
        ):
            configure_inherited_config(ConfigScope.TREE, "codex", interaction, parsed)
        self.assertEqual(path, configure.call_args.args[0].directory_path)

    def test_load_effective_scope_config_includes_scope_inheritance(self) -> None:
        directory = Path("/work/project")
        store = mock.Mock(spec=SettingsStore)
        store.load_global.return_value = ProjectConfig(
            path="/", agents={"codex": AgentConfig(base="global")}
        )
        store.load_tree.side_effect = lambda path: ProjectConfig(
            path=str(path),
            agents={"codex": AgentConfig(base="tree")} if path == directory else {},
        )
        store.load_project.return_value = ProjectConfig(
            path=str(directory), agents={"codex": AgentConfig(base="project")}
        )
        self.assertEqual(
            "global",
            load_effective_scope_config(store, directory, ConfigScope.GLOBAL)
            .agents["codex"]
            .base,
        )
        self.assertEqual(
            "tree",
            load_effective_scope_config(store, directory, ConfigScope.TREE)
            .agents["codex"]
            .base,
        )
        self.assertEqual(
            "project",
            load_effective_scope_config(store, directory, ConfigScope.PROJECT)
            .agents["codex"]
            .base,
        )

    def test_save_scope_config_saves_to_selected_scope(self) -> None:
        directory = Path("/workspace/project")
        config = ProjectConfig(path=str(directory))
        for scope, method, args in (
            (ConfigScope.GLOBAL, "save_global", (config,)),
            (ConfigScope.TREE, "save_tree", (directory, config)),
            (ConfigScope.PROJECT, "save_project", (directory, config)),
        ):
            with self.subTest(scope=scope):
                store = mock.Mock(spec=SettingsStore)
                _save_scope_config(store, directory, scope, config)
                self.assertEqual(
                    [mock.call(*args)], getattr(store, method).call_args_list
                )
                self.assertEqual([getattr(mock.call, method)(*args)], store.mock_calls)

    def test_scope_config_inherits_parent_scopes(self) -> None:
        directory = Path("/workspace/project")
        store = mock.Mock()
        store.load_global.return_value = ProjectConfig(
            path="/", agents={"codex": AgentConfig(docker_args="--global")}
        )
        tree_configs = {
            path: ProjectConfig(path=str(path))
            for path in [*directory.parents, directory]
        }
        tree_configs[directory.parent].agents["codex"] = AgentConfig(
            docker_args="--parent"
        )
        tree_configs[directory].agents["codex"] = AgentConfig(docker_args="--tree")
        store.load_tree.side_effect = tree_configs.__getitem__
        project = ProjectConfig(
            path=str(directory), agents={"codex": AgentConfig(docker_args="--project")}
        )
        store.load_project.return_value = project

        config, inherited = _scope_config(store, directory, ConfigScope.TREE)
        self.assertIs(config, tree_configs[directory])
        self.assertEqual("--global --parent", inherited.agents["codex"].docker_args)

        config, inherited = _scope_config(store, directory, ConfigScope.PROJECT)
        self.assertIs(config, project)
        self.assertEqual(
            "--global --parent --tree", inherited.agents["codex"].docker_args
        )

    def test_load_run_config_resolves_file_backed_inherited_config(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root_path = Path(tmp_dir).resolve()
            project_path = root_path / "workspace" / "project"
            project_path.mkdir(parents=True)
            with (
                mock.patch(
                    "aicage.config.config_store.PROJECTS_DIR",
                    root_path / "projects",
                ),
                mock.patch(
                    "aicage.config.config_store.GLOBAL_CONFIG_PATH",
                    root_path / "config/global.yml",
                ),
                mock.patch(
                    "aicage.config.config_store.TREES_DIR",
                    root_path / "config/trees",
                ),
            ):
                store = SettingsStore()
                store.save_global(
                    ProjectConfig(
                        path="/",
                        agents={
                            "codex": AgentConfig(
                                base="ubuntu",
                                docker_args="--global",
                                mounts=_AgentMounts(gitconfig=True),
                            )
                        },
                    )
                )
                store.save_tree(
                    project_path.parent,
                    ProjectConfig(
                        path=str(project_path.parent),
                        agents={
                            "codex": AgentConfig(
                                docker_args="--tree",
                                shares=["tree-share"],
                            )
                        },
                    ),
                )
                store.save_project(
                    project_path,
                    ProjectConfig(
                        path=str(project_path),
                        agents={
                            "codex": AgentConfig(
                                docker_args="--project",
                                mounts=_AgentMounts(gitconfig=False, ssh=False),
                                shares=["project-share"],
                            )
                        },
                    ),
                )

                def store_factory(*_args: object, **_kwargs: object) -> SettingsStore:
                    return SettingsStore()

                def configure_run(
                    draft: RunConfigDraft,
                    context: ConfigContext,
                    _agent: str,
                ) -> object:
                    self.assertEqual("ubuntu", draft.effective_agent_cfg.base)
                    self.assertEqual(
                        "--global --tree --project",
                        draft.effective_agent_cfg.docker_args,
                    )
                    self.assertFalse(draft.effective_agent_cfg.mounts.gitconfig)
                    self.assertFalse(draft.effective_agent_cfg.mounts.ssh)
                    self.assertEqual(
                        ["tree-share", "project-share"],
                        draft.effective_agent_cfg.shares,
                    )
                    effective_config = context.project_cfg
                    self.assertEqual(
                        "--global --tree --project",
                        effective_config.agents["codex"].docker_args,
                    )
                    return SimpleNamespace(
                        selection=ImageSelection(
                            image_ref="ref",
                            base="ubuntu",
                            extensions=[],
                            agent_image_ref="ref",
                        ),
                        project_docker_args=draft.effective_agent_cfg.docker_args,
                    )

                interaction = mock.Mock()
                interaction.configure_run.side_effect = configure_run
                with (
                    mock.patch(
                        "aicage.config.runtime_config.SettingsStore",
                        new=store_factory,
                    ),
                    mock.patch(
                        "aicage.config.runtime_config.Path.cwd",
                        return_value=project_path,
                    ),
                    mock.patch(
                        "aicage.config.runtime_config.resolve_docker_args",
                        return_value=([], []),
                    ),
                    mock.patch(
                        "aicage.config.runtime_config.load_extensions", return_value={}
                    ),
                    mock.patch(
                        "aicage.config.runtime_config.load_bases",
                        return_value=self._get_bases(),
                    ),
                    mock.patch(
                        "aicage.config.runtime_config.load_agents",
                        return_value=self._get_agents(),
                    ),
                ):
                    run_config = load_run_config(
                        "codex",
                        interaction,
                        ParsedArgs(
                            False, "", "codex", [], None, [], path=str(project_path)
                        ),
                    )

                saved_config = store.load_project(project_path)
                self.assertFalse(saved_config.agents["codex"].mounts.gitconfig)
                self.assertFalse(saved_config.agents["codex"].mounts.ssh)

        assert run_config is not None
        self.assertEqual("--global --tree --project", run_config.project_docker_args)

    def test_configure_inherited_config_saves_global_without_running_image_setup(
        self,
    ) -> None:
        store = mock.Mock()
        config = ProjectConfig(path="/", agents={})
        store.load_global.return_value = config
        store.load_project.return_value = ProjectConfig(path="/project", agents={})
        store.load_tree.return_value = ProjectConfig(path="/project", agents={})
        interaction = mock.Mock()
        with (
            mock.patch(
                "aicage.config.runtime_config.SettingsStore", return_value=store
            ),
            mock.patch(
                "aicage.config.runtime_config.load_bases",
                return_value=self._get_bases(),
            ),
            mock.patch(
                "aicage.config.runtime_config.load_agents",
                return_value=self._get_agents(),
            ),
            mock.patch("aicage.config.runtime_config.load_extensions", return_value={}),
        ):
            configure_inherited_config(
                ConfigScope.GLOBAL,
                "codex",
                interaction,
                ParsedArgs(False, "", "codex", [], False, [], path="."),
            )

        interaction.configure_run.assert_called_once()
        store.save_global.assert_called_once_with(config)

    def test_configure_inherited_config_does_not_prefill_cli_docker_args(self) -> None:
        store = mock.Mock()
        config = ProjectConfig(path="/", agents={})
        store.load_global.return_value = config
        store.load_project.return_value = ProjectConfig(path="/project", agents={})
        store.load_tree.return_value = ProjectConfig(path="/project", agents={})
        parsed = ConfigUpdateArgs(
            dry_run=False,
            docker_args="-e GLOBAL_VAR=0",
            agent="codex",
            agent_args=[],
            docker_socket=True,
            shares=[],
            menu="none",
            scope=ConfigScope.GLOBAL,
            path=".",
        )

        def configure_run(
            draft: RunConfigDraft, _context: object, _agent: str
        ) -> object:
            self.assertEqual("", draft.agent_cfg.docker_args)
            self.assertIsNone(draft.agent_cfg.mounts.docker)
            return self._selection_result()

        interaction = mock.Mock()
        interaction.configure_run.side_effect = configure_run
        with (
            mock.patch(
                "aicage.config.runtime_config.SettingsStore", return_value=store
            ),
            mock.patch(
                "aicage.config.runtime_config.load_bases",
                return_value=self._get_bases(),
            ),
            mock.patch(
                "aicage.config.runtime_config.load_agents",
                return_value=self._get_agents(),
            ),
            mock.patch("aicage.config.runtime_config.load_extensions", return_value={}),
        ):
            configure_inherited_config(ConfigScope.GLOBAL, "codex", interaction, parsed)

        store.save_global.assert_called_once_with(config)

    def test_load_run_config_switches_to_stored_global_configuration(self) -> None:
        project_path = Path("/project")
        project_config = ProjectConfig(
            path=str(project_path),
            agents={"codex": AgentConfig(docker_args="--project")},
        )
        global_config = ProjectConfig(
            path="/", agents={"codex": AgentConfig(docker_args="--global")}
        )
        store = mock.Mock()
        store.load_project.return_value = project_config
        store.load_global.return_value = global_config
        store.load_tree.return_value = ProjectConfig(path=str(project_path))
        interaction = mock.Mock()

        parsed = ParsedArgs(
            False, "", "codex", [], None, [], path=str(project_path), base="alpine"
        )

        def configure_run(
            draft: RunConfigDraft, _context: object, _agent: str
        ) -> object:
            self.assertIs(draft.parsed, parsed)
            if draft.scope == ConfigScope.PROJECT:
                draft.pending_git_mounts.add("gitconfig")
                return ConfigScopeChange(ConfigScope.GLOBAL)
            self.assertEqual(set(), draft.pending_git_mounts)
            return self._selection_result()

        interaction.configure_run.side_effect = configure_run

        with (
            mock.patch(
                "aicage.config.runtime_config.SettingsStore", return_value=store
            ),
            mock.patch(
                "aicage.config.runtime_config.Path.cwd", return_value=project_path
            ),
            mock.patch(
                "aicage.config.runtime_config.load_bases",
                return_value=self._get_bases(),
            ),
            mock.patch(
                "aicage.config.runtime_config.load_agents",
                return_value=self._get_agents(),
            ),
            mock.patch("aicage.config.runtime_config.load_extensions", return_value={}),
        ):
            run_config = load_run_config("codex", interaction, parsed)

        self.assertIsNone(run_config)
        self.assertEqual(2, interaction.configure_run.call_count)
        global_draft = interaction.configure_run.call_args_list[1].args[0]
        self.assertEqual("global", global_draft.scope)
        self.assertEqual("--global", global_draft.agent_cfg.docker_args)
        store.save_global.assert_called_once_with(global_config)

    def test_load_run_config_reads_docker_args_and_mount_prefs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            projects_dir = Path(tmp_dir)
            project_path = projects_dir / "project"
            project_path.mkdir()

            store = SettingsStore()

            project_cfg = store.load_project(project_path)
            project_cfg.agents["codex"] = AgentConfig(
                base="ubuntu",
                docker_args="--project",
                mounts=_AgentMounts(gitconfig=True),
            )
            store.save_project(project_path, project_cfg)

            def store_factory(*_args: object, **_kwargs: object) -> SettingsStore:
                return SettingsStore()

            mounts = [
                BindMountSpec(
                    host_path=Path("/test-tmp/host"),
                    container_path=PurePosixPath("/test-tmp/container"),
                )
            ]
            env: list[EnvVar] = []
            with (
                mock.patch(
                    "aicage.config.runtime_config.SettingsStore", new=store_factory
                ),
                mock.patch(
                    "aicage.config.runtime_config.Path.cwd", return_value=project_path
                ),
                mock.patch(
                    "aicage.config.runtime_config.resolve_docker_args",
                    return_value=(mounts, env),
                ),
                mock.patch(
                    "aicage.config.runtime_config.load_extensions", return_value={}
                ),
                mock.patch(
                    "aicage.config.runtime_config.load_bases",
                    return_value=self._get_bases(),
                ),
                mock.patch(
                    "aicage.config.runtime_config.load_agents",
                    return_value=self._get_agents(),
                ),
            ):
                run_config = load_run_config(
                    "codex",
                    self._interaction(),
                    ParsedArgs(
                        False, "", "codex", [], None, [], path=str(project_path)
                    ),
                )

        self.assertIsInstance(run_config, RunConfig)
        assert run_config is not None
        self.assertEqual("--project", run_config.project_docker_args)
        self.assertEqual(mounts, run_config.mounts)
        self.assertEqual(env, run_config.env)

    def test_load_run_config_does_not_persist_config_for_none_menu(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            project_path = Path(tmp_dir).resolve() / "project"
            project_path.mkdir()
            projects_dir = Path(tmp_dir).resolve() / "configs"
            projects_dir_patch = mock.patch(
                "aicage.config.config_store.PROJECTS_DIR", projects_dir
            )
            projects_dir_patch.start()
            self.addCleanup(projects_dir_patch.stop)

            store = SettingsStore()
            project_cfg = store.load_project(project_path)
            project_cfg.agents["codex"] = AgentConfig(
                base="ubuntu",
                docker_args="--existing",
                extensions=["stored"],
            )
            store.save_project(project_path, project_cfg)

            def store_factory(*_args: object, **_kwargs: object) -> SettingsStore:
                return SettingsStore()

            parsed = ParsedArgs(
                dry_run=False,
                docker_args="--new",
                agent="codex",
                agent_args=[],
                docker_socket=False,
                shares=[],
                menu="none",
                git=False,
                extensions=["cli"],
                path=str(project_path),
            )
            with (
                mock.patch(
                    "aicage.config.runtime_config.SettingsStore", new=store_factory
                ),
                mock.patch(
                    "aicage.config.runtime_config.Path.cwd", return_value=project_path
                ),
                mock.patch(
                    "aicage.config.runtime_config.resolve_docker_args",
                    return_value=([], []),
                ),
                mock.patch(
                    "aicage.config.runtime_config.load_extensions", return_value={}
                ),
                mock.patch(
                    "aicage.config.runtime_config.load_bases",
                    return_value=self._get_bases(),
                ),
                mock.patch(
                    "aicage.config.runtime_config.load_agents",
                    return_value=self._get_agents(),
                ),
                mock.patch(
                    "aicage.runtime.menu._none_interaction.select_agent_image",
                    return_value=ImageSelection(
                        image_ref="ref",
                        base="ubuntu",
                        extensions=[],
                        agent_image_ref="ref",
                    ),
                ),
            ):
                run_config = load_run_config(
                    "codex",
                    create_runtime_interaction("none"),
                    parsed,
                )

                updated_cfg = store.load_project(project_path)

        assert run_config is not None
        self.assertEqual("--existing", run_config.project_docker_args)
        self.assertFalse(
            run_config.context.project_cfg.agents["codex"].mounts.gitconfig
        )
        self.assertFalse(run_config.context.project_cfg.agents["codex"].mounts.gitroot)
        self.assertEqual(
            ["cli"], run_config.context.project_cfg.agents["codex"].extensions
        )
        self.assertIsNone(updated_cfg.agents["codex"].mounts.gitconfig)
        self.assertIsNone(updated_cfg.agents["codex"].mounts.gitroot)
        self.assertEqual("--existing", updated_cfg.agents["codex"].docker_args)
        self.assertEqual(["stored"], updated_cfg.agents["codex"].extensions)

    def test_load_run_config_defaults_base_when_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            project_path = Path(tmp_dir).resolve() / "project"
            project_path.mkdir()

            store = SettingsStore()
            project_cfg = store.load_project(project_path)
            project_cfg.agents["codex"] = AgentConfig()
            store.save_project(project_path, project_cfg)

            def store_factory(*_args: object, **_kwargs: object) -> SettingsStore:
                return SettingsStore()

            with (
                mock.patch(
                    "aicage.config.runtime_config.SettingsStore", new=store_factory
                ),
                mock.patch(
                    "aicage.config.runtime_config.Path.cwd", return_value=project_path
                ),
                mock.patch(
                    "aicage.config.runtime_config.resolve_docker_args",
                    return_value=([], []),
                ),
                mock.patch(
                    "aicage.config.runtime_config.load_extensions", return_value={}
                ),
                mock.patch(
                    "aicage.config.runtime_config.load_bases",
                    return_value=self._get_bases(),
                ),
                mock.patch(
                    "aicage.config.runtime_config.load_agents",
                    return_value=self._get_agents(),
                ),
            ):
                run_config = load_run_config(
                    "codex",
                    self._interaction(),
                    ParsedArgs(
                        False, "", "codex", [], None, [], path=str(project_path)
                    ),
                )

        assert run_config is not None
        self.assertEqual("ubuntu", run_config.selection.base)

    def test_load_run_config_removes_missing_extensions_when_loading_project(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            project_path = Path(tmp_dir).resolve() / "project"
            project_path.mkdir()

            store = SettingsStore()
            project_cfg = store.load_project(project_path)
            project_cfg.agents["codex"] = AgentConfig(
                base="ubuntu",
                image_ref="aicage:codex-ubuntu",
                extensions=["gh", "missing"],
                extension_mounts={"gh": True, "missing": True},
            )
            project_cfg.agents["claude"] = AgentConfig(
                base="ubuntu",
                image_ref="aicage:claude-ubuntu",
                extensions=["missing"],
                extension_mounts={"missing": True},
            )
            store.save_project(project_path, project_cfg)

            def store_factory(*_args: object, **_kwargs: object) -> SettingsStore:
                return SettingsStore()

            def interaction_side_effect(
                draft: RunConfigDraft,
                _context: object,
                _agent: str,
            ) -> object:
                expected_image_ref = default_extended_image_ref(
                    "codex",
                    "ubuntu",
                    ["gh"],
                    {"gh": self._extension("gh")},
                )
                self.assertEqual(["gh"], draft.agent_cfg.extensions)
                self.assertEqual({}, draft.agent_cfg.extension_mounts)
                self.assertEqual(expected_image_ref, draft.agent_cfg.image_ref)
                return self._selection_result()

            with (
                mock.patch(
                    "aicage.config.runtime_config.SettingsStore", new=store_factory
                ),
                mock.patch(
                    "aicage.config.runtime_config.Path.cwd", return_value=project_path
                ),
                mock.patch(
                    "aicage.config.runtime_config.resolve_docker_args",
                    return_value=([], []),
                ),
                mock.patch(
                    "aicage.config.runtime_config.load_extensions",
                    return_value={"gh": self._extension("gh")},
                ),
                mock.patch(
                    "aicage.config.runtime_config.load_bases",
                    return_value=self._get_bases(),
                ),
                mock.patch(
                    "aicage.config.runtime_config.load_agents",
                    return_value=self._get_agents(),
                ),
            ):
                load_run_config(
                    "codex",
                    self._interaction(side_effect=interaction_side_effect),
                    ParsedArgs(
                        False, "", "codex", [], None, [], path=str(project_path)
                    ),
                )

            updated_cfg = store.load_project(project_path)

        self.assertEqual(["gh"], updated_cfg.agents["codex"].extensions)
        self.assertEqual({}, updated_cfg.agents["codex"].extension_mounts)
        self.assertIsNone(updated_cfg.agents["codex"].image_ref)
        self.assertEqual(["missing"], updated_cfg.agents["claude"].extensions)
        self.assertEqual({}, updated_cfg.agents["claude"].extension_mounts)
        self.assertIsNone(updated_cfg.agents["claude"].image_ref)

    def test_load_run_config_does_not_persist_share_mounts_for_none_menu(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            projects_dir = Path(tmp_dir).resolve() / "configs"
            project_path = Path(tmp_dir).resolve() / "project"
            project_path.mkdir()

            with mock.patch("aicage.config.config_store.PROJECTS_DIR", projects_dir):
                store = SettingsStore()
                project_cfg = store.load_project(project_path)
                project_cfg.agents["codex"] = AgentConfig(base="ubuntu")
                store.save_project(project_path, project_cfg)

                def store_factory(*_args: object, **_kwargs: object) -> SettingsStore:
                    return SettingsStore()

                parsed = ParsedArgs(
                    dry_run=False,
                    docker_args="",
                    agent="codex",
                    agent_args=[],
                    docker_socket=False,
                    shares=["data", "logs:ro"],
                    menu="none",
                    path=".",
                )
                with (
                    mock.patch(
                        "aicage.config.runtime_config.SettingsStore", new=store_factory
                    ),
                    mock.patch(
                        "aicage.config.runtime_config.Path.cwd",
                        return_value=project_path,
                    ),
                    mock.patch(
                        "aicage.config.runtime_config.resolve_docker_args",
                        return_value=([], []),
                    ),
                    mock.patch(
                        "aicage.config.runtime_config.load_extensions", return_value={}
                    ),
                    mock.patch(
                        "aicage.config.runtime_config.load_bases",
                        return_value=self._get_bases(),
                    ),
                    mock.patch(
                        "aicage.config.runtime_config.load_agents",
                        return_value=self._get_agents(),
                    ),
                    mock.patch(
                        "aicage.runtime.menu._none_interaction.select_agent_image",
                        return_value=ImageSelection(
                            image_ref="ref",
                            base="ubuntu",
                            extensions=[],
                            agent_image_ref="ref",
                        ),
                    ),
                ):
                    load_run_config(
                        "codex",
                        create_runtime_interaction("none"),
                        parsed,
                    )

                updated_cfg = store.load_project(project_path)

        self.assertEqual([], updated_cfg.agents["codex"].shares)
        self.assertEqual(["data", "logs:ro"], parsed.shares)

    def test_load_run_config_merges_share_mounts_without_persisting_for_none_menu(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            projects_dir = Path(tmp_dir).resolve() / "configs"
            project_path = Path(tmp_dir).resolve() / "project"
            project_path.mkdir()

            with mock.patch("aicage.config.config_store.PROJECTS_DIR", projects_dir):
                store = SettingsStore()
                project_cfg = store.load_project(project_path)
                project_cfg.agents["codex"] = AgentConfig(
                    base="ubuntu",
                    shares=[
                        str(project_path / "existing"),
                        f"{project_path / 'shared'}:ro",
                    ],
                )
                store.save_project(project_path, project_cfg)

                def store_factory(*_args: object, **_kwargs: object) -> SettingsStore:
                    return SettingsStore()

                parsed = ParsedArgs(
                    dry_run=False,
                    docker_args="",
                    agent="codex",
                    agent_args=[],
                    docker_socket=False,
                    shares=["shared", "new"],
                    menu="none",
                    path=str(project_path),
                )
                with (
                    mock.patch(
                        "aicage.config.runtime_config.SettingsStore", new=store_factory
                    ),
                    mock.patch(
                        "aicage.config.runtime_config.Path.cwd",
                        return_value=project_path,
                    ),
                    mock.patch(
                        "aicage.config.runtime_config.resolve_docker_args",
                        return_value=([], []),
                    ),
                    mock.patch(
                        "aicage.config.runtime_config.load_extensions", return_value={}
                    ),
                    mock.patch(
                        "aicage.config.runtime_config.load_bases",
                        return_value=self._get_bases(),
                    ),
                    mock.patch(
                        "aicage.config.runtime_config.load_agents",
                        return_value=self._get_agents(),
                    ),
                    mock.patch(
                        "aicage.runtime.menu._none_interaction.select_agent_image",
                        return_value=ImageSelection(
                            image_ref="ref",
                            base="ubuntu",
                            extensions=[],
                            agent_image_ref="ref",
                        ),
                    ),
                ):
                    run_config = load_run_config(
                        "codex",
                        create_runtime_interaction("none"),
                        parsed,
                    )

                updated_cfg = store.load_project(project_path)

        expected_shared = str(project_path / "shared")
        expected_new = str(project_path / "new")
        expected_existing = str(project_path / "existing")
        self.assertEqual(["shared", "new"], parsed.shares)
        assert run_config is not None
        self.assertEqual(
            [expected_shared, expected_new],
            run_config.context.project_cfg.agents["codex"].shares,
        )
        self.assertEqual(
            [expected_existing, f"{expected_shared}:ro"],
            updated_cfg.agents["codex"].shares,
        )

    def test_load_run_config_interactive_uses_overview_values_for_current_run(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            project_path = Path(tmp_dir) / "project"
            project_path.mkdir()

            store = SettingsStore()
            project_cfg = store.load_project(project_path)
            project_cfg.agents["codex"] = AgentConfig(
                base="ubuntu",
                docker_args="--existing",
            )
            store.save_project(project_path, project_cfg)

            def store_factory(*_args: object, **_kwargs: object) -> SettingsStore:
                return SettingsStore()

            parsed = ParsedArgs(
                dry_run=False,
                docker_args="--new",
                agent="codex",
                agent_args=[],
                docker_socket=True,
                shares=["logs"],
                path=".",
            )

            def interaction_side_effect(
                draft: RunConfigDraft,
                _context: object,
                _agent: str,
            ) -> object:
                draft.consume_overview_prefill()
                return SimpleNamespace(
                    selection=ImageSelection(
                        image_ref="ref",
                        base="ubuntu",
                        extensions=[],
                        agent_image_ref="ref",
                    ),
                    project_docker_args="--new",
                )

            with (
                mock.patch(
                    "aicage.config.runtime_config.SettingsStore", new=store_factory
                ),
                mock.patch(
                    "aicage.config.runtime_config.Path.cwd", return_value=project_path
                ),
                mock.patch(
                    "aicage.config.runtime_config.resolve_docker_args",
                    return_value=([], []),
                ),
                mock.patch(
                    "aicage.config.runtime_config.load_extensions", return_value={}
                ),
                mock.patch(
                    "aicage.config.runtime_config.load_bases",
                    return_value=self._get_bases(),
                ),
                mock.patch(
                    "aicage.config.runtime_config.load_agents",
                    return_value=self._get_agents(),
                ),
            ):
                run_config = load_run_config(
                    "codex",
                    self._interaction(side_effect=interaction_side_effect),
                    parsed,
                )

        assert run_config is not None
        self.assertEqual("--new", run_config.project_docker_args)
        self.assertEqual("", parsed.docker_args)
        self.assertEqual([], parsed.shares)
        self.assertFalse(parsed.docker_socket)

    def test_load_run_config_calls_interaction_before_runtime_resolution(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            project_path = Path(tmp_dir) / "project"
            project_path.mkdir()

            def store_factory(*_args: object, **_kwargs: object) -> SettingsStore:
                return SettingsStore()

            parsed = ParsedArgs(
                dry_run=False,
                docker_args="",
                agent="codex",
                agent_args=[],
                docker_socket=False,
                shares=[],
                menu="none",
                path=".",
            )
            call_order: list[str] = []

            def configure_run_side_effect(*_args: object, **_kwargs: object) -> object:
                call_order.append("configure")
                return self._selection_result()

            def resolve_docker_args_side_effect(
                *_args: object, **_kwargs: object
            ) -> tuple[list[object], list[object]]:
                call_order.append("resolve")
                return [], []

            interaction = self._interaction()
            interaction.configure_run.side_effect = configure_run_side_effect
            with (
                mock.patch(
                    "aicage.config.runtime_config.SettingsStore", new=store_factory
                ),
                mock.patch(
                    "aicage.config.runtime_config.Path.cwd", return_value=project_path
                ),
                mock.patch(
                    "aicage.config.runtime_config.resolve_docker_args",
                    side_effect=resolve_docker_args_side_effect,
                ),
                mock.patch(
                    "aicage.config.runtime_config.load_extensions", return_value={}
                ),
                mock.patch(
                    "aicage.config.runtime_config.load_bases",
                    return_value=self._get_bases(),
                ),
                mock.patch(
                    "aicage.config.runtime_config.load_agents",
                    return_value=self._get_agents(),
                ),
            ):
                load_run_config("codex", interaction, parsed)

        self.assertEqual(["configure", "resolve"], call_order)

    def test_load_run_config_rejects_unknown_config_agent_before_interaction(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            project_path = Path(tmp_dir) / "project"
            project_path.mkdir()

            def store_factory(*_args: object, **_kwargs: object) -> SettingsStore:
                return SettingsStore()

            parsed = ParsedArgs(
                dry_run=False,
                docker_args="",
                agent="config",
                agent_args=[],
                docker_socket=False,
                shares=[],
                menu="ui",
                path=".",
            )
            interaction = self._interaction()
            with (
                mock.patch(
                    "aicage.config.runtime_config.SettingsStore", new=store_factory
                ),
                mock.patch(
                    "aicage.config.runtime_config.Path.cwd", return_value=project_path
                ),
                mock.patch(
                    "aicage.config.runtime_config.load_extensions", return_value={}
                ),
                mock.patch(
                    "aicage.config.runtime_config.load_bases",
                    return_value=self._get_bases(),
                ),
                mock.patch(
                    "aicage.config.runtime_config.load_agents",
                    return_value=self._get_agents(),
                ),
            ):
                with self.assertRaises(RegistryError) as raised:
                    load_run_config("config", interaction, parsed)

        self.assertEqual(
            (
                "Unknown agent 'config'. Use '--config' for config commands. Available agents: codex."
            ),
            str(raised.exception),
        )
        interaction.configure_run.assert_not_called()

    @staticmethod
    def _selection_result() -> object:
        return SimpleNamespace(
            selection=ImageSelection(
                image_ref="ref",
                base="ubuntu",
                extensions=[],
                agent_image_ref="ref",
            ),
            project_docker_args="--project",
        )

    @classmethod
    def _interaction(
        cls,
        side_effect: object | None = None,
    ) -> mock.Mock:
        interaction = mock.Mock()
        interaction.configure_run.return_value = cls._selection_result()
        if side_effect is not None:
            interaction.configure_run.side_effect = side_effect
        return interaction

    @staticmethod
    def _get_bases() -> dict[str, BaseMetadata]:
        return {
            "ubuntu": BaseMetadata(
                from_image="ubuntu:latest",
                base_image_distro="Ubuntu",
                base_image_description="Default",
                architectures=["amd64", "arm64"],
                build_local=False,
                local_definition_dir=Path("/test-tmp/base"),
            )
        }

    @staticmethod
    def _get_agents() -> dict[str, AgentMetadata]:
        return {
            "codex": AgentMetadata(
                agent_path_files=[],
                agent_path_directories=["~/.codex"],
                agent_full_name="Codex CLI",
                agent_homepage="https://example.com",
                build_local=False,
                valid_bases={"ubuntu": "ghcr.io/aicage/aicage:codex-ubuntu"},
                local_definition_dir=Path("/test-tmp/agent"),
            )
        }

    @staticmethod
    def _extension(extension_id: str) -> ExtensionMetadata:
        return ExtensionMetadata(
            extension_id=extension_id,
            name=extension_id,
            description="desc",
            shares=[],
            directory=Path("/test-tmp") / extension_id,
            scripts_dir=Path("/test-tmp") / extension_id / "scripts",
            dockerfile_path=None,
        )
