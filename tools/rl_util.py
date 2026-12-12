"""Shared helpers for tools that map JSON arguments onto RLPy enums, flags and settings objects."""
import os

import RLPy

OVERWRITE_CONFIRM = "OVERWRITE_FILE"


def enum_names(prefix):
    marker = prefix + "_"
    return sorted(n[len(marker):] for n in dir(RLPy) if n.startswith(marker) and not n[len(marker):].startswith("_"))


def enum_value(prefix, name):
    value = getattr(RLPy, "%s_%s" % (prefix, name), None)
    if value is None:
        raise ValueError("Unknown %s value '%s'. Valid: %s" % (prefix, name, ", ".join(enum_names(prefix))))
    return value


def flags(prefix, names):
    """OR together flag enum members given by name (without the prefix)."""
    result = getattr(RLPy, prefix + "__None", 0)
    for name in names or []:
        result |= enum_value(prefix, name)
    return result


def apply_props(obj, args, mapping):
    """Copy the arguments present in `mapping` ({arg: attribute}) onto a settings object."""
    for arg, attr in mapping.items():
        if arg in args and args[arg] is not None:
            setattr(obj, attr, args[arg])
    return obj


def read_props(obj, mapping):
    return {arg: getattr(obj, attr) for arg, attr in mapping.items()}


def check_output(path, args):
    """Output file: its folder must exist and an existing file needs confirm=OVERWRITE_FILE."""
    parent = os.path.dirname(os.path.abspath(path))
    if not os.path.isdir(parent):
        raise FileNotFoundError("Output folder not found: %s" % parent)
    if os.path.exists(path) and args.get("confirm") != OVERWRITE_CONFIRM:
        raise ValueError("%s already exists: set confirm to %s to overwrite it" % (path, OVERWRITE_CONFIRM))
    return path


def status_ok(result, operation):
    if result != RLPy.RStatus.Success:
        raise RuntimeError("iClone could not %s" % operation)
    return {"status": "ok"}


CONFIRM_PROP = {"type": "string", "description": "Required (exact value %s) when the output file already exists." % OVERWRITE_CONFIRM}
