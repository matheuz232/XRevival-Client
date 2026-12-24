import os
import tempfile
from unittest.mock import patch

from launcher import bootstrap


def test_run_returns_zero_when_launcher_opens():
    assert bootstrap.run(lambda: None, lambda _message: None) == 0


def test_run_reports_and_logs_silent_pythonw_startup_failures():
    messages = []
    with tempfile.TemporaryDirectory() as folder:
        log_path = os.path.join(folder, "startup.log")
        with patch.object(bootstrap, "_write_failure", lambda details: _write_test_log(log_path, details)):
            result = bootstrap.run(lambda: (_ for _ in ()).throw(RuntimeError("missing embedded dependency")), messages.append)

        assert result == 1
        assert len(messages) == 1
        assert "missing embedded dependency" in messages[0]
        with open(log_path, encoding="utf-8") as stream:
            details = stream.read()
        assert "RuntimeError" in details
        assert "missing embedded dependency" in details


def _write_test_log(path, details):
    with open(path, "a", encoding="utf-8") as stream:
        stream.write(details)
    return path
