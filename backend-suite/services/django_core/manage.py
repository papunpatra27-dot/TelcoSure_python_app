#!/usr/bin/env python3
# WHY: Line 1 shebang tells Unix/Linux shells to run this script directly using Python 3 from PATH. | DOES: Delegates execution to python3 when run as `./manage.py`. | HOW: Kernel reads `#!` header before parsing Python. | NEXT: Import standard-library OS and CLI argument modules.
import os  # WHY: Need process environment access for Django settings lookup. | DOES: Imports `os` module for `os.environ`. | HOW: Loads stdlib `os` namespace. | NEXT: Import `sys` so CLI arguments (`runserver`, `migrate`) can be forwarded.
import sys  # WHY: Django CLI subcommands arrive via command-line arguments. | DOES: Imports `sys` to read `sys.argv`. | HOW: Binds OS process argv list to `sys.argv`. | NEXT: Define a `main()` entrypoint function wrapping execution.


def main() -> None:  # WHY: Encapsulating CLI boot in `main()` allows clean import without side effects. | DOES: Declares entrypoint returning `None`. | HOW: Defines callable function for script startup. | NEXT: Set the default Django settings module environment variable.
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")  # WHY: Django needs to know which settings file configures DBs and apps. | DOES: Sets `DJANGO_SETTINGS_MODULE` to `"config.settings"` if not already set in shell. | HOW: `setdefault` preserves overrides (e.g. test/prod settings) while providing a safe default. | NEXT: Import Django's management command dispatcher inside `main()`.
    from django.core.management import execute_from_command_line  # WHY: Deferred import keeps module importable even before virtualenv checks. | DOES: Imports Django's core CLI runner function. | HOW: Resolves `execute_from_command_line` from installed `django` package. | NEXT: Invoke the dispatcher with process arguments.

    execute_from_command_line(sys.argv)  # WHY: This single call parses subcommands (`migrate`, `createsuperuser`, etc.) and executes them. | DOES: Dispatches `sys.argv` to the matching Django management command. | HOW: Reads `sys.argv[1:]`, loads `config.settings`, and runs the command handler. | NEXT: Guard `main()` behind `if __name__ == "__main__":`.


if __name__ == "__main__":  # WHY: Prevents `main()` from running if another module imports `manage.py`. | DOES: Checks whether Python launched this file as the primary script. | HOW: Compares built-in `__name__` against `"__main__"`. | NEXT: Call `main()` to run the CLI.
    main()  # WHY: Triggers Django CLI startup when executed directly. | DOES: Executes the `main()` function defined above. | HOW: Transfers control into `main()`. | NEXT: End of CLI entrypoint; all configuration lives in `config/settings.py`.
