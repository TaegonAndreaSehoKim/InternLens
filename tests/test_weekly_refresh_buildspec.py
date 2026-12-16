from pathlib import Path


def test_builds_install_test_dependencies_before_testing() -> None:
    for path in ("buildspec.yml", "buildspec.weekly-refresh.yml", ".github/workflows/python-tests.yml"):
        spec = Path(path).read_text(encoding="utf-8")
        assert spec.index("python -m pip install -r requirements.txt") < spec.index("python -m pip check")
        assert spec.index("python -m pip check") < spec.index("python -m pytest -q")
    refresh = Path(".github/workflows/refresh-job-corpus.yml").read_text(encoding="utf-8")
    assert "python -m pip install -r requirements-runtime.txt" in refresh


def test_push_buildspec_gates_deployment_on_tests_and_fresh_corpus() -> None:
    buildspec = Path("buildspec.yml").read_text(encoding="utf-8")
    commands = (
        "python -m pytest -q",
        'python scripts/refresh_job_corpus.py --timeout "${REFRESH_TIMEOUT_SECONDS:-180}"'
        ' --min-successful-sources 1 --max-failed-sources "${MAX_FAILED_SOURCES:-2}"'
        " --report-file outputs/corpus_refresh_report.json",
        'python scripts/check_corpus_health.py --min-active-jobs "${MIN_ACTIVE_JOBS:-1}"'
        " --output-file outputs/corpus_health.json",
        "python scripts/package_eb.py",
        "python -m zipfile -e outputs/internlens_eb_backend.zip eb-runtime",
    )

    positions = [buildspec.index(command) for command in commands]
    assert positions == sorted(positions)
    artifact_files = buildspec.split("artifacts:", 1)[1]
    assert "  base-directory: eb-runtime" in artifact_files
    assert "    - requirements.txt" in artifact_files
    assert "    - data/processed/jobs/**/*" in artifact_files
    assert "outputs/" not in artifact_files
    assert "data/raw/" not in artifact_files


def test_weekly_refresh_buildspec_refreshes_packages_and_deploys() -> None:
    buildspec = Path("buildspec.weekly-refresh.yml").read_text(encoding="utf-8")

    assert 'python scripts/refresh_job_corpus.py --timeout "${REFRESH_TIMEOUT_SECONDS:-180}"' in buildspec
    assert '--max-failed-sources "${MAX_FAILED_SOURCES:-2}"' in buildspec
    assert "--report-file outputs/corpus_refresh_report.json" in buildspec
    assert 'python scripts/check_corpus_health.py --min-active-jobs "${MIN_ACTIVE_JOBS:-1}"' in buildspec
    assert "--output-file outputs/corpus_health.json" in buildspec
    assert "python -m pytest -q" in buildspec
    assert "python scripts/package_eb.py --output-file outputs/internlens_eb_backend.zip" in buildspec
    assert "aws s3 cp outputs/internlens_eb_backend.zip" in buildspec
    assert "test -f outputs/internlens_eb_backend.zip" in buildspec
    assert "aws elasticbeanstalk create-application-version" in buildspec
    assert "aws elasticbeanstalk update-environment" in buildspec
    assert "aws elasticbeanstalk wait environment-updated" in buildspec
    assert 'test "${DEPLOYED_VERSION}" = "${VERSION_LABEL}"' in buildspec
    assert "outputs/corpus_refresh_report.json" in buildspec
    assert "outputs/corpus_health.json" in buildspec


def test_weekly_refresh_buildspec_requires_explicit_aws_targets() -> None:
    buildspec = Path("buildspec.weekly-refresh.yml").read_text(encoding="utf-8")

    assert "EB_APPLICATION_NAME:?" in buildspec
    assert "EB_ENVIRONMENT_NAME:?" in buildspec
    assert "EB_ARTIFACT_BUCKET:?" in buildspec
