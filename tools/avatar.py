import os

import RLPy
from tools.common import require_success, rl_string, time_ms


def _avatar(name=None):
    if name:
        avatar = RLPy.RScene.FindObject(RLPy.EObjectType_Avatar, name)
        if avatar is None:
            raise ValueError("Avatar not found: %s" % name)
        return avatar
    avatars = RLPy.RScene.FindObjects(RLPy.EObjectType_Avatar)
    if not avatars:
        raise ValueError("No avatar in scene")
    return avatars[0]


def enum_value(prefix, name):
    """Resolve RLPy.<prefix>_<name>; the error lists the valid names."""
    value = getattr(RLPy, "%s_%s" % (prefix, name), None)
    if value is None:
        valid = sorted(n[len(prefix) + 1:] for n in dir(RLPy) if n.startswith(prefix + "_") and not n.endswith("_"))
        raise ValueError("Unknown %s '%s'. Valid: %s" % (prefix, name, ", ".join(valid)))
    return value


def need_skeleton(avatar):
    skeleton = avatar.GetSkeletonComponent()
    if skeleton is None:
        raise RuntimeError("Avatar has no skeleton component")
    return skeleton


def need_confirm(args, word):
    if args.get("confirm") != word:
        raise ValueError("Set confirm to %s to run this operation" % word)


def need_file(path):
    if not path or not os.path.isfile(path):
        raise ValueError("File not found: %s" % path)
    return path


def get_skin_bones(args):
    avatar = _avatar(args.get("avatar_name"))
    skeleton = avatar.GetSkeletonComponent()
    if skeleton is None:
        raise RuntimeError("Avatar has no skeleton component")
    bones = skeleton.GetSkinBones()
    return {
        "avatar": avatar.GetName(),
        "bone_count": len(bones),
        "bones": [{"name": bone.GetName()} for bone in bones],
    }


def get_avatar_info(args):
    """Give an agent a compact, non-destructive view of an avatar's capabilities."""
    avatar = _avatar(args.get("avatar_name"))
    skeleton = avatar.GetSkeletonComponent()
    clips = skeleton.GetClipCount() if skeleton is not None else 0
    bones = len(skeleton.GetSkinBones()) if skeleton is not None else 0
    return {
        "avatar": avatar.GetName(),
        "id": avatar.GetID(),
        "has_skeleton": skeleton is not None,
        "skin_bone_count": bones,
        "clip_count": clips,
        "mesh_count": len(avatar.GetMeshNames()),
        "avatar_type": rl_string(avatar.GetAvatarType()),
        "generation": rl_string(avatar.GetGeneration()),
        "subdivision_level": avatar.GetSubdivMeshLevel(),
        "max_subdivision_level": avatar.GetMaxSubdivMeshLevel(),
        "render_subdivision_level": avatar.GetRenderSubdivMeshLevel(),
        "morpher_constraints_enabled": avatar.GetMorpherConstraintsEnabled(),
    }


def get_avatar_capabilities(args):
    """Report which optional iClone 8 avatar components are available on an asset."""
    avatar = _avatar(args.get("avatar_name"))
    components = {
        "skeleton": "GetSkeletonComponent",
        "face": "GetFaceComponent",
        "viseme": "GetVisemeComponent",
        "morph": "GetMorphComponent",
        "material": "GetMaterialComponent",
        "hik_effector": "GetHikEffectorComponent",
        "physics": "GetPhysicsComponent",
        "shaping": "GetAvatarShapingComponent",
        "facial_profile": "GetFacialProfileComponent",
    }
    available = {}
    for name, method_name in components.items():
        method = getattr(avatar, method_name, None)
        available[name] = bool(method and method() is not None)
    return {"avatar": avatar.GetName(), "components": available}


def get_animation_clips(args):
    avatar = _avatar(args.get("avatar_name"))
    skeleton = avatar.GetSkeletonComponent()
    if skeleton is None:
        raise RuntimeError("Avatar has no skeleton component")
    clips = []
    for index in range(skeleton.GetClipCount()):
        clip = skeleton.GetClip(index)
        clips.append({
            "index": index,
            "type": rl_string(clip.GetType()),
            "speed": clip.GetSpeed(),
            "loop_count": clip.GetLoopCount(),
        })
    return {"avatar": avatar.GetName(), "clip_count": len(clips), "clips": clips}


def set_clip_speed(args):
    avatar = _avatar(args.get("avatar_name"))
    skeleton = avatar.GetSkeletonComponent()
    if skeleton is None:
        raise RuntimeError("Avatar has no skeleton component")
    index = args["clip_index"]
    if index < 0 or index >= skeleton.GetClipCount():
        raise ValueError("clip_index is outside the available clips")
    speed = float(args["speed"])
    if speed <= 0:
        raise ValueError("speed must be greater than zero")
    result = skeleton.GetClip(index).SetSpeed(speed)
    if result != RLPy.RStatus.Success:
        raise RuntimeError("iClone could not set clip speed")
    return {"status": "ok", "avatar": avatar.GetName(), "clip_index": index, "speed": speed}


def set_clip_loop_count(args):
    """RIClip has no loop setter: change the clip length to loop_count cycles of one cycle."""
    avatar = _avatar(args.get("avatar_name"))
    skeleton = need_skeleton(avatar)
    index = args["clip_index"]
    if index < 0 or index >= skeleton.GetClipCount():
        raise ValueError("clip_index is outside the available clips")
    loop_count = float(args["loop_count"])
    if loop_count <= 0:
        raise ValueError("loop_count must be greater than zero")
    clip = skeleton.GetClip(index)
    current = clip.GetLoopCount()
    if not current or current <= 0:
        raise RuntimeError("Clip reports no loop count; cannot derive one cycle length")
    cycle = clip.GetLength().ToInt() / float(current)
    require_success(clip.SetLength(RLPy.RTime.FromValue(int(round(cycle * loop_count)))), "iClone could not set clip length")
    # GetLoopCount is not a cycle count (it stays 1.0 after the change), so report what was set; the factor is relative to the length before the call
    return {"status": "ok", "avatar": avatar.GetName(), "clip_index": index, "loop_count": loop_count,
            "length_ms": time_ms(clip.GetLength()), "note": "loop_count multiplies the clip length it had before this call; calling again multiplies again"}


def _named(items):
    out = []
    for item in items:
        entry = {"name": item.GetName()}
        for key, method in (("type", "GetClotheType"), ("type", "GetHairType"), ("type", "GetAvatarPartType")):
            getter = getattr(item, method, None)
            if getter:
                entry[key] = rl_string(getter())
                break
        out.append(entry)
    return out


def get_avatar_parts(args):
    """Avatar parts, clothes, hairs and accessories attached to an avatar."""
    avatar = _avatar(args.get("avatar_name"))
    return {
        "avatar": avatar.GetName(),
        "parts": _named(avatar.GetAvatarParts()),
        "clothes": _named(avatar.GetClothes()),
        "hairs": _named(avatar.GetHairs()),
        "accessories": [{"name": a.GetName()} for a in avatar.GetAccessories(True)],
    }


def get_floor_contact(args):
    avatar = _avatar(args.get("avatar_name"))
    names = ("HandBottom", "HandBack", "HandMiddle", "HandFront", "HandIn", "HandOut",
             "FootBottom", "FootBack", "FootMiddle", "FootFront", "FootIn", "FootOut")
    return {"avatar": avatar.GetName(), "floor_contact": {n: avatar.GetFloorContactValue(enum_value("EFloorContactType", n)) for n in names}}


def set_floor_contact(args):
    """Set one floor-contact value, and/or auto-adjust the foot height."""
    avatar = _avatar(args.get("avatar_name"))
    done, warnings = [], []
    if args.get("contact") is not None:
        kind = enum_value("EFloorContactType", args["contact"])
        require_success(avatar.SetFloorContactValue(kind, float(args["value"])), "iClone could not set the floor contact value")
        after = avatar.GetFloorContactValue(kind)
        if abs(after - float(args["value"])) > 1e-3:
            # Live check 2026-12-12: Success and no change for foot and hand contacts, selected or not, after a time change.
            raise RuntimeError("Setting floor contact values is not supported: iClone 8.77's SetFloorContactValue returns Success "
                               "and changes nothing (%s still reads %s, asked %s). auto_adjust_foot_height is separate" % (args["contact"], after, args["value"]))
        done.append("contact")
    if args.get("auto_adjust_foot_height"):
        foot = enum_value("EFloorContactType", "FootBottom")
        before = avatar.GetFloorContactValue(foot)
        require_success(avatar.AutoAdjustFootHeight(), "iClone could not auto-adjust the foot height")
        done.append("auto_adjust_foot_height")
        if avatar.GetFloorContactValue(foot) == before:
            warnings.append("FootBottom is unchanged (%s) after auto_adjust_foot_height: nothing visible was adjusted" % before)
    if not done:
        raise ValueError("Give contact + value and/or auto_adjust_foot_height")
    result = {"status": "ok", "avatar": avatar.GetName(), "applied": done}
    if warnings:
        result["warnings"] = warnings
    return result


def set_avatar_options(args):
    """Subdivision levels, morpher constraints, wrinkle refresh."""
    avatar = _avatar(args.get("avatar_name"))
    done = []
    if args.get("subdivision_level") is not None:
        require_success(avatar.SwitchSubdivMeshLevel(int(args["subdivision_level"])), "iClone could not switch the subdivision level")
        done.append("subdivision_level")
    if args.get("render_subdivision_level") is not None:
        require_success(avatar.SetRenderSubdivMeshLevel(int(args["render_subdivision_level"])), "iClone could not set the render subdivision level")
        done.append("render_subdivision_level")
    if args.get("morpher_constraints_enabled") is not None:
        require_success(avatar.SetMorpherConstraintsEnabled(bool(args["morpher_constraints_enabled"])), "iClone could not set morpher constraints")
        done.append("morpher_constraints_enabled")
    if args.get("update_wrinkle"):
        avatar.UpdateWrinkle()
        done.append("update_wrinkle")
    if not done:
        raise ValueError("No option given")
    return {"status": "ok", "avatar": avatar.GetName(), "applied": done}


def convert_avatar(args):
    """Convert the avatar to another character level (ActorBuild, LOD1, LOD2). Cannot be undone."""
    need_confirm(args, "CONVERT_AVATAR")
    avatar = _avatar(args.get("avatar_name"))
    level = enum_value("EConvertCharacterLevel", args["level"])
    pose = enum_value("EReduceBonePose", args.get("reduce_bone_pose", "Default"))
    require_success(avatar.ConvertTo(level, bool(args.get("bake_expression", True)), bool(args.get("bake_texture", True)), pose), "iClone could not convert the avatar")
    return {"status": "ok", "avatar": avatar.GetName(), "level": args["level"]}


def replace_avatar_mesh(args):
    """Replace one mesh of the avatar with an OBJ file. Overwrites the mesh."""
    need_confirm(args, "REPLACE_AVATAR_MESH")
    avatar = _avatar(args.get("avatar_name"))
    path = need_file(args["obj_path"])
    require_success(avatar.ReplaceMesh(args["mesh_name"], path, bool(args.get("split_objects", False)), bool(args.get("auto_rig", False))), "iClone could not replace the mesh")
    return {"status": "ok", "avatar": avatar.GetName(), "mesh": args["mesh_name"]}


def characterize_avatar(args):
    """Run HIK characterization from a profile file. Changes the bone mapping."""
    need_confirm(args, "CHARACTERIZE_AVATAR")
    avatar = _avatar(args.get("avatar_name"))
    path = need_file(args["profile_path"])
    require_success(avatar.DoCharacterization(path, bool(args.get("apply_tpose", True)), bool(args.get("apply_bone_mapping", True)), True), "iClone could not characterize the avatar")
    return {"status": "ok", "avatar": avatar.GetName()}


def save_hik_profile(args):
    avatar = _avatar(args.get("avatar_name"))
    path = args["path"]
    if not os.path.isdir(os.path.dirname(os.path.abspath(path))):
        raise ValueError("Parent folder of path does not exist")
    require_success(avatar.SaveHikProfile(path), "iClone could not save the HIK profile")
    return {"status": "ok", "avatar": avatar.GetName(), "path": path}


def load_accessory_with_skin_weights(args):
    """Load an accessory file and transfer skin weights from a template type onto the avatar."""
    avatar = _avatar(args.get("avatar_name"))
    path = need_file(args["path"])
    if not path.lower().endswith(".obj"):
        raise ValueError("path must be an .obj mesh modelled on the avatar in T-pose (Reallusion's example); .iProp and other content files fail")
    require_success(avatar.LoadAccessoryWithTransferSkinWeight(path, args.get("template_type", "Default")),
                    "iClone could not load the accessory. Live check 2026-12-12: a box OBJ with template 'Default' (Reallusion's "
                    "documented value) failed too; the mesh probably has to fit the avatar's body")
    return {"status": "ok", "avatar": avatar.GetName(), "path": path}


def _t(extra=None, required=None):
    props = {"avatar_name": {"type": "string", "description": "Avatar name; the first avatar when omitted"}}
    props.update(extra or {})
    schema = {"type": "object", "properties": props}
    if required:
        schema["required"] = required
    return schema


_S = {"type": "string"}
_N = {"type": "number"}
_I = {"type": "integer"}
_B = {"type": "boolean"}


def _add(registry, name, handler, description, schema):
    registry[name] = {"handler": handler, "main_thread": True, "description": description, "inputSchema": schema}


def register(registry):
    _add(registry, "get_avatar_info", get_avatar_info, "Return the essentials of an avatar: skeleton, clip count, meshes, type, generation, subdivision and morpher constraints.", _t())
    _add(registry, "get_avatar_capabilities", get_avatar_capabilities, "Report which avatar components exist: skeleton, face, viseme, morph, material, HIK, physics, shaping, facial profile.", _t())
    _add(registry, "get_skin_bones", get_skin_bones, "List the skin bones of an iClone 8 avatar (the iClone 7 motion bones are not used).", _t())
    _add(registry, "get_animation_clips", get_animation_clips, "List the body animation clips of an avatar with their playback settings.", _t())
    _add(registry, "set_clip_speed", set_clip_speed, "Change the speed of an existing body animation clip.", _t({"clip_index": {"type": "integer", "minimum": 0}, "speed": {"type": "number", "exclusiveMinimum": 0}}, ["clip_index", "speed"]))
    _add(registry, "set_clip_loop_count", set_clip_loop_count, "Set how many times a body clip loops, by resizing the clip to loop_count cycles (RIClip has no loop setter).", _t({"clip_index": {"type": "integer", "minimum": 0}, "loop_count": {"type": "number", "exclusiveMinimum": 0}}, ["clip_index", "loop_count"]))
    _add(registry, "get_avatar_parts", get_avatar_parts, "List an avatar's parts (eyes, teeth, ...), clothes, hairs and accessories with their types.", _t())
    _add(registry, "get_floor_contact", get_floor_contact, "Read the avatar's 12 hand and foot floor-contact values.", _t())
    _add(registry, "set_floor_contact", set_floor_contact, "Auto-adjust the foot height (auto_adjust_foot_height). Setting a contact value is refused: iClone 8.77 accepts it and changes nothing.", _t({"contact": _S, "value": _N, "auto_adjust_foot_height": _B}))
    _add(registry, "set_avatar_options", set_avatar_options, "Set subdivision level, render subdivision level, morpher constraints, or refresh wrinkles.", _t({"subdivision_level": _I, "render_subdivision_level": _I, "morpher_constraints_enabled": _B, "update_wrinkle": _B}))
    _add(registry, "convert_avatar", convert_avatar, "Convert an avatar to another character level (ActorBuild, LOD1, LOD2). Cannot be undone; needs confirm CONVERT_AVATAR.", _t({"level": {"type": "string", "enum": ["ActorBuild", "LOD1", "LOD2"]}, "bake_expression": _B, "bake_texture": _B, "reduce_bone_pose": {"type": "string", "enum": ["TPose", "Default", "Current", "Custom"]}, "confirm": {"type": "string", "description": "Exact value: CONVERT_AVATAR"}}, ["level", "confirm"]))
    _add(registry, "replace_avatar_mesh", replace_avatar_mesh, "Replace one avatar mesh with an OBJ file, optionally splitting and auto-rigging. Needs confirm REPLACE_AVATAR_MESH.", _t({"mesh_name": _S, "obj_path": _S, "split_objects": _B, "auto_rig": _B, "confirm": {"type": "string", "description": "Exact value: REPLACE_AVATAR_MESH"}}, ["mesh_name", "obj_path", "confirm"]))
    _add(registry, "characterize_avatar", characterize_avatar, "Run HIK characterization from a profile file on a non-standard avatar. Needs confirm CHARACTERIZE_AVATAR.", _t({"profile_path": _S, "apply_tpose": _B, "apply_bone_mapping": _B, "confirm": {"type": "string", "description": "Exact value: CHARACTERIZE_AVATAR"}}, ["profile_path", "confirm"]))
    _add(registry, "save_hik_profile", save_hik_profile, "Save the avatar's HIK profile to a file.", _t({"path": _S}, ["path"]))
    _add(registry, "load_accessory_with_skin_weights", load_accessory_with_skin_weights, "Load an OBJ accessory (modelled on the avatar in T-pose) and transfer skin weights; template_type defaults to 'Default', the only documented value. Unverified: no fitting OBJ was at hand.", _t({"path": _S, "template_type": _S}, ["path"]))
