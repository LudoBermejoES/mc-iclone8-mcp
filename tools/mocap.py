import RLPy

from tools.common import require_success, rl_string
from tools.objects import find_by_name

_STATES = {"preview": "EMocapState_Preview", "record": "EMocapState_Record", "preview_no_play": "EMocapState_PreviewWithoutPlay"}
_TYPES = {"body": "EDeviceType_Body", "hand": "EDeviceType_Hand", "facial": "EDeviceType_Facial", "all": "EDeviceType_All"}
_START_CONFIRM = "start mocap"
_REMOVE_CONFIRM = "remove mocap devices"
# AddXxxDevice hands back the only owning reference; dropping it freed the device, so later lookups said "not found"
_DEVICES = {}


def _manager():
    manager = RLPy.RGlobal.GetMocapManager()
    if manager is None:
        raise RuntimeError("iClone's mocap manager is not available")
    return manager


def _device(device_id):
    # The held reference first: GetDevice returns a non-None proxy even for an id the manager does not list.
    device = _DEVICES.get(device_id) or _manager().GetDevice(device_id)
    if device is None:
        raise ValueError("Mocap device not found: %s" % device_id)
    return device


def _avatar(name):
    avatar = find_by_name(name)
    if avatar.GetType() != RLPy.EObjectType_Avatar:
        raise ValueError("Not an avatar: %s" % name)
    return avatar


def get_mocap_status(_args):
    """Read the state of iClone's own motion-capture manager without changing it."""
    manager = RLPy.RGlobal.GetMocapManager()
    if manager is None:
        return {"available": False, "running": False}
    return {"available": True, "running": bool(manager.IsRunning()), "state": rl_string(manager.MocapState())}


def get_network_capabilities(_args):
    """Report native iClone 8 TCP/UDP client availability for diagnostics."""
    return {
        "tcp_client": hasattr(RLPy, "RTcpClient"),
        "udp_client": hasattr(RLPy, "RUdpClient"),
        "note": "The MCP server itself already provides local HTTP control. Raw TCP/UDP sockets are intentionally not exposed.",
    }


def get_mocap_device(args):
    """Describe one registered mocap device: its type and the avatars it drives (with enabled flags)."""
    device = _device(args["device_id"])
    avatars = []
    for index in range(device.GetAvatarCount()):
        avatar = device.GetAvatarAt(index)
        avatars.append({"name": avatar.GetName(), "enabled": bool(device.IsEnable(avatar))})
    return {"device_id": device.GetDeviceID(), "type": rl_string(device.GetDeviceType()), "avatars": avatars}


def _registered_hint(device_id):
    if _manager().IsDeviceExist(device_id):
        return ""
    return " (the device is held only by this plugin: iClone's mocap manager does not list it, which is why avatar and look-at operations on it fail; use a device set up in iClone's Motion LIVE panel)"


def mocap_add_device(args):
    """Register a body, hand or facial mocap device slot by id. Does not connect hardware or start capture."""
    manager = _manager()
    kind = args["type"]
    adder = {"body": manager.AddBodyDevice, "hand": manager.AddHandDevice, "facial": manager.AddFacialDevice}.get(kind)
    if adder is None:
        raise ValueError("type must be body, hand or facial")
    if manager.IsDeviceExist(args["device_id"]) or args["device_id"] in _DEVICES:  # IsDeviceExist is False for devices added here (smoke r3)
        raise ValueError("Mocap device already exists: %s" % args["device_id"])
    device = adder(args["device_id"])
    if device is None:
        raise RuntimeError("iClone could not add the mocap device")
    _DEVICES[args["device_id"]] = device
    return {"device_id": args["device_id"], "type": kind}


def mocap_remove_device(args):
    """Remove one mocap device, or all of them with device_id omitted. Requires confirm."""
    if args.get("confirm") != _REMOVE_CONFIRM:
        raise ValueError("Removing devices requires confirm='%s'" % _REMOVE_CONFIRM)
    manager = _manager()
    if args.get("device_id"):
        _device(args["device_id"])
        if manager.IsDeviceExist(args["device_id"]):
            require_success(manager.RemoveDevice(args["device_id"]), "iClone could not remove the device")
        elif args["device_id"] not in _DEVICES:
            raise RuntimeError("iClone could not remove the device")
        # a device added here is not known to the manager (RemoveDevice fails on it): dropping our reference frees it
        _DEVICES.pop(args["device_id"], None)
    else:
        require_success(manager.RemoveAllDevices(), "iClone could not remove the devices")
        _DEVICES.clear()
    return {"removed": args.get("device_id") or "all"}


def set_mocap_device_avatars(args):
    """Add or remove avatars on a mocap device, or enable/disable an avatar on it. action: add, remove, enable, disable."""
    if not _manager().IsDeviceExist(args["device_id"]):
        raise RuntimeError("Device %s is not registered in iClone's mocap manager (devices made by mocap_add_device are not); AddAvatar on it crashed iClone (smoke r4)" % args["device_id"])
    device = _device(args["device_id"])
    action = args["action"]
    avatar = _avatar(args["avatar"])
    if action == "add":
        require_success(device.AddAvatar(avatar), "iClone could not add the avatar to the device" + _registered_hint(args["device_id"]))
    elif action == "remove":
        require_success(device.RemoveAvatar(avatar), "iClone could not remove the avatar from the device")
    elif action in ("enable", "disable"):
        require_success(device.SetEnable(avatar, action == "enable"), "iClone could not change the avatar's enabled state")
    else:
        raise ValueError("action must be add, remove, enable or disable")
    return {"device_id": args["device_id"], "avatar": args["avatar"], "action": action}


def mocap_start(args):
    """Start mocap preview or recording on the registered devices. Requires confirm; may record over the timeline."""
    if args.get("confirm") != _START_CONFIRM:
        raise ValueError("Starting mocap requires confirm='%s'" % _START_CONFIRM)
    state = getattr(RLPy, _STATES.get(args.get("state", "preview"), ""), None)
    if state is None:
        raise ValueError("state must be preview, record or preview_no_play")
    manager = _manager()
    kind = args.get("device_type")
    if kind:
        if kind not in _TYPES:
            raise ValueError("device_type must be body, hand, facial or all")
        result = manager.Start(getattr(RLPy, _TYPES[kind]), state)
    else:
        result = manager.Start(state)
    require_success(result, "iClone could not start mocap")
    return {"running": bool(manager.IsRunning())}


def mocap_stop(_args):
    """Stop the running mocap session (nothing to do when none runs)."""
    manager = _manager()
    if manager.IsRunning():
        require_success(manager.Stop(), "iClone could not stop mocap")
    return {"running": False}


def set_facial_look_at(args):
    """On a facial mocap device, enable or disable look-at for an avatar, or aim it at a target object with head_weight 0-1."""
    if not _manager().IsDeviceExist(args["device_id"]):
        raise RuntimeError("Device %s is not registered in iClone's mocap manager; refusing (see set_mocap_device_avatars)" % args["device_id"])
    device = _device(args["device_id"])
    if not hasattr(device, "EnableFacialLookAt"):
        raise ValueError("Device is not a facial device: %s" % args["device_id"])
    avatar = _avatar(args["avatar"])
    if args.get("target"):
        require_success(device.SetFacialLookAt(avatar, find_by_name(args["target"]), float(args.get("head_weight", 0.5))), "iClone could not set look-at target" + _registered_hint(args["device_id"]))
    if "enable" in args:
        require_success(device.EnableFacialLookAt(avatar, bool(args["enable"])), "iClone could not change look-at")
    return {"avatar": args["avatar"]}


def register(registry):
    did = {"device_id": {"type": "string"}}
    registry["get_mocap_status"] = {"handler": get_mocap_status, "main_thread": True, "description": "Report whether iClone's mocap manager is available and running, and its state.", "inputSchema": {"type": "object", "properties": {}}}
    registry["get_network_capabilities"] = {"handler": get_network_capabilities, "main_thread": True, "description": "Report whether iClone 8's native TCP/UDP clients exist, without opening any connection.", "inputSchema": {"type": "object", "properties": {}}}
    registry["get_mocap_device"] = {"handler": get_mocap_device, "main_thread": True, "description": "Describe a mocap device: type and the avatars it drives.", "inputSchema": {"type": "object", "properties": dict(did), "required": ["device_id"]}}
    registry["mocap_add_device"] = {"handler": mocap_add_device, "main_thread": True, "description": "Register a body, hand or facial mocap device by id. Does not connect hardware or start capture.", "inputSchema": {"type": "object", "properties": dict(did, type={"type": "string", "enum": ["body", "hand", "facial"]}), "required": ["device_id", "type"]}}
    registry["mocap_remove_device"] = {"handler": mocap_remove_device, "main_thread": True, "description": "Remove one mocap device (or all when device_id is omitted). Requires confirm='%s'." % _REMOVE_CONFIRM, "inputSchema": {"type": "object", "properties": dict(did, confirm={"type": "string", "enum": [_REMOVE_CONFIRM]}), "required": ["confirm"]}}
    registry["set_mocap_device_avatars"] = {"handler": set_mocap_device_avatars, "main_thread": True, "description": "Add/remove an avatar on a mocap device or enable/disable it there.", "inputSchema": {"type": "object", "properties": dict(did, avatar={"type": "string"}, action={"type": "string", "enum": ["add", "remove", "enable", "disable"]}), "required": ["device_id", "avatar", "action"]}}
    registry["mocap_start"] = {"handler": mocap_start, "main_thread": True, "description": "Start mocap preview or recording. Requires confirm='%s'." % _START_CONFIRM, "inputSchema": {"type": "object", "properties": {"confirm": {"type": "string", "enum": [_START_CONFIRM]}, "state": {"type": "string", "enum": list(_STATES), "description": "Default preview."}, "device_type": {"type": "string", "enum": list(_TYPES), "description": "Limit to one device type."}}, "required": ["confirm"]}}
    registry["mocap_stop"] = {"handler": mocap_stop, "main_thread": True, "description": "Stop the running mocap session.", "inputSchema": {"type": "object", "properties": {}}}
    registry["set_facial_look_at"] = {"handler": set_facial_look_at, "main_thread": True, "description": "On a facial mocap device, toggle look-at for an avatar and/or aim it at a target object.", "inputSchema": {"type": "object", "properties": dict(did, avatar={"type": "string"}, enable={"type": "boolean"}, target={"type": "string"}, head_weight={"type": "number", "description": "0-1, default 0.5."}), "required": ["device_id", "avatar"]}}
