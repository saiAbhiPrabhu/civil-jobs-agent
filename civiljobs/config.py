"""Loads the firm list and search settings.

Lookup order for the YAML files (first hit wins, per file):
  1. $CIVILJOBS_CONFIG_DIR/<file>
  2. ./config/<file>            (handy when you keep a customised copy in your repo)
  3. civiljobs/defaults/<file>  (shipped with the package)
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

DEFAULTS_DIR = Path(__file__).parent / "defaults"


def _find(filename: str) -> Path:
    candidates = []
    env_dir = os.environ.get("CIVILJOBS_CONFIG_DIR")
    if env_dir:
        candidates.append(Path(env_dir) / filename)
    candidates.append(Path.cwd() / "config" / filename)
    candidates.append(DEFAULTS_DIR / filename)
    for path in candidates:
        if path.is_file():
            return path
    raise FileNotFoundError(f"Could not find {filename} in {candidates}")


@dataclass
class Firm:
    name: str
    category: str = "design"
    aliases: list[str] = field(default_factory=list)
    search: str | None = None
    sweep: bool = True

    @property
    def search_term(self) -> str:
        return self.search or self.name


@dataclass
class ModeSettings:
    hours_old: int
    results_wanted: int
    firms_per_run: int
    firm_hours_old: int
    firm_results_wanted: int


@dataclass
class Settings:
    sites: list[str]
    locations: list[str]
    country_indeed: str
    role_terms: list[str]
    modes: dict[str, ModeSettings]
    pause_seconds: float = 3
    retention_days: int = 21
    min_relevance: int = 5
    description_chars: int = 600
    readme_rows_per_section: int = 150


def load_firms(path: str | Path | None = None) -> list[Firm]:
    data = yaml.safe_load(Path(path or _find("firms.yaml")).read_text()) or {}
    firms = []
    for raw in data.get("firms", []):
        firms.append(
            Firm(
                name=str(raw["name"]),
                category=str(raw.get("category", "design")),
                aliases=[str(a) for a in raw.get("aliases", []) or []],
                search=raw.get("search"),
                sweep=bool(raw.get("sweep", True)),
            )
        )
    return firms


def load_settings(path: str | Path | None = None) -> Settings:
    data: dict[str, Any] = yaml.safe_load(Path(path or _find("searches.yaml")).read_text()) or {}
    modes = {name: ModeSettings(**vals) for name, vals in (data.get("modes") or {}).items()}
    return Settings(
        sites=list(data.get("sites", ["indeed", "linkedin"])),
        locations=list(data.get("locations", ["United States"])),
        country_indeed=str(data.get("country_indeed", "usa")),
        role_terms=list(data.get("role_terms", [])),
        modes=modes,
        pause_seconds=float(data.get("pause_seconds", 3)),
        retention_days=int(data.get("retention_days", 21)),
        min_relevance=int(data.get("min_relevance", 5)),
        description_chars=int(data.get("description_chars", 600)),
        readme_rows_per_section=int(data.get("readme_rows_per_section", 150)),
    )
