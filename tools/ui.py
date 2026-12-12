import RLPy

from tools.common import require_success
from tools.objects import find_by_name


def set_viewport_labels(args):
    """Replace the viewport text labels of one owner id. Each label: text, and either object (anchored to its position) or position {x,y,z}."""
    style = RLPy.RViewportTextStyle()
    if "font_size" in args:
        style.SetFontSize(float(args["font_size"]))
    if "color" in args:
        c = args["color"]
        style.SetColor(RLPy.RColor(float(c.get("r", 1)), float(c.get("g", 1)), float(c.get("b", 1)), float(c.get("a", 1))))
    labels = RLPy.RViewportLabelVector()
    for item in args["labels"]:
        label = RLPy.RViewportLabel()
        label.SetText(item["text"])
        if item.get("object"):
            p = find_by_name(item["object"]).WorldTransform().T()
        else:
            p = item["position"]
            p = RLPy.RVector3(float(p["x"]), float(p["y"]), float(p["z"]))
        label.SetWorldAnchor(p)
        labels.append(label)
    require_success(RLPy.RUi.SetViewportLabels(args["owner_id"], labels, style), "iClone could not set the viewport labels")
    return {"owner_id": args["owner_id"], "count": len(args["labels"])}


def clear_viewport_labels(args):
    """Remove all viewport labels set under an owner id."""
    require_success(RLPy.RUi.ClearViewportLabels(args["owner_id"]), "iClone could not clear the viewport labels")
    return {"owner_id": args["owner_id"]}


def register(registry):
    registry["set_viewport_labels"] = {"handler": set_viewport_labels, "main_thread": True, "description": "Show text labels in the viewport (non-blocking), anchored to objects or world positions, under an owner id.", "inputSchema": {"type": "object", "properties": {"owner_id": {"type": "string"}, "labels": {"type": "array", "items": {"type": "object", "properties": {"text": {"type": "string"}, "object": {"type": "string"}, "position": {"type": "object", "properties": {"x": {"type": "number"}, "y": {"type": "number"}, "z": {"type": "number"}}}}, "required": ["text"]}}, "font_size": {"type": "number"}, "color": {"type": "object", "description": "r,g,b,a in 0-1."}}, "required": ["owner_id", "labels"]}}
    registry["clear_viewport_labels"] = {"handler": clear_viewport_labels, "main_thread": True, "description": "Remove the viewport labels of an owner id.", "inputSchema": {"type": "object", "properties": {"owner_id": {"type": "string"}}, "required": ["owner_id"]}}
