"""End-to-end tests on the bundled examples, through the real CLI and a real
compiler. Everything here is deterministic: the example solvers have no
randomness and no time-dependent behaviour."""

import json
import threading
import urllib.error
import urllib.request

import pytest
from conftest import needs_cxx

from algoflight import cli
from algoflight.config import load_project
from algoflight.dashboard import make_server
from algoflight.store import Store

pytestmark = needs_cxx


def run(capsys, project, *args, expect=0):
    """Invoke the CLI with --json and return the parsed result."""
    argv = list(args[:2]) if args[0] == "experiment" else [args[0]]
    rest = list(args[len(argv):])
    code = cli.main([*argv, "-C", str(project), "--json", *rest])
    out = capsys.readouterr().out
    assert code == expect, out
    return json.loads(out) if out.strip() else None


def test_correct_solution_passes_samples_and_generated_cases(capsys, example):
    project = example("window-sum")
    result = run(capsys, project, "test", "--seeds", "1-6")
    assert result["summary"]["failed"] == 0
    assert result["summary"]["cases"] == 6
    result = run(capsys, project, "test", "--files", "tests/*.in")
    assert result["summary"]["verdicts"] == {"AC": 2}


def test_stress_finds_shrinks_and_vaults_the_bug(capsys, example):
    project = example("window-sum")
    result = run(capsys, project, "stress", "buggy", "--seeds", "300", expect=1)
    failure = result["failure"]
    assert result["found"] and failure["verdict"] == "WA" and failure["classification"] == "wrong-answer"
    assert failure["input_bytes"] <= 12, failure["input"]
    n, k = map(int, failure["input"].split()[:2])
    assert k < n  # the bug needs a window narrower than the array
    assert failure["expected"] != failure["actual"]

    # the same input passes on the correct solution and fails on the buggy one
    assert run(capsys, project, "vault", "replay", "cx-001", "--target", "main")["still_fails"] is False
    assert run(capsys, project, "vault", "replay", "cx-001", expect=1)["still_fails"] is True

    promoted = run(capsys, project, "vault", "promote", "cx-001")
    assert promoted["covered_by_config"] and (project / "tests/regress/cx-001.in").is_file()
    assert run(capsys, project, "test", "buggy", "--files", "tests/**/*.in", expect=1)["summary"]["failed"] == 1
    assert run(capsys, project, "test", "main", "--files", "tests/**/*.in")["summary"]["failed"] == 0


def test_stress_passes_a_correct_solution(capsys, example):
    result = run(capsys, example("window-sum"), "stress", "main", "--seeds", "120")
    assert not result["found"] and result["tested"] == 120


def test_sanitizer_catches_out_of_bounds(capsys, example):
    project = example("window-sum")
    (project / "oob.cpp").write_text(
        "#include <cstdio>\n#include <vector>\nint main(){int n,k;std::scanf(\"%d %d\",&n,&k);"
        "std::vector<long long> a(n);for(auto&x:a)std::scanf(\"%lld\",&x);"
        "long long s=0;for(int i=0;i<=n;i++)s+=a[i];std::printf(\"%lld\\n\",s);}\n"
    )
    result = run(capsys, project, "test", "oob.cpp", "--files", "tests/*.in", "--sanitize", expect=1)
    details = " ".join(case["detail"] or "" for case in result["cases"])
    assert result["summary"]["verdicts"].get("RE") == 2 and "AddressSanitizer" in details


def test_benchmark_reports_the_faster_solution(capsys, example):
    result = run(capsys, example("window-sum"), "benchmark", "naive", "main", "--seeds", "1", "--runs", "6")
    comparison = result["comparisons"][0]
    assert comparison["verdict"] == "faster" and comparison["ratio"] < 0.7
    assert comparison["ci"][0] <= comparison["ratio"] <= comparison["ci"][1]


def test_experiment_loop_promotes_improvements_and_rejects_regressions(capsys, example):
    project = example("courier")
    first = run(capsys, project, "experiment", "evaluate", "v1", "-m", "baseline")
    assert first["status"] == "accepted" and first["parent"] is None and first["champion"] == "exp-001"

    run(capsys, project, "experiment", "new", "2-opt", "removes", "crossings")
    second = run(capsys, project, "experiment", "evaluate", "v2")
    assert second["hypothesis"] == "2-opt removes crossings"  # taken from `experiment new`
    assert second["status"] == "accepted" and second["parent"] == "exp-001"
    assert second["comparison"]["verdict"] == "improved"
    assert [c["status"] for c in second["gates"]["checks"]] == ["pass"] * 4
    assert second["source"]["diff"]["added"] > 0

    # going back to the weaker solver is a regression: recorded, rejected, champion unchanged
    third = run(capsys, project, "experiment", "evaluate", "v1", "-m", "undo 2-opt", expect=1)
    assert third["status"] == "rejected" and third["champion"] == "exp-002"

    # the same solver again: identical scores are held, not promoted
    fourth = run(capsys, project, "experiment", "evaluate", "v2", "-m", "no change")
    assert fourth["status"] == "pending" and fourth["gates"]["decision"] == "hold"

    listing = run(capsys, project, "experiment", "list")
    assert [e["status"] for e in listing["experiments"]] == ["accepted", "accepted", "rejected", "pending"]
    assert listing["champion"] == "exp-002" and listing["integrity"] == []

    # scores are deterministic, so the experiment reproduces exactly from its snapshot
    reproduced = run(capsys, project, "reproduce", "exp-002")
    assert reproduced["reproduced"] and reproduced["matched"] == 40

    # the holdout was consulted only for candidates that passed the other gates
    store = Store(project)
    assert [bool(r.get("holdout")) for r in store.load_all()] == [True, True, False, False]

    context = run(capsys, project, "context")
    assert "Current champion: exp-002" in context["text"] and "exp-003" in context["text"]
    assert context["tokens_method"].startswith("estimate")

    comparison = run(capsys, project, "compare", "exp-001", "exp-002")
    assert comparison["verdict"] == "improved" and comparison["wins"] == 40


def test_failed_correctness_cannot_be_overridden(capsys, example):
    project = example("courier")
    (project / "broken.cpp").write_text('#include <cstdio>\nint main(){std::puts("0");}\n')
    record = run(capsys, project, "experiment", "evaluate", "broken.cpp", "-m", "broken", expect=1)
    assert record["status"] == "rejected" and record["summary"]["failed"] == 40
    assert cli.main(["experiment", "accept", "-C", str(project), "exp-001"]) == 2
    assert "cannot be overridden" in capsys.readouterr().err


def test_changed_scorer_is_noticed(capsys, example):
    project = example("courier")
    run(capsys, project, "experiment", "evaluate", "v1", "-m", "baseline")
    scorer = project / "scorer.cpp"
    scorer.write_text(scorer.read_text().replace("std::llround(length)", "std::llround(length / 2)"))
    record = run(capsys, project, "experiment", "evaluate", "v2", "-m", "2-opt, with a quietly halved score")
    assert record["status"] == "pending"
    evaluation = next(c for c in record["gates"]["checks"] if c["name"] == "evaluation")
    assert evaluation["status"] == "hold" and "scorer program changed" in evaluation["detail"]


def test_tampered_record_is_detected(capsys, example):
    project = example("courier")
    run(capsys, project, "experiment", "evaluate", "v1", "-m", "baseline")
    record = project / ".algoflight/runs/exp-001.json"
    record.write_text(record.read_text().replace('"score_mean":', '"score_mean" :', 1))
    assert Store(project).verify() == [{"id": "exp-001", "problem": "record was modified after it was written"}]
    doctor = run(capsys, project, "doctor", expect=1)
    assert any(c["name"] == "integrity" and c["status"] == "fail" for c in doctor["checks"])


def test_capsule_exports_without_source_or_local_paths(capsys, example):
    project = example("courier")
    run(capsys, project, "experiment", "evaluate", "v1", "-m", "baseline")
    run(capsys, project, "experiment", "evaluate", "v2", "-m", "2-opt")
    for fmt in ("md", "html"):
        result = run(capsys, project, "capsule", "exp-002", "--format", fmt)
        text = (project / result["path"]).read_text()
        assert "exp-002" in text and "exp-001" in text
        assert str(project) not in text and "two_opt_sweep" not in text
    with_source = run(capsys, project, "capsule", "exp-002", "--format", "html", "--include-source", "-o", str(project / "c.html"))
    assert with_source["includes_source"] and "two_opt_sweep" in (project / "c.html").read_text()


def test_dashboard_is_read_only_and_local(capsys, example):
    project_dir = example("courier")
    run(capsys, project_dir, "experiment", "evaluate", "v1", "-m", "baseline")
    run(capsys, project_dir, "experiment", "evaluate", "v2", "-m", "2-opt")
    server = make_server(load_project(project_dir), port=8700)
    base = f"http://127.0.0.1:{server.server_address[1]}"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        def get(path, **headers):
            request = urllib.request.Request(base + path, headers=headers)
            with urllib.request.urlopen(request, timeout=10) as response:
                return response.status, response.read()

        state = json.loads(get("/api/state")[1])
        assert state["champion"] == "exp-002" and len(state["experiments"]) == 2
        assert json.loads(get("/api/experiment/exp-002")[1])["id"] == "exp-002"
        pairs = json.loads(get("/api/compare?a=exp-001&b=exp-002")[1])["pairs"]
        assert len(pairs) == 40
        for path in ("/", "/app.js", "/charts.js", "/app.css", "/logo.svg"):
            assert get(path)[0] == 200
        for path, kwargs in (("/api/experiment/..%2F..%2Fetc", {}), ("/../pyproject.toml", {}),
                             ("/api/state", {"Host": "evil.example"})):
            with pytest.raises(urllib.error.HTTPError) as error:
                get(path, **kwargs)
            assert error.value.code in (403, 404)
        with pytest.raises(urllib.error.HTTPError) as error:
            urllib.request.urlopen(urllib.request.Request(base + "/api/state", data=b"{}", method="POST"), timeout=10)
        assert error.value.code == 405
    finally:
        server.shutdown()
        server.server_close()


def test_forbidden_policy_refuses_when_an_agent_is_detected(capsys, example, monkeypatch):
    project = example("window-sum")
    config = project / "algoflight.toml"
    config.write_text(config.read_text().replace('ai_assistance = "unspecified"', 'ai_assistance = "forbidden"'))
    assert cli.main(["test", "-C", str(project), "--files", "tests/*.in"]) == 0  # a person at the keyboard
    capsys.readouterr()
    monkeypatch.setenv("ALGOFLIGHT_AGENT", "1")
    assert cli.main(["test", "-C", str(project), "--files", "tests/*.in"]) == 3
    assert "forbidden" in capsys.readouterr().err


def test_candidates_do_not_inherit_the_shell_environment(capsys, example, monkeypatch):
    project = example("window-sum")
    monkeypatch.setenv("SECRET_TOKEN", "hunter2")
    (project / "leak.cpp").write_text(
        '#include <cstdio>\n#include <cstdlib>\nint main(){std::puts(std::getenv("SECRET_TOKEN")?"leaked":"clean");}\n'
    )
    (project / "tests/env.in").write_text("1 1\n1\n")
    (project / "tests/env.ans").write_text("clean\n")
    assert run(capsys, project, "test", "leak.cpp", "--files", "tests/env.in")["summary"]["failed"] == 0


def test_init_and_doctor(capsys, tmp_path):
    assert cli.main(["init", str(tmp_path / "fresh")]) == 0
    assert (tmp_path / "fresh/algoflight.toml").is_file()
    assert cli.main(["init", str(tmp_path / "fresh")]) == 2  # refuses to overwrite
    capsys.readouterr()
    # the template names main.cpp, which does not exist yet: doctor says so
    report = run(capsys, tmp_path / "fresh", "doctor", expect=1)
    checks = {check["name"]: check for check in report["checks"]}
    assert {"python", "c++ compiler", "project", "compliance"} <= set(checks)
    assert checks["targets"]["status"] == "fail" and "main.cpp" in checks["targets"]["detail"]
    (tmp_path / "fresh/main.cpp").write_text("int main(){}\n")
    assert all(c["status"] != "fail" for c in run(capsys, tmp_path / "fresh", "doctor")["checks"])


def test_helpful_errors(capsys, tmp_path):
    assert cli.main(["tset"]) == 2
    assert "Did you mean `algoflight test`?" in capsys.readouterr().err
    assert cli.main(["compare", "-C", str(tmp_path)]) == 2
    assert "algoflight experiment evaluate" in capsys.readouterr().err
    (tmp_path / "algoflight.toml").write_text("[gates]\nmin_improvment = 0.1\n")
    assert cli.main(["test", "-C", str(tmp_path)]) == 2
    assert "unknown [gates] key(s): min_improvment" in capsys.readouterr().err
    (tmp_path / "algoflight.toml").write_text('[targets]\nmain = "main.cpp"\n[cases]\nfiles = "*.in"\n')
    (tmp_path / "main.cpp").write_text("int main(){ return x; }\n")
    (tmp_path / "a.in").write_text("1\n")
    assert cli.main(["test", "-C", str(tmp_path)]) == 2
    err = capsys.readouterr().err
    assert "compilation failed" in err and "main.cpp:1" in err  # the compiler's own message is shown
