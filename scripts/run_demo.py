"""Run InternLens with a temporary profile database and sample or live jobs."""

from __future__ import annotations

import argparse
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import httpx
import uvicorn


ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
HOST = "127.0.0.1"


@dataclass(frozen=True)
class Demo:
    api_port: int
    ui_port: int
    jobs_dir: str
    live: bool = False

    @property
    def api_url(self) -> str:
        return f"http://{HOST}:{self.api_port}"


SAMPLE = Demo(8017, 5178, "data/sample_jobs")
LIVE = Demo(8018, 5180, "data/acquired/jobs", live=True)


def start_frontend(node: str, demo: Demo) -> subprocess.Popen:
    # Run Node directly, without npm or a shell. The stdin pipe also closes
    # when Windows forcibly stops Python and skips the normal cleanup path.
    bootstrap = """
        process.stdin.resume().once('end', () => process.exit(0));
        import('./node_modules/vite/bin/vite.js');
    """
    return subprocess.Popen(
        [node, "-e", bootstrap, "vite", "--host", HOST, "--port", str(demo.ui_port), "--strictPort"],
        cwd=FRONTEND,
        stdin=subprocess.PIPE,
        env={
            **os.environ,
            "VITE_AUTH_MODE": "dev",
            "VITE_API_BASE_URL": demo.api_url,
            # Both demos offer Fill example and keep drafts out of local storage.
            "VITE_SAMPLE_MODE": "true",
            "VITE_LIVE_MODE": "true" if demo.live else "false",
        },
    )


def run_demo(directory: Path, demo: Demo = SAMPLE) -> None:
    node = shutil.which("node")
    if not node or not (FRONTEND / "node_modules/vite/bin/vite.js").is_file():
        raise RuntimeError("Install Node.js and run npm ci in frontend before starting the demo.")

    # Configure the corpus before importing the API's request models.
    sys.path.insert(0, str(ROOT))
    os.environ.update(
        INTERNLENS_AUTH_MODE="dev",
        INTERNLENS_DB_PATH=str(directory / "demo.sqlite3"),
        INTERNLENS_JOBS_DIR=demo.jobs_dir,
        INTERNLENS_CORS_ORIGINS=f"http://{HOST}:{demo.ui_port},http://localhost:{demo.ui_port}",
    )
    server = uvicorn.Server(uvicorn.Config(
        "src.api.app:app", host=HOST, port=demo.api_port, timeout_graceful_shutdown=3,
    ))
    api = threading.Thread(target=server.run, daemon=True)
    frontend = None
    api.start()
    try:
        deadline = time.monotonic() + 30
        while not server.started:
            if not api.is_alive() or time.monotonic() >= deadline:
                raise RuntimeError(f"API failed to start at {demo.api_url}. Check the port and API logs.")
            time.sleep(0.1)
        readiness = httpx.get(f"{demo.api_url}/ready", trust_env=False, timeout=15)
        if demo.live and readiness.status_code == 503:
            raise RuntimeError(f"Refresh the job listings in {demo.jobs_dir} before starting the live demo.")
        readiness.raise_for_status()
        frontend = start_frontend(node, demo)
        print(f"Using {demo.jobs_dir}. Demo profiles and actions are temporary. Press Ctrl+C to stop.", flush=True)
        while api.is_alive():
            if frontend.poll() is not None:
                raise RuntimeError(f"Vite stopped. Check port {demo.ui_port} and the frontend logs.")
            api.join(timeout=0.25)
        raise RuntimeError("The demo API stopped unexpectedly.")
    finally:
        server.should_exit = True
        if frontend is not None:
            frontend.stdin.close()
            try:
                frontend.wait(timeout=3)
            except subprocess.TimeoutExpired:
                frontend.kill()
                frontend.wait()
        api.join(timeout=5)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help=f"Use collected jobs in {LIVE.jobs_dir} on port {LIVE.ui_port}.")
    parser.add_argument("--v4", action="store_true", help="Start new demo profiles with V4 matching enabled.")
    args = parser.parse_args()
    if args.v4:
        os.environ["VITE_RANKING_V4"] = "true"
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, signal.default_int_handler)
    try:
        with tempfile.TemporaryDirectory(prefix="internlens-demo-") as directory:
            run_demo(Path(directory), LIVE if args.live else SAMPLE)
    except KeyboardInterrupt:
        pass
    except (RuntimeError, OSError, httpx.HTTPError) as error:
        sys.exit(f"Demo failed: {error}")
