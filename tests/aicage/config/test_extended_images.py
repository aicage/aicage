import tempfile
from pathlib import Path
from unittest import TestCase, mock

from aicage.config import extended_images as extended_images_module
from aicage.config._yaml_loader import load_yaml
from aicage.config.errors import ConfigError
from aicage.config.extended_images import ExtendedImageConfig
from aicage.constants import DEFAULT_EXTENDED_IMAGE_NAME


class ExtendedImagesLoaderTests(TestCase):
    def test_extended_image_config_path(self) -> None:
        with mock.patch(
            "aicage.config.extended_images.IMAGE_EXTENDED_STATE_DIR",
            Path("/test-tmp/custom"),
        ):
            path = extended_images_module.extended_image_config_path("sample")

        self.assertEqual(Path("/test-tmp/custom/sample/image-extended.yml"), path)

    def test_load_extended_images_reports_read_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            missing_path = Path(tmp_dir) / "missing.yml"
            with self.assertRaises(ConfigError):
                load_yaml(missing_path)

    def test_write_extended_image_config_writes_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            config_path = Path(tmp_dir) / "custom" / "image-extended.yml"
            config = ExtendedImageConfig(
                name="custom",
                agent="codex",
                base="ubuntu",
                extensions=["extra"],
                image_ref=f"{DEFAULT_EXTENDED_IMAGE_NAME}:codex-ubuntu-extra",
                path=config_path,
            )
            extended_images_module.write_extended_image_config(config)

            payload = load_yaml(config_path)
            self.assertEqual("codex", payload.get("agent"))
            self.assertEqual(["extra"], payload.get("extensions"))
