# Git Pre-push Hook

BeforePush can run automatically before `git push` using a Git `pre-push` hook.

Instead of running `beforepush` manually before every push, you can let BeforePush manage the hook for you.

The pre-push content checks require Git 2.31 or newer.

## How It Works

When you run:

```bash
git push
```

Git runs the `pre-push` hook before the push and provides the refs being pushed on standard input. BeforePush checks its normal branch-readiness checks and scans added lines in those pushed ref updates; it does not scan the working tree or unrelated history.

The BeforePush hook runs:

```bash
beforepush --pre-push
```

The content checks block added conflict markers (`<<<<<<<`, `>>>>>>>`, and `|||||||`) and likely secrets, including AWS access key IDs, common GitHub and Slack token prefixes, and private-key headers. Newly added `.env` and `.env.*` files are also blocked, except `.env.example`, `.env.sample`, and `.env.template`. Credential-like quoted assignments to `password`, `secret`, `api_key`, or `token` are reported as warnings and do not block the push.

To ignore a line-level content finding, include `beforepush: ignore` on that added line. This does not suppress the check for a newly added `.env` file.

Secret detection uses regular expressions to catch common, obvious leaks only. It can miss secrets and produce false positives, and is not a replacement for a dedicated secret scanner.

If a blocking content finding stops the push, fix the finding before pushing. `git push --no-verify` bypasses the hook when an intentional bypass is necessary.

To include diagnostic details when the hook runs, set `BEFOREPUSH_VERBOSE=1` for the push:

```bash
BEFOREPUSH_VERBOSE=1 git push
```

The hook inherits this environment variable and runs BeforePush in verbose mode. In PowerShell, set `$env:BEFOREPUSH_VERBOSE = "1"` before running `git push`.

If BeforePush exits with a non-zero status because a check fails, the hook returns that status and Git stops the push.

If all checks pass, the push continues normally.

## Install the Hook

From inside a Git repository, run:

```bash
beforepush install-hook
```

BeforePush creates the repository's `pre-push` hook and configures it to run BeforePush automatically.

After installation, you can use:

```bash
git push
```

and BeforePush will run automatically.

Installing the hook again is safe. If the BeforePush hook is already installed, no changes are made.

## Uninstall the Hook

To remove a pre-push hook installed by BeforePush, run:

```bash
beforepush uninstall-hook
```

If BeforePush did not install the existing hook, it will not remove it.

## Existing Hooks

BeforePush does not overwrite an existing `pre-push` hook that it did not install.

If a `pre-push` hook already exists, `beforepush install-hook` leaves it unchanged and reports that an existing hook was found.

This prevents BeforePush from accidentally replacing hooks managed by another tool or created manually.

## Test the Hook

After installing the hook, make a change in your repository and run:

```bash
git push
```

BeforePush will run automatically before Git attempts to push.

If all checks pass, the push continues.

If a check fails, the push is stopped.

## Bypass the Hook

If you intentionally need to push without running the `pre-push` hook, use:

```bash
git push --no-verify
```

This bypasses Git's pre-push hook for that push.

## Notes

Git hooks are local to each repository and are not included when the repository is pushed to GitHub. Each user who wants to use the BeforePush hook must install it locally.

The `beforepush` command must be installed and available in the user's `PATH` when Git runs the hook.
On Linux and macOS, Git runs the installed `#!/bin/sh` hook directly; the project tests this behavior with a local Git push in its Ubuntu CI job.

For example:

```bash
beforepush --version
```

can be used to verify that the command is available.
