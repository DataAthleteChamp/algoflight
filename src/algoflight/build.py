"""Turn a target into something runnable, and know exactly what it was built from.

A compiled target is cached under a key made of the compiler's identity, the
flags, and the contents of the source file plus every user header it includes
(taken from the compiler's own dependency output). Editing a header rebuilds;
touching a file without changing it does not.
"""

from __future__ import annotations

import glob
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import threading
from dataclasses import dataclass
from pathlib import Path

from .config import Project, Target
from .errors import BuildError, ConfigError

CXX_EXTENSIONS = {".cpp", ".cc", ".cxx", ".c++", ".C"}
C_EXTENSIONS = {".c"}
VARIANTS = ("release", "sanitize", "profile")

_compiler_ids: dict[str, str] = {}
_build_locks: dict[str, threading.Lock] = {}
_registry_lock = threading.Lock()


@dataclass
class Built:
    name: str
    argv: list[str]
    source_hash: str
    files: dict[str, str]  # project-relative path -> sha256 of contents
    build: dict
    cached: bool = False
    entry: str | None = None  # project-relative path of the file handed to the compiler


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_json(value) -> str:
    return sha256_bytes(json.dumps(value, sort_keys=True, separators=(",", ":")).encode())


def compiler_id(compiler: str) -> str:
    """First line of `--version`: enough to tell two toolchains apart."""
    if compiler not in _compiler_ids:
        if shutil.which(compiler) is None:
            raise BuildError(f"compiler '{compiler}' not found on PATH")
        try:
            out = subprocess.run(
                [compiler, "--version"], capture_output=True, text=True, timeout=30
            ).stdout
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise BuildError(f"could not run '{compiler} --version': {exc}") from exc
        _compiler_ids[compiler] = (out.strip().splitlines() or [compiler])[0]
    return _compiler_ids[compiler]


def parse_depfile(text: str) -> list[str]:
    """Prerequisites from a Makefile-style depfile (`-MMD` output)."""
    text = text.replace("\\\r\n", " ").replace("\\\n", " ")
    _, _, rest = text.partition(": ")
    deps: list[str] = []
    current = ""
    index = 0
    while index < len(rest):
        char = rest[index]
        if char == "\\" and index + 1 < len(rest) and rest[index + 1] == " ":
            current += " "
            index += 2
            continue
        if char.isspace():
            if current:
                deps.append(current)
                current = ""
        else:
            current += char
        index += 1
    if current:
        deps.append(current)
    return deps


_SOURCE_SUFFIXES = CXX_EXTENSIONS | C_EXTENSIONS | {".h", ".hh", ".hpp", ".hxx", ".inc", ".ipp", ".tpp", ""}


def _is_source_dep(rel: str) -> bool:
    """Keep everything inside the project, and real headers outside it. Some
    compilers also list toolchain metadata (an SDK settings file) as a
    prerequisite; that is not source."""
    return not os.path.isabs(rel) or Path(rel).suffix in _SOURCE_SUFFIXES


def _relative(root: Path, path: Path) -> str:
    resolved = path.resolve()
    try:
        return str(resolved.relative_to(root.resolve()))
    except ValueError:
        return str(resolved)


def _hash_files(root: Path, relpaths: list[str]) -> dict[str, str]:
    files: dict[str, str] = {}
    for rel in sorted(set(relpaths)):
        path = Path(rel) if os.path.isabs(rel) else root / rel
        try:
            files[rel] = sha256_bytes(path.read_bytes())
        except OSError:
            files[rel] = "missing"
    return files


def build_target(project: Project, target: Target, variant: str = "release") -> Built:
    if variant not in VARIANTS:
        raise ConfigError(f"unknown build variant '{variant}'")
    if target.source is None:
        return _custom_target(project, target)

    source = Path(target.source) if os.path.isabs(target.source) else project.root / target.source
    if not source.is_file():
        raise BuildError(f"target '{target.name}': source file not found: {target.source}")
    suffix = source.suffix
    if target.cmd is not None or target.build is not None:
        return _custom_target(project, target)
    if suffix in CXX_EXTENSIONS or suffix in C_EXTENSIONS:
        key = f"{source.resolve()}|{variant}"
        with _registry_lock:
            lock = _build_locks.setdefault(key, threading.Lock())
        with lock:
            return _compile(project, target, source, variant)
    if suffix == ".py":
        rel = _relative(project.root, source)
        files = _hash_files(project.root, [rel])
        return Built(
            name=target.name,
            argv=["python3", str(source)],
            source_hash=sha256_json(files),
            files=files,
            build={"kind": "python", "cmd": f"python3 {rel}"},
            entry=rel,
        )
    raise BuildError(
        f"target '{target.name}': don't know how to build '{suffix}' files; "
        "set `cmd` (and optionally `build`) in [targets]"
    )


def _custom_target(project: Project, target: Target) -> Built:
    if target.cmd is None:
        raise BuildError(f"target '{target.name}': `build` needs a `cmd` to run afterwards")
    if target.build:
        done = subprocess.run(
            target.build, shell=True, cwd=project.root, capture_output=True, text=True
        )
        if done.returncode != 0:
            raise BuildError(
                f"target '{target.name}': build command failed ({target.build})",
                log=(done.stdout + done.stderr).strip(),
            )
    watched: list[str] = [target.source] if target.source else []
    for pattern in target.watch:
        matches = glob.glob(str(project.root / pattern), recursive=True)
        watched.extend(_relative(project.root, Path(m)) for m in matches if Path(m).is_file())
    files = _hash_files(project.root, watched)
    argv = shlex.split(target.cmd)
    if argv and not os.path.isabs(argv[0]) and (project.root / argv[0]).is_file():
        argv[0] = str(project.root / argv[0])
    return Built(
        name=target.name,
        argv=argv,
        source_hash=sha256_json({"cmd": target.cmd, "build": target.build, "files": files}),
        files=files,
        build={"kind": "custom", "cmd": target.cmd, "build": target.build},
    )


def _compile(project: Project, target: Target, source: Path, variant: str) -> Built:
    is_c = source.suffix in C_EXTENSIONS
    if target.cxx:
        compiler = target.cxx
    elif is_c:
        compiler = os.environ.get("CC", "cc")
    else:
        compiler = project.cxx or os.environ.get("CXX", "c++")
    flags = list(target.flags if target.flags is not None else project.flags)
    if is_c:
        flags = [flag for flag in flags if not flag.startswith("-std=c++")]
    if variant == "sanitize":
        flags += project.sanitize_flags
    elif variant == "profile":
        flags += ["-g", "-fno-omit-frame-pointer"]
    identity = compiler_id(compiler)

    build_dir = project.store_dir / "build"
    deps_dir = build_dir / "deps"
    deps_dir.mkdir(parents=True, exist_ok=True)
    source_rel = _relative(project.root, source)
    deps_file = deps_dir / (sha256_json([str(source.resolve()), variant])[:24] + ".json")

    def key_for(deps: list[str]) -> tuple[str, dict[str, str]]:
        files = _hash_files(project.root, deps)
        return sha256_json({"compiler": identity, "flags": flags, "files": files}), files

    info = {"kind": "compiled", "compiler_cmd": compiler, "compiler": identity,
            "flags": flags, "variant": variant}

    known = [source_rel]
    if deps_file.is_file():
        try:
            known = json.loads(deps_file.read_text()) or [source_rel]
        except (OSError, ValueError):
            known = [source_rel]
    key, files = key_for(known)
    binary = build_dir / key[:20] / target.name
    if binary.is_file():
        return Built(
            target.name, [str(binary)], sha256_json(files), files, info, cached=True, entry=source_rel
        )

    scratch = build_dir / f"tmp-{os.getpid()}-{threading.get_ident()}"
    scratch.mkdir(parents=True, exist_ok=True)
    try:
        depfile = scratch / "deps.d"
        out = scratch / target.name
        command = [compiler, *flags, "-MMD", "-MF", str(depfile), "-o", str(out), source_rel]
        done = subprocess.run(command, cwd=project.root, capture_output=True, text=True)
        if done.returncode != 0:
            raise BuildError(
                f"target '{target.name}': compilation failed ({shlex.join(command[:1] + flags)} {source_rel})",
                log=done.stderr.strip(),
            )
        deps = [source_rel]
        if depfile.is_file():
            deps = [
                rel
                for d in parse_depfile(depfile.read_text())
                if _is_source_dep(rel := _relative(project.root, project.root / d))
            ]
            if source_rel not in deps:
                deps.insert(0, source_rel)
        key, files = key_for(deps)
        final_dir = build_dir / key[:20]
        final_dir.mkdir(parents=True, exist_ok=True)
        binary = final_dir / target.name
        os.replace(out, binary)
        deps_file.write_text(json.dumps(sorted(set(deps))))
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    return Built(
        target.name, [str(binary)], sha256_json(files), files, info, cached=False, entry=source_rel
    )
