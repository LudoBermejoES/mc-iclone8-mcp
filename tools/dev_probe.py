"""TEMPORARY dev probe (Dioramas-778.9): runs Python in iClone's main thread. Remove before release."""
from tools.avatar import _add


def run_python_dev(args):
    if args.get("confirm") != "RUN_PYTHON_DEV":
        raise ValueError("confirm must be RUN_PYTHON_DEV")
    scope = {}
    exec(args["code"], scope)
    return {"result": repr(scope.get("result"))[:20000]}


def register(registry):
    _add(registry, "run_python_dev", run_python_dev, "TEMPORARY developer probe: exec Python in iClone; set `result`. Needs confirm RUN_PYTHON_DEV.",
         {"type": "object", "properties": {"code": {"type": "string"}, "confirm": {"type": "string", "description": "Exact value: RUN_PYTHON_DEV"}}, "required": ["code", "confirm"]})
