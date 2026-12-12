import RLPy

from tools.common import require_success
from tools.objects import _SEARCH_TYPES
from tools.rl_util import enum_names, flags


def _frame(time, fps):
    return fps.GetFrameIndex(time)


def _time(frame, fps):
    return fps.IndexedFrameTime(frame)


def _fps_value(fps):
    return fps.ToFloat()


def _timecode_time(text, fps):
    """HH:MM:SS:FF (non-drop) to an RTime; RFps.FromTimecodeFormattedString returned frame 0 for every input in the 2026-12-12 smoke run."""
    parts = str(text).replace(";", ":").split(":")
    if len(parts) != 4 or not all(p.strip().isdigit() for p in parts):
        raise ValueError("timecode must look like HH:MM:SS:FF, got %r" % text)
    hours, minutes, seconds, frames = (int(p) for p in parts)
    nominal = int(round(fps.ToFloat()))
    if frames >= nominal:
        raise ValueError("frame part %d must be below the frame rate %d" % (frames, nominal))
    return _time((hours * 3600 + minutes * 60 + seconds) * nominal + frames, fps)


def get_timeline(_args):
    fps = RLPy.RGlobal.GetFps()
    current, start, end = RLPy.RGlobal.GetTime(), RLPy.RGlobal.GetStartTime(), RLPy.RGlobal.GetEndTime()
    return {
        "fps": _fps_value(fps),
        "playing": RLPy.RGlobal.IsPlaying(),
        "current_frame": _frame(current, fps),
        "current_seconds": fps.SecondFromFrameTime(current),
        "current_timecode": fps.ToTimecodeFormattedString(current),
        "start_frame": _frame(start, fps),
        "end_frame": _frame(end, fps),
        "project_length_frame": _frame(RLPy.RGlobal.GetProjectLength(), fps),
        "preview_start_frame": _frame(RLPy.RGlobal.GetPreviewStartTime(), fps),
        "preview_end_frame": _frame(RLPy.RGlobal.GetPreviewEndTime(), fps),
    }


def set_timeline(args):
    fps = RLPy.RGlobal.GetFps()
    if "frame" in args:
        target = _time(args["frame"], fps)
    elif "milliseconds" in args:
        target = fps.FrameTimeFromSecond(args["milliseconds"] / 1000.0)
    elif "seconds" in args:
        target = fps.FrameTimeFromSecond(float(args["seconds"]))
    elif "timecode" in args:
        target = _timecode_time(args["timecode"], fps)
    else:
        raise ValueError("frame, seconds, milliseconds or timecode is required")
    require_success(RLPy.RGlobal.SetTime(target), "iClone could not change timeline position")
    result = get_timeline({})
    if _frame(target, fps) != result["current_frame"]:  # iClone clamps to the project length without an error
        result["warning"] = "requested frame %d, but iClone clamped the position to frame %d (project length %s)" % (_frame(target, fps), result["current_frame"], result.get("project_length_frame"))
    return result


def set_timeline_range(args):
    """Set project length, play range and preview range, in frames (each one optional)."""
    fps = RLPy.RGlobal.GetFps()
    for key, setter in (("project_length_frame", RLPy.RGlobal.SetProjectLength), ("start_frame", RLPy.RGlobal.SetStartTime), ("end_frame", RLPy.RGlobal.SetEndTime), ("preview_start_frame", RLPy.RGlobal.SetPreviewStartTime), ("preview_end_frame", RLPy.RGlobal.SetPreviewEndTime)):
        if key in args:
            require_success(setter(_time(args[key], fps)), "iClone rejected %s" % key)
    return get_timeline({})


def convert_time(args):
    """Convert between frames, seconds and timecode with the project FPS."""
    fps = RLPy.RGlobal.GetFps()
    if "frame" in args:
        time = _time(args["frame"], fps)
    elif "seconds" in args:
        time = fps.FrameTimeFromSecond(float(args["seconds"]))
    elif "timecode" in args:
        time = _timecode_time(args["timecode"], fps)
    else:
        raise ValueError("frame, seconds or timecode is required")
    return {"fps": _fps_value(fps), "frame": _frame(time, fps), "seconds": fps.SecondFromFrameTime(time), "timecode": fps.ToTimecodeFormattedString(time)}


def undo_redo(args):
    action = args["action"]
    if action not in ("undo", "redo"):
        raise ValueError("action must be undo or redo")
    for _ in range(int(args.get("steps", 1))):
        (RLPy.RGlobal.Undo if action == "undo" else RLPy.RGlobal.Redo)()
    return {"status": "ok", "action": action, "steps": int(args.get("steps", 1))}


def get_motion_settings(_args):
    value = RLPy.RGlobal.GetMotionSettingOptions()
    names = {n: getattr(RLPy, "EMotionSettingOption_" + n) for n in enum_names("EMotionSettingOption")}
    return {"active": [n for n, v in names.items() if value & v], "auxiliary_light": RLPy.RGlobal.IsAuxiliaryLightEnabled(), "available": list(names)}


def set_motion_settings(args):
    if "options" in args:
        require_success(RLPy.RGlobal.SetMotionSettingOptions(flags("EMotionSettingOption", args["options"])), "iClone rejected the motion setting options")
    if "auxiliary_light" in args:
        RLPy.RGlobal.SetAuxiliaryLightEnabled(bool(args["auxiliary_light"]))
    return get_motion_settings({})


def play(args):
    fps = RLPy.RGlobal.GetFps()
    start = _time(args.get("start_frame", _frame(RLPy.RGlobal.GetStartTime(), fps)), fps)
    end = _time(args.get("end_frame", _frame(RLPy.RGlobal.GetEndTime(), fps)), fps)
    RLPy.RGlobal.Play(start, end)
    return {"status": "ok"}


def pause(_args):
    RLPy.RGlobal.Pause()
    return get_timeline({})


def stop(_args):
    RLPy.RGlobal.Stop()
    return get_timeline({})


def clear_scene_animations(args):
    if args.get("confirm") != "DELETE_ALL_SCENE_ANIMATIONS":
        raise ValueError("confirm must be DELETE_ALL_SCENE_ANIMATIONS")
    RLPy.RGlobal.Stop()
    objects, seen, failed = [], set(), []
    for object_type in _SEARCH_TYPES:
        for obj in RLPy.RScene.FindObjects(object_type):
            if obj.GetID() in seen:
                continue
            seen.add(obj.GetID())
            if RLPy.RGlobal.RemoveAllAnimations(obj) == RLPy.RStatus.Success:
                objects.append(obj.GetName())
            else:
                failed.append(obj.GetName())
    RLPy.RGlobal.SetTime(RLPy.RGlobal.GetStartTime())
    return {"status": "ok", "cleared_objects": objects, "failed_objects": failed}


def register(registry):
    I = {"type": "integer"}
    empty = {"type": "object", "properties": {}}

    def add(name, handler, description, schema):
        registry[name] = {"handler": handler, "main_thread": True, "description": description, "inputSchema": schema}

    add("get_timeline", get_timeline, "Return FPS, playback state, current time, play range, project length and preview range (frames).", empty)
    add("set_timeline", set_timeline, "Move the playhead by frame, seconds, milliseconds or timecode.", {"type": "object", "properties": {"frame": I, "seconds": {"type": "number"}, "milliseconds": I, "timecode": {"type": "string"}}})
    add("set_timeline_range", set_timeline_range, "Set the project length, play range (start/end) and preview range, in frames.", {"type": "object", "properties": {"project_length_frame": I, "start_frame": I, "end_frame": I, "preview_start_frame": I, "preview_end_frame": I}})
    add("convert_time", convert_time, "Convert a frame, seconds or timecode value to all three with the project FPS.", {"type": "object", "properties": {"frame": I, "seconds": {"type": "number"}, "timecode": {"type": "string"}}})
    add("play_timeline", play, "Start timeline playback.", {"type": "object", "properties": {"start_frame": I, "end_frame": I}})
    add("pause_timeline", pause, "Pause the timeline.", empty)
    add("stop_timeline", stop, "Stop the timeline.", empty)
    add("undo_redo", undo_redo, "Undo or redo the last recorded step(s).", {"type": "object", "properties": {"action": {"type": "string", "enum": ["undo", "redo"]}, "steps": {"type": "integer", "minimum": 1}}, "required": ["action"]})
    add("get_motion_settings", get_motion_settings, "Read the global motion setting options (align to actor, reset motion root...) and the auxiliary light state.", empty)
    add("set_motion_settings", set_motion_settings, "Set the global motion setting options (replaces the flag set) and/or the auxiliary light.", {"type": "object", "properties": {"options": {"type": "array", "items": {"type": "string", "enum": enum_names("EMotionSettingOption")}}, "auxiliary_light": {"type": "boolean"}}})
    add("clear_scene_animations", clear_scene_animations, "Delete all animations of the supported objects in the scene. Destructive.", {"type": "object", "properties": {"confirm": {"type": "string", "enum": ["DELETE_ALL_SCENE_ANIMATIONS"]}}, "required": ["confirm"]})
