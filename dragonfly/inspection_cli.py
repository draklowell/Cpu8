import argparse
from dataclasses import asdict

from dragonfly.netlist import Module, Terminal, inspect_module, list_modules


def add_inspection_commands(parser: argparse.ArgumentParser) -> None:
    """Register read-only CADSTAR queries.

    Args:
        parser: The inspect command parser.
    """
    commands = parser.add_subparsers(dest="query")
    for name, arguments, description in [
        ("modules", [], "List available CADSTAR exports and missing targets."),
        ("module", ["module"], "List components and nets on one board."),
        ("component", ["module", "reference"], "Show a part and its recorded connections."),
        ("pin", ["module", "reference", "pin"], "Show the net and other terminals at a pin."),
        ("net", ["module", "net"], "Show every terminal on an exact net name."),
    ]:
        command = commands.add_parser(
            name,
            help=description,
            description=description,
            add_help=False,
            color=False,
            exit_on_error=False,
            allow_abbrev=False,
        )
        command.set_defaults(help_parser=command, identifiers=arguments)
        command.add_argument("-h", "--help", action="store_true", help="Show this help.")
        command.add_argument("--json", action="store_true", help="Write a JSON result to stdout.")
        for argument in arguments:
            command.add_argument(argument, nargs="?", help=f"Exact {argument} identifier.")


def format_terminals(terminals: list[Terminal]) -> str:
    """Format terminals in file order.

    Args:
        terminals: Original component and pin pairs.

    Returns:
        A space-separated list of qualified pins.
    """
    return " ".join(f"{terminal.component}.{terminal.pin}" for terminal in terminals)


def module_summary(board: Module, is_json: bool) -> dict[str, object]:
    """List the component declarations and net sizes for one module.

    Args:
        board: Source module.
        is_json: Whether to return structured fields.

    Returns:
        Component and net summaries for the CLI envelope.
    """
    report: dict[str, object] = {}
    components = board.raw.components
    nets = board.raw.nets
    if is_json:
        report["components"] = [
            {"reference": ref, "value": value, "footprint": footprint}
            for ref, (value, footprint) in components.items()
        ]
        report["nets"] = [
            {"name": name, "terminal_count": len(pins)} for name, pins in nets.items()
        ]
    else:
        print(f"\nComponents ({len(components)})")
        for ref, (value, footprint) in components.items():
            print(f"  {ref:<18} {value:<24} {footprint}")
        print(f"\nNets ({len(nets)})")
        for name, pins in nets.items():
            print(f"  {len(pins):>4} terminals  {name}")
    return report


def inspect_records(options: argparse.Namespace, is_json: bool) -> dict[str, object]:
    """Render one inspection as text or structured fields.

    Args:
        options: Parsed inspection arguments.
        is_json: Whether to return structured fields for JSON serialization.

    Returns:
        Result fields for the CLI envelope.
    """
    report: dict[str, object] = {}
    for identifier in options.identifiers:
        if getattr(options, identifier) is None:
            raise argparse.ArgumentError(None, f"Missing {identifier} for inspect {options.query}")
    if options.query == "modules":
        modules = list_modules()
        if is_json:
            return {"modules": [asdict(item) for item in modules]}
        for item in modules:
            print(f"{item.module:<24} {item.source}{'' if item.available else ' (missing)'}")
        return report

    board = inspect_module(options.module)
    if is_json:
        report.update(module=board.module, source=board.source)
    header = f"Module: {board.module}\nSource: {board.source}"

    if options.query == "module":
        if not is_json:
            print(header)
        report.update(module_summary(board, is_json))
    elif options.query == "component":
        component = board.component(options.reference)
        if is_json:
            report.update(asdict(component))
        else:
            print(header)
            print(f"Component: {component.reference}\nValue: {component.value}")
            print(f"Footprint: {component.footprint}")
            print("\nPin     Net                             Connected to")
            for pin in component.pins:
                print(f"{pin.number:<7} {pin.net:<31} {format_terminals(pin.connections)}")
    elif options.query == "pin":
        pin = board.pin(options.reference, options.pin)
        if is_json:
            report.update(reference=options.reference, **asdict(pin))
        else:
            print(header)
            print(f"Pin: {options.reference}.{pin.number}\nNet: {pin.net}")
            print(f"Connected to: {format_terminals(pin.connections)}")
    elif options.query == "net":
        terminals = board.net(options.net)
        if is_json:
            report.update(net=options.net, terminals=[asdict(item) for item in terminals])
        else:
            print(header)
            print(f"Net: {options.net}\nTerminals: {format_terminals(terminals)}")
    return report
