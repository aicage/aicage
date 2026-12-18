import shlex
from pathlib import Path

import pytest

from aicage.config.agent.loader import load_agents
from aicage.config.base.loader import load_bases
from aicage.docker.query import local_image_exists
from aicage.paths import container_project_path

from .._helpers import (
    assert_old_image_replaced,
    replace_with_dummy_image,
    require_integration,
    run_agent_version,
    run_cli_pty,
    setup_workspace,
)

pytestmark = pytest.mark.integration


def test_builtin_agent_runs(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    require_integration()
    workspace, env = setup_workspace(monkeypatch, tmp_path, "codex")
    bases = load_bases()
    agents = load_agents(bases)
    image_ref = agents["codex"].valid_bases["ubuntu"]
    old_image_ref = replace_with_dummy_image(image_ref)
    assert local_image_exists(old_image_ref)
    run_agent_version(env, workspace, "codex")
    assert_old_image_replaced(old_image_ref, image_ref)

    project_marker = workspace / "project-marker"
    project_marker.touch()
    launch_cwd = tmp_path / "launcher"
    launch_cwd.mkdir()
    cwd_marker = launch_cwd / "cwd-marker"
    cwd_marker.touch()

    container_cwd = container_project_path(launch_cwd).as_posix()
    container_project = container_project_path(workspace).as_posix()
    command = " && ".join(
        [
            f"test \"$PWD\" = {shlex.quote(container_cwd)}",
            f"test -f {shlex.quote(f'{container_cwd}/cwd-marker')}",
            f"test -f {shlex.quote(f'{container_project}/project-marker')}",
        ]
    )
    exit_code, output = run_cli_pty(
        [
            "--menu",
            "none",
            "--project",
            str(workspace),
            "--env",
            "AICAGE_ENTRYPOINT_CMD=bash",
            "--",
            "codex",
            "-lc",
            command,
        ],
        env=env,
        cwd=launch_cwd,
    )
    assert exit_code == 0, output
