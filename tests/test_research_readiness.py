"""Test readiness failure reporting without any network or live credentials."""
import io
import json
import runpy
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

import pytest


@pytest.mark.parametrize("http_status, message, expected_code", [
    (502, "All upstream paths failed: ide: Trae upstream error 4011: rate limit", "4011"),
    (429, "Too many requests", "unknown"),
])
def test_limit_stops_remaining_probes(tmp_path, monkeypatch, capsys, http_status, message, expected_code):
    key_file = tmp_path / "fake-key"
    key_file.write_text("test-only-not-a-live-key")
    monkeypatch.setenv("TRAE_KEY_FILE", str(key_file))
    error = HTTPError(
        "http://test.invalid", http_status, "test", {},
        io.BytesIO(json.dumps({"error": {"message": message}}).encode()),
    )
    script = Path(__file__).resolve().parents[1] / "scripts" / "check_research_clean.py"
    with patch("urllib.request.urlopen", side_effect=error) as request:
        with pytest.raises(SystemExit) as exited:
            runpy.run_path(str(script), run_name="__main__")
    assert exited.value.code == 1
    assert request.call_count == 1
    output = capsys.readouterr().out
    assert f"http_status {http_status} upstream_code {expected_code}" in output
    assert "UPSTREAM_LIMIT_REPORTED" in output
    assert "NOT_READY" in output
    assert "test-only-not-a-live-key" not in output
