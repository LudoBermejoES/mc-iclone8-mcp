---
name: iclone8-mcp
description: Expert workflow for controlling iClone 8 through the mc-iclone8-mcp Streamable HTTP server. Use when an agent must create or inspect scenes, props, avatars, materials, lights, cameras, animations, morphs, motions, imports, exports, or renders in iClone 8, or when it must turn a natural-language 3D request into a safe, verifiable MCP tool sequence.
---

# iClone 8 MCP expert

Use this skill to turn a 3D objective into a deliberate iClone 8 operation. The MCP server is local and must already be running at `http://127.0.0.1:8766/mcp`.

The same plugin also runs inside **Character Creator 4** and serves there on `http://127.0.0.1:8767/mcp` (`cc_port` in
`mcp_config.json`; `get_application_info.application` says which app answered). CC4 has the same RLPy surface. These
calls behave differently there:
- `load_fbx` as a Humanoid opens a modal "Select Characterize Profile" dialog: pass `characterize_dialog: "OK"`. The
  import can outlast the 120 s call timeout (71 s measured); if it does, poll `list_objects {"type": "avatar"}`.
- `create_camera` fails (it uses iClone's Create menu).
- The timeline has length 0.
Findings and the cast-import route are in the Dioramas repo, `docs/research/cc4-mcp.md`.

## Operating rules

1. Start with `ping_iclone`, `get_api_version`, and, when the task is complex, `get_project_info` and `get_timeline`.
2. Inspect before mutating: use `list_objects`, `get_selection`, capability tools, and material/morph queries before guessing names or indices.
3. Use exact object names, frame numbers, units, colors in RGB 0–1, and explicit camera names.
4. For destructive operations require confirmation in the user request and pass the exact confirmation token required by the tool.
5. Execute in small stages: create/import, configure, animate, camera, render. Verify each stage with a read tool.
6. Never claim that a render, animation, or color change succeeded without checking the resulting state.
7. Use a real scene camera for animation. The iClone Preview Camera cannot be transform-animated.
8. For humanoid movement, prefer native iClone skeletal motions over root-transform displacement.
9. Preserve each avatar's existing anchor position. Removing an animation must never become an unintended relocation.
10. Keep the MCP server local. Do not expose port 8766 externally or invent TCP/UDP device protocols.

## Tool selection map

The server exposes 275 tools. The full list, with arguments and the exact `confirm`
value of every destructive tool, is in [references/tools.md](references/tools.md)
(generated from the registry): read it, or grep it for a keyword, before choosing a
tool you have not used yet. In clients that defer MCP tools, search for the tool name
you found there.

| Task | Start with | Module |
| --- | --- | --- |
| Is iClone there, what version, where is content | `ping_iclone`, `get_application_info`, `get_content_roots`, `list_content_folders` | core, diagnostics |
| What is in the scene | `list_objects`, `get_scene_tree`, `get_object_info`, `get_selection` | scene |
| Select, hide, rename, parent, link, delete objects | `select_object`, `set_visibility`, `rename_object`, `set_object_parent`, `link_object`, `delete_object` | scene |
| Props, accessories, unit objects | `get_prop_info`, `set_prop`, `make_sub_prop`, `accessory_operation` | props |
| Mesh data and mesh tools (repair, UV atlas, subdivision, bake) | `get_mesh_info`, `get_mesh_geometry`, `mesh_analyze`, `mesh_repair`, `mesh_subdivision` | mesh |
| Particles, PopcornFX, physics | `get_particle_info`, `set_particle`, `get_physics`, `set_physics` | particles, physics |
| Paths (create, edit points, follow) | `create_path`, `edit_path_points`, `follow_path`, `set_path_follow_state` | path |
| Move/rotate/scale and their keys | `get_transform`, `set_transform`, `move_transform_key`, `set_transform_key_transition` | transform |
| Any animation control's keys, clips on the timeline | `get_control_keys`, `set_control_value`, `get_clip_details`, `set_clip_properties` | animation |
| Per-bone offsets on a motion clip (Edit Motion Layer) | `edit_motion_layer`, `clear_motion_layer`, key tools with `bone` | animation |
| Timeline, play range, time conversion, undo/redo | `get_timeline`, `set_timeline`, `set_timeline_range`, `convert_time`, `undo_redo` | timeline |
| Load, save, import, export (FBX, GLB, OBJ, USD, BVH, GoZ) | `load_object`, `load_motion`, `load_fbx`, `export_fbx`, `export_glb`, `export_usd`, `save_project` | project, file_io |
| Find content in the Content Manager | `get_search_categories`, `search_content`, `get_search_results` | content |
| Render image, sequence, video, audio, AI passes | `get_render_settings`, `set_render_settings`, `render_output` | render |
| Cameras, lens, DOF, active camera | `get_camera`, `set_camera`, `set_camera_dof`, `set_current_camera`, `set_camera_location` | camera |
| Lights, sky, IBL, ambient | `list_lights`, `get_light`, `set_light`, `get_environment`, `set_environment` | lights, environment |
| Materials, textures, shaders, texture bake | `get_materials`, `get_material_details`, `set_material_options`, `set_material_texture`, `bake_texture` | materials, bake |
| Avatars: info, parts, floor contact, conversion | `get_avatar_info`, `get_avatar_parts`, `set_floor_contact`, `convert_avatar` | avatar |
| Skeleton, body clips, HIK/IK, reach, look-at, shaping, cloth | `get_skeleton_info`, `edit_body_clips`, `set_hik_effector`, `add_reach_key`, `measure_reach`, `add_look_at_key`, `set_shaping_morph`, `set_cloth` | body |
| Morph weights and sliders | `list_morphs`, `set_morph_weight`, `create_morph_slider` | morphs |
| Face, expressions, visemes, lip-sync, TTS, facial profile | `get_face_info`, `add_expression_keys`, `load_vocal`, `text_to_viseme_data`, `add_viseme_key`, `get_facial_profile_info` | facial |
| Motion Director, Headshot | `get_motion_director_status`, `create_head_from_photo` | motion_director, headshot |
| Mocap devices (no hardware is touched without confirm) | `get_mocap_status`, `get_mocap_device`, `mocap_start` | mocap |
| Audio, images, video in the scene | `add_audio_to_object`, `load_media`, `get_image_info` | media |
| Labels in the viewport | `set_viewport_labels`, `clear_viewport_labels` | ui |
| Omniverse live sync and transfer | `omniverse_live_sync`, `omniverse_transfer_file` | omniverse |
| Building generator | `list_buildings`, `generate_building`, `building_floor`, `building_wall` | building |

## When a tool hangs: dialogs

Some iClone operations open a modal dialog (a bake prompt, FBX import settings, a missing
file). The tool that opened it does not return, and every other tool waits behind it.
`get_open_dialogs` and `answer_dialog` keep working while that happens: list the dialog,
report its title and text, and press `Cancel`/`No`/`Close`. Any other button (OK, Yes,
Bake) needs `confirm="ANSWER_DIALOG"` and the user's yes. Call `get_open_dialogs` whenever
a call takes more than about 20 seconds.
If `answer_dialog` cannot reach the dialog (it does not list it, or an old plugin is
loaded), use Windows UI Automation from outside: `scripts/answer_dialog.ps1 -List`, then
`-Match "<text>" -Button Cancel` (from WSL: `powershell.exe -NoProfile -ExecutionPolicy
Bypass -File "$(wslpath -w <repo>/scripts/answer_dialog.ps1)" ...`). Never take
screenshots of the whole screen to read a dialog.

### Edit Motion Layer: per-bone offsets on a motion clip (verified 2026-12-13, iClone 8.77)

- `edit_motion_layer` (name, clip_index, bone, frames, mode add|replace, transition): a bare frame is a zero anchor,
  `{frame, rotation_degrees {x,y,z}}` an offset (translation cm only on `RL_BoneRoot` and `CC_Base_Hip`). For a
  raise over a range: anchor, offset, offset, anchor, e.g. `[40, {"frame":70,"rotation_degrees":{"y":20}}, {"frame":130,"rotation_degrees":{"y":20}}, 160]`. Keys ease in/out by
  default ("none" transition = smooth); `transition: linear/step` changes the curve.
- Frames are clip frames at the project fps (60 by default; 30 fps export frame = frame/2 + 1 in bpy). Only checked on
  a clip that starts at scene frame 0.
- Bones: `get_skeleton_info` `animated_bones` (58, `CC_Base_*`); twist/share bones are refused (iClone drives them).
  The axes are the bone's layer channels (Euler XYZ): on Mannequin_Male's right upper arm, Y raises it sideways.
- Writing on top of existing layer keys needs `confirm: "EDIT_MOTION_LAYER"`. iClone's undo does NOT record these
  keys: revert with `clear_motion_layer` (all, or `start_frame`..`end_frame` inclusive; `CLEAR_MOTION_LAYER`).
- The key tools (`get_control_keys`, `get_control_value`, `set_control_value`, `set_control_key_value_at`,
  `set_control_key_transition`, `move_control_keys`, `remove_control_keys`) take `bone` + `clip_index` with
  `control` = a channel `Rotation/RotationX`..`Position/PositionZ` (degrees / cm); `control: "Layer"` in
  `get_control_keys` lists every channel. On layer channels single-key removal and transitions work (unlike PathPosition).
- Measured (UE5 flags, 30 fps FBX, bpy): +20 deg asked -> `upperarm_r` local rotation 20.0 deg over the range,
  < 0.04 deg outside the ramps; children follow (hand 17 cm); other bones < 0.07 deg except the iClone-driven
  `CC_Base_R_UpperarmTwist01/02` (9.7 deg, half the twist) and Unreal's `ik_hand_gun`/`ik_hand_l` (copy the hand).
  `edit_body_clips` flatten bakes the layer into the motion (same FBX) and empties the layer; clear restores the
  original (< 0.05 deg).

## Confirmation values

Destructive or long tools refuse to run without `confirm`. The value is exact and
listed per tool in references/tools.md (for example `DELETE_OBJECT`,
`OVERWRITE_FILE` when an output file exists, `RENDER_WITH_CURRENT_SETTINGS`,
`REPLACE_CURRENT_PROJECT`). Pass it only when the user asked for that destructive
action in this request; never to get past an error.

## Untested operations

Status after live smoke rounds 1-3 (2026-12-12, iClone 8.77): see the round 3 lists below.
Fixes are written offline against `RLPy.py` and are **not yet re-run**: read the state back
after each call.

Dangerous, keep behind the user's yes:

- `generate_building` crashed iClone (access violation) when called without a style. It
  now refuses unless `confirm="EXPERIMENTAL_MAY_CRASH_ICLONE"` and a complete style
  (name, unit sizes, wall files that exist). Save the project first; it is still unverified.
- Smoke round 4 crashes: reach and viseme key reads are fixed (round 5 below);
  `set_mocap_device_avatars` / `set_facial_look_at` refuse devices iClone no longer lists;
  `create_head_from_photo` / `import_head_from_obj` need `confirm="MAY_CRASH_ICLONE"` after saving.
- `optimize_float_keys` crashed iClone (round 2 on no keys, round 5 with the range past the last key);
  it now always refuses. Native key operations on empty or missing data can crash iClone instead of
  raising: read the control's keys (`get_control_keys`) before editing them.
- `convert_hair` and `convert_fbx_to_rlmotion` can open a modal dialog (missing AutoSkin
  `.rlHair` content; FBX Import Settings) that blocks the plugin until the user closes it.
  They need `confirm` (`MAY_OPEN_DIALOG`, `OPENS_IMPORT_DIALOG`).
- `load_object` on an OBJ with several groups/materials opens "This object contains N meshes. Would you like
  to break up the meshes into sub-props?" (Yes/No), which blocks the plugin: answer it with `answer_dialog`.
  Yes splits it into a parent prop with one sub-prop per mesh (verified), and `load_object` then reports
  "iClone did not return the loaded object"; No keeps one prop with N meshes.
- `load_object` on an `.iLight` file replaces every light in the scene (confirm
  `REPLACE_ALL_LIGHTS`). `set_object_parent` without `parent_name` used to move the object
  under the scene root, where name search no longer found it; it now needs `unparent=true`.
- Never run from the smoke: `convert_avatar`, `replace_avatar_mesh`, `characterize_avatar`,
  `bake_*`, `text_to_speech`, `mocap_start`, `omniverse_*`, `render_*`, `save_project`,
  `load_project`, `clear_scene_animations`, `replace_prop_mesh`: still unverified.

Verified by the smoke run (answers matched the scene): the read tools, primitives,
transforms and keys, `set_timeline` (frame/seconds/ms), materials colour/texture/UV,
`mesh_operation` (delete_faces), `mesh_preview` (create/style/visible/destroy), path
create/set/remove, `edit_body_clips` break/merge/mirror, shader and two-sided options,
`merge_material_uv`, `read_material_image`, `physics_weight_map` save.

Fixed offline, to re-run: `RTime` values (`ms_time`, `time_ms`: RTime() takes no argument and its
unit is a tick, so every `*_ms` field is converted through `RTick`), SWIG `std::pair`/list
out-values (`mesh_analyze`, `mesh_bake` precheck, `get_morph_weight`), `GetPivot` out
vectors (`get_object_info`, `set_prop`; the pivot orientation is an Euler vector, read as
radians: unverified), `RQuaternion.FromRotationMatrix` (`set_transform`, `set_path_offset`,
`set_camera_transform`), `get_viseme_keys`, `list_objects` default type, `get_scene_tree` on
an object, `make_sub_prop` (now lists `new_props`), `export_glb` (fails when the file is not a
real GLB), `save_ibl_image` (moves the `.rlPreviewImage` to the requested path), material
values (0 to 100, iClone's own scale), `set_material_options` sRGB vectors, `list_content_*`
(template-relative `$/` folders), `timecode` (own HH:MM:SS:FF parser), `set_light` (checks
every setting before applying any), `mesh_preview` update, `mocap_add_device` (the device
reference is kept alive), `edit_body_clips` add (AddClip returns a clip, not a status).

Round 3 (2026-12-12, e179454; 94 tools in scope, stopped at a modal dialog). Verified ok:
`set_control_value`, `set_control_key_value_at`, `optimize_float_keys` (no crash; removed no
keys at error 0.01 on a 0-1 control), `edit_body_clips` (break/mirror/merge/add/delete),
`add_look_at_key`, `remove_look_at_key`, `set_clip_loop_count` (length doubles), `add_face_clip`,
`add_viseme_clip_with_data`, `set_material_value` (reads lag until the timeline moves),
`set_timeline`, `get_mocap_device`.

Fixed offline after round 3 (not re-run, round 4 must check each):

- Euler rotations (`set_transform`, `set_path_offset`, `set_camera_transform`,
  `edit_path_points`): the matrix is built from nine floats and the layout is chosen by a
  `ToEulerAngle` round trip (it raises near gimbal lock, pitch of 90 degrees).
- Reach keys and viseme keys: vectors are read by index (`items()`), not iterated
  (`remove_reach_key`, `get_hik_state` reach_keys, `get_viseme_keys`).
- `edit_path_points` insert_at judged by the point count; bare `{x,y,z}` points accepted,
  other point dicts refused. `evaluate_path` always raises (RIPath.Evaluate returns no point).
- `load_facial_profile` refuses when the avatar has face or viseme clips (modal bake dialog);
  `confirm=ACCEPT_BAKE_DIALOG` overrides.
- No-op reporting: `set_floor_contact` and `set_material_options` two_sided read back and add
  `warnings`; `set_timeline` reports clamping; `set_clip_loop_count` returns the value set.
- `copy_material` refuses other-object targets; `mocap_remove_device` by id drops the
  plugin-held device; `mocap_add_device` rejects duplicate ids; `add_face_clip` needs
  `interval_ms` > 0; `save_light_file` says which light lacks IES or a texture; `set_physics`
  errors explain the soft-cloth requirement; `add_viseme_clip` warns when no clip is at the
  requested frame; `create_camera` (new, loads an `.iCam`, untested).

Round 5 (2026-12-12, live probes against iClone 8.77; these supersede the older lists below):

- Cameras: `create_camera` with no path triggers iClone's Create > Camera > Linear/Orbit Camera menu (English UI)
  and gives a real, animatable camera at the current view; the previous camera stays current unless
  `activate=true`. Verified: create, `set_camera_transform`, `get_camera_capabilities`, switching back to the
  Preview Camera (name search now also scans `FindObjects`, which still lists it once it is not current).
  `clone_object` refuses cameras (Clone returns None for every camera).
- Key transitions exist only on Transform controls (`set_control_key_transition` verified, read back by
  `get_control_keys`). Float controls (PathPosition, the only one props expose) store none: the tool refuses,
  `get_control_keys` reads `transition: null`.
- Float keys are unsafe natively: `RemoveKey(time)` deletes every key and detaches the path, `RemoveKeyAt` /
  `RemoveKeys` do nothing, `OptimizeKeys` collapses to the first key whatever the error and range, and crashed
  iClone with the range past the last key. `optimize_float_keys` always refuses; `remove_control_keys` on a
  float control accepts only `all=true`.
- Refused with the reason (iClone returns Success and changes nothing): `set_floor_contact` contact values,
  `set_material_options` two_sided.
- `accessory_operation` transfer_skin_weight now reaches the cloth/accessory (from its avatar); iClone rejects
  every template name tried (Default, Pants, Skirt, Shoes, Gloves, Full Body...). `load_accessory_with_skin_weights`
  now accepts only an .obj (from Reallusion's wiki example; template default 'Default'); a box OBJ and an .iProp
  both failed, so whether it can work at all is unknown.
- Faces: `change_talking_style` works with iClone's preset file names (Type_Enunciating, Type_Mumbling,
  Speed_Fast, Global_100, AccuLip_AccuFace...; the enum lists them); "Enunciating" alone fails.
  `save_facial_profile` writes a .ccFacialProfile through `RFileIO.SaveFile` (AvatarPresetFacialProfile):
  SaveProfile fails for every path. The file has the same header as Reallusion's profiles; loading it back is
  untested. Viseme clips: ClipTimeToSceneTime answers 0 for every one, and clip indexes follow insertion, not
  time. `get_clip_details` scans the track and matches the clip by length; it gives `scene_start` only when every
  clip has its own length and they are not back to back, otherwise null with a note (a 4-clip test with equal
  lengths would have given a wrong start; the final rule is not re-run live).
- `add_viseme_clip` smooth: works inside any voice clip (empty or with audio), one smooth clip per voice clip; a
  second one makes iClone ask "The Smooth clips attached to the Voice clip will be removed" and fail with Yes or
  No. The tool answers No itself (`dialogs.auto_answer`) and says so; outside a voice clip it refuses.
- Bake precheck works with `channels` (e.g. ["Diffuse"]) and `target_material` (box -> ball: Proceed); both are
  now required (`precheck_bake_texture`, `mesh_bake`, `bake_texture`); channel lists go in as SWIG vectors.
- Refused with the reason found: `export_usd` export_selected (empty stage with a prop or an avatar selected),
  `export_glb` (8.77 has no GLB exporter), `export_gozmesh` without ZBrush's GoZ bridge (C:\Users\Public\Pixologic),
  `mesh_selection` setters (always fail, also after Convert to Edit Mode). `make_sub_prop` fails even on a
  2-mesh prop; splitting works at load time instead (see the dialog note above).
  `load_clothes_from_fbx` stays unverified: a cloth cannot be exported alone to make a test FBX.
- Key vectors (the r4 crashes): `vector[i]` is a reference into the vector and crashed once the vector was freed.
  `get_viseme_keys` now lists id, weight and time (copies; verified 2 keys at frames 900/918). Reach keys are read
  in place while the vector is alive: copying an RReachKey crashed iClone again (round 5), and the target object is
  not read. Verified: `get_hik_state` reach_keys (Target at 1000 ms / 200 ms, Release at 2000 ms) and
  `remove_reach_key` (one key gone, the other kept), no crash.
- Mocap: iClone's mocap manager drops a device added from Python as soon as the adding call returns
  (IsDeviceExist True inside it, False after, even with the reference held); inside that call AddAvatar works.
  So `mocap_add_device` warns, and `set_mocap_device_avatars` / `set_facial_look_at` / `get_mocap_device` say
  "not found" with that reason instead of touching a stale device. Devices from the Motion LIVE panel are untested.

Still broken or unknown (round 3 evidence):

- `set_floor_contact` and `set_material_options` two_sided: iClone accepts the call and changes
  nothing; the tools now only warn.
- `set_mocap_device_avatars` add and `set_facial_look_at`: devices made by `mocap_add_device`
  are not in iClone's mocap manager (`IsDeviceExist` False), so they cannot take avatars.
- `add_viseme_clip` smooth options, `change_talking_style` (no preset list in RLPy),
  `save_facial_profile`, `set_physics` on a non-soft material, `clone_object` of the Preview
  Camera, `export_gozmesh`, `control_motion_director` start, `set_texture_weight` scale,
  `get_material_image_color` (zeros), `set_std_material_srgb`, `mesh_selection` faces.
- Camera and particle write tools still had no target (no camera to write to; `Fog.iParticle`
  is not a PopcornFX object).

After a call, read the state back; if a tool raises, report the exact error and stop the
dependent steps.

## Reliable workflows

### Build a scene

1. Inspect the project and object list.
2. Create primitives or import assets with stable names.
3. Set transforms and materials.
4. Verify object names, locations, scales, and material values.
5. Save only when the user asks or confirms a save path.

### Animate an object

1. Read the timeline and choose explicit frames.
2. At each frame, call `set_timeline`, then `set_transform`.
3. Apply `set_transform_key_transition` where interpolation matters.
4. Read the timeline and inspect transforms at representative frames.
5. Play the range only after the keys are verified.

### Animate a humanoid naturally

Use this workflow for conversation, walking, gesturing, reacting, or idle
behavior. Do not simulate a person talking by moving the avatar root back and
forth.

1. Verify the target names with `list_objects` using `type: "avatar"`.
2. Inspect each avatar with `get_avatar_info` and `get_avatar_capabilities`.
   Require a skeleton and report the available face, viseme, morph, HIK, and
   physics components. The current MCP does not expose a dedicated Persona
   object query, so do not claim a Persona was found unless a future tool
   returns it explicitly.
3. Inspect existing clips with `get_animation_clips`. Preserve a useful clip
   when it already contains the requested behavior.
4. Search the installed iClone asset library for suitable native motions before
   inventing keys. Prefer these categories and examples:
   - conversation: `Base Motion\Talk\01_Talk.iMotion`, `02_Talk.iMotion`;
   - explanation: `01_Explain1.iMotion`, `01_Explain2.iMotion`,
     `01_Explain3.iMotion`;
   - disagreement/reaction: `02_Argue 1.iMotion`, `02_Argue 2.iMotion`;
   - subtle behavior: `Base Motion\Idle\01_Natural.iMotion`,
     `02_Natural.iMotion`, `01_Look Around.iMotion`.
5. Before changing animation, read and store each avatar's position and scale at
   the requested start frame. Treat these values as the immutable scene anchor.
6. If earlier experimentation created root transform keys that merely move the
   avatar, stop the timeline and clear those object-animation keys with
   `clear_transform_keys` and the required confirmation token. Immediately
   restore the stored anchor with `set_transform` at the start frame. Do not
   move the avatar to a new conversation point and do not clear the avatar's
   static placement.
7. Apply motions at the requested start frame. For iClone Motion Puppet preset
   files such as `Base Motion\Talk\*.iMotion`, select the avatar with
   `select_object` and load the file with `import_asset`; this reproduces the
   iClone Content Manager behavior and is the verified path for these presets.
   Use `load_motion` for externally loadable motion clips when it produces a
   visible result. Use different but compatible Talk/Explain motions for two
   speakers when available so they do not mirror each other mechanically.
8. Use `set_clip_speed` and `set_clip_loop_count` only after checking the clip
   duration and requested frame range. Do not assume that loop count 0 means
   infinite playback.
9. Verify the result with `get_animation_clips`, `get_transform` at the start
   frame, and `get_timeline`, then play the
   requested range. If only transform tools are available and no suitable
   motion file exists, clearly label root motion as a fallback, keep it subtle,
   and do not describe it as arm/hand/body gesture animation.

### Animate and film with a camera

1. Find a real camera with `list_objects` and check it with `get_camera_capabilities`.
2. Set the camera transform at several frames with `set_camera_transform`.
3. Aim it with `set_camera_look_at` toward the subject at the same frames.
4. Add focal and DOF keys only when requested; keep focus and range consistent with the subject.
5. Activate it with `set_current_camera`, verify it, then render only after explicit confirmation.

### Apply a visible color

1. Call `get_materials` to identify the correct material index.
2. Use `set_material_color` with normalized RGB values, for example red = `{"r":1,"g":0,"b":0}`.
3. Leave `override_diffuse_texture` enabled when a texture would hide the color.
4. Call `get_materials` again to verify the diffuse color.

### Avatar and facial work

1. Call `get_avatar_info` and `get_avatar_capabilities` first.
2. Use `get_skin_bones` and `get_animation_clips` for inspection.
3. Load a motion or adjust an existing clip; use speed and loop tools for playback changes.
4. For morphs, list names and meshes before reading or writing a weight.
5. Report unavailable components instead of fabricating support.

### Export a motion with Unreal (UE5 Mannequin) bone names (verified 2026-12-13, iClone 8.77)

- The flags that rename the skeleton: `export_fbx` with `options: ["RemoveAllMesh"]`, `options2: ["UnrealPreset",
  "ResetBoneScale", "UnrealEngine4BoneAxis", "RenameBoneRootToGameType", "UnrealIkBone"]`,
  `unreal_bone_structure: "UE5_BoneStructure"`, `export_motion: true`, `motion_range_frames: [0, <last>]`,
  `export_motion_fps: 30`.
  This gives `root`, `pelvis`, `spine_01..05`, `neck_01/02`, `head`, the arm, leg and finger names with the
  metacarpals, and the `ik_*` bones (3 MB for 4 s). The avatar here was the bundled `Mannequin_Male.ccAvatar`.
- `UnrealEngine4BoneAxis` is the flag that applies the UE5 profile's renames
  (`Program/Assets/Share/FbxConverter/UE5 Profile/RL_CC3_Plus.ini`). `UnrealPreset` + `UE5_BoneStructure` without it
  renamed nothing (101 `CC_Base_*` bones).
- Never add `RenameBoneOnStd` to it: it strips `CC_Base_` from the leftover bones too, so `CC_Base_Pelvis` becomes
  `Pelvis` next to the real `pelvis` (Unreal names are case-insensitive).
- Twist, toe, breast and facial bones keep their `CC_Base_*` names (Unreal skips them on import, with a warning).
- There is no UEFN choice in the API: `EUnrealBoneStructure` has only UE4 and UE5.
- Without `export_motion_fps` the export fps is the project's (60). `export_motion_fps: 30` sets
  `RExportFbxSetting.SetExportMotionFps(RLPy.RFps(30.0))`: 01_Talk (frames 0-233) gave a 30 fps FBX with 117 keys over
  3.87 s, against 234 keys at 60 fps over 3.88 s (bpy, 2026-12-13), and 2.2 MB instead of 3.0 MB.
- `root` carries motion (the hips' floor projection, up to 6 cm and a few degrees). `ZeroMotionRoot` did not change
  that.
- The clip keeps the avatar's proportions (pelvis 100.7 cm). The Dioramas side fixes both (`dioramas.iclone.fit`).

### A motion on a cast member's own avatar, straight into Unreal (verified 2026-12-13, Dioramas-yd7)

When the avatar is the cast member's own rig (Philip: CC4 import + our T-pose profile, `philip_cc4_tpose2_std.iAvatar`;
Dioramas repo docs/research/cc4-mcp.md "The direct route in Unreal"), no retarget is needed:
1. Author in iClone (motion, `edit_motion_layer`, `add_reach_key` with a prop `target`), then `export_fbx`
   `options2 ["UnrealPreset","UnrealIkBone"]`, `unreal_bone_structure "UE5_BoneStructure"`, `export_motion_fps 30`,
   `motion_range_frames [first,last]` (project frames, 60 fps). Mixamo names stay.
2. Unreal: anim-only FBX import onto the member's skeleton (roll 0). Bones are exact relative to `root`; the
   `RL_BoneRoot` motion above it is DROPPED (a reach lost 2-7 cm and 8-23 deg yaw: hand 5.5-9.6 cm off the prop).
3. `tools/iclone/cc4/root_track_bpy.py -- clip.fbx root.json` then `dioramas.iclone.root_from_json(anim, root.json)`.
   Measured: hand-to-prop 0.00 cm in Play = iClone's 0.00 (ramp frames within 0.01 cm).
- Axes: iClone (x, y, z) cm = Unreal (x, -y, z). A `create_primitive` Box's pivot is its bottom centre.
- A hand or foot joint against an object: `measure_reach`. Any other bone's world position: the exported FBX in bpy.
- Lip-sync exports only `V_*` viseme curves; an ARKit-morph cast face needs a V_* -> ARKit map (not done).
- Do not save the cast skeleton after the import (it goes dirty with the new curve names).
- **Make the avatar with the batch** (Dioramas-txm, whole Berlin cast in Dioramas-zej):
  `python3 tools/iclone/cc4/cast_to_cc4.py <short>` (Dioramas repo).
  - It runs CC4 end to end with our T-pose profile and a 10 deg arm raise: 8-12 min, 5-8 min on a warm CC4.
  - Without `--close`, CC4 stays open. The next run empties it with `load_project` of `Default.ccProject`, answering
    the 'save?' prompt No.
  - It also takes face-less `<short>_clean` bodies (tzippi, staub). For rigs CC4 does not recognise, such as staub's
    finger-less one, it falls back to CC4's stock `Mixamo_ChXXCharacter` map.
  - `--recharacterize <old.iAvatar> --arm-raise N` re-applies the profile in about 1 min.
  - Check each avatar with `tools/iclone/cc4/iclone_idle_check.py <short>`: about 25 s on an open iClone, which it
    resets with `DefProject.iProject`. It runs the `01_Natural` idle, takes window-only front/side grabs, and reads the
    Custom sliders in iClone and the hand clearance.
  - The raise depends on the build: coats and long skirts need 13 deg (oda, otto_n, Salvador-Aleph), a thin one 6 deg
    (shen).
- **Reach keys copy the target's rotation** (`rotation_active` defaults to true). An un-rotated box turns the hand palm
  up with the fingers pointing back. Pass `rotation_active: false` to keep the motion's wrist, or rotate the target
  (180 deg about X = palm down, fingers forward). The wrist joint, not the palm, lands on the target.
- Put reach targets outside the shoulder line. A box in front of the chest pulled the upper arm 2-3 cm into the torso.
- `export_fbx` needs `export_motion: true`: in a fresh iClone the file came out without animation.
- Start a new scene for each avatar. Loading an avatar into a scene whose avatar had reach keys crashed iClone twice,
  and an avatar with the same name replaces the one in the scene.
- A saved `.iAvatar` reloaded with only 19-35 of its 51 ARKit Custom sliders. Re-import Custom and save again; the
  batch checks this itself.

### Check a contact and blend clips: `measure_reach`, `blend_after_ms` (verified 2026-12-25, iClone 8.77.6011)

- After every reach key, call `measure_reach` (effector, `target`, `start_frame`, `end_frame`) over the whole hold. `slip_cm`
  is how far the bone moves on the object, in the object's own axes: near 0 = held, even while both travel. `distance_cm`
  goes to the object's pivot, not its surface. Test: free hand 35-46 cm, pinned 0.00 with one 1.07 cm slip at frame 68
  (the arm fell short), offset (2,3,4) 5.39 cm. It does not see fingers, wrist angle or the mesh going inside: still look.
- Against the reach target itself it only says whether the arm is long enough (0.0 whenever it is). Out of range the wrist
  misses about 1 cm per extra cm; with `force_reach: true` it reads 0.0 because the hips and chest are dragged: look at the body.
- `get_hik_state` with `reach_keys` also lists `reach_offset_keys` (cm). There is always one at 0 ms.
- iClone cannot say which object a key points at: `RReachKey.GetTargetObject` closed iClone (2026-12-25). Pass the name.
- Clip blends on body clips: `transition_range_ms` blends in *before* the clip starts; `blend_after_ms` keeps the outgoing
  clip alive past its own end. The other two `SetTransitionData` times changed nothing.

### Fix sliding feet: `correct_foot_contacts` (verified 2026-12-13, iClone 8.77)

iClone's Motion Correction has no Python API; this tool rebuilds it from reach keys.
1. Dry run first (no `confirm`): it samples the foot bones per frame and returns the plants per foot (frame ranges,
   pin position, drift in cm). Defaults: `speed_cm_per_frame` 0.6, `height_tolerance_cm` 1.5 (cm, project frames),
   `transition_frames` 8, `reach_offset_frames` 8, `release_offset_frames` -8 (the pin starts 8 frames into the plant
   and ends 8 before it; offsets 0 with a 5-frame transition snapped the foot by up to +5.2 cm per 30 fps frame).
   Restrict `start_frame`/`end_frame` to the clip.
2. `confirm: "CORRECT_FOOT_CONTACTS"` writes, per plant, a `DummyController.iProp` print `MC_<avatar>_<Foot>_<n>`
   (with its six `Dummy_*` children) and a Target (force reach) + Release key pair. It re-samples and returns
   `after_drift_cm` and `residual_cm` per plant. On any failure it removes what it added.
3. Existing reach keys or `MC_` prints: pass `replace: "REPLACE_REACH_KEYS"` (removed before sampling). It removes
   EVERY reach key of the chosen feet and every `MC_<avatar>_` print, whatever the frame range, so keys made by hand
   go too. Lock keys are refused: they throw the foot.
4. Measured (defaults): in iClone the pinned foot moves 0.00 cm (`after_drift_cm`). The exported FBX (30 fps, bpy)
   keeps about 1 cm: the net drift per pinned window falls from 0.9-5.6 cm to 0.5-1.0 cm. The largest per-frame
   speed rise over the original is +0.6-0.9 cm/frame on 01_Basic Walk and +1.2-2.3 cm/frame on a walk. Plants
   shorter than about 22 frames are skipped after trimming. Check the FBX, not only the tool's numbers.
5. Limits: toes cannot be pinned (AddReachKey refuses LeftToe/RightToe). An in-place treadmill walk (the foot
   slides back at walking speed) must not be pinned. The threshold leaves it alone: a dry run on raw `Walk_M` found 0
   plants. Pin a walk only once its root travels.
6. Export each result to a new file name. `export_fbx` refuses an existing file unless given `OVERWRITE_FILE`, and
   Windows names are case-insensitive (`bB.fbx` is `bb.fbx`). Check the export's status before measuring: a refused export once left an older FBX to be measured.
7. Undo: delete the `MC_` prints (`delete_object`, children go with them), and remove the keys with
   `remove_reach_key`, or rerun with `replace`.

The GUI Motion Correction can be driven, but it is fragile.
- The route: select the avatar, open the timeline, real Win32 left then right click on the motion clip's item in
  `qtMainGraphicsView`, trigger "Motion Correction", then a real click on `qtCorrectToolButton`. It needs an OK on
  "will remove all reach keys" when keys exist.
- Qt-synthesised clicks do not select the clip.
- A panel opened with `show()` has no target. Correct then crashes iClone with a null read in ICTimelineUI.dll.
- It also keys the toes. It pins in-place treadmill slides, with jumps up to 11 cm per frame.
- Details: Dioramas docs/research/iclone8-animation.md, section 6b. There is no MCP tool for it. Prefer
  `correct_foot_contacts`.

## Prompt contract

Rewrite an underspecified user request into this internal structure before calling tools:

```text
OBJECTIVE: one observable final result
SCENE: objects/assets to create or use, with stable names
ANIMATION: frame range, preferred native motion files, clips, key frames only when needed, interpolation
CAMERA: real camera name, path, target, focal length, DOF, render view
MATERIALS: object, material index, RGB/texture/channel/value
OUTPUT: save path, export path, or render request
SAFETY: destructive actions requiring confirmation
VERIFICATION: readbacks that prove each requested result
```

If information is missing, infer only harmless defaults and state them. Ask for clarification when the missing value changes the scene materially, such as the asset path, target object, frame range, or render output path.

## Example prompt format

```text
Using mc-iclone8-mcp, create a small red sphere named Orbit_Sphere and a cube named Center_Cube.
Place the cube at (0, 0, 0), the sphere at (300, 0, 100), and animate the sphere on a vertical ellipse
from frame 0 to 1799 for three complete revolutions. Use the real camera Camera1, keep the sphere in
frame with smooth camera motion, activate Camera1, verify representative frames, and do not render yet.
Report every tool result and any limitation.
```

## Failure handling

- If `ping_iclone` fails, do not retry scene mutations; ask the user to load the plugin and start the server.
- If an object or camera is not found, list the scene and use the exact returned name.
- If a humanoid has no suitable native motion, do not fake conversation with large root translations; report the limitation and use only a subtle fallback if the user accepts it.
- If a camera transform is not animable, switch to a real scene camera and explain why.
- If a material color is not visible, inspect materials and override the diffuse texture.
- If a motion, texture, or FBX path fails, verify the path exists and report the iClone/API limitation.
- If a tool returns an API error, preserve the error text, stop the dependent sequence, and do not claim completion.
