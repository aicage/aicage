from dataclasses import dataclass

from aicage.cli_types import ConfigScope


@dataclass(frozen=True)
class ConfigScopeChange:
    scope: ConfigScope
