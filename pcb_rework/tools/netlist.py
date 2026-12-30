import re
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Netlist:
    """Schematic netlist exported by KiCad.

    Attributes:
        values: Component value for each reference.
        nets: Net name for each pin, written as `U4.12`.
        functions: Pin function for each pin that has one.
    """

    values: dict[str, str]
    nets: dict[str, str]
    functions: dict[str, str]


def parse_sexpr(text: str) -> list:
    """Parse one KiCad S-expression.

    Args:
        text: S-expression source.

    Returns:
        Nested lists of strings.
    """
    stack: list[list] = [[]]
    for token in re.findall(r'"(?:\\.|[^"\\])*"|[()]|[^\s()]+', text):
        if token == "(":
            stack.append([])
        elif token == ")":
            node = stack.pop()
            stack[-1].append(node)
        else:
            stack[-1].append(token[1:-1].replace('\\"', '"') if token[0] == '"' else token)
    return stack[0][0]


def select_children(node: list, key: str) -> list[list]:
    """Select the child expressions with a given first token.

    Args:
        node: Parsed S-expression.
        key: First token of the wanted children.

    Returns:
        Matching children in source order.
    """
    return [child for child in node if isinstance(child, list) and child and child[0] == key]


def read_netlist(path: Path) -> Netlist:
    """Read a netlist in the `kicadsexpr` format.

    Args:
        path: Netlist file.

    Returns:
        Components and pin connections of the schematic.
    """
    root = parse_sexpr(path.read_text())
    components = select_children(select_children(root, "components")[0], "comp")
    values = {
        select_children(component, "ref")[0][1]: select_children(component, "value")[0][1]
        for component in components
    }
    nets, functions = {}, {}
    for net in select_children(select_children(root, "nets")[0], "net"):
        for node in select_children(net, "node"):
            reference = select_children(node, "ref")[0][1]
            pin = f"{reference}.{select_children(node, 'pin')[0][1]}"
            nets[pin] = select_children(net, "name")[0][1]
            function = select_children(node, "pinfunction")
            if function:
                functions[pin] = function[0][1]
    return Netlist(values, nets, functions)


def is_open(net: str) -> bool:
    """Check whether a net name marks an unconnected pin.

    Args:
        net: Net name, empty for pads without a net.

    Returns:
        True for pins without a connection.
    """
    return not net or net.startswith("unconnected-")


def is_external(net: str) -> bool:
    """Check whether a net is available off the processor boards.

    Args:
        net: Net name.

    Returns:
        True for VCC, GND and the clock in either polarity.
    """
    return re.sub(r"[/~{}]", "", net).upper() in {"VCC", "GND", "CLK"}


def reference_of(pin: str) -> str:
    """Get the component reference of a pin.

    Args:
        pin: Pin written as `U4.12`.

    Returns:
        Component reference.
    """
    return pin.split(".")[0]
