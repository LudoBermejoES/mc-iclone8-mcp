"""Motion Director manager: start/stop and record commands."""
import RLPy
from tools.avatar import need_confirm
from tools.common import frame_time, require_success
from tools.objects import find_by_name


def _md():
    manager = RLPy.RGlobal.GetMotionDirector()
    if manager is None:
        raise RuntimeError("Motion Director is not available")
    return manager


def _objects(names):
    vector = RLPy.ObjectVector()
    for name in names:
        vector.push_back(find_by_name(name))
    return vector


def get_motion_director_status(args):
    md = _md()
    return {"running": md.IsRunning(), "ready": md.IsReady()}


def control_motion_director(args):
    """Start or stop the Motion Director; begin or end a command on objects; embed or remove commands."""
    md = _md()
    action = args["action"]
    if action == "start":
        if not md.IsReady():  # Start failed with ready=false in the smoke run (no Motion Director setup in the scene)
            raise ValueError("The Motion Director is not ready: it needs a Motion Director scene (props/avatars set up) first")
        result = md.Start()
    elif action == "stop":
        if not md.IsRunning():
            return {"status": "ok", "action": action, "running": False}
        result = md.Stop()
    elif action == "begin":
        option = RLPy.RBeginCommandOption()
        option.bRecord = bool(args.get("record", True))
        option.bPreserveOneKey = bool(args.get("preserve_one_key", False))
        option.bAvatar = bool(args.get("avatar", True))
        option.bMDAcc = bool(args.get("accessory", False))
        result = md.BeginCommand(frame_time(args.get("frame")), _objects(args["objects"]), option)
    elif action == "end":
        result = md.EndCommand(frame_time(args["frame"])) if args.get("frame") is not None else md.EndCommand()
    elif action == "embed":
        result = md.EmbedCommand(frame_time(args.get("frame")), _objects(args["objects"]))
    elif action == "remove_triggered":
        need_confirm(args, "REMOVE_MD_COMMAND")
        result = md.RemoveTriggeredByAnimation(frame_time(args.get("frame")), _objects(args.get("props", [])), _objects(args.get("avatars", [])), _objects(args.get("planning_objects", [])))
    else:
        raise ValueError("Unknown action: %s" % action)
    require_success(result, "Motion Director action failed: %s" % action)
    return {"status": "ok", "action": action, "running": md.IsRunning()}


def register(registry):
    names = {"type": "array", "items": {"type": "string"}}
    registry["get_motion_director_status"] = {"handler": get_motion_director_status, "main_thread": True, "description": "Report whether the Motion Director is running and ready.", "inputSchema": {"type": "object", "properties": {}}}
    registry["control_motion_director"] = {"handler": control_motion_director, "main_thread": True, "description": "Motion Director: start, stop, begin/end a command on objects, embed, or remove_triggered (needs confirm REMOVE_MD_COMMAND).", "inputSchema": {"type": "object", "properties": {
        "action": {"type": "string", "enum": ["start", "stop", "begin", "end", "embed", "remove_triggered"]},
        "frame": {"type": "integer"}, "objects": names, "props": names, "avatars": names, "planning_objects": names,
        "record": {"type": "boolean"}, "preserve_one_key": {"type": "boolean"}, "avatar": {"type": "boolean"}, "accessory": {"type": "boolean"},
        "confirm": {"type": "string", "description": "Exact value: REMOVE_MD_COMMAND"}}, "required": ["action"]}}
