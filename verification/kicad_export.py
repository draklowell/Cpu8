import argparse
import logging
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from export import MODULES, export

SIMULATOR = Path(__file__).resolve().parents[1] / "simulator"
BACKPLANE = SIMULATOR.parent / "schematics" / "backplane" / "backplane.kicad_sch"

logger = logging.getLogger(__name__)


def check_rules(schematic: Path, name: str, output: Path) -> None:
    """Write the KiCad rule check reports of one board.

    Violations do not fail the command. The tests evaluate the reports. Each check has its own KiCad
    settings, because parallel processes overwrite each other's library tables.

    Args:
        schematic: Schematic file next to the layout with the same stem.
        name: Board name used for the report files.
        output: Existing directory for the JSON reports.
    """
    for command, source in (
        (["sch", "erc"], schematic),
        (["pcb", "drc", "--schematic-parity"], schematic.with_suffix(".kicad_pcb")),
    ):
        report = output / f"{name}-{command[1]}.json"
        with TemporaryDirectory() as settings:
            subprocess.run(
                ["kicad-cli", *command, "--format", "json", "--output", str(report), str(source)],
                check=True,
                stdout=subprocess.DEVNULL,
                env=os.environ | {"KICAD_CONFIG_HOME": settings},
            )


def main() -> None:
    """Export all netlists and rule check reports into a directory."""
    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("output", type=Path, help="directory for netlists/ and rules/")
    output = parser.parse_args().output
    rules = output / "rules"
    rules.mkdir(parents=True, exist_ok=True)
    boards = [((SIMULATOR / source).resolve(), Path(target).stem) for source, target in MODULES]
    for schematic, name in boards:
        logger.info("Exporting %s", name)
        export(str(schematic), str(output / "netlists" / f"{name}.frp"))
    logger.info("Checking design rules")
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        checks = [
            pool.submit(check_rules, schematic, name, rules)
            for schematic, name in [*boards, (BACKPLANE, "backplane")]
        ]
        for check in checks:
            check.result()


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
        stream=sys.stdout,
        force=True,
    )
    main()
