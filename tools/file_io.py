"""RFileIO operations beyond project.py: USD/GoZ/BVH export, typed saves, FBX loading and conversion."""
import os

import RLPy

from tools.objects import find_by_name
from tools.rl_util import CONFIRM_PROP, apply_props, check_output, enum_names, enum_value, flags, status_ok


def _frame_time(frame):
    return RLPy.RGlobal.GetFps().IndexedFrameTime(int(frame))


def _target(args):
    return find_by_name(args["name"])


_USD_PROPS = {
    "omni": "bOmni", "turn_y_up": "bTurnYUp", "include_light": "bIncludeLight", "include_ibl": "bIncludeIbl",
    "include_switch_camera": "bIncludeSwitchCamera", "delete_hidden_face": "bDeleteHiddenFace", "multi_motion": "bMultiMotion",
    "motion_only": "bMotionOnly", "export_selected": "bExportSelected", "character_only": "bCharacterOnly",
    "static_mesh": "bStaticMesh", "include_motion": "bIncludeMotion", "max_texture_size": "iMaxTextureSize", "fps": "iFps",
    "only_ik_bone_animation": "bOnlyIkBoneAnimation", "remove_facial_bone_animation": "bRemoveFacialBoneAnimation",
    "bake_subdivision": "bBakeSubdivision", "export_orm_texture": "bExportOrmTexture",
}
_GOZ_PROPS = {"create": "bIsCreate", "do_scale": "bDoScale", "pose_file_path": "strPoseFilePath"}


def export_usd(args):
    if args.get("export_selected"):
        # Live check 2026-12-12: with a prop or an avatar selected (RScene.SelectObject) the file holds only the camera
        # settings (1.9 KB, no mesh prim), with or without static_mesh.
        raise ValueError("export_selected is not supported: iClone 8.77 writes an empty USD stage with it. Export the whole scene, or one object with export_fbx")
    path = check_output(args["path"], args)
    option = apply_props(RLPy.RSUsdExportOption(), args, _USD_PROPS)
    status_ok(RLPy.RFileIO.ExportUsdFile(
        path, args.get("prim_name", "iClone"), float(args.get("meter_per_unit", 0.01)),
        enum_value("EMaterialType", args.get("material_type", "RTX_Real_Time")),
        enum_value("EIncludeMotionType", args.get("include_motion_type", "Current_Animation")),
        enum_value("EPostEffect", args.get("post_effect", "Default")), option), "export USD")
    return {"status": "ok", "path": path}


def export_gozmesh(args):
    # GoZ hands meshes to ZBrush through its bridge in C:\Users\Public\Pixologic; without it ExportGoZFile fails for
    # props and avatars alike (live check 2026-12-12, no ZBrush installed).
    if not os.path.isdir(os.path.join(os.environ.get("PUBLIC", r"C:\Users\Public"), "Pixologic")):
        raise RuntimeError("GoZ export needs ZBrush's GoZ bridge (C:\\Users\\Public\\Pixologic), which is not installed")
    folder = args["folder"]
    if not os.path.isdir(folder):
        raise FileNotFoundError("Output folder not found: %s" % folder)
    objects = RLPy.ObjectVector()
    for name in args["names"]:
        objects.append(find_by_name(name))
    setting = apply_props(RLPy.RExportGoZMeshOption(), args, _GOZ_PROPS)
    if "pose" in args:
        setting.ePose = enum_value("EExportGoZPose", args["pose"])
    status_ok(RLPy.RFileIO.ExportGoZFile(objects, folder, setting), "export to GoZ")
    return {"status": "ok", "folder": folder, "names": args["names"]}


def export_bvh(args):
    obj = _target(args)
    path = check_output(args["path"], args)
    if "start_frame" in args or "end_frame" in args or "y_up" in args or "sample_z" in args:
        start = _frame_time(args.get("start_frame", 0))
        end = _frame_time(args["end_frame"]) if "end_frame" in args else RLPy.RGlobal.GetEndTime()
        result = RLPy.RFileIO.ExportBvhFile2(obj, path, start, end, bool(args.get("sample_z", True)), bool(args.get("y_up", True)), False)
    else:
        result = RLPy.RFileIO.ExportBvhFile(obj, path)
    status_ok(result, "export BVH")
    return {"status": "ok", "name": obj.GetName(), "path": path}


def save_file(args):
    """Save an object as an iClone content file of the given type (RFileIO.SaveFile)."""
    obj = _target(args)
    path = check_output(args["path"], args)
    setting = RLPy.RSaveFileSetting()
    setting.SetSaveType(enum_value("ESaveFileType", args["save_type"]))
    if "start_frame" in args and "end_frame" in args:
        setting.SetSaveRange(_frame_time(args["start_frame"]), _frame_time(args["end_frame"]))
    option = None  # keep a Python reference until SaveFile returns
    if "facial_flags" in args:
        option = RLPy.RSaveFacialAnimationOption()
        option.SetFlag(flags("ESaveFacialAnimationOption", args["facial_flags"]))
    elif any(k in args for k in ("motion_plus_options", "motion_clip_options", "save_timecode", "timecode_start_time", "timecode_fps")):
        option = RLPy.RSaveMotionPlusOption()
        if "motion_plus_options" in args:
            option.SetMotionPlusOption(flags("ESaveMotionPlusOption", args["motion_plus_options"]))
        if "motion_clip_options" in args:
            option.SetMotionClipOption(flags("ESaveMotionClipOption", args["motion_clip_options"]))
        if "save_timecode" in args:
            option.SetSaveTimecode(bool(args["save_timecode"]))
        if "timecode_start_time" in args:
            option.SetTimecodeStartTime(float(args["timecode_start_time"]))
        if "timecode_fps" in args:
            option.SetTimecodeFps(float(args["timecode_fps"]))
    if option is not None:
        setting.SetSaveFileOption(option)
    status_ok(RLPy.RFileIO.SaveFile(obj, setting, path), "save the file")
    return {"status": "ok", "name": obj.GetName(), "path": path, "save_type": args["save_type"]}


def load_fbx(args):
    path = args["path"]
    if not os.path.isfile(path):
        raise FileNotFoundError("FBX file not found: %s" % path)
    option = enum_value("EImportFbxOption", args["import_as"]) if "import_as" in args else RLPy.EImportFbxOption__None
    # Character Creator 4 opens a modal "Select Characterize Profile" dialog (auto-detected profile, OK/Cancel) while
    # importing a humanoid; the watcher answers it so the call does not hang (live check 2026-12-13, Dioramas-plx)
    rule = None
    if args.get("characterize_dialog"):
        from tools import dialogs
        rule = dialogs.auto_answer("Characterize Profile", args["characterize_dialog"])
    try:
        status_ok(RLPy.RFileIO.LoadFbxFile(path, option, args.get("fbxkey_path", ""), args.get("nude_template_path", ""), bool(args.get("record_step", True))), "load the FBX")
    finally:
        if rule is not None:
            dialogs.disarm(rule)
    return {"status": "ok", "path": path, "characterize_dialog_pressed": rule["pressed"] if rule else None}


def load_clothes_from_fbx(args):
    path = args["path"]
    if not os.path.isfile(path):
        raise FileNotFoundError("FBX file not found: %s" % path)
    failed = RLPy.WStringVector()
    # Unverified: needs an FBX of clothing fitted to the avatar (from Character Creator or a DCC); a box FBX fails and
    # iClone cannot export a single cloth to FBX (export_fbx on a cloth fails, live check 2026-12-12).
    status_ok(RLPy.RFileIO.LoadClotheFromFbx(_target(args), path, failed), "load clothes from the FBX (it must hold clothing meshes fitted to this avatar)")
    return {"status": "ok", "path": path, "failed_meshes": [str(m) for m in failed]}


def convert_fbx_to_rlmotion(args):
    if args.get("confirm") != "OPENS_IMPORT_DIALOG":
        raise ValueError("convert_fbx_to_rlmotion opens the modal FBX Import Settings dialog in iClone, which blocks the plugin until the user closes it: set confirm to OPENS_IMPORT_DIALOG")
    path = args["path"]
    folder = args["output_folder"]
    if not os.path.isfile(path):
        raise FileNotFoundError("FBX file not found: %s" % path)
    if not os.path.isdir(folder):
        raise FileNotFoundError("Output folder not found: %s" % folder)
    status_ok(RLPy.RFileIO.ConvertFbxFileToRLMotion(path, folder, args.get("tpose_path", ""), args.get("thumbnail_path", ""), float(args.get("thumbnail_seconds", 0.0))), "convert the FBX to an iMotion")
    return {"status": "ok", "path": path, "output_folder": folder}


def load_facial_profile(args):
    path = args["path"]
    if not os.path.isfile(path):
        raise FileNotFoundError("Facial profile not found: %s" % path)
    obj = _target(args)
    components = [getattr(obj, getter, lambda: None)() for getter in ("GetFaceComponent", "GetVisemeComponent")]
    clips = sum(c.GetClipCount() for c in components if c is not None)
    if clips and args.get("confirm") != "ACCEPT_BAKE_DIALOG":
        # iClone then opens a modal "bake expression or viseme clips" box that blocks every tool until the user answers it (smoke r3)
        raise ValueError("%s has %d face/viseme clip(s): iClone would open a modal dialog asking to bake them first. Delete the clips, or set confirm to ACCEPT_BAKE_DIALOG once the user accepts answering that dialog in iClone" % (obj.GetName(), clips))
    status_ok(RLPy.RFileIO.LoadFacialProfile(path, obj, bool(args.get("record_step", True)), bool(args.get("keep_eye_blink_jaw_open", False))), "load the facial profile")
    return {"status": "ok", "name": obj.GetName(), "path": path}


def get_file_tags(args):
    path = args["path"]
    if not os.path.isfile(path):
        raise FileNotFoundError("File not found: %s" % path)
    tags = RLPy.WStringVector()
    status_ok(RLPy.RFileIO.GetTagsFromFileHeader(path, tags, enum_value("ETagType", args.get("tag_type", "User"))), "read the tags")
    return {"path": path, "tags": [str(t) for t in tags]}


def register(registry):
    def add(name, handler, description, properties, required=()):
        schema = {"type": "object", "properties": properties}
        if required:
            schema["required"] = list(required)
        registry[name] = {"handler": handler, "main_thread": True, "description": description, "inputSchema": schema}

    S = {"type": "string"}
    B = {"type": "boolean"}
    I = {"type": "integer"}
    NAME = {"type": "string", "description": "Object name."}
    PATH = {"type": "string", "description": "Output file path (its folder must exist)."}
    usd = {"path": PATH, "confirm": CONFIRM_PROP, "prim_name": S, "meter_per_unit": {"type": "number"},
           "material_type": {"type": "string", "enum": enum_names("EMaterialType")},
           "include_motion_type": {"type": "string", "enum": enum_names("EIncludeMotionType")},
           "post_effect": {"type": "string", "enum": enum_names("EPostEffect")}}
    usd.update({k: (I if k in ("max_texture_size", "fps") else B) for k in _USD_PROPS})
    add("export_usd", export_usd, "Export the whole scene to USD (RSUsdExportOption fields as arguments). export_selected is refused: iClone 8.77 writes an empty stage with it.", usd, ["path"])
    add("export_gozmesh", export_gozmesh, "Export objects to a folder for ZBrush GoZ. Needs ZBrush's GoZ bridge installed (C:\\Users\\Public\\Pixologic); refused without it.", {"names": {"type": "array", "items": S}, "folder": S, "create": B, "do_scale": B, "pose": {"type": "string", "enum": enum_names("EExportGoZPose")}, "pose_file_path": S}, ["names", "folder"])
    add("export_bvh", export_bvh, "Export an object's motion to BVH, optionally for a frame range.", {"name": NAME, "path": PATH, "confirm": CONFIRM_PROP, "start_frame": I, "end_frame": I, "sample_z": B, "y_up": B}, ["name", "path"])
    add("save_file", save_file, "Save an object as an iClone content file (avatar, prop, motion, pose, MotionPlus, facial animation...).", {
        "name": NAME, "path": PATH, "confirm": CONFIRM_PROP, "save_type": {"type": "string", "enum": enum_names("ESaveFileType")},
        "start_frame": I, "end_frame": I,
        "facial_flags": {"type": "array", "items": {"type": "string", "enum": enum_names("ESaveFacialAnimationOption")}},
        "motion_plus_options": {"type": "array", "items": {"type": "string", "enum": enum_names("ESaveMotionPlusOption")}},
        "motion_clip_options": {"type": "array", "items": {"type": "string", "enum": enum_names("ESaveMotionClipOption")}},
        "save_timecode": B, "timecode_start_time": {"type": "number"}, "timecode_fps": {"type": "number"}}, ["name", "path", "save_type"])
    add("load_fbx", load_fbx, "Import an FBX file as a character, humanoid, creature or prop.", {"path": S, "import_as": {"type": "string", "enum": enum_names("EImportFbxOption")}, "fbxkey_path": S, "nude_template_path": S, "record_step": B, "characterize_dialog": {"type": "string", "enum": ["OK", "Cancel"], "description": "Character Creator: answer its 'Select Characterize Profile' dialog (OK keeps the auto-detected profile, e.g. Mixamo_ChXXCharacter for Mixamo names). Without it the call waits for a person."}}, ["path"])
    add("load_clothes_from_fbx", load_clothes_from_fbx, "Load clothes from an FBX of clothing fitted to the avatar; reports the meshes that failed. Unverified (no clothing FBX available).", {"name": NAME, "path": S}, ["name", "path"])
    add("convert_fbx_to_rlmotion", convert_fbx_to_rlmotion, "Convert a motion FBX to an iMotion file in a folder. Opens iClone's modal FBX Import Settings dialog (the smoke run left it open on a prop FBX), so it needs confirm OPENS_IMPORT_DIALOG and a character-motion FBX.", {"confirm": {"type": "string", "enum": ["OPENS_IMPORT_DIALOG"]}, "path": S, "output_folder": S, "tpose_path": S, "thumbnail_path": S, "thumbnail_seconds": {"type": "number"}}, ["path", "output_folder", "confirm"])
    add("load_facial_profile", load_facial_profile, "Load a facial profile file onto an avatar. Refused when the avatar has face or viseme clips: iClone would open a modal dialog (bake the clips?) that blocks every tool until the user answers it. confirm=ACCEPT_BAKE_DIALOG overrides, only when the user accepts that dialog.", {"name": NAME, "path": S, "record_step": B, "keep_eye_blink_jaw_open": B, "confirm": {"type": "string", "enum": ["ACCEPT_BAKE_DIALOG"]}}, ["name", "path"])
    add("get_file_tags", get_file_tags, "Read the user or developer tags in an iClone content file header.", {"path": S, "tag_type": {"type": "string", "enum": enum_names("ETagType")}}, ["path"])
