"""Soft-body / cloth physics of accessories, hair and cloth (RIPhysicsComponent)."""
import RLPy
from tools.objects import find_by_name
from tools.common import require_success
from tools.scene_util import check_file, check_parent_dir, require_confirm


def _physics(name):
    obj = find_by_name(name)
    if not hasattr(obj, "GetPhysicsComponent"):
        raise ValueError("%s has no physics component" % name)
    component = obj.GetPhysicsComponent()
    if component is None:
        raise ValueError("%s has no physics component" % name)
    return obj, component


_SOFT_HINT = ". PhysX physics needs a soft-cloth material (cloth, hair or an accessory with a PhysX soft-body material); an avatar body or a plain prop has none, and get_physics lists meshes whether or not they are soft"


def get_physics(args):
    """Read physics state; names of PhysX properties/collisions are passed in, then their values are returned."""
    obj, physics = _physics(args["name"])
    info = {"name": obj.GetName(), "physics_enabled": physics.IsActivatePhysicsEnable(), "meshes": []}
    for mesh in physics.GetSoftPhysicsMeshNameList():
        if args.get("mesh_name") and mesh != args["mesh_name"]:
            continue
        entry = {"mesh": mesh, "materials": []}
        for material in physics.GetSoftPhysicsMaterialNameList(mesh):
            if args.get("material_name") and material != args["material_name"]:
                continue
            item = {"material": material, "gravity": physics.IsObjectGravityEnable(mesh, material)}
            if args.get("properties"):
                item["properties"] = {p: physics.GetSoftPhysXProperty(mesh, material, p) for p in args["properties"]}
            if args.get("collisions"):
                item["collisions"] = {c: {"enabled": physics.GetSoftPhysXCollisionEnable(mesh, material, c),
                                          "value": physics.GetSoftPhysXCollisionValue(mesh, material, c)} for c in args["collisions"]}
            entry["materials"].append(item)
        info["meshes"].append(entry)
    return info


def set_physics(args):
    """Change physics: activate, per-material gravity, PhysX property value, collision value/enable."""
    obj, physics = _physics(args["name"])
    done = []
    if "activate" in args:
        require_success(physics.SetActivatePhysicsEnable(bool(args["activate"])), "iClone could not change the physics activation" + _SOFT_HINT)
        done.append("activate")
    if any(k in args for k in ("gravity", "property", "collision", "collision_enable")):
        mesh, material = args.get("mesh_name"), args.get("material_name")
        if not mesh or not material:
            raise ValueError("mesh_name and material_name are required for gravity, property and collision changes")
        if "gravity" in args:
            require_success(physics.SetObjectGravityEnable(mesh, material, bool(args["gravity"])), "iClone could not change gravity" + _SOFT_HINT)
            done.append("gravity")
        if "property" in args:
            require_success(physics.SetSoftPhysXProperty(mesh, material, args["property"], float(args["value"])), "iClone could not set the PhysX property" + _SOFT_HINT)
            done.append("property")
        if "collision" in args:
            require_success(physics.SetSoftPhysXCollisionValue(mesh, material, args["collision"], float(args["value"])), "iClone could not set the collision value" + _SOFT_HINT)
            done.append("collision")
        if "collision_enable" in args:
            require_success(physics.SetSoftPhysXCollisionEnable(mesh, material, args["collision_name"], bool(args["collision_enable"])), "iClone could not change the collision checkbox" + _SOFT_HINT)
            done.append("collision_enable")
    return {"status": "ok", "name": obj.GetName(), "applied": done}


def physics_weight_map(args):
    """Save a material's soft-cloth weight map to an image file, or load one from a file (load needs confirm)."""
    obj, physics = _physics(args["name"])
    mesh, material, path = args["mesh_name"], args["material_name"], args["path"]
    if args["action"] == "save":
        check_parent_dir(path)
        require_success(physics.SavePhysicsSoftColthWeightMap(mesh, material, path), "iClone could not save the weight map")
    elif args["action"] == "load":
        require_confirm(args, "SET_WEIGHT_MAP")
        check_file(path, "Weight map image")
        require_success(physics.SetPhysicsSoftColthWeightMap(mesh, material, path), "iClone could not set the weight map")
    else:
        raise ValueError("action must be save or load")
    return {"status": "ok", "name": obj.GetName(), "action": args["action"], "path": path}


def register(registry):
    def add(name, handler, description, properties, required=()):
        registry[name] = {"handler": handler, "main_thread": True, "description": description,
                          "inputSchema": {"type": "object", "properties": properties, "required": list(required)}}

    name = {"type": "string", "description": "Accessory, hair or cloth object name."}
    mesh = {"type": "string"}
    material = {"type": "string"}
    add("get_physics", get_physics,
        "Read soft-physics state of an object: activation, meshes, materials, gravity, plus the PhysX properties and collisions you name.",
        {"name": name, "mesh_name": mesh, "material_name": material,
         "properties": {"type": "array", "items": {"type": "string"}, "description": "PhysX property names to read."},
         "collisions": {"type": "array", "items": {"type": "string"}, "description": "PhysX collision names to read."}}, ["name"])
    add("set_physics", set_physics,
        "Set physics: activate, gravity, a PhysX property (property + value), a collision value (collision + value) or collision checkbox (collision_name + collision_enable).",
        {"name": name, "activate": {"type": "boolean"}, "mesh_name": mesh, "material_name": material, "gravity": {"type": "boolean"},
         "property": {"type": "string"}, "collision": {"type": "string"}, "value": {"type": "number"},
         "collision_name": {"type": "string"}, "collision_enable": {"type": "boolean"}}, ["name"])
    add("physics_weight_map", physics_weight_map, "Save or load (destructive, needs confirm) a material's soft-cloth weight map image.",
        {"name": name, "action": {"type": "string", "enum": ["save", "load"]}, "mesh_name": mesh, "material_name": material,
         "path": {"type": "string", "description": "Image file path."}, "confirm": {"type": "string", "enum": ["SET_WEIGHT_MAP"]}},
        ["name", "action", "mesh_name", "material_name", "path"])
