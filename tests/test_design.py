import inspect
import subprocess
import sys
from pathlib import Path
from typing import get_type_hints

import pytest

from dragonfly import cli, execution, exports, microcode, signals, trace, verify

PLANNED = [
    exports.export_netlist,
    exports.validate_netlist,
    exports.compare_netlists,
    microcode.inspect_instruction,
    microcode.generate_microcode,
    microcode.decode_microcode,
    microcode.inspect_microcode,
    microcode.validate_microcode,
    signals.trace_physical,
    signals.trace_logical,
    signals.observe_signal,
    execution.run_program,
    trace.inspect_trace,
    trace.compare_traces,
    trace.inspect_waveform,
    trace.compare_waveforms,
    verify.verify_instruction,
    verify.verify_module,
    verify.verify_program,
]


@pytest.mark.parametrize("operation", PLANNED, ids=[operation.__name__ for operation in PLANNED])
def test_planned_contract(operation: object) -> None:
    """Check annotations and require unfinished operations to fail before touching inputs."""
    assert inspect.isfunction(operation)
    signature = inspect.signature(operation)
    assert set(get_type_hints(operation)) == {*signature.parameters, "return"}
    assert "TODO" in (operation.__doc__ or "")
    inputs = {
        name: object()
        for name, parameter in signature.parameters.items()
        if parameter.default is inspect.Parameter.empty
    }
    with pytest.raises(NotImplementedError, match=operation.__name__):
        operation(**inputs)


def test_imports(tmp_path: Path) -> None:
    """Import all application modules in a fresh interpreter without invoking any tools."""
    script = """
import sys

def reject_effects(event: str, args: tuple[object, ...]) -> None:
    if event in {"subprocess.Popen", "os.system", "os.chdir", "os.mkdir", "os.remove"}:
        raise RuntimeError(event)
    if event == "open" and isinstance(args[1], str) and set(args[1]) & set("wax+"):
        raise RuntimeError(event)

sys.addaudithook(reject_effects)
from dragonfly import comparison, execution, microcode, exports, signals, trace, verify, cli
assert "simulator.debug" not in sys.modules
assert "microcode.generate" not in sys.modules
"""
    result = subprocess.run(
        [sys.executable, "-IB", "-c", script],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=True,
    )
    assert not result.stdout
    assert not result.stderr
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("args", [[], ["inspect"]])
def test_command_surface(
    args: list[str], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Expose only the implemented commands in help."""
    monkeypatch.setattr(sys, "argv", ["dragonfly", *args, "--help"])
    assert cli.main() == 0
    output = capsys.readouterr().out
    names = "modules,module,component,pin,net" if args else "doctor,inspect"
    assert "{" + names + "}" in output
