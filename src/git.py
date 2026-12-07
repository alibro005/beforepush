import os
import re
import subprocess
import tempfile
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

BEFOREPUSH_HOOK_MARKER = "# Installed by BeforePush"

BEFOREPUSH_HOOK_CONTENT = """#!/bin/sh
# Installed by BeforePush
beforepush --pre-push
exit $?
"""


@dataclass(frozen=True)
class PushedFile:
    path: str
    status: str
    added_lines: tuple[tuple[int, str], ...]


def run_git_command(*args: str) -> str:
    """Run a Git command and return its output."""
    result = subprocess.run(
        ["git", *args],
        capture_output=True,
        text=True,
        check=False,
    )

    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip())

    return result.stdout.strip()


_GIT_ESCAPES = {
    b"a": 7,
    b"b": 8,
    b"f": 12,
    b"n": 10,
    b"r": 13,
    b"t": 9,
    b"v": 11,
    b'"': 34,
    b"\\": 92,
}


def _is_zero_sha(sha: str) -> bool:
    return bool(sha) and all(character == "0" for character in sha)


def _unquote_git_path(raw: bytes) -> str:
    if len(raw) >= 2 and raw[:1] == b'"' and raw[-1:] == b'"':

        def replace(match: re.Match[bytes]) -> bytes:
            token = match.group(1)
            if len(token) == 3:
                return bytes([int(token, 8)])
            return bytes([_GIT_ESCAPES.get(token, token[0])])

        raw = re.sub(rb"\\([0-7]{3}|.)", replace, raw[1:-1])
    return os.fsdecode(raw)


def get_pushed_file_changes(
    updates: Iterable[tuple[str, str]],
    target: str,
) -> list[PushedFile]:
    """Return added lines for every commit introduced by the pushed ref updates."""
    include: list[str] = []
    exclude: list[str] = []
    for local_sha, remote_sha in updates:
        if _is_zero_sha(local_sha):  # deleted ref
            continue
        include.append(local_sha)
        if _is_zero_sha(remote_sha):  # new ref: compare against target
            merge_base = subprocess.run(
                ["git", "merge-base", local_sha, target],
                capture_output=True,
                check=False,
            )
            if merge_base.returncode == 0:
                exclude.append(merge_base.stdout.decode().strip())
        else:
            exclude.append(remote_sha)

    if not include:
        return []

    args = [
        "git",
        "-c",
        "core.quotepath=false",
        "log",
        "--topo-order",
        "--diff-merges=first-parent",
        "--root",
        "-p",
        "--unified=0",
        "--no-color",
        "--no-ext-diff",
        "--no-renames",
        "--no-prefix",
        "--format=%x00%H",
        *include,
        "--not",
        *exclude,
        "--",
    ]

    with tempfile.TemporaryFile() as stderr:
        with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=stderr) as proc:
            assert proc.stdout is not None
            files = list(_parse_log_stream(proc.stdout))
        if proc.returncode != 0:
            stderr.seek(0)
            raise RuntimeError(stderr.read().decode(errors="replace").strip())
    return files


def _parse_log_stream(stream: Iterable[bytes]) -> Iterator[PushedFile]:
    path: str | None = None
    status = "M"
    added: list[tuple[int, str]] = []
    line_number = 0
    in_hunk = False

    for raw in stream:
        line = raw[:-1] if raw.endswith(b"\n") else raw
        if line.endswith(b"\r"):
            line = line[:-1]

        if line.startswith((b"\0", b"diff --git ")):
            if path is not None:
                yield PushedFile(path=path, status=status, added_lines=tuple(added))
            path, status, added, line_number, in_hunk = None, "M", [], 0, False
            if line.startswith(b"diff --git "):
                rest = line[len(b"diff --git ") :]
                path = _unquote_git_path(rest[: (len(rest) - 1) // 2])
            continue

        if path is None:
            continue

        if line.startswith(b"@@ "):
            match = re.match(rb"@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@", line)
            if match is None:
                raise RuntimeError("Git returned a malformed diff hunk.")
            line_number = int(match.group(1))
            in_hunk = True
        elif in_hunk:
            if line.startswith(b"+"):
                added.append((line_number, line[1:].decode("utf-8", errors="replace")))
                line_number += 1
            elif line.startswith(b" "):
                line_number += 1
        elif line.startswith(b"new file mode"):
            status = "A"
        elif line.startswith(b"deleted file mode"):
            status = "D"

    if path is not None:
        yield PushedFile(path=path, status=status, added_lines=tuple(added))


def is_git_repository() -> bool:
    """Check whether the current directory is a Git repository."""
    result = subprocess.run(
        ["git", "rev-parse", "--is-inside-work-tree"],
        capture_output=True,
        text=True,
        check=False,
    )

    return result.returncode == 0 and result.stdout.strip() == "true"


def get_git_dir() -> Path:
    """Return the path to the repository's Git directory."""
    try:
        return Path(run_git_command("rev-parse", "--git-dir")).resolve()
    except RuntimeError:
        raise RuntimeError("Not inside a Git repository.") from None


def get_hooks_dir() -> Path:
    """Return the repository's configured Git hooks directory."""
    return Path(run_git_command("rev-parse", "--git-path", "hooks")).resolve()


def get_current_branch() -> str:
    """Get the current branch name."""
    return run_git_command("branch", "--show-current")


def get_status() -> str:
    """Get the repository status in porcelain format."""
    return run_git_command("status", "--porcelain")


def get_staged_added_files() -> list[tuple[str, int]]:
    """Return paths and blob sizes for files newly added to the Git index."""
    result = subprocess.run(
        ["git", "diff", "--cached", "--diff-filter=A", "--name-only", "-z"],
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.decode(errors="replace").strip())

    paths = os.fsdecode(result.stdout)
    files = []
    for path in paths.split("\0"):
        if not path:
            continue
        size_result = subprocess.run(
            ["git", "cat-file", "-s", f":0:{path}"],
            capture_output=True,
            text=True,
            check=False,
        )
        if size_result.returncode != 0:
            raise RuntimeError(size_result.stderr.strip())
        files.append((path, int(size_result.stdout.strip())))
    return files


def has_changes() -> bool:
    """Check whether the working tree contains changes."""
    return bool(get_status())


def get_upstream_branch() -> str:
    """Get the upstream branch configured for the current branch."""
    return run_git_command(
        "rev-parse",
        "--abbrev-ref",
        "--symbolic-full-name",
        "@{u}",
    )


def get_behind_count(target: str) -> int:
    """Return the number of commits the current branch is behind the target."""
    output = run_git_command(
        "rev-list",
        "--count",
        f"HEAD..{target}",
    )

    return int(output)


def get_commits_ahead(target: str) -> list[tuple[str, str]]:
    """Return commit hashes and subjects reachable from HEAD but not target."""
    output = run_git_command(
        "log",
        "--format=%H%x00%s",
        f"{target}..HEAD",
    )
    commits = []
    for line in output.splitlines():
        commit_hash, subject = line.split("\0", 1)
        commits.append((commit_hash, subject))
    return commits


def branch_exists(name: str) -> bool:
    """Return whether a Git ref that resolves to a commit exists."""
    result = subprocess.run(
        ["git", "rev-parse", "--verify", "--quiet", f"{name}^{{commit}}"],
        capture_output=True,
        text=True,
        check=False,
    )
    return result.returncode == 0


def get_diagnostics(target: str) -> list[tuple[str, str]]:
    """Collect read-only Git context for verbose output."""
    diagnostics = [("Working directory", str(Path.cwd().resolve()))]
    commands = [
        ("Repository", ("rev-parse", "--show-toplevel")),
        ("HEAD", ("rev-parse", "--short", "HEAD")),
        ("Branch", ("branch", "--show-current")),
        ("Working tree", ("status", "--short")),
        (
            "Upstream",
            (
                "rev-parse",
                "--abbrev-ref",
                "--symbolic-full-name",
                "@{u}",
            ),
        ),
        (
            "Target comparison",
            ("rev-list", "--left-right", "--count", f"HEAD...{target}"),
        ),
        ("Remotes", ("remote",)),
    ]

    for label, args in commands:
        try:
            result = subprocess.run(
                ["git", *args],
                capture_output=True,
                text=True,
                check=False,
            )
        except OSError as error:
            value = f"Unavailable: {error}"
        else:
            if result.returncode != 0:
                value = "(none)" if label == "Upstream" else "Unavailable."
            else:
                value = result.stdout.strip()
                if not value:
                    value = "(detached HEAD)" if label == "Branch" else "(none)"
                elif label == "Working tree":
                    value = ", ".join(line.strip() for line in value.splitlines())
                elif label == "Target comparison":
                    ahead, behind = value.split()
                    value = f"{ahead} ahead, {behind} behind"
                elif label == "Remotes":
                    value = ", ".join(value.splitlines())

        diagnostics.append((label, value))

    return diagnostics


def is_beforepush_hook(hook_path: Path) -> bool:
    """Return whether the hook was installed by BeforePush."""
    if not hook_path.is_file():
        return False

    return BEFOREPUSH_HOOK_MARKER in hook_path.read_text(encoding="utf-8")


def install_pre_push_hook() -> str:
    """Install the BeforePush pre-push hook."""
    hooks_dir = get_hooks_dir()
    hooks_dir.mkdir(parents=True, exist_ok=True)

    hook_path = hooks_dir / "pre-push"

    if hook_path.exists():
        if is_beforepush_hook(hook_path):
            content = hook_path.read_text(encoding="utf-8")
            migrated_content, replacements = re.subn(
                r"(?m)^beforepush(?=\r?$)",
                "beforepush --pre-push || exit $?",
                content,
                count=1,
            )
            if replacements:
                hook_path.write_text(migrated_content, encoding="utf-8")
                return f"BeforePush pre-push hook updated at {hook_path}."
            return "BeforePush pre-push hook is already installed."

        return (
            f"An existing pre-push hook was found at {hook_path}. No changes were made."
        )

    hook_path.write_text(BEFOREPUSH_HOOK_CONTENT, encoding="utf-8")

    # Make the hook executable without changing unrelated permission bits.
    hook_path.chmod(hook_path.stat().st_mode | 0o111)

    return f"BeforePush pre-push hook installed at {hook_path}."


def uninstall_pre_push_hook() -> str:
    """Remove the BeforePush pre-push hook if installed."""
    hooks_dir = get_hooks_dir()
    hook_path = hooks_dir / "pre-push"

    if not hook_path.exists():
        return "BeforePush pre-push hook is not installed."

    if not is_beforepush_hook(hook_path):
        return (
            f"An existing pre-push hook was found at {hook_path}. It was not removed."
        )

    hook_path.unlink()

    return f"BeforePush pre-push hook removed from {hook_path}."
