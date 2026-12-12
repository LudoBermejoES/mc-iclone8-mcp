"""Mesh geometry (RIMesh), mesh utilities (RMeshTool: analyse, repair, UV atlas, projection, baking, previews), subdivision."""
import RLPy
from tools.objects import find_by_name
from tools.common import rl_string, require_success
from tools.scene_util import check_file, check_parent_dir, pair, require_confirm, vec


def _enum_map(prefix):
    return {n[len(prefix):].lower(): getattr(RLPy, n) for n in dir(RLPy) if n.startswith(prefix)}


_NORMAL_SPACE = _enum_map("EBakeNormalSpace_")
_NORMAL_MODE = _enum_map("EBakeNormalMode_")
_PROJECTION_MODE = _enum_map("EMeshProjectionMode_")
_UV_QUALITY = _enum_map("EUvatlasQuality_")
_REPLACE_UP = _enum_map("EReplaceMeshOption_")


def _mesh(args):
    obj = find_by_name(args["name"])
    meshes = list(obj.GetMeshes())
    wanted = args.get("mesh_name")
    if wanted is None:
        if len(meshes) != 1:
            raise ValueError("%s has %d meshes; pass mesh_name (one of %s)" % (obj.GetName(), len(meshes), [m.GetName() for m in meshes]))
        return obj, meshes[0]
    for mesh in meshes:
        if mesh.GetName() == wanted:
            return obj, mesh
    raise ValueError("Mesh not found: %s" % wanted)


def _fields(value):
    """Public int/float/bool fields of a SWIG value class as a dict."""
    return {k: getattr(value, k) for k in dir(value) if not k.startswith("_") and k not in ("this", "thisown")
            and isinstance(getattr(value, k), (int, float, bool))}


def get_mesh_info(args):
    """List an object's meshes with counts, standard materials and selection sizes."""
    obj = find_by_name(args["name"])
    result = []
    for mesh in obj.GetMeshes(bool(args.get("all", True))):
        if args.get("mesh_name") and mesh.GetName() != args["mesh_name"]:
            continue
        result.append({
            "name": mesh.GetName(), "id": mesh.GetID(),
            "vertices": mesh.GetVerticesCount(), "faces": mesh.GetFacesCount(),
            "std_materials": [m.GetName() for m in mesh.GetStdMaterials()],
            "selected_faces": len(mesh.GetSelectedFaceIndices()), "selected_vertices": len(mesh.GetSelectedVertexIndices()),
        })
    return {"object": obj.GetName(), "meshes": result}


def get_mesh_geometry(args):
    """Vertices and faces of one mesh, paged (offset, limit); world=true gives world-space vertices."""
    obj, mesh = _mesh(args)
    world = bool(args.get("world", False))
    limit = int(args.get("limit", 500))
    offset = int(args.get("offset", 0))
    vertex_count, face_count = mesh.GetVerticesCount(), mesh.GetFacesCount()
    vertices = [vec(mesh.GetVertex(i, world)) for i in range(offset, min(vertex_count, offset + limit))]
    faces = [list(mesh.GetFace(i)) for i in range(offset, min(face_count, offset + limit))] if args.get("include_faces", True) else []
    return {"object": obj.GetName(), "mesh": mesh.GetName(), "vertex_count": vertex_count, "face_count": face_count,
            "offset": offset, "world": world, "vertices": vertices, "faces": faces}


def set_mesh_vertices(args):
    """Overwrite all vertex positions of a mesh in world space (list length must equal the vertex count)."""
    require_confirm(args, "SET_VERTICES")
    obj, mesh = _mesh(args)
    points = args["vertices"]
    if len(points) != mesh.GetVerticesCount():
        raise ValueError("Expected %d vertices, got %d" % (mesh.GetVerticesCount(), len(points)))
    vector = RLPy.Vector3fVector()
    for p in points:
        vector.push_back(RLPy.RVector3(p["x"], p["y"], p["z"]))
    require_success(mesh.SetWorldVertices(vector), "iClone could not set the vertices")
    return {"status": "ok", "mesh": mesh.GetName(), "vertices": len(points)}


def mesh_selection(args):
    """Read or replace the selected face and/or vertex indices of a mesh."""
    obj, mesh = _mesh(args)
    if "faces" in args or "vertices" in args:
        # Live check 2026-12-12: SetSelectedFaceIndices/SetSelectedVertexIndices fail on a selected ball, also after
        # Modify > Convert to Edit Mode; selection works only inside iClone's interactive mesh editing.
        raise ValueError("Setting the face or vertex selection is not supported by iClone 8.77's Python API (it always fails); this tool only reads it")
    return {"mesh": mesh.GetName(), "faces": list(mesh.GetSelectedFaceIndices()), "vertices": list(mesh.GetSelectedVertexIndices())}


def mesh_operation(args):
    """Mesh edits: delete_faces, delete_mesh, convert_to_accessory, replace_mesh (OBJ/FBX). Destructive ones need confirm."""
    obj, mesh = _mesh(args)
    op = args["operation"]
    if op == "convert_to_accessory":
        result = mesh.ConvertToAccessory(bool(args.get("current_shape", True)))
        if result is None or (not hasattr(result, "GetName") and result != RLPy.RStatus.Success):
            raise RuntimeError("iClone could not convert the mesh to an accessory")
        return {"status": "ok", "operation": op, "mesh": mesh.GetName()}
    require_confirm(args, "EDIT_MESH")
    if op == "delete_faces":
        vector = RLPy.IntVector()
        for i in args["faces"]:
            vector.push_back(int(i))
        require_success(mesh.DeleteFaces(vector), "iClone could not delete the faces")
    elif op == "delete_mesh":
        require_success(obj.DeleteMesh(mesh), "iClone could not delete the mesh")
    elif op == "replace_mesh":
        check_file(args["path"], "Mesh file")
        axis = args.get("up_axis", "z")
        if axis not in ("y", "z"):
            raise ValueError("up_axis must be y or z")
        option = _REPLACE_UP[axis + "up"]
        require_success(mesh.ReplaceMesh(args["path"], option, bool(args.get("replace_uv", True)), bool(args.get("split_objects", False))),
                        "iClone could not replace the mesh")
    else:
        raise ValueError("Unsupported operation: %s" % op)
    return {"status": "ok", "operation": op, "mesh": mesh.GetName() if op != "delete_mesh" else args.get("mesh_name")}


def mesh_subdivision(args):
    """Read, or set (any of smooth_mesh, subdivision, realtime_level, final_render_level), an object's subdivision settings."""
    obj = find_by_name(args["name"])
    setting = RLPy.RGlobal.GetObjectSubdivisionSetting(obj)
    changed = False
    for key, field, cast in (("smooth_mesh", "bSmoothMesh", bool), ("subdivision", "bSubdivision", bool),
                             ("realtime_level", "uRealTimeLevel", int), ("final_render_level", "uFinalRenderLevel", int)):
        if key in args:
            setattr(setting, field, cast(args[key]))
            changed = True
    if changed:
        require_success(RLPy.RGlobal.SetObjectSubdivisionSetting(obj, setting), "iClone could not set the subdivision")
    return {"name": obj.GetName(), "smooth_mesh": setting.bSmoothMesh, "subdivision": setting.bSubdivision,
            "realtime_level": setting.uRealTimeLevel, "final_render_level": setting.uFinalRenderLevel}


def mesh_analyze(args):
    """Analyse an OBJ file: mesh_info (topology) or uv_info (UV validity)."""
    path = check_file(args["path"], "OBJ file")
    if args["operation"] == "mesh_info":
        result = RLPy.RMeshTool.ComputeMeshInfo(path)
    elif args["operation"] == "uv_info":
        result = RLPy.RMeshTool.InspectObjUv(path)
    else:
        raise ValueError("operation must be mesh_info or uv_info")
    status, info = pair(result)
    require_success(status, "iClone could not analyse the OBJ")
    return {"path": path, "operation": args["operation"], "info": _fields(info)}


def mesh_repair(args):
    """OBJ-to-OBJ tools: basic_repair, fix_non_manifold, project_to_high_poly (high_path), uvatlas. Writes output_path."""
    op = args["operation"]
    source, output = check_file(args["path"], "Input OBJ"), check_parent_dir(args["output_path"])
    if _exists(output):
        require_confirm(args, "WRITE_FILE")
    report = args.get("report_path", "")
    if report:
        check_parent_dir(report)
    if op == "basic_repair":
        status = RLPy.RMeshTool.RunBasicRepair(source, output, report)
    elif op == "fix_non_manifold":
        status = RLPy.RMeshTool.RunFixNonManifoldPoly(source, output, report)
    elif op == "project_to_high_poly":
        option = RLPy.RMeshProjectionOption()
        for key, field in (("max_distance", "MaxDistance"), ("normal_angle", "NormalAngle"), ("max_hit_tests", "MaxHitTests"), ("iterations", "Iterations")):
            if key in args:
                setattr(option, field, args[key])
        if "mode" in args:
            option.Mode = _PROJECTION_MODE[args["mode"]]
        status = RLPy.RMeshTool.ProjectToHighPoly(source, check_file(args["high_path"], "High-poly OBJ"), output, option)
    elif op == "uvatlas":
        option = RLPy.RUvatlasOption()
        for key, field in (("max_stretch", "MaxStretch"), ("gutter_width", "GutterWidth"), ("width", "Width"), ("height", "Height"),
                           ("preserve_polygons", "PreservePolygons")):
            if key in args:
                setattr(option, field, args[key])
        if "quality" in args:
            option.Quality = _UV_QUALITY[args["quality"]]
        status = RLPy.RMeshTool.Uvatlas(source, output, option)
    else:
        raise ValueError("Unsupported operation: %s" % op)
    require_success(status, "iClone mesh tool %s failed" % op)
    return {"status": "ok", "operation": op, "output_path": output}


def _exists(path):
    import os
    return os.path.exists(path)


def _bake_option(args):
    option = RLPy.RBakeTextureOption()
    for key, field in (("output_size", "uOutputSize"), ("bias_distance", "fBiasDist"), ("target_material", "strTargetMaterial"),
                       ("body_mesh_name", "strBodyMeshName"), ("use_cage", "bUseCage"), ("cage_offset", "fCageOffset")):
        if key in args:
            setattr(option, field, args[key])
    for key, field in (("channels", "kChannels"), ("extend_channels", "kExtendChannels")):
        if key in args:
            vector = RLPy.WStringVector()
            for item in args[key]:
                vector.push_back(item)
            setattr(option, field, vector)
    if "default_color" in args:
        vector = RLPy.FloatVector()
        for item in args["default_color"]:
            vector.push_back(float(item))
        option.kDefaultColor = vector
    if "normal_space" in args:
        option.eNormalSpace = _NORMAL_SPACE[args["normal_space"]]
    if "normal_mode" in args:
        option.eNormalMode = _NORMAL_MODE[args["normal_mode"]]
    return option


def mesh_bake(args):
    """Texture baking from a source object onto a destination object: precheck (read-only), bake, bake_per_channel, bake_from_folder."""
    op = args["operation"]
    if op == "bake_from_folder":
        require_confirm(args, "BAKE_TEXTURE")
        option = _bake_option(args)
        status = RLPy.RMeshTool.BakeTextureFromFolder(args["folder"], args["target_material"], option.kChannels, int(args["output_size"]),
                                                      args.get("body_mesh_name", "default"), option.kDefaultColor,
                                                      float(args.get("bias_distance", 0.001)), option.kExtendChannels)
        require_success(status, "iClone could not bake from the folder")
        return {"status": "ok", "operation": op}
    from tools.bake import require_bake_target
    require_bake_target(args)
    source, destination = find_by_name(args["source"]), find_by_name(args["destination"])
    option = _bake_option(args)
    if op == "precheck":
        result = RLPy.RMeshTool.PrecheckBakeTexture(source, destination, option)
        status, check = pair(result)
        require_success(status, "iClone could not precheck the bake")
        decisions = _enum_map("EBakeTexturePrecheckDecision_")
        decision = next((k for k, v in decisions.items() if v == check.eDecision), rl_string(check.eDecision))
        return {"decision": decision, "has_source_normal": check.bHasSourceNormal, "has_source_bump": check.bHasSourceBump,
                "warnings": check.uWarnings}
    require_confirm(args, "BAKE_TEXTURE")
    if op == "bake":
        require_success(RLPy.RMeshTool.BakeTexture(source, destination, option), "iClone could not bake the texture")
    elif op == "bake_per_channel":
        require_success(RLPy.RMeshTool.BakeTexturePerChannel(source, destination, option), "iClone could not bake the channels")
    else:
        raise ValueError("Unsupported operation: %s" % op)
    return {"status": "ok", "operation": op, "source": source.GetName(), "destination": destination.GetName()}


def mesh_preview(args):
    """Renderer-only transient mesh preview: create (offset along normals), update, set_visible, set_style, destroy."""
    op, preview = args["operation"], args["preview_name"]
    tool = RLPy.RMeshTool
    style = None
    if any(k in args for k in ("face_enabled", "face_color", "face_opacity", "wireframe_enabled", "wireframe_color")):
        style = RLPy.RTransientMeshPreviewVisualStyle()
        for key, field in (("face_enabled", "bFaceEnabled"), ("face_opacity", "fFaceOpacity"), ("wireframe_enabled", "bWireframeEnabled")):
            if key in args:
                setattr(style, field, args[key])
        for key, field in (("face_color", "kFaceColor"), ("wireframe_color", "kWireframeColor")):
            if key in args:
                c = args[key]
                setattr(style, field, RLPy.RRgb(c.get("r", 1), c.get("g", 1), c.get("b", 1)))
    if op == "create":
        option = RLPy.RTransientMeshPreviewOption()
        option.eOperation = RLPy.ETransientMeshGeometryOperation_VertexNormalOffset
        option.fOffset = float(args.get("offset", 0.0))
        if style is not None:
            option.kVisualStyle = style
        status = tool.CreateTransientMeshPreview(preview, find_by_name(args["name"]), option)
    elif op == "update":
        if "offset" not in args:
            raise ValueError("offset is required for update")
        status = tool.UpdateTransientMeshPreview(preview, float(args["offset"]))
    elif op == "set_visible":
        status = tool.SetTransientMeshPreviewVisible(preview, bool(args["visible"]))
    elif op == "set_style":
        if style is None:
            raise ValueError("Pass at least one style field")
        status = tool.SetTransientMeshPreviewVisualStyle(preview, style)
    elif op == "destroy":
        status = tool.DestroyTransientMeshPreview(preview)
    else:
        raise ValueError("Unsupported operation: %s" % op)
    require_success(status, "iClone mesh preview %s failed" % op)
    return {"status": "ok", "operation": op, "preview_name": preview}


def register(registry):
    def add(name, handler, description, properties, required=()):
        registry[name] = {"handler": handler, "main_thread": True, "description": description,
                          "inputSchema": {"type": "object", "properties": properties, "required": list(required)}}

    name = {"type": "string", "description": "Object name."}
    mesh = {"type": "string", "description": "Mesh name (optional when the object has a single mesh)."}
    rgb = {"type": "object", "description": "Color {r,g,b} 0-1."}
    path = {"type": "string", "description": "Absolute file path."}
    add("get_mesh_info", get_mesh_info, "List an object's meshes: vertex/face counts, standard materials, selection sizes.",
        {"name": name, "mesh_name": mesh, "all": {"type": "boolean", "description": "Include all meshes (default true)."}}, ["name"])
    add("get_mesh_geometry", get_mesh_geometry, "Read vertices and faces of one mesh, paged by offset and limit (default 500).",
        {"name": name, "mesh_name": mesh, "world": {"type": "boolean"}, "offset": {"type": "integer", "minimum": 0},
         "limit": {"type": "integer", "minimum": 1}, "include_faces": {"type": "boolean"}}, ["name"])
    add("set_mesh_vertices", set_mesh_vertices, "Overwrite all world-space vertex positions of a mesh. Destructive.",
        {"name": name, "mesh_name": mesh, "vertices": {"type": "array", "items": {"type": "object"}},
         "confirm": {"type": "string", "enum": ["SET_VERTICES"]}}, ["name", "vertices", "confirm"])
    add("mesh_selection", mesh_selection, "Read the selected face/vertex indices of a mesh. Setting them is refused: iClone 8.77's Python setters always fail.",
        {"name": name, "mesh_name": mesh, "faces": {"type": "array", "items": {"type": "integer"}},
         "vertices": {"type": "array", "items": {"type": "integer"}}}, ["name"])
    add("mesh_operation", mesh_operation,
        "Mesh edits: convert_to_accessory, or (confirm EDIT_MESH) delete_faces (faces), delete_mesh, replace_mesh (path, up_axis y|z, replace_uv, split_objects).",
        {"name": name, "mesh_name": mesh, "operation": {"type": "string", "enum": ["convert_to_accessory", "delete_faces", "delete_mesh", "replace_mesh"]},
         "current_shape": {"type": "boolean"}, "faces": {"type": "array", "items": {"type": "integer"}}, "path": path,
         "up_axis": {"type": "string", "enum": ["y", "z"]}, "replace_uv": {"type": "boolean"}, "split_objects": {"type": "boolean"},
         "confirm": {"type": "string", "enum": ["EDIT_MESH"]}}, ["name", "operation"])
    add("mesh_subdivision", mesh_subdivision, "Read or set an object's subdivision settings (smooth_mesh, subdivision, realtime_level, final_render_level).",
        {"name": name, "smooth_mesh": {"type": "boolean"}, "subdivision": {"type": "boolean"},
         "realtime_level": {"type": "integer", "minimum": 0}, "final_render_level": {"type": "integer", "minimum": 0}}, ["name"])
    add("mesh_analyze", mesh_analyze, "Analyse an OBJ file: mesh_info (topology counts, manifold) or uv_info (UV validity).",
        {"path": path, "operation": {"type": "string", "enum": ["mesh_info", "uv_info"]}}, ["path", "operation"])
    add("mesh_repair", mesh_repair,
        "OBJ-to-OBJ tools writing output_path: basic_repair, fix_non_manifold, project_to_high_poly (high_path, max_distance, normal_angle, max_hit_tests, iterations, mode) or uvatlas (quality, max_stretch, gutter_width, width, height, preserve_polygons). Existing output needs confirm WRITE_FILE.",
        {"operation": {"type": "string", "enum": ["basic_repair", "fix_non_manifold", "project_to_high_poly", "uvatlas"]},
         "path": path, "output_path": path, "report_path": path, "high_path": path, "confirm": {"type": "string", "enum": ["WRITE_FILE"]},
         "max_distance": {"type": "number"}, "normal_angle": {"type": "number"}, "max_hit_tests": {"type": "integer"}, "iterations": {"type": "integer"},
         "mode": {"type": "string", "enum": sorted(_PROJECTION_MODE)}, "quality": {"type": "string", "enum": sorted(_UV_QUALITY)},
         "max_stretch": {"type": "number"}, "gutter_width": {"type": "number"}, "width": {"type": "integer"}, "height": {"type": "integer"},
         "preserve_polygons": {"type": "boolean"}}, ["operation", "path", "output_path"])
    add("mesh_bake", mesh_bake,
        "Bake texture channels from a source object to a destination object (precheck is read-only; bake, bake_per_channel, bake_from_folder need confirm BAKE_TEXTURE).",
        {"operation": {"type": "string", "enum": ["precheck", "bake", "bake_per_channel", "bake_from_folder"]},
         "source": {"type": "string"}, "destination": {"type": "string"}, "folder": {"type": "string", "description": "Working folder (bake_from_folder)."},
         "channels": {"type": "array", "items": {"type": "string"}}, "extend_channels": {"type": "array", "items": {"type": "string"}},
         "output_size": {"type": "integer"}, "bias_distance": {"type": "number"}, "target_material": {"type": "string"},
         "body_mesh_name": {"type": "string"}, "default_color": {"type": "array", "items": {"type": "number"}},
         "normal_space": {"type": "string", "enum": sorted(_NORMAL_SPACE)}, "normal_mode": {"type": "string", "enum": sorted(_NORMAL_MODE)},
         "use_cage": {"type": "boolean"}, "cage_offset": {"type": "number"}, "confirm": {"type": "string", "enum": ["BAKE_TEXTURE"]}}, ["operation"])
    add("mesh_preview", mesh_preview, "Transient renderer-only mesh preview: create (name = target object, offset), update, set_visible, set_style, destroy.",
        {"operation": {"type": "string", "enum": ["create", "update", "set_visible", "set_style", "destroy"]}, "preview_name": {"type": "string"},
         "name": name, "offset": {"type": "number"}, "visible": {"type": "boolean"}, "face_enabled": {"type": "boolean"}, "face_color": rgb,
         "face_opacity": {"type": "number"}, "wireframe_enabled": {"type": "boolean"}, "wireframe_color": rgb}, ["operation", "preview_name"])
