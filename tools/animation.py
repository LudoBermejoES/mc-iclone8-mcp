"""RIClip properties and generic RControl / RFloatControl / RTransformControl key tools."""
import math

import RLPy
from tools.common import frame_time, ms_time, require_success, rl_string, time_ms
from tools.objects import find_by_name

CLIP_TRACKS = ("skeleton", "face", "viseme")
CONTROL_CONFIRM = "DELETE_CONTROL_KEYS"
TRANSITIONS = {
    "none": "ETransitionType__None", "linear": "ETransitionType_Linear", "step": "ETransitionType_Step",
    "ease_in": "ETransitionType_Ease_In", "ease_out": "ETransitionType_Ease_Out",
    "ease_out_in": "ETransitionType_Ease_Out_In", "ease_in_out": "ETransitionType_Ease_In_Out",
}


def _t(time):
    return {"ms": time_ms(time), "frame": RLPy.RGlobal.GetFps().GetFrameIndex(time)}


def _first(result):
    """SWIG returns (status, value) for output arguments; keep the value."""
    if isinstance(result, (list, tuple)):
        require_success(result[0], "iClone could not read the value")
        return result[1]
    return result


def _transition(name):
    if name not in TRANSITIONS:
        raise ValueError("Unsupported transition: %s" % name)
    return getattr(RLPy, TRANSITIONS[name])


def _transition_name(value):
    for name, attr in TRANSITIONS.items():
        if getattr(RLPy, attr, None) == value:
            return name
    return rl_string(value)


def _owner(args):
    obj = find_by_name(args["name"])
    return obj


def _clip(args):
    obj = _owner(args)
    track = args.get("track", "skeleton")
    if track not in CLIP_TRACKS:
        raise ValueError("track must be one of %s" % ", ".join(CLIP_TRACKS))
    getter = {"skeleton": "GetSkeletonComponent", "face": "GetFaceComponent", "viseme": "GetVisemeComponent"}[track]
    component = getattr(obj, getter, lambda: None)()
    if component is None:
        raise RuntimeError("%s has no %s component" % (obj.GetName(), track))
    index = int(args["clip_index"])
    if index < 0 or index >= component.GetClipCount():
        raise ValueError("clip_index is outside the available clips")
    return obj, component.GetClip(index), index


def get_clip_details(args):
    obj, clip, index = _clip(args)
    return {
        "object": obj.GetName(), "track": args.get("track", "skeleton"), "clip_index": index,
        "type": rl_string(clip.GetType()),
        "start": _t(clip.GetStartOffset()), "scene_start": _t(clip.ClipTimeToSceneTime(RLPy.RTime())), "length": _t(clip.GetLength()),
        "clip_length": _t(clip.GetClipLength()), "last_key_time": _t(clip.GetLastKeyTime()),
        "speed": clip.GetSpeed(), "loop_count": clip.GetLoopCount(),
        "transition_range": _t(clip.GetTransitionRange()),
        "fade_in": {"type": _transition_name(clip.GetTransitionType(True)), "strength": clip.GetTransitionStrength(True)},
        "fade_out": {"type": _transition_name(clip.GetTransitionType(False)), "strength": clip.GetTransitionStrength(False)},
        "weight_layer_control": rl_string(clip.GetWeightLayerControlName()),
        "rts_layer_control": rl_string(clip.GetRtsLayerControlName()),
        "rts_clip_control": rl_string(clip.GetRtsClipControlName()),
    }


def set_clip_properties(args):
    obj, clip, index = _clip(args)
    changed = []
    if "length_ms" in args:
        require_success(clip.SetLength(ms_time(args["length_ms"])), "iClone could not set the clip length")
        changed.append("length_ms")
    if "transition_range_ms" in args:
        require_success(clip.SetTransitionRange(ms_time(args["transition_range_ms"])), "iClone could not set the transition range")
        changed.append("transition_range_ms")
    for field, fade_in in (("fade_in", True), ("fade_out", False)):
        if field in args:
            value = args[field]
            kind = value.get("type", _transition_name(clip.GetTransitionType(fade_in)))
            strength = float(value.get("strength", clip.GetTransitionStrength(fade_in)))
            if strength < 0 or strength > 100:
                raise ValueError("%s strength must be between 0 and 100" % field)
            require_success(clip.SetTransitionType(fade_in, _transition(kind), strength), "iClone could not set %s" % field)
            changed.append(field)
    for field, method in (("weight_layer_control", "SetWeightLayerControlName"), ("rts_layer_control", "SetRtsLayerControlName"), ("rts_clip_control", "SetRtsClipControlName")):
        if field in args:
            require_success(getattr(clip, method)(args[field]), "iClone could not set %s" % field)
            changed.append(field)
    if "timecode" in args:
        value = args["timecode"]
        require_success(clip.AddTimecodeData(float(value["fps"]), float(value["milliseconds"])), "iClone could not add the timecode")
        changed.append("timecode")
    if not changed:
        raise ValueError("No property given")
    return {"status": "ok", "object": obj.GetName(), "clip_index": index, "changed": changed}


def convert_clip_time(args):
    obj, clip, index = _clip(args)
    if ("scene_frame" in args) == ("clip_frame" in args):
        raise ValueError("Give exactly one of scene_frame or clip_frame")
    if "scene_frame" in args:
        return {"object": obj.GetName(), "clip_index": index, "clip_time": _t(clip.SceneTimeToClipTime(frame_time(args["scene_frame"])))}
    return {"object": obj.GetName(), "clip_index": index, "scene_time": _t(clip.ClipTimeToSceneTime(frame_time(args["clip_frame"])))}


def _control(args):
    """The named control of an object, or of one of its clips when clip_index is given."""
    obj = _owner(args)
    if "clip_index" in args:
        obj, clip, _ = _clip(args)
        control = clip.GetControl(args["control"], obj)
    else:
        control = obj.GetControl(args["control"])
    if control is None:
        raise RuntimeError("%s has no control named %s" % (obj.GetName(), args["control"]))
    return obj, control


def _transform_dict(transform):
    position, scale = transform.T(), transform.S()
    angles = transform.R().ToRotationMatrix().ToEulerAngle(RLPy.EEulerOrder_XYZ)
    return {
        "position": {"x": position.x, "y": position.y, "z": position.z},
        "scale": {"x": scale.x, "y": scale.y, "z": scale.z},
        "rotation_degrees": {"x": math.degrees(angles.x), "y": math.degrees(angles.y), "z": math.degrees(angles.z)},
    }


def _value_at(control, time):
    if hasattr(control, "GetTransformKeyAt"):
        value = RLPy.RTransform()
        control.GetValue(time, value)
        return _transform_dict(value)
    if hasattr(control, "GetValue"):
        return _first(control.GetValue(time, 0.0))
    return None


def get_control_keys(args):
    obj, control = _control(args)
    count = control.GetKeyCount()
    limit = min(count, int(args.get("max_keys", 200)))
    keys = []
    for index in range(limit):
        time = RLPy.RTime()
        control.GetKeyTimeAt(index, time)
        keys.append({
            "index": index, "time": _t(time), "value": _value_at(control, time),
            "transition": _transition_name(control.GetKeyTransitionType(time)),
            "strength": control.GetKeyTransitionStrength(time),
        })
    result = {"object": obj.GetName(), "control": args["control"], "has_keys": control.HasKeys(), "key_count": count, "keys": keys, "max_time": _t(control.MaxControlTime())}
    if hasattr(control, "GetRotationOrder"):
        result["kind"] = "transform"
    elif hasattr(control, "OptimizeKeys"):
        result["kind"] = "float"
    return result


def get_control_value(args):
    obj, control = _control(args)
    return {"object": obj.GetName(), "control": args["control"], "time": _t(frame_time(args.get("frame"))), "value": _value_at(control, frame_time(args.get("frame")))}


def set_control_value(args):
    """Float controls only; transforms use set_transform."""
    obj, control = _control(args)
    if not hasattr(control, "OptimizeKeys"):
        raise ValueError("Not a float control; use set_transform for Transform")
    transition = _transition(args["transition"]) if "transition" in args else RLPy.ETransitionType__None
    require_success(control.SetValue(frame_time(args.get("frame")), float(args["value"]), transition), "iClone could not set the control value")
    return {"status": "ok", "object": obj.GetName(), "control": args["control"], "value": float(args["value"])}


def set_control_key_value_at(args):
    """Change the value stored in the key with this index (float controls)."""
    obj, control = _control(args)
    if not hasattr(control, "SetValueAt") or not hasattr(control, "OptimizeKeys"):
        raise ValueError("Not a float control")
    require_success(control.SetValueAt(int(args["index"]), float(args["value"])), "iClone could not change the key")
    return {"status": "ok", "object": obj.GetName(), "control": args["control"], "index": int(args["index"])}


def set_control_key_transition(args):
    obj, control = _control(args)
    strength = float(args.get("strength", 50.0))
    if strength < 0 or strength > 100:
        raise ValueError("strength must be between 0 and 100")
    require_success(control.SetKeyTransition(frame_time(args["frame"]), _transition(args["transition"]), strength), "iClone could not set the key transition")
    return {"status": "ok", "object": obj.GetName(), "control": args["control"], "frame": args["frame"], "transition": args["transition"], "strength": strength}


def move_control_keys(args):
    obj, control = _control(args)
    if "offset_frames" in args:
        if "frame" not in args:
            raise ValueError("frame is required with offset_frames")
        require_success(control.MoveKey(frame_time(args["frame"]), frame_time(args["offset_frames"])), "iClone could not move the key")
    elif "start_frame" in args:
        require_success(control.MoveAllKey(frame_time(args["start_frame"])), "iClone could not move the keys")
    else:
        raise ValueError("Give frame + offset_frames (one key) or start_frame (all keys)")
    return {"status": "ok", "object": obj.GetName(), "control": args["control"]}


def remove_control_keys(args):
    if args.get("confirm") != CONTROL_CONFIRM:
        raise ValueError("confirm must be %s" % CONTROL_CONFIRM)
    obj, control = _control(args)
    if "index" in args:
        result = control.RemoveKeyAt(int(args["index"]))
    elif "frame" in args:
        result = control.RemoveKey(frame_time(args["frame"]))
    elif "start_frame" in args and "end_frame" in args:
        result = control.RemoveKeys(frame_time(args["start_frame"]), frame_time(args["end_frame"]), bool(args.get("exclude_bound", False)))
    elif args.get("all"):
        result = control.ClearKeys()
    else:
        raise ValueError("Give index, frame, start_frame + end_frame, or all=true")
    require_success(result, "iClone could not remove the keys")
    return {"status": "ok", "object": obj.GetName(), "control": args["control"]}


def optimize_float_keys(args):
    obj, control = _control(args)
    if not hasattr(control, "OptimizeKeys"):
        raise ValueError("Not a float control")
    # OptimizeKeys crashed iClone 8.77 (access violation) on a control with no keys (smoke run 2026-12-12 r2).
    if control.GetKeyCount() < 2:
        raise ValueError("The control has %d keys; optimizing needs at least 2" % control.GetKeyCount())
    if int(args["end_frame"]) <= int(args["start_frame"]):
        raise ValueError("end_frame must be after start_frame")
    # `error` is in the control's own value units (PathPosition runs 0-1): r3 removed nothing at 0.01 on keys 0/0.6716/.../1
    require_success(control.OptimizeKeys(frame_time(args["start_frame"]), frame_time(args["end_frame"]), RLPy.RGlobal.GetFps(), float(args.get("error", 0.5))), "iClone could not optimize the keys")
    return {"status": "ok", "object": obj.GetName(), "control": args["control"]}


def register(registry):
    obj = {"name": {"type": "string", "description": "Avatar or prop name."}}
    clip = dict(obj, track={"type": "string", "enum": list(CLIP_TRACKS), "description": "Which clip track (default skeleton)."}, clip_index={"type": "integer", "minimum": 0})
    control = dict(obj, control={"type": "string", "description": "Control name, e.g. Transform, Opacity."}, clip_index={"type": "integer", "minimum": 0, "description": "Read the control of this clip instead of the object."}, track=clip["track"])
    fade = {"type": "object", "properties": {"type": {"type": "string", "enum": list(TRANSITIONS)}, "strength": {"type": "number", "minimum": 0, "maximum": 100}}}
    frame = {"type": "integer", "minimum": 0}
    trans = {"type": "string", "enum": list(TRANSITIONS)}

    def add(name, handler, description, properties, required):
        registry[name] = {"handler": handler, "main_thread": True, "description": description, "inputSchema": {"type": "object", "properties": properties, "required": required}}

    add("get_clip_details", get_clip_details, "Read an animation, face or viseme clip: start, length, speed, loops, fade in/out, transition range and layer control names (times in ms and frames).", clip, ["name", "clip_index"])
    add("set_clip_properties", set_clip_properties, "Change a clip's length, transition range, fade in/out, layer control names or timecode. Speed and loop count have their own tools (set_clip_speed, set_clip_loop_count).", dict(clip, length_ms={"type": "integer", "minimum": 0}, transition_range_ms={"type": "integer", "minimum": 0}, fade_in=fade, fade_out=fade, weight_layer_control={"type": "string"}, rts_layer_control={"type": "string"}, rts_clip_control={"type": "string"}, timecode={"type": "object", "properties": {"fps": {"type": "number"}, "milliseconds": {"type": "number"}}, "required": ["fps", "milliseconds"]}), ["name", "clip_index"])
    add("convert_clip_time", convert_clip_time, "Convert a scene frame to clip time, or clip time to a scene frame, taking speed and offset into account. Give exactly one of scene_frame or clip_frame.", dict(clip, scene_frame=frame, clip_frame=frame), ["name", "clip_index"])
    add("get_control_keys", get_control_keys, "List the keys of an object's (or a clip's) control: time, value, transition type and strength. Transform values are position, scale and rotation in degrees.", dict(control, max_keys={"type": "integer", "minimum": 1}), ["name", "control"])
    add("get_control_value", get_control_value, "Read a control's interpolated value at a frame (default current frame).", dict(control, frame=frame), ["name", "control"])
    add("set_control_value", set_control_value, "Set a float control's value with a key at a frame (default current frame). Use set_transform for Transform.", dict(control, frame=frame, value={"type": "number"}, transition=trans), ["name", "control", "value"])
    add("set_control_key_value_at", set_control_key_value_at, "Change the value of the float key with the given index.", dict(control, index={"type": "integer", "minimum": 0}, value={"type": "number"}), ["name", "control", "index", "value"])
    add("set_control_key_transition", set_control_key_transition, "Set the interpolation type and strength of the key at a frame, on any control.", dict(control, frame=frame, transition=trans, strength={"type": "number", "minimum": 0, "maximum": 100}), ["name", "control", "frame", "transition"])
    add("move_control_keys", move_control_keys, "Move one key (frame + offset_frames) or all keys of a control (start_frame: they begin there).", dict(control, frame=frame, offset_frames={"type": "integer"}, start_frame=frame), ["name", "control"])
    add("remove_control_keys", remove_control_keys, "Remove keys of a control by index, frame, frame range, or all. Destructive.", dict(control, index={"type": "integer", "minimum": 0}, frame=frame, start_frame=frame, end_frame=frame, exclude_bound={"type": "boolean"}, all={"type": "boolean"}, confirm={"type": "string", "enum": [CONTROL_CONFIRM]}), ["name", "control", "confirm"])
    add("optimize_float_keys", optimize_float_keys, "Reduce redundant keys of a float control between two frames. error is the tolerance in the control's own value units (default 0.5: for a 0-1 control such as PathPosition pass a small value like 0.01 and expect few removals); the reply does not count removed keys, read get_control_keys after.", dict(control, start_frame=frame, end_frame=frame, error={"type": "number", "minimum": 0}), ["name", "control", "start_frame", "end_frame"])
