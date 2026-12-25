import tempfile
from contextlib import ExitStack
from pathlib import Path
from unittest import TestCase, mock

import yaml

from aicage.config.base.models import BaseMetadata
from aicage.config.runtime_config import RunConfig
from aicage.paths import CUSTOM_BASES_DIR
from aicage.registry._errors import RegistryError
from aicage.registry.agent_build import ensure as ensure_module
from aicage.registry.agent_build._refresh import _BaseRefreshAction
from aicage.registry.agent_build._store import (
    _AGENT_KEY,
    _AGENT_VERSION_KEY,
    _BASE_IMAGE_KEY,
    _BASE_KEY,
    _BUILT_AT_KEY,
    _IMAGE_ID_KEY,
    _IMAGE_REF_KEY,
)
from aicage.registry.agent_build.ensure import AgentBuildSetupAction
from aicage.registry.image_selection.models import ImageSelection

from ..._run_config_fixtures import build_custom_run_config, build_run_config


def _agent_version_checker(version: str = "1.2.3") -> mock.Mock:
    return mock.Mock(get_version=mock.Mock(return_value=version))


def _operation(
    reporter: mock.Mock,
    pull_operation: mock.Mock | None = None,
    agent_version_checker: mock.Mock | None = None,
    base_build_operation: mock.Mock | None = None,
    agent_image_build_operation: mock.Mock | None = None,
) -> ensure_module.AgentBuildOperation:
    with ExitStack() as stack:
        for name, value in (
            ("PullOperation", pull_operation or mock.Mock()),
            ("AgentVersionChecker", agent_version_checker or _agent_version_checker()),
            ("BaseBuildOperation", base_build_operation or mock.Mock()),
            ("AgentImageBuildOperation", agent_image_build_operation or mock.Mock()),
        ):
            stack.enter_context(
                mock.patch.object(ensure_module, name, return_value=value)
            )
        return ensure_module.AgentBuildOperation(reporter)


class EnsureLocalImageTests(TestCase):
    @staticmethod
    def test_reporter_reaches_nested_operations() -> None:
        reporter = mock.Mock()
        with (
            mock.patch.object(ensure_module, "PullOperation") as pull,
            mock.patch.object(ensure_module, "UtilityImageOperation") as utility,
            mock.patch.object(ensure_module, "BaseBuildOperation") as base,
            mock.patch.object(ensure_module, "AgentImageBuildOperation") as build,
            mock.patch.object(ensure_module, "AgentVersionChecker") as version,
        ):
            ensure_module.AgentBuildOperation(reporter)
        pull.assert_called_once_with(reporter)
        utility.assert_called_once_with(reporter)
        base.assert_called_once_with(reporter)
        build.assert_called_once_with(reporter)
        version.assert_called_once_with(utility.return_value)

    @staticmethod
    def test_ensure_runs_for_custom_agent() -> None:
        run_config = build_custom_run_config()
        reporter = mock.Mock()
        with tempfile.TemporaryDirectory() as tmp_dir:
            state_dir = Path(tmp_dir) / "state"
            with (
                mock.patch(
                    "aicage.registry.agent_build._store.paths_module.IMAGE_BUILD_STATE_DIR",
                    state_dir,
                ),
                mock.patch(
                    "aicage.registry.agent_build.ensure.refresh_base_image",
                    return_value="ghcr.io/aicage/aicage-image-base@sha256:base",
                ) as refresh_mock,
                mock.patch(
                    "aicage.registry.agent_build.ensure.should_rebuild",
                    return_value=False,
                ),
            ):
                _operation(reporter).ensure(run_config, update_approved=False)
            refresh_mock.assert_called_once()

    def test_ensure_raises_on_version_failure(self) -> None:
        run_config = build_run_config()
        reporter = mock.Mock()
        with (
            mock.patch(
                "aicage.registry.agent_build.ensure.refresh_base_image",
                return_value="ghcr.io/aicage/aicage-image-base@sha256:base",
            ),
        ):
            with self.assertRaises(RegistryError):
                _operation(
                    reporter,
                    agent_version_checker=mock.Mock(
                        get_version=mock.Mock(
                            side_effect=RegistryError("version failed")
                        )
                    ),
                ).ensure(run_config, update_approved=False)

    @staticmethod
    def test_ensure_uses_local_agent_image_when_base_refresh_fails() -> None:
        run_config = build_run_config()
        reporter = mock.Mock()
        with (
            mock.patch(
                "aicage.registry.agent_build.ensure.refresh_base_image",
                side_effect=RegistryError("offline"),
            ),
            mock.patch(
                "aicage.registry.agent_build.ensure.local_image_exists",
                return_value=True,
            ),
        ):
            _operation(reporter).ensure(run_config, update_approved=False)

    def test_ensure_raises_when_base_refresh_fails_and_agent_image_missing(
        self,
    ) -> None:
        run_config = build_run_config()
        reporter = mock.Mock()
        with (
            mock.patch(
                "aicage.registry.agent_build.ensure.refresh_base_image",
                side_effect=RegistryError("offline"),
            ),
            mock.patch(
                "aicage.registry.agent_build.ensure.local_image_exists",
                return_value=False,
            ),
        ):
            with self.assertRaises(RegistryError) as raised:
                _operation(reporter).ensure(run_config, update_approved=False)
        self.assertIn("offline", str(raised.exception))

    @staticmethod
    def test_ensure_uses_custom_base() -> None:
        run_config = build_run_config()
        reporter = mock.Mock()
        run_config = RunConfig(
            project_path=run_config.project_path,
            working_directory=run_config.working_directory,
            agent=run_config.agent,
            context=run_config.context,
            selection=ImageSelection(
                image_ref="aicage:claude-custom",
                base="custom",
                extensions=[],
                agent_image_ref="aicage:claude-custom",
            ),
            project_docker_args=run_config.project_docker_args,
            mounts=run_config.mounts,
            env=run_config.env,
        )
        custom_base = BaseMetadata(
            from_image="ubuntu:latest",
            base_image_distro="Ubuntu",
            base_image_description="Custom",
            architectures=["amd64", "arm64"],
            build_local=True,
            local_definition_dir=CUSTOM_BASES_DIR / "custom",
        )
        run_config.context.bases["custom"] = custom_base
        base_build_operation = mock.Mock()
        with (
            mock.patch(
                "aicage.registry.agent_build.ensure.refresh_base_image"
            ) as refresh_mock,
            mock.patch(
                "aicage.registry.agent_build.ensure.should_rebuild",
                return_value=False,
            ),
        ):
            _operation(reporter, base_build_operation=base_build_operation).ensure(
                run_config,
                update_approved=False,
            )
        base_build_operation.ensure.assert_called_once()
        refresh_mock.assert_not_called()

    def test_ensure_builds_when_missing_image(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            state_dir = Path(tmp_dir) / "state"
            log_dir = Path(tmp_dir) / "logs"
            run_config = build_run_config()
            reporter = mock.Mock()

            with (
                mock.patch(
                    "aicage.registry.agent_build._store.paths_module.IMAGE_BUILD_STATE_DIR",
                    state_dir,
                ),
                mock.patch(
                    "aicage.registry.agent_build._logs.IMAGE_BUILD_LOG_DIR",
                    log_dir,
                ),
                mock.patch(
                    "aicage.registry.agent_build._plan.local_image_exists",
                    return_value=False,
                ),
                mock.patch(
                    "aicage.registry.agent_build.ensure.refresh_base_image",
                    return_value="ghcr.io/aicage/aicage-image-base@sha256:base",
                ) as refresh_mock,
                mock.patch(
                    "aicage.registry.agent_build.ensure.get_local_repo_digest_for_repo",
                    return_value="sha256:old",
                ),
                mock.patch(
                    "aicage.registry.agent_build.ensure.get_local_image_id",
                    return_value="sha256:new",
                ),
                mock.patch(
                    "aicage.registry.agent_build.ensure.cleanup_old_digest"
                ) as cleanup_mock,
            ):
                agent_image_build_operation = mock.Mock()
                _operation(
                    reporter,
                    agent_image_build_operation=agent_image_build_operation,
                ).ensure(run_config, update_approved=False)

            agent_image_build_operation.run.assert_called_once()
            refresh_mock.assert_called_once()
            self.assertEqual(reporter, refresh_mock.call_args.kwargs["reporter"])
            cleanup_mock.assert_called_once_with(
                "aicage",
                "sha256:old",
                "aicage:claude-ubuntu",
            )
            record_path = state_dir / "claude-ubuntu.yml"
            payload = yaml.safe_load(record_path.read_text(encoding="utf-8"))
            self.assertEqual("1.2.3", payload[_AGENT_VERSION_KEY])
            self.assertEqual("sha256:new", payload[_IMAGE_ID_KEY])

    @staticmethod
    def test_ensure_skips_when_up_to_date() -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            state_dir = Path(tmp_dir) / "state"
            log_dir = Path(tmp_dir) / "logs"
            run_config = build_run_config()
            reporter = mock.Mock()
            record_path = state_dir / "claude-ubuntu.yml"
            record_path.parent.mkdir(parents=True, exist_ok=True)
            record_path.write_text(
                yaml.safe_dump(
                    {
                        _AGENT_KEY: "claude",
                        _BASE_KEY: "ubuntu",
                        _AGENT_VERSION_KEY: "1.2.3",
                        _BASE_IMAGE_KEY: "ghcr.io/aicage/aicage-image-base:ubuntu",
                        _IMAGE_REF_KEY: "aicage:claude-ubuntu",
                        _IMAGE_ID_KEY: "sha256:current",
                        _BUILT_AT_KEY: "2024-01-01T00:00:00+00:00",
                    }
                ),
                encoding="utf-8",
            )

            with (
                mock.patch(
                    "aicage.registry.agent_build._store.paths_module.IMAGE_BUILD_STATE_DIR",
                    state_dir,
                ),
                mock.patch(
                    "aicage.registry.agent_build._logs.IMAGE_BUILD_LOG_DIR",
                    log_dir,
                ),
                mock.patch(
                    "aicage.registry.agent_build._plan.local_image_exists",
                    return_value=True,
                ),
                mock.patch(
                    "aicage.registry.agent_build._plan.get_local_image_id",
                    return_value="sha256:current",
                ),
                mock.patch(
                    "aicage.registry.agent_build.ensure.refresh_base_image",
                    return_value="ghcr.io/aicage/aicage-image-base@sha256:base",
                ),
                mock.patch(
                    "aicage.registry.agent_build._plan.base_layer_missing",
                    return_value=False,
                ),
            ):
                agent_image_build_operation = mock.Mock()
                _operation(
                    reporter,
                    agent_image_build_operation=agent_image_build_operation,
                ).ensure(run_config, update_approved=False)

            agent_image_build_operation.run.assert_not_called()

    @staticmethod
    def test_setup_plan_reports_confirmation_when_base_refresh_requires_it() -> None:
        run_config = build_run_config()

        with mock.patch(
            "aicage.registry.agent_build.ensure.refresh_base_image_plan",
            return_value=mock.Mock(
                image_ref="ghcr.io/aicage/aicage-image-base@sha256:local",
                action=_BaseRefreshAction.CONFIRM_PULL,
            ),
        ):
            plan = _operation(
                mock.Mock(), agent_version_checker=mock.Mock()
            ).setup_plan(run_config)

        assert plan is AgentBuildSetupAction.CONFIRM_UPDATE

    def test_setup_plan_uses_refreshed_base_for_build_decision(self) -> None:
        run_config = build_run_config()
        for rebuild, expected in (
            (True, AgentBuildSetupAction.BUILD),
            (False, AgentBuildSetupAction.USE_LOCAL),
        ):
            with (
                self.subTest(rebuild=rebuild),
                mock.patch.object(
                    ensure_module,
                    "refresh_base_image_plan",
                    return_value=mock.Mock(
                        image_ref="base@sha256:refreshed",
                        action=_BaseRefreshAction.USE_LOCAL,
                    ),
                ),
                mock.patch.object(ensure_module, "BuildStore") as store,
                mock.patch.object(
                    ensure_module, "_get_agent_version", return_value="1.2.3"
                ),
                mock.patch.object(
                    ensure_module, "should_rebuild", return_value=rebuild
                ) as decision,
            ):
                plan = _operation(mock.Mock()).setup_plan(run_config)
            self.assertIs(plan, expected)
            self.assertEqual(
                "base@sha256:refreshed", decision.call_args.kwargs["base_image_ref"]
            )
            self.assertIs(
                store.return_value.load.return_value,
                decision.call_args.kwargs["record"],
            )
