import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).with_name("select_performance_executable.py").resolve()
SUCCESS = {"reason": "build-finished", "success": True}


class SelectPerformanceExecutableTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.manifest = self.root / "Cargo.toml"
        self.manifest.touch()

    def executable(self, relative_path):
        path = self.root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
        path.chmod(0o700)
        return path

    def artifact(self, executable, *, manifest=None, name="performance", kind="bench"):
        return {
            "reason": "compiler-artifact",
            "manifest_path": str(manifest or self.manifest),
            "target": {"name": name, "kind": [kind]},
            "executable": None if executable is None else str(executable),
        }

    def select(self, *messages):
        stream = "\n".join(
            row if isinstance(row, str) else json.dumps(row) for row in messages
        )
        return subprocess.run(
            [sys.executable, "-I", "-B", str(SCRIPT), str(self.manifest)],
            input=stream + "\n",
            capture_output=True,
            text=True,
            timeout=15,
        )

    def test_selects_the_current_target_in_either_layout(self):
        other = self.executable("unrelated/performance")
        for layout in ("release/deps", "release/build/pmoke/hash/out"):
            with self.subTest(layout=layout):
                executable = self.executable(f"custom target/{layout}/performance-01")
                result = self.select(
                    "non-JSON build output",
                    self.artifact(other, manifest=self.root / "member/Cargo.toml"),
                    self.artifact(other, kind="test"),
                    self.artifact(other, name="another-benchmark"),
                    self.artifact(None),
                    self.artifact(executable),
                    SUCCESS,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, f"{executable}\n")

    def test_requires_one_executable(self):
        first = self.executable("first/performance")
        second = self.executable("second/performance")
        for artifacts in ((self.artifact(None),), (self.artifact(first), self.artifact(second))):
            with self.subTest(artifacts=artifacts):
                result = self.select(*artifacts, SUCCESS)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
                self.assertIn("expected one performance benchmark executable", result.stderr)

    def test_rejects_missing_or_failed_build_result(self):
        artifact = self.artifact(self.executable("performance"))
        for messages in ((artifact,), (artifact, {**SUCCESS, "success": False})):
            with self.subTest(messages=messages):
                result = self.select(*messages)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
                self.assertIn("Cargo build did not report success", result.stderr)

    def test_rejects_a_reported_path_that_is_not_an_executable_file(self):
        paths = [self.root / "missing", self.root, Path("relative")]
        if os.name != "nt":
            nonexecutable = self.root / "nonexecutable"
            nonexecutable.touch(mode=0o600)
            paths.append(nonexecutable)
        for path in paths:
            with self.subTest(path=path):
                result = self.select(self.artifact(path), SUCCESS)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
                self.assertIn("benchmark path is not an absolute executable file", result.stderr)


if __name__ == "__main__":
    unittest.main()
