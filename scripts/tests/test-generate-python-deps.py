#!/usr/bin/env python3
"""Test scripts/generate-python-deps.py offline."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

from packaging.requirements import Requirement


SCRIPT = Path(__file__).resolve().parents[1] / "generate-python-deps.py"


def load_script():
    spec = importlib.util.spec_from_file_location("generate_python_deps", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class RequirementLinesTest(unittest.TestCase):
    def setUp(self):
        self.module = load_script()
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.path = Path(self.scratch.name) / "requirements.txt"

    def parse(self, *lines):
        self.path.write_text("\n".join(lines) + "\n")
        return self.module.requirement_lines(self.path)

    def test_hash_fragments_are_kept(self):
        url = "pkg @ https://host/pkg-1.0.tar.gz#sha256=0123"
        kept = self.parse(
            f'{url} ; python_version >= "3.11"',
            "other==1.0  # pinned by hand",
            "# whole-line comment",
        )
        # packaging versions differ in the spacing around `@`, so compare the
        # parsed requirement rather than the text.
        requirement = Requirement(kept[0])
        self.assertEqual(requirement.name, "pkg")
        self.assertEqual(requirement.url, "https://host/pkg-1.0.tar.gz#sha256=0123")
        self.assertEqual(str(requirement.marker), 'python_version >= "3.11"')
        self.assertEqual(kept[1:], ["other==1.0"])

    def test_plain_requirements_are_unchanged(self):
        self.assertEqual(
            self.parse("gallery-dl", "requests>=2  # for the API"),
            ["gallery-dl", "requests>=2"],
        )


def wheel(name, version, native=False, requires=(), extras=None):
    tag = "cp314-cp314-manylinux2014_x86_64" if native else "py3-none-any"
    package = {
        "metadata": {"name": name, "version": version, "requires_dist": list(requires)},
        "download_info": {"url": f"https://host/{name.replace('-', '_')}-{version}-{tag}.whl"},
    }
    if extras is not None:
        package["requested_extras"] = extras
    return package


class UnfollowableTest(unittest.TestCase):
    def setUp(self):
        self.module = load_script()

    def test_noarch_pinned_to_native_is_left_to_regeneration(self):
        packages = [
            wheel("psycopg", "3.3.6", extras=["binary"], requires=[
                'psycopg-binary==3.3.6; implementation_name != "pypy" and extra == "binary"',
                'psycopg-c==3.3.6; implementation_name != "pypy" and extra == "c"',
                "typing-extensions>=4.6; python_version < '3.13'",
            ]),
            wheel("psycopg-binary", "3.3.6", native=True),
        ]
        self.assertEqual(self.module.unfollowable(packages), {"psycopg"})

    def test_native_pinning_noarch_is_left_to_regeneration(self):
        packages = [
            wheel("core", "1.0", native=True, requires=["Helper_Lib (==1.0)"]),
            wheel("helper-lib", "1.0"),
        ]
        self.assertEqual(self.module.unfollowable(packages), {"helper-lib"})

    def test_pins_of_unrequested_extras_and_ranges_are_ignored(self):
        packages = [
            wheel("yt-dlp", "2026.12.12", extras=["default"], requires=[
                "brotli; implementation_name == 'cpython' and extra == 'default'",
                "websockets>=13.0; extra == 'default'",
                "yt-dlp-ejs==0.9.0; extra == 'default'",
                "brotli==1.2.1; implementation_name == 'cpython' and extra == 'pin'",
                "websockets==17.4; extra == 'pin'",
            ]),
            wheel("yt-dlp-ejs", "0.9.0"),
            wheel("brotli", "1.2.1", native=True),
            wheel("websockets", "17.4", native=True),
        ]
        self.assertEqual(self.module.unfollowable(packages), set())

    def test_exact_pin_without_requested_extras(self):
        packages = [
            wheel("psycopg", "3.3.6", requires=['psycopg-binary==3.3.6; extra == "binary"']),
            wheel("psycopg-binary", "3.3.6", native=True),
        ]
        self.assertEqual(self.module.unfollowable(packages), set())


if __name__ == "__main__":
    unittest.main()
