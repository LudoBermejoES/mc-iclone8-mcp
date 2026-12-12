import os

import RLPy

from tools.avatar import _avatar
import math

from tools.common import frame_time, items, ms_time, require_success, rl_string, time_ms



def _face(args):
    avatar = _avatar(args.get("avatar_name"))
    component = avatar.GetFaceComponent()
    if component is None:
        raise RuntimeError("Avatar has no facial component")
    return avatar, component


def _viseme(args):
    avatar = _avatar(args.get("avatar_name"))
    component = avatar.GetVisemeComponent()
    if component is None:
        raise RuntimeError("Avatar has no viseme component")
    return avatar, component


def get_face_info(args):
    avatar, face = _face(args)
    raw_groups = list(face.GetExpressionGroups()) if hasattr(face, "GetExpressionGroups") else []
    groups = [rl_string(group) for group in raw_groups]
    expressions = {}
    for raw_group, group in zip(raw_groups, groups):
        expressions[group] = [rl_string(name) for name in face.GetExpressionNames(raw_group)]
    return {
        "avatar": avatar.GetName(),
        "clip_count": face.GetClipCount() if hasattr(face, "GetClipCount") else None,
        "expression_groups": groups,
        "expressions": expressions,
        "expression_set_uid": rl_string(face.GetExpressionSetUid()) if hasattr(face, "GetExpressionSetUid") else None,
        "auto_blink_name": rl_string(face.GetAutoBlinkName()) if hasattr(face, "GetAutoBlinkName") else None,
        "auto_blink_names": [rl_string(name) for name in face.GetAutoBlinkNames()] if hasattr(face, "GetAutoBlinkNames") else [],
        "strength": face.GetStrength() if hasattr(face, "GetStrength") else None,
    }


def set_auto_blink(args):
    avatar, face = _face(args)
    result = face.SetAutoBlinkName(args["name"])
    if result != RLPy.RStatus.Success:
        raise RuntimeError("iClone could not set the avatar auto-blink mode")
    return {"status": "ok", "avatar": avatar.GetName(), "auto_blink_name": args["name"]}


def set_face_expressiveness(args):
    avatar, face = _face(args)
    weight = float(args["weight"])
    if weight < 0 or weight > 100:
        raise ValueError("weight must be between 0 and 100")
    result = face.AddExpressivenessKey(RLPy.RGlobal.GetTime(), weight)
    if result != RLPy.RStatus.Success:
        raise RuntimeError("iClone could not add the expressiveness key")
    return {"status": "ok", "avatar": avatar.GetName(), "weight": weight}


def add_expression_keys(args):
    avatar, face = _face(args)
    expressions = args["expressions"]
    strengths = [float(value) for value in args["strengths"]]
    if not isinstance(expressions, list) or not expressions:
        raise ValueError("expressions must be a non-empty list")
    if len(strengths) % len(expressions) != 0:
        raise ValueError("strengths length must be a multiple of expressions length")
    if any(value < 0 or value > 100 for value in strengths):
        raise ValueError("expression strengths must be between 0 and 100")
    interval = ms_time(args.get("interval_ms", 0))
    try:
        face.BeginKeyEditing()
        result = face.AddExpressionKeys(RLPy.RGlobal.GetTime(), expressions, strengths, interval)
    finally:
        face.EndKeyEditing()
    if result != RLPy.RStatus.Success:
        raise RuntimeError("iClone could not add expression keys")
    return {"status": "ok", "avatar": avatar.GetName(), "expressions": expressions, "strengths": strengths}


def get_viseme_info(args):
    avatar, viseme = _viseme(args)
    return {
        "avatar": avatar.GetName(),
        "clip_count": viseme.GetClipCount() if hasattr(viseme, "GetClipCount") else None,
        "viseme_names": [rl_string(name) for name in viseme.GetVisemeNames()] if hasattr(viseme, "GetVisemeNames") else [],
        "viseme_bones": [bone.GetName() for bone in viseme.GetVisemeBones()] if hasattr(viseme, "GetVisemeBones") else [],
        "viseme_morph_weights": list(viseme.GetVisemeMorphWeights()) if hasattr(viseme, "GetVisemeMorphWeights") else [],
        "strength": viseme.GetStrength() if hasattr(viseme, "GetStrength") else None,
    }


def add_viseme_key(args):
    avatar, viseme = _viseme(args)
    key = RLPy.RVisemeKey(int(args["viseme_id"]), float(args.get("expressiveness", 50)))
    key.SetTime(frame_time(args.get("frame")))
    result = viseme.AddVisemeKey(key)
    if result != RLPy.RStatus.Success:
        raise RuntimeError("iClone could not add the viseme key")
    return {"status": "ok", "avatar": avatar.GetName(), "viseme_id": int(args["viseme_id"]), "expressiveness": float(args.get("expressiveness", 50))}


def load_vocal(args):
    avatar, viseme = _viseme(args)
    path = os.path.abspath(args["audio_path"])
    if not os.path.isfile(path):
        raise FileNotFoundError("Audio file not found: %s" % path)
    audio = RLPy.RAudio.CreateAudioObject()
    if audio.Load(path) != RLPy.RStatus.Success:
        raise RuntimeError("iClone could not load the audio file")
    frame = int(args.get("start_frame", 0))
    time = RLPy.RGlobal.GetFps().IndexedFrameTime(frame)
    clip_name = args.get("clip_name", "MCP_Vocal")
    if args.get("text"):
        result = viseme.LoadVocal(audio, args["text"], time, clip_name)
    else:
        result = viseme.LoadVocal(audio, time, clip_name)
    if result != RLPy.RStatus.Success:
        raise RuntimeError("iClone could not create visemes from the audio")
    return {"status": "ok", "avatar": avatar.GetName(), "audio_path": path, "clip_name": clip_name, "start_frame": frame}


def _t(time):
    return {"ms": time_ms(time), "frame": RLPy.RGlobal.GetFps().GetFrameIndex(time)}


def _strengths(values):
    values = [float(v) for v in values]
    if any(v < 0 or v > 100 for v in values):
        raise ValueError("strengths must be between 0 and 100")
    return values


def _clip_at(component, index):
    if index < 0 or index >= component.GetClipCount():
        raise ValueError("clip_index is outside the available clips")
    return component.GetClip(index)


def get_expression_weights(args):
    avatar, face = _face(args)
    weights = face.GetExpressionWeights(frame_time(args.get("frame")), list(args.get("expressions", [])), bool(args.get("layer", False)))
    return {"avatar": avatar.GetName(), "weights": list(weights), "expressiveness": face.GetExpressiveness(frame_time(args.get("frame")))}


def get_expression_statuses(args):
    avatar, face = _face(args)
    names = [rl_string(n) for n in face.GetExpressionNames(args["group"])]
    statuses = list(face.GetExpressionStatuses(args["group"]))
    return {"avatar": avatar.GetName(), "group": args["group"], "expressions": [{"name": n, "enabled": bool(v)} for n, v in zip(names, statuses)]}


def get_expression_bone_rotation(args):
    avatar, face = _face(args)
    angles = face.GetExpressionBoneRotation(args["bone"], args["expression"]).ToEulerAngle(RLPy.EEulerOrder_XYZ)
    return {"avatar": avatar.GetName(), "bone": args["bone"], "expression": args["expression"], "rotation_degrees": {"x": math.degrees(angles.x), "y": math.degrees(angles.y), "z": math.degrees(angles.z)}}


def set_face_pose_mode(args):
    avatar, face = _face(args)
    if args.get("enable"):
        require_success(face.SetCurrentPoseMode(), "iClone could not switch to current pose mode (Character Creator only)")
    return {"avatar": avatar.GetName(), "current_pose_mode": bool(face.IsCurrentPoseMode())}


def get_face_clips(args):
    avatar, face = _face(args)
    clips = []
    for index in range(face.GetClipCount()):
        clip = face.GetClip(index)
        clips.append({"index": index, "start": _t(clip.GetStartOffset()), "scene_start": _t(clip.ClipTimeToSceneTime(RLPy.RTime())), "length": _t(clip.GetLength())})  # start = offset inside the clip, scene_start = position on the timeline
    return {"avatar": avatar.GetName(), "clips": clips}


def add_face_clip(args):
    avatar, face = _face(args)
    start = frame_time(args.get("frame"))
    if "expressions" in args:
        if int(args.get("interval_ms", 0)) <= 0:  # smoke r3: interval 0 makes a zero-length clip that iClone refuses
            raise ValueError("interval_ms must be greater than 0 for an expression clip (time between the expression key rows)")
        strengths = _strengths(args["strengths"])
        require_success(face.AddExpressionClip(start, args["clip_name"], args["expressions"], strengths, ms_time(args.get("interval_ms", 0))), "iClone could not add the expression clip")
    else:
        if "length_ms" not in args:
            raise ValueError("length_ms is required for an empty facial clip")
        require_success(face.AddClip(start, args["clip_name"], ms_time(args["length_ms"])), "iClone could not add the facial clip")
    return {"status": "ok", "avatar": avatar.GetName(), "clip_name": args["clip_name"]}


def break_face_clip(args):
    avatar, face = _face(args)
    require_success(face.BreakClip(frame_time(args["frame"])), "iClone could not split the facial clip")
    return {"status": "ok", "avatar": avatar.GetName(), "frame": args["frame"]}


def delete_face_clip(args):
    if args.get("confirm") != "DELETE_CLIP":
        raise ValueError("confirm must be DELETE_CLIP")
    avatar, face = _face(args)
    require_success(face.DeleteClip(_clip_at(face, int(args["clip_index"]))), "iClone could not delete the facial clip")
    return {"status": "ok", "avatar": avatar.GetName(), "clip_index": int(args["clip_index"])}


def import_expression(args):
    avatar, face = _face(args)
    parts = {n[len("EWrinkleFacePart_"):].lower(): getattr(RLPy, n) for n in dir(RLPy) if n.startswith("EWrinkleFacePart_")}
    options = RLPy.ImportExpressionOptions()
    for item in args["settings"]:
        for field in ("source", "target"):
            if not os.path.isfile(item[field]):
                raise FileNotFoundError("File not found: %s" % item[field])
        setting = RLPy.RImportExpressionSetting()
        setting.SetExpressionSource(item["source"])
        setting.SetExpressionTarget(item["target"])
        if item.get("wrinkle_part"):
            if item["wrinkle_part"] not in parts:
                raise ValueError("wrinkle_part must be one of %s" % ", ".join(sorted(parts)))
            setting.SetWrinkleExpressionPart(parts[item["wrinkle_part"]])
        options.append(setting)
    require_success(face.ImportExpression(options), "iClone could not import the expression")
    return {"status": "ok", "avatar": avatar.GetName(), "imported": len(args["settings"])}


def get_viseme_words(args):
    avatar, viseme = _viseme(args)
    words = viseme.GetWords(int(args.get("clip_index", -1)))
    return {"avatar": avatar.GetName(), "words": [{"text": rl_string(w.m_strText), "start": _t(w.m_kStart), "end": _t(w.m_kEnd)} for w in words]}


def get_viseme_keys(args):
    avatar, viseme = _viseme(args)
    # Iterating the vector yields bare SwigPyObjects; indexing the same kind of vector (reach keys) crashed
    # iClone 8.77 in smoke run r4, so only the count is read until a safe way is found.
    keys_vector = viseme.GetVisemeKeys()
    if not args.get("unsafe_read_keys"):
        return {"avatar": avatar.GetName(), "key_count": len(keys_vector), "keys": None, "note": "Key details are not read: indexing these vectors crashed iClone (smoke r4)"}
    keys = [{"viseme_id": int(k.GetID()), "weight": k.GetWeight(), "time": _t(k.GetTime())} for k in items(viseme.GetVisemeKeys())]
    return {"avatar": avatar.GetName(), "key_count": len(keys), "keys": keys}


def remove_viseme_key(args):
    avatar, viseme = _viseme(args)
    key = RLPy.RVisemeKey(int(args["viseme_id"]), float(args.get("weight", 50)))
    key.SetTime(frame_time(args["frame"]))
    require_success(viseme.RemoveVisemesKey(key), "iClone could not remove the viseme key")
    return {"status": "ok", "avatar": avatar.GetName(), "frame": args["frame"]}


def set_viseme_options(args):
    avatar, viseme = _viseme(args)
    if "strength" in args:
        value = float(args["strength"])
        if value < 0 or value > 100:
            raise ValueError("strength must be between 0 and 100")
        require_success(viseme.SetStrength(value), "iClone could not set the viseme strength")
    if "sound_mute" in args:
        require_success(viseme.SetSoundMute(bool(args["sound_mute"])), "iClone could not change the viseme sound mute")
    return {"status": "ok", "avatar": avatar.GetName(), "strength": viseme.GetStrength()}


def text_to_speech(args):
    avatar, viseme = _viseme(args)
    languages = {"us": RLPy.ELanguage_US, "tw": RLPy.ELanguage_TW}
    language = args.get("language", "us")
    if language not in languages:
        raise ValueError("language must be us or tw")
    require_success(viseme.TextToSpeech(args["text"], languages[language], float(args.get("volume", 100)), float(args.get("pitch", 50)), float(args.get("speed", 50))), "iClone could not create speech from the text")
    return {"status": "ok", "avatar": avatar.GetName(), "language": language}


def text_to_viseme_data(args):
    avatar, viseme = _viseme(args)
    data = viseme.TextToVisemeData(args["text"], float(args.get("volume", 100)), float(args.get("pitch", 50)), float(args.get("speed", 50)))
    return {"avatar": avatar.GetName(), "keys": [{"time": _t(time), "viseme_id": value} for time, value in data.items()]}


# The preset names are the .ini files of iClone's Program/Default/VisemeClipStrength (8.77); other names fail.
TALKING_STYLES = ("AccuLip_AccuFace", "AccuLip_LiveFace", "Global_000", "Global_050", "Global_100", "Global_150", "Global_200",
                  "Speed_Fast", "Speed_Normal", "Speed_Slow", "Type_Bellowing", "Type_Enunciating", "Type_Impatient", "Type_Mumbling",
                  "Type_Singing", "Type_Smooth", "Type_Whispering", "Type_Yelling")


def change_talking_style(args):
    avatar, viseme = _viseme(args)
    if args["preset"] not in TALKING_STYLES:
        raise ValueError("Unknown talking style %r; presets: %s" % (args["preset"], ", ".join(TALKING_STYLES)))
    require_success(viseme.ChangeTalkingStyle(_clip_at(viseme, int(args["clip_index"])), args["preset"]),
                    "iClone could not change the talking style of that clip")
    return {"status": "ok", "avatar": avatar.GetName(), "clip_index": int(args["clip_index"]), "preset": args["preset"]}


def add_viseme_clip(args):
    avatar, viseme = _viseme(args)
    start = frame_time(args.get("frame"))
    name = args["clip_name"]
    if "smooth" in args:
        option = RLPy.RVisemeSmoothOption()
        smooth = args["smooth"]
        strength = smooth.get("strength", {})
        smoothing = smooth.get("smooth", {})
        parts = ("jaw", "lips", "tongue")
        option.SetStrengthEnable(*[part in strength for part in parts])
        option.SetStrengthValue(*[float(strength.get(part, 100)) for part in parts])
        option.SetSmoothEnable(*[part in smoothing for part in parts])
        option.SetSmoothValue(*[float(smoothing.get(part, 100)) for part in parts])
        if viseme.GetClipByTime(start) is None:
            raise ValueError("A smooth clip goes on a voice clip: no viseme clip is at frame %s (add_viseme_clip with length_ms, or add_viseme_clip_with_data)" % args.get("frame"))
        # Live check 2026-12-12: the first smooth clip on a voice clip is added; a second one makes iClone ask "The Smooth
        # clips attached to the Voice clip will be removed" (Yes/No) and fail with either answer. The watcher answers No
        # so the call cannot hang.
        from tools import dialogs
        rule = dialogs.auto_answer("Smooth clips", "No")
        try:
            result = viseme.AddVisemeOptionClip(option, start, name)
        finally:
            dialogs.disarm(rule)
        if result != RLPy.RStatus.Success:
            if rule["pressed"]:
                raise RuntimeError("This voice clip already has a smooth clip: iClone 8.77 allows one per voice clip from Python (replacing it fails even when its dialog is answered Yes)")
            raise RuntimeError("iClone could not add the smooth clip")
    elif "length_ms" in args:
        result = viseme.AddVisemesClip(start, name, ms_time(args["length_ms"]))
    else:
        raise ValueError("Give length_ms (empty clip) or smooth (per-part strength/smooth clip)")
    require_success(result, "iClone could not add the viseme clip")
    reply = {"status": "ok", "avatar": avatar.GetName(), "clip_name": name}
    if viseme.GetClipByTime(start) is None:  # smoke r3: the empty clip went to frame 0, not the requested frame
        reply["warning"] = "no viseme clip is at the requested frame: iClone may have ignored the start time; check get_clip_details (track viseme)"
    return reply


def add_viseme_clip_with_data(args):
    avatar, viseme = _viseme(args)
    path = os.path.abspath(args["audio_path"])
    if not os.path.isfile(path):
        raise FileNotFoundError("Audio file not found: %s" % path)
    audio = RLPy.RAudio.CreateAudioObject()
    require_success(audio.Load(path), "iClone could not load the audio file")
    keys = RLPy.RVisemeKeyVector()
    for item in args["keys"]:
        key = RLPy.RVisemeKey(int(item["viseme_id"]), float(item.get("weight", 50)))
        key.SetTime(ms_time(item["time_ms"]))
        keys.append(key)
    words = RLPy.RWordDataVector()
    for item in args.get("words", []):
        word = RLPy.RWordData()
        word.m_kStart = ms_time(item["start_ms"])
        word.m_kEnd = ms_time(item["end_ms"])
        word.m_strText = item["text"]
        words.append(word)
    require_success(viseme.AddVisemesClipWithData(frame_time(args.get("frame")), args["clip_name"], audio, keys, words, args.get("text", "")), "iClone could not add the viseme clip")
    return {"status": "ok", "avatar": avatar.GetName(), "clip_name": args["clip_name"], "key_count": len(keys)}


def remove_viseme_clip(args):
    if args.get("confirm") != "DELETE_CLIP":
        raise ValueError("confirm must be DELETE_CLIP")
    avatar, viseme = _viseme(args)
    if args.get("clip_name"):
        result = viseme.RemoveVisemesClip(args["clip_name"])
    elif "frame" in args:
        result = viseme.RemoveVisemesClip(frame_time(args["frame"]))
    else:
        raise ValueError("Give clip_name or frame")
    require_success(result, "iClone could not remove the viseme clip")
    return {"status": "ok", "avatar": avatar.GetName()}


def _profile(args):
    avatar = _avatar(args.get("avatar_name"))
    component = avatar.GetFacialProfileComponent()
    if component is None:
        raise RuntimeError("Avatar has no facial profile component")
    return avatar, component


def get_facial_profile_info(args):
    avatar, profile = _profile(args)
    categories = [rl_string(c) for c in profile.GetExpressionCategoryNames()]
    names = {n: getattr(RLPy, n) for n in dir(RLPy) if n.startswith("EFacialProfile_")}
    kind = profile.GetProfileType()
    return {
        "avatar": avatar.GetName(),
        "profile_type": next((n[len("EFacialProfile_"):] for n, v in names.items() if v == kind), rl_string(kind)),
        "categories": categories,
        "sliders": {c: [rl_string(s) for s in profile.GetExpressionSliderNames(c)] for c in categories},
    }


def save_facial_profile(args):
    avatar, profile = _profile(args)
    path = os.path.abspath(args["path"])
    if not os.path.isdir(os.path.dirname(path)):
        raise FileNotFoundError("Output folder not found: %s" % os.path.dirname(path))
    if profile.GetProfileType() == RLPy.EFacialProfile__None:
        raise RuntimeError("The avatar has no facial profile to save (profile type None)")
    if not path.lower().endswith(".ccfacialprofile"):
        raise ValueError("path must end in .ccFacialProfile")
    # RIFacialProfileComponent.SaveProfile fails for every path in iClone 8.77 (live check 2026-12-12); saving the
    # avatar as a facial-profile preset writes the same kind of file (_RLZeus header, like Reallusion's own profiles).
    setting = RLPy.RSaveFileSetting()
    setting.SetSaveType(RLPy.ESaveFileType_AvatarPresetFacialProfile)
    require_success(RLPy.RFileIO.SaveFile(avatar, setting, path), "iClone could not save the facial profile")
    if not os.path.isfile(path):
        raise RuntimeError("iClone reported success but wrote no file at %s" % path)
    return {"status": "ok", "avatar": avatar.GetName(), "path": path}


def import_facial_morphs(args):
    avatar, profile = _profile(args)
    path = os.path.abspath(args["path"])
    if not os.path.isfile(path):
        raise FileNotFoundError("Morph file not found: %s" % path)
    require_success(profile.ImportMorphs(path, bool(args.get("replace_same_slider", False)), list(args.get("expressions", [])), args.get("category", "")), "iClone could not import the morphs")
    return {"status": "ok", "avatar": avatar.GetName(), "path": path}


def register(registry):
    avatar = {"avatar_name": {"type": "string", "description": "Avatar name (default: first avatar)."}}
    frame = {"type": "integer", "minimum": 0}
    strength = {"type": "number", "minimum": 0, "maximum": 100}
    strings = {"type": "array", "items": {"type": "string"}}

    def add(name, handler, description, properties=None, required=()):
        registry[name] = {"handler": handler, "main_thread": True, "description": description, "inputSchema": {"type": "object", "properties": dict(avatar, **(properties or {})), "required": list(required)}}

    add("get_face_info", get_face_info, "List the facial expression groups, expressions, auto-blink modes and strength of an avatar.")
    add("set_auto_blink", set_auto_blink, "Set the avatar's auto-blink mode (a name from get_face_info auto_blink_names).", {"name": {"type": "string"}}, ["name"])
    add("set_face_expressiveness", set_face_expressiveness, "Add a facial expressiveness key (0-100) at the current frame.", {"weight": strength}, ["weight"])
    add("add_expression_keys", add_expression_keys, "Add expression keys at the current frame: strengths is a multiple of expressions (several key rows spaced by interval_ms).", {"expressions": strings, "strengths": {"type": "array", "items": {"type": "number"}}, "interval_ms": {"type": "integer", "minimum": 0}}, ["expressions", "strengths"])
    add("get_expression_weights", get_expression_weights, "Read expression weights (and expressiveness) at a frame (default current); empty expressions means all.", {"frame": frame, "expressions": strings, "layer": {"type": "boolean"}})
    add("get_expression_statuses", get_expression_statuses, "Tell which expressions of a group are enabled on the avatar.", {"group": {"type": "string"}}, ["group"])
    add("get_expression_bone_rotation", get_expression_bone_rotation, "Read the rotation (degrees) a facial bone takes in an expression.", {"bone": {"type": "string"}, "expression": {"type": "string"}}, ["bone", "expression"])
    add("set_face_pose_mode", set_face_pose_mode, "Report (and with enable=true switch to) the current pose mode of the face (Character Creator only).", {"enable": {"type": "boolean"}})
    add("get_face_clips", get_face_clips, "List the facial clips with their start and length.")
    add("add_face_clip", add_face_clip, "Add a facial clip at a frame (default current). With expressions + strengths it is an expression clip, otherwise empty with length_ms.", {"clip_name": {"type": "string"}, "frame": frame, "length_ms": {"type": "integer", "minimum": 1}, "expressions": strings, "strengths": {"type": "array", "items": {"type": "number"}}, "interval_ms": {"type": "integer", "minimum": 1, "description": "Required with expressions: time between the key rows."}}, ["clip_name"])
    add("break_face_clip", break_face_clip, "Split the facial clip at a frame.", {"frame": frame}, ["frame"])
    add("delete_face_clip", delete_face_clip, "Delete a facial clip by index. Destructive.", {"clip_index": {"type": "integer", "minimum": 0}, "confirm": {"type": "string", "enum": ["DELETE_CLIP"]}}, ["clip_index", "confirm"])
    add("import_expression", import_expression, "Import or update expressions from source/target mesh files, optionally for a wrinkle face part.", {"settings": {"type": "array", "items": {"type": "object", "properties": {"source": {"type": "string"}, "target": {"type": "string"}, "wrinkle_part": {"type": "string", "description": "blink, brow_drop, brow_raise, cheek, chin, jaw, mouth_stretch, neck, nose, purse_lips, smile, squint or sneer."}}, "required": ["source", "target"]}}}, ["settings"])
    add("get_viseme_info", get_viseme_info, "Inspect the viseme names, bones, morph weights, clip count and strength of an avatar.")
    add("add_viseme_key", add_viseme_key, "Add a viseme key (RLPy viseme id) at a frame (default current), weight in expressiveness 0-100.", {"viseme_id": {"type": "integer"}, "expressiveness": strength, "frame": frame}, ["viseme_id"])
    add("load_vocal", load_vocal, "Load an audio file and create a viseme clip from it; with text the lip-sync is aligned to that script.", {"audio_path": {"type": "string"}, "clip_name": {"type": "string"}, "start_frame": frame, "text": {"type": "string"}}, ["audio_path"])
    add("get_viseme_words", get_viseme_words, "Read the words (text, start, end) of the viseme clips; clip_index -1 means all.", {"clip_index": {"type": "integer"}})
    add("get_viseme_keys", get_viseme_keys, "Count the viseme keys. Key details (id, weight, time) are read only with unsafe_read_keys=true: indexing this kind of vector crashed iClone.", {"unsafe_read_keys": {"type": "boolean"}})
    add("remove_viseme_key", remove_viseme_key, "Remove the viseme key matching an id and frame.", {"viseme_id": {"type": "integer"}, "weight": strength, "frame": frame}, ["viseme_id", "frame"])
    add("set_viseme_options", set_viseme_options, "Set the viseme strength (0-100) and/or mute the audio of viseme clips.", {"strength": strength, "sound_mute": {"type": "boolean"}})
    add("text_to_speech", text_to_speech, "Create speech and visemes from text with iClone's text-to-speech (language us or tw).", {"text": {"type": "string"}, "language": {"type": "string", "enum": ["us", "tw"]}, "volume": strength, "pitch": strength, "speed": strength}, ["text"])
    add("text_to_viseme_data", text_to_viseme_data, "Return the viseme ids and times that a text would produce, without adding a clip.", {"text": {"type": "string"}, "volume": strength, "pitch": strength, "speed": strength}, ["text"])
    add("change_talking_style", change_talking_style, "Apply a talking style preset to a viseme clip. Presets are the names of iClone's VisemeClipStrength files: Type_Bellowing/Enunciating/Impatient/Mumbling/Singing/Smooth/Whispering/Yelling, Speed_Fast/Normal/Slow, Global_000..200, AccuLip_AccuFace, AccuLip_LiveFace.", {"clip_index": {"type": "integer", "minimum": 0}, "preset": {"type": "string", "enum": list(TALKING_STYLES)}}, ["clip_index", "preset"])
    add("add_viseme_clip", add_viseme_clip, "Add a viseme clip at a frame: empty with length_ms, or a smooth clip with smooth = {strength: {jaw, lips, tongue}, smooth: {jaw, lips, tongue}} (only the parts listed are enabled) inside a voice clip at that frame; one smooth clip per voice clip.", {"clip_name": {"type": "string"}, "frame": frame, "length_ms": {"type": "integer", "minimum": 1}, "smooth": {"type": "object"}}, ["clip_name"])
    add("add_viseme_clip_with_data", add_viseme_clip_with_data, "Add a viseme clip from an audio file with explicit viseme keys (time_ms, viseme_id, weight) and optional words (text, start_ms, end_ms).", {"clip_name": {"type": "string"}, "audio_path": {"type": "string"}, "frame": frame, "text": {"type": "string"}, "keys": {"type": "array", "items": {"type": "object", "properties": {"time_ms": {"type": "integer"}, "viseme_id": {"type": "integer"}, "weight": strength}, "required": ["time_ms", "viseme_id"]}}, "words": {"type": "array", "items": {"type": "object", "properties": {"text": {"type": "string"}, "start_ms": {"type": "integer"}, "end_ms": {"type": "integer"}}, "required": ["text", "start_ms", "end_ms"]}}}, ["clip_name", "audio_path", "keys"])
    add("remove_viseme_clip", remove_viseme_clip, "Remove a viseme clip by name or by a frame inside it. Destructive.", {"clip_name": {"type": "string"}, "frame": frame, "confirm": {"type": "string", "enum": ["DELETE_CLIP"]}}, ["confirm"])
    add("get_facial_profile_info", get_facial_profile_info, "Read the facial profile type, expression categories and their sliders.")
    add("save_facial_profile", save_facial_profile, "Save the avatar's facial profile to a file.", {"path": {"type": "string"}}, ["path"])
    add("import_facial_morphs", import_facial_morphs, "Import morphs from a file into the facial profile.", {"path": {"type": "string"}, "replace_same_slider": {"type": "boolean"}, "expressions": strings, "category": {"type": "string"}}, ["path"])
