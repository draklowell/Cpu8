import os
import platform
import re
import shutil
import subprocess
import tomllib
from dataclasses import dataclass
from pathlib import Path

from packaging.specifiers import SpecifierSet
from packaging.version import Version

from simulator.export import DARWIN, DARWIN_KICAD_CLI_PATH, MODULES

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Check:
    """A single tool, project input or build result and its observed state."""

    name: str
    group: str
    status: str
    detail: str
    suggestion: str = ""


def check_tool(
    name: str, command: list[str], requirement: str = "", group: str = "required"
) -> Check:
    """Probe a tool without running a build or installing dependencies."""
    if not shutil.which(command[0]):
        return Check(name, group, "missing", command[0])
    try:
        result = subprocess.run(
            command,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return Check(name, group, "unknown", str(error))

    output = (result.stdout or result.stderr).strip()
    if result.returncode or not output:
        return Check(name, group, "unknown", f"Version probe exited with {result.returncode}")
    detail = output.splitlines()[0]
    if requirement:
        match = re.search(r"\d+(?:\.\d+)+", detail)
        if not match:
            return Check(name, group, "unknown", detail)
        if Version(match[0]) not in SpecifierSet(requirement):
            return Check(name, group, "incompatible", f"{detail} (requires {requirement})")
    return Check(name, group, "ok", detail)


def check_tools(root: Path) -> list[Check]:
    """Read version constraints and inspect the development tools."""
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    python = platform.python_version()
    requirement = project["requires-python"]
    is_compatible = Version(python) in SpecifierSet(requirement)
    minimums = []
    missing_sources = []
    for directory in ("asm_toolchain", "emulator"):
        cmake = (root / directory / "CMakeLists.txt").read_text(encoding="utf-8")
        minimum = re.search(r"cmake_minimum_required\(\s*VERSION\s+([\d.]+)", cmake)
        if not minimum:
            raise ValueError(f"Cannot determine CMake requirement for {directory}")
        minimums.append(Version(minimum[1]))
        for source in re.findall(r"^\s*([\w./-]+\.cpp)\s*$", cmake, re.MULTILINE):
            path = Path(directory) / source
            if not (root / path).is_file():
                missing_sources.append(path.as_posix())

    kicad = DARWIN_KICAD_CLI_PATH if platform.system() == DARWIN else "kicad-cli"
    checks = [
        Check(
            "Python",
            "required",
            "ok" if is_compatible else "incompatible",
            f"{python} (requires {requirement})",
            "" if is_compatible else "make setup",
        ),
        check_tool("uv", ["uv", "--version"]),
        check_tool("Git", ["git", "--version"]),
        check_tool("Make", ["make", "--version"]),
        check_tool("CMake", ["cmake", "--version"], f">={max(minimums)}"),
        check_tool("C++ compiler", [os.environ.get("CXX") or "c++", "--version"]),
        check_tool("KiCad CLI", [kicad, "version"], group="optional"),
    ]

    checks.append(
        Check(
            "CMake sources",
            "source",
            "missing" if missing_sources else "ok",
            ", ".join(sorted(set(missing_sources))) or "present",
        )
    )
    return checks


def check_artifacts(root: Path) -> list[Check]:
    """Inspect project inputs, default build outputs and simulator artifacts."""
    checks = []
    simulator = root / "simulator"
    schematics = [simulator / source for source, _ in MODULES]
    schematics.append(root / "schematics/backplane/backplane.kicad_sch")
    for name, suffix in [("Schematics", ".kicad_sch"), ("PCB layouts", ".kicad_pcb")]:
        count = sum(path.with_suffix(suffix).is_file() for path in schematics)
        status = "ok" if count == len(schematics) else "missing"
        checks.append(Check(name, "source", status, f"{count}/{len(schematics)}"))

    for name, path, target in [
        ("Assembler", "asm_toolchain/bin/cpua", "asm"),
        ("Linker", "asm_toolchain/bin/cpul", "asm"),
        ("Object dump", "asm_toolchain/bin/cpu_objdump", "asm"),
        ("Emulator", "emulator/emulate", "emulator"),
    ]:
        binary = root / "build" / path
        if os.name == "nt":
            binary = binary.with_suffix(".exe")
        if not binary.is_file():
            checks.append(
                Check(name, "build", "not_built", str(binary.relative_to(root)), f"make {target}")
            )
        elif not os.access(binary, os.X_OK):
            checks.append(Check(name, "build", "incompatible", "Not executable", f"make {target}"))
        else:
            checks.append(Check(name, "build", "ok", "built"))

    netlists = [simulator / output for _, output in MODULES]
    count = sum(path.is_file() and path.stat().st_size > 0 for path in netlists)
    checks.append(
        Check(
            "Netlists",
            "generated",
            "ok" if count == len(netlists) else "missing",
            f"{count}/{len(netlists)}",
            "" if count == len(netlists) else "make netlists",
        )
    )

    tables = [root / "microcode/bin" / f"table{i}.bin" for i in range(8)]
    sizes = [path.stat().st_size for path in tables if path.is_file()]
    valid = sizes.count(32768)
    status = "ok" if valid == len(tables) else "missing"
    if valid < len(sizes):
        status = "incompatible"
    checks.append(
        Check(
            "Microcode tables",
            "generated",
            status,
            f"{valid}/{len(tables)}",
            "" if status == "ok" else "make microcode",
        )
    )
    return checks


def doctor(root: Path = ROOT) -> list[Check]:
    """Inspect the editable checkout or a supplied project root in stable order."""
    return check_tools(root) + check_artifacts(root)


def exit_code(checks: list[Check]) -> int:
    """Report missing prerequisites separately from failed tool probes."""
    required = [check for check in checks if check.group in {"required", "source"}]
    if any(check.status in {"missing", "incompatible"} for check in required):
        return 3
    return int(any(check.status == "unknown" for check in required))
