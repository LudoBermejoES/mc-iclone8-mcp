import RLPy

from tools.objects import find_by_name
from tools.scene_util import euler_to_quat
from tools.common import current_time, frame_time, require_success


def _find(name=None):
    current = RLPy.RScene.GetCurrentCamera()
    if name and current is not None and current.GetName() == name:
        return current
    if not name:
        if current is None:
            raise ValueError("Camera not found")
        return current
    # FindObject misses the Preview Camera once another camera is current; FindObjects still lists it (2026-12-12).
    for camera in RLPy.RScene.FindObjects(RLPy.EObjectType_Camera):
        if camera.GetName() == name:
            return camera
    raise ValueError("Camera not found: %s" % name)


def _transform_control(camera):
    control = camera.GetControl("Transform")
    if control is None:
        raise RuntimeError(
            "Camera '%s' has no animable Transform control. "
            "The iClone Preview Camera cannot be animated; use a real scene camera." % camera.GetName()
        )
    return control


_DOF_FIELDS = (("enabled", "Enable"), ("focus", "Focus"), ("range", "Range"), ("near_transition_region", "NearTransitionRegion"), ("far_transition_region", "FarTransitionRegion"), ("near_blur_scale", "NearBlurScale"), ("far_blur_scale", "FarBlurScale"), ("min_blend_distance", "MinBlendDistance"), ("center_color_weight", "CenterColorWeight"), ("edge_decay_power", "EdgeDecayPower"))


def _dof_data(camera):
    data = camera.GetDOFData()
    if data is None:
        return None
    result = {}
    for key, suffix in _DOF_FIELDS:
        try:
            result[key] = getattr(data, "Get" + suffix)()
        except Exception:
            result[key] = None
    return result


def get_camera(args):
    camera = _find(args.get("name"))
    time = current_time()
    aperture = camera.GetAperture(0, 0) if hasattr(camera, "GetAperture") else None
    aperture_data = None
    if isinstance(aperture, (tuple, list)) and len(aperture) >= 3 and aperture[0] == RLPy.RStatus.Success:
        aperture_data = {"width": aperture[1], "height": aperture[2]}
    return {
        "name": camera.GetName(),
        "focal_length": camera.GetFocalLength(time),
        "angle_of_view": camera.GetAngleOfView(time),
        "near_clipping_plane": camera.GetNearClippingPlane(),
        "far_clipping_plane": camera.GetFarClippingPlane(),
        "aperture": aperture_data,
        "perspective": camera.GetProjectMode() if hasattr(camera, "GetProjectMode") else None,
        "near_clipping_plane_f": camera.GetNearClippingPlaneF() if hasattr(camera, "GetNearClippingPlaneF") else None,
        "far_clipping_plane_f": camera.GetFarClippingPlaneF() if hasattr(camera, "GetFarClippingPlaneF") else None,
        "dof": _dof_data(camera),
        "fit_fov_type": camera.GetFitFovType() if hasattr(camera, "GetFitFovType") else None,
        "fit_render_region_type": camera.GetFitRenderRegionType() if hasattr(camera, "GetFitRenderRegionType") else None,
    }


def set_camera(args):
    camera = _find(args.get("name"))
    time = RLPy.RGlobal.GetTime()
    if "focal_length" in args:
        require_success(camera.SetFocalLength(time, args["focal_length"]), "iClone could not set focal length")
    if "near_clipping_plane" in args:
        require_success(camera.SetNearClippingPlane(args["near_clipping_plane"]), "iClone could not set near clipping plane")
    if "far_clipping_plane" in args:
        require_success(camera.SetFarClippingPlane(args["far_clipping_plane"]), "iClone could not set far clipping plane")
    if "near_clipping_plane_f" in args:
        require_success(camera.SetNearClippingPlaneF(float(args["near_clipping_plane_f"])), "iClone could not set near clipping plane")
    if "far_clipping_plane_f" in args:
        require_success(camera.SetFarClippingPlaneF(float(args["far_clipping_plane_f"])), "iClone could not set far clipping plane")
    if "perspective" in args:
        require_success(camera.SetProjectMode(bool(args["perspective"])), "iClone could not set the projection mode")
    return get_camera({"name": camera.GetName()})


def get_camera_capabilities(args):
    camera = _find(args.get("name"))
    control = camera.GetControl("Transform")
    dof = camera.GetDOFData()
    focal_count = camera.GetFocalLengthKeyCount() if hasattr(camera, "GetFocalLengthKeyCount") else None
    dof_count = camera.GetDofKeyCount() if hasattr(camera, "GetDofKeyCount") else None
    look_at = camera.IsLookAtMode(RLPy.RGlobal.GetTime()) if hasattr(camera, "IsLookAtMode") else None
    return {
        "name": camera.GetName(),
        "transform_animable": control is not None,
        "dof_available": dof is not None,
        "focal_length_keys": focal_count,
        "dof_keys": dof_count,
        "is_look_at_mode": bool(look_at) if look_at is not None else None,
        "preview_camera_note": "A real scene camera is required for transform animation.",
    }


def set_camera_transform(args):
    camera = _find(args.get("name"))
    control = _transform_control(camera)
    current = camera.LocalTransform()
    position, scale, rotation = current.T(), current.S(), current.R()
    if "position" in args:
        value = args["position"]
        position = RLPy.RVector3(value.get("x", position.x), value.get("y", position.y), value.get("z", position.z))
    if "rotation_degrees" in args:
        rotation = euler_to_quat(args["rotation_degrees"])
    result = control.SetValue(RLPy.RGlobal.GetTime(), RLPy.RTransform(scale, rotation, position))
    camera.Update()
    if result != RLPy.RStatus.Success:
        raise RuntimeError("iClone could not set the camera transform")
    return {"status": "ok", "name": camera.GetName(), "position": {"x": position.x, "y": position.y, "z": position.z}}


def set_camera_focal_key(args):
    camera = _find(args.get("name"))
    result = camera.SetFocalLength(frame_time(args.get("frame")), float(args["focal_length"]))
    if result != RLPy.RStatus.Success:
        raise RuntimeError("iClone could not set camera focal length")
    return get_camera({"name": camera.GetName()})


def set_camera_dof(args):
    """Add a depth-of-field key at the current time; unspecified fields keep the camera's current values."""
    camera = _find(args.get("name"))
    data = RLPy.RCameraDofData()
    current = camera.GetDOFData()
    defaults = {"enabled": True, "focus": 200, "range": 100}
    for key, suffix in _DOF_FIELDS:
        if key in args:
            value = args[key]
        elif current is not None and getattr(current, "Get" + suffix, None):
            value = getattr(current, "Get" + suffix)()
        else:
            value = defaults.get(key)
        if value is not None:
            getattr(data, "Set" + suffix)(bool(value) if key == "enabled" else float(value))
    key = RLPy.RKey()
    key.SetTime(frame_time(args.get("frame")))
    key.SetTransitionType(RLPy.ETransitionType_Linear)
    key.SetTransitionStrength(float(args.get("strength", 50)))
    require_success(camera.AddDofKey(key, data), "iClone could not add camera DOF key")
    return {"status": "ok", "name": camera.GetName(), "dof": _dof_data(camera), "dof_keys": camera.GetDofKeyCount()}


def remove_camera_dof_key(args):
    camera = _find(args.get("name"))
    key = RLPy.RKey()
    key.SetTime(frame_time(args.get("frame")))
    require_success(camera.RemoveDofKey(key), "iClone could not remove the camera DOF key")
    return {"status": "ok", "name": camera.GetName(), "dof_keys": camera.GetDofKeyCount()}


def remove_camera_focal_key(args):
    camera = _find(args.get("name"))
    require_success(camera.RemoveFocalLengthKey(frame_time(args.get("frame"))), "iClone could not remove the focal length key")
    return {"status": "ok", "name": camera.GetName(), "focal_length_keys": camera.GetFocalLengthKeyCount()}


_LOCATIONS = ("Front", "Right", "Top", "Left", "Bottom", "Back", "Face", "All", "Focus", "Home")


def set_camera_location(args):
    """Move a camera to a preset view of the scene (front, right, top, left, bottom, back, face, all, focus, home)."""
    camera = _find(args.get("name"))
    location = getattr(RLPy, "ECameraLocationType_" + args["location"].capitalize(), None)
    if location is None:
        raise ValueError("location must be one of: %s" % ", ".join(l.lower() for l in _LOCATIONS))
    camera.SetCameraLocation(location)
    return {"status": "ok", "name": camera.GetName(), "location": args["location"].lower()}


def set_camera_world_view(args):
    """Place a camera at a world position looking along a view direction with an up vector."""
    camera = _find(args.get("name"))
    vec = lambda v, d: RLPy.RVector3(float(v.get("x", d[0])), float(v.get("y", d[1])), float(v.get("z", d[2])))
    require_success(camera.SetWorldView(vec(args["position"], (0, 0, 0)), vec(args["view"], (0, 1, 0)), vec(args.get("up", {}), (0, 0, 1))), "iClone could not set the camera world view")
    camera.Update()
    return {"status": "ok", "name": camera.GetName()}


def remove_camera_dof_keys(args):
    camera = _find(args.get("name"))
    result = camera.RemoveDofKeys()
    if result != RLPy.RStatus.Success:
        raise RuntimeError("iClone could not remove camera DOF keys")
    return {"status": "ok", "name": camera.GetName(), "dof_keys": camera.GetDofKeyCount()}


def remove_camera_focal_keys(args):
    camera = _find(args.get("name"))
    result = camera.RemoveFocalLengthKeys()
    if result != RLPy.RStatus.Success:
        raise RuntimeError("iClone could not remove camera focal length keys")
    return {"status": "ok", "name": camera.GetName(), "focal_length_keys": camera.GetFocalLengthKeyCount()}


def set_current_camera(args):
    camera = _find(args["name"])
    result = RLPy.RScene.SetCurrentCamera(camera)
    if result is not None and result != RLPy.RStatus.Success:
        raise RuntimeError("iClone could not activate camera")
    return {"status": "ok", "name": camera.GetName()}


def set_camera_look_at(args):
    camera = _find(args.get("name"))
    target = find_by_name(args["target_name"])
    view_position = camera.WorldTransform().T()
    view_target = target.WorldTransform().T()
    forward = view_position - view_target
    forward.Normalize()
    up_axis = RLPy.RVector3(RLPy.RVector3.UNIT_Z)
    right = up_axis.Cross(forward)
    right.Normalize()
    up = forward.Cross(right)
    orientation = RLPy.RMatrix3(
        right.x, right.y, right.z,
        up.x, up.y, up.z,
        forward.x, forward.y, forward.z,
    )
    rotation = orientation.ToEulerAngle(RLPy.EEulerOrder_XYZ, 0, 0, 0)
    control = _transform_control(camera)
    block = control.GetDataBlock()
    time = RLPy.RGlobal.GetTime()
    for axis, value in zip(("X", "Y", "Z"), rotation):
        block.SetData("Rotation/Rotation" + axis, time, RLPy.RVariant(value))
    camera.Update()
    return {"status": "ok", "camera": camera.GetName(), "target": target.GetName()}


_CAMERA_MENU = {"linear": "&Linear Camera", "orbit": "&Orbit Camera"}


def _menu_camera(kind):
    """Trigger iClone's Create > Camera > Linear/Orbit Camera menu item (RLPy has no camera constructor)."""
    from PySide2 import QtWidgets
    from shiboken2 import wrapInstance
    window = wrapInstance(int(RLPy.RUi.GetMainWindow()), QtWidgets.QMainWindow)
    for menu in window.menuBar().findChildren(QtWidgets.QMenu):
        if menu.title().replace("&", "") != "Create":
            continue
        for action in menu.actions():
            if action.menu() is not None and action.text().replace("&", "") == "Camera":
                for item in action.menu().actions():
                    if item.text() == _CAMERA_MENU[kind]:
                        item.trigger()
                        return
    raise RuntimeError("iClone's Create > Camera > %s menu item was not found (English UI expected)" % _CAMERA_MENU[kind].replace("&", ""))


def create_camera(args):
    """Add a scene camera from the Create > Camera menu (linear or orbit), or by loading an .iCam content file."""
    import os
    previous = RLPy.RScene.GetCurrentCamera()
    before = {c.GetID() for c in RLPy.RScene.GetCameras()}
    if args.get("path"):
        path = os.path.abspath(args["path"])
        if not os.path.isfile(path) or not path.lower().endswith(".icam"):
            raise ValueError("path must be an existing .iCam file (iClone camera content, Template or Custom > Camera)")
        require_success(RLPy.RFileIO.LoadFile(path), "iClone could not load the camera file")
    else:
        kind = args.get("kind", "linear")
        if kind not in _CAMERA_MENU:
            raise ValueError("kind must be linear or orbit")
        _menu_camera(kind)
    new = [c for c in RLPy.RScene.GetCameras() if c.GetID() not in before]
    if not new:
        raise RuntimeError("No new camera appeared in the scene")
    if args.get("new_name"):
        new[0].SetName(args["new_name"])
    # The menu item makes the new camera current; keep the viewport on the previous one unless asked.
    if not args.get("activate") and previous is not None:
        RLPy.RScene.SetCurrentCamera(previous)
    return {"status": "ok", "cameras": [c.GetName() for c in new], "current_camera": RLPy.RScene.GetCurrentCamera().GetName()}


def register(registry):
    name = {"type": "string", "description": "Camera name (default: current camera)"}
    frame = {"type": "integer", "description": "Frame index (default: current time)"}
    xyz = {"type": "object", "properties": {"x": {"type": "number"}, "y": {"type": "number"}, "z": {"type": "number"}}}
    registry["get_camera"] = {"handler": get_camera, "main_thread": True, "description": "Read the parameters of the current or a named camera: focal length, field of view, clipping planes, projection mode, aperture and depth of field.", "inputSchema": {"type": "object", "properties": {"name": name}}}
    registry["get_camera_capabilities"] = {"handler": get_camera_capabilities, "main_thread": True, "description": "Check what an iClone 8 camera supports before animating it: transform control, DOF, key counts, look-at mode.", "inputSchema": {"type": "object", "properties": {"name": name}}}
    registry["set_camera"] = {"handler": set_camera, "main_thread": True, "description": "Change focal length (current time), clipping planes (integer or float) and projection mode of a camera.", "inputSchema": {"type": "object", "properties": {"name": name, "focal_length": {"type": "number"}, "near_clipping_plane": {"type": "number"}, "far_clipping_plane": {"type": "number"}, "near_clipping_plane_f": {"type": "number"}, "far_clipping_plane_f": {"type": "number"}, "perspective": {"type": "boolean", "description": "true perspective, false orthographic"}}}}
    registry["set_camera_transform"] = {"handler": set_camera_transform, "main_thread": True, "description": "Set the position and rotation of a real scene camera at the current time.", "inputSchema": {"type": "object", "properties": {"name": name, "position": xyz, "rotation_degrees": xyz}, "required": ["name"]}}
    registry["set_camera_focal_key"] = {"handler": set_camera_focal_key, "main_thread": True, "description": "Add a focal length key at a frame (default current).", "inputSchema": {"type": "object", "properties": {"name": name, "focal_length": {"type": "number"}, "frame": frame}, "required": ["focal_length"]}}
    registry["set_camera_dof"] = {"handler": set_camera_dof, "main_thread": True, "description": "Add a depth-of-field key with focus, range, transition regions, blur scales, blend distance, center color weight and edge decay. Unspecified fields keep the current values.", "inputSchema": {"type": "object", "properties": {"name": name, "frame": frame, "enabled": {"type": "boolean"}, "focus": {"type": "number"}, "range": {"type": "number"}, "near_transition_region": {"type": "number"}, "far_transition_region": {"type": "number"}, "near_blur_scale": {"type": "number"}, "far_blur_scale": {"type": "number"}, "min_blend_distance": {"type": "number"}, "center_color_weight": {"type": "number"}, "edge_decay_power": {"type": "number"}, "strength": {"type": "number", "description": "Key transition strength (default 50)"}}}}
    registry["remove_camera_dof_key"] = {"handler": remove_camera_dof_key, "main_thread": True, "description": "Remove the depth-of-field key at a frame (default current).", "inputSchema": {"type": "object", "properties": {"name": name, "frame": frame}}}
    registry["remove_camera_focal_key"] = {"handler": remove_camera_focal_key, "main_thread": True, "description": "Remove the focal length key at a frame (default current).", "inputSchema": {"type": "object", "properties": {"name": name, "frame": frame}}}
    registry["remove_camera_dof_keys"] = {"handler": remove_camera_dof_keys, "main_thread": True, "description": "Remove all depth-of-field keys of the camera.", "inputSchema": {"type": "object", "properties": {"name": name}}}
    registry["remove_camera_focal_keys"] = {"handler": remove_camera_focal_keys, "main_thread": True, "description": "Remove all focal length keys of the camera.", "inputSchema": {"type": "object", "properties": {"name": name}}}
    registry["set_current_camera"] = {"handler": set_current_camera, "main_thread": True, "description": "Activate a scene camera for the viewport and rendering.", "inputSchema": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}}
    registry["set_camera_look_at"] = {"handler": set_camera_look_at, "main_thread": True, "description": "Aim a camera at an object at the current frame by creating rotation keys.", "inputSchema": {"type": "object", "properties": {"name": name, "target_name": {"type": "string"}}, "required": ["target_name"]}}
    registry["set_camera_location"] = {"handler": set_camera_location, "main_thread": True, "description": "Move a camera to a preset view: front, right, top, left, bottom, back, face, all, focus or home.", "inputSchema": {"type": "object", "properties": {"name": name, "location": {"type": "string", "enum": [l.lower() for l in _LOCATIONS]}}, "required": ["location"]}}
    registry["set_camera_world_view"] = {"handler": set_camera_world_view, "main_thread": True, "description": "Place a camera at a world position with a view direction and up vector.", "inputSchema": {"type": "object", "properties": {"name": name, "position": xyz, "view": xyz, "up": xyz}, "required": ["position", "view"]}}
    registry["create_camera"] = {"handler": create_camera, "main_thread": True, "description": "Add a real scene camera (animatable, unlike the Preview Camera) at the current view: iClone's Create > Camera menu (kind linear or orbit, default linear), or load an .iCam file with path. The current camera stays current unless activate is true. Cameras cannot be cloned.", "inputSchema": {"type": "object", "properties": {"kind": {"type": "string", "enum": ["linear", "orbit"]}, "path": {"type": "string", "description": "Optional .iCam file to load instead of the menu"}, "new_name": {"type": "string"}, "activate": {"type": "boolean", "description": "Make the new camera current (default false)"}}}}
