from unittest.mock import Mock

import pytest

from scripts import run_demo


@pytest.fixture
def demo_processes(monkeypatch, tmp_path):
    vite = tmp_path / "node_modules/vite/bin/vite.js"
    vite.parent.mkdir(parents=True)
    vite.touch()
    monkeypatch.setattr(run_demo, "FRONTEND", tmp_path)
    monkeypatch.setattr(run_demo.shutil, "which", lambda executable: "node")
    monkeypatch.setattr(run_demo.sys, "path", run_demo.sys.path.copy())
    monkeypatch.setattr(run_demo, "os", Mock(environ={}))
    monkeypatch.setattr(run_demo.uvicorn, "Server", Mock())
    monkeypatch.setattr(run_demo.threading, "Thread", Mock())
    monkeypatch.setattr(run_demo.httpx, "get", Mock())
    monkeypatch.setattr(run_demo.subprocess, "Popen", Mock())
    run_demo.subprocess.Popen.return_value.poll.side_effect = KeyboardInterrupt
    return run_demo.subprocess.Popen


@pytest.mark.parametrize("demo,api_port,ui_port,corpus,live", [
    (run_demo.SAMPLE, 8017, 5178, "data/sample_jobs", "false"),
    (run_demo.LIVE, 8018, 5180, "data/acquired/jobs", "true"),
])
def test_demo_isolates_jobs_ports_and_profiles(demo_processes, tmp_path, demo, api_port, ui_port, corpus, live):
    with pytest.raises(KeyboardInterrupt):
        run_demo.run_demo(tmp_path, demo)
    api_url = f"http://127.0.0.1:{api_port}"
    assert run_demo.uvicorn.Server.call_args.args[0].port == api_port
    assert run_demo.httpx.get.call_args.args == (f"{api_url}/ready",)
    args = demo_processes.call_args.args[0]
    assert args[args.index("--port") + 1] == str(ui_port)
    env = demo_processes.call_args.kwargs["env"]
    assert env["INTERNLENS_JOBS_DIR"] == corpus
    assert env["INTERNLENS_DB_PATH"] == str(tmp_path / "demo.sqlite3")
    assert env["INTERNLENS_CORS_ORIGINS"] == f"http://127.0.0.1:{ui_port},http://localhost:{ui_port}"
    assert env["VITE_API_BASE_URL"] == api_url
    assert env["VITE_SAMPLE_MODE"] == "true"
    assert env["VITE_LIVE_MODE"] == live
    demo_processes.return_value.stdin.close.assert_called_once()


def test_live_demo_requires_a_current_corpus(demo_processes, tmp_path):
    run_demo.httpx.get.return_value.status_code = 503
    with pytest.raises(RuntimeError, match="Refresh .*data/acquired/jobs"):
        run_demo.run_demo(tmp_path, run_demo.LIVE)
    demo_processes.assert_not_called()
