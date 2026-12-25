"""correct_foot_contacts: Motion Correction rebuilt from reach keys (RLPy has no Motion Correction call).

Per foot plant: a DummyController prop at the planted foot, a Target reach key toward it and a Release key at
lift-off. Plants come from the foot bone's world position sampled per frame inside iClone. Lock keys are never used
(they throw the foot, live trial 2026-12-13). Toes cannot be pinned: AddReachKey refuses LeftToe/RightToe (8.77). Study: Dioramas docs/research/iclone8-animation.md.
"""
import math
import os

import RLPy
from tools.avatar import _avatar, _add, _t, _I, _N
from tools.common import frame_time, leave_frame, ms_time, require_success, time_ms

FEET = {"left": "LeftFoot", "right": "RightFoot"}
CONFIRM = "CORRECT_FOOT_CONTACTS"
REPLACE = "REPLACE_REACH_KEYS"
# MotionCorrectionPreset.ini Normal_Standing, feet: Transition 5, ReachOffset 8, ReleaseOffset -8 (frames). Offsets
# 8/-8 with an 8-frame transition measured best (2026-12-13): 0/0/5 snapped the foot up to +5.2 cm/frame at 30 fps.
# Threshold here is our own unit (cm per frame at the project fps), calibrated on 01_Basic Walk and a travelling Walk_M, not iClone's "4".
DEFAULTS = {"speed_cm_per_frame": 0.6, "height_tolerance_cm": 1.5, "min_frames": 6, "transition_frames": 8,
            "reach_offset_frames": 8, "release_offset_frames": -8}
# The pinned foot bone goes to the dummy's pivot (residual 0.0 cm, Mannequin_Male 2026-12-13; the study's "3.5 cm
# above the pivot" was the FBX joint, which sits ~5 cm above iClone's bone origin). The tool reports the residual.


# ---- pure planning (unit-tested without iClone) ----

def find_plants(samples, speed, height_tol, min_frames):
    """samples: [(frame, x, y, z)] on consecutive frames. A contact frame moves less than `speed` cm since the previous
    frame and sits within `height_tol` cm of the lowest z. Returns [(first, last)] runs of at least min_frames."""
    if not samples:
        return []
    floor = min(s[3] for s in samples)
    contact = []
    for i, (f, x, y, z) in enumerate(samples):
        if i == 0:
            nxt = samples[1] if len(samples) > 1 else samples[0]
            step = math.dist((x, y, z), nxt[1:])
        else:
            step = math.dist((x, y, z), samples[i - 1][1:])
        contact.append(step < speed and z <= floor + height_tol)
    plants, start = [], None
    for i, on in enumerate(contact + [False]):
        if on and start is None:
            start = i
        elif not on and start is not None:
            if i - start >= min_frames:
                plants.append((samples[start][0], samples[i - 1][0]))
            start = None
    return plants


def plan_keys(plants, samples, reach_offset, release_offset, min_frames):
    """Trim each plant by the offsets and place its pin at the mean foot position inside it.
    Returns (planned, skipped): planned = [{"first","last","target_frame","release_frame","position"}]."""
    by_frame = {s[0]: s for s in samples}
    planned, skipped = [], []
    for first, last in plants:
        a, b = first + reach_offset, last + release_offset
        if b - a + 1 < min_frames:
            skipped.append({"first": first, "last": last, "reason": "shorter than min_frames after the offsets"})
            continue
        pts = [by_frame[f] for f in range(a, b + 1) if f in by_frame]
        mean = [sum(p[k] for p in pts) / len(pts) for k in (1, 2, 3)]
        planned.append({"first": first, "last": last, "target_frame": a, "release_frame": b,
                        "position": {"x": round(mean[0], 3), "y": round(mean[1], 3), "z": round(mean[2], 3)}})
    return planned, skipped


def drift(samples, first, last):
    """Path length and net distance (cm) of the foot between two frames."""
    pts = [s[1:] for s in samples if first <= s[0] <= last]
    path = sum(math.dist(pts[i], pts[i - 1]) for i in range(1, len(pts)))
    return round(path, 3), round(math.dist(pts[0], pts[-1]), 3) if pts else 0.0


# ---- iClone side ----

def _dummy_path():
    plugin_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.normpath(os.path.join(plugin_root, "..", "..", "..", "Program", "Assets", "iClone", "DummyController.iProp"))


def _sample(hik, effectors, first, last):
    """World position (and rotation, xyzw) of each effector's bone per frame; restores the timeline time."""
    bones = {}
    for name in effectors:
        bone = hik.GetBone(getattr(RLPy, "EHikEffector_" + name))
        if bone is None:
            raise RuntimeError("HIK has no bone for %s" % name)
        bones[name] = bone
    saved = RLPy.RGlobal.GetTime()
    out = {name: [] for name in effectors}
    rot = {name: {} for name in effectors}
    try:
        leave_frame(first)
        for f in range(first, last + 1):
            RLPy.RGlobal.SetTime(frame_time(f))
            for name, bone in bones.items():
                tr = bone.WorldTransform()
                t, q = tr.T(), tr.R()
                out[name].append((f, t.x, t.y, t.z))
                rot[name][f] = (q.x, q.y, q.z, q.w)
    finally:
        RLPy.RGlobal.SetTime(saved)
    return out, rot


def _key_counts(hik, eff):
    keys = hik.GetReachKeys(eff)  # read in place while the vector lives (copying RReachKey crashed iClone)
    types = [keys[i].GetKeyType() for i in range(len(keys))]
    return len(types), sum(1 for k in types if k == RLPy.ReachKeyType_Lock)


def _remove_all_keys(hik, eff):
    # One removal per fresh vector: never keep keys of a vector across a removal.
    for _ in range(1000):
        keys = hik.GetReachKeys(eff)
        if len(keys) == 0:
            return
        require_success(hik.RemoveReachKey(eff, keys[0]), "iClone could not remove an old reach key")
    raise RuntimeError("Reach keys did not go away")


def _old_dummies(prefix):
    return [o for o in RLPy.RScene.FindObjects(RLPy.EObjectType_Prop) if o.GetName().startswith(prefix)]


def correct_foot_contacts(args):
    """Plan (dry run) or write foot pins for the plants of an avatar's feet."""
    avatar = _avatar(args.get("avatar_name"))
    hik = avatar.GetHikEffectorComponent()
    if hik is None:
        raise RuntimeError("Avatar has no HIK effector component: reach keys need HumanIK")
    feet = args.get("feet", "both")
    if feet not in ("left", "right", "both"):
        raise ValueError("feet must be left, right or both")
    effectors = [FEET[f] for f in (("left", "right") if feet == "both" else (feet,))]
    p = {k: args.get(k, v) for k, v in DEFAULTS.items()}
    fps = RLPy.RGlobal.GetFps()
    first = int(args.get("start_frame", fps.GetFrameIndex(RLPy.RGlobal.GetStartTime())))
    last = int(args.get("end_frame", fps.GetFrameIndex(RLPy.RGlobal.GetEndTime())))
    if last - first < 2:
        raise ValueError("The frame range is too short")
    write = args.get("confirm") == CONFIRM
    if args.get("confirm") not in (None, CONFIRM):
        raise ValueError("confirm must be %s to write keys (omit it for a dry run)" % CONFIRM)

    existing = {}
    for name in effectors:
        count, locks = _key_counts(hik, getattr(RLPy, "EHikEffector_" + name))
        if locks:
            raise ValueError("%s has a Lock reach key: Lock keys throw the foot; remove them first" % name)
        existing[name] = count
    prefix = "MC_%s_" % avatar.GetName()
    olds = [o.GetName() for o in _old_dummies(prefix)]
    if write and (any(existing.values()) or olds) and args.get("replace") != REPLACE:
        raise ValueError("Reach keys %s or %s* props already exist; pass replace=%s to remove them first" % (existing, prefix, REPLACE))

    if write and args.get("replace") == REPLACE:  # before sampling: old pins would be read as the motion
        for name in effectors:
            _remove_all_keys(hik, getattr(RLPy, "EHikEffector_" + name))
        for obj in _old_dummies(prefix):
            require_success(RLPy.RScene.RemoveObject(obj), "iClone could not remove an old dummy")
    samples, rotations = _sample(hik, effectors, first, last)
    report = {"avatar": avatar.GetName(), "frame_ms": time_ms(frame_time(1)) - time_ms(frame_time(0)), "range": [first, last],
              "params": p, "existing_reach_keys": existing, "existing_dummies": olds, "dry_run": not write, "feet": {}}
    if not write and any(existing.values()):
        report["note"] = "Existing reach keys shape the sampled motion: the plants are read from the pinned result"
    plans = {}
    for name in effectors:
        plants = find_plants(samples[name], float(p["speed_cm_per_frame"]), float(p["height_tolerance_cm"]), int(p["min_frames"]))
        planned, skipped = plan_keys(plants, samples[name], int(p["reach_offset_frames"]), int(p["release_offset_frames"]), int(p["min_frames"]))
        for item in planned:
            item["drift_cm"] = dict(zip(("path", "net"), drift(samples[name], item["target_frame"], item["release_frame"])))
        plans[name] = planned
        report["feet"][name] = {"plants": planned, "skipped": skipped,
                                "z_min_max": [round(min(s[3] for s in samples[name]), 2), round(max(s[3] for s in samples[name]), 2)]}
    if not write:
        return report

    path = _dummy_path()
    if not os.path.isfile(path):
        raise FileNotFoundError("DummyController.iProp not found: %s" % path)
    transition = ms_time(time_ms(frame_time(int(p["transition_frames"]))) - time_ms(frame_time(0)))
    added, loaded = [], []
    try:
        for name in effectors:
            eff = getattr(RLPy, "EHikEffector_" + name)
            for n, item in enumerate(plans[name], 1):
                dummy = RLPy.RFileIO.LoadObject(path, False)
                if dummy is None:
                    raise RuntimeError("iClone did not return the loaded dummy")
                loaded.append(dummy)
                dummy.SetName("%s%s_%d" % (prefix, name, n))
                pos = item["position"]
                q = rotations[name][(item["target_frame"] + item["release_frame"]) // 2]
                control = dummy.GetControl("Transform")
                control.SetValue(frame_time(first), RLPy.RTransform(RLPy.RVector3(1, 1, 1), RLPy.RQuaternion(RLPy.RVector4(q[0], q[1], q[2], q[3])),
                                                                     RLPy.RVector3(pos["x"], pos["y"], pos["z"])))
                ft = frame_time(item["target_frame"])
                require_success(hik.AddReachKey(eff, RLPy.RReachKey(ft, True, bool(args.get("rotation", True)), transition, dummy, RLPy.ReachKeyType_Target)), "iClone could not add the Target key")
                rt = frame_time(item["release_frame"])
                require_success(hik.AddReachKey(eff, RLPy.RReachKey(rt, False, bool(args.get("rotation", True)), transition, None, RLPy.ReachKeyType_Release)), "iClone could not add the Release key")
                added.append({"effector": name, "dummy": dummy.GetName(), "target_ms": time_ms(ft), "release_ms": time_ms(rt)})
    except Exception:
        # Leave nothing half-written: the effectors had no reach keys before (checked or replaced above).
        for name in effectors:
            _remove_all_keys(hik, getattr(RLPy, "EHikEffector_" + name))
        for obj in loaded:
            RLPy.RScene.RemoveObject(obj)
        raise
    # Re-sample: the residual (pinned foot vs planned plant position) checks the ankle offset on this avatar.
    after, _ = _sample(hik, effectors, first, last)
    for name in effectors:
        by_frame = {s[0]: s for s in after[name]}
        for item in plans[name]:
            a, b = item["target_frame"], item["release_frame"]
            mid = by_frame[(a + b) // 2]
            item["after_drift_cm"] = dict(zip(("path", "net"), drift(after[name], a, b)))
            item["residual_cm"] = round(math.dist(mid[1:], (item["position"]["x"], item["position"]["y"], item["position"]["z"])), 3)
    report["added"] = added
    report["undo"] = "remove_reach_key per added key (confirm REMOVE_REACH_KEY) and delete_object per dummy, or rerun with replace"
    return report


def register(registry):
    _add(registry, "correct_foot_contacts", correct_foot_contacts,
         "Motion Correction for sliding feet, rebuilt from reach keys: finds foot plants (foot bone speed and height per "
         "frame), and with confirm CORRECT_FOOT_CONTACTS pins each with a DummyController prop MC_<avatar>_<effector>_<n> "
         "and Target/Release reach keys. Dry run by default (returns the plants). Refuses Lock keys; existing reach keys "
         "or MC_ props need replace REPLACE_REACH_KEYS, which removes ALL reach keys of the chosen feet and all MC_<avatar>_ "
         "props, whatever the frame range. after_drift_cm is measured in iClone; an exported FBX keeps ~1 cm. Units: cm, project frames.",
         _t({"feet": {"type": "string", "enum": ["left", "right", "both"]}, "start_frame": _I, "end_frame": _I, "rotation": {"type": "boolean", "description": "Pin the foot's rotation too (default true, as Normal_Standing)"},
             "speed_cm_per_frame": _N, "height_tolerance_cm": _N, "min_frames": _I, "transition_frames": _I,
             "reach_offset_frames": _I, "release_offset_frames": _I,
             "replace": {"type": "string", "description": "Exact value: REPLACE_REACH_KEYS"},
             "confirm": {"type": "string", "description": "Exact value: CORRECT_FOOT_CONTACTS (omit for a dry run)"}}))
