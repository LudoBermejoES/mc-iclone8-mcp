import os

import RLPy

import tools

from tools.rl_util import enum_names, enum_value, status_ok


def _call(name, *args, default=None):
    method = getattr(RLPy.RApplication, name, None)
    if method is None:
        return default
    try:
        value = method(*args)
    except Exception:
        return default
    if hasattr(value, "ToString"):
        return value.ToString()
    try:
        return [int(v) for v in value] if not isinstance(value, (str, int, float, bool)) else value
    except TypeError:
        return str(value)


def _content_parent(args):
    """Folder to list: an explicit `parent`, or the default content folder of a template root such as Props."""
    if args.get("parent"):
        parent = str(args["parent"]).replace("\\", "/")
    else:
        parent = str(RLPy.RApplication.GetDefaultContentFolder(enum_value("ETemplateRootFolder", args.get("root", "Character"))))
    if not parent:
        raise FileNotFoundError("No content folder for root %s" % args.get("root", "Character"))
    # the content API takes template-relative folders ("$/Actor/Character"), not disk paths and not folders checked with os.path.isdir
    if os.path.isabs(parent) or ":" in parent[:3]:
        base = str(_call("GetTemplateDataPath") or "").replace("\\", "/").rstrip("/")
        if base and parent.lower().startswith(base.lower() + "/"):
            return "$/" + parent[len(base) + 1:].strip("/")
        raise ValueError("%s is not under the template data path %s; use a '$/...' content folder" % (parent, base))
    return parent if parent.startswith("$/") or parent == "$" else "$/" + parent.strip("/")


def get_application_info(_args):
    """Return read-only host information: product, API version, paths, trial state."""
    return {
        "application": _call("GetProductName") or "iClone",
        "skipped_tool_modules": getattr(tools, "SKIPPED_MODULES", {}),
        "product_name": _call("GetProductName"),
        "product_edition": _call("GetProductEdition"),
        "product_version": _call("GetProductVersion"),
        "api_version": _call("GetApiVersion"),
        "program_path": _call("GetProgramPath"),
        "custom_data_path": _call("GetCustomDataPath"),
        "template_data_path": _call("GetTemplateDataPath"),
        "default_project_path": _call("GetDefaultProjectPath"),
        "current_project_path": _call("GetCurrentProjectPath"),
        "trial_version": RLPy.RGlobal.IsTrialVersion(),
        "trial_content_mode": RLPy.RGlobal.IsTrialContentMode(),
    }


def get_content_roots(args):
    """Default and custom content folders of one template root, or of every root."""
    roots = [args["root"]] if args.get("root") else enum_names("ETemplateRootFolder")
    return {"roots": {r: {"default": _call("GetDefaultContentFolder", enum_value("ETemplateRootFolder", r)), "custom": _call("GetCustomContentFolder", enum_value("ETemplateRootFolder", r))} for r in roots}}


def get_path(args):
    """Resolve one of iClone's well-known paths (EPathType)."""
    result = RLPy.RGlobal.GetPath(enum_value("EPathType", args["path_type"]), "")
    if isinstance(result, (tuple, list)):
        status_ok(result[0], "resolve the path")
        return {"path_type": args["path_type"], "path": str(result[1])}
    return {"path_type": args["path_type"], "path": str(result)}


def list_content_folders(args):
    parent = _content_parent(args)
    return {"parent": parent, "folders": [str(v) for v in RLPy.RApplication.GetContentFoldersInFolder(parent)]}


def list_content_files(args):
    parent = _content_parent(args)
    return {"parent": parent, "files": [str(v) for v in RLPy.RApplication.GetContentFilesInFolder(parent)]}


def register(registry):
    root = {"type": "string", "enum": enum_names("ETemplateRootFolder"), "description": "Template root folder (Character, Props, Motion...); used when parent is empty."}
    listing = {"type": "object", "properties": {"parent": {"type": "string", "description": "Folder to list; defaults to the default content folder of root."}, "root": root}}

    def add(name, handler, description, schema):
        registry[name] = {"handler": handler, "main_thread": True, "description": description, "inputSchema": schema}

    add("get_application_info", get_application_info, "Return the host product (iClone or Character Creator), API version, install and project paths, trial state and any tool modules skipped at load.", {"type": "object", "properties": {}})
    add("get_content_roots", get_content_roots, "Return the default and custom content folders of a template root, or of all of them.", {"type": "object", "properties": {"root": root}})
    add("get_path", get_path, "Resolve one of iClone's well-known paths (content, temp, resources...).", {"type": "object", "properties": {"path_type": {"type": "string", "enum": enum_names("EPathType")}}, "required": ["path_type"]})
    add("list_content_folders", list_content_folders, "List the sub-folders of an iClone content folder (Smart Content Manager API).", listing)
    add("list_content_files", list_content_files, "List the files of an iClone content folder (Smart Content Manager API).", listing)
