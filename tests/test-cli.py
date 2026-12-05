import os
import subprocess
import sys

from flux.cli import main


def test_end_to_end_cli_without_key(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert main(["sample", "--output", str(tmp_path)]) == 0
    assert main(["analyze", str(tmp_path / "Synthetic industrial P&L.xlsx"), "--current", "2026-10",
                 "--prior", "2026-09", "--output", str(tmp_path / "results")]) == 0
    assert len(list((tmp_path / "results").glob("*"))) == 3


def test_rules_with_key_never_calls_api(tmp_path):
    assert main(["sample", "--output", str(tmp_path)]) == 0
    env = dict(os.environ, OPENAI_API_KEY="test-never-used", OPENAI_BASE_URL="https://invalid.example")
    proc = subprocess.run([sys.executable, "-m", "flux.cli", "analyze", str(tmp_path / "Synthetic industrial P&L.csv"),
                           "--current", "2026-10", "--prior", "2026-09", "--output", str(tmp_path / "result")],
                          env=env, capture_output=True, text=True, timeout=15)
    assert proc.returncode == 0
    assert "test-never-used" not in proc.stdout + proc.stderr


def test_invalid_file_is_readable_error(capsys):
    assert main(["analyze", "absent.csv", "--current", "2026-10", "--prior", "2026-09"]) == 2
    assert "Error:" in capsys.readouterr().err


def test_llm_failure_preserves_rules_export(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    main(["sample", "--output", str(tmp_path)])
    assert main(["analyze", str(tmp_path / "Synthetic industrial P&L.csv"), "--current", "2026-10",
                 "--prior", "2026-09", "--llm", "--output", str(tmp_path / "result")]) == 2
    assert (tmp_path / "result" / "Flux analysis.xlsx").exists()
