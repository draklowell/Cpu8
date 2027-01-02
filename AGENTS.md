# AGENTS.md

## Development Workflow

1. Inspect relevant code and configuration before making changes. Follow existing project conventions.
2. Make the smallest coherent change that solves the task. Avoid unrelated refactoring and unnecessary abstractions.
3. Use `uv` exclusively for Python environments and dependency management. Run project commands through `uv run`.
4. Update `pyproject.toml` and `uv.lock` together when changing dependencies.
5. Run relevant tests and quality checks after modifications. Never claim a check passed unless it was executed.
6. Report changes, verification results, and remaining issues concisely.
7. Never stage, commit, push, or create branches unless explicitly requested.
8. Prefer existing project tooling over ad hoc scripts. When an operation is likely to be repeated, consider whether it belongs in the Makefile or Dragonfly CLI.

## Project Knowledge Base

`docs/` holds the shared project documentation. `.artifacts/` is a local, ignored directory for the working notes of AI coding agents. It can be missing in a fresh checkout.

1. Read the relevant documents in `docs/` before starting non-trivial tasks: `docs/architecture/` for the CPU and its instruction set, `docs/hardware-revisions.md` for the manufactured boards, `docs/bugs/` for known defects.
2. Check in `docs/software-models.md` whether the emulator or simulator can be used as evidence.
3. If `.artifacts/README.md` exists, read it and reuse recorded investigations instead of repeating them.
4. Keep plans, investigation logs and intermediate results in `.artifacts/`. Copy results that are verified and useful to other contributors to `docs/`. CPU defects always belong in `docs/bugs/`.
5. Never commit `.artifacts/`.
6. Check information that may be outdated against the current source. Source files and verified evidence take precedence over documentation.
7. Distinguish verified facts, assumptions and open questions. Do not store credentials or machine-specific information.

## Python Style

1. Target Python 3.14. Write clean, idiomatic, readable Python.

2. Add parameter and return type annotations to every function and method. Prefer built-in types such as `list`, `dict`, `tuple`, and `str`, and modern unions such as `str | None`.

3. Do not use `from __future__ import annotations`. Avoid importing `typing` when built-in syntax is sufficient.

4. Prefer comprehensions and standard Python constructs when they improve readability.

5. Do not add code comments. Prefer expressive naming and straightforward implementations.

6. Avoid leading underscores in variable and function names unless they indicate private class members or are required by Python protocols or external APIs.

7. Use `pathlib` for filesystem operations.

8. Keep functions focused and avoid unnecessary classes, wrappers, and helper functions.

9. Do not use wildcard imports. Use default import names or import specific classes and functions. Avoid aliasing unless necessary to avoid name conflicts or improve clarity.

10. Limit the length of lines to 100 characters, as required by the Ruff configuration. For long strings, use implicit concatenation with parentheses instead of backslashes. Avoid using `# noqa` to bypass style checks.

11. When introducing runtime configuration or secrets, read environment variables and `.env` configuration using `decouple` via `from decouple import config`.

12. For all Python scripts and modules, use `logging` to log messages. Use `info` level for normal operation messages, where processing takes a long time. Avoid using `print()` for logging or debugging. For each standalone script, configure logging to output to stdout with a timestamp, log level, and logger name as follows:

    ```python
    import logging
    import sys

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
        stream=sys.stdout,
        force=True,
    )
    ```

13. Keep imports at module scope. Use imports inside functions, methods, or other local scopes only for optional functionality that requires optional dependencies.

14. Apply these conventions to new and modified code. Do not perform repository-wide style cleanup unless explicitly requested.

## Naming Conventions

1. Use snake_case for variables, functions, and methods. Use PascalCase for classes. Use UPPER_SNAKE_CASE for constants. Prefix internal or private class attributes and methods with a single underscore.
2. For boolean variables, use names that clearly indicate their meaning. Always use prefixes such as `is_`, `has_`, `can_`, or `should_`.
3. Use strong verbs that describe the exact action being performed. Avoid ambiguous names like `process_data()`, `handle_event()`, or `do_work()`.
4. Use descriptive nouns for classes that define the entity's exact role. Avoid vague suffixes like `Manager`, `Handler`, or `Processor`.
5. Avoid arbitrary abbreviations, but accept domain-standard acronyms. Standard mathematical or index variables such as `i`, `j`, `x`, and `y` are acceptable for simple iterations or coordinate math. Always use `_` for throwaway variables in unpacks or loops.

## Docstrings

1. Add docstrings to all public functions, methods, and classes.
2. Do not add docstrings to private functions, private methods, private classes, special methods, any code in Jupyter notebooks, or in the header of a file.
3. Use imperative mood for function and method docstrings. Use descriptive mood for class docstrings.
4. For parameters, attributes, and return values, provide a one-sentence description, unless the type is nested or complex, in which case provide a brief description of the structure and contents.
5. For large functions that have more than 60 lines of code, include a brief description of the algorithm between the summary and the `Args` section. Use blank lines to separate the summary, algorithm description, and `Args` section.
6. Use modified Google-style docstrings with a 1-to-3 sentence summary. Do not include types in the docstring, as they are already specified in the function signature.
7. Do not use a `Raises` section in docstrings. For important exceptions, include them in the summary or algorithm description instead. Include only exceptions that are relevant, important, and require the caller to handle them explicitly.

Example of docstrings:

```python
def function(param1: int, param2: str) -> bool:
    """{1-3 sentence summary of the function}

    {brief description of the algorithm if the function is large}

    Args:
        param1: {description of param1}.
        param2: {description of param2}.

    Returns:
        {description of the return value}.
    """
```

```python
def generator(param1: int) -> Generator[int, None, None]:
    """{1-3 sentence summary of the generator function}

    Args:
        param1: {description of param1}.

    Yields:
        {description of the yielded values}.
    """
```

```python
class Example:
    """{1-3 sentence summary of the class}

    Attributes:
        value: {description of the attribute}.

    Args:
        value: {description of the constructor argument}.
    """

    def __init__(self, value: int) -> None:
        self.value = value

    def method(self, param1: int) -> bool:
        """{1-3 sentence summary of the method}

        Args:
            param1: {description of param1}.

        Returns:
            {description of the return value}.
        """
```

## Simplicity and Error Handling

1. Prefer simple code over defensive boilerplate.
2. Assume internal inputs satisfy documented contracts. Do not repeatedly validate values already guaranteed by the calling code.
3. Avoid speculative `if` checks, redundant `raise` statements, and excessive `try/except` blocks.
4. Validate inputs at meaningful system boundaries, especially when reading external data, configuration, or API responses.
5. Catch exceptions only when recovery or useful additional context is possible. Never silently swallow errors.
6. Do not use catch-all and reraise patterns for cleanup. Use context managers where possible and `try/finally` otherwise.
7. Do not use `assert` for production input validation. Use normal pytest assertions in tests.
8. Do not introduce fallback behavior unless it is explicitly required.

## Tooling and Verification

| Purpose                      | Tool       |
| ---------------------------- | ---------- |
| Dependencies and environment | uv         |
| Configuration and secrets    | decouple   |
| Formatting                   | Ruff       |
| Import sorting               | Ruff       |
| Linting                      | Ruff       |
| Static type checking         | ty         |
| Tests                        | pytest     |
| Git hooks                    | pre-commit |
| Markdown formatting          | mdformat   |

Use the existing configuration instead of introducing alternative tooling.

After relevant Python changes, run `make -k check` and `make test`. The underlying Python checks are:

```bash
uv run ruff check .
uv run ruff format --check .
uv run ty check
uv run pytest
```

Use `uv run pre-commit run --all-files` for complete repository validation in a disposable checkout. Formatting hooks modify files in place.

Report failures rather than weakening checks to make them pass. Distinguish pre-existing failures from failures introduced by the current changes.

## Makefile

1. Use the root `Makefile` as the entry point for common development, build, setup, testing, and verification commands.
2. Keep targets focused, concise, and human-readable. Use descriptive target names that clearly indicate the operation being performed.
3. Declare targets that do not produce files as `.PHONY`.
4. Reuse existing targets and tooling instead of duplicating command sequences.
5. Run Python tools through `uv run`. Use `uv sync` to install and synchronize dependencies.
6. Use variables for repeated paths, configurable commands, and build directories.
7. Use `$(MAKE)` for recursive Make invocations.
8. Keep configuration and platform-specific paths configurable. Do not hardcode personal filesystem paths or machine-specific settings.
9. Do not add decorative comments, section banners, verbose output messages, or unnecessary shell abstractions.
10. Ensure failed commands propagate their exit status. Do not suppress errors to make targets appear successful.
11. Keep setup operations idempotent. Make destructive operations explicit and separate from ordinary setup and build targets.
12. Do not introduce targets for hypothetical workflows. Add targets only when they represent useful and existing project operations.

## Dragonfly CLI

1. Use `dragonfly` as the command-line interface for project-specific operations. Run it through `uv run dragonfly`.
2. Inspect existing commands with `uv run dragonfly --help` before introducing new commands or standalone scripts.
3. Prefer extending existing commands when the requested functionality belongs to an existing operation.
4. Keep command names concise, descriptive, and consistent. Use subcommands to group related operations.
5. Keep argument parsing and output formatting separate from application logic. Application functions must remain usable independently of the CLI.
6. Reuse existing implementations and command-line tools. Do not duplicate functionality or introduce parallel implementations.
7. Provide concise human-readable output by default and structured output through `--json` for commands that return data.
8. Write command results to stdout and diagnostics to stderr. Do not include logging messages, progress indicators, or terminal formatting in JSON output.
9. Keep command output deterministic and suitable for automated consumption. Avoid interactive prompts unless explicitly required.
10. Return meaningful exit codes. Preserve failures from underlying tools and distinguish missing prerequisites from verification failures.
11. Resolve project paths consistently. Do not depend on personal filesystem paths or require users to manually change directories between commands.
12. Keep inspection and diagnostic commands read-only. Make operations that modify files explicit.
13. Document command arguments, expected behavior, and relevant examples through command help. Keep documentation consistent with the implementation.
14. Add focused tests for command behavior, structured output, and relevant failure cases.
15. Do not introduce placeholder commands, unused abstractions, speculative interfaces, or commands without a concrete use case.
16. Keep environment setup, compilation, formatting, linting, and development workflows in the Makefile. Avoid duplicating application logic between the Makefile and the CLI.
17. Keep reusable operations independent of argument parsing, stdout and process exits. Reuse source records and carry their origin through structured results.
18. Preserve exact module, reference, pin and net identifiers. Keep raw CADSTAR evidence, simulated connectivity and recorded observations distinct.
19. Keep the versioned JSON envelope stable. Use deterministic ordering and explicit units. Report missing evidence separately from measured values.
20. Add a planned Python signature only when explicitly requested and documented in [the CLI design](docs/cli-api.md). Include typed arguments, a return type, a TODO and an unconditional `NotImplementedError`. Register the command only after implementing and testing it.
21. Compare observations at documented boundaries. Record both sources and the first differing field. Do not assume either side is correct.

## CPU Bug Reports

1. Known CPU bugs are recorded in `docs/bugs/`, one file per bug. `docs/bugs/README.md` summarizes them and shows which components are affected.
2. Check the existing reports before debugging CPU behavior, changing the Logisim model, schematics, PCB layouts or microcode, and before preparing boards for fabrication.
3. When a CPU bug is found, fixed or reworked, add or update its report and the summary table in the same change. Follow `.claude/skills/cpu-bugs/SKILL.md`, and read it before investigating, modifying or resolving a CPU defect.
4. Do not assume that a schematic fix applies to the real boards. The fabricated boards match the gerbers in commit `61b65db`.

## Writing

1. Write concise, technical explanations without unnecessary repetition.
2. Do not use em dashes, en dashes, or semicolons as prose punctuation.
3. Keep terminology consistent.
4. Prefer clear descriptions of assumptions, decisions, and results over generic commentary.
5. Avoid promotional language, unnecessary summaries, and statements that do not provide useful information.
6. Write repository documentation in English and preserve existing terminology.
7. Do not reference local files in documentation. This includes `.artifacts/`, ignored or untracked files, scratch directories and absolute paths on a personal machine. Reference only files tracked in the repository or public URLs. If a local file contains necessary information, copy that information into the document. Generated files may be named together with the command that creates them.

## Git Conventions

Use Conventional Commits with these prefixes:

`feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `build:`, `ci:`, `chore:`.

Commit subjects should describe the change. Commit bodies should explain why the change was made, including important reasoning and tradeoffs, rather than repeating the diff.

Do not combine unrelated changes into one commit. Do not create commits unless explicitly instructed. Do not add yourself as a coauthor to the commit message.

### Issue and Pull Request Labels

1. Use only existing repository labels when creating or updating issues and pull requests. Do not create or rename labels.
2. Use one existing type label such as `feature`, `bug`, `chore`, `docs` or `test` to describe the primary purpose of an issue or pull request.
3. Apply all relevant `domain::` labels to identify affected project components.
4. Apply at most one `priority::` label. Set priorities only when explicitly requested or supported by the established project priorities.
5. Use existing labels to identify outstanding requirements for reproducing, investigating, implementing, or verifying a change.
6. Use `investigation` for technical problems whose root cause has not been established.
7. Remove an outstanding requirement label once its requirement has been met.
8. Leave a category unset if no existing label applies.
9. Use exact repository names. Use `domain::` and `module::` for scope and `priority::` for priority.
10. Preserve unrelated labels when updating existing issues or pull requests.

## Code Changes and Cleanup

1. All substantial code changes must pass the relevant test suite, formatting, linting, and static type checks.
2. Preserve existing functionality unless the task explicitly requires changing it.
3. When replacing an implementation, remove obsolete functions, classes, imports, configuration, and references that are no longer used.
4. Do not leave commented-out implementations, redundant wrappers, or compatibility code that serves no purpose.
5. Update affected tests when behavior or interfaces change. Add focused tests for new functionality and important regressions.
6. Prefer modifying existing code over introducing parallel implementations of the same behavior.
7. Keep changes minimal, readable, idiomatic, and consistent with project conventions.
8. Do not perform unrelated cleanup outside the task scope.
9. Before removing code, verify that it is no longer referenced by relevant callers, tests, or supported interfaces.
10. Do not suppress type errors, disable tests, or weaken quality checks to make changes pass.
11. If verification fails, investigate issues introduced by the change. Report pre-existing failures separately.
12. Do not describe a task as complete when required checks are failing or have not been executed. State the remaining blockers explicitly.
