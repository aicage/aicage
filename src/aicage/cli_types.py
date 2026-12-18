from dataclasses import dataclass, field
from enum import StrEnum
from typing import Literal

MenuMode = Literal["ui", "none"]
ConfigLabel = Literal["Global", "Directory tree", "Project"]


class ConfigScope(StrEnum):
    PROJECT = "project"
    GLOBAL = "global"
    TREE = "tree"

    @property
    def configuration_title(self) -> str:
        if self is ConfigScope.GLOBAL:
            return "global configuration"
        if self is ConfigScope.TREE:
            return "directory tree configuration"
        return "project configuration"

    @property
    def label(self) -> ConfigLabel:
        if self is ConfigScope.GLOBAL:
            return "Global"
        if self is ConfigScope.TREE:
            return "Directory tree"
        return "Project"


@dataclass
class ParsedArgs:
    dry_run: bool
    docker_args: str
    agent: str
    agent_args: list[str]
    docker_socket: bool | None
    shares: list[str]
    path: str
    menu: MenuMode = "ui"
    extensions: list[str] = field(default_factory=list)
    git: bool | None = None
    ssh: bool | None = None
    gpg: bool | None = None
    base: str | None = None
    acp_wsl: bool = False


@dataclass
class ConfigInfoArgs:
    scope: ConfigScope
    path: str


@dataclass
class ConfigRemoveArgs:
    agent: str
    scope: ConfigScope
    path: str


@dataclass
class ConfigUpdateArgs(ParsedArgs):
    scope: ConfigScope = field(kw_only=True)


CliArgs = ParsedArgs | ConfigInfoArgs | ConfigRemoveArgs
