from pathlib import Path

from aicage.errors import AicageError


def validate_home_mount(host_path: Path) -> None:
    host_home = Path.home().resolve()
    host_path = host_path.resolve()
    if host_path == host_home or host_path in host_home.parents:
        raise AicageError(
            "Refusing to start: this would expose your home directory to the container via "
            f"{host_path}.\n"
            "Use one of these safer options instead:\n"
            "- Start aicage from the project repository directory. If needed, add folders and files "
            "outside it with `--share <path>`.\n"
            "- For multi-project setups, keep repositories under a directory such as "
            "~/workspace and start aicage from there."
        )
