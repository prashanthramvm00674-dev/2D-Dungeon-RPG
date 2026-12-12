# Contributing and development workflow

This project uses focused branches, GitHub issues, an optional AI coding agent, pull requests, and automated regression checks. Keep `main` releasable: do not develop directly on it.

## Branch naming and pull requests

Use feature branches for gameplay or UI work, fix branches for bug fixes, automation branches for tooling, and test branches for test-only changes.

Open a pull request targeting `main`. Describe the scope, risks, test results, and any manual gameplay checks. Review the complete diff and successful CI checks before merging.

## AI-assisted development

The repository includes:
- `AGENTS.md`: project architecture, safety boundaries, implementation method, and required completion report for coding agents.
- `.github/copilot-instructions.md`: GitHub Copilot repository-wide instructions.
- `.github/agents/dungeon-rpg-developer.agent.md`: specialized Pygame development agent profile.
- `.github/ISSUE_TEMPLATE/agent-development.yml`: structured, agent-ready issue template.
- `.github/workflows/copilot-setup-steps.yml`: prepares Python 3.13 and Pygame in the Copilot cloud-agent environment when that environment uses GitHub Actions.

To start an agent-assisted task:
1. Create a GitHub issue using the **Development task (agent-ready)** template. Give it clear, observable acceptance criteria and constraints.
2. On GitHub, assign the issue to **Copilot**. Select the **Dungeon RPG Developer** custom agent when offered, and add any task-specific context.
3. Review the agent's pull request. Check the actual diff, focused tests, full regression report, and any requested desktop gameplay checks.
4. Merge only after you are satisfied with the implementation and validation.

GitHub Copilot cloud agent is an optional provider integration and requires an eligible paid Copilot plan with cloud agent enabled. Repository files prepare and guide the agent; they do not grant a Copilot subscription or enable the service in account settings. The `copilot-setup-steps.yml` setup file is only picked up by Copilot after it is merged into the default branch.

For a task started with Copilot's cloud-agent prompt interface, choose this repository and the **Dungeon RPG Developer** profile, then ask it to create a pull request. The same repository instructions and safety requirements apply.

## Local setup

From the repository root in PowerShell:

    python -m venv .venv
    .\.venv\Scripts\Activate.ps1
    python -m pip install --upgrade pip
    python -m pip install -r requirements.txt

Run the game:

    python src\main.py

## Run checks

Compile the source and tests:

    python -m compileall -q src tests

Run every regression script discovered under `tests/test_*.py`:

    python tests\run_regression.py

Run one or more specific tests:

    python tests\run_regression.py --test test_boss_encounter.py
    python tests\run_regression.py --test test_boss_encounter.py --test test_persistence.py

The runner sets SDL's dummy video and audio drivers for headless test execution. It writes per-test logs, a Markdown summary, and JSON results to `artifacts/test-reports/`. That folder is generated output and is excluded from Git.

## Continuous integration and releases

GitHub Actions runs the regression suite on Python 3.13 on Ubuntu and Windows for pushes to supported development branches and for pull requests targeting `main`. The test runner discovers `test_*.py` scripts automatically, so newly added tests join CI without maintaining a second list.

The Windows packaging workflow also builds a standalone ZIP on pull requests targeting `main`. Starting the packaging workflow manually, or pushing a version tag such as `v1.1.0`, runs the full regression suite before building. Version tags publish the tested ZIP as a GitHub Release asset.

## Change safety

- Keep changes focused and avoid unrelated refactors.
- Add or update regression tests for bug fixes and new behaviour.
- Preserve existing save data, settings, and controls unless the task explicitly requires otherwise.
- Never treat a headless graphics test as a replacement for checking the game on a real Windows desktop.
- Do not automatically merge agent-generated pull requests or publish releases.
- Never commit secrets, local save files, caches, generated reports, or build output.
