import argparse
import os
import sys
from importlib.metadata import version

from checks import CheckStatus, run_checks
from content_checks import check_pushed_content
from git import install_pre_push_hook, uninstall_pre_push_hook
from output import console, display_results
from sizes import format_file_size, parse_file_size


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Check whether your Git branch is ready before pushing or opening a PR."
    )

    parser.add_argument(
        "command",
        nargs="?",
        choices=["install-hook", "uninstall-hook"],
        help="Install or uninstall the BeforePush pre-push hook.",
    )

    parser.add_argument(
        "--target",
        default="main",
        help="Target branch to compare against (default: main)",
    )

    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        default=os.environ.get("BEFOREPUSH_VERBOSE", "").lower()
        in {"1", "true", "yes", "on"},
        help="Show Git repository and check diagnostics.",
    )

    parser.add_argument(
        "--max-file-size",
        type=parse_file_size,
        default=5 * 1024 * 1024,
        metavar="SIZE",
        help=(
            "Warn about newly staged files larger than SIZE "
            f"(default: {format_file_size(5 * 1024 * 1024)}; supports bytes, KB, or MB)"
        ),
    )

    parser.add_argument(
        "--check-commit-messages",
        action="store_true",
        help=(
            "Check subjects for commits ahead of the target branch "
            "(non-empty and at most 72 characters)."
        ),
    )

    parser.add_argument(
        "--pre-push",
        action="store_true",
        help=argparse.SUPPRESS,
    )

    parser.add_argument(
        "--version",
        action="version",
        version=f"beforepush {version('before-push')}",
    )

    args = parser.parse_args()

    if args.command == "install-hook":
        try:
            print(install_pre_push_hook())
        except RuntimeError as error:
            print(f"Error: {error}", file=sys.stderr)
            return 1

        return 0

    if args.command == "uninstall-hook":
        try:
            print(uninstall_pre_push_hook())
        except RuntimeError as error:
            print(f"Error: {error}", file=sys.stderr)
            return 1

        return 0

    with console.status("[bold cyan]Running checks...[/bold cyan]", spinner="dots"):
        if args.check_commit_messages:
            results = run_checks(
                args.target,
                args.max_file_size,
                check_commit_messages_enabled=True,
            )
        else:
            results = run_checks(args.target, args.max_file_size)
        if args.pre_push:
            results.extend(check_pushed_content(sys.stdin, args.target))
    display_results(results, args.target, verbose=args.verbose)

    return int(any(result.status == CheckStatus.FAIL for result in results))


if __name__ == "__main__":
    sys.exit(main())
