import os
import shutil
import subprocess
from pathlib import Path

import pytest

import git


def test_run_git_command_success(monkeypatch):
    def fake_run(*args, **kwargs):
        return subprocess.CompletedProcess(
            args=["git", "status"],
            returncode=0,
            stdout="clean",
            stderr="",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)

    result = git.run_git_command("status")

    assert result == "clean"


def test_run_git_command_failure(monkeypatch):
    def fake_run(*args, **kwargs):
        return subprocess.CompletedProcess(
            args=["git", "status"],
            returncode=1,
            stdout="",
            stderr="fatal: not a git repository",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)

    with pytest.raises(RuntimeError, match="not a git repository"):
        git.run_git_command("status")


def test_is_git_repository_true(monkeypatch):
    def fake_run(*args, **kwargs):
        return subprocess.CompletedProcess(
            args=["git", "rev-parse"],
            returncode=0,
            stdout="true\n",
            stderr="",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)

    assert git.is_git_repository() is True


def test_is_git_repository_false(monkeypatch):
    def fake_run(*args, **kwargs):
        return subprocess.CompletedProcess(
            args=["git", "rev-parse"],
            returncode=128,
            stdout="",
            stderr="fatal: not a git repository",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)

    assert git.is_git_repository() is False


def test_get_current_branch(monkeypatch):
    monkeypatch.setattr(
        git,
        "run_git_command",
        lambda *args: "feature/test",
    )

    assert git.get_current_branch() == "feature/test"


def test_get_status(monkeypatch):
    monkeypatch.setattr(
        git,
        "run_git_command",
        lambda *args: "M src/checks.py",
    )

    assert git.get_status() == "M src/checks.py"


def test_has_changes_true(monkeypatch):
    monkeypatch.setattr(
        git,
        "get_status",
        lambda: " M src/checks.py",
    )

    assert git.has_changes() is True


def test_has_changes_false(monkeypatch):
    monkeypatch.setattr(
        git,
        "get_status",
        lambda: "",
    )

    assert git.has_changes() is False


def test_get_upstream_branch(monkeypatch):
    monkeypatch.setattr(
        git,
        "run_git_command",
        lambda *args: "origin/main",
    )

    assert git.get_upstream_branch() == "origin/main"


def test_get_behind_count(monkeypatch):
    monkeypatch.setattr(
        git,
        "run_git_command",
        lambda *args: "3",
    )

    assert git.get_behind_count("main") == 3


def test_branch_exists_true(monkeypatch):
    def fake_run(*args, **kwargs):
        return subprocess.CompletedProcess(
            args=["git", "rev-parse"],
            returncode=0,
            stdout="",
            stderr="",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)

    assert git.branch_exists("main") is True


def test_branch_exists_false(monkeypatch):
    def fake_run(*args, **kwargs):
        return subprocess.CompletedProcess(
            args=["git", "rev-parse"],
            returncode=1,
            stdout="",
            stderr="",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)

    assert git.branch_exists("develop") is False


def test_get_diagnostics_includes_repository_context(tmp_path, monkeypatch):
    subprocess.run(
        ["git", "init", "--initial-branch", "main", str(tmp_path)],
        check=True,
        capture_output=True,
        text=True,
    )
    monkeypatch.chdir(tmp_path)
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=Test User",
            "-c",
            "user.email=test@example.com",
            "-c",
            "commit.gpgsign=false",
            "commit",
            "--allow-empty",
            "-m",
            "Initial commit",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    (tmp_path / "untracked file.txt").write_text("pending", encoding="utf-8")

    diagnostics = dict(git.get_diagnostics("main"))

    assert Path(diagnostics["Working directory"]) == tmp_path.resolve()
    assert Path(diagnostics["Repository"]) == tmp_path.resolve()
    assert diagnostics["HEAD"]
    assert diagnostics["Branch"] == "main"
    assert "untracked file.txt" in diagnostics["Working tree"]
    assert diagnostics["Upstream"] == "(none)"
    assert diagnostics["Target comparison"] == "0 ahead, 0 behind"
    assert diagnostics["Remotes"] == "(none)"


def test_get_git_dir(tmp_path, monkeypatch):
    subprocess.run(
        ["git", "init"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
    )

    monkeypatch.chdir(tmp_path)

    assert git.get_git_dir() == (tmp_path / ".git").resolve()


def test_get_hooks_dir(tmp_path, monkeypatch):
    subprocess.run(
        ["git", "init"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
    )

    monkeypatch.chdir(tmp_path)

    assert git.get_hooks_dir() == (tmp_path / ".git" / "hooks").resolve()


def test_get_hooks_dir_from_subdirectory(tmp_path, monkeypatch):
    subprocess.run(
        ["git", "init"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
    )

    subdirectory = tmp_path / "src" / "app"
    subdirectory.mkdir(parents=True)

    monkeypatch.chdir(subdirectory)

    assert git.get_git_dir() == (tmp_path / ".git").resolve()
    assert git.get_hooks_dir() == (tmp_path / ".git" / "hooks").resolve()


def test_get_git_dir_outside_repository(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    with pytest.raises(RuntimeError, match="Not inside a Git repository."):
        git.get_git_dir()


def test_is_beforepush_hook(tmp_path):
    hook = tmp_path / "pre-push"

    hook.write_text(
        "#!/bin/sh\n# Installed by BeforePush\nbeforepush\nexit $?\n",
        encoding="utf-8",
    )

    assert git.is_beforepush_hook(hook)


def test_is_not_beforepush_hook(tmp_path):
    hook = tmp_path / "pre-push"

    hook.write_text(
        "#!/bin/sh\nsome-other-tool\n",
        encoding="utf-8",
    )

    assert not git.is_beforepush_hook(hook)


def test_install_pre_push_hook(tmp_path, monkeypatch):
    subprocess.run(
        ["git", "init"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
    )

    monkeypatch.chdir(tmp_path)

    message = git.install_pre_push_hook()

    hook_path = tmp_path / ".git" / "hooks" / "pre-push"

    assert hook_path.exists()
    assert git.is_beforepush_hook(hook_path)
    assert "beforepush" in hook_path.read_text(encoding="utf-8")
    assert "Installed by BeforePush" in hook_path.read_text(encoding="utf-8")
    assert "installed" in message.lower()


def test_install_pre_push_hook_is_idempotent(tmp_path, monkeypatch):
    subprocess.run(
        ["git", "init"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
    )

    monkeypatch.chdir(tmp_path)

    git.install_pre_push_hook()

    hook_path = tmp_path / ".git" / "hooks" / "pre-push"
    original_content = hook_path.read_text(encoding="utf-8")

    message = git.install_pre_push_hook()

    assert hook_path.read_text(encoding="utf-8") == original_content
    assert "already installed" in message.lower()


@pytest.mark.skipif(shutil.which("sh") is None, reason="sh is required")
def test_git_push_runs_installed_hook_and_blocks_findings(tmp_path, monkeypatch):
    remote = tmp_path / "remote.git"
    repository = tmp_path / "repository"
    repository.mkdir()

    def run_git(*args, check=True):
        return subprocess.run(
            ["git", *args],
            cwd=repository,
            check=check,
            capture_output=True,
            text=True,
        )

    subprocess.run(
        ["git", "init", "--bare", "--initial-branch=main", str(remote)],
        check=True,
        capture_output=True,
        text=True,
    )
    run_git("init", "--initial-branch=main")
    for key, value in (
        ("user.name", "Test User"),
        ("user.email", "test@example.com"),
        ("commit.gpgsign", "false"),
    ):
        run_git("config", key, value)

    (repository / "baseline.txt").write_text("baseline\n", encoding="utf-8")
    run_git("add", "baseline.txt")
    run_git("commit", "-m", "baseline")
    run_git("remote", "add", "origin", str(remote))
    run_git("push", "--set-upstream", "origin", "main")
    run_git("switch", "-c", "topic")

    monkeypatch.chdir(repository)
    git.install_pre_push_hook()

    (repository / "change.txt").write_text("safe change\n", encoding="utf-8")
    run_git("add", "change.txt")
    run_git("commit", "-m", "safe change")
    run_git("push", "--set-upstream", "origin", "topic")
    pushed_commit = run_git(
        "--git-dir", str(remote), "rev-parse", "refs/heads/topic"
    ).stdout.strip()

    (repository / "change.txt").write_text("<<<<<<< conflict\n", encoding="utf-8")
    run_git("add", "change.txt")
    run_git("commit", "-m", "add conflict marker")

    result = run_git("push", "origin", "topic", check=False)
    remote_commit = run_git(
        "--git-dir", str(remote), "rev-parse", "refs/heads/topic"
    ).stdout.strip()

    assert result.returncode != 0
    assert "conflict marker added" in result.stdout + result.stderr
    assert remote_commit == pushed_commit


def test_install_pre_push_hook_migrates_existing_legacy_hook(tmp_path, monkeypatch):
    subprocess.run(
        ["git", "init"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
    )
    hook_path = tmp_path / ".git" / "hooks" / "pre-push"
    legacy_content = """#!/bin/sh
# Installed by BeforePush
beforepush
my-other-hook
exit $?
"""
    hook_path.write_text(legacy_content, encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    message = git.install_pre_push_hook()

    assert "updated" in message.lower()
    assert hook_path.read_text(encoding="utf-8") == legacy_content.replace(
        "beforepush\n",
        "beforepush --pre-push || exit $?\n",
        1,
    )
    assert "my-other-hook\n" in hook_path.read_text(encoding="utf-8")

    already_installed = git.install_pre_push_hook()
    assert "already installed" in already_installed.lower()


@pytest.mark.skipif(shutil.which("sh") is None, reason="sh is required")
def test_migrated_hook_propagates_beforepush_failure(tmp_path, monkeypatch):
    subprocess.run(
        ["git", "init"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
    )
    hook_path = tmp_path / ".git" / "hooks" / "pre-push"
    hook_path.write_text(
        "#!/bin/sh\n# Installed by BeforePush\nbeforepush\nmy-other-hook\nexit $?\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)

    git.install_pre_push_hook()

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    fake_beforepush = fake_bin / "beforepush"
    fake_beforepush.write_text("#!/bin/sh\nexit 7\n", encoding="utf-8")
    fake_beforepush.chmod(fake_beforepush.stat().st_mode | 0o111)
    fake_other_hook = fake_bin / "my-other-hook"
    fake_other_hook.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    fake_other_hook.chmod(fake_other_hook.stat().st_mode | 0o111)
    monkeypatch.setenv(
        "PATH",
        f"{fake_bin}{os.pathsep}{os.environ['PATH']}",
    )

    result = subprocess.run(
        ["sh", str(hook_path)],
        cwd=tmp_path,
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 7


def test_uninstall_pre_push_hook(tmp_path, monkeypatch):
    subprocess.run(
        ["git", "init"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
    )

    monkeypatch.chdir(tmp_path)

    git.install_pre_push_hook()

    hook_path = tmp_path / ".git" / "hooks" / "pre-push"
    assert hook_path.exists()

    message = git.uninstall_pre_push_hook()

    assert not hook_path.exists()
    assert "removed" in message.lower()


def test_uninstall_pre_push_hook_when_not_installed(tmp_path, monkeypatch):
    subprocess.run(
        ["git", "init"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
    )

    monkeypatch.chdir(tmp_path)

    message = git.uninstall_pre_push_hook()

    assert "not installed" in message.lower()


def test_uninstall_pre_push_hook_does_not_remove_existing_hook(tmp_path, monkeypatch):
    subprocess.run(
        ["git", "init"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
    )

    hook_path = tmp_path / ".git" / "hooks" / "pre-push"
    existing_content = "#!/bin/sh\nsome-other-hook\n"
    hook_path.write_text(existing_content, encoding="utf-8")

    monkeypatch.chdir(tmp_path)

    message = git.uninstall_pre_push_hook()

    assert hook_path.exists()
    assert hook_path.read_text(encoding="utf-8") == existing_content
    assert "not removed" in message.lower()


@pytest.mark.skipif(shutil.which("sh") is None, reason="sh is required")
def test_installed_hook_propagates_beforepush_exit_code(tmp_path, monkeypatch):
    subprocess.run(
        ["git", "init"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
    )

    monkeypatch.chdir(tmp_path)

    git.install_pre_push_hook()

    hook_path = tmp_path / ".git" / "hooks" / "pre-push"

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()

    fake_beforepush = fake_bin / "beforepush"
    fake_beforepush.write_text(
        "#!/bin/sh\nexit 7\n",
        encoding="utf-8",
    )
    fake_beforepush.chmod(fake_beforepush.stat().st_mode | 0o111)

    monkeypatch.setenv(
        "PATH",
        f"{fake_bin}{os.pathsep}{os.environ['PATH']}",
    )

    result = subprocess.run(
        ["sh", str(hook_path)],
        cwd=tmp_path,
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 7


@pytest.mark.skipif(shutil.which("sh") is None, reason="sh is required")
def test_installed_hook_preserves_verbose_environment(tmp_path):
    subprocess.run(
        ["git", "init"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
    )
    hook_dir = tmp_path / ".git" / "hooks"
    hook_dir.mkdir(exist_ok=True)
    hook_path = hook_dir / "pre-push"
    hook_path.write_text(git.BEFOREPUSH_HOOK_CONTENT, encoding="utf-8")

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    marker = tmp_path / "verbose-env.txt"
    fake_beforepush = fake_bin / "beforepush"
    fake_beforepush.write_text(
        '#!/bin/sh\nprintf "%s" "$BEFOREPUSH_VERBOSE" > "$BEFOREPUSH_MARKER"\n',
        encoding="utf-8",
    )
    fake_beforepush.chmod(fake_beforepush.stat().st_mode | 0o111)

    result = subprocess.run(
        ["sh", str(hook_path)],
        cwd=tmp_path,
        env={
            **os.environ,
            "BEFOREPUSH_VERBOSE": "1",
            "BEFOREPUSH_MARKER": str(marker),
            "PATH": f"{fake_bin}{os.pathsep}{os.environ['PATH']}",
        },
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0
    assert marker.read_text(encoding="utf-8") == "1"


@pytest.mark.skipif(shutil.which("sh") is None, reason="sh is required")
def test_installed_hook_passes_pre_push_mode_and_stdin(tmp_path):
    subprocess.run(
        ["git", "init"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
    )
    hook_dir = tmp_path / ".git" / "hooks"
    hook_dir.mkdir(exist_ok=True)
    hook_path = hook_dir / "pre-push"
    hook_path.write_text(git.BEFOREPUSH_HOOK_CONTENT, encoding="utf-8")

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    marker = tmp_path / "hook-input.txt"
    fake_beforepush = fake_bin / "beforepush"
    fake_beforepush.write_text(
        '#!/bin/sh\nprintf "%s\\n" "$1" > "$BEFOREPUSH_MARKER"\n'
        'cat >> "$BEFOREPUSH_MARKER"\n',
        encoding="utf-8",
    )
    fake_beforepush.chmod(fake_beforepush.stat().st_mode | 0o111)

    result = subprocess.run(
        ["sh", str(hook_path)],
        cwd=tmp_path,
        env={
            **os.environ,
            "BEFOREPUSH_MARKER": str(marker),
            "PATH": f"{fake_bin}{os.pathsep}{os.environ['PATH']}",
        },
        input="refs/heads/topic local refs/heads/topic remote\n",
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0
    assert marker.read_text(encoding="utf-8") == (
        "--pre-push\nrefs/heads/topic local refs/heads/topic remote\n"
    )
