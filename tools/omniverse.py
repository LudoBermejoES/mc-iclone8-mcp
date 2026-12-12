import RLPy

from tools.common import require_success
from tools.objects import find_by_name

_CONFIRM = "omniverse"


def _manager():
    manager = RLPy.RGlobal.GetOmniConnectorManager()
    if manager is None:
        raise RuntimeError("The Omniverse connector is not available")
    return manager


def _objects(names):
    objects = RLPy.ObjectVector()
    for name in names:
        objects.append(find_by_name(name))
    return objects


def omniverse_live_sync(args):
    """Turn Omniverse live sync on (for named objects) or off, or toggle live-add / 2-way sync. Requires confirm='omniverse' to turn on."""
    manager = _manager()
    action = args["action"]
    if action == "on":
        if args.get("confirm") != _CONFIRM:
            raise ValueError("Turning on live sync requires confirm='%s'" % _CONFIRM)
        require_success(manager.TurnOnLiveSync(_objects(args["objects"])), "iClone could not turn on live sync")
    elif action == "off":
        require_success(manager.TurnOffLiveSync(), "iClone could not turn off live sync")
    else:
        raise ValueError("action must be on or off")
    if "live_add" in args:
        require_success(manager.SetActiveLiveAdd(bool(args["live_add"])), "iClone could not change live add")
    if "two_way" in args:
        require_success(manager.SetActive2WaySync(bool(args["two_way"])), "iClone could not change 2-way sync")
    return {"action": action}


def omniverse_set_object_sync(args):
    """Mark one object as synced or not in the Omniverse live session."""
    require_success(_manager().SetObjectSyncState(find_by_name(args["object"]), bool(args["syncing"])), "iClone could not change the object's sync state")
    return {"object": args["object"], "syncing": bool(args["syncing"])}


def omniverse_transfer_file(args):
    """Send objects to Omniverse as a file transfer. Requires confirm='omniverse'. Optional settings are applied first."""
    if args.get("confirm") != _CONFIRM:
        raise ValueError("Transfer requires confirm='%s'" % _CONFIRM)
    manager = _manager()
    names = args["objects"]
    if "motion_only" in args:
        require_success(manager.SetTransferMotionOnly(bool(args["motion_only"])), "iClone could not set motion-only")
    if "start_frame" in args and "end_frame" in args:
        require_success(manager.SetTransferFileMotionSetting(RLPy.RGlobal.GetFps(), int(args["start_frame"]), int(args["end_frame"])), "iClone could not set the motion range")
    if "max_image_size" in args:
        require_success(manager.SetTransferFileSetting(int(args["max_image_size"]), int(args.get("texture_format", 0)), bool(args.get("delete_hidden_mesh", False)), bool(args.get("subdivision_mesh", False)), bool(args.get("path_traced_material", False)), bool(args.get("ibl", False)), bool(args.get("switch_camera", False))), "iClone could not set the transfer settings")
    states = [bool(s) for s in args.get("sync_states", [True] * len(names))]
    if len(states) != len(names):
        raise ValueError("sync_states must match objects in length")
    require_success(manager.TransferFile(_objects(names), states), "iClone could not transfer the file")
    return {"objects": names}


def register(registry):
    registry["omniverse_live_sync"] = {"handler": omniverse_live_sync, "main_thread": True, "description": "Turn Omniverse live sync on (objects, confirm='omniverse') or off; optionally set live_add / two_way.", "inputSchema": {"type": "object", "properties": {"action": {"type": "string", "enum": ["on", "off"]}, "objects": {"type": "array", "items": {"type": "string"}}, "confirm": {"type": "string", "enum": [_CONFIRM]}, "live_add": {"type": "boolean"}, "two_way": {"type": "boolean"}}, "required": ["action"]}}
    registry["omniverse_set_object_sync"] = {"handler": omniverse_set_object_sync, "main_thread": True, "description": "Mark an object as synced or not in the Omniverse live session.", "inputSchema": {"type": "object", "properties": {"object": {"type": "string"}, "syncing": {"type": "boolean"}}, "required": ["object", "syncing"]}}
    registry["omniverse_transfer_file"] = {"handler": omniverse_transfer_file, "main_thread": True, "description": "Transfer objects to Omniverse as a file. Requires confirm='omniverse'. Optional: motion_only, start_frame+end_frame, and max_image_size (with texture_format, delete_hidden_mesh, subdivision_mesh, path_traced_material, ibl, switch_camera) to set transfer options first.", "inputSchema": {"type": "object", "properties": {"objects": {"type": "array", "items": {"type": "string"}}, "sync_states": {"type": "array", "items": {"type": "boolean"}}, "confirm": {"type": "string", "enum": [_CONFIRM]}, "motion_only": {"type": "boolean"}, "start_frame": {"type": "integer"}, "end_frame": {"type": "integer"}, "max_image_size": {"type": "integer"}, "texture_format": {"type": "integer"}, "delete_hidden_mesh": {"type": "boolean"}, "subdivision_mesh": {"type": "boolean"}, "path_traced_material": {"type": "boolean"}, "ibl": {"type": "boolean"}, "switch_camera": {"type": "boolean"}}, "required": ["objects", "confirm"]}}
