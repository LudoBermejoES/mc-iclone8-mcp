import os

import RLPy

from tools.objects import find_by_name
from tools.scene_util import ok


def _target(args):
    if args.get("name"):
        obj = find_by_name(args["name"])
    else:
        selected = RLPy.RScene.GetSelectedObjects()
        if not selected:
            raise ValueError("name is required when no object is selected")
        obj = selected[0]
    if obj.GetType() not in (RLPy.EObjectType_Prop, RLPy.EObjectType_Avatar):
        raise ValueError("Morphs are only supported on props and avatars")
    component = obj.GetMorphComponent()
    if component is None:
        raise RuntimeError("Object has no morph component")
    return obj, component


def list_morphs(args):
    obj, component = _target(args)
    morphs = []
    for mesh in obj.GetMeshNames():
        for name in component.GetMorphNames(mesh):
            morphs.append({"mesh": mesh, "name": name})
    return {"object": obj.GetName(), "morph_count": len(morphs), "morphs": morphs}


def get_morph_weight(args):
    obj, component = _target(args)
    value = component.GetWeight(args["mesh"], args["morph"], RLPy.RGlobal.GetTime(), 0.0)
    if not isinstance(value, (list, tuple)):
        raise RuntimeError("RIMorphComponent.GetWeight returned only a status in this build: the weight cannot be read from Python")
    ok(value, "iClone could not read the morph weight")
    weight = value[1]
    return {"object": obj.GetName(), "mesh": args["mesh"], "morph": args["morph"], "weight": weight}


def set_morph_weight(args):
    obj, component = _target(args)
    weight = float(args["weight"])
    result = component.AddKey(args["mesh"], args["morph"], RLPy.RGlobal.GetTime(), weight, False, False)
    if result != RLPy.RStatus.Success:
        raise RuntimeError("iClone could not add morph key")
    return {"status": "ok", "object": obj.GetName(), "mesh": args["mesh"], "morph": args["morph"], "weight": weight}


def remove_morph_keys(args):
    if args.get("confirm") != "DELETE_MORPH_KEYS":
        raise ValueError("confirm must be DELETE_MORPH_KEYS")
    obj, component = _target(args)
    result = component.RemoveAllKeys(args["mesh"], args["morph"])
    if result != RLPy.RStatus.Success:
        raise RuntimeError("iClone could not remove the morph keys")
    return {"status": "ok", "object": obj.GetName(), "mesh": args["mesh"], "morph": args["morph"]}


def create_morph_slider(args):
    """Create a morph slider on an avatar from a target morph file (RMorphSliderSetting + RIAvatarShapingComponent)."""
    avatar = RLPy.RScene.FindObject(RLPy.EObjectType_Avatar, args["name"]) if args.get("name") else None
    if avatar is None:
        raise ValueError("Avatar not found: %s" % args.get("name"))
    shaping = avatar.GetAvatarShapingComponent()
    if shaping is None:
        raise RuntimeError("Avatar has no shaping component")
    setting = RLPy.RMorphSliderSetting()
    setting.SetMorphName(args["morph_name"])
    categories = {"body": "ESetCategory_Body", "head": "ESetCategory_Head", "eyes": "ESetCategory_Eyes", "teeth": "ESetCategory_Teeth", "eyelash": "ESetCategory_Eyelash", "upper_eyelash": "ESetCategory_UpperEyelash", "lower_eyelash": "ESetCategory_LowerEyelash", "nail": "ESetCategory_Nail"}
    if args.get("category"):
        setting.SetCategory(getattr(RLPy, categories[args["category"]]))
    if args.get("slider_path"):
        setting.SetSliderPath(args["slider_path"])
    if "min_value" in args or "max_value" in args:
        setting.SetMorphValueRange(float(args.get("min_value", 0.0)), float(args.get("max_value", 1.0)))
    bases = {"default": "EChooseBase_Default", "current": "EChooseBase_Current", "file": "EChooseBase_File"}
    if args.get("source_base"):
        setting.SetSourceBaseType(getattr(RLPy, bases[args["source_base"]]))
    axes = {"none": "EAxisSetting__None", "y_up": "EAxisSetting_YUp", "z_up": "EAxisSetting_ZUp"}
    if args.get("axis"):
        setting.SetAxisSettingForObj(getattr(RLPy, axes[args["axis"]]))
    for field, method in (("source_file", "SetSourceFilePath"), ("target_file", "SetTargetFilePath"), ("target_checksum_file", "SetTargetMorphChecksumFilePath"), ("thumbnail_file", "SetThumbNailFilePath")):
        if args.get(field):
            if not os.path.isfile(args[field]):
                raise FileNotFoundError("File not found: %s" % args[field])
            getattr(setting, method)(args[field])
    if "adjust_bones" in args:
        setting.SetAdjustBonesToFitMorph(bool(args["adjust_bones"]))
    if "auto_apply" in args:
        setting.SetAutoApplyToCurrentCharacter(bool(args["auto_apply"]))
    result = shaping.CreateSlider(setting, "")
    status = result[0] if isinstance(result, tuple) else result
    if status != RLPy.RStatus.Success:
        raise RuntimeError("iClone could not create the morph slider")
    return {"status": "ok", "morph_name": args["morph_name"], "output_path": result[1] if isinstance(result, tuple) and len(result) > 1 else None}


def register(registry):
    target = {"name": {"type": "string", "description": "Prop or avatar name (default: first selected object)."}}
    registry["list_morphs"] = {"handler": list_morphs, "main_thread": True, "description": "List the available morphs, grouped by mesh.", "inputSchema": {"type": "object", "properties": target}}
    weight = dict(target)
    weight.update({"mesh": {"type": "string"}, "morph": {"type": "string"}})
    registry["get_morph_weight"] = {"handler": get_morph_weight, "main_thread": True, "description": "Read the morph weight at the current time.", "inputSchema": {"type": "object", "properties": weight, "required": ["mesh", "morph"]}}
    set_weight = dict(weight)
    set_weight["weight"] = {"type": "number"}
    registry["set_morph_weight"] = {"handler": set_morph_weight, "main_thread": True, "description": "Add a morph weight key at the current time.", "inputSchema": {"type": "object", "properties": set_weight, "required": ["mesh", "morph", "weight"]}}
    registry["remove_morph_keys"] = {"handler": remove_morph_keys, "main_thread": True, "description": "Remove every key of one morph. Destructive.", "inputSchema": {"type": "object", "properties": dict(weight, confirm={"type": "string", "enum": ["DELETE_MORPH_KEYS"]}), "required": ["mesh", "morph", "confirm"]}}
    registry["create_morph_slider"] = {"handler": create_morph_slider, "main_thread": True, "description": "Create a morph slider on an avatar from source/target morph files (RMorphSliderSetting).", "inputSchema": {"type": "object", "properties": {
        "name": {"type": "string", "description": "Avatar name."}, "morph_name": {"type": "string"},
        "category": {"type": "string", "enum": ["body", "head", "eyes", "teeth", "eyelash", "upper_eyelash", "lower_eyelash", "nail"]},
        "slider_path": {"type": "string", "description": "Slider path in the shaping tree."},
        "min_value": {"type": "number"}, "max_value": {"type": "number"},
        "source_base": {"type": "string", "enum": ["default", "current", "file"]},
        "axis": {"type": "string", "enum": ["none", "y_up", "z_up"]},
        "source_file": {"type": "string"}, "target_file": {"type": "string"}, "target_checksum_file": {"type": "string"}, "thumbnail_file": {"type": "string"},
        "adjust_bones": {"type": "boolean"}, "auto_apply": {"type": "boolean"}}, "required": ["name", "morph_name"]}}
