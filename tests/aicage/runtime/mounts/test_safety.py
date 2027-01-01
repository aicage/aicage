import tempfile
from pathlib import Path
from unittest import TestCase, mock

from aicage.errors import AicageError
from aicage.runtime.mounts.safety import validate_home_mount


class HomeMountSafetyTests(TestCase):
    def test_validate_home_mount(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            home = (Path(tmp_dir) / "home" / "user").resolve()
            with mock.patch("aicage.runtime.mounts.safety.Path.home", return_value=home):
                for path in (home, home.parent):
                    with self.subTest(path=path):
                        with self.assertRaisesRegex(AicageError, "expose your home"):
                            validate_home_mount(path)
                validate_home_mount(home / "project")
