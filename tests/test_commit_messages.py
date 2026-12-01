import subprocess

import cli
from checks import CheckStatus, check_commit_messages


def _git(cwd, *args):
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
    )


def _commit(cwd, subject):
    args = [
        "-c",
        "user.name=Test User",
        "-c",
        "user.email=test@example.com",
        "-c",
        "commit.gpgsign=false",
        "commit",
        "--allow-empty",
    ]
    if subject == "":
        args.append("--allow-empty-message")
    args.extend(["-m", subject])
    _git(cwd, *args)
    return _git(cwd, "rev-parse", "HEAD").stdout.strip()


def _create_repo(path):
    _git(path, "init", "--initial-branch=main")
    _commit(path, "Initial commit")


def test_commit_message_check_passes_valid_subjects(tmp_path, monkeypatch):
    _create_repo(tmp_path)
    _git(tmp_path, "checkout", "-b", "feature")
    _commit(tmp_path, "Add a useful feature")
    monkeypatch.chdir(tmp_path)

    result = check_commit_messages("main")

    assert result.status == CheckStatus.PASS
    assert "non-empty" in result.message


def test_commit_message_check_reports_all_invalid_subjects(
    tmp_path, monkeypatch, capsys
):
    _create_repo(tmp_path)
    _git(tmp_path, "checkout", "-b", "feature")
    empty_hash = _commit(tmp_path, "")
    long_subject = "x" * 73
    long_hash = _commit(tmp_path, long_subject)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        "sys.argv",
        ["beforepush", "--check-commit-messages"],
    )

    assert cli.main() == 1

    output = " ".join(capsys.readouterr().out.split())
    assert "Commit messages" in output
    assert empty_hash in output
    assert "subject is empty" in output
    assert long_hash in output
    assert "73 characters (maximum 72)" in output
    assert "shorten it" in output
    assert "NOT READY" in output


def test_commit_message_check_is_disabled_by_default(
    tmp_path, monkeypatch, capsys
):
    _create_repo(tmp_path)
    _git(tmp_path, "checkout", "-b", "feature")
    _commit(tmp_path, "")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("sys.argv", ["beforepush"])

    assert cli.main() == 0
    assert "Commit messages" not in capsys.readouterr().out


def test_commit_message_check_ignores_invalid_commits_in_target_history(
    tmp_path, monkeypatch
):
    _create_repo(tmp_path)
    historical_hash = _commit(tmp_path, "")
    _git(tmp_path, "checkout", "-b", "feature")
    _commit(tmp_path, "Valid feature commit")
    monkeypatch.chdir(tmp_path)

    result = check_commit_messages("main")

    assert result.status == CheckStatus.PASS
    assert historical_hash not in result.message
