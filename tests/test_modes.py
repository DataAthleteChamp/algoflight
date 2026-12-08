"""End-to-end coverage of the modes the bundled examples do not use: Python
targets, a custom checker without answers, custom commands, time-outs,
crashes, memory limits, and manual decisions."""

import json

from conftest import needs_cxx

from algoflight import cli
from algoflight.store import Store
from algoflight.stress import simpler

pytestmark = needs_cxx

CONFIG = """\
[project]
name = "perm"
solution = "sol"

[targets]
sol = "sol.py"
bad = "bad.py"
gen = "gen.py"
checker = "checker.cpp"
slow = "slow.cpp"
crash = "crash.cpp"
hog = "hog.cpp"
shsol = { cmd = "sh sol.sh", watch = ["sol.sh", "sol.py"] }

[cases]
generator = "gen"
generator_args = ["{seed}", "{size}"]
seeds = "1-6"

[judge]
checker = "checker"
time_limit = 1.0
memory_limit_mb = 64
"""

FILES = {
    "algoflight.toml": CONFIG,
    # the task: print any permutation of 1..n
    "gen.py": "import random, sys\nseed, size = int(sys.argv[1]), int(sys.argv[2])\n"
              "random.seed(seed * 1000 + size)\nprint(random.randint(1, max(1, size * 5)))\n",
    "sol.py": "n = int(input())\nprint(*range(n, 0, -1))\n",
    "bad.py": "n = int(input())\nout = list(range(1, n + 1))\nif n >= 7: out[-1] = 1\nprint(*out)\n",
    "sol.sh": "python3 sol.py\n",
    "checker.cpp": """#include <cstdio>
#include <vector>
int main(int argc, char **argv) {
    if (argc < 3) return 2;
    FILE *in = fopen(argv[1], "r"), *out = fopen(argv[2], "r");
    int n; if (!in || !out || fscanf(in, "%d", &n) != 1) return 2;
    std::vector<char> seen(n + 1, 0);
    for (int i = 0; i < n; i++) {
        int v; if (fscanf(out, "%d", &v) != 1) { fprintf(stderr, "expected %d numbers, got %d\\n", n, i); return 1; }
        if (v < 1 || v > n || seen[v]) { fprintf(stderr, "%d is repeated or out of range\\n", v); return 1; }
        seen[v] = 1;
    }
    return 0;
}
""",
    "slow.cpp": "int main(){volatile unsigned long x=0;for(;;)x=x+1;}\n",
    "crash.cpp": "#include <cstdlib>\nint main(){std::abort();}\n",
    "hog.cpp": "#include <cstdio>\n#include <vector>\nint main(){int n;if(scanf(\"%d\",&n)!=1)return 1;"
               "std::vector<char> v(300u<<20,1);long s=0;for(size_t i=0;i<v.size();i+=4096)s+=v[i];"
               "for(int i=n;i>=1;i--)printf(\"%d \",i);printf(\"\\n\");return s==0;}\n",
}


def make(tmp_path):
    for name, text in FILES.items():
        (tmp_path / name).write_text(text)
    return tmp_path


def run(capsys, project, *args, expect=0):
    head = list(args[:2]) if args[0] == "experiment" else [args[0]]
    code = cli.main([*head, "-C", str(project), "--json", *args[len(head):]])
    out = capsys.readouterr().out
    assert code == expect, out
    return json.loads(out) if out.strip() else None


def test_python_target_with_custom_checker(capsys, tmp_path):
    project = make(tmp_path)
    assert run(capsys, project, "test")["summary"]["verdicts"] == {"AC": 6}
    assert run(capsys, project, "test", "shsol")["summary"]["verdicts"] == {"AC": 6}  # custom command
    bad = run(capsys, project, "test", "bad", expect=1)
    assert bad["summary"]["verdicts"].get("WA", 0) >= 1
    assert "repeated or out of range" in next(c["detail"] for c in bad["cases"] if c["verdict"] == "WA")


def test_timeouts_crashes_and_memory_limits_are_classified(capsys, tmp_path):
    project = make(tmp_path)
    slow = run(capsys, project, "test", "slow", "--seeds", "1-2", expect=1)
    assert slow["summary"]["verdicts"] == {"TLE": 2}
    assert all(1.0 < case["wall_s"] < 3.0 for case in slow["cases"])  # killed soon after the limit
    crash = run(capsys, project, "test", "crash", "--seeds", "1-2", expect=1)
    assert crash["summary"]["verdicts"] == {"RE": 2} and "SIGABRT" in crash["cases"][0]["detail"]
    hog = run(capsys, project, "test", "hog", "--seeds", "1-2", expect=1)
    assert hog["summary"]["verdicts"] == {"MLE": 2} and hog["summary"]["rss_max_kb"] > 250 * 1024


def test_stress_with_checker_only_finds_a_small_failing_input(capsys, tmp_path):
    project = make(tmp_path)
    result = run(capsys, project, "stress", "bad", "--seeds", "300", expect=1)
    failure = result["failure"]
    assert result["mode"] == "checker" and failure["verdict"] == "WA"
    assert 7 <= int(failure["input"]) <= 10  # the bug needs n >= 7; size descent keeps n small
    assert failure["expected"] is None  # no reference solution, so nothing to show


def test_manual_decisions_and_champion_handover(capsys, tmp_path):
    project = make(tmp_path)
    assert run(capsys, project, "experiment", "evaluate", "-m", "reverse order")["status"] == "accepted"
    held = run(capsys, project, "experiment", "evaluate", "shsol", "-m", "same, via a wrapper")
    assert held["status"] == "pending" and held["champion"] == "exp-001"
    assert run(capsys, project, "experiment", "accept", "exp-002", "-m", "fine")["champion"] == "exp-002"
    # rejecting the champion hands the title back to the previous one
    assert run(capsys, project, "experiment", "reject", "exp-002", "-m", "second thoughts")["champion"] == "exp-001"
    listing = run(capsys, project, "experiment", "list")
    assert [(e["id"], e["status"], e["champion"]) for e in listing["experiments"]] == [
        ("exp-001", "accepted", True), ("exp-002", "rejected", False)]
    # and accepting it again restores it
    assert run(capsys, project, "experiment", "accept", "exp-002")["champion"] == "exp-002"
    assert Store(project).state()["lineage"] == ["exp-001", "exp-002"]
    # pass/fail projects reproduce too, including the custom-command target
    assert run(capsys, project, "reproduce", "exp-001")["reproduced"]
    assert run(capsys, project, "reproduce", "exp-002")["reproduced"]
    assert run(capsys, project, "compare", "exp-001", "exp-002", "--fail-on-regression")["verdict"] == "identical"


def test_regression_exit_code_and_capsule_of_a_failure(capsys, tmp_path):
    project = make(tmp_path)
    run(capsys, project, "experiment", "evaluate", "-m", "reverse order")
    broken = run(capsys, project, "experiment", "evaluate", "bad", "-m", "broken on purpose", expect=1)
    assert broken["status"] == "rejected" and broken["champion"] == "exp-001"
    assert run(capsys, project, "compare", "exp-001", "exp-002", "--fail-on-regression", expect=1)["verdict"] == "regressed"
    capsule = run(capsys, project, "capsule", "exp-002", "--format", "md")
    text = (project / capsule["path"]).read_text()
    assert "Verdict: regressed" in text and "rejected" in text


def test_shortlex_order():
    assert simpler(b"7\n", b"9\n") and simpler(b"9\n", b"10\n")
    assert not simpler(b"9\n", b"9\n") and not simpler(b"10\n", b"9\n")
