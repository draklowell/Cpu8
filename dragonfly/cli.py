import argparse
import json
import sys
from dataclasses import asdict
from importlib.metadata import version

from dragonfly.doctor import Check, doctor, exit_code


def print_report(checks: list[Check]) -> None:
    """Print a table and list each suggested command once."""
    print("Dragonfly development environment")
    group = ""
    for check in checks:
        if check.group != group:
            group = check.group
            print(f"\n{group.title()}")
        print(f"  {check.name:<20} {check.status:<14} {check.detail}")
    suggestions = sorted({check.suggestion for check in checks if check.suggestion})
    if suggestions:
        print("\nSuggested commands")
        for command in suggestions:
            print(f"  {command}")


def main() -> int:
    """Run the requested command and return its process exit status."""
    args = sys.argv[1:]
    is_json = "--json" in args
    parser = argparse.ArgumentParser(
        prog="dragonfly",
        description="Inspect the Cpu8 development environment.",
        exit_on_error=False,
        allow_abbrev=False,
        color=False,
        add_help=False,
    )
    parser.add_argument("--version", action="store_true", help="Show the installed version.")
    commands = parser.add_subparsers(dest="command")
    inspect = commands.add_parser(
        "doctor",
        help="Check tools, hardware files and build outputs.",
        description="Check prerequisites and artifacts without building or installing anything.",
        epilog="Example: uv run dragonfly doctor --json",
        add_help=False,
        allow_abbrev=False,
        color=False,
        exit_on_error=False,
    )
    for command in (parser, inspect):
        command.add_argument("-h", "--help", action="store_true", help="Show this help.")
        command.add_argument("--json", action="store_true", help="Write a JSON result to stdout.")
    report: dict[str, object] = {"schema_version": 1}
    try:
        options = parser.parse_args(args)
        if options.help or not args:
            help_text = (inspect if options.command else parser).format_help()
            if not is_json:
                print(help_text, end="")
                return 0
            report["help"] = help_text
            code = 0
        elif options.version:
            installed = version("cpu8")
            if not is_json:
                print(f"dragonfly {installed}")
                return 0
            report["version"] = installed
            code = 0
        elif options.command == "doctor":
            checks = doctor()
            code = exit_code(checks)
            if not is_json:
                print_report(checks)
                return code
            report["checks"] = [asdict(check) for check in checks]
        else:
            raise argparse.ArgumentError(None, "Specify a command. See dragonfly --help.")
    except (argparse.ArgumentError, OSError, ValueError) as error:
        code = 2 if isinstance(error, argparse.ArgumentError) else 1
        print(f"dragonfly: {error}", file=sys.stderr)
        if not is_json:
            return code
        report["error"] = str(error)
    print(json.dumps({**report, "exit_code": code}))
    return code
