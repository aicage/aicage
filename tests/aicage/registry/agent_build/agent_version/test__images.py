import tempfile
from pathlib import Path
from subprocess import CompletedProcess
from unittest import TestCase, mock

from aicage.registry._errors import RegistryError
from aicage.registry.agent_build.agent_version import _images


class AgentVersionImagesTests(TestCase):
    @staticmethod
    def test_ensure_uses_shared_image_update() -> None:
        utility_image_operation = mock.Mock()

        _images.VersionCheckImageOperation(utility_image_operation)._ensure("image:tag")

        utility_image_operation.ensure.assert_called_once_with("image:tag")

    @staticmethod
    def test_ensure_keeps_the_fallback_on_failure() -> None:
        utility_image_operation = mock.Mock()
        utility_image_operation.ensure.side_effect = RegistryError("failed")

        _images.VersionCheckImageOperation(utility_image_operation)._ensure("image:tag")

    def test_run_returns_error_on_command_failure(self) -> None:
        utility_image_operation = mock.Mock()
        with tempfile.TemporaryDirectory() as tmp_dir:
            with mock.patch.object(
                _images,
                "run_builder_version_check",
                return_value=CompletedProcess([], 1, stdout="", stderr="failed"),
            ):
                result = _images.VersionCheckImageOperation(
                    utility_image_operation
                ).run(
                    "image:tag",
                    Path(tmp_dir),
                )

        self.assertFalse(result.success)
        self.assertEqual("failed", result.error)
        utility_image_operation.ensure.assert_called_once_with("image:tag")

    def test_run_returns_error_on_prepare_exception(self) -> None:
        utility_image_operation = mock.Mock()
        utility_image_operation.ensure.side_effect = RuntimeError("offline")
        with tempfile.TemporaryDirectory() as tmp_dir:
            with mock.patch.object(_images, "run_builder_version_check") as run_mock:
                result = _images.VersionCheckImageOperation(
                    utility_image_operation
                ).run(
                    "image:tag",
                    Path(tmp_dir),
                )

        self.assertFalse(result.success)
        self.assertEqual("offline", result.error)
        run_mock.assert_not_called()
