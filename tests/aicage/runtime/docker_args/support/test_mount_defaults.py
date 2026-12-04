from pathlib import Path
from unittest import TestCase, mock

from aicage.config.extensions.loader import ExtensionMetadata
from aicage.config.project_config import (
    MOUNT_GITCONFIG_KEY,
    MOUNT_SSH_KEY,
    AgentConfig,
    _AgentMounts,
)
from aicage.runtime.docker_args.support import mount_defaults

_MODULE = "aicage.runtime.docker_args.support.mount_defaults"


class MountDefaultsTests(TestCase):
    def test_resolve_mount_default_prefs_returns_detected_defaults(self) -> None:
        extension = _extension("gh", ["~/.config/gh"])
        with (
            mock.patch(
                f"{_MODULE}.git_mount_defaults",
                return_value={MOUNT_GITCONFIG_KEY},
            ),
            mock.patch(
                f"{_MODULE}._credential_mount_default_keys",
                return_value={MOUNT_SSH_KEY},
            ),
        ):
            prefs = mount_defaults.resolve_mount_default_prefs(
                Path("/repo"),
                AgentConfig(mounts=_AgentMounts(), extensions=["gh"]),
                {"gh": extension},
            )

        assert prefs is not None
        self.assertEqual({MOUNT_GITCONFIG_KEY}, prefs.git_mounts)
        self.assertEqual({MOUNT_SSH_KEY}, prefs.credential_mounts)
        self.assertEqual({"gh": True}, prefs.extension_mounts)

    def test_resolve_mount_default_prefs_returns_none_without_defaults(self) -> None:
        with (
            mock.patch(f"{_MODULE}.git_mount_defaults", return_value=set()),
            mock.patch(f"{_MODULE}._credential_mount_default_keys", return_value=set()),
        ):
            prefs = mount_defaults.resolve_mount_default_prefs(
                Path("/repo"), AgentConfig(mounts=_AgentMounts()), {}
            )

        self.assertIsNone(prefs)

    def test_extension_mount_defaults_skips_stored_missing_and_shareless_extensions(
        self,
    ) -> None:
        defaults = mount_defaults._extension_mount_defaults(
            ["stored", "missing", "empty", "available"],
            {"stored": False},
            {
                "empty": _extension("empty", []),
                "available": _extension("available", ["~/.available"]),
            },
        )

        self.assertEqual({"available": True}, defaults)

    def test_credential_mount_default_keys_detects_available_credentials(self) -> None:
        with (
            mock.patch(f"{_MODULE}._has_ssh_keys", return_value=True),
            mock.patch(f"{_MODULE}.has_gpg_keys", return_value=True),
            mock.patch(f"{_MODULE}.resolve_gpg_home", return_value=Path("/gnupg")),
        ):
            defaults = mount_defaults._credential_mount_default_keys(
                AgentConfig(mounts=_AgentMounts())
            )

        self.assertEqual({MOUNT_SSH_KEY, "gnupg"}, defaults)


def _extension(extension_id: str, shares: list[str]) -> ExtensionMetadata:
    return ExtensionMetadata(
        extension_id=extension_id,
        name=extension_id,
        description="Description",
        shares=shares,
        directory=Path("/extension"),
        scripts_dir=Path("/extension/scripts"),
        dockerfile_path=None,
    )
