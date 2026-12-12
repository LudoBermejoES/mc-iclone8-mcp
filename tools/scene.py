import math

import RLPy
from tools.objects import find_by_name
from tools.common import rl_string, require_success
from tools.scene_util import require_confirm, time_arg, transform_dict, vec


# Types searched with RScene.FindObjects(type).
_TYPES = {"object": RLPy.EObjectType_Object}
for _key, _name in (("avatar", "Avatar"), ("prop", "Prop"), ("camera", "Camera"), ("light", "Light"),
                    ("particle", "Particle"), ("path", "Path"), ("hair", "Hair"), ("cloth", "Cloth"),
                    ("accessory", "Accessory"), ("popcornfx", "PopcornFX"), ("md_prop", "MDProp"),
                    ("sky", "Sky")):
    if hasattr(RLPy, "EObjectType_" + _name):
        _TYPES[_key] = getattr(RLPy, "EObjectType_" + _name)
# Types with a dedicated RScene getter.
_GETTERS = {"building": "GetBuildings"}
_LINK_ALIGN = {
    "none": "ELinkObjectAlignType__None",
    "position": "ELinkObjectAlignType_Position",
    "position_and_rotation": "ELinkObjectAlignType_Position_And_Rotation",
    "no_offset": "ELinkObjectAlignType_NO_OFFSET",
}


def _object_summary(obj):
    position = obj.LocalTransform().T()
    return {"id": obj.GetID(), "name": obj.GetName(), "type": rl_string(obj.GetType()), "position": vec(position)}


def _find_typed(object_type, parent, name, all_levels):
    if parent is not None:
        return RLPy.RScene.FindChildObjects(parent, object_type, all_levels)
    if name:
        return RLPy.RScene.FindObjects(object_type, name)
    return RLPy.RScene.FindObjects(object_type)


def _find_any(parent, name, all_levels):
    """FindObjects(EObjectType_Object) returns nothing, so ask every concrete type and drop duplicates."""
    seen, found = set(), []
    for object_type in [t for key, t in _TYPES.items() if key != "object"]:
        for obj in _find_typed(object_type, parent, name, all_levels):
            if obj.GetID() not in seen:
                seen.add(obj.GetID())
                found.append(obj)
    return found


def list_objects(args):
    object_type = args.get("type", "object").lower()
    if object_type in _GETTERS:
        objects = getattr(RLPy.RScene, _GETTERS[object_type])()
    elif object_type in _TYPES:
        parent = find_by_name(args["parent_name"]) if args.get("parent_name") else None
        all_levels = bool(args.get("all_levels", True))
        if object_type == "object":
            objects = _find_any(parent, args.get("name"), all_levels)
        else:
            objects = _find_typed(_TYPES[object_type], parent, args.get("name"), all_levels)
    else:
        raise ValueError("Unsupported object type: %s" % object_type)
    return {"objects": [_object_summary(obj) for obj in objects]}


def get_selection(_args):
    return {"objects": [_object_summary(obj) for obj in RLPy.RScene.GetSelectedObjects()]}


def _resolve(args):
    """Object from `name`, or from `id` (RScene.QueryObjectByID)."""
    if args.get("id"):
        obj = RLPy.RScene.QueryObjectByID(args["id"])
        if obj is None:
            raise ValueError("Object not found: %s" % args["id"])
        return obj
    return find_by_name(args["name"])


def get_object_info(args):
    """Detailed read-only description of one scene object (found by name or ID)."""
    obj = _resolve(args)
    time = time_arg(args)
    info = _object_summary(obj)
    info["is_static"] = obj.IsStatic()
    info["is_selected"] = obj.IsSelected()
    info["mesh_names"] = list(obj.GetMeshNames())
    info["local_transform"] = transform_dict(obj.LocalTransform())
    info["world_transform"] = transform_dict(obj.WorldTransform())
    parent = obj.GetParent()
    info["parent"] = parent.GetName() if parent is not None and hasattr(parent, "GetName") else None
    linked = obj.GetLinkedObject(time)
    info["linked_object"] = linked.GetName() if linked is not None else None
    path = obj.GetPath(time)
    info["path"] = path.GetName() if path is not None else None
    for flag, method in (("visible", "IsVisible"), ("dummy", "IsDummy")):
        if hasattr(obj, method):
            info[flag] = getattr(obj, method)(time) if flag == "visible" else getattr(obj, method)()
    maximum, center, minimum = RLPy.RVector3(), RLPy.RVector3(), RLPy.RVector3()
    if obj.GetBounds(maximum, center, minimum) == RLPy.RStatus.Success:
        info["bounds"] = {"min": vec(minimum), "center": vec(center), "max": vec(maximum)}
    position, orientation = RLPy.RVector3(), RLPy.RVector3()
    if obj.GetPivot(position, orientation) == RLPy.RStatus.Success:
        info["pivot"] = {"position": vec(position), "rotation_degrees": {k: math.degrees(getattr(orientation, k)) for k in "xyz"}}
    return info


def _node_dict(node, depth):
    item = {"id": node.GetID(), "name": node.GetName()}
    if hasattr(node, "GetType"):
        item["type"] = rl_string(node.GetType())
    if depth > 0:
        # RINode (the scene root) has GetChildren; objects (RIAvatar, RIProp...) do not: use the scene search
        children = node.GetChildren() if hasattr(node, "GetChildren") else _find_any(node, None, False)
        item["children"] = [_node_dict(child, depth - 1) for child in children]
    return item


def get_scene_tree(args):
    """Scene hierarchy from the root node (or from `name`), `depth` levels deep."""
    depth = int(args.get("depth", 3))
    if args.get("name"):
        root = find_by_name(args["name"])
    else:
        root = RLPy.RScene.GetRootNode()
    return _node_dict(root, depth)


def select_object(args):
    if args.get("clear"):
        RLPy.RScene.ClearSelectObjects()
    names = list(args.get("names", []))
    if args.get("name"):
        names.append(args["name"])
    if not names:
        return {"status": "ok", "selected": []}
    objects = [find_by_name(name) for name in names]
    if len(objects) == 1:
        RLPy.RScene.SelectObject(objects[0])
    else:
        require_success(RLPy.RScene.SelectObjects(objects), "iClone could not select the objects")
    return {"status": "ok", "selected": [obj.GetName() for obj in objects]}


def set_visibility(args):
    obj = find_by_name(args["name"])
    visible = args["visible"]
    if args.get("keyed", True):
        require_success(obj.SetVisible(RLPy.RGlobal.GetTime(), visible), "iClone could not change visibility")
    elif visible:
        RLPy.RScene.Show(obj)
    else:
        RLPy.RScene.Hide(obj)
    return {"status": "ok", "name": obj.GetName(), "visible": visible, "keyed": args.get("keyed", True)}


def delete_object(args):
    require_confirm(args, "DELETE_OBJECT")
    obj = find_by_name(args["name"])
    require_success(RLPy.RScene.RemoveObject(obj), "iClone could not remove object")
    return {"status": "ok", "name": args["name"]}


def clone_object(args):
    source = find_by_name(args["name"])
    if source.GetType() == RLPy.EObjectType_Camera:
        # Live check 2026-12-12: Clone() returns None for the Preview Camera and for menu-made cameras alike.
        raise ValueError("iClone 8.77 cannot clone cameras: use create_camera (Create > Camera menu, at the current view)")
    clone = source.Clone()
    if clone is None:
        raise RuntimeError("iClone could not clone object")
    if args.get("new_name"):
        clone.SetName(args["new_name"])
    return _object_summary(clone)


def rename_object(args):
    obj = find_by_name(args["name"])
    obj.SetName(args["new_name"])
    return _object_summary(obj)


def link_object(args):
    obj = find_by_name(args["name"])
    target = find_by_name(args["target_name"])
    alignment = args.get("alignment", "position_and_rotation")
    if alignment not in _LINK_ALIGN:
        raise ValueError("Unsupported alignment: %s" % alignment)
    result = obj.LinkTo(target, getattr(RLPy, _LINK_ALIGN[alignment]), time_arg(args))
    require_success(result, "iClone could not link object")
    return {"status": "ok", "name": obj.GetName(), "target": target.GetName(), "alignment": alignment}


def unlink_object(args):
    obj = find_by_name(args["name"])
    time = time_arg(args)
    if args.get("remove_key_only"):
        require_success(obj.RemoveLinkKey(time), "iClone could not remove the link key (object not linked?)")
    else:
        require_success(obj.UnLink(time), "iClone could not unlink object")
    return {"status": "ok", "name": obj.GetName()}


def set_object_parent(args):
    """Parent an object under another object, or to the scene root with unparent=true (the root hides it from the name search)."""
    obj = find_by_name(args["name"])
    if args.get("parent_name"):
        parent = find_by_name(args["parent_name"])
    elif args.get("unparent") is True:
        parent = RLPy.RScene.GetRootNode()
    else:
        raise ValueError("parent_name is required (or unparent=true to move the object to the scene root)")
    info = RLPy.RAttachInfo()
    for field, key in (("InheritMove", "inherit_move"), ("InheritRotate", "inherit_rotate"), ("InheritScale", "inherit_scale")):
        if key in args:
            setattr(info, field, bool(args[key]))
    require_success(obj.SetParent(parent, info), "iClone could not change the parent")
    return {"status": "ok", "name": obj.GetName(), "parent": parent.GetName()}


def align_object(args):
    obj = find_by_name(args["name"])
    target = find_by_name(args["target_name"])
    axes = {
        "x": "EAlignAxis_X_AXIS",
        "y": "EAlignAxis_Y_AXIS",
        "z": "EAlignAxis_Z_AXIS",
        "rotation": "EAlignAxis_ROTATE_AXIZ",
    }
    axis = args.get("axis", "rotation")
    if axis not in axes:
        raise ValueError("Unsupported alignment axis: %s" % axis)
    require_success(obj.AlignTo(target, getattr(RLPy, axes[axis]), args.get("to_pivot", True)), "iClone could not align object")
    return {"status": "ok", "name": obj.GetName(), "target": target.GetName(), "axis": axis}


def set_static(args):
    obj = find_by_name(args["name"])
    result = obj.SetStatic(args["static"])
    if result is not None and result != RLPy.RStatus.Success:
        raise RuntimeError("iClone could not change static state")
    return {"status": "ok", "name": obj.GetName(), "static": args["static"]}


def update_object(args):
    """Refresh the transform control of an object or bone from its world transform, then update the scene."""
    obj = find_by_name(args["name"])
    if args.get("frame") is None:
        obj.Update()
    else:
        obj.Update(time_arg(args))
    return {"status": "ok", "name": obj.GetName()}


def scene_collection(args):
    """Create or delete a scene collection, or move objects into one."""
    action = args["action"]
    collection = args["collection"]
    if action == "create":
        require_success(RLPy.RScene.CreateCollection(collection), "iClone could not create the collection")
    elif action == "delete":
        require_confirm(args, "DELETE_COLLECTION")
        require_success(RLPy.RScene.DeleteCollection(collection), "iClone could not delete the collection")
    elif action == "move":
        names = args.get("names") or []
        if not names:
            raise ValueError("names is required for action move")
        objects = [find_by_name(name) for name in names]
        require_success(RLPy.RScene.MoveToCollection(objects, collection), "iClone could not move the objects")
    else:
        raise ValueError("Unsupported action: %s" % action)
    return {"status": "ok", "action": action, "collection": collection}


_NAME = {"type": "string", "description": "Object name."}
_FRAME = {"type": "integer", "minimum": 0, "description": "Frame index; default is the current time."}


def register(registry):
    def add(name, handler, description, properties, required=()):
        registry[name] = {"handler": handler, "main_thread": True, "description": description,
                          "inputSchema": {"type": "object", "properties": properties, "required": list(required)}}

    add("list_objects", list_objects,
        "List scene objects of one type, optionally filtered by exact name or by parent (children of an object).",
        {"type": {"type": "string", "enum": list(_TYPES) + list(_GETTERS), "description": "Object type; default object."},
         "name": {"type": "string", "description": "Only objects with this exact name."},
         "parent_name": {"type": "string", "description": "Only descendants of this object."},
         "all_levels": {"type": "boolean", "description": "With parent_name: include all descendants (default true)."}})
    add("get_selection", get_selection, "Return the objects currently selected in iClone.", {})
    add("get_object_info", get_object_info,
        "Describe one object by name or ID: type, parent, link, path, transforms, bounds, pivot, mesh names, visibility, static flag.",
        {"name": _NAME, "id": {"type": "string", "description": "Object ID (used instead of name)."}, "frame": _FRAME})
    add("get_scene_tree", get_scene_tree, "Return the scene hierarchy from the root node, or from one object, down to a depth.",
        {"name": {"type": "string", "description": "Start from this object instead of the root."},
         "depth": {"type": "integer", "minimum": 0, "description": "Levels below the start node (default 3)."}})
    add("select_object", select_object, "Select one or several objects by name; clear removes the current selection first.",
        {"name": _NAME, "names": {"type": "array", "items": {"type": "string"}}, "clear": {"type": "boolean"}})
    add("set_visibility", set_visibility,
        "Show or hide an object, as a visibility key at the current time (keyed, default) or immediately without a key.",
        {"name": _NAME, "visible": {"type": "boolean"}, "keyed": {"type": "boolean", "description": "Default true."}}, ["name", "visible"])
    add("delete_object", delete_object, "Permanently remove an object from the scene. Destructive.",
        {"name": _NAME, "confirm": {"type": "string", "enum": ["DELETE_OBJECT"]}}, ["name", "confirm"])
    add("clone_object", clone_object, "Clone a scene object, with an optional new name.",
        {"name": _NAME, "new_name": {"type": "string"}}, ["name"])
    add("rename_object", rename_object, "Rename a scene object.", {"name": _NAME, "new_name": {"type": "string"}}, ["name", "new_name"])
    add("link_object", link_object, "Link an object to a target object at a frame (default current time).",
        {"name": _NAME, "target_name": {"type": "string"},
         "alignment": {"type": "string", "enum": list(_LINK_ALIGN), "description": "Default position_and_rotation."}, "frame": _FRAME},
        ["name", "target_name"])
    add("unlink_object", unlink_object, "Unlink an object from its target at a frame, or only remove the link key there.",
        {"name": _NAME, "frame": _FRAME, "remove_key_only": {"type": "boolean"}}, ["name"])
    add("set_object_parent", set_object_parent,
        "Set the parent of an object (scene hierarchy, not a keyed link). Give parent_name, or unparent=true to move it to the scene root (the smoke run found the object no longer listed by name afterwards; undo_redo recovers it).",
        {"name": _NAME, "parent_name": {"type": "string"}, "unparent": {"type": "boolean"}, "inherit_move": {"type": "boolean"},
         "inherit_rotate": {"type": "boolean"}, "inherit_scale": {"type": "boolean"}}, ["name"])
    add("align_object", align_object, "Align an object to a target along an axis or its rotation.",
        {"name": _NAME, "target_name": {"type": "string"}, "axis": {"type": "string", "enum": ["x", "y", "z", "rotation"]},
         "to_pivot": {"type": "boolean"}}, ["name", "target_name"])
    add("set_static", set_static, "Turn the static state of an object on or off.",
        {"name": _NAME, "static": {"type": "boolean"}}, ["name", "static"])
    add("update_object", update_object,
        "Update the Transform control of an object or bone from its current world transform (at a frame, default current).",
        {"name": _NAME, "frame": _FRAME}, ["name"])
    add("scene_collection", scene_collection, "Create or delete a scene collection, or move objects into one (delete needs confirm).",
        {"action": {"type": "string", "enum": ["create", "delete", "move"]}, "collection": {"type": "string"},
         "names": {"type": "array", "items": {"type": "string"}, "description": "Objects to move (action move)."},
         "confirm": {"type": "string", "enum": ["DELETE_COLLECTION"]}}, ["action", "collection"])
