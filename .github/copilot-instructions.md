# Repository-wide Copilot Instructions

Follow the repository's root `AGENTS.md` as the source of truth for architecture, development workflow, testing, compatibility, and Git safety rules.

Project facts:
- Python 3.13; Pygame 2.6.1.
- Start from the repository root with `python src/main.py`.
- Run `python -m compileall -q src tests`, focused regression scripts, and `python tests/run_regression.py --timeout 240`.
- Tests are executable scripts named `tests/test_*.py`, not a pytest suite.
- `src/core/game.py` is the central orchestration module and is large/high-impact. Inspect relevant call paths and avoid unrelated refactors.
- Preserve existing gameplay, controls, settings, save compatibility, camera/mouse coordinate behavior, and adaptive resolution.
- Add focused deterministic tests for code changes. Headless tests do not replace manual desktop verification for visual or gameplay-feel changes.
- Work on a dedicated branch and open a pull request. Never merge it or publish a release.
- Do not add secrets, credentials, generated artifacts, or local save files to Git.

Before editing, inspect the relevant files and tests. Keep changes small and task-focused. In the pull request, report what changed, the tests run and their actual results, and any manual checks still needed. Never claim a test or manual check passed unless it was actually run.
