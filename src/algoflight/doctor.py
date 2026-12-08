"""`algoflight doctor`: is this machine and this project ready to measure?"""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from . import __version__, stats
from .build import compiler_id
from .config import Project
from .errors import BuildError
from .profile import available_profiler
from .provenance import detected_agent, git_info, machine_info
from .runner import execute
from .store import Store

_HELLO = "#include <cstdio>\nint main(){int a[2]={1,2};std::printf(\"%d\\n\",a[0]+a[1]);return 0;}\n"


def _check(name: str, status: str, detail: str) -> dict:
    return {"name": name, "status": status, "detail": detail}


def doctor(project: Project) -> dict:
    checks = []
    version = platform.python_version()
    ok = sys.version_info >= (3, 11)
    checks.append(_check("python", "pass" if ok else "fail", f"{version}" + ("" if ok else " (3.11 or newer is required)")))
    machine = machine_info()
    checks.append(_check("machine", "pass", f"{machine['cpu']} · {machine['cores']} cores · {machine['os']} {machine['arch']}"))

    compiler = project.cxx or os.environ.get("CXX", "c++")
    binary = None
    with tempfile.TemporaryDirectory() as tmp:
        try:
            identity = compiler_id(compiler)
            source = Path(tmp) / "hello.cpp"
            source.write_text(_HELLO)
            binary = Path(tmp) / "hello"
            flags = [flag for flag in project.flags]
            done = subprocess.run([compiler, *flags, "-o", str(binary), str(source)], capture_output=True, text=True)
            if done.returncode != 0:
                checks.append(_check("c++ compiler", "fail", f"{identity}: cannot compile with {' '.join(flags)}: {done.stderr.strip()[:200]}"))
                binary = None
            else:
                checks.append(_check("c++ compiler", "pass", f"{identity}  ({compiler} {' '.join(flags)})"))
                sanitized = Path(tmp) / "hello-san"
                done = subprocess.run([compiler, *flags, *project.sanitize_flags, "-o", str(sanitized), str(source)],
                                      capture_output=True, text=True)
                works = done.returncode == 0 and execute([str(sanitized)], timeout=30).ok
                checks.append(_check("sanitizers", "pass" if works else "hold",
                                     "AddressSanitizer + UBSan build and run" if works
                                     else "sanitizer build failed: `--sanitize` will not work here"))
        except BuildError as exc:
            checks.append(_check("c++ compiler", "fail", str(exc)))

        if binary is not None:
            walls = [execute([str(binary)], timeout=30).wall_s for _ in range(30)][5:]
            summary = stats.summarize(walls)
            noisy = summary["cv"] > 0.25
            checks.append(_check(
                "timing", "hold" if noisy else "pass",
                f"process start-to-exit floor {summary['median'] * 1e3:.2f} ms, spread {summary['cv'] * 100:.0f}%"
                + (" (noisy: close other programs before benchmarking)" if noisy else ""),
            ))

    profiler = available_profiler()
    checks.append(_check("profiler", "pass" if profiler else "hold",
                         f"{profiler} found" if profiler else "none found (`sample` on macOS, `perf` on Linux)"))
    checks.append(_check("git", "pass" if shutil.which("git") else "hold",
                         "available" if shutil.which("git") else "not found: experiments will not record a commit"))

    if project.has_config:
        checks.append(_check("project", "pass",
                             f"{project.name}: {len(project.targets)} target(s), judge mode '{project.effective_mode()}', "
                             f"objective '{project.objective}'"))
        git = git_info(project.root)
        if git is None:
            checks.append(_check("repository", "hold", "the project is not in a git repository: commits will not be recorded"))
        missing = [t.source for t in project.targets.values()
                   if t.source and not (project.root / t.source).is_file() and not os.path.isabs(t.source)]
        if missing:
            checks.append(_check("targets", "fail", f"source file(s) not found: {', '.join(missing)}"))
    else:
        checks.append(_check("project", "hold", f"no algoflight.toml found above {project.root} (`algoflight init`)"))

    store = Store(project.root)
    ids = store.run_ids()
    problems = store.verify() if ids else []
    if problems:
        checks.append(_check("integrity", "fail",
                             "; ".join(f"{p['id']}: {p['problem']}" for p in problems[:5])))
    elif ids:
        checks.append(_check("integrity", "pass", f"{len(ids)} experiment record(s) match their journaled hashes"))

    policy = project.ai_policy()
    agent = detected_agent()
    detail = f"ai_assistance = \"{policy}\""
    if agent:
        detail += f"; an AI agent environment was detected ({agent})"
    status = "fail" if (policy == "forbidden" and agent) else ("hold" if policy == "unspecified" else "pass")
    if policy == "unspecified":
        detail += ": state it in [compliance] once you know the rules that apply"
    checks.append(_check("compliance", status, detail))
    return {"version": __version__, "checks": checks}
