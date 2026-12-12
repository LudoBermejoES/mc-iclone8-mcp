import os

import RLPy

from tools.objects import find_by_name
from tools.rl_util import CONFIRM_PROP, check_output, enum_names, enum_value, flags, status_ok


_PRIMITIVES = {
    "box": "Box.iProp",
    "ball": "Ball_000.iProp",
    "cone": "Cone_001.iProp",
    "cylinder": "Cylinder.iProp",
    "floor": "Floor_001.iProp",
    "torus": "Torus_001.iProp",
}


def _primitive_path(kind):
    plugin_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    iclone_root = os.path.normpath(os.path.join(plugin_root, "..", "..", ".."))
    return os.path.join(iclone_root, "Program", "Assets", "ExternalFiles", "CreateObjectMenu", "StandardPrimitive", _PRIMITIVES[kind])


def _apply_options(obj, args):
    if args.get("name"):
        obj.SetName(args["name"])
    position = args.get("position")
    scale = args.get("scale")
    if position or scale:
        current = obj.LocalTransform()
        translation = RLPy.RVector3(position.get("x", 0), position.get("y", 0), position.get("z", 0)) if position else current.T()
        current_scale = RLPy.RVector3(scale.get("x", 1), scale.get("y", 1), scale.get("z", 1)) if scale else current.S()
        transform = RLPy.RTransform(current_scale, current.R(), translation)
        obj.GetControl("Transform").SetValue(RLPy.RGlobal.GetTime(), transform)


def create_primitive(args):
    kind = args.get("type", "box").lower()
    if kind not in _PRIMITIVES:
        raise ValueError("Unsupported primitive: %s" % kind)
    before = {obj.GetID() for obj in RLPy.RScene.FindObjects(RLPy.EObjectType_Prop)}
    path = _primitive_path(kind)
    if not os.path.isfile(path):
        raise FileNotFoundError("Primitive asset not found: %s" % path)
    if RLPy.RFileIO.LoadFile(path) != RLPy.RStatus.Success:
        raise RuntimeError("iClone could not load primitive asset")
    imported = [obj for obj in RLPy.RScene.FindObjects(RLPy.EObjectType_Prop) if obj.GetID() not in before]
    if not imported:
        raise RuntimeError("Primitive loaded but no new prop was detected")
    obj = imported[-1]
    _apply_options(obj, args)
    return {"status": "ok", "name": obj.GetName(), "type": kind}


def save_project(args):
    path = args.get("path") or RLPy.RApplication.GetCurrentProjectPath()
    if not path:
        raise ValueError("path is required: the current project has no file yet")
    if args.get("path"):
        check_output(path, args)
    status_ok(RLPy.RFileIO.SaveProject(path), "save the project")
    return {"status": "ok", "path": path}


def load_project(args):
    if args.get("confirm") != "REPLACE_CURRENT_PROJECT":
        raise ValueError("Loading a project discards unsaved changes: set confirm to REPLACE_CURRENT_PROJECT")
    path = args["path"]
    if not os.path.isfile(path):
        raise FileNotFoundError("Project not found: %s" % path)
    status_ok(RLPy.RFileIO.LoadProject(path), "load the project")
    return {"status": "ok", "path": path}


def import_asset(args):
    path = args["path"]
    if not os.path.isfile(path):
        raise FileNotFoundError("Asset not found: %s" % path)
    result = RLPy.RFileIO.LoadFile(path)
    return {"status": "ok" if result == RLPy.RStatus.Success else "failed", "path": path}


def get_project_info(_args):
    fps = RLPy.RGlobal.GetFps()
    frame = fps.GetFrameIndex
    return {
        "fps": fps.ToFloat(),
        "current_project_path": RLPy.RApplication.GetCurrentProjectPath(),
        "project_length_frame": frame(RLPy.RGlobal.GetProjectLength()),
        "start_frame": frame(RLPy.RGlobal.GetStartTime()),
        "end_frame": frame(RLPy.RGlobal.GetEndTime()),
        "preview_start_frame": frame(RLPy.RGlobal.GetPreviewStartTime()),
        "preview_end_frame": frame(RLPy.RGlobal.GetPreviewEndTime()),
        "object_count": len(RLPy.RScene.FindObjects(RLPy.EObjectType_Object)),
    }


def load_motion(args):
    path = args["path"]
    if not os.path.isfile(path):
        raise FileNotFoundError("Motion file not found: %s" % path)
    obj = find_by_name(args["name"])
    time = RLPy.RGlobal.GetFps().IndexedFrameTime(args.get("start_frame", 0))
    result = RLPy.RFileIO.LoadMotion(path, time, obj)
    if result != RLPy.RStatus.Success:
        raise RuntimeError("iClone could not load the motion onto this object")
    return {"status": "ok", "name": obj.GetName(), "path": path, "start_frame": args.get("start_frame", 0)}


def preload_motion(args):
    path = args["path"]
    if not os.path.isfile(path):
        raise FileNotFoundError("Motion file not found: %s" % path)
    obj = find_by_name(args["name"])
    length = RLPy.RGlobal.GetFps().IndexedFrameTime(args["length_frames"]) if "length_frames" in args else RLPy.RGlobal.GetProjectLength()
    result = RLPy.RFileIO.PreLoadMotion(path, obj, length)
    if result != RLPy.RStatus.Success:
        raise RuntimeError("iClone could not pre-load the motion")
    return {"status": "ok", "name": obj.GetName(), "path": path}


def load_substance_painter_textures(args):
    path = args["path"]
    if not os.path.isdir(path):
        raise FileNotFoundError("Texture folder not found: %s" % path)
    obj = find_by_name(args["name"])
    method = getattr(RLPy.RFileIO, "LoadSubstancePainterTextures", None)
    if method is None:
        raise RuntimeError("This iClone installation does not expose Substance Painter texture loading")
    result = method(obj, path)
    if result != RLPy.RStatus.Success:
        raise RuntimeError("iClone could not load the Substance Painter textures")
    return {"status": "ok", "name": obj.GetName(), "path": path}


def _export_target(args):
    path = check_output(args["path"], args)
    obj = find_by_name(args["name"]) if args.get("name") else None
    if obj is None:
        selected = RLPy.RScene.GetSelectedObjects()
        if len(selected) != 1:
            raise ValueError("name is required unless exactly one object is selected")
        obj = selected[0]
    return obj, path


def _fbx_setting(setting, args):
    """Fill an RExportFbxSetting (also the RExportGlbSetting subclass) from tool arguments."""
    for key, prefix, setter in (("options", "EExportFbxOptions", setting.SetOption), ("options2", "EExportFbxOptions2", setting.SetOption2), ("options3", "EExportFbxOptions3", setting.SetOption3)):
        if key in args:
            setter(flags(prefix, args[key]))
    if "texture_size" in args:
        setting.SetTextureSize(enum_value("EExportTextureSize", args["texture_size"]))
    if "texture_format" in args:
        setting.SetTextureFormat(enum_value("EExportTextureFormat", args["texture_format"]))
    if "unreal_bone_structure" in args:
        setting.SetUnrealBoneStructure(enum_value("EUnrealBoneStructure", args["unreal_bone_structure"]))
    if "include_motion_path" in args:
        setting.SetIncludeMotionPath(args["include_motion_path"])
    if "export_level" in args:
        setting.SetExportLevel(int(args["export_level"]))
    if "motion_range_frames" in args:
        first, last = args["motion_range_frames"]
        setting.SetExportMotionRange(RLPy.RRangePair(int(first), int(last)))
    for key, method in (
        ("export_motion", "EnableExportMotion"),
        ("bake_diffuse_specular_from_shader", "EnableBakeDiffuseSpecularFromShader"),
        ("bake_diffuse_from_skin_color", "EnableBakeDiffuseFromSkinColor"),
        ("basic_bind_pose", "EnableBasicBindPose"),
        ("bake_subdivision", "EnableBakeSubdivision"),
        ("embed_timecode", "SetEmbedTimecode"),
    ):
        if key in args:
            getattr(setting, method)(bool(args[key]))
    return setting


def _export_with_setting(args, setting, operation):
    obj, path = _export_target(args)
    _fbx_setting(setting, args)
    if not RLPy.RFileIO.IsCompatibleWithExportOption(obj, setting):
        raise ValueError("These export settings are not compatible with %s" % obj.GetName())
    status_ok(RLPy.RFileIO.ExportFbxFile(obj, path, setting), operation + " (the asset may require an export license, see check_export_license)")
    return {"status": "ok", "name": obj.GetName(), "path": path}


def export_fbx(args):
    return _export_with_setting(args, RLPy.RExportFbxSetting(), "export FBX")


def export_glb(args):
    # GLB uses the same ExportFbxFile entry point with an RExportGlbSetting (a subclass of RExportFbxSetting).
    setting = RLPy.RExportGlbSetting()
    if "mesh_motion_mode" in args:
        setting.SetMeshMotionMode(enum_value("EExportMeshMotionMode", args["mesh_motion_mode"]))
    result = _export_with_setting(args, setting, "export GLB")
    # the 2026-12-12 smoke run found ExportFbxFile writing "<path>.fbx" (a binary FBX) and ignoring the GLB setting
    for written in (result["path"], result["path"] + ".fbx"):
        if os.path.isfile(written):
            with open(written, "rb") as stream:
                magic = stream.read(4)
            if magic != b"glTF":
                raise RuntimeError("iClone wrote %s, which is not a GLB (it is %s): this build ignores the GLB setting. Use export_fbx instead" % (written, "an FBX" if b"Kayd" in magic else "another format"))
            result["path"] = written
            return result
    raise RuntimeError("iClone reported success but no file was found at %s" % result["path"])


def check_export_license(args):
    obj = find_by_name(args["name"])
    return {"name": obj.GetName(), "has_export_license": bool(RLPy.RFileIO.CheckExportFbxHasLicense(obj))}


def export_obj(args):
    obj, path = _export_target(args)
    option = flags("EExport3DFileOption", args.get("options"))
    pose = args.get("pose_path", "")
    status_ok(RLPy.RFileIO.ExportObjFile(obj, path, option, pose), "export OBJ")
    return {"status": "ok", "name": obj.GetName(), "path": path, "note": "The official API documents OBJ export for Character Creator; verify the result in iClone 8."}


def load_object(args):
    path = args["path"]
    if not os.path.isfile(path):
        raise FileNotFoundError("Object file not found: %s" % path)
    method = getattr(RLPy.RFileIO, "LoadObject", None)
    if method is None:
        raise RuntimeError("LoadObject is not exposed by this iClone 8 build")
    is_light_set = path.lower().endswith(".ilight")
    if is_light_set and args.get("confirm") != "REPLACE_ALL_LIGHTS":
        raise ValueError("Loading an .iLight file replaces every light in the scene; set confirm to REPLACE_ALL_LIGHTS")
    obj = method(path, bool(args.get("record_step", True)))
    if obj is None:
        if is_light_set:  # it loaded in the smoke run although nothing is returned
            return {"status": "ok", "path": path, "note": "iClone returns no object for a light set; use list_lights", "experimental": True}
        raise RuntimeError("iClone did not return the loaded object")
    return {"status": "ok", "name": obj.GetName(), "type": obj.GetType().ToString() if hasattr(obj.GetType(), "ToString") else str(obj.GetType()), "path": path, "experimental": True}


def load_alembic(args):
    path = args["path"]
    if not os.path.isfile(path):
        raise FileNotFoundError("Alembic file not found: %s" % path)
    selected = RLPy.RScene.GetSelectedObjects()
    if len(selected) != 1:
        raise ValueError("Select exactly one target object before loading Alembic")
    axis_name = args.get("up_axis", "ECoordinateAxis_Y")
    axis = getattr(RLPy, axis_name, None)
    if axis is None:
        raise ValueError("Unknown Alembic up axis: %s" % axis_name)
    method = getattr(RLPy.RFileIO, "LoadAlembicFile", None)
    if method is None:
        raise RuntimeError("LoadAlembicFile is not exposed by this iClone 8 build")
    response = status_ok(method(selected[0], path, axis), "load Alembic")
    response.update({"name": selected[0].GetName(), "path": path, "experimental": True})
    return response


def save_thumbnail(args):
    source = args["source"]
    destination = args["destination"]
    if not os.path.isfile(source):
        raise FileNotFoundError("iClone file not found: %s" % source)
    check_output(destination, args)
    method = getattr(RLPy.RFileIO, "SaveThumbnailToFile", None)
    if method is None:
        raise RuntimeError("SaveThumbnailToFile is not exposed by this iClone 8 build")
    response = status_ok(method(source, destination), "save thumbnail")
    response.update({"source": source, "destination": destination})
    return response


def _obj_schema(properties, required=None):
    schema = {"type": "object", "properties": properties}
    if required:
        schema["required"] = required
    return schema


_NAME = {"type": "string", "description": "Object name; optional when exactly one object is selected."}
_STR_LIST = lambda prefix, text: {"type": "array", "items": {"type": "string", "enum": enum_names(prefix)}, "description": text}
_FBX_PROPS = lambda: {
    "name": _NAME,
    "path": {"type": "string", "description": "Output file path (its folder must exist)."},
    "confirm": CONFIRM_PROP,
    "options": _STR_LIST("EExportFbxOptions", "EExportFbxOptions flags (names without the prefix)."),
    "options2": _STR_LIST("EExportFbxOptions2", "EExportFbxOptions2 flags (axis, bone renaming, Unity/Unreal presets...)."),
    "options3": _STR_LIST("EExportFbxOptions3", "EExportFbxOptions3 flags."),
    "texture_size": {"type": "string", "enum": enum_names("EExportTextureSize")},
    "texture_format": {"type": "string", "enum": enum_names("EExportTextureFormat")},
    "unreal_bone_structure": {"type": "string", "enum": enum_names("EUnrealBoneStructure")},
    "include_motion_path": {"type": "string", "description": "Path of a motion file to include."},
    "export_motion": {"type": "boolean"},
    "motion_range_frames": {"type": "array", "items": {"type": "integer"}, "minItems": 2, "maxItems": 2, "description": "[first, last] frame of the exported motion."},
    "bake_diffuse_specular_from_shader": {"type": "boolean"},
    "bake_diffuse_from_skin_color": {"type": "boolean"},
    "basic_bind_pose": {"type": "boolean"},
    "bake_subdivision": {"type": "boolean"},
    "embed_timecode": {"type": "boolean"},
    "export_level": {"type": "integer"},
}


def register(registry):
    def add(name, handler, description, schema):
        registry[name] = {"handler": handler, "main_thread": True, "description": description, "inputSchema": schema}

    add("create_primitive", create_primitive, "Create a primitive from the official iClone assets (Box, Ball, Cone, Cylinder, Floor, Torus).", _obj_schema({"type": {"type": "string", "enum": list(_PRIMITIVES)}, "name": {"type": "string"}, "position": {"type": "object"}, "scale": {"type": "object"}}))
    add("save_project", save_project, "Save the current iClone project, to its own path or to a new one. Overwriting an existing file needs confirm.", _obj_schema({"path": {"type": "string", "description": "Target .iProject path; defaults to the current project path."}, "confirm": CONFIRM_PROP}))
    add("load_project", load_project, "Load an iClone project file, replacing the current scene. Needs confirm.", _obj_schema({"path": {"type": "string"}, "confirm": {"type": "string", "enum": ["REPLACE_CURRENT_PROJECT"]}}, ["path", "confirm"]))
    add("import_asset", import_asset, "Import a file supported by iClone (.iProp, .iAvatar, .fbx, etc.).", _obj_schema({"path": {"type": "string"}}, ["path"]))
    add("get_project_info", get_project_info, "Return the current project: path, FPS, project length, play range, preview range (frames) and object count.", _obj_schema({}))
    add("load_motion", load_motion, "Load an iClone motion file onto an avatar or prop at a given frame.", _obj_schema({"name": {"type": "string"}, "path": {"type": "string"}, "start_frame": {"type": "integer", "minimum": 0}}, ["name", "path"]))
    add("preload_motion", preload_motion, "Pre-load a motion file to speed up applying it later to an avatar or prop.", _obj_schema({"name": {"type": "string"}, "path": {"type": "string"}, "length_frames": {"type": "integer", "minimum": 1, "description": "Motion length in frames; defaults to the project length."}}, ["name", "path"]))
    add("load_substance_painter_textures", load_substance_painter_textures, "Load on an object the textures exported from Substance Painter, from a local folder.", _obj_schema({"name": {"type": "string"}, "path": {"type": "string"}}, ["name", "path"]))
    add("export_fbx", export_fbx, "Export one object to FBX with the full RExportFbxSetting options (flags, textures, motion, bake, Unreal bone structure).", _obj_schema(_FBX_PROPS(), ["path"]))
    glb = _FBX_PROPS()
    glb["mesh_motion_mode"] = {"type": "string", "enum": enum_names("EExportMeshMotionMode")}
    add("export_glb", export_glb, "Export one object to GLB (RExportGlbSetting through RFileIO.ExportFbxFile); takes the FBX options plus mesh_motion_mode. Experimental: the 2026-12-12 smoke run got an FBX named .glb.fbx, so the tool fails when the file is not a real GLB (use export_fbx then).", _obj_schema(glb, ["path"]))
    add("check_export_license", check_export_license, "Tell whether FBX/GLB export is licensed for an object.", _obj_schema({"name": {"type": "string"}}, ["name"]))
    add("export_obj", export_obj, "Export an object to OBJ with EExport3DFileOption flags (documented mainly for Character Creator).", _obj_schema({"name": _NAME, "path": {"type": "string"}, "confirm": CONFIRM_PROP, "options": _STR_LIST("EExport3DFileOption", "EExport3DFileOption flags."), "pose_path": {"type": "string"}}, ["path"]))
    add("load_object", load_object, "Load an iClone object file (.iProp, .ccAvatar...) and return the created object (experimental). An .iLight file replaces every scene light and needs confirm REPLACE_ALL_LIGHTS.", _obj_schema({"path": {"type": "string"}, "record_step": {"type": "boolean"}, "confirm": {"type": "string", "description": "REPLACE_ALL_LIGHTS, only for .iLight files."}}, ["path"]))
    add("load_alembic", load_alembic, "Load an Alembic animation onto the selected object (experimental).", _obj_schema({"path": {"type": "string"}, "up_axis": {"type": "string", "enum": ["ECoordinateAxis_X", "ECoordinateAxis_NegativeX", "ECoordinateAxis_Y", "ECoordinateAxis_NegativeY", "ECoordinateAxis_Z", "ECoordinateAxis_NegativeZ"]}}, ["path"]))
    add("save_thumbnail", save_thumbnail, "Extract the thumbnail of an iClone file to an image.", _obj_schema({"source": {"type": "string"}, "destination": {"type": "string"}, "confirm": CONFIRM_PROP}, ["source", "destination"]))
