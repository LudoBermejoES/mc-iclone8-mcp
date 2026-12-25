"""Skeleton, HIK effectors, reach, look-at, shaping morphs, clothes and hair of avatars."""
import math

import RLPy
from tools.avatar import _avatar, _add, _t, _S, _N, _I, _B, enum_value, need_confirm, need_skeleton
from tools.common import frame_time, leave_frame, ms_time, require_success, rl_string, time_ms
from tools.objects import find_by_name

EFFECTORS = ["Hip", "LeftFoot", "RightFoot", "LeftHand", "RightHand", "LeftKnee", "RightKnee", "LeftElbow", "RightElbow",
             "ChestOrigin", "Neck", "LeftToe", "RightToe", "LeftShoulder", "RightShoulder", "Head", "LeftHip", "RightHip"]
_EFF = {"type": "string", "enum": EFFECTORS}


def _vec(v):
    return {"x": v.x, "y": v.y, "z": v.z}


def _bone(skeleton, name):
    for bone in skeleton.GetSkinBones():
        if bone.GetName() == name:
            return bone
    raise ValueError("Bone not found: %s" % name)


def _clip(skeleton, index):
    if index < 0 or index >= skeleton.GetClipCount():
        raise ValueError("clip_index is outside the available clips")
    return skeleton.GetClip(index)


def _eff(name):
    return enum_value("EHikEffector", name)


# ---- skeleton ----

def get_skeleton_info(args):
    """Root bone, clip count, selected/animated bones, facial bones, optional T-pose position of one bone."""
    avatar = _avatar(args.get("avatar_name"))
    skeleton = need_skeleton(avatar)
    info = {
        "avatar": avatar.GetName(),
        "root_bone": skeleton.GetRootBone().GetName(),
        "clip_count": skeleton.GetClipCount(),
        "selected_bones": [b.GetName() for b in skeleton.GetSelectedBones()],
        "animated_bones": [b.GetName() for b in skeleton.GetAllAnimationBone()],
        "facial_bones": {},
    }
    for name in ("LeftEye", "RightEye", "UpperTeeth", "LowerTeeth"):
        bone = skeleton.GetFacialBone(enum_value("EAvatarFacialBone", name))
        info["facial_bones"][name] = bone.GetName() if bone is not None else None
    if args.get("bone"):
        bone = _bone(skeleton, args["bone"])
        info["bone"] = {"name": args["bone"], "tpose_position": _vec(skeleton.GetBoneTPosePosition(bone)), "animated": skeleton.IsBoneAnimated(bone)}
    if args.get("unique_names"):
        info["unique_bone_names"] = {str(k): str(v) for k, v in skeleton.GetBoneQniqueNames().items()}
    return info


def set_bone_tpose_position(args):
    """Move a bone in the T-pose, or auto-position it. Changes the avatar's T-pose."""
    avatar = _avatar(args.get("avatar_name"))
    skeleton = need_skeleton(avatar)
    bone = _bone(skeleton, args["bone"])
    if args.get("auto"):
        require_success(skeleton.AutoPosition(bone), "iClone could not auto-position the bone")
    else:
        require_success(skeleton.SetBoneTPosePosition(bone, RLPy.RVector3(float(args["x"]), float(args["y"]), float(args["z"]))), "iClone could not set the T-pose position")
    return {"status": "ok", "avatar": avatar.GetName(), "bone": args["bone"]}


def edit_body_clips(args):
    """Add, break, merge, mirror, flatten, sample or delete body clips. Destructive actions need confirm."""
    avatar = _avatar(args.get("avatar_name"))
    skeleton = need_skeleton(avatar)
    action = args["action"]
    if action in ("merge", "flatten", "sample", "delete"):
        need_confirm(args, "EDIT_BODY_CLIPS")
    if action == "add":
        # AddClip returns the new clip (RIClip), not an RStatus
        if skeleton.AddClip(frame_time(args.get("frame"))) is None:
            raise RuntimeError("iClone could not add the clip (is there a clip at that frame already?)")
        result = RLPy.RStatus.Success
    elif action == "break":
        result = skeleton.BreakClip(frame_time(args.get("frame")))
    elif action == "merge":
        first = args["clip_index"]
        result = skeleton.MergeClips(_clip(skeleton, first), _clip(skeleton, first + 1))
    else:
        clip = _clip(skeleton, args["clip_index"])
        if action == "mirror":
            result = skeleton.MirrorClip(clip)
        elif action == "flatten":
            result = skeleton.FlattenMotionClip(clip)
        elif action == "sample":
            result = skeleton.SampleMotionClip(clip, bool(args.get("optimize", True)))
        elif action == "delete":
            result = skeleton.DeleteClip(clip)
        else:
            raise ValueError("Unknown action: %s" % action)
    require_success(result, "iClone could not %s the clip" % action)
    return {"status": "ok", "avatar": avatar.GetName(), "action": action, "clip_count": skeleton.GetClipCount()}


def bake_fk_to_ik(args):
    """Bake the FK result to IK at a frame (or all clips). Rewrites keys."""
    need_confirm(args, "BAKE_FK_TO_IK")
    avatar = _avatar(args.get("avatar_name"))
    skeleton = need_skeleton(avatar)
    require_success(skeleton.BakeFkToIk(frame_time(args.get("frame")), bool(args.get("all_clips", False))), "iClone could not bake FK to IK")
    return {"status": "ok", "avatar": avatar.GetName()}


# ---- HIK effectors and reach ----

def _reach_offset_keys(avatar, eff):
    """Offset keys (cm) of set_reach_offset_key. Control names "Position/PositionX".. found by probing, not documented."""
    reach = need_skeleton(avatar).GetReach(eff)
    controls = [reach.GetReachOffsetControl("Position/Position" + a) for a in "XYZ"] if reach is not None else [None]
    if any(c is None for c in controls):
        return []
    out = []
    for i in range(controls[0].GetKeyCount()):
        t = RLPy.RTime()
        controls[0].GetKeyTimeAt(i, t)
        out.append(dict({"time_ms": time_ms(t)}, **{a: c.GetValue(t, 0.0)[1] for a, c in zip("xyz", controls)}))
    return out


def reach_stats(samples):
    """Distance and slip (cm) from (frame, bone xyz, target xyz, target rotation xyzw). Slip = how far the bone leaves,
    in the target's own axes, the place it had on the first frame: 0 when both move and turn as one."""
    rows, first = [], None
    for frame, bone, target, (qx, qy, qz, qw) in samples:
        v = [b - t for b, t in zip(bone, target)]
        # v rotated by the inverse of the target's rotation: v + 2*q x (q x v + w v), with q negated
        q = (-qx, -qy, -qz)
        cross = lambda a, b: (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
        inner = [c + qw * x for c, x in zip(cross(q, v), v)]
        local = [x + 2 * c for x, c in zip(v, cross(q, inner))]
        first = first or local
        rows.append({"frame": frame, "distance_cm": round(math.hypot(*v), 2), "slip_cm": round(math.dist(local, first), 2)})
    distances = [r["distance_cm"] for r in rows]
    return {"min_cm": min(distances), "max_cm": max(distances), "mean_cm": round(sum(distances) / len(rows), 2),
            "max_slip_cm": max(r["slip_cm"] for r in rows),
            "worst_frame": max(rows, key=lambda r: r["slip_cm"])["frame"], "frames": rows}


def measure_reach(args):
    """Distance from an effector's bone to an object's pivot over a frame range; restores the timeline."""
    avatar = _avatar(args.get("avatar_name"))
    hik = avatar.GetHikEffectorComponent()
    bone = hik.GetBone(_eff(args["effector"])) if hik is not None else None
    if bone is None:
        raise RuntimeError("%s has no HIK bone for %s" % (avatar.GetName(), args["effector"]))
    target = find_by_name(args["target"])
    first, last, step = int(args["start_frame"]), int(args["end_frame"]), int(args.get("step", 1))
    if last < first or step < 1:
        raise ValueError("Give start_frame <= end_frame and step >= 1")
    samples, saved = [], RLPy.RGlobal.GetTime()
    try:
        leave_frame(first)
        for frame in range(first, last + 1, step):
            RLPy.RGlobal.SetTime(frame_time(frame))
            b, goal = bone.WorldTransform().T(), target.WorldTransform()
            t, q = goal.T(), goal.R()
            samples.append((frame, (b.x, b.y, b.z), (t.x, t.y, t.z), (q.x, q.y, q.z, q.w)))
    finally:
        RLPy.RGlobal.SetTime(saved)
    return dict({"avatar": avatar.GetName(), "bone": bone.GetName(), "target": args["target"]}, **reach_stats(samples))


def get_hik_state(args):
    """Active/locked state of each HIK effector (translate and rotate), and its reach keys."""
    avatar = _avatar(args.get("avatar_name"))
    hik = avatar.GetHikEffectorComponent()
    if hik is None:
        raise RuntimeError("Avatar has no HIK effector component")
    names = [args["effector"]] if args.get("effector") else EFFECTORS
    out = {}
    for name in names:
        eff = _eff(name)
        entry = {}
        for kind in ("Translate", "Rotate"):
            t = enum_value("EHikEffectorType", kind)
            entry[kind.lower()] = {"active": hik.GetActive(eff, t), "locked": hik.GetLock(eff, t)}
        if args.get("reach_keys"):
            # Read each key in place while the vector is alive (live check 2026-12-12). Copying a key (RReachKey(k))
            # and reading through a reference that outlived the vector both crashed iClone; the target is not read.
            keys = hik.GetReachKeys(eff)
            entry["reach_keys"] = [{
                "time_ms": time_ms(keys[i].GetTime()), "key_type": next((n for n in ("Target", "Lock", "Release") if getattr(RLPy, "ReachKeyType_" + n) == keys[i].GetKeyType()), rl_string(keys[i].GetKeyType())), "force_reach": keys[i].GetForceReach(),
                "rotation_active": keys[i].GetRotationActive(), "transition_ms": time_ms(keys[i].GetTransitionRange()),
            } for i in range(len(keys))]
            entry["reach_offset_keys"] = _reach_offset_keys(avatar, eff)
        out[name] = entry
    return {"avatar": avatar.GetName(), "effectors": out}


def set_hik_effector(args):
    """Activate/lock an effector, move it, or change the HIK body weight."""
    avatar = _avatar(args.get("avatar_name"))
    hik = avatar.GetHikEffectorComponent()
    if hik is None:
        raise RuntimeError("Avatar has no HIK effector component")
    done = []
    if args.get("body_weight") is not None:
        require_success(hik.SetBodyWeight(float(args["body_weight"])), "iClone could not set the body weight")
        done.append("body_weight")
    if args.get("effector"):
        eff = _eff(args["effector"])
        for kind in ("Translate", "Rotate"):
            t = enum_value("EHikEffectorType", kind)
            if args.get(kind.lower() + "_active") is not None:
                require_success(hik.SetActive(eff, t, bool(args[kind.lower() + "_active"])), "iClone could not set the effector active state")
                done.append(kind.lower() + "_active")
            if args.get(kind.lower() + "_locked") is not None:
                require_success(hik.SetLock(eff, t, bool(args[kind.lower() + "_locked"])), "iClone could not set the effector lock")
                done.append(kind.lower() + "_locked")
        if args.get("position"):
            p = args["position"]
            require_success(hik.SetPosition(eff, RLPy.RVector3(float(p["x"]), float(p["y"]), float(p["z"]))), "iClone could not set the effector position")
            done.append("position")
    if not done:
        raise ValueError("Nothing to change: give body_weight, or effector with a state/position")
    return {"status": "ok", "avatar": avatar.GetName(), "applied": done}


def add_reach_key(args):
    """Add a reach key (Target, Lock or Release) on a hand/foot effector; target object optional."""
    avatar = _avatar(args.get("avatar_name"))
    hik = avatar.GetHikEffectorComponent()
    if hik is None:
        raise RuntimeError("Avatar has no HIK effector component")
    target = find_by_name(args["target"]) if args.get("target") else None
    key = RLPy.RReachKey(frame_time(args.get("frame")), bool(args.get("force_reach", False)), bool(args.get("rotation_active", True)),
                         ms_time(args.get("transition_ms", 0)), target, enum_value("ReachKeyType", args.get("key_type", "Target")))
    require_success(hik.AddReachKey(_eff(args["effector"]), key), "iClone could not add the reach key")
    return {"status": "ok", "avatar": avatar.GetName(), "effector": args["effector"]}


def remove_reach_key(args):
    """Remove the reach key of an effector at the given time (ms)."""
    need_confirm(args, "REMOVE_REACH_KEY")
    avatar = _avatar(args.get("avatar_name"))
    hik = avatar.GetHikEffectorComponent()
    if hik is None:
        raise RuntimeError("Avatar has no HIK effector component")
    eff = _eff(args["effector"])
    keys = hik.GetReachKeys(eff)  # keep the vector alive while its keys are used (see get_hik_state)
    for i in range(len(keys)):
        if time_ms(keys[i].GetTime()) == int(args["time_ms"]):
            require_success(hik.RemoveReachKey(eff, keys[i]), "iClone could not remove the reach key")
            return {"status": "ok", "avatar": avatar.GetName(), "effector": args["effector"], "time_ms": int(args["time_ms"])}
    raise ValueError("No reach key at time_ms %s" % args["time_ms"])


def set_reach_offset_key(args):
    """Key a translation offset (and optional uniform scale 1) for a reach effector at a frame."""
    avatar = _avatar(args.get("avatar_name"))
    hik = avatar.GetHikEffectorComponent()
    if hik is None:
        raise RuntimeError("Avatar has no HIK effector component")
    offset = RLPy.RMatrix4()
    offset.MakeIdentity()
    offset.SetTranslate(RLPy.RVector3(float(args["x"]), float(args["y"]), float(args["z"])))
    require_success(hik.SetReachOffsetKey(_eff(args["effector"]), frame_time(args.get("frame")), offset), "iClone could not set the reach offset key")
    return {"status": "ok", "avatar": avatar.GetName(), "effector": args["effector"]}


# ---- look at ----

def get_look_at_keys(args):
    avatar = _avatar(args.get("avatar_name"))
    skeleton = need_skeleton(avatar)
    look = skeleton.GetLookAtComponent()
    if look is None:
        raise RuntimeError("Avatar has no look-at component")
    keys = []
    for i in range(look.GetKeyCount()):
        t = RLPy.RTime()
        result = look.GetKeyTimeAt(i, t)
        if isinstance(result, tuple):  # SWIG may return (status, time)
            t = result[1]
        target = look.GetKeyTargetAt(i)
        keys.append({"index": i, "time_ms": time_ms(t), "target": target.GetName() if target is not None else None})
    return {"avatar": avatar.GetName(), "key_count": len(keys), "keys": keys}


def add_look_at_key(args):
    """Make the avatar look at an object from a frame, with head/body weights and a transition."""
    avatar = _avatar(args.get("avatar_name"))
    look = need_skeleton(avatar).GetLookAtComponent()
    if look is None:
        raise RuntimeError("Avatar has no look-at component")
    target = find_by_name(args["target"])
    time = frame_time(args.get("frame"))
    if args.get("head_weight") is None and args.get("body_weight") is None and args.get("transition_ms") is None:
        result = look.AddLookAtKey(time, target)
    else:
        result = look.AddLookAtKey(time, ms_time(args.get("transition_ms", 0)), target,
                                   float(args.get("head_weight", 1.0)), float(args.get("body_weight", 0.0)), True, True)
    require_success(result, "iClone could not add the look-at key")
    return {"status": "ok", "avatar": avatar.GetName(), "target": args["target"]}


def remove_look_at_key(args):
    """Remove look-at keys on a target between two times (ms)."""
    need_confirm(args, "REMOVE_LOOK_AT_KEY")
    avatar = _avatar(args.get("avatar_name"))
    look = need_skeleton(avatar).GetLookAtComponent()
    if look is None:
        raise RuntimeError("Avatar has no look-at component")
    target = find_by_name(args["target"])
    require_success(look.RemoveLookAtKey(target, ms_time(args["start_ms"]), ms_time(args["end_ms"]), True, True), "iClone could not remove the look-at keys")
    return {"status": "ok", "avatar": avatar.GetName(), "target": args["target"]}


# ---- shaping morphs ----

def _shaping(avatar):
    comp = avatar.GetAvatarShapingComponent()
    if comp is None:
        raise RuntimeError("Avatar has no shaping component")
    return comp


def get_shaping_morphs(args):
    """Shaping morph categories; with category, its morph ids, display names, min/max and current weights."""
    avatar = _avatar(args.get("avatar_name"))
    comp = _shaping(avatar)
    if not args.get("category"):
        return {"avatar": avatar.GetName(), "categories": list(comp.GetShapingMorphCatergoryNames())}
    ids = list(comp.GetShapingMorphIDs(args["category"]))
    names = list(comp.GetShapingMorphDisplayNames(args["category"]))
    morphs = []
    for i, mid in enumerate(ids):
        lo, hi = comp.GetShapingMorphMinMax(mid)
        morphs.append({"id": mid, "display_name": names[i] if i < len(names) else None, "min": lo, "max": hi, "weight": comp.GetShapingMorphWeight(mid)})
    return {"avatar": avatar.GetName(), "category": args["category"], "morphs": morphs}


def set_shaping_morph(args):
    """Set a shaping morph weight and/or display name, or run FixEyeElement."""
    avatar = _avatar(args.get("avatar_name"))
    comp = _shaping(avatar)
    done = []
    if args.get("weight") is not None:
        require_success(comp.SetShapingMorphWeight(args["id"], float(args["weight"])), "iClone could not set the shaping morph weight")
        done.append("weight")
    if args.get("display_name"):
        require_success(comp.SetShapingMorphDisplayName(args["id"], args["display_name"]), "iClone could not rename the shaping morph")
        done.append("display_name")
    if args.get("fix_eye_element"):
        require_success(comp.FixEyeElement(), "iClone could not fix the eye element")
        done.append("fix_eye_element")
    if not done:
        raise ValueError("Give id with weight/display_name, or fix_eye_element")
    return {"status": "ok", "avatar": avatar.GetName(), "applied": done}


# ---- clothes and hair ----

def _find(items, name):
    for item in items:
        if item.GetName() == name:
            return item
    raise ValueError("Not found on the avatar: %s" % name)


def get_cloth_info(args):
    avatar = _avatar(args.get("avatar_name"))
    cloth = _find(avatar.GetClothes(), args["cloth"])
    info = {"cloth": args["cloth"], "type": rl_string(cloth.GetClotheType()), "conforming_enabled": cloth.IsClothConformingEnable(), "conform_values": {}}
    for key in args.get("conform_keys", []):
        info["conform_values"][key] = cloth.GetClothConformValue(key)
    return info


def set_cloth(args):
    """Change a cloth: conforming on/off, conform values, clothe type, skin weight transfer, collision, accessory conversion."""
    avatar = _avatar(args.get("avatar_name"))
    cloth = _find(avatar.GetClothes(), args["cloth"])
    done = []
    if args.get("conforming_enabled") is not None:
        require_success(cloth.SetClothConformingEnable(bool(args["conforming_enabled"])), "iClone could not set cloth conforming")
        done.append("conforming_enabled")
    for key, value in (args.get("conform_values") or {}).items():
        require_success(cloth.SetClothConformValue(key, float(value)), "iClone could not set conform value %s" % key)
        done.append("conform:" + key)
    if args.get("clothe_type"):
        require_success(cloth.SetClotheType(enum_value("EClotheType", args["clothe_type"])), "iClone could not set the clothe type")
        done.append("clothe_type")
    if args.get("transfer_skin_weight_template"):
        require_success(cloth.TransferSkinWeight(args["transfer_skin_weight_template"]), "iClone could not transfer skin weights")
        done.append("transfer_skin_weight")
    if args.get("calculate_collision"):
        require_success(cloth.CalculateCollision(), "iClone could not calculate collisions (needs CC 4.3+)")
        done.append("calculate_collision")
    if args.get("convert_to_accessory") is not None:
        need_confirm(args, "CONVERT_CLOTH")
        require_success(cloth.ConvertToAccessory(bool(args["convert_to_accessory"])), "iClone could not convert the cloth to an accessory")
        done.append("convert_to_accessory")
    if not done:
        raise ValueError("No change given")
    return {"status": "ok", "cloth": args["cloth"], "applied": done}


def convert_hair(args):
    """Change a hair's hair type or face-hair type (give exactly one). Opens a modal dialog when the AutoSkin content is missing."""
    if args.get("confirm") != "MAY_OPEN_DIALOG":
        raise ValueError("convert_hair opens a blocking dialog in iClone when the AutoSkin content file is missing: set confirm to MAY_OPEN_DIALOG")
    avatar = _avatar(args.get("avatar_name"))
    hair = _find(avatar.GetHairs(), args["hair"])
    if bool(args.get("hair_type")) == bool(args.get("face_hair_type")):
        raise ValueError("Give exactly one of hair_type, face_hair_type")
    if args.get("hair_type"):
        require_success(hair.ConvertToHair(enum_value("EHairType", args["hair_type"])), "iClone could not convert the hair")
    else:
        require_success(hair.ConvertToFaceHair(enum_value("EFaceHairType", args["face_hair_type"])), "iClone could not convert to face hair")
    return {"status": "ok", "hair": args["hair"], "type": rl_string(hair.GetHairType())}


def register(registry):
    pos = {"x": _N, "y": _N, "z": _N}
    frame = {"frame": {"type": "integer", "description": "Frame index; current time when omitted"}}
    _add(registry, "get_skeleton_info", get_skeleton_info, "Skeleton overview: root, selected and animated bones, facial bones; optionally one bone's T-pose position or the unique bone names.", _t({"bone": _S, "unique_names": _B}))
    _add(registry, "set_bone_tpose_position", set_bone_tpose_position, "Move a bone in the T-pose (x,y,z) or auto-position it (auto). Alters the avatar's T-pose.", _t(dict(pos, bone=_S, auto=_B), ["bone"]))
    _add(registry, "edit_body_clips", edit_body_clips, "Body clip editing: add/break at a frame; mirror, merge (with the next clip), flatten, sample, delete by clip_index. merge/flatten/sample/delete need confirm EDIT_BODY_CLIPS.", _t(dict(frame, action={"type": "string", "enum": ["add", "break", "merge", "mirror", "flatten", "sample", "delete"]}, clip_index={"type": "integer", "minimum": 0}, optimize=_B, confirm={"type": "string", "description": "Exact value: EDIT_BODY_CLIPS"}), ["action"]))
    _add(registry, "bake_fk_to_ik", bake_fk_to_ik, "Bake the FK result to IK at a frame or for all clips. Needs confirm BAKE_FK_TO_IK.", _t(dict(frame, all_clips=_B, confirm={"type": "string", "description": "Exact value: BAKE_FK_TO_IK"}), ["confirm"]))
    _add(registry, "get_hik_state", get_hik_state, "Active/locked state of HIK effectors (translate and rotate) and optionally (reach_keys) their reach keys and reach offset keys. The target object is not returned: reading it crashes iClone.", _t({"effector": _EFF, "reach_keys": _B}))
    _add(registry, "set_hik_effector", set_hik_effector, "Set HIK body weight, or an effector's translate/rotate active and locked states and world position.", _t(dict(effector=_EFF, translate_active=_B, rotate_active=_B, translate_locked=_B, rotate_locked=_B, position={"type": "object", "properties": pos, "description": "World position {x,y,z}"}, body_weight=_N)))
    _add(registry, "add_reach_key", add_reach_key, "Add a reach key on an effector: key_type Target/Lock/Release, optional target object, transition in ms.", _t(dict(frame, effector=_EFF, key_type={"type": "string", "enum": ["Target", "Lock", "Release"]}, target=_S, force_reach=_B, rotation_active=_B, transition_ms=_I), ["effector"]))
    _add(registry, "measure_reach", measure_reach, "Measure a contact: distance (cm) from the hand/foot bone joint to a named object's pivot on every frame of a range, and slip_cm, how much the bone moves on the object (0 = held still, even if both move). Pivot, not surface: a constant distance is normal. Changes nothing.", _t({"effector": _EFF, "target": _S, "start_frame": _I, "end_frame": _I, "step": _I}, ["effector", "target", "start_frame", "end_frame"]))
    _add(registry, "remove_reach_key", remove_reach_key, "Remove the reach key at time_ms on an effector. Needs confirm REMOVE_REACH_KEY.", _t({"effector": _EFF, "time_ms": _I, "confirm": {"type": "string", "description": "Exact value: REMOVE_REACH_KEY"}}, ["effector", "time_ms", "confirm"]))
    _add(registry, "set_reach_offset_key", set_reach_offset_key, "Key a translation offset (x,y,z) for a reach effector at a frame.", _t(dict(frame, effector=_EFF, **pos), ["effector", "x", "y", "z"]))
    _add(registry, "get_look_at_keys", get_look_at_keys, "List the avatar's look-at keys (time in ms and target).", _t())
    _add(registry, "add_look_at_key", add_look_at_key, "Add a look-at key toward a named object; optional transition_ms, head_weight, body_weight.", _t(dict(frame, target=_S, transition_ms=_I, head_weight=_N, body_weight=_N), ["target"]))
    _add(registry, "remove_look_at_key", remove_look_at_key, "Remove look-at keys toward a target between start_ms and end_ms. Needs confirm REMOVE_LOOK_AT_KEY.", _t({"target": _S, "start_ms": _I, "end_ms": _I, "confirm": {"type": "string", "description": "Exact value: REMOVE_LOOK_AT_KEY"}}, ["target", "start_ms", "end_ms", "confirm"]))
    _add(registry, "get_shaping_morphs", get_shaping_morphs, "List shaping morph categories, or one category's morph ids, names, ranges and weights.", _t({"category": _S}))
    _add(registry, "set_shaping_morph", set_shaping_morph, "Set a shaping morph's weight and/or display name by id, or run fix_eye_element.", _t({"id": _S, "weight": _N, "display_name": _S, "fix_eye_element": _B}))
    _add(registry, "get_cloth_info", get_cloth_info, "Cloth type, conforming state, and conform property values for the given conform_keys.", _t({"cloth": _S, "conform_keys": {"type": "array", "items": _S}}, ["cloth"]))
    _add(registry, "set_cloth", set_cloth, "Change a cloth: conforming, conform values, clothe type, skin weight transfer (template type), collision, or conversion to accessory (needs confirm CONVERT_CLOTH).", _t({"cloth": _S, "conforming_enabled": _B, "conform_values": {"type": "object", "additionalProperties": _N}, "clothe_type": {"type": "string", "enum": ["Unknown", "Upper", "Lower", "Shoes", "Gloves", "Accessory", "Coat", "UpperUnderwear", "LowerUnderwear"]}, "transfer_skin_weight_template": _S, "calculate_collision": _B, "convert_to_accessory": {"type": "boolean", "description": "Value is bCurrentShape"}, "confirm": {"type": "string", "description": "Exact value: CONVERT_CLOTH"}}, ["cloth"]))
    _add(registry, "convert_hair", convert_hair, "Change a hair's type (Top, Base, Rear, Bangs, Accessory) or face-hair type (Eyebrows, Beard_Mustache, ...). Can open a modal 'File does not exist' dialog in iClone (missing AutoSkin .rlHair content) that blocks the plugin until the user closes it; needs confirm MAY_OPEN_DIALOG.", _t({"confirm": {"type": "string", "enum": ["MAY_OPEN_DIALOG"]}, "hair": _S, "hair_type": {"type": "string", "enum": ["UNKNOWN", "Hair_Top", "Hair_Base", "Hair_Rear", "Hair_Bangs", "Hair_Accessory"]}, "face_hair_type": {"type": "string", "enum": ["NOT_FACEHAIR", "Eyebrows", "Beard_Mustache", "Beard_Goatee", "Beard_Sideburns", "Beard_SoulPatch", "Beard_FullBeard", "Beard_Accessory"]}}, ["hair", "confirm"]))
