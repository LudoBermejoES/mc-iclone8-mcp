
import RLPy

from tools.objects import find_by_name
from tools.common import current_frame, frame_time, require_success, require_unit_interval, rl_string
from tools.scene_util import euler_to_quat, out_values, quat_to_euler, time_arg, to_vec3, vec


def _path_control(obj, key):
    control = obj.GetControl(key)
    if control is None:
        raise RuntimeError("Object %s has no %s control; attach it to a path first" % (obj.GetName(), key))
    return control


def list_paths(_args):
    if not hasattr(RLPy, "EObjectType_Path"):
        return {"paths": [], "supported": False}
    paths = RLPy.RScene.FindObjects(RLPy.EObjectType_Path)
    return {"supported": True, "paths": [{"id": path.GetID(), "name": path.GetName()} for path in paths]}


def get_path_info(args):
    """Inspect path controls and the currently linked path without mutating the scene."""
    obj = find_by_name(args["name"])
    frame = int(args.get("frame", current_frame()))
    time = frame_time(frame)
    linked = obj.GetLinkedObject(time)
    maximum = RLPy.RVector3()
    center = RLPy.RVector3()
    minimum = RLPy.RVector3()
    bounds_status = obj.GetBounds(maximum, center, minimum)
    return {
        "name": obj.GetName(),
        "type": rl_string(obj.GetType()),
        "frame": frame,
        "linked_path": linked.GetName() if linked is not None else None,
        "controls": {
            "PathPosition": obj.GetControl("PathPosition") is not None,
            "PathOffset": obj.GetControl("PathOffset") is not None,
        },
        "bounds": {
            "status": "ok" if bounds_status == RLPy.RStatus.Success else "failed",
            "min": {"x": minimum.x, "y": minimum.y, "z": minimum.z},
            "center": {"x": center.x, "y": center.y, "z": center.z},
            "max": {"x": maximum.x, "y": maximum.y, "z": maximum.z},
        },
    }


def follow_path(args):
    obj = find_by_name(args["name"])
    path = find_by_name(args["path_name"])
    frame = int(args.get("frame", RLPy.RGlobal.GetFps().GetFrameIndex(RLPy.RGlobal.GetTime())))
    result = obj.FollowPath(path, frame_time(frame))
    require_success(result, "iClone could not attach %s to path %s" % (obj.GetName(), path.GetName()))
    return {"status": "ok", "name": obj.GetName(), "path_name": path.GetName(), "frame": frame}


def release_path(args):
    obj = find_by_name(args["name"])
    frame = int(args.get("frame", RLPy.RGlobal.GetFps().GetFrameIndex(RLPy.RGlobal.GetTime())))
    if obj.GetPath(frame_time(frame)) is None:
        raise ValueError("%s is not following a path at frame %d" % (obj.GetName(), frame))
    if args.get("keep_current_transform"):
        result = obj.ReleasePathWithCurrentTransform(frame_time(frame))
    else:
        result = obj.ReleasePath(frame_time(frame))
    require_success(result, "iClone could not release the path from %s" % obj.GetName())
    return {"status": "ok", "name": obj.GetName(), "frame": frame}


def set_path_position(args):
    obj = find_by_name(args["name"])
    frame = int(args.get("frame", RLPy.RGlobal.GetFps().GetFrameIndex(RLPy.RGlobal.GetTime())))
    position = float(args["position"])
    position = require_unit_interval(position, "position")
    control = _path_control(obj, "PathPosition")
    result = control.SetValue(frame_time(frame), position)
    require_success(result, "iClone could not set PathPosition")
    return {"status": "ok", "name": obj.GetName(), "position": position, "frame": frame}


def set_path_offset(args):
    obj = find_by_name(args["name"])
    frame = int(args.get("frame", RLPy.RGlobal.GetFps().GetFrameIndex(RLPy.RGlobal.GetTime())))
    value = args.get("position", {})
    rotation = args.get("rotation_degrees", {})
    quaternion = euler_to_quat(rotation)
    transform = RLPy.RTransform(
        RLPy.RVector3(1, 1, 1),
        quaternion,
        RLPy.RVector3(value.get("x", 0), value.get("y", 0), value.get("z", 0)),
    )
    control = _path_control(obj, "PathOffset")
    result = control.SetValue(frame_time(frame), transform)
    require_success(result, "iClone could not set PathOffset")
    return {"status": "ok", "name": obj.GetName(), "position": value, "rotation_degrees": rotation, "frame": frame}


def clear_path_keys(args):
    if args.get("confirm") != "DELETE_PATH_KEYS":
        raise ValueError("confirm must be DELETE_PATH_KEYS")
    obj = find_by_name(args["name"])
    cleared = []
    for key in ("PathPosition", "PathOffset"):
        control = obj.GetControl(key)
        if control is not None:
            result = control.ClearKeys()
            if result != RLPy.RStatus.Success:
                raise RuntimeError("iClone could not clear %s keys" % key)
            cleared.append(key)
    return {"status": "ok", "name": obj.GetName(), "cleared_controls": cleared}


_CURVE = {"smooth": "EPathCurveType_Smooth", "bezier": "EPathCurveType_Bezier"}
_TANGENT = {"bezier": "EPathTangentType_Bezier", "linear": "EPathTangentType_Linear", "smooth": "EPathTangentType_Smooth"}
_TANGENT_MODE = {"break": "EPathTangentMode_Break", "unify": "EPathTangentMode_Unify"}
_AXES = {"x": "EPathFollowAxis_X", "y": "EPathFollowAxis_Y", "z": "EPathFollowAxis_Z",
         "-x": "EPathFollowAxis_NegativeX", "-y": "EPathFollowAxis_NegativeY", "-z": "EPathFollowAxis_NegativeZ"}


def _name_of(enum_map, value):
    for key, attr in enum_map.items():
        if getattr(RLPy, attr) == value:
            return key
    return rl_string(value)


def _get_path(name):
    path = find_by_name(name)
    if not hasattr(path, "GetControlPointCount"):
        raise ValueError("%s is not a path" % name)
    return path


def _point_dict(point):
    return {
        "position": vec(point.Position),
        "rotation_degrees": quat_to_euler(point.Orientation),
        "in_tangent": vec(point.InTangent),
        "out_tangent": vec(point.OutTangent),
        "in_tangent_type": _name_of(_TANGENT, point.InTangentType),
        "out_tangent_type": _name_of(_TANGENT, point.OutTangentType),
        "tangent_mode": _name_of(_TANGENT_MODE, point.TangentMode),
    }


def _make_point(spec, base=None):
    """RPathControlPoint from a dict; fields absent from spec keep the values of base."""
    point = base if base is not None else RLPy.RPathControlPoint()
    if "position" in spec:
        point.Position = to_vec3(spec["position"])
    if "rotation_degrees" in spec:
        point.Orientation = euler_to_quat(spec["rotation_degrees"])
    if "in_tangent" in spec:
        point.InTangent = to_vec3(spec["in_tangent"])
    if "out_tangent" in spec:
        point.OutTangent = to_vec3(spec["out_tangent"])
    for key, field, mapping in (("in_tangent_type", "InTangentType", _TANGENT), ("out_tangent_type", "OutTangentType", _TANGENT),
                                ("tangent_mode", "TangentMode", _TANGENT_MODE)):
        if key in spec:
            if spec[key] not in mapping:
                raise ValueError("Unsupported %s: %s" % (key, spec[key]))
            setattr(point, field, getattr(RLPy, mapping[spec[key]]))
    return point


def _spec(item):
    """A control-point dict: a bare {x,y,z} is the position; anything else without position/tangent fields is refused."""
    if "position" in item or any(k in item for k in ("rotation_degrees", "in_tangent", "out_tangent", "tangent_mode")):
        return item
    if any(k in item for k in "xyz"):
        return {"position": item}
    raise ValueError("A point needs position {x,y,z} (or bare x, y, z)")


def create_path(args):
    """Create a path from control points (each {x,y,z}, or a dict with position/tangents)."""
    points = args["points"]
    if len(points) < 2:
        raise ValueError("A path needs at least 2 points")
    vector = RLPy.RPathControlPointVector()
    for item in points:
        vector.push_back(_make_point(_spec(item)))
    path = RLPy.RScene.CreatePath(vector, bool(args.get("closed", False)))
    if path is None:
        raise RuntimeError("iClone could not create the path")
    if args.get("new_name"):
        path.SetName(args["new_name"])
    return {"status": "ok", "id": path.GetID(), "name": path.GetName(), "control_points": path.GetControlPointCount()}


def get_path_points(args):
    """Read a path's settings and, optionally, its control points."""
    path = _get_path(args["name"])
    count = path.GetControlPointCount()
    color = path.GetColor()
    info = {
        "name": path.GetName(),
        "control_point_count": count,
        "closed": path.IsClosed(),
        "curve_type": _name_of(_CURVE, path.GetCurveType()),
        "length": path.GetLength(),
        "projected_to_terrain": path.IsProjectedToTerrain(),
        "color": {"r": color.R(), "g": color.G(), "b": color.B()},
    }
    if args.get("include_points", True):
        info["points"] = [_point_dict(out_values(path.GetControlPoint(i), "iClone could not read control point %d" % i)[0]) for i in range(count)]
    return info


def set_path(args):
    """Change path settings: closed, color, terrain projection, curve conversion, direction."""
    path = _get_path(args["name"])
    done = []
    if "closed" in args:
        require_success(path.SetClosed(bool(args["closed"])), "iClone could not change the closed state")
        done.append("closed")
    if "color" in args:
        c = args["color"]
        require_success(path.SetColor(RLPy.RRgb(c.get("r", 1), c.get("g", 1), c.get("b", 1))), "iClone could not set the path color")
        done.append("color")
    if "projected_to_terrain" in args:
        require_success(path.SetProjectedToTerrain(bool(args["projected_to_terrain"])), "iClone could not change terrain projection")
        done.append("projected_to_terrain")
    if args.get("convert_to_bezier"):
        require_success(path.ConvertToBezier(), "iClone could not convert the path to Bezier")
        done.append("convert_to_bezier")
    if args.get("reverse_direction"):
        require_success(path.ReverseDirection(), "iClone could not reverse the path")
        done.append("reverse_direction")
    return {"status": "ok", "name": path.GetName(), "applied": done}


def edit_path_points(args):
    """Insert, replace or remove a control point of a path."""
    path = _get_path(args["name"])
    action = args["action"]
    if action == "insert_at":
        before = path.GetControlPointCount()
        path.InsertControlPointAt(require_unit_interval(args["position"], "position"))
        # the call does not return RStatus.Success even when it inserts (smoke r3): judge by the point count
        if path.GetControlPointCount() != before + 1:
            raise RuntimeError("iClone could not insert a point at that position")
    else:
        index = int(args["index"])
        count = path.GetControlPointCount()
        if action == "remove":
            if count <= 2:
                raise ValueError("A path needs at least 2 points")
            require_success(path.RemoveControlPoint(index), "iClone could not remove the control point")
        elif action == "insert":
            require_success(path.InsertControlPoint(index, _make_point(_spec(args["point"]))), "iClone could not insert the control point")
        elif action == "set":
            current = out_values(path.GetControlPoint(index), "iClone could not read control point %d" % index)[0]
            require_success(path.SetControlPoint(index, _make_point(_spec(args["point"]), current)), "iClone could not set the control point")
        else:
            raise ValueError("Unsupported action: %s" % action)
    return {"status": "ok", "name": path.GetName(), "action": action, "control_point_count": path.GetControlPointCount()}


def merge_paths(args):
    """Merge another path into this one; iClone returns the merged path."""
    path = _get_path(args["name"])
    other = _get_path(args["other_name"])
    merged = path.Merge(other)
    if merged is None:
        raise RuntimeError("iClone could not merge the paths")
    return {"status": "ok", "name": merged.GetName(), "control_point_count": merged.GetControlPointCount()}


def evaluate_path(args):
    """Refused: RIPath.Evaluate(position, time) returns only an RStatus in RLPy and no point (smoke r3)."""
    raise RuntimeError("evaluate_path is not supported: RIPath.Evaluate returns no point in this iClone build. Read the control points with get_path_points, or follow the path with an object (set_path_position) and read its transform with get_transform")


def get_path_follow_state(args):
    obj = find_by_name(args["name"])
    time = time_arg(args)
    state = out_values(obj.GetPathFollowState(time), "iClone could not read the follow state")[0]
    path = obj.GetPath(time)
    return {"name": obj.GetName(), "path": path.GetName() if path is not None else None, "follow": state.Follow,
            "follow_terrain": getattr(state, "Follow" + "Terrain"), "follow_axis": _name_of(_AXES, getattr(state, "Follow" + "Axis"))}


def set_path_follow_state(args):
    """Change how an object follows its path: orient along it, follow terrain, which axis faces forward."""
    obj = find_by_name(args["name"])
    time = time_arg(args)
    state = out_values(obj.GetPathFollowState(time), "iClone could not read the follow state")[0]
    if "follow" in args:
        state.Follow = bool(args["follow"])
    if "follow_terrain" in args:
        setattr(state, "Follow" + "Terrain", bool(args["follow_terrain"]))
    if "follow_axis" in args:
        if args["follow_axis"] not in _AXES:
            raise ValueError("Unsupported follow_axis: %s" % args["follow_axis"])
        setattr(state, "Follow" + "Axis", getattr(RLPy, _AXES[args["follow_axis"]]))
    require_success(obj.SetPathFollowState(time, state), "iClone could not set the follow state")
    return {"status": "ok", "name": obj.GetName()}



def register(registry):
    def add(name, handler, description, properties, required=()):
        registry[name] = {"handler": handler, "main_thread": True, "description": description,
                          "inputSchema": {"type": "object", "properties": properties, "required": list(required)}}

    name = {"type": "string", "description": "Object name."}
    frame = {"type": "integer", "minimum": 0, "description": "Frame index; default is the current time."}
    point = {"type": "object", "description": "Control point: position {x,y,z}, rotation_degrees, in_tangent, out_tangent, in_tangent_type/out_tangent_type (bezier|linear|smooth), tangent_mode (break|unify)."}
    add("list_paths", list_paths, "List the paths in the iClone 8 scene.", {})
    add("get_path_info", get_path_info, "Inspect the linked path, the path controls and the bounds of an object.", {"name": name, "frame": frame}, ["name"])
    add("follow_path", follow_path, "Attach an existing object to a path at a frame.", {"name": name, "path_name": {"type": "string"}, "frame": frame}, ["name", "path_name"])
    add("release_path", release_path, "Release an object from its path, optionally keeping its current transform.", {"name": name, "frame": frame, "keep_current_transform": {"type": "boolean"}}, ["name"])
    add("set_path_position", set_path_position, "Set the normalized position (0 to 1) of an object along its path.", {"name": name, "position": {"type": "number", "minimum": 0, "maximum": 1}, "frame": frame}, ["name", "position"])
    add("set_path_offset", set_path_offset, "Set the position/rotation offset of an object attached to a path.", {"name": name, "position": {"type": "object"}, "rotation_degrees": {"type": "object"}, "frame": frame}, ["name"])
    add("clear_path_keys", clear_path_keys, "Delete the PathPosition and PathOffset keys of an object. Destructive.", {"name": name, "confirm": {"type": "string", "enum": ["DELETE_PATH_KEYS"]}}, ["name", "confirm"])
    add("create_path", create_path, "Create a path from control points, each {x,y,z} or a full control-point dict.", {"points": {"type": "array", "minItems": 2, "items": {"type": "object"}}, "closed": {"type": "boolean"}, "new_name": {"type": "string"}}, ["points"])
    add("get_path_points", get_path_points, "Read a path: closed, curve type, length, color, terrain projection and control points.", {"name": name, "include_points": {"type": "boolean", "description": "Default true."}}, ["name"])
    add("set_path", set_path, "Change a path: closed, color {r,g,b}, projected_to_terrain, convert_to_bezier, reverse_direction.", {"name": name, "closed": {"type": "boolean"}, "color": {"type": "object"}, "projected_to_terrain": {"type": "boolean"}, "convert_to_bezier": {"type": "boolean"}, "reverse_direction": {"type": "boolean"}}, ["name"])
    add("edit_path_points", edit_path_points, "Edit path control points: insert, set or remove by index, or insert_at a normalized position.", {"name": name, "action": {"type": "string", "enum": ["insert", "set", "remove", "insert_at"]}, "index": {"type": "integer", "minimum": 0}, "point": point, "position": {"type": "number", "minimum": 0, "maximum": 1}}, ["name", "action"])
    add("merge_paths", merge_paths, "Merge a second path into a path; returns the merged path.", {"name": name, "other_name": {"type": "string"}}, ["name", "other_name"])
    add("evaluate_path", evaluate_path, "Not supported: iClone's RIPath.Evaluate returns no point; always errors and points to get_path_points / set_path_position + get_transform.", {"name": name, "position": {"type": "number", "minimum": 0, "maximum": 1}, "frame": frame}, ["name", "position"])
    add("get_path_follow_state", get_path_follow_state, "Read how an object follows its path (follow, terrain, forward axis).", {"name": name, "frame": frame}, ["name"])
    add("set_path_follow_state", set_path_follow_state, "Set how an object follows its path: follow, follow_terrain, follow_axis (x, y, z, -x, -y, -z).", {"name": name, "frame": frame, "follow": {"type": "boolean"}, "follow_terrain": {"type": "boolean"}, "follow_axis": {"type": "string", "enum": list(_AXES)}}, ["name"])
