from __future__ import annotations

import zipfile
from pathlib import Path

import pytest
from packaging.requirements import Requirement

import scripts.package_eb as package_eb


def test_runtime_is_standalone_and_local_install_includes_pinned_tests() -> None:
    def lines(path: Path) -> list[str]:
        return [
            line.strip() for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        ]

    runtime = [Requirement(line) for line in lines(package_eb.RUNTIME_REQUIREMENTS)]
    local = lines(Path("requirements.txt"))
    assert local[0] == f"-r {package_eb.RUNTIME_REQUIREMENTS}"
    test_dependencies = [Requirement(line) for line in local[1:]]
    runtime_names = {req.name.casefold() for req in runtime}
    test_names = {req.name.casefold() for req in test_dependencies}
    assert {"fastapi", "uvicorn", "httpx", "pyjwt"} <= runtime_names
    assert {"pytest", "httpx2"} <= test_names
    assert runtime_names.isdisjoint(test_names)
    for dependency in runtime + test_dependencies:
        pins = list(dependency.specifier)
        assert len(pins) == 1 and pins[0].operator == "==" and "*" not in pins[0].version, dependency


def test_direct_eb_upload_ignores_private_state() -> None:
    ignored = Path(".ebignore").read_text(encoding="utf-8").splitlines()
    assert "data/app/" in ignored
    assert "data/.job-snapshot-*/" in ignored


def _write_fixture_project(project_root):
    (project_root / "src" / "api").mkdir(parents=True)
    (project_root / "data" / "processed" / "jobs").mkdir(parents=True)
    (project_root / "frontend").mkdir()
    (project_root / "Procfile").write_text("web: uvicorn src.api.app:app\n", encoding="utf-8")
    (project_root / "requirements.txt").write_text("-r requirements-runtime.txt\npytest\n", encoding="utf-8")
    (project_root / "requirements-runtime.txt").write_text("fastapi\nuvicorn\n", encoding="utf-8")
    (project_root / "data" / "app").mkdir()
    (project_root / "data" / "app" / "state.sqlite").write_bytes(b"private")
    (project_root / "src" / "api" / "app.py").write_text("app = object()\n", encoding="utf-8")
    (project_root / "src" / "api" / "__pycache__").mkdir()
    (project_root / "src" / "api" / "__pycache__" / "app.pyc").write_bytes(b"cache")
    (project_root / "data" / "processed" / "jobs" / "job.json").write_text('{"job_id": "1"}\n', encoding="utf-8")
    (project_root / "frontend" / "package.json").write_text("{}\n", encoding="utf-8")


def test_build_source_bundle_contains_backend_files_without_parent_directory(tmp_path) -> None:
    _write_fixture_project(tmp_path)

    summary = package_eb.build_source_bundle(
        output_file=tmp_path / "outputs" / "backend.zip",
        project_root=tmp_path,
    )

    with zipfile.ZipFile(summary["output_file"]) as archive:
        names = set(archive.namelist())
        assert archive.read("requirements.txt").decode().splitlines() == ["fastapi", "uvicorn"]

    assert "Procfile" in names
    assert "requirements.txt" in names
    assert "requirements-runtime.txt" not in names
    assert not any(name.startswith("data/app/") for name in names)
    assert "src/api/app.py" in names
    assert "data/processed/jobs/job.json" in names
    assert "frontend/package.json" not in names
    assert "src/api/__pycache__/app.pyc" not in names
    assert all(not name.startswith("InternLens/") for name in names)


@pytest.mark.parametrize("published", [False, True])
def test_bundle_selects_one_corpus_and_preserves_runtime_path(tmp_path: Path, monkeypatch, published: bool) -> None:
    _write_fixture_project(tmp_path)
    acquired = tmp_path / "data/acquired"
    board = acquired / "jobs/ashby/example"
    board.mkdir(parents=True)
    (board / "new.json").write_text('{"job_id": "2"}', encoding="utf-8")
    if published:
        (acquired / "report.json").write_text("{}", encoding="utf-8")
    monkeypatch.setenv("INTERNLENS_JOBS_DIR", "data/app")

    summary = package_eb.build_source_bundle(output_file=Path("backend.zip"), project_root=tmp_path)
    expected = "ashby/example/new.json" if published else "job.json"
    with zipfile.ZipFile(summary["output_file"]) as archive:
        assert [name for name in archive.namelist() if name.startswith("data/")] == [f"data/processed/jobs/{expected}"]


def test_build_source_bundle_can_skip_bundled_jobs(tmp_path) -> None:
    _write_fixture_project(tmp_path)
    (tmp_path / "data/acquired/jobs").mkdir(parents=True)
    (tmp_path / "data/acquired/jobs/new.json").write_text("{}", encoding="utf-8")
    (tmp_path / "data/acquired/report.json").write_text("{}", encoding="utf-8")

    summary = package_eb.build_source_bundle(
        output_file=tmp_path / "outputs" / "backend.zip",
        project_root=tmp_path,
        include_jobs=False,
    )

    with zipfile.ZipFile(summary["output_file"]) as archive:
        names = set(archive.namelist())

    assert "src/api/app.py" in names
    assert not any(name.startswith("data/") for name in names)
    assert summary["include_jobs"] is False


def test_bundle_refuses_to_fall_back_to_development_dependencies(tmp_path) -> None:
    _write_fixture_project(tmp_path)
    (tmp_path / "requirements-runtime.txt").unlink()
    with pytest.raises(FileNotFoundError, match="requirements-runtime.txt"):
        package_eb.build_source_bundle(output_file=tmp_path / "backend.zip", project_root=tmp_path)


def test_build_source_bundle_requires_runtime_files(tmp_path) -> None:
    (tmp_path / "src" / "api").mkdir(parents=True)
    (tmp_path / "data" / "processed" / "jobs").mkdir(parents=True)
    (tmp_path / "requirements.txt").write_text("fastapi\n", encoding="utf-8")
    (tmp_path / "src" / "api" / "app.py").write_text("app = object()\n", encoding="utf-8")

    with pytest.raises(FileNotFoundError, match="Procfile"):
        package_eb.build_source_bundle(
            output_file=tmp_path / "outputs" / "backend.zip",
            project_root=tmp_path,
        )
