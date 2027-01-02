# BeforePush

[![PyPI version](https://img.shields.io/pypi/v/before-push.svg)](https://pypi.org/project/before-push/)
[![Python versions](https://img.shields.io/pypi/pyversions/before-push.svg)](https://pypi.org/project/before-push/)
[![PyPI Downloads](https://img.shields.io/pypi/dm/before-push)](https://pypistats.org/packages/before-push)
[![GitHub stars](https://img.shields.io/github/stars/alibro005/beforepush)](https://github.com/alibro005/beforepush/stargazers)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Tests](https://github.com/alibro005/beforepush/actions/workflows/test.yml/badge.svg)](https://github.com/alibro005/beforepush/actions/workflows/test.yml)

<p align="center">
  <img src="https://raw.githubusercontent.com/alibro005/beforepush/main/docs/assets/beforepush.svg" alt="BeforePush logo" width="160">
</p>

<p align="center">
  <strong>Catch Git problems before you push.</strong>
  <br>
  A lightweight Python CLI that checks your branch readiness and helps catch common issues before pushing or opening a pull request.
</p>

<p align="center">
  <a href="https://alibro005.github.io/beforepush/">Documentation</a> ·
  <a href="https://pypi.org/project/before-push/">PyPI</a> ·
  <a href="https://github.com/alibro005/beforepush/issues">Report an Issue</a>
</p>

## Demo

<p align="center">
  <img src="https://raw.githubusercontent.com/alibro005/beforepush/main/docs/assets/demo.gif" alt="BeforePush CLI demonstration" width="850">
</p>

## Why BeforePush?

Before pushing code or opening a pull request, developers often need to check their current branch, working tree, upstream configuration, and synchronization with the target branch.

BeforePush brings these checks into one simple command and can automatically run additional checks through a Git pre-push hook.

## Features

### Branch Readiness

- Verify that the current directory is a Git repository.
- Display the current branch.
- Detect uncommitted and untracked changes.
- Check upstream branch configuration.
- Detect whether the current branch is behind its target branch.
- Support custom target branches.

### Pre-push Protection

- Automatically run checks before `git push` using a Git pre-push hook.
- Check pushed additions for merge conflict markers.
- Detect common patterns associated with accidentally exposed secrets.
- Warn about credential-like assignments.
- Warn about newly staged files exceeding the configurable size limit (5 MB by default).

### Developer Experience

- Detailed repository and Git-state diagnostics with `--verbose` or `-v`.
- Clean, readable terminal output powered by [Rich](https://github.com/Textualize/rich).
- Configurable file-size threshold.

## Installation

Install BeforePush directly from PyPI:

```bash
pip install before-push
```

## Quick Start

Navigate to any Git repository and run:

```bash
beforepush
```

Check against a specific target branch:

```bash
beforepush --target develop
```

For additional options, including `--max-file-size` and pre-push hook setup, see the [documentation](https://alibro005.github.io/beforepush/).

## Security Checks

BeforePush performs lightweight checks on pushed additions to identify:

- Common merge conflict markers.
- Recognizable secret patterns.
- Credential-like assignments.

You can suppress line-level content findings for a particular line by adding:

```python
API_KEY = "example"  # beforepush: ignore
```

**Note:** These checks use regular expressions to identify common, obvious patterns. They are not a replacement for dedicated secret-scanning tools and cannot guarantee detection of all exposed credentials.

## Requirements

- Python 3.10 or newer.
- Git 2.31 or newer (required for pre-push content checks using `git log --diff-merges`).

## Documentation

Visit the [BeforePush Documentation](https://alibro005.github.io/beforepush/) for:

- Detailed command usage.
- Configuration options.
- File-size threshold customization.
- Git pre-push hook installation and setup.
- Additional examples and explanations.

## Contributing

Contributions are welcome!

Whether it's reporting bugs, suggesting improvements, or submitting code, your contributions help make BeforePush better.

See [CONTRIBUTING.md](CONTRIBUTING.md) for development setup, testing instructions, and contribution guidelines.

## Star History

<p align="center">
  <a href="https://www.star-history.com/#alibro005/beforepush&Date">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/svg?repos=alibro005/beforepush&type=Date&theme=dark" />
      <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/svg?repos=alibro005/beforepush&type=Date" />
      <img alt="Star History Chart" src="https://api.star-history.com/svg?repos=alibro005/beforepush&type=Date" />
    </picture>
  </a>
</p>

## Contributors

Thanks to everyone who contributes to BeforePush! ❤️

<a href="https://github.com/alibro005/beforepush/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=alibro005/beforepush&v=2" />
</a>


## Scope

BeforePush focuses on local Git branch readiness and lightweight pre-push checks.

It does not create or merge pull requests, authenticate with GitHub, perform code reviews, manage remote repositories, or modify Git history.

## License

This project is licensed under the [MIT License](LICENSE).
