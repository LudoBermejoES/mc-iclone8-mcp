"""RIClip properties and generic RControl / RFloatControl / RTransformControl key tools."""
import difflib
import math

import RLPy
from tools.common import frame_time, ms_time, require_success, rl_string, time_ms
from tools.objects import find_by_name

CLIP_TRACKS = ("skeleton", "face", "viseme")
CONTROL_CONFIRM = "DELETE_CONTROL_KEYS"
LAYER_CONFIRM = "EDIT_MOTION_LAYER"
CLEAR_LAYER_CONFIRM = "CLEAR_MOTION_LAYER"
# Edit Motion Layer channels: float controls in the datablock of clip.GetControl("Layer", bone). Rotation in radians
# (the tools take degrees), Position in cm (only RL_BoneRoot and CC_Base_Hip have it). Writing through the Layer
# RTransformControl itself (SetValue, datablock SetData) keys nothing that moves the bone (live, 2026-12-13).
LAYER_CHANNELS = {"rotation": ("Rotation/RotationX", "Rotation/RotationY", "Rotation/RotationZ"),
                  "translation": ("Position/PositionX", "Position/PositionY", "Position/PositionZ")}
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
    # Float controls (PathPosition) store no key transition: iClone 8.77 reads ETransitionType_Count (36) for every key.
    if value == getattr(RLPy, "ETransitionType_Count", None):
        return None
    for name, attr in TRANSITIONS.items():
        if getattr(RLPy, attr, None) == value:
            return name
    return rl_string(value)


def _owner(args):
    obj = find_by_name(args["name"])
    return obj


def _scene_start(component, clip):
    """Scene time where the clip starts. ClipTimeToSceneTime reads 0 for viseme clips placed later (live check
    2026-12-12, clips at frames 300 and 900), so when its answer does not hit the clip, scan the timeline for the runs
    of frames covered by a clip and pick the run with this clip's length (clip indexes follow insertion, not time)."""
    fps = RLPy.RGlobal.GetFps()
    length = clip.GetLength().ToInt()
    start = clip.ClipTimeToSceneTime(RLPy.RTime())
    hit = component.GetClipByTime(fps.IndexedFrameTime(fps.GetFrameIndex(start) + max(1, fps.GetFrameIndex(clip.GetLength()) // 2)))
    if hit is not None and hit.GetLength().ToInt() == length:
        return start, None
    runs, previous = [], None  # (first frame, clip length in ticks) of each stretch covered by one clip length
    for frame in range(fps.GetFrameIndex(RLPy.RGlobal.GetEndTime()) + 1):
        hit = component.GetClipByTime(fps.IndexedFrameTime(frame))
        current = hit.GetLength().ToInt() if hit is not None else None
        if hit is not None and current != previous:
            runs.append((frame, current))
        previous = current
    # Only trust the scan when every clip has its own run and its own length: back-to-back clips merge into one
    # run, and a 4-clip test with equal lengths gave a wrong start (live check 2026-12-13).
    lengths = [component.GetClip(i).GetLength().ToInt() for i in range(component.GetClipCount())]
    matches = [frame for frame, run_length in runs if run_length == length]
    if len(runs) != len(lengths) or len(set(lengths)) != len(lengths) or len(matches) != 1:
        return None, "scene_start unknown: iClone reports 0 for this clip and the timeline scan is ambiguous (clips of equal length or back to back)"
    return fps.IndexedFrameTime(matches[0]), None


# RIClip.GetTransitionData has 4 times. Measured on body clips (iClone 8.77): 0 = GetTransitionRange (blend in, before
# the clip starts), 2 = blend out, after the clip's own end; 1 and 3 changed nothing.
BLEND_AFTER = 2


def _set_blend_after(clip, ms):
    if float(ms) < 0:
        raise ValueError("blend_after_ms must be 0 or more")
    old = clip.GetTransitionData()
    data = RLPy.TimeVector()
    for i in range(len(old)):
        data.append(ms_time(ms) if i == BLEND_AFTER else old[i])
    require_success(clip.SetTransitionData(data), "iClone could not set the blend after the clip")


def _clip_component(args):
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
    return obj, component, component.GetClip(index), index


def _clip(args):
    obj, _component, clip, index = _clip_component(args)
    return obj, clip, index


def get_clip_details(args):
    obj, component, clip, index = _clip_component(args)
    scene_start, note = _scene_start(component, clip)
    blends = clip.GetTransitionData()  # keep the vector alive while its elements are read (see common.items)
    result = {
        "object": obj.GetName(), "track": args.get("track", "skeleton"), "clip_index": index,
        "type": rl_string(clip.GetType()),
        "start": _t(clip.GetStartOffset()), "scene_start": _t(scene_start) if scene_start is not None else None, "length": _t(clip.GetLength()),
        "clip_length": _t(clip.GetClipLength()), "last_key_time": _t(clip.GetLastKeyTime()),
        "speed": clip.GetSpeed(), "loop_count": clip.GetLoopCount(),
        "transition_range": _t(clip.GetTransitionRange()),
        "blend_after": _t(blends[BLEND_AFTER]) if len(blends) > BLEND_AFTER else None,
        "fade_in": {"type": _transition_name(clip.GetTransitionType(True)), "strength": clip.GetTransitionStrength(True)},
        "fade_out": {"type": _transition_name(clip.GetTransitionType(False)), "strength": clip.GetTransitionStrength(False)},
        "weight_layer_control": rl_string(clip.GetWeightLayerControlName()),
        "rts_layer_control": rl_string(clip.GetRtsLayerControlName()),
        "rts_clip_control": rl_string(clip.GetRtsClipControlName()),
    }
    if note:
        result["note"] = note
    return result


def set_clip_properties(args):
    obj, clip, index = _clip(args)
    changed = []
    if "length_ms" in args:
        require_success(clip.SetLength(ms_time(args["length_ms"])), "iClone could not set the clip length")
        changed.append("length_ms")
    if "transition_range_ms" in args:
        require_success(clip.SetTransitionRange(ms_time(args["transition_range_ms"])), "iClone could not set the transition range")
        changed.append("transition_range_ms")
    if "blend_after_ms" in args:
        if args.get("track", "skeleton") != "skeleton":
            raise ValueError("blend_after_ms is only verified on skeleton clips")
        _set_blend_after(clip, args["blend_after_ms"])
        changed.append("blend_after_ms")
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


def _layer(args):
    """(avatar, clip, bone, {channel: RFloatControl}) of a bone's Edit Motion Layer on a skeleton clip."""
    if "clip_index" not in args or args.get("track", "skeleton") != "skeleton":
        raise ValueError("bone needs clip_index on the skeleton track (motion layers live on a motion clip)")
    obj, clip, _ = _clip(args)
    # Twist/share bones (GetSkinBones) are driven by iClone; only animation bones carry a usable layer.
    bones = {b.GetName(): b for b in obj.GetSkeletonComponent().GetAllAnimationBone()}
    name = args["bone"]
    if name not in bones:
        close = difflib.get_close_matches(name, list(bones), n=6, cutoff=0.4)
        raise ValueError("%s has no animation bone %s; close: %s (all: get_skeleton_info animated_bones)" % (obj.GetName(), name, ", ".join(close) or "none"))
    block = clip.GetControl("Layer", bones[name]).GetDataBlock()
    have = {a.GetName() for a in block.GetAttributes()}
    channels = {c: block.GetControl(c) for group in LAYER_CHANNELS.values() for c in group if c.split("/")[0] in have}
    return obj, clip, bones[name], channels


def _is_degrees(args):
    return "bone" in args and args.get("control", "").startswith("Rotation/")


def _control(args):
    """The named control of an object, or of one of its clips when clip_index is given, or a bone's motion layer
    channel (control "Rotation/RotationX" ... "Position/PositionZ") when bone is given."""
    obj = _owner(args)
    if "bone" in args:
        obj, _clip_, _bone, channels = _layer(args)
        if args["control"] not in channels:
            raise ValueError("With bone, control is a layer channel: one of %s (\"Layer\" lists them all in get_control_keys)" % ", ".join(channels))
        return obj, channels[args["control"]]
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


def _user_value(args, value):
    return math.degrees(value) if _is_degrees(args) and value is not None else value


def _internal_value(args, value):
    return math.radians(float(value)) if _is_degrees(args) else float(value)


def _keys(args, control):
    keys = []
    for index in range(min(control.GetKeyCount(), int(args.get("max_keys", 200)))):
        time = RLPy.RTime()
        control.GetKeyTimeAt(index, time)
        keys.append({
            "index": index, "time": _t(time), "value": _user_value(args, _value_at(control, time)),
            "transition": _transition_name(control.GetKeyTransitionType(time)),
            "strength": control.GetKeyTransitionStrength(time),
        })
    return keys


def get_control_keys(args):
    if "bone" in args and args["control"] == "Layer":
        obj, _clip_, _bone, channels = _layer(args)
        out = {}
        for name, control in channels.items():
            out[name] = _keys(dict(args, control=name), control)
        return {"object": obj.GetName(), "bone": args["bone"], "units": "rotation degrees, position cm; clip frames", "channels": out}
    obj, control = _control(args)
    count = control.GetKeyCount()
    result = {"object": obj.GetName(), "control": args["control"], "has_keys": control.HasKeys(), "key_count": count, "keys": _keys(args, control), "max_time": _t(control.MaxControlTime())}
    if hasattr(control, "GetRotationOrder"):
        result["kind"] = "transform"
    elif hasattr(control, "OptimizeKeys"):
        result["kind"] = "float"
    return result


def get_control_value(args):
    obj, control = _control(args)
    return {"object": obj.GetName(), "control": args["control"], "time": _t(frame_time(args.get("frame"))), "value": _user_value(args, _value_at(control, frame_time(args.get("frame"))))}


def set_control_value(args):
    """Float controls only; transforms use set_transform."""
    obj, control = _control(args)
    if not hasattr(control, "OptimizeKeys"):
        raise ValueError("Not a float control; use set_transform for Transform")
    transition = _transition(args["transition"]) if "transition" in args else RLPy.ETransitionType__None
    require_success(control.SetValue(frame_time(args.get("frame")), _internal_value(args, args["value"]), transition), "iClone could not set the control value")
    return {"status": "ok", "object": obj.GetName(), "control": args["control"], "value": float(args["value"])}


def set_control_key_value_at(args):
    """Change the value stored in the key with this index (float controls)."""
    obj, control = _control(args)
    if not hasattr(control, "SetValueAt") or not hasattr(control, "OptimizeKeys"):
        raise ValueError("Not a float control")
    require_success(control.SetValueAt(int(args["index"]), _internal_value(args, args["value"])), "iClone could not change the key")
    return {"status": "ok", "object": obj.GetName(), "control": args["control"], "index": int(args["index"])}


def set_control_key_transition(args):
    obj, control = _control(args)
    strength = float(args.get("strength", 50.0))
    if strength < 0 or strength > 100:
        raise ValueError("strength must be between 0 and 100")
    if hasattr(control, "OptimizeKeys") and "bone" not in args:
        # Motion layer channels do store it (linear/step change the curve, live 2026-12-13). Live check 2026-12-12: on a float control SetKeyTransition returns Success and stores nothing.
        raise ValueError("%s is a float control: iClone 8.77 stores no key transition on float controls (only on Transform)" % args["control"])
    time = frame_time(args["frame"])
    require_success(control.SetKeyTransition(time, _transition(args["transition"]), strength), "iClone could not set the key transition")
    if control.GetKeyTransitionType(time) != _transition(args["transition"]):
        raise RuntimeError("iClone accepted the transition but the key at frame %s does not read it back (is there a key at that frame? see get_control_keys)" % args["frame"])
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
    if hasattr(control, "OptimizeKeys") and not args.get("all") and "bone" not in args:
        # Motion layer channels remove single keys and ranges correctly (RemoveKey/RemoveKeyAt/RemoveKeys, live 2026-12-13).
        # Live check 2026-12-12 (PathPosition): RemoveKey(time) deleted every key and detached the path,
        # RemoveKeyAt and RemoveKeys returned Success and removed nothing.
        raise ValueError("%s is a float control: iClone 8.77 cannot remove single keys from it (RemoveKey deletes all of them); only all=true is supported" % args["control"])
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
    # Live checks 2026-12-12 (PathPosition, iClone 8.77): OptimizeKeys left 1 of 11 keys whatever the error and the
    # frame range (0.001 to 0.5, range 12-48 too), crashed iClone with the range past the last key, and with 3 keys
    # removed nothing. RemoveKey on float controls deletes every key, so no safe reduction can be written either.
    raise RuntimeError("optimize_float_keys is not supported: iClone 8.77's RFloatControl.OptimizeKeys collapses the keys "
                       "to the first one (or crashes iClone), and float keys cannot be removed one by one. %s keeps its %d keys"
                       % (args["control"], control.GetKeyCount()))


# ---- Edit Motion Layer ----

def plan_layer_keys(frames, mode, current, existing):
    """Pure planning of edit_motion_layer.
    frames: ints (a zero-offset anchor key) or {"frame", "rotation_degrees": {x,y,z}, "translation": {x,y,z}}.
    current(channel, frame) -> the layer's value there (degrees / cm); existing: {channel: set of keyed frames}.
    Every entry keys all three rotation channels (a missing axis is 0); translation channels only when some entry
    gives translation. Returns ({frame: {channel: value}}, [(frame, channel)] that would overwrite a key)."""
    if mode not in ("add", "replace"):
        raise ValueError("mode must be add or replace")
    entries = [f if isinstance(f, dict) else {"frame": f} for f in frames]
    if not entries:
        raise ValueError("frames is empty")
    groups = [("rotation_degrees", LAYER_CHANNELS["rotation"])]
    if any("translation" in e for e in entries):
        groups.append(("translation", LAYER_CHANNELS["translation"]))
    plan, overwrites = {}, []
    for entry in entries:
        frame = int(entry["frame"])
        if frame < 0 or frame in plan:
            raise ValueError("frames must be distinct and >= 0 (frame %s)" % frame)
        plan[frame] = {}
        for field, channels in groups:
            value = entry.get(field) or {}
            for axis, channel in zip("xyz", channels):
                offset = float(value.get(axis, 0.0))
                plan[frame][channel] = offset + (current(channel, frame) if mode == "add" else 0.0)
                if frame in existing.get(channel, ()):
                    overwrites.append((frame, channel))
    return plan, overwrites


def _keyed_frames(control):
    fps, out = RLPy.RGlobal.GetFps(), set()
    for index in range(control.GetKeyCount()):
        time = RLPy.RTime()
        control.GetKeyTimeAt(index, time)
        out.add(fps.GetFrameIndex(time))
    return out


def edit_motion_layer(args):
    """Key a bone's Edit Motion Layer offsets on a motion clip."""
    obj, clip, _bone, channels = _layer(args)
    scaled = lambda c: c.startswith("Rotation/")
    current = lambda c, f: _user_value({"bone": 1, "control": c}, _value_at(channels[c], frame_time(f))) if c in channels else 0.0
    plan, overwrites = plan_layer_keys(args["frames"], args.get("mode", "add"), current,
                                       {c: _keyed_frames(ctl) for c, ctl in channels.items()})
    missing = sorted({c for keys in plan.values() for c in keys if c not in channels})
    if missing:
        raise ValueError("%s has no %s layer channel (translation exists only on RL_BoneRoot and CC_Base_Hip)" % (args["bone"], ", ".join(missing)))
    if overwrites and args.get("confirm") != LAYER_CONFIRM:
        raise ValueError("%d existing layer keys would be overwritten (first: frame %s %s); pass confirm=%s" % (len(overwrites), overwrites[0][0], overwrites[0][1], LAYER_CONFIRM))
    transition = _transition(args["transition"]) if "transition" in args else None
    # No undo: iClone's undo does not record layer keys written from Python (RGlobal.BeginAction/EndAction around
    # them gave an empty undo step, live 2026-12-13). clear_motion_layer over the range is the way back.
    for frame, values in sorted(plan.items()):
        for channel, value in values.items():
            time = frame_time(frame)
            require_success(channels[channel].SetValue(time, math.radians(value) if scaled(channel) else value),
                            "iClone could not key %s at frame %s" % (channel, frame))
            if transition is not None:
                require_success(channels[channel].SetKeyTransition(time, transition, float(args.get("strength", 50.0))), "iClone could not set the transition")
    keyed = [{"frame": f, "values": {c: round(current(c, f), 4) for c in v}} for f, v in sorted(plan.items())]
    return {"status": "ok", "object": obj.GetName(), "bone": args["bone"], "mode": args.get("mode", "add"),
            "units": "rotation degrees, position cm; clip frames at the project fps", "overwritten": len(overwrites),
            "keyed": keyed, "undo": "not recorded by iClone; clear_motion_layer over these frames"}


def clear_motion_layer(args):
    if args.get("confirm") != CLEAR_LAYER_CONFIRM:
        raise ValueError("confirm must be %s" % CLEAR_LAYER_CONFIRM)
    obj, _clip_, _bone, channels = _layer(args)
    ranged = "start_frame" in args or "end_frame" in args
    removed = {}
    for name, control in channels.items():
        before = control.GetKeyCount()
        if ranged:
            start, end = int(args.get("start_frame", 0)), int(args.get("end_frame", 10 ** 7))
            # RemoveKeys with bExcludeBound False removes the keys on both bounds.
            result = control.RemoveKeys(frame_time(start), frame_time(end), False)
        else:
            result = control.ClearKeys()
        require_success(result, "iClone could not remove the %s keys" % name)
        removed[name] = before - control.GetKeyCount()
    return {"status": "ok", "object": obj.GetName(), "bone": args["bone"], "removed": removed}


def register(registry):
    obj = {"name": {"type": "string", "description": "Avatar or prop name."}}
    clip = dict(obj, track={"type": "string", "enum": list(CLIP_TRACKS), "description": "Which clip track (default skeleton)."}, clip_index={"type": "integer", "minimum": 0})
    bone = {"type": "string", "description": "Animation bone (get_skeleton_info animated_bones, e.g. CC_Base_R_Upperarm): use the bone's Edit Motion Layer on the skeleton clip clip_index."}
    control = dict(obj, control={"type": "string", "description": "Control name, e.g. Transform, Opacity. With bone: a layer channel Rotation/RotationX|Y|Z (degrees) or Position/PositionX|Y|Z (cm, root and hip only); \"Layer\" in get_control_keys lists every channel."}, clip_index={"type": "integer", "minimum": 0, "description": "Read the control of this clip instead of the object."}, track=clip["track"], bone=bone)
    fade = {"type": "object", "properties": {"type": {"type": "string", "enum": list(TRANSITIONS)}, "strength": {"type": "number", "minimum": 0, "maximum": 100}}}
    frame = {"type": "integer", "minimum": 0}
    trans = {"type": "string", "enum": list(TRANSITIONS)}

    def add(name, handler, description, properties, required):
        registry[name] = {"handler": handler, "main_thread": True, "description": description, "inputSchema": {"type": "object", "properties": properties, "required": required}}

    add("get_clip_details", get_clip_details, "Read an animation, face or viseme clip: start, length, speed, loops, fade in/out, transition range, blend after the end and layer control names (times in ms and frames).", clip, ["name", "clip_index"])
    add("set_clip_properties", set_clip_properties, "Change a clip's length, blends (transition_range_ms = blend in, before the clip starts; blend_after_ms = blend out past its end, body clips only), fade in/out, layer control names or timecode. Speed and loop count have their own tools (set_clip_speed, set_clip_loop_count).", dict(clip, length_ms={"type": "integer", "minimum": 0}, transition_range_ms={"type": "integer", "minimum": 0}, blend_after_ms={"type": "integer", "minimum": 0}, fade_in=fade, fade_out=fade, weight_layer_control={"type": "string"}, rts_layer_control={"type": "string"}, rts_clip_control={"type": "string"}, timecode={"type": "object", "properties": {"fps": {"type": "number"}, "milliseconds": {"type": "number"}}, "required": ["fps", "milliseconds"]}), ["name", "clip_index"])
    add("convert_clip_time", convert_clip_time, "Convert a scene frame to clip time, or clip time to a scene frame, taking speed and offset into account. Give exactly one of scene_frame or clip_frame.", dict(clip, scene_frame=frame, clip_frame=frame), ["name", "clip_index"])
    add("get_control_keys", get_control_keys, "List the keys of an object's (or a clip's) control: time, value, transition type and strength (transition null on float controls, which store none). Transform values are position, scale and rotation in degrees.", dict(control, max_keys={"type": "integer", "minimum": 1}), ["name", "control"])
    add("get_control_value", get_control_value, "Read a control's interpolated value at a frame (default current frame).", dict(control, frame=frame), ["name", "control"])
    add("set_control_value", set_control_value, "Set a float control's value with a key at a frame (default current frame). Use set_transform for Transform.", dict(control, frame=frame, value={"type": "number"}, transition=trans), ["name", "control", "value"])
    add("set_control_key_value_at", set_control_key_value_at, "Change the value of the float key with the given index.", dict(control, index={"type": "integer", "minimum": 0}, value={"type": "number"}), ["name", "control", "index", "value"])
    add("set_control_key_transition", set_control_key_transition, "Set the interpolation type and strength of the key at a frame of a Transform control (float controls such as PathPosition store no transition; refused).", dict(control, frame=frame, transition=trans, strength={"type": "number", "minimum": 0, "maximum": 100}), ["name", "control", "frame", "transition"])
    add("move_control_keys", move_control_keys, "Move one key (frame + offset_frames) or all keys of a control (start_frame: they begin there).", dict(control, frame=frame, offset_frames={"type": "integer"}, start_frame=frame), ["name", "control"])
    add("remove_control_keys", remove_control_keys, "Remove keys of a control by index, frame, frame range, or all. Destructive. Float controls (PathPosition) accept only all=true.", dict(control, index={"type": "integer", "minimum": 0}, frame=frame, start_frame=frame, end_frame=frame, exclude_bound={"type": "boolean"}, all={"type": "boolean"}, confirm={"type": "string", "enum": [CONTROL_CONFIRM]}), ["name", "control", "confirm"])
    add("optimize_float_keys", optimize_float_keys, "Not supported in iClone 8.77 (always refuses, changes nothing): the native key reduction collapses a float control to its first key or crashes iClone.", dict(control, start_frame=frame, end_frame=frame, error={"type": "number", "minimum": 0}), ["name", "control", "start_frame", "end_frame"])
    xyz = {"type": "object", "properties": {"x": {"type": "number"}, "y": {"type": "number"}, "z": {"type": "number"}}}
    entry = {"oneOf": [frame, {"type": "object", "properties": {"frame": frame, "rotation_degrees": xyz, "translation": xyz}, "required": ["frame"]}]}
    layer = dict(obj, clip_index=clip["clip_index"], bone=bone)
    add("edit_motion_layer", edit_motion_layer, "Edit Motion Layer from the MCP: key per-bone offsets on a motion clip (iClone's undo does not record them: revert with clear_motion_layer). frames: clip frames at the project fps; a bare number is a zero-offset anchor key, an object gives rotation_degrees {x,y,z} (the bone's layer channels, Euler XYZ) and, on RL_BoneRoot/CC_Base_Hip only, translation cm. mode add (on top of the existing layer, default) or replace. Keys interpolate smoothly by default; transition sets linear/step/... on every key. Overwriting existing layer keys needs confirm.", dict(layer, frames={"type": "array", "items": entry, "minItems": 1}, mode={"type": "string", "enum": ["add", "replace"]}, transition=trans, strength={"type": "number", "minimum": 0, "maximum": 100}, confirm={"type": "string", "enum": [LAYER_CONFIRM], "description": "Only needed when a key already exists at one of the frames."}), ["name", "clip_index", "bone", "frames"])
    add("clear_motion_layer", clear_motion_layer, "Remove a bone's Edit Motion Layer keys on a motion clip: all of them, or those between start_frame and end_frame (inclusive, clip frames). Not undoable. Destructive.", dict(layer, start_frame=frame, end_frame=frame, confirm={"type": "string", "enum": [CLEAR_LAYER_CONFIRM]}), ["name", "clip_index", "bone", "confirm"])
