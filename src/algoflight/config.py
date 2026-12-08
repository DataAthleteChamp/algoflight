"""Project configuration: `algoflight.toml`, or sensible defaults without one."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from .errors import ConfigError

CONFIG_NAME = "algoflight.toml"
STORE_DIR = ".algoflight"

OBJECTIVES = ("minimize", "maximize", "none")
MODES = ("score", "diff", "checker", "none")
AI_POLICIES = ("allowed", "forbidden", "unspecified")

DEFAULT_FLAGS = ["-O2", "-std=c++20"]
DEFAULT_SANITIZE_FLAGS = [
    "-g",
    "-fsanitize=address,undefined",
    "-fno-sanitize-recover=all",
    "-fno-omit-frame-pointer",
]

_TOP_KEYS = {"project", "build", "targets", "cases", "judge", "gates", "sandbox", "compliance"}


@dataclass
class Target:
    name: str
    source: str | None = None
    cmd: str | None = None
    build: str | None = None
    flags: list[str] | None = None
    cxx: str | None = None
    watch: list[str] = field(default_factory=list)


@dataclass
class Project:
    root: Path
    has_config: bool = False
    name: str = ""
    objective: str = "none"
    solution: str = "main"
    cxx: str | None = None
    flags: list[str] = field(default_factory=lambda: list(DEFAULT_FLAGS))
    sanitize_flags: list[str] = field(default_factory=lambda: list(DEFAULT_SANITIZE_FLAGS))
    targets: dict[str, Target] = field(default_factory=dict)
    generator: str | None = None
    generator_args: list[str] = field(default_factory=lambda: ["{seed}"])
    seeds: str | None = None
    files: str | None = None
    holdout_seeds: str | None = None
    mode: str | None = None
    scorer: str | None = None
    checker: str | None = None
    reference: str | None = None
    validator: str | None = None
    time_limit: float = 2.0
    memory_limit_mb: float | None = None
    float_tol: float | None = None
    jobs: int | None = None
    gate_min_improvement: float = 0.0
    gate_alpha: float = 0.05
    gate_max_time_ratio: float | None = None
    gate_auto: bool = True
    env_passthrough: list[str] = field(default_factory=list)
    compliance: dict = field(default_factory=dict)

    @property
    def store_dir(self) -> Path:
        return self.root / STORE_DIR

    def target(self, ref: str) -> Target:
        """A declared target, or a source file path used as an ad-hoc target."""
        if ref in self.targets:
            return self.targets[ref]
        for base in (Path.cwd(), self.root):
            path = (base / ref).resolve()
            if path.is_file():
                try:
                    rel = str(path.relative_to(self.root.resolve()))
                except ValueError:
                    rel = str(path)
                return Target(name=path.stem, source=rel)
        known = ", ".join(sorted(self.targets)) or "none declared"
        raise ConfigError(f"unknown target '{ref}': not a [targets] entry ({known}) and not a file")

    def effective_mode(self) -> str:
        if self.mode:
            return self.mode
        if self.scorer:
            return "score"
        if self.checker:
            return "checker"
        if self.reference or self.files:
            return "diff"
        return "none"

    def ai_policy(self) -> str:
        """The declared AI-assistance policy. The environment can only tighten it."""
        env = os.environ.get("ALGOFLIGHT_AI_ASSISTANCE", "").strip().lower()
        if env == "forbidden":
            return "forbidden"
        policy = str(self.compliance.get("ai_assistance", "unspecified")).lower()
        return policy if policy in AI_POLICIES else "unspecified"

    def default_jobs(self) -> int:
        if self.jobs:
            return max(1, self.jobs)
        return max(1, (os.cpu_count() or 2) // 2)


def find_root(start: Path | None = None) -> Path | None:
    here = (start or Path.cwd()).resolve()
    for folder in (here, *here.parents):
        if (folder / CONFIG_NAME).is_file():
            return folder
    return None


def load_project(path: Path | str | None = None) -> Project:
    """Load the project containing `path` (default: the working directory).

    Without an `algoflight.toml` anywhere above, the directory itself becomes
    an unconfigured project, so one-off commands on loose files still work.
    """
    start = Path(path).resolve() if path else Path.cwd().resolve()
    if start.is_file():
        start = start.parent
    root = find_root(start)
    if root is None:
        return Project(root=start, name=start.name)
    config_path = root / CONFIG_NAME
    try:
        data = tomllib.loads(config_path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"{config_path}: {exc}") from exc
    return _from_dict(root, data, config_path)


def _from_dict(root: Path, data: dict, where: Path) -> Project:
    unknown = set(data) - _TOP_KEYS
    if unknown:
        raise ConfigError(f"{where}: unknown section(s): {', '.join(sorted(unknown))}")

    project = Project(root=root, has_config=True, name=root.name)
    section = _table(data, "project", where)
    project.name = str(section.get("name", root.name))
    project.objective = _choice(section, "objective", OBJECTIVES, "none", where)
    project.solution = str(section.get("solution", "main"))
    if "jobs" in section:
        project.jobs = int(section["jobs"])

    section = _table(data, "build", where)
    project.cxx = section.get("cxx")
    project.flags = _str_list(section, "flags", DEFAULT_FLAGS, where)
    project.sanitize_flags = _str_list(section, "sanitize_flags", DEFAULT_SANITIZE_FLAGS, where)

    for name, raw in _table(data, "targets", where).items():
        if isinstance(raw, str):
            raw = {"source": raw}
        if not isinstance(raw, dict):
            raise ConfigError(f"{where}: [targets.{name}] must be a table or a source path")
        target = Target(
            name=name,
            source=raw.get("source"),
            cmd=raw.get("cmd"),
            build=raw.get("build"),
            flags=_str_list(raw, "flags", None, where),
            cxx=raw.get("cxx"),
            watch=_str_list(raw, "watch", [], where) or [],
        )
        if not target.source and not target.cmd:
            raise ConfigError(f"{where}: [targets.{name}] needs `source` or `cmd`")
        project.targets[name] = target

    section = _table(data, "cases", where)
    project.generator = section.get("generator")
    project.generator_args = _str_list(section, "generator_args", ["{seed}"], where)
    seeds = section.get("seeds")
    project.seeds = str(seeds) if seeds is not None else None
    project.files = section.get("files")
    holdout = section.get("holdout_seeds")
    project.holdout_seeds = str(holdout) if holdout is not None else None

    section = _table(data, "judge", where)
    if "mode" in section:
        project.mode = _choice(section, "mode", MODES, "none", where)
    for key in ("scorer", "checker", "reference", "validator"):
        setattr(project, key, section.get(key))
    project.time_limit = float(section.get("time_limit", 2.0))
    if section.get("memory_limit_mb") is not None:
        project.memory_limit_mb = float(section["memory_limit_mb"])
    if section.get("float_tol") is not None:
        project.float_tol = float(section["float_tol"])

    section = _table(data, "gates", where)
    unknown = set(section) - {"min_improvement", "alpha", "max_time_ratio", "auto"}
    if unknown:
        raise ConfigError(f"{where}: unknown [gates] key(s): {', '.join(sorted(unknown))}")
    project.gate_min_improvement = float(section.get("min_improvement", 0.0))
    project.gate_alpha = float(section.get("alpha", 0.05))
    if section.get("max_time_ratio"):
        project.gate_max_time_ratio = float(section["max_time_ratio"])
    project.gate_auto = bool(section.get("auto", True))

    project.env_passthrough = _str_list(_table(data, "sandbox", where), "env", [], where)

    project.compliance = dict(_table(data, "compliance", where))
    policy = str(project.compliance.get("ai_assistance", "unspecified")).lower()
    if policy not in AI_POLICIES:
        raise ConfigError(
            f"{where}: compliance.ai_assistance must be one of {', '.join(AI_POLICIES)}"
        )

    for role in ("generator", "scorer", "checker", "reference", "validator"):
        ref = getattr(project, role)
        if ref is not None:
            project.target(ref)  # fail early, with the role's name in mind
    return project


def _table(data: dict, key: str, where: Path) -> dict:
    value = data.get(key, {})
    if not isinstance(value, dict):
        raise ConfigError(f"{where}: [{key}] must be a table")
    return value


def _choice(section: dict, key: str, allowed: tuple[str, ...], default: str, where: Path) -> str:
    value = str(section.get(key, default)).lower()
    if value not in allowed:
        raise ConfigError(f"{where}: {key} must be one of {', '.join(allowed)} (got '{value}')")
    return value


def _str_list(section: dict, key: str, default, where: Path):
    if key not in section:
        return list(default) if default is not None else None
    value = section[key]
    if isinstance(value, str):
        return value.split()
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return list(value)
    raise ConfigError(f"{where}: {key} must be a string or a list of strings")


def parse_seeds(spec: str) -> list[int]:
    """`"1-100"`, `"0,3,7"`, `"1-10,50-60"`; a bare `"25"` means seeds 1..25."""
    spec = str(spec).strip()
    if not spec:
        raise ConfigError("empty seed specification")
    if spec.isdigit():
        return list(range(1, int(spec) + 1))
    seeds: list[int] = []
    for part in spec.split(","):
        part = part.strip()
        try:
            if "-" in part:
                low, high = part.split("-", 1)
                first, last = int(low), int(high)
                if last < first:
                    raise ValueError
                seeds.extend(range(first, last + 1))
            else:
                seeds.append(int(part))
        except ValueError:
            raise ConfigError(f"bad seed specification '{spec}' (try '1-100' or '1,2,5-9')") from None
    return list(dict.fromkeys(seeds))
