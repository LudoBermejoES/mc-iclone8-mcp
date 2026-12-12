"""Content Manager search (RApplication) and content id lookups."""
import os

import RLPy

from tools.rl_util import enum_names, enum_value


def _category(category):
    return {"id": category.nCategoryID, "name": str(category.strDisplayName), "filter_type": category.nFilterType, "node_type": category.nNodeType, "catalog_group_id": category.nCatalogGroupID}


def _category_tree(category, depth):
    node = _category(category)
    if depth > 0:
        node["children"] = [_category_tree(c, depth - 1) for c in category.GetChildren()]
    return node


def _results():
    return [{
        "index": r.nIndex, "content_id": str(r.strContentID), "name": str(r.strDisplayName), "thumbnail_url": str(r.strThumbnailUrl),
        "is_pack": r.bIsPack, "installed": r.bIsInstalled, "purchased": r.bIsPurchased, "triable": r.bIsContentTriable, "expired": r.bIsExpired,
    } for r in RLPy.RApplication.GetSearchResultSnapshot()]


def _set_context(args):
    if args.get("mode"):
        RLPy.RApplication.SetSearchContext(
            enum_value("EContentManagerSearchMode", args["mode"]),
            enum_value("EContentManagerSearchMainTab", args.get("main_tab", "AIStudio")),
            enum_value("EContentManagerSearchSubTab", args.get("sub_tab", "Item")))


def get_search_categories(args):
    _set_context(args)
    depth = int(args.get("depth", 1))
    return {"categories": [_category_tree(c, depth) for c in RLPy.RApplication.GetSearchCategories()]}


def search_content(args):
    """Search the Content Manager by text or by image and return one page of results."""
    if ("text" in args) == ("image_path" in args):
        raise ValueError("Give exactly one of text or image_path")
    _set_context(args)
    if "category_id" in args:
        match = _find_category(RLPy.RApplication.GetSearchCategories(), int(args["category_id"]))
        if match is None or not RLPy.RApplication.SetSearchCategory(match):
            raise ValueError("Search category not found or refused: %s" % args["category_id"])
    if "text" in args:
        RLPy.RApplication.ExecuteSearchByText(args["text"])
    else:
        if not os.path.isfile(args["image_path"]):
            raise FileNotFoundError("Image not found: %s" % args["image_path"])
        RLPy.RApplication.ExecuteSearchByImage(args["image_path"])
    finished = RLPy.RApplication.WaitForSearchFinish(int(args.get("timeout_ms", 10000)))
    if not finished:
        return {"status": "timeout", "message": "The search did not finish in time; call get_search_results later."}
    if "page" in args:
        RLPy.RApplication.SetSearchPage(int(args["page"]))
        RLPy.RApplication.WaitForSearchFinish(int(args.get("timeout_ms", 10000)))
    return get_search_results({})


def _find_category(categories, category_id):
    for category in categories:
        if category.nCategoryID == category_id:
            return category
        found = _find_category(category.GetChildren(), category_id)
        if found is not None:
            return found
    return None


def get_search_results(_args):
    info = RLPy.RApplication.GetSearchPaginationInfo()
    return {
        "status": "ok", "count": RLPy.RApplication.GetSearchResultCount(),
        "page": info.nPage, "page_size": info.nPageSize, "total": info.nTotal, "page_count": info.nPageCount,
        "results": _results(),
    }


def get_content_id(args):
    return {"path": args["path"], "content_id": str(RLPy.RApplication.GetContentId(args["path"]))}


def get_content_path(args):
    path = str(RLPy.RApplication.GetFilePathByContentID(args["content_id"]))
    return {"content_id": args["content_id"], "path": path or None, "exists": bool(path) and os.path.exists(path)}


def register(registry):
    ctx = {
        "mode": {"type": "string", "enum": enum_names("EContentManagerSearchMode"), "description": "Search mode; set it to (re)configure the search context."},
        "main_tab": {"type": "string", "enum": enum_names("EContentManagerSearchMainTab")},
        "sub_tab": {"type": "string", "enum": enum_names("EContentManagerSearchSubTab")},
    }

    def add(name, handler, description, properties, required=()):
        schema = {"type": "object", "properties": properties}
        if required:
            schema["required"] = list(required)
        registry[name] = {"handler": handler, "main_thread": True, "description": description, "inputSchema": schema}

    add("get_search_categories", get_search_categories, "List the Content Manager search categories as a tree.", dict(ctx, depth={"type": "integer", "minimum": 0}))
    add("search_content", search_content, "Search the Content Manager by text or by image and return one page of results.", dict(ctx, text={"type": "string"}, image_path={"type": "string"}, category_id={"type": "integer"}, page={"type": "integer", "minimum": 0}, timeout_ms={"type": "integer"}))
    add("get_search_results", get_search_results, "Return the current Content Manager search results and pagination.", {})
    add("get_content_id", get_content_id, "Return the content id of a content file path.", {"path": {"type": "string"}}, ["path"])
    add("get_content_path", get_content_path, "Return the local file path of a content id.", {"content_id": {"type": "string"}}, ["content_id"])
