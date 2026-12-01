#!/usr/bin/env python3
"""Trim Rich-generated Textual screenshot SVGs in place.

Rich exports include a simulated terminal-window title bar and controls. This helper removes that chrome and crops to
the fixed width of aicage's Textual menus. It derives the screenshot height from Rich's terminal clip path, so it
supports menus with different numbers of rows.

The input must use Rich's standard SVG structure. The script is idempotent and leaves already-trimmed screenshots
unchanged.
"""

import argparse
import re
from pathlib import Path

# These values align the crop with the left and right edges of the 92-column aicage Textual menu.
_CROP_X = 24
_CROP_WIDTH = 1141
_VIEWBOX_PATTERN = re.compile(r'(<svg\b[^>]*\bviewBox=")[^"]+("[^>]*>)')
_CLIP_PATH_PATTERN = re.compile(
    r'<clipPath id="(?P<id>terminal-\d+-clip-terminal)">\s*'
    r'<rect x="0" y="0" width="[^"]+" height="(?P<height>[^"]+)"\s*/>',
)
_TERMINAL_GROUP_PATTERN = re.compile(
    r'<g transform="translate\(9, (?P<y>\d+)\)" '
    r'clip-path="url\(#(?P<id>terminal-\d+-clip-terminal)\)">'
)
_TITLE_STYLE_PATTERN = re.compile(r"\n\s*\.terminal-\d+-title \{.*?\n\s*}\n", re.DOTALL)


def _trim_screenshot(svg: str) -> str:
    """Remove generated terminal chrome and crop one Rich SVG document."""
    terminal_group = _TERMINAL_GROUP_PATTERN.search(svg)
    if terminal_group is None:
        raise ValueError("Could not find the Rich terminal content group.")

    clip_path = _CLIP_PATH_PATTERN.search(svg)
    if clip_path is None or clip_path["id"] != terminal_group["id"]:
        raise ValueError("Could not find the matching Rich terminal clip path.")

    viewbox = f"{_CROP_X} {terminal_group['y']} {_CROP_WIDTH} {clip_path['height']}"
    svg, replacements = _VIEWBOX_PATTERN.subn(
        rf"\g<1>{viewbox}\g<2>",
        svg,
        count=1,
    )
    if replacements != 1:
        raise ValueError("Could not update the SVG viewBox.")

    without_title_style = _TITLE_STYLE_PATTERN.sub("\n", svg, count=1)
    defs_end = without_title_style.find("</defs>")
    terminal_group = _TERMINAL_GROUP_PATTERN.search(without_title_style)
    if defs_end == -1 or terminal_group is None:
        raise ValueError("Could not locate the generated terminal window chrome.")

    chrome = without_title_style[defs_end + len("</defs>") : terminal_group.start()]
    if chrome.strip() and 'fill="#292929"' not in chrome:
        raise ValueError("Unexpected SVG content before the Rich terminal group.")

    return (
        without_title_style[: defs_end + len("</defs>")]
        + "\n\n    "
        + without_title_style[terminal_group.start() :]
    )


def _trim_file(path: Path) -> None:
    """Replace one SVG file with its trimmed form."""
    path.write_text(
        _trim_screenshot(path.read_text(encoding="utf-8")), encoding="utf-8"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "svg",
        type=Path,
        nargs="+",
        help="Rich-generated Textual screenshot SVG to trim",
    )
    arguments = parser.parse_args()

    for path in arguments.svg:
        try:
            _trim_file(path)
        except (OSError, ValueError) as error:
            parser.error(f"{path}: {error}")


if __name__ == "__main__":
    main()
