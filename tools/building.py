"""Building Generator (RIBuildingGeneratorObject, RIBuildingObject, RIFloorObject, RIWallObject).

Buildings, floors, units and walls are addressed by position, since they are not found by name:
building by name (see list_buildings), floor by index in the building's floor list, wall by index in
get_building's "walls" list.
"""
import os

import RLPy

from tools.common import require_success

_FLOOR_TYPES = {"first": "REFloorType_FirstFloor", "middle": "REFloorType_MiddleFloor", "top": "REFloorType_TopFloor"}
_MESH_TYPES = {"wall": "REMeshType_Wall", "ground": "REMeshType_Ground", "pillar": "REMeshType_Pillar"}
_SHAPES = {"square": "REShape_Square", "hypotenuse": "REShape_Hypotenuse"}
_CONFIRM = "CONFIRM"
_CRASH_CONFIRM = "EXPERIMENTAL_MAY_CRASH_ICLONE"

_VEC3 = {"type": "object", "properties": {"x": {"type": "number"}, "y": {"type": "number"}, "z": {"type": "number"}}}
_ELEMENT_SCHEMA = {"type": "object", "properties": {
    "name": {"type": "string"}, "file_path": {"type": "string", "description": "Architecture element file."}, "feature": {"type": "string"},
    "width": {"type": "number"}, "length": {"type": "number"}, "height": {"type": "number"},
    "move": _VEC3, "rotate": _VEC3, "scale": _VEC3}}
_WALL_SCHEMA = {"type": "object", "properties": {
    "name": {"type": "string"}, "file_path": {"type": "string", "description": "Wall mesh file."}, "mesh_type": {"type": "string", "enum": list(_MESH_TYPES)},
    "shape": {"type": "string", "enum": list(_SHAPES)}, "style": {"type": "string"}, "feature": {"type": "string"},
    "width": {"type": "number"}, "length": {"type": "number"}, "height": {"type": "number"},
    "floor_types": {"type": "array", "items": {"type": "string"}},
    "materials": {"type": "array", "items": {"type": "object", "properties": {"name": {"type": "string"}, "file_path": {"type": "string"}}}},
    "elements": {"type": "array", "items": _ELEMENT_SCHEMA}}}
_FLOOR_SCHEMA = {"type": "object", "description": "Floor pack info: lists of wall descriptions.", "properties": {
    "grounds": {"type": "array", "items": _WALL_SCHEMA}, "walls": {"type": "array", "items": _WALL_SCHEMA},
    "ceilings": {"type": "array", "items": _WALL_SCHEMA}, "pillars": {"type": "array", "items": _WALL_SCHEMA}}}


def _vec3(value, default=0.0):
    value = value or {}
    return RLPy.RVector3(float(value.get("x", default)), float(value.get("y", default)), float(value.get("z", default)))


def _set(obj, attr, data, key, cast=float):
    if key in data:
        setattr(obj, attr, cast(data[key]))


def _element_info(data):
    info = RLPy.RStGenPackElementInfo()
    for attr, key in (("m_fWidth", "width"), ("m_fLength", "length"), ("m_fHeight", "height")):
        _set(info, attr, data, key)
    for attr, key in (("m_strName", "name"), ("m_strFilePath", "file_path"), ("m_strFeature", "feature")):
        _set(info, attr, data, key, str)
    for attr, key, default in (("m_kMove", "move", 0.0), ("m_kRotate", "rotate", 0.0), ("m_kScale", "scale", 1.0)):
        if key in data:
            setattr(info, attr, _vec3(data[key], default))
    return info


def _wall_info(data):
    info = RLPy.RStGenPackWallInfo()
    for attr, key in (("m_fWidth", "width"), ("m_fLength", "length"), ("m_fHeight", "height")):
        _set(info, attr, data, key)
    for attr, key in (("m_strName", "name"), ("m_strFilePath", "file_path"), ("m_strStyle", "style"), ("m_strFeature", "feature")):
        _set(info, attr, data, key, str)
    if "mesh_type" in data:
        info.m_eMeshType = getattr(RLPy, _MESH_TYPES[data["mesh_type"]])
    if "shape" in data:
        info.m_eShape = getattr(RLPy, _SHAPES[data["shape"]])
    if data.get("floor_types"):
        types = RLPy.WStringVector()
        for item in data["floor_types"]:
            types.append(str(item))
        info.m_kFloorType = types
    if data.get("materials"):
        materials = RLPy.MaterialInfoVector()
        for item in data["materials"]:
            material = RLPy.RStGenPackMaterialInfo()
            material.m_strName = str(item.get("name", ""))
            material.m_strFilePath = str(item.get("file_path", ""))
            materials.append(material)
        info.m_kMaterials = materials
    if data.get("elements"):
        elements = RLPy.ElementInfoVector()
        for item in data["elements"]:
            elements.append(_element_info(item))
        info.m_kElements = elements
    return info


def _floor_info(data):
    info = RLPy.RStGenPackFloorInfo()
    for attr, key in (("m_kGrounds", "grounds"), ("m_kWalls", "walls"), ("m_kCeilings", "ceilings"), ("m_kPillars", "pillars")):
        if data.get(key):
            walls = RLPy.WallInfoVector()
            for item in data[key]:
                walls.append(_wall_info(item))
            setattr(info, attr, walls)
    return info


def _style_info(data):
    info = RLPy.RStGenPackStyleInfo()
    _set(info, "m_strName", data, "name", str)
    _set(info, "m_fUnitSizeX", data, "unit_size_x")
    _set(info, "m_fUnitSizeY", data, "unit_size_y")
    for attr, key in (("m_kFirstFloor", "first_floor"), ("m_kMiddleFloor", "middle_floor"), ("m_kRoofFloor", "roof_floor")):
        if key in data:
            setattr(info, attr, _floor_info(data[key]))
    # shortcut: style feature flags (m_kStyleFeatures, a std::map) have no Python wrapper, left at defaults.
    return info


def _building(name):
    buildings = list(RLPy.RScene.GetBuildings())
    if name is None:
        if len(buildings) == 1:
            return buildings[0]
        raise ValueError("Several or no buildings in the scene: give a building name (see list_buildings)")
    for building in buildings:
        if building.GetName() == name:
            return building
    raise ValueError("Building not found: %s" % name)


def _floors(building):
    floors = RLPy.FloorObjectVector()
    require_success(building.GetFloors(floors), "iClone could not list the floors")
    return list(floors)


def _floor(building, index):
    floors = _floors(building)
    if index is None or not 0 <= int(index) < len(floors):
        raise ValueError("floor_index must be between 0 and %d" % (len(floors) - 1))
    return floors[int(index)]


def _walls(building):
    walls = RLPy.WallObjectVector()
    require_success(building.GetAllWalls(walls), "iClone could not list the walls")
    return list(walls)


def _wall(building, index):
    walls = _walls(building)
    if index is None or not 0 <= int(index) < len(walls):
        raise ValueError("wall_index must be between 0 and %d" % (len(walls) - 1))
    return walls[int(index)]


def _file(path):
    path = os.path.abspath(path)
    if not os.path.isfile(path):
        raise ValueError("File not found: %s" % path)
    return path


def _confirm(args, what):
    if args.get("confirm") != _CONFIRM:
        raise ValueError("%s cannot be undone through MCP: pass confirm=\"%s\"" % (what, _CONFIRM))


def list_buildings(args):
    return {"buildings": [{"name": b.GetName(), "floors": len(_floors(b))} for b in RLPy.RScene.GetBuildings()]}


def get_building(args):
    building = _building(args.get("name"))
    floors = []
    for index, floor in enumerate(_floors(building)):
        floors.append({"index": index, "name": floor.GetName(), "floor_number": building.GetFloorNumber(floor), "units": len(floor.GetUnits())})
    return {"name": building.GetName(), "floors": floors, "walls": [{"index": i, "name": w.GetName()} for i, w in enumerate(_walls(building))]}


def _check_generate_args(args):
    """RIBuildingGeneratorObject.GenerateBuilding crashed iClone (access violation) when called without a style: refuse anything incomplete."""
    if args.get("confirm") != _CRASH_CONFIRM:
        raise ValueError("generate_building is experimental and has crashed iClone: pass confirm=\"%s\" after saving your work" % _CRASH_CONFIRM)
    for key in ("floors", "columns", "rows"):
        if int(args.get(key, 0)) < 1:
            raise ValueError("%s is required and must be at least 1" % key)
    style = args.get("style")
    if not isinstance(style, dict) or not str(style.get("name", "")).strip():
        raise ValueError("style with a name is required")
    for key in ("unit_size_x", "unit_size_y"):
        if float(style.get(key, 0)) <= 0:
            raise ValueError("style.%s is required and must be greater than 0" % key)
    needed = ["first_floor"] + (["middle_floor"] if int(args["floors"]) > 2 else []) + (["roof_floor"] if int(args["floors"]) > 1 else [])
    for key in needed:
        floor = style.get(key)
        walls = [w for part in ("grounds", "walls", "ceilings", "pillars") for w in (floor or {}).get(part, [])]
        if not walls:
            raise ValueError("style.%s needs at least one wall, ground, ceiling or pillar" % key)
        for wall in walls:
            _file(wall.get("file_path") or "")
            for element in wall.get("elements", []):
                _file(element.get("file_path") or "")
            for material in wall.get("materials", []):
                if material.get("file_path"):
                    _file(material["file_path"])


def generate_building(args):
    _check_generate_args(args)
    settings = RLPy.RSBuildingSettings()
    for attr, key in (("nFloors", "floors"), ("nTemplate", "template"), ("nColumn", "columns"), ("nRow", "rows")):
        _set(settings, attr, args, key, int)
    if "rotation" in args:
        settings.vRotation = _vec3(args["rotation"])
    if "position" in args:
        settings.vTransform = _vec3(args["position"])
    if args.get("dummy_prop_path"):
        settings.strDummyFilePath = _file(args["dummy_prop_path"])
    building = RLPy.RIBuildingGeneratorObject.GenerateBuilding(settings, _style_info(args.get("style", {})))
    if building is None:
        raise RuntimeError("iClone could not generate the building")
    return {"status": "ok", "name": building.GetName(), "floors": len(_floors(building))}


def building_floor(args):
    building = _building(args.get("building"))
    action = args["action"]
    if action == "add_blank":
        for key in ("new_floor", "template", "columns", "rows", "width", "length"):
            if key not in args:
                raise ValueError("add_blank needs %s" % key)
        dummy = _file(args["dummy_prop_path"]) if args.get("dummy_prop_path") else ""
        floor = building.AddBlankFloor(int(args["new_floor"]), int(args["template"]), int(args["columns"]), int(args["rows"]), float(args["width"]), float(args["length"]), dummy)
        if floor is None:
            raise RuntimeError("iClone could not add the floor")
        return {"status": "ok", "action": action, "name": floor.GetName()}
    floor = _floor(building, args.get("floor_index"))
    if action == "delete":
        _confirm(args, "Deleting a floor")
        require_success(building.DeleteFloor(floor), "iClone could not delete the floor")
    elif action == "clear":
        _confirm(args, "Clearing a floor")
        require_success(floor.ClearFloor(), "iClone could not clear the floor")
    elif action == "duplicate":
        if "new_floor" not in args:
            raise ValueError("duplicate needs new_floor")
        require_success(building.DuplicateFloor(int(args["new_floor"]), floor), "iClone could not duplicate the floor")
    elif action == "move":
        target = _floor(building, args.get("target_floor_index"))
        require_success(building.MoveFloor(target, floor, bool(args.get("move_up", True))), "iClone could not move the floor")
    elif action in ("build", "rebuild_keep_facade"):
        if "floor_info" not in args:
            raise ValueError("%s needs floor_info" % action)
        kind = getattr(RLPy, _FLOOR_TYPES[args.get("floor_type", "first")])
        info = _floor_info(args["floor_info"])
        if action == "build":
            result = floor.BuildFloor(info, args.get("custom_name", ""), args.get("module_pack", ""), args.get("style", ""), kind)
        else:
            result = floor.ReBuildFloorWithKeepFacadeSetting(info, args.get("module_pack", ""), args.get("style", ""), kind)
        require_success(result, "iClone could not build the floor")
    else:
        raise ValueError("Unsupported action: %s" % action)
    return {"status": "ok", "action": action}


def building_update(args):
    building = _building(args.get("name"))
    action = args["action"]
    if action == "optimize":
        _confirm(args, "Optimizing a building (merges its meshes)")
        require_success(building.Optimize(), "iClone could not optimize the building")
    elif action == "update_floor_positions":
        require_success(building.UpdateFloorsPosition(), "iClone could not update the floor positions")
    else:
        raise ValueError("Unsupported action: %s" % action)
    return {"status": "ok", "action": action}


def building_wall(args):
    building = _building(args.get("building"))
    wall = _wall(building, args.get("wall_index"))
    action = args["action"]
    if action == "replace_material":
        require_success(wall.ReplaceMaterial(_file(args["material_path"])), "iClone could not replace the wall material")
    elif action == "add_element":
        require_success(wall.BuildArchitectureElement(_file(args["file_path"]), args.get("feature", ""), _vec3(args.get("rotate")), _vec3(args.get("move")), _vec3(args.get("scale"), 1.0)), "iClone could not add the architecture element")
    elif action == "copy_elements":
        source = _wall(building, args.get("source_wall_index"))
        require_success(wall.CopyElementsFromWall(source), "iClone could not copy the elements")
    elif action == "list_elements":
        return {"elements": [e.GetName() for e in wall.GetArchitectureElements()]}
    else:
        raise ValueError("Unsupported action: %s" % action)
    return {"status": "ok", "action": action}


def building_object_info(args):
    """Classify a scene object (by name) against the generator: root, floor, unit or wall."""
    from tools.objects import find_by_name
    obj = find_by_name(args["name"])
    gen = RLPy.RIBuildingGeneratorObject
    data = {"name": obj.GetName(), "is_building_root": gen.IsBuildingRoot(obj), "is_floor": gen.IsFloor(obj), "is_unit": gen.IsUnit(obj), "is_wall": gen.IsWall(obj)}
    for key, method in (("building", gen.GetBuildingRoot), ("floor", gen.GetFloorByChild), ("unit", gen.GetUnitByChild)):
        found = method(obj)
        data[key] = found.GetName() if found is not None else None
    return data


def register(registry):
    registry["list_buildings"] = {"handler": list_buildings, "main_thread": True, "description": "List the Building Generator buildings in the scene with their floor counts.", "inputSchema": {"type": "object", "properties": {}}}
    registry["get_building"] = {"handler": get_building, "main_thread": True, "description": "List a building's floors (index, name, floor number, unit count) and all its walls (index, name). Omit name when the scene has one building.", "inputSchema": {"type": "object", "properties": {"name": {"type": "string"}}}}
    registry["generate_building"] = {"handler": generate_building, "main_thread": True, "description": "EXPERIMENTAL, MAY CRASH ICLONE (a call without a style did, 2026-12-12): save the project first. Needs confirm EXPERIMENTAL_MAY_CRASH_ICLONE, floors, columns, rows and a complete style (name, unit_size_x/y, first/middle/roof floors made of wall lists whose files exist); anything missing is refused before iClone is called.", "inputSchema": {"type": "object", "properties": {
        "confirm": {"type": "string", "enum": [_CRASH_CONFIRM]}, "floors": {"type": "integer", "minimum": 1}, "template": {"type": "integer", "minimum": 0}, "columns": {"type": "integer", "minimum": 1}, "rows": {"type": "integer", "minimum": 1},
        "rotation": _VEC3, "position": _VEC3, "dummy_prop_path": {"type": "string", "description": "Local dummy prop file."},
        "style": {"type": "object", "properties": {"name": {"type": "string"}, "unit_size_x": {"type": "number"}, "unit_size_y": {"type": "number"}, "first_floor": _FLOOR_SCHEMA, "middle_floor": _FLOOR_SCHEMA, "roof_floor": _FLOOR_SCHEMA}}}, "required": ["confirm", "floors", "columns", "rows", "style"]}}
    registry["building_floor"] = {"handler": building_floor, "main_thread": True, "description": "Edit a building's floors. action: add_blank (new_floor, template, columns, rows, width, length), duplicate (new_floor), move (target_floor_index, move_up), build / rebuild_keep_facade (floor_info, floor_type, optional custom_name, module_pack, style), delete and clear (need confirm=\"CONFIRM\").", "inputSchema": {"type": "object", "properties": {
        "building": {"type": "string"}, "action": {"type": "string", "enum": ["add_blank", "duplicate", "move", "build", "rebuild_keep_facade", "delete", "clear"]},
        "floor_index": {"type": "integer", "minimum": 0}, "target_floor_index": {"type": "integer", "minimum": 0}, "new_floor": {"type": "integer"}, "move_up": {"type": "boolean"},
        "template": {"type": "integer"}, "columns": {"type": "integer"}, "rows": {"type": "integer"}, "width": {"type": "number"}, "length": {"type": "number"}, "dummy_prop_path": {"type": "string"},
        "floor_info": _FLOOR_SCHEMA, "floor_type": {"type": "string", "enum": list(_FLOOR_TYPES)}, "custom_name": {"type": "string"}, "module_pack": {"type": "string"}, "style": {"type": "string"},
        "confirm": {"type": "string", "description": "Exactly CONFIRM, for delete and clear."}}, "required": ["action"]}}
    registry["building_update"] = {"handler": building_update, "main_thread": True, "description": "Building-wide action: update_floor_positions, or optimize (merges meshes, needs confirm=\"CONFIRM\").", "inputSchema": {"type": "object", "properties": {"name": {"type": "string"}, "action": {"type": "string", "enum": ["update_floor_positions", "optimize"]}, "confirm": {"type": "string", "enum": [_CONFIRM]}}, "required": ["action"]}}
    registry["building_wall"] = {"handler": building_wall, "main_thread": True, "description": "Edit a wall by its index in get_building. action: replace_material (material_path), add_element (file_path, feature, move, rotate, scale), copy_elements (source_wall_index), list_elements.", "inputSchema": {"type": "object", "properties": {
        "building": {"type": "string"}, "wall_index": {"type": "integer", "minimum": 0}, "action": {"type": "string", "enum": ["replace_material", "add_element", "copy_elements", "list_elements"]},
        "material_path": {"type": "string"}, "file_path": {"type": "string"}, "feature": {"type": "string"}, "move": _VEC3, "rotate": _VEC3, "scale": _VEC3, "source_wall_index": {"type": "integer", "minimum": 0}}, "required": ["wall_index", "action"]}}
    registry["building_object_info"] = {"handler": building_object_info, "main_thread": True, "description": "Tell whether a named scene object is a building root, floor, unit or wall, and which building, floor and unit contain it.", "inputSchema": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}}
