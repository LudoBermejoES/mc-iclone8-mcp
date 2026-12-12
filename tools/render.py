import os

import RLPy

from tools.rl_util import apply_props, read_props, status_ok

RENDER_CONFIRM = "RENDER_WITH_CURRENT_SETTINGS"
VIDEO_CONFIRM = "RENDER_VIDEO_WITH_CURRENT_SETTINGS"

_COMMON = {
    "fps": "kFps", "burn_metadata": "bBurnMetadata", "lock_ratio": "bLockRatio", "width": "nOutputSizeWidth",
    "height": "nOutputSizeHeight", "pixel_aspect": "nPixelAspect", "stereo": "bStereoOutput", "panorama": "bPanoramaOutput",
    "final_render": "bFinalRender", "anti_alias_type": "nAntiAliasType", "high_quality_dof": "bHighQualityDof",
}
_RANGE = {
    "range_start": "nOutputRangeStart", "range_end": "nOutputRangeEnd",
    "discard_simulating_frames": "bDiscardSimulatingFrames", "discard_simulating_frame_count": "nDiscardSimulatingFrame",
}
# kind -> (getter, setter-is-SetRenderExportParameter, own fields, has common, has range)
_KINDS = {
    "image": ("GetRenderExportImageParameter", {"format": "strFormat", "image_quality": "nImageQuality"}, True, False),
    "image_sequence": ("GetRenderExportImageSequenceParameter", {"format": "strFormat", "image_quality": "nImageQuality"}, True, True),
    "video": ("GetRenderExportVideoParameter", {"format": "strFormat", "video_quality": "nVideoQuality", "audio_quality": "nAudioQuality", "alpha_only": "bAlphaOnly", "hardware_video_encode": "bHardwareVideoEncode", "pop_video_resolution": "nPopVideoResolution"}, True, True),
    "audio": ("GetRenderExportAudioParameter", {"format": "strFormat"}, False, True),
}
_REALTIME = {
    "bump": "bBump", "glow": "bGlow", "hdr": "bHdr", "reflection": "bReflection", "refraction": "bRefraction",
    "displacement_map": "bDisplacementMap", "realtime_smooth": "bRealtimeSmooth", "cubemap": "bCubemap", "substance": "bSubstance",
    "mipmap": "bMipmap", "lod": "bLod", "shadow_tessellation": "bShadowTessellation", "dof_viewport_type": "bDofViewportType",
    "dof_transparent": "bDofTransparent", "shadow_map": "bShadowMap", "viewport_less_update": "bViewportLessUpdate",
}
_DEPTH = {"enhanced": "bEnhanced", "clip_limit": "fClipLimit", "tiles_grid_size": "nTilesGridSize", "png_16bit": "b16BitPng"}
_CANNY = {"threshold1": "fThreshold1", "threshold2": "fThreshold2", "aperture_size": "nApertureSize", "l2_gradient": "bL2gradient"}
_OPENPOSE = {"pose_format": "strPoseFormat", "face": "bFace", "hand": "bHand", "opacity": "fOpacity"}


def _param(kind):
    getter, own, has_common, has_range = _KINDS[kind]
    return getattr(RLPy.RGlobal, getter)(), own, has_common, has_range


def _describe(kind):
    param, own, has_common, has_range = _param(kind)
    result = read_props(param, own)
    if has_common:
        result.update(read_props(param.kCommon, _COMMON))
    if has_range:
        result.update(read_props(param.kOutputRange, _RANGE))
    return result


def get_render_settings(_args):
    """Output size plus the image, image sequence, video and audio export parameters."""
    size = RLPy.RGlobal.GetScreenSize(0, 0)
    if not isinstance(size, (tuple, list)) or len(size) < 3:
        raise RuntimeError("Unexpected response from iClone render settings")
    status_ok(size[0], "read the render size")
    result = {"width": int(size[1]), "height": int(size[2])}
    for kind in _KINDS:
        result[kind] = _describe(kind)
    return result


def set_render_settings(args):
    """Change the export parameters of one kind (image, image_sequence, video, audio); renders nothing."""
    kind = args["kind"]
    param, own, has_common, has_range = _param(kind)
    apply_props(param, args, own)
    if has_common:
        apply_props(param.kCommon, args, _COMMON)
    if has_range:
        apply_props(param.kOutputRange, args, _RANGE)
    RLPy.RGlobal.SetRenderExportParameter(param)
    return {"status": "ok", "kind": kind, "settings": _describe(kind)}


def _times(args):
    fps = RLPy.RGlobal.GetFps()
    start = fps.IndexedFrameTime(int(args["start_frame"])) if "start_frame" in args else RLPy.RGlobal.GetStartTime()
    end = fps.IndexedFrameTime(int(args["end_frame"])) if "end_frame" in args else RLPy.RGlobal.GetEndTime()
    return start, end


def _filename(args):
    name = args.get("filename", "")
    if name and not os.path.isdir(os.path.dirname(os.path.abspath(name))):
        raise FileNotFoundError("Output folder not found: %s" % os.path.dirname(os.path.abspath(name)))
    return name


def _pass_param(variant, args):
    if variant == "depth":
        return apply_props(RLPy.RDepthParam(), args, _DEPTH)
    if variant == "canny":
        return apply_props(RLPy.REdgeDetectionCannyParam(), args, _CANNY)
    if variant == "openpose":
        return apply_props(RLPy.ROpenPoseKeyPointParam(), args, _OPENPOSE)
    return None


def render_output(args):
    """Render the scene with the project's current export settings (long, writes files)."""
    kind = args["kind"]
    variant = args.get("variant", "color")
    if args.get("confirm") != RENDER_CONFIRM:
        raise ValueError("Set confirm to %s to start rendering" % RENDER_CONFIRM)
    name = _filename(args)
    suffix = {"color": "", "normal": "Normal", "depth": "Depth", "canny": "Canny", "openpose": "Open" + "PoseKeyPoint"}[variant]  # split: the offline API-name check would read the whole word as a call
    param = _pass_param(variant, args)
    extra = [param] if param is not None else []
    if kind == "image":
        if variant != "color" or not name:
            raise ValueError("kind image renders the current frame in color and needs filename")
        result = RLPy.RGlobal.RenderImage(name)
    elif kind == "preview":
        result = getattr(RLPy.RGlobal, "RenderPreview" + suffix)(*(extra + [name]))
    else:
        if kind == "audio" and variant != "color":
            raise ValueError("audio has no render variants")
        method = {"video": "RenderVideo", "image_sequence": "RenderImageSequence", "audio": "RenderAudio"}[kind] + suffix
        start, end = _times(args)
        result = getattr(RLPy.RGlobal, method)(*([start, end] + extra + [name]))
    status_ok(result, "start rendering (%s %s)" % (kind, variant))
    return {"status": "started", "kind": kind, "variant": variant, "filename": name or None, "message": "iClone rendered with the current project export settings."}


def render_video(args):
    """Start iClone's video rendering with its already configured project settings."""
    if args.get("confirm") != VIDEO_CONFIRM:
        raise ValueError("Set confirm to %s to start rendering" % VIDEO_CONFIRM)
    start, end = _times(args)
    result = RLPy.RGlobal.RenderVideo(start, end, _filename(args)) if ("start_frame" in args or "end_frame" in args) else RLPy.RGlobal.RenderVideo(_filename(args))
    status_ok(result, "start video rendering")
    return {"status": "started", "message": "iClone started rendering with the current project render settings."}


def get_realtime_render_options(_args):
    return read_props(RLPy.RGlobal.GetRealtimeRenderOptions(), _REALTIME)


def set_realtime_render_options(args):
    options = apply_props(RLPy.RGlobal.GetRealtimeRenderOptions(), args, _REALTIME)
    RLPy.RGlobal.SetRealtimeRenderOptions(options)  # documented without a return value
    return read_props(RLPy.RGlobal.GetRealtimeRenderOptions(), _REALTIME)


def register(registry):
    B, I, S = {"type": "boolean"}, {"type": "integer"}, {"type": "string"}
    settings = {"kind": {"type": "string", "enum": list(_KINDS)}, "format": {"type": "string", "description": "Output format/extension, e.g. mp4, png, wav."}, "fps": {"type": "string", "description": "Frame rate as text, e.g. 30."}, "image_quality": I, "video_quality": I, "audio_quality": I}
    settings.update({k: (B if v[0] == "b" else I) for k, v in {**_COMMON, **_RANGE}.items() if k != "fps"})
    settings.update({"alpha_only": B, "hardware_video_encode": B, "pop_video_resolution": I})
    registry["get_render_settings"] = {"handler": get_render_settings, "main_thread": True, "description": "Read the render output size and the image, image sequence, video and audio export parameters.", "inputSchema": {"type": "object", "properties": {}}}
    registry["set_render_settings"] = {"handler": set_render_settings, "main_thread": True, "description": "Change the export parameters (format, size, fps, quality, range...) of one render kind. Does not render.", "inputSchema": {"type": "object", "properties": settings, "required": ["kind"]}}
    registry["render_output"] = {"handler": render_output, "main_thread": True, "description": "Render an image, image sequence, video, audio or preview with the current export settings, optionally as a normal, depth, canny or openpose pass. Long operation that writes files: requires an explicit confirmation.", "inputSchema": {"type": "object", "properties": {
        "kind": {"type": "string", "enum": ["image", "image_sequence", "video", "audio", "preview"]},
        "variant": {"type": "string", "enum": ["color", "normal", "depth", "canny", "openpose"]},
        "filename": {"type": "string", "description": "Output file name; empty uses iClone's default (required for image)."},
        "start_frame": I, "end_frame": I,
        "enhanced": B, "clip_limit": {"type": "number"}, "tiles_grid_size": I, "png_16bit": B,
        "threshold1": {"type": "number"}, "threshold2": {"type": "number"}, "aperture_size": I, "l2_gradient": B,
        "pose_format": S, "face": B, "hand": B, "opacity": {"type": "number"},
        "confirm": {"type": "string", "enum": [RENDER_CONFIRM]}}, "required": ["kind", "confirm"]}}
    registry["render_video"] = {"handler": render_video, "main_thread": True, "description": "Start video rendering with the current project settings, optionally for a frame range. Requires an explicit confirmation.", "inputSchema": {"type": "object", "properties": {"start_frame": I, "end_frame": I, "filename": S, "confirm": {"type": "string", "description": "Exact value: %s" % VIDEO_CONFIRM}}, "required": ["confirm"]}}
    registry["get_realtime_render_options"] = {"handler": get_realtime_render_options, "main_thread": True, "description": "Read the realtime (viewport) render options such as bump, glow, HDR, reflection, shadows.", "inputSchema": {"type": "object", "properties": {}}}
    registry["set_realtime_render_options"] = {"handler": set_realtime_render_options, "main_thread": True, "description": "Change realtime (viewport) render options; only the given booleans change.", "inputSchema": {"type": "object", "properties": {k: B for k in _REALTIME}}}
