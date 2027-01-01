"""Scripts inside the CI and release workflows run for real (#1459).

Each test pulls a ``run:`` or ``github-script`` body out of the workflow and executes it
with bash or node: the ``ci.yml`` matrix script, the ``dependabot-blocked-label.yml``
steps (with a fake ``gh`` on ``PATH``).
Structural tests cover the pins and the SBOM step.

Reads only ``.github/``, ``pyproject.toml`` and scratch directories, so it ships downstream.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"

BASH = shutil.which("bash")
NODE = shutil.which("node")
posix_only = pytest.mark.skipif(
    sys.platform == "win32" or BASH is None,
    reason="runs the workflow's bash script with a POSIX shell and fake executables",
)


def _workflow(name: str) -> dict[Any, Any]:
    data: dict[Any, Any] = yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))
    return data


def _step(workflow: str, job: str, name: str) -> dict[str, Any]:
    steps: list[dict[str, Any]] = _workflow(workflow)["jobs"][job]["steps"]
    return next(s for s in steps if s.get("name") == name)


def _run_bash(
    script: str, tmp_path: Path, env: dict[str, str], path_prefix: Path | None = None
) -> subprocess.CompletedProcess[str]:
    """Run a step body the way Actions does for ``shell: bash`` (``bash -e``)."""
    assert BASH is not None
    full_env = {**os.environ, **env}
    if path_prefix is not None:
        full_env["PATH"] = f"{path_prefix}{os.pathsep}{full_env['PATH']}"
    script_file = tmp_path / "step.sh"
    script_file.write_text(script, encoding="utf-8")
    return subprocess.run(
        [BASH, "-e", "-o", "pipefail", str(script_file)],
        env=full_env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        cwd=tmp_path,
    )


# --- ci.yml matrix ---------------------------------------------------------


def _matrix(
    tmp_path: Path, oldest: str, newest: str, full: str = "false", all_os: str = "false"
) -> tuple[int, list[dict[str, str]], str]:
    script = _step("ci.yml", "setup", "Set matrix based on config and label")["run"]
    out = tmp_path / "github_output"
    out.write_text("", encoding="utf-8")
    result = _run_bash(
        script,
        tmp_path,
        {
            "OLDEST": oldest,
            "NEWEST": newest,
            "FULL_MATRIX": full,
            "ALL_OS": all_os,
            "GITHUB_OUTPUT": str(out),
        },
    )
    text = out.read_text(encoding="utf-8")
    include: list[dict[str, str]] = []
    for line in text.splitlines():
        if line.startswith("matrix="):
            include = json.loads(line.removeprefix("matrix="))["include"]
    return result.returncode, include, result.stdout


@posix_only
def test_matrix_lists_a_single_supported_version_once(tmp_path: Path) -> None:
    code, include, _ = _matrix(tmp_path, "3.12", "3.12")
    assert code == 0
    assert include == [
        {"os": "ubuntu-latest", "python-version": "3.12"},
        {"os": "windows-latest", "python-version": "3.12"},
    ]


@posix_only
def test_matrix_for_two_versions_keeps_both_bookends(tmp_path: Path) -> None:
    code, include, _ = _matrix(tmp_path, "3.12", "3.13")
    assert code == 0
    assert [(e["os"], e["python-version"]) for e in include] == [
        ("ubuntu-latest", "3.12"),
        ("ubuntu-latest", "3.13"),
        ("windows-latest", "3.13"),
    ]


@posix_only
def test_matrix_for_many_versions_keeps_the_bookends_only(tmp_path: Path) -> None:
    code, include, _ = _matrix(tmp_path, "3.12", "3.14")
    assert code == 0
    assert {e["python-version"] for e in include} == {"3.12", "3.14"}
    assert len(include) == 3


@posix_only
def test_matrix_for_a_single_version_with_all_os_lists_each_os_once(tmp_path: Path) -> None:
    code, include, _ = _matrix(tmp_path, "3.12", "3.12", full="true", all_os="true")
    assert code == 0
    assert len(include) == 2
    assert len({(e["os"], e["python-version"]) for e in include}) == 2


# --- dependabot-blocked-label.yml -----------------------------------------

FAKE_GH = textwrap.dedent(
    """\
    #!/usr/bin/env bash
    echo "gh $*" >> "$FAKE_GH_LOG"
    if [[ "$1 $2" == "pr view" ]]; then
      if [[ "$*" == *autoMergeRequest* ]]; then
        [[ -n "$FAKE_GH_FAIL_VIEW" ]] && { echo "view failed" >&2; exit 1; }
        echo "$FAKE_GH_AUTOMERGE"
      else
        [[ -n "$FAKE_GH_FAIL_VIEW" ]] && { echo "view failed" >&2; exit 1; }
        echo "$FAKE_GH_LABEL"
      fi
      exit 0
    fi
    if [[ "$1 $2" == "pr merge" && -n "$FAKE_GH_FAIL_MERGE" ]]; then
      echo "merge failed" >&2
      exit 1
    fi
    if [[ "$1 $2" == "pr edit" && -n "$FAKE_GH_FAIL_EDIT" ]]; then
      echo "edit failed" >&2
      exit 1
    fi
    exit 0
    """
)


def _fake_gh(tmp_path: Path) -> Path:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    gh = bin_dir / "gh"
    gh.write_text(FAKE_GH, encoding="utf-8")
    gh.chmod(0o755)
    return bin_dir


def _blocked(
    tmp_path: Path, step: str, **fake: str
) -> tuple[subprocess.CompletedProcess[str], list[str]]:
    script = _step("dependabot-blocked-label.yml", "handle-blocked-label", step)["run"]
    log = tmp_path / "gh.log"
    log.write_text("", encoding="utf-8")
    env = {
        "PR_NUMBER": "7",
        "GITHUB_REPOSITORY": "o/r",
        "FAKE_GH_LOG": str(log),
        "FAKE_GH_AUTOMERGE": "",
        "FAKE_GH_LABEL": "",
        "FAKE_GH_FAIL_MERGE": "",
        "FAKE_GH_FAIL_EDIT": "",
        "FAKE_GH_FAIL_VIEW": "",
        **fake,
    }
    result = _run_bash(script, tmp_path, env, path_prefix=_fake_gh(tmp_path))
    return result, log.read_text(encoding="utf-8").splitlines()


@posix_only
def test_disable_auto_merge_runs_when_enabled(tmp_path: Path) -> None:
    result, calls = _blocked(tmp_path, "Disable auto-merge", FAKE_GH_AUTOMERGE="true")
    assert result.returncode == 0
    assert any(c.startswith("gh pr merge --disable-auto 7") for c in calls)


@posix_only
def test_disable_auto_merge_with_nothing_to_disable_succeeds(tmp_path: Path) -> None:
    result, calls = _blocked(tmp_path, "Disable auto-merge", FAKE_GH_AUTOMERGE="false")
    assert result.returncode == 0
    assert not any(c.startswith("gh pr merge") for c in calls)
    assert "nothing to disable" in result.stdout


@posix_only
def test_disable_auto_merge_failure_fails_the_step(tmp_path: Path) -> None:
    result, _ = _blocked(
        tmp_path, "Disable auto-merge", FAKE_GH_AUTOMERGE="true", FAKE_GH_FAIL_MERGE="1"
    )
    assert result.returncode != 0
    assert "merge failed" in result.stderr


@posix_only
def test_remove_label_runs_when_the_label_is_present(tmp_path: Path) -> None:
    result, calls = _blocked(tmp_path, "Remove ready-to-merge label", FAKE_GH_LABEL="true")
    assert result.returncode == 0
    assert any("--remove-label ready-to-merge" in c for c in calls)


@posix_only
def test_remove_label_with_no_label_succeeds(tmp_path: Path) -> None:
    result, calls = _blocked(tmp_path, "Remove ready-to-merge label", FAKE_GH_LABEL="false")
    assert result.returncode == 0
    assert not any(c.startswith("gh pr edit") for c in calls)
    assert "nothing to remove" in result.stdout


@posix_only
def test_remove_label_failure_fails_the_step(tmp_path: Path) -> None:
    result, _ = _blocked(
        tmp_path, "Remove ready-to-merge label", FAKE_GH_LABEL="true", FAKE_GH_FAIL_EDIT="1"
    )
    assert result.returncode != 0
    assert "edit failed" in result.stderr


@posix_only
@pytest.mark.parametrize("step", ["Disable auto-merge", "Remove ready-to-merge label"])
def test_a_failing_lookup_fails_the_step(tmp_path: Path, step: str) -> None:
    result, _ = _blocked(tmp_path, step, FAKE_GH_FAIL_VIEW="1")
    assert result.returncode != 0


def _blocked_steps() -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = _workflow("dependabot-blocked-label.yml")["jobs"][
        "handle-blocked-label"
    ]["steps"]
    return steps


def test_later_blocked_label_steps_run_after_an_earlier_failure() -> None:
    """A failed disable must not skip the label removal or the comment (#1459)."""
    disable, unlabel, comment = _blocked_steps()
    assert "if" not in disable
    assert unlabel["if"] == "always()"
    assert comment["if"] == "always()"
    assert "continue-on-error" not in {k for s in (disable, unlabel, comment) for k in s}, (
        "continue-on-error would end the job green; the job must stay red on a failure"
    )


def test_the_comment_reads_the_outcome_of_the_earlier_steps() -> None:
    disable, unlabel, comment = _blocked_steps()
    assert comment["env"]["DISABLE_OUTCOME"] == f"${{{{ steps.{disable['id']}.outcome }}}}"
    assert comment["env"]["UNLABEL_OUTCOME"] == f"${{{{ steps.{unlabel['id']}.outcome }}}}"


BLOCKED_HARNESS = textwrap.dedent(
    """\
    const fs = require('fs');
    const cfg = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
    const script = fs.readFileSync(cfg.script, 'utf8');
    const created = [];
    const github = { rest: { issues: {
      listComments: async () => ({ data: [] }),
      deleteComment: async () => {},
      createComment: async (a) => { created.push(a.body); },
    } } };
    const context = { repo: { owner: 'o', repo: 'r' } };
    Object.assign(process.env, cfg.env);
    const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor;
    new AsyncFunction('github', 'context', script)(github, context)
      .then(() => console.log(JSON.stringify({ created })));
    """
)


def _blocked_comment(tmp_path: Path, disable: str, unlabel: str) -> str:
    assert NODE is not None
    script = _blocked_steps()[2]["with"]["script"]
    (tmp_path / "script.js").write_text(script, encoding="utf-8")
    (tmp_path / "harness.js").write_text(BLOCKED_HARNESS, encoding="utf-8")
    env = {
        "PR_NUMBER": "7",
        "LABEL_NAME": "automerge-blocked",
        "DISABLE_OUTCOME": disable,
        "UNLABEL_OUTCOME": unlabel,
    }
    cfg = {"script": str(tmp_path / "script.js"), "env": env}
    (tmp_path / "cfg.json").write_text(json.dumps(cfg), encoding="utf-8")
    out = subprocess.run(
        [str(NODE), str(tmp_path / "harness.js"), str(tmp_path / "cfg.json")],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
        cwd=tmp_path,
    )
    created: list[str] = json.loads(out.stdout.strip().splitlines()[-1])["created"]
    assert len(created) == 1
    return created[0]


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_comment_claims_success_only_when_both_steps_succeeded(tmp_path: Path) -> None:
    body = _blocked_comment(tmp_path, "success", "success")
    assert "Auto-merge disabled" in body


@pytest.mark.skipif(NODE is None, reason="node is not installed")
@pytest.mark.parametrize(
    ("disable", "unlabel", "named"),
    [
        ("failure", "success", "disable auto-merge"),
        ("success", "failure", "remove the `ready-to-merge` label"),
        ("failure", "failure", "disable auto-merge or remove"),
    ],
)
def test_comment_does_not_claim_a_step_that_failed(
    tmp_path: Path, disable: str, unlabel: str, named: str
) -> None:
    body = _blocked_comment(tmp_path, disable, unlabel)
    assert "Auto-merge disabled" not in body
    assert named in body
    assert "<!-- dependabot-automerge:status -->" in body


# --- pins and SBOM ---------------------------------------------------------


def test_sbom_describes_the_built_wheel_not_the_build_environment() -> None:
    step = _step("release.yml", "build", "Generate SBOM (JSON and XML)")
    run: str = step["run"]
    assert "dist/*.whl" in run, "the SBOM must be read from an environment holding the wheel"
    assert "uv venv" in run
    assert re.search(r"cyclonedx-py environment .*\\\n?.*sbom_env", run), (
        "cyclonedx-py must be given the scratch interpreter, not the build environment"
    )
    assert "dist/sbom." in run
