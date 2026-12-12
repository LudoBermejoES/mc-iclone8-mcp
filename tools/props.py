"""Props, motion-director props, accessories and unit objects (buildings with walls)."""
import math

import RLPy
from tools.objects import find_by_name
from tools.common import rl_string, require_success
from tools.scene_util import check_file, require_confirm, time_arg, vec

_HAIR = {n[len("EHairType_"):].lower(): getattr(RLPy, n) for n in dir(RLPy) if n.startswith("EHairType_") and n != "EHairType_UNKNOWN"}
_FACE_HAIR = {n[len("EFaceHairType_"):].lower(): getattr(RLPy, n) for n in dir(RLPy)
              if n.startswith("EFaceHairType_") and n != "EFaceHairType_NOT_FACEHAIR"}
_POSITIONS = {n[len("REPosition_"):].lower(): getattr(RLPy, n) for n in dir(RLPy) if n.startswith("REPosition_")}


def _need(obj, method, what):
    if not hasattr(obj, method):
        raise ValueError("%s is not %s" % (obj.GetName(), what))
    return obj


def get_prop_info(args):
    """Prop, MD prop, accessory or unit-object details that get_object_info does not cover."""
    obj = find_by_name(args["name"])
    time = time_arg(args)
    info = {"name": obj.GetName(), "type": rl_string(obj.GetType())}
    if hasattr(obj, "IsDummy"):
        info["dummy"] = obj.IsDummy()
    if hasattr(obj, "IsVisible"):
        info["visible"] = obj.IsVisible(time)
    if hasattr(obj, "IsInitialOccupy"):
        info["md_prop"] = {
            "initial_occupy": obj.IsInitialOccupy(),
            "start_on_entry_dummy": obj.IsStartOnEntryDummy(),
            "active_crowd_interaction": obj.IsActiveCrowdInteraction(),
            "follow_mode": obj.IsEnableFollowMode(),
            "followed_object_changed": obj.IsChangedFollowObject(),
            "crowd_exit_type": rl_string(obj.GetCrowdExitType()),
            "interact_times": obj.GetInteractTimes(),
            "distance": obj.GetDistance(),
            "tag_ratios": dict(obj.GetTagRatioMap()),
        }
    if hasattr(obj, "GetWalls"):
        info["walls"] = [{"name": wall.GetName(), "position": _position_name(obj.GetPositionOfWall(wall))} for wall in obj.GetWalls()]
        info["activated_position"] = rl_string(obj.GetActivatedPosition())
    if hasattr(obj, "GetPhysicsComponent"):
        info["has_physics_component"] = obj.GetPhysicsComponent() is not None
    return info


def _position_name(value):
    for key, enum in _POSITIONS.items():
        if enum == value:
            return key
    return rl_string(value)


def set_prop(args):
    """Set the dummy flag and/or the pivot of a prop or accessory."""
    obj = _need(find_by_name(args["name"]), "SetDummy", "a prop or accessory")
    done = []
    if "dummy" in args:
        require_success(obj.SetDummy(bool(args["dummy"])), "iClone could not change the dummy flag")
        done.append("dummy")
    if "pivot_position" in args or "pivot_rotation_degrees" in args:
        position, orientation = RLPy.RVector3(), RLPy.RVector3()  # the pivot orientation is an Euler vector (radians), not a quaternion
        require_success(obj.GetPivot(position, orientation), "iClone could not read the pivot")
        if "pivot_position" in args:
            value = args["pivot_position"]
            position = RLPy.RVector3(value.get("x", position.x), value.get("y", position.y), value.get("z", position.z))
        if "pivot_rotation_degrees" in args:
            value = args["pivot_rotation_degrees"]
            orientation = RLPy.RVector3(*(math.radians(float(value.get(axis, 0))) for axis in "xyz"))
        require_success(obj.SetPivot(position, orientation), "iClone could not set the pivot")
        done.append("pivot")
    return {"status": "ok", "name": obj.GetName(), "applied": done}


def make_sub_prop(args):
    """Split the selected/active meshes of a prop into a sub-prop."""
    obj = _need(find_by_name(args["name"]), "MakeSubProp", "a prop")
    before = {p.GetID() for p in RLPy.RScene.FindObjects(RLPy.EObjectType_Prop)}
    require_success(obj.MakeSubProp(bool(args.get("show_progress", False))),
                    "iClone could not make a sub-prop. Live check 2026-12-12: MakeSubProp fails even on a selected 2-mesh prop; "
                    "to split a multi-mesh OBJ into sub-props, answer Yes to 'break up the meshes into sub-props?' when loading it (verified)")
    created = [p.GetName() for p in RLPy.RScene.FindObjects(RLPy.EObjectType_Prop) if p.GetID() not in before]
    return {"status": "ok", "name": obj.GetName(), "new_props": created}


def replace_prop_mesh(args):
    """Replace one mesh of a prop with an OBJ file."""
    require_confirm(args, "REPLACE_MESH")
    obj = _need(find_by_name(args["name"]), "ReplaceMesh", "a prop")
    check_file(args["obj_path"], "OBJ file")
    require_success(obj.ReplaceMesh(args["mesh_name"], args["obj_path"]), "iClone could not replace the mesh")
    return {"status": "ok", "name": obj.GetName(), "mesh_name": args["mesh_name"]}


def accessory_operation(args):
    """Accessory operations: transfer_skin_weight (from a template type), convert_to_hair, convert_to_face_hair."""
    obj = find_by_name(args["name"])
    operation = args["operation"]
    if operation == "transfer_skin_weight":
        # Accessories and clothes have TransferSkinWeight; avatar parts (Stubble) and hair only convert. Name search
        # returns a cloth without its RICloth methods (2026-12-12), so take it from its avatar.
        if not hasattr(obj, "TransferSkinWeight"):
            parts = [p for a in RLPy.RScene.GetAvatars() for p in list(a.GetClothes()) + list(a.GetAccessories(True)) if p.GetName() == args["name"]]
            obj = _need(parts[0] if parts else obj, "TransferSkinWeight", "an accessory or a cloth")
        require_success(obj.TransferSkinWeight(args.get("template_type", "Default")),
                        "iClone could not transfer the skin weights. Live check 2026-12-12: every template name tried failed on a cloth "
                        "(Default, Pants, Skirt, Shoes, Gloves, Full Body, Upper/Lower Body...); RLPy documents no valid value")
        return {"status": "ok", "name": args["name"], "operation": operation}
    _need(obj, "ConvertToHair", "an accessory, avatar part or hair")
    if operation == "convert_to_hair":
        if args.get("hair_type") not in _HAIR:
            raise ValueError("hair_type must be one of %s" % sorted(_HAIR))
        require_success(obj.ConvertToHair(_HAIR[args["hair_type"]]), "iClone could not convert the accessory to hair")
    elif operation == "convert_to_face_hair":
        if args.get("face_hair_type") not in _FACE_HAIR:
            raise ValueError("face_hair_type must be one of %s" % sorted(_FACE_HAIR))
        require_success(obj.ConvertToFaceHair(_FACE_HAIR[args["face_hair_type"]]), "iClone could not convert the accessory to face hair")
    else:
        raise ValueError("Unsupported operation: %s" % operation)
    return {"status": "ok", "name": args["name"], "operation": operation}


def unit_wall(args):
    """Walls of a unit object (building room): activate/deactivate, build or rebuild a wall from a mesh file."""
    obj = _need(find_by_name(args["name"]), "GetWalls", "a unit object")
    action = args["action"]

    def position():
        if args.get("position") not in _POSITIONS:
            raise ValueError("position must be one of %s" % sorted(_POSITIONS))
        return _POSITIONS[args["position"]]

    size = (float(args.get("length", 0)), float(args.get("width", 0)), float(args.get("height", 0)))
    if action == "set_active":
        require_success(obj.SetWallActive(position(), bool(args["active"])), "iClone could not change the wall state")
    elif action == "build":
        check_file(args["wall_path"], "Wall file")
        require_success(obj.BuildWall(args["wall_path"], position(), *size, args.get("feature", ""),
                                      bool(args.get("hypotenuse_ground", False)), args.get("material_path", "")),
                        "iClone could not build the wall")
    elif action == "rebuild":
        require_confirm(args, "REBUILD_WALL")
        check_file(args["wall_path"], "Wall file")
        wall = obj.GetWall(position())
        if wall is None:
            raise ValueError("No wall at that position")
        require_success(obj.RebuildWall(wall, args["wall_path"], *size, args.get("feature", "")), "iClone could not rebuild the wall")
    elif action == "remove":
        require_confirm(args, "REMOVE_WALL")
        wall = obj.GetWall(position())
        if wall is None:
            raise ValueError("No wall at that position")
        require_success(obj.RemoveWall(wall), "iClone could not remove the wall")
    else:
        raise ValueError("Unsupported action: %s" % action)
    return {"status": "ok", "name": obj.GetName(), "action": action}


def register(registry):
    def add(name, handler, description, properties, required=()):
        registry[name] = {"handler": handler, "main_thread": True, "description": description,
                          "inputSchema": {"type": "object", "properties": properties, "required": list(required)}}

    name = {"type": "string", "description": "Object name."}
    add("get_prop_info", get_prop_info,
        "Describe a prop, MD prop (crowd interaction data), accessory or unit object (walls): dummy flag, visibility, walls.",
        {"name": name, "frame": {"type": "integer", "minimum": 0}}, ["name"])
    add("set_prop", set_prop, "Set the dummy flag and/or the pivot (position, rotation_degrees) of a prop or accessory.",
        {"name": name, "dummy": {"type": "boolean"}, "pivot_position": {"type": "object"}, "pivot_rotation_degrees": {"type": "object"}}, ["name"])
    add("make_sub_prop", make_sub_prop, "Make a sub-prop from a prop. iClone 8.77 refused it on every prop tried (2-mesh prop included); a multi-mesh OBJ/FBX can be split when loaded instead.", {"name": name, "show_progress": {"type": "boolean"}}, ["name"])
    add("replace_prop_mesh", replace_prop_mesh, "Replace one mesh of a prop with an OBJ file. Destructive.",
        {"name": name, "mesh_name": {"type": "string"}, "obj_path": {"type": "string"}, "confirm": {"type": "string", "enum": ["REPLACE_MESH"]}},
        ["name", "mesh_name", "obj_path", "confirm"])
    add("accessory_operation", accessory_operation,
        "Accessory operations: transfer_skin_weight (template_type), convert_to_hair (hair_type), convert_to_face_hair (face_hair_type).",
        {"name": name, "operation": {"type": "string", "enum": ["transfer_skin_weight", "convert_to_hair", "convert_to_face_hair"]},
         "template_type": {"type": "string"}, "hair_type": {"type": "string", "enum": sorted(_HAIR)},
         "face_hair_type": {"type": "string", "enum": sorted(_FACE_HAIR)}}, ["name", "operation"])
    add("unit_wall", unit_wall,
        "Unit object walls: set_active, build, rebuild (confirm REBUILD_WALL) or remove (confirm REMOVE_WALL) the wall at a position.",
        {"name": name, "action": {"type": "string", "enum": ["set_active", "build", "rebuild", "remove"]},
         "position": {"type": "string", "enum": sorted(_POSITIONS)}, "active": {"type": "boolean"},
         "wall_path": {"type": "string", "description": "Wall mesh/template file (build, rebuild)."},
         "length": {"type": "number"}, "width": {"type": "number"}, "height": {"type": "number"},
         "feature": {"type": "string"}, "hypotenuse_ground": {"type": "boolean"}, "material_path": {"type": "string"},
         "confirm": {"type": "string", "enum": ["REBUILD_WALL", "REMOVE_WALL"]}}, ["name", "action"])
