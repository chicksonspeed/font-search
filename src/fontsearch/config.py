"""Paths and settings. Everything lives in one data folder.

macOS: ~/Library/Application Support/FontSearch
other: ~/.local/share/fontsearch
Override with the FONTSEARCH_HOME environment variable.
"""

from __future__ import annotations

import os
import re
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_CONFIG = """\
# Font Search settings. Edit, then run `fontsearch scan`.

# Folders to index (searched recursively). ~ is your home folder.
font_dirs = [
    "~/Library/Fonts",
]

# Claude models. Haiku tags the library once; Sonnet reads images at query time.
tag_model = "claude-haiku-5-5"
image_model = "claude-sonnet-5-5"

# Claude model that turns Vibe Search descriptions into creative directions.
vibe_model = "claude-sonnet-5-5"

# Sample sentence shown in previews.
preview_text = "The quick brown fox jumps over the lazy dog"

# Port for `fontsearch serve`.
port = 5791
"""

FONT_EXTS = {".ttf", ".otf", ".ttc", ".otc", ".woff", ".woff2"}


def data_home() -> Path:
    env = os.environ.get("FONTSEARCH_HOME")
    if env:
        return Path(env).expanduser()
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "FontSearch"
    return Path.home() / ".local" / "share" / "fontsearch"


@dataclass
class Config:
    home: Path
    font_dirs: list[Path] = field(default_factory=list)
    tag_model: str = "claude-haiku-5-5"
    image_model: str = "claude-sonnet-5-5"
    vibe_model: str = "claude-sonnet-5-5"
    preview_text: str = "The quick brown fox jumps over the lazy dog"
    port: int = 5791

    @property
    def db_path(self) -> Path:
        return self.home / "index.db"

    @property
    def specimen_dir(self) -> Path:
        return self.home / "specimens"

    @property
    def config_path(self) -> Path:
        return self.home / "config.toml"


def load(home: Path | None = None) -> Config:
    home = home or data_home()
    home.mkdir(parents=True, exist_ok=True)
    cfg_path = home / "config.toml"
    if not cfg_path.exists():
        cfg_path.write_text(DEFAULT_CONFIG)
    raw = tomllib.loads(cfg_path.read_text())
    cfg = Config(
        home=home,
        font_dirs=[Path(p).expanduser() for p in raw.get("font_dirs", [])],
        tag_model=raw.get("tag_model", "claude-haiku-5-5"),
        image_model=raw.get("image_model", "claude-sonnet-5-5"),
        vibe_model=raw.get("vibe_model", raw.get("image_model", "claude-sonnet-5-5")),
        preview_text=raw.get("preview_text", Config.preview_text),
        port=int(raw.get("port", 5791)),
    )
    cfg.specimen_dir.mkdir(parents=True, exist_ok=True)
    return cfg


def save_font_dirs(cfg: Config, dirs: list[str]) -> list[str]:
    """Rewrite the font_dirs list in config.toml, keeping everything else as written."""
    raw = cfg.config_path.read_text()
    clean: list[str] = []
    for d in dirs:
        d = str(d)
        if d not in clean:
            clean.append(d)
    new = "font_dirs = [\n" + "".join(f'    "{d}",\n' for d in clean) + "]"
    if re.search(r"font_dirs\s*=\s*\[[^\]]*\]", raw):
        raw = re.sub(r"font_dirs\s*=\s*\[[^\]]*\]", lambda _: new, raw, count=1)
    else:
        raw = new + "\n" + raw
    cfg.config_path.write_text(raw)
    cfg.font_dirs = [Path(d).expanduser() for d in clean]
    return clean


def raw_font_dirs(cfg: Config) -> list[str]:
    return list(tomllib.loads(cfg.config_path.read_text()).get("font_dirs", []))
