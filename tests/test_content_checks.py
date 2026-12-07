import subprocess
from io import StringIO

from checks import CheckStatus
from content_checks import check_pushed_content


def run_git(repository, *args):
    return subprocess.run(
        ["git", *args],
        cwd=repository,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def init_repository(repository):
    run_git(repository, "init", "--initial-branch=main")
    run_git(repository, "config", "user.name", "Test User")
    run_git(repository, "config", "user.email", "test@example.com")
    run_git(repository, "config", "commit.gpgsign", "false")


def commit_all(repository, message):
    run_git(repository, "add", "-A")
    run_git(repository, "commit", "-m", message)
    return run_git(repository, "rev-parse", "HEAD")


def updates(*ref_updates):
    return StringIO("".join(f"{update}\n" for update in ref_updates))


def ref_update(local_sha, remote_sha, local_ref="refs/heads/topic"):
    return f"{local_ref} {local_sha} {local_ref} {remote_sha}"


def test_blocks_added_findings_and_masks_secrets_in_unusual_paths(
    tmp_path,
    monkeypatch,
):
    monkeypatch.chdir(tmp_path)
    init_repository(tmp_path)
    (tmp_path / "base.txt").write_text("baseline\n", encoding="utf-8")
    baseline = commit_all(tmp_path, "baseline")

    unusual_path = tmp_path / "folder space" / "naïve.txt"
    unusual_path.parent.mkdir()
    key = "AKIA" + "A" * 16
    unusual_path.write_text(f"<<<<<<< conflict\ncredential={key}\n", encoding="utf-8")
    pushed = commit_all(tmp_path, "add findings")

    results = check_pushed_content(updates(ref_update(pushed, baseline)), "main")
    failure = next(result for result in results if result.status == CheckStatus.FAIL)
    assert "folder space/naïve.txt:1" in failure.message
    assert "folder space/naïve.txt:2" in failure.message
    assert "AKIA****" in failure.message
    assert key not in failure.message
    assert "git push --no-verify" in failure.message


def test_scans_all_ref_updates_and_skips_deleted_refs(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    init_repository(tmp_path)
    (tmp_path / "base.txt").write_text("baseline\n", encoding="utf-8")
    baseline = commit_all(tmp_path, "baseline")

    (tmp_path / "first.txt").write_text("<<<<<<< first\n", encoding="utf-8")
    first = commit_all(tmp_path, "first finding")
    run_git(tmp_path, "checkout", "-b", "second", baseline)
    (tmp_path / "second.txt").write_text(">>>>>>> second\n", encoding="utf-8")
    second = commit_all(tmp_path, "second finding")

    deleted = "0" * len(baseline)
    results = check_pushed_content(
        updates(
            ref_update(first, baseline, "refs/heads/first"),
            ref_update(second, baseline, "refs/heads/second"),
            ref_update(deleted, first, "refs/heads/deleted"),
        ),
        "main",
    )
    failure = next(result for result in results if result.status == CheckStatus.FAIL)
    assert "first.txt:1" in failure.message
    assert "second.txt:1" in failure.message
    assert "deleted" not in failure.message


def test_new_branch_without_merge_base_uses_empty_tree(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    init_repository(tmp_path)
    (tmp_path / "target.txt").write_text("target\n", encoding="utf-8")
    commit_all(tmp_path, "target")
    run_git(tmp_path, "checkout", "--orphan", "unrelated")
    run_git(tmp_path, "rm", "-rf", "--ignore-unmatch", ".")
    (tmp_path / "orphan.txt").write_text("ghp_1234567890abcdefgh\n", encoding="utf-8")
    pushed = commit_all(tmp_path, "orphan")

    results = check_pushed_content(
        updates(ref_update(pushed, "0" * len(pushed))), "main"
    )
    failure = next(result for result in results if result.status == CheckStatus.FAIL)
    assert "orphan.txt:1" in failure.message
    assert "ghp_****" in failure.message


def test_new_branch_uses_merge_base_with_target(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    init_repository(tmp_path)
    (tmp_path / "existing.txt").write_text("<<<<<<< old match\n", encoding="utf-8")
    baseline = commit_all(tmp_path, "target baseline")
    run_git(tmp_path, "checkout", "-b", "new-topic", baseline)
    (tmp_path / "new.txt").write_text("clean addition\n", encoding="utf-8")
    pushed = commit_all(tmp_path, "new branch change")

    results = check_pushed_content(
        updates(ref_update(pushed, "0" * len(pushed))), "main"
    )
    assert results[0].status == CheckStatus.PASS


def test_only_added_lines_are_checked_not_existing_or_working_tree_content(
    tmp_path,
    monkeypatch,
):
    monkeypatch.chdir(tmp_path)
    init_repository(tmp_path)
    (tmp_path / "existing.txt").write_text(
        'token = "ghp_1234567890abcdefgh"\nold text\n',
        encoding="utf-8",
    )
    baseline = commit_all(tmp_path, "baseline with existing match")
    (tmp_path / "existing.txt").write_text(
        'token = "ghp_1234567890abcdefgh"\nnew text\n',
        encoding="utf-8",
    )
    pushed = commit_all(tmp_path, "modify other line")
    (tmp_path / "untracked.txt").write_text("<<<<<<< uncommitted\n", encoding="utf-8")

    results = check_pushed_content(updates(ref_update(pushed, baseline)), "main")
    assert all(result.status != CheckStatus.FAIL for result in results)
    assert all(result.status != CheckStatus.WARNING for result in results)


def test_scans_added_lines_from_intermediate_pushed_commits(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    init_repository(tmp_path)
    (tmp_path / "tracked.txt").write_text("baseline\n", encoding="utf-8")
    baseline = commit_all(tmp_path, "baseline")

    (tmp_path / "tracked.txt").write_text("AKIA" + "B" * 16 + "\n", encoding="utf-8")
    commit_all(tmp_path, "add secret")
    (tmp_path / "tracked.txt").write_text("clean final content\n", encoding="utf-8")
    pushed = commit_all(tmp_path, "remove secret")

    results = check_pushed_content(updates(ref_update(pushed, baseline)), "main")
    failure = next(result for result in results if result.status == CheckStatus.FAIL)
    assert "tracked.txt:1" in failure.message
    assert "AKIA****" in failure.message
    assert "AKIA" + "B" * 16 not in failure.message


def test_conflict_markers_and_secret_prefixes(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    init_repository(tmp_path)
    (tmp_path / "base.txt").write_text("baseline\n", encoding="utf-8")
    baseline = commit_all(tmp_path, "baseline")

    (tmp_path / "markers.txt").write_text(
        "=======\n"
        "||||||| base\n"
        "gho_1234567890abcdefgh\n"
        "xoxb-1234567890abcdefgh\n"
        "-----BEGIN RSA PRIVATE KEY-----\n"
        "-----BEGIN PRIVATE KEY-----\n",
        encoding="utf-8",
    )
    pushed = commit_all(tmp_path, "add markers and tokens")

    results = check_pushed_content(updates(ref_update(pushed, baseline)), "main")
    failure = next(result for result in results if result.status == CheckStatus.FAIL)
    assert "markers.txt:1" not in failure.message
    assert "markers.txt:2" in failure.message
    assert "markers.txt:3" in failure.message
    assert "markers.txt:4" in failure.message
    assert "markers.txt:5" in failure.message
    assert "markers.txt:6" in failure.message
    assert "gho_****" in failure.message
    assert "xoxb****" in failure.message
    assert "-----BEGIN RSA PRIVATE KEY-----" not in failure.message
    assert "-----BEGIN PRIVATE KEY-----" not in failure.message
    assert "1234567890abcdefgh" not in failure.message


def test_generic_credential_assignment_is_a_nonblocking_warning(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    init_repository(tmp_path)
    (tmp_path / "base.txt").write_text("baseline\n", encoding="utf-8")
    baseline = commit_all(tmp_path, "baseline")

    (tmp_path / "config.json").write_text(
        '{"password": "long-password-value"}\n',
        encoding="utf-8",
    )
    pushed = commit_all(tmp_path, "add config")

    results = check_pushed_content(updates(ref_update(pushed, baseline)), "main")
    assert all(result.status != CheckStatus.FAIL for result in results)
    warning = next(result for result in results if result.status == CheckStatus.WARNING)
    assert "config.json:1" in warning.message
    assert "long****" in warning.message
    assert "long-password-value" not in warning.message


def test_suppression_generic_warning_env_files_and_binary_files(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    init_repository(tmp_path)
    (tmp_path / "base.txt").write_text("baseline\n", encoding="utf-8")
    baseline = commit_all(tmp_path, "baseline")

    (tmp_path / "findings.txt").write_text(
        'password = "this-value-is-long" beforepush: ignore\n'
        'api_key = "this-value-is-long"\n',
        encoding="utf-8",
    )
    (tmp_path / ".env.example").write_text("sample=true\n", encoding="utf-8")
    (tmp_path / ".env").write_text("safe=true\n", encoding="utf-8")
    (tmp_path / ".env.local").write_text("safe=true\n", encoding="utf-8")
    (tmp_path / "binary.dat").write_bytes(b"\x00\xff\x00binary")
    pushed = commit_all(tmp_path, "add content")

    results = check_pushed_content(updates(ref_update(pushed, baseline)), "main")
    failure = next(result for result in results if result.status == CheckStatus.FAIL)
    warning = next(result for result in results if result.status == CheckStatus.WARNING)
    assert ".env.local" in failure.message
    assert ".env:" in failure.message
    assert ".env.example" not in failure.message
    assert "findings.txt:1" not in warning.message
    assert "findings.txt:2" in warning.message
    assert "this****" in warning.message
    assert "this-value-is-long" not in warning.message
    assert all(result.status != CheckStatus.PASS for result in results)


def test_deleted_files_and_approved_env_examples_do_not_block(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    init_repository(tmp_path)
    (tmp_path / ".env.sample").write_text("sample=true\n", encoding="utf-8")
    (tmp_path / "deleted.txt").write_text("<<<<<<< old\n", encoding="utf-8")
    baseline = commit_all(tmp_path, "baseline")

    (tmp_path / "deleted.txt").unlink()
    (tmp_path / ".env.template").write_text("template=true\n", encoding="utf-8")
    pushed = commit_all(tmp_path, "delete old file")

    results = check_pushed_content(updates(ref_update(pushed, baseline)), "main")
    assert len(results) == 1
    assert results[0].status == CheckStatus.PASS


def test_malformed_ref_updates_fail_explicitly():
    results = check_pushed_content(StringIO("not a valid\n"), "main")

    assert results[0].status == CheckStatus.FAIL
    assert "malformed pre-push ref update" in results[0].message
