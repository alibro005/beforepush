import re
from typing import TextIO

import git
from checks import CheckResult, CheckStatus

CONFLICT_MARKER = re.compile(r"^(?:<<<<<<<|>>>>>>>|\|\|\|\|\|\|\|)(?: |$)")
AWS_ACCESS_KEY = re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b")
GITHUB_TOKEN = re.compile(
    r"\b(?:gh[pousr]_[A-Za-z0-9_]{10,}|github_pat_[A-Za-z0-9_]{10,})"
)
SLACK_TOKEN = re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}")
PRIVATE_KEY_HEADER = re.compile(
    r"-----BEGIN(?: [^-]+)? PRIVATE KEY-----",
    re.IGNORECASE,
)
GENERIC_CREDENTIAL = re.compile(
    r"""(?i)\b(password|secret|api_key|token)\b["']?\s*[:=]\s*(['"`])([^'"`\r\n]{12,})\2"""
)
IGNORE_MARKER = "beforepush: ignore"
ENV_EXAMPLES = {".env.example", ".env.sample", ".env.template"}


def _is_new_env_file(path: str, status: str) -> bool:
    name = path.rsplit("/", 1)[-1]
    return (
        status == "A"
        and (name == ".env" or name.startswith(".env."))
        and name not in ENV_EXAMPLES
    )


def _check_update(
    local_sha: str,
    remote_sha: str,
    target: str,
) -> tuple[list[str], list[str]]:
    blocking: list[str] = []
    warnings: list[str] = []

    for file in git.get_pushed_file_changes(local_sha, remote_sha, target):
        if _is_new_env_file(file.path, file.status):
            blocking.append(
                f"{file.path}: newly added environment file; "
                "remove secrets before pushing."
            )

        for line_number, line in file.added_lines:
            if IGNORE_MARKER in line:
                continue

            if CONFLICT_MARKER.match(line):
                blocking.append(f"{file.path}:{line_number}: conflict marker added.")

            secret_match = (
                AWS_ACCESS_KEY.search(line)
                or GITHUB_TOKEN.search(line)
                or SLACK_TOKEN.search(line)
            )
            if secret_match:
                masked = f"{secret_match.group(0)[:4]}****"
                blocking.append(
                    f"{file.path}:{line_number}: likely secret detected "
                    f"({masked}); remove it before pushing."
                )
            elif PRIVATE_KEY_HEADER.search(line):
                blocking.append(
                    f"{file.path}:{line_number}: private-key header detected; "
                    "remove it before pushing."
                )

            credential_match = GENERIC_CREDENTIAL.search(line)
            if credential_match:
                masked = f"{credential_match.group(3)[:4]}****"
                warnings.append(
                    f"{file.path}:{line_number}: possible {credential_match.group(1)} "
                    f"assignment ({masked}); verify that it is not a credential."
                )

    return blocking, warnings


def check_pushed_content(updates: TextIO, target: str) -> list[CheckResult]:
    """Check added lines for all ref updates supplied to a pre-push hook."""
    blocking: list[str] = []
    warnings: list[str] = []

    try:
        for line in updates:
            fields = line.split()
            if not fields:
                continue
            if len(fields) != 4:
                raise RuntimeError("Git supplied a malformed pre-push ref update.")

            _, local_sha, _, remote_sha = fields
            if local_sha and all(character == "0" for character in local_sha):
                continue

            update_blocking, update_warnings = _check_update(
                local_sha,
                remote_sha,
                target,
            )
            blocking.extend(update_blocking)
            warnings.extend(update_warnings)
    except (OSError, RuntimeError) as error:
        return [
            CheckResult(
                name="Pushed content",
                status=CheckStatus.FAIL,
                message=f"Could not inspect pushed content: {error}",
            )
        ]

    results = []
    if blocking:
        details = "\n".join(f"- {finding}" for finding in blocking)
        results.append(
            CheckResult(
                name="Pushed content",
                status=CheckStatus.FAIL,
                message=(
                    f"{details}\n"
                    "Use 'git push --no-verify' to bypass the hook if necessary."
                ),
            )
        )
    else:
        results.append(
            CheckResult(
                name="Pushed content",
                status=CheckStatus.PASS,
                message="No blocking content findings in the pushed ref updates.",
            )
        )

    if warnings:
        results.append(
            CheckResult(
                name="Possible credentials",
                status=CheckStatus.WARNING,
                message="\n".join(f"- {finding}" for finding in warnings),
            )
        )

    return results
