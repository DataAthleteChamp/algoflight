import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from algoflight.build import parse_depfile
from algoflight.compare import compare_records, eval_differences
from algoflight.config import ConfigError, parse_seeds
from algoflight.context import estimate_tokens, parse_frontmatter
from algoflight.evaluate import failure_detail, fill_generator_args, parse_score, tokens_equal
from algoflight.profile import parse_perf_script, parse_sample_output, tidy, to_tree, top_functions
from algoflight.runner import ExecResult, execute
from algoflight.shrink import shrink_input


def test_parse_seeds():
    assert parse_seeds("1-4") == [1, 2, 3, 4]
    assert parse_seeds("3") == [1, 2, 3]
    assert parse_seeds("1,2,5-7,2") == [1, 2, 5, 6, 7]
    for bad in ("", "a-b", "5-1", "1,,2"):
        with pytest.raises(ConfigError):
            parse_seeds(bad)


def test_parse_depfile_handles_continuations_and_escaped_spaces():
    text = "out/main: main.cpp include/a.h \\\n  my\\ lib/b.hpp \\\n /usr/x.h\n"
    assert parse_depfile(text) == ["main.cpp", "include/a.h", "my lib/b.hpp", "/usr/x.h"]


def test_tokens_equal():
    assert tokens_equal(b"1 2\n3\n", b"1  2 3")[0]
    same, why = tokens_equal(b"1 2 4", b"1 2 3")
    assert not same and "token 3" in why
    assert not tokens_equal(b"1 2", b"1 2 3")[0]
    assert tokens_equal(b"0.3000001", b"0.3", tol=1e-6)[0]
    assert not tokens_equal(b"0.31", b"0.3", tol=1e-6)[0]
    assert not tokens_equal(b"nan", b"0.3", tol=1e-6)[0]


def test_parse_score():
    assert parse_score("Score = 1234\n") == 1234
    assert parse_score("valid\n42.5\n") == 42.5
    assert parse_score("", "debug\nScore: -3e2\n") == -300
    assert parse_score("steps 10 cost 99\n") == 99
    assert parse_score("no numbers here\n") is None
    assert parse_score("Score = inf\n") is None


def test_generator_args():
    assert fill_generator_args(["{seed}", "--n={size}", "x"], 7, 30) == ["7", "--n=30", "x"]


# shrinking


def _valid(data: bytes) -> bool:
    """n on the first line, then exactly n integers on the second."""
    lines = data.decode().split("\n")
    if len(lines) < 2:
        return False
    try:
        n = int(lines[0])
        values = [int(tok) for tok in lines[1].split()]
    except ValueError:
        return False
    return n >= 1 and len(values) == n and not "".join(lines[2:]).strip()


def test_shrink_finds_the_minimal_counted_input():
    # "fails" whenever a value above 50 is present
    def interesting(data: bytes) -> bool:
        return _valid(data) and any(int(tok) > 50 for tok in data.decode().split("\n")[1].split())

    start = b"8\n3 99 14 7 60 2 51 9\n"
    smallest, info = shrink_input(start, interesting, time_budget=10)
    assert smallest == b"1\n51\n"
    assert info["to_bytes"] < info["from_bytes"]


def test_shrink_leaves_input_alone_when_nothing_smaller_fails():
    data = b"1\n7\n"
    assert shrink_input(data, lambda d: d == data, time_budget=5)[0] == data


@given(st.lists(st.integers(-99, 99), min_size=1, max_size=12), st.integers(-99, 99))
@settings(max_examples=40, deadline=None)
def test_shrink_result_is_valid_still_failing_and_no_larger(values, needle):
    values = values + [needle]
    data = f"{len(values)}\n{' '.join(map(str, values))}\n".encode()

    def interesting(candidate: bytes) -> bool:
        return _valid(candidate) and needle in [int(t) for t in candidate.decode().split("\n")[1].split()]

    smallest, _ = shrink_input(data, interesting, time_budget=5)
    assert interesting(smallest)
    assert len(smallest) <= len(data)


# profiles

SAMPLE = """\
Analysis of sampling demo (pid 1) every 1 millisecond
Call graph:
    10 Thread_1   DispatchQueue_1: com.apple.main-thread  (serial)
      10 start  (in dyld) + 6652  [0x19f504d7c]
        9 main  (in demo) + 24  [0x1]  demo.cpp:6
        ! 6 work(int)  (in demo) + 52  [0x2]  demo.cpp:4
        ! : 4 sin  (in libsystem_m.dylib) + 312  [0x3]
        ! : 1 ???  (in libsystem_m.dylib)  load address 0x2 + 0x1  [0x4]
        ! 3 other(int)  (in demo) + 10  [0x5]
        1 _dyld_start  (in dyld) + 0  [0x6]

Total number in stack (recursive counted multiple, when >=5):
"""


def test_parse_sample_output_folds_the_call_graph():
    folded = tidy(parse_sample_output(SAMPLE))
    assert folded[("main", "work(int)", "sin")] == 4
    assert folded[("main", "work(int)", "[libsystem_m.dylib]")] == 1
    assert folded[("main", "work(int)")] == 1  # self time of work
    assert folded[("main", "other(int)")] == 3
    assert sum(folded.values()) == 9  # loader frames outside main are dropped
    top = top_functions(folded)
    assert top["self"][0]["function"] == "sin"
    assert to_tree(folded)["v"] == 9


PERF = """\
demo 1234 100.0: 1000 cycles:
\t    aaaa inner+0x10 (/tmp/demo)
\t    bbbb outer+0x20 (/tmp/demo)
\t    cccc main+0x30 (/tmp/demo)

demo 1234 100.1: 1000 cycles:
\t    dddd [unknown] (/usr/lib/libm.so.6)
\t    bbbb outer+0x24 (/tmp/demo)
\t    cccc main+0x30 (/tmp/demo)
"""


def test_parse_perf_script():
    folded = parse_perf_script(PERF)
    assert folded[("main", "outer", "inner")] == 1
    assert folded[("main", "outer", "[libm.so.6]")] == 1


# comparison


def _run(run_id, scores, fingerprint="f", verdicts=None, objective="minimize"):
    cases = [
        {"case": f"s{i}", "score": score, "verdict": (verdicts or {}).get(i, "AC"), "wall_s": 0.01}
        for i, score in enumerate(scores)
    ]
    return {
        "id": run_id, "target": "t", "cases": cases,
        "eval": {"fingerprint": fingerprint, "objective": objective, "judge": {"mode": "score"},
                 "cases": {"seeds": [[i, 100] for i in range(len(scores))], "files": {}, "generator": "g", "generator_args": ["{seed}"]}},
    }


def test_compare_detects_improvement_regression_and_noise():
    base = _run("exp-001", [100 + i for i in range(20)])
    better = _run("exp-002", [(100 + i) * 0.97 for i in range(20)])
    worse = _run("exp-003", [(100 + i) * 1.05 for i in range(20)])
    noisy = _run("exp-004", [(100 + i) * (1.01 if i % 2 else 0.99) for i in range(20)])
    assert compare_records(base, better)["verdict"] == "improved"
    assert compare_records(base, worse)["verdict"] == "regressed"
    assert compare_records(base, noisy)["verdict"] == "inconclusive"
    assert compare_records(base, base)["verdict"] == "identical"
    # for a maximised score the same numbers mean the opposite
    assert compare_records(_run("a", [100.0] * 20, objective="maximize"),
                           _run("b", [97.0 + i * 0.01 for i in range(20)], objective="maximize"))["verdict"] == "regressed"


def test_compare_puts_correctness_before_score():
    base = _run("exp-001", [100.0] * 20)
    broken = _run("exp-002", [50.0] * 20, verdicts={3: "WA"})
    result = compare_records(base, broken)
    assert result["verdict"] == "regressed" and result["broken"] == 1 and result["newly_failing"] == ["s3"]


def test_compare_needs_enough_pairs():
    assert compare_records(_run("a", [100.0] * 4), _run("b", [90.0] * 4))["verdict"] == "inconclusive"


def test_evaluation_changes_are_detected_but_added_cases_are_fine():
    base = _run("exp-001", [1.0] * 6)
    other_scorer = _run("exp-002", [1.0] * 6, fingerprint="g")
    other_scorer["eval"]["judge"]["scorer"] = "changed"
    assert not compare_records(base, other_scorer)["comparable"]
    assert "scorer program changed" in eval_differences(base, other_scorer)
    more_cases = _run("exp-003", [1.0] * 8, fingerprint="h")
    assert eval_differences(base, more_cases) == []
    fewer_cases = _run("exp-004", [1.0] * 5, fingerprint="i")
    assert eval_differences(base, fewer_cases)


def test_frontmatter_and_token_estimate():
    meta = parse_frontmatter("---\nname: demo-skill\ndescription: Does a thing.\n  Use when needed.\n---\nbody\n")
    assert meta == {"name": "demo-skill", "description": "Does a thing. Use when needed."}
    assert estimate_tokens("abcd" * 10) == 10


# failure details


def _crash(stderr: str) -> ExecResult:
    return ExecResult("nonzero", 1, None, 0.01, 0.01, 1000, stderr)


def test_failure_detail_prefers_the_sanitizer_summary():
    gcc_style = (
        "==3261==ERROR: AddressSanitizer: heap-buffer-overflow on address 0x602 at pc 0x55\n"
        "READ of size 8 at 0x602 thread T0\n    #0 0x55 in main oob.cpp:1\n"
        "SUMMARY: AddressSanitizer: heap-buffer-overflow oob.cpp:1 in main\n"
        "Shadow bytes around the buggy address:\n" + "  0x0c04: fa fa fd fd\n" * 40 + "==3261==ABORTING\n"
    )
    assert failure_detail(_crash(gcc_style)) == (
        "exit code 1: AddressSanitizer: heap-buffer-overflow oob.cpp:1 in main"
    )
    no_summary = "==1==ERROR: AddressSanitizer: stack-overflow on address 0x7f\n==1==ABORTING\n"
    assert "AddressSanitizer: stack-overflow" in failure_detail(_crash(no_summary))
    ubsan = "x.cpp:3:9: runtime error: signed integer overflow: 2147483647 + 1 cannot be represented\n"
    assert "runtime error: signed integer overflow" in failure_detail(_crash(ubsan))
    assert failure_detail(_crash("something else\nlast line\n")) == "exit code 1: last line"
    assert failure_detail(_crash("")) == "exit code 1"


def test_long_stderr_keeps_its_first_and_last_lines():
    script = (
        "import sys\n"
        "sys.stderr.write('FIRST LINE: the actual error\\n')\n"
        "sys.stderr.write('filler line of noise\\n' * 2000)\n"
        "sys.stderr.write('LAST LINE: aborting\\n')\n"
        "sys.exit(3)\n"
    )
    result = execute(["python3", "-c", script], timeout=30)
    assert result.status == "nonzero" and result.returncode == 3
    assert result.stderr.startswith("FIRST LINE: the actual error")
    assert result.stderr.rstrip().endswith("LAST LINE: aborting")
    assert "bytes of stderr omitted" in result.stderr and len(result.stderr) < 4200
