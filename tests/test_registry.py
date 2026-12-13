"""Offline checks of the tool registry and of every RLPy name the tools use.

The API check reads iClone's own RLPy.py (the SWIG wrapper shipped in Bin64), set
ICLONE_RLPY to its path; the test is skipped when the file is not found.
"""
import ast
import os
import re
import sys
import types
import unittest
from unittest import mock

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)

DEFAULT_RLPY = [
    r"C:\Program Files\Reallusion\iClone 8\Bin64\RLPy.py",
    "/mnt/c/Program Files/Reallusion/iClone 8/Bin64/RLPy.py",
]
FRENCH = re.compile(r"[éèêàçùâîôû]|\b(le|la|les|des|une|du|avec|dans|pour|sans)\b", re.I)


def _registry():
    sys.modules.setdefault("RLPy", mock.MagicMock(name="RLPy"))
    import main
    return main._tool_registry()


def _rlpy_path():
    for path in [os.environ.get("ICLONE_RLPY")] + DEFAULT_RLPY:
        if path and os.path.isfile(path):
            return path
    return None


class TestRegistry(unittest.TestCase):
    def test_entries_are_complete_and_english(self):
        registry = _registry()
        self.assertGreater(len(registry), 80)
        for name, meta in registry.items():
            self.assertRegex(name, r"^[a-z][a-z0-9_]*$")
            self.assertTrue(callable(meta["handler"]), name)
            self.assertEqual(meta["inputSchema"].get("type"), "object", name)
            self.assertTrue(meta["description"].strip(), name)
            self.assertIsNone(FRENCH.search(meta["description"]), "French description: %s" % name)


class TestApiSurface(unittest.TestCase):
    def test_rlpy_names_exist_in_installed_iclone(self):
        path = _rlpy_path()
        if path is None:
            self.skipTest("RLPy.py not found; set ICLONE_RLPY")
        with open(path, encoding="utf-8", errors="replace") as stream:
            source = stream.read()
        module_names = set(re.findall(r"^(\w+)\s*=", source, re.M)) | set(re.findall(r"^class (\w+)", source, re.M)) | set(re.findall(r"^def (\w+)", source, re.M))
        methods = set(re.findall(r"^    def (\w+)\(", source, re.M))
        api_call = re.compile(r"^(Get|Set|Is|Has|Add|Remove|Load|Save|Export|Import|Find|Create|Clear|Delete|Apply|Begin|End|Enable|Disable|Play|Stop|Pause|Reset|Bake|Generate|Register|Unregister|Show|Hide|Update|Insert|Move|Copy|Release|Follow|Link|Unlink|Start|Open|Close|Capture|Convert|Merge|Detach|Attach|Activate|Replace|Select|Search|Render|Make)[A-Z]\w*$")
        missing = []
        not_api = {"CreateObjectMenu"}  # a folder name in a path, not a call
        for filename in sorted(os.listdir(os.path.join(ROOT, "tools"))):
            if not filename.endswith(".py"):
                continue
            tree = ast.parse(open(os.path.join(ROOT, "tools", filename), encoding="utf-8").read())
            for node in ast.walk(tree):
                if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "RLPy":
                    if node.attr not in module_names:
                        missing.append("%s: RLPy.%s" % (filename, node.attr))
                elif isinstance(node, ast.Attribute) and api_call.match(node.attr):
                    if node.attr not in methods:
                        missing.append("%s: .%s" % (filename, node.attr))
                elif isinstance(node, ast.Constant) and isinstance(node.value, str) and api_call.match(node.value):
                    if node.value not in methods and node.value not in not_api:
                        missing.append("%s: '%s'" % (filename, node.value))
        self.assertEqual(sorted(set(missing)), [])


class TestHostTolerance(unittest.TestCase):
    def test_failing_module_is_skipped_not_fatal(self):
        import importlib
        import main
        import tools
        real_reload = importlib.reload

        def reload(module):
            if module.__name__ == "tools.camera":
                raise AttributeError("module 'RLPy' has no attribute 'RCameraOnlyInIClone'")
            return real_reload(module)
        full = _registry()
        with mock.patch("importlib.reload", side_effect=reload):
            partial = main._tool_registry()
        self.assertIn("camera", tools.SKIPPED_MODULES)
        self.assertLess(len(partial), len(full))
        self.assertIn("get_application_info", partial)
        main._tool_registry()
        self.assertEqual(tools.SKIPPED_MODULES, {})

    def test_port_per_product(self):
        import main
        server = {"port": 8766}
        with mock.patch.object(main, "product_name", return_value="iClone"):
            self.assertEqual(main._port(server), 8766)
        with mock.patch.object(main, "product_name", return_value="Character Creator"):
            self.assertEqual(main._port(server), 8767)
            self.assertEqual(main._port({"port": 8766, "cc_port": 9000}), 9000)


if __name__ == "__main__":
    unittest.main()
