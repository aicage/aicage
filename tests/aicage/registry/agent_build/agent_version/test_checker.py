import tempfile
from pathlib import Path
from unittest import TestCase, mock

from aicage.config.agent.models import AgentMetadata
from aicage.constants import VERSION_CHECK_IMAGE
from aicage.registry._errors import RegistryError
from aicage.registry.agent_build.agent_version import _command as command
from aicage.registry.agent_build.agent_version import _store, checker
from aicage.registry.agent_build.agent_version._store import VersionCheckStore
from aicage.registry.agent_build.agent_version.checker import AgentVersionChecker


class AgentVersionCheckTests(TestCase):
    def setUp(self) -> None:
        self._temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._temporary_directory.cleanup)
        self._version_state_dir = Path(self._temporary_directory.name) / "versions"
        self.enterContext(
            mock.patch.object(
                _store.paths_module,
                "AGENT_VERSION_CHECK_STATE_DIR",
                self._version_state_dir,
            )
        )

    def test_get_version_uses_host_success_and_persists(self) -> None:
        agent_dir = self._agent_dir()
        utility_image_operation = mock.Mock()
        with mock.patch.object(
            checker,
            "run_host",
            return_value=command._CommandResult(success=True, output="1.2.3", error=""),
        ):
            result = AgentVersionChecker(utility_image_operation).get_version(
                "custom", self._agent_metadata(), agent_dir
            )

        self.assertEqual("1.2.3", result)
        self.assertEqual("1.2.3", VersionCheckStore().load("custom"))
        utility_image_operation.ensure.assert_not_called()

    def test_get_version_uses_version_check_image_and_persists(self) -> None:
        agent_dir = self._agent_dir()
        version_check_image_operation = mock.Mock()
        version_check_image_operation.run.return_value = command._CommandResult(
            success=True, output="1.2.3", error=""
        )
        with (
            mock.patch.object(
                checker,
                "run_host",
                return_value=command._CommandResult(
                    success=False, output="", error="host failed"
                ),
            ),
            mock.patch.object(
                checker,
                "VersionCheckImageOperation",
                return_value=version_check_image_operation,
            ),
        ):
            result = AgentVersionChecker(mock.Mock()).get_version(
                "custom", self._agent_metadata(), agent_dir
            )

        self.assertEqual("1.2.3", result)
        self.assertEqual("1.2.3", VersionCheckStore().load("custom"))
        version_check_image_operation.run.assert_called_once_with(
            VERSION_CHECK_IMAGE, agent_dir
        )

    def test_get_version_raises_when_version_check_image_fails(self) -> None:
        agent_dir = self._agent_dir()
        version_check_image_operation = mock.Mock()
        version_check_image_operation.run.return_value = command._CommandResult(
            success=False, output="", error="version check failed"
        )
        with (
            mock.patch.object(
                checker,
                "run_host",
                return_value=command._CommandResult(
                    success=False, output="", error="host failed"
                ),
            ),
            mock.patch.object(
                checker,
                "VersionCheckImageOperation",
                return_value=version_check_image_operation,
            ),
            self.assertRaises(RegistryError) as raised,
        ):
            AgentVersionChecker(mock.Mock()).get_version(
                "custom", self._agent_metadata(build_local=False), agent_dir
            )

        self.assertIn("version check failed", str(raised.exception))
        version_check_image_operation.run.assert_called_once_with(
            VERSION_CHECK_IMAGE, agent_dir
        )

    def test_get_version_uses_cached_version_for_local_agent_when_offline(self) -> None:
        agent_dir = self._agent_dir()
        version_check_image_operation = mock.Mock()
        version_check_image_operation.run.return_value = command._CommandResult(
            success=False, output="", error="offline"
        )
        VersionCheckStore().save("custom", "9.9.9")
        with (
            mock.patch.object(
                checker,
                "run_host",
                return_value=command._CommandResult(
                    success=False, output="", error="host failed"
                ),
            ),
            mock.patch.object(
                checker,
                "VersionCheckImageOperation",
                return_value=version_check_image_operation,
            ),
        ):
            result = AgentVersionChecker(mock.Mock()).get_version(
                "custom", self._agent_metadata(), agent_dir
            )

        self.assertEqual("9.9.9", result)
        version_check_image_operation.run.assert_called_once_with(
            VERSION_CHECK_IMAGE, agent_dir
        )

    def test_get_version_raises_on_missing_version_script(self) -> None:
        agent_dir = Path(self._temporary_directory.name) / "custom"
        agent_dir.mkdir()
        host_version_runner = mock.patch.object(checker, "run_host")

        with host_version_runner as run_host_mock, self.assertRaises(RegistryError):
            AgentVersionChecker(mock.Mock()).get_version(
                "custom", self._agent_metadata(), agent_dir
            )

        run_host_mock.assert_not_called()
        self.assertFalse(self._version_state_dir.exists())

    def _agent_dir(self) -> Path:
        agent_dir = Path(self._temporary_directory.name) / "custom"
        agent_dir.mkdir()
        (agent_dir / "version.sh").write_text("echo 1.2.3\n", encoding="utf-8")
        return agent_dir

    @staticmethod
    def _agent_metadata(build_local: bool = True) -> AgentMetadata:
        return AgentMetadata(
            agent_path_files=[],
            agent_path_directories=["~/.custom"],
            agent_full_name="Custom",
            agent_homepage="https://example.com",
            build_local=build_local,
            valid_bases={},
            local_definition_dir=Path("/test-tmp/definition"),
        )
