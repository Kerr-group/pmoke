"""Find the performance benchmark in Cargo's JSON build messages."""

import argparse
import json
import os
import sys
from collections.abc import Iterable
from pathlib import Path


def select_executable(lines: Iterable[str], manifest: Path) -> Path:
    expected_manifest = str(manifest.resolve())
    executables = []
    build_results = []
    for line in lines:
        # Cargo may interleave non-JSON output from tools invoked during the build.
        if not line.startswith("{"):
            continue
        message = json.loads(line)
        reason = message.get("reason")
        if reason == "build-finished":
            build_results.append(message.get("success"))
        elif (
            reason == "compiler-artifact"
            and message["manifest_path"] == expected_manifest
            and message["target"]["name"] == "performance"
            and message["target"]["kind"] == ["bench"]
            and message["executable"] is not None
        ):
            executables.append(message["executable"])

    if len(build_results) != 1 or build_results[0] is not True:
        raise ValueError("Cargo build did not report success")
    if len(executables) != 1:
        raise ValueError(
            f"expected one performance benchmark executable, found {len(executables)}"
        )
    executable = Path(executables[0])
    if not executable.is_absolute() or not executable.is_file() or not os.access(executable, os.X_OK):
        raise ValueError(f"benchmark path is not an absolute executable file: {executable}")
    return executable


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    try:
        print(select_executable(sys.stdin, args.manifest))
    except ValueError as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
