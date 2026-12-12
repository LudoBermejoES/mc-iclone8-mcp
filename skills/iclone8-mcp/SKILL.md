---
name: iclone8-mcp
description: Expert workflow for controlling iClone 8 through the mc-iclone8-mcp Streamable HTTP server. Use when an agent must create or inspect scenes, props, avatars, materials, lights, cameras, animations, morphs, motions, imports, exports, or renders in iClone 8, or when it must turn a natural-language 3D request into a safe, verifiable MCP tool sequence.
---

# iClone 8 MCP expert

Use this skill to turn a 3D objective into a deliberate iClone 8 operation. The MCP server is local and must already be running at `http://127.0.0.1:8766/mcp`.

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

The server exposes 268 tools. The full list, with arguments and the exact `confirm`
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
| Timeline, play range, time conversion, undo/redo | `get_timeline`, `set_timeline`, `set_timeline_range`, `convert_time`, `undo_redo` | timeline |
| Load, save, import, export (FBX, GLB, OBJ, USD, BVH, GoZ) | `load_object`, `load_motion`, `load_fbx`, `export_fbx`, `export_glb`, `export_usd`, `save_project` | project, file_io |
| Find content in the Content Manager | `get_search_categories`, `search_content`, `get_search_results` | content |
| Render image, sequence, video, audio, AI passes | `get_render_settings`, `set_render_settings`, `render_output` | render |
| Cameras, lens, DOF, active camera | `get_camera`, `set_camera`, `set_camera_dof`, `set_current_camera`, `set_camera_location` | camera |
| Lights, sky, IBL, ambient | `list_lights`, `get_light`, `set_light`, `get_environment`, `set_environment` | lights, environment |
| Materials, textures, shaders, texture bake | `get_materials`, `get_material_details`, `set_material_options`, `set_material_texture`, `bake_texture` | materials, bake |
| Avatars: info, parts, floor contact, conversion | `get_avatar_info`, `get_avatar_parts`, `set_floor_contact`, `convert_avatar` | avatar |
| Skeleton, body clips, HIK/IK, reach, look-at, shaping, cloth | `get_skeleton_info`, `edit_body_clips`, `set_hik_effector`, `add_reach_key`, `add_look_at_key`, `set_shaping_morph`, `set_cloth` | body |
| Morph weights and sliders | `list_morphs`, `set_morph_weight`, `create_morph_slider` | morphs |
| Face, expressions, visemes, lip-sync, TTS, facial profile | `get_face_info`, `add_expression_keys`, `load_vocal`, `text_to_viseme_data`, `add_viseme_key`, `get_facial_profile_info` | facial |
| Motion Director, Headshot | `get_motion_director_status`, `create_head_from_photo` | motion_director, headshot |
| Mocap devices (no hardware is touched without confirm) | `get_mocap_status`, `get_mocap_device`, `mocap_start` | mocap |
| Audio, images, video in the scene | `add_audio_to_object`, `load_media`, `get_image_info` | media |
| Labels in the viewport | `set_viewport_labels`, `clear_viewport_labels` | ui |
| Omniverse live sync and transfer | `omniverse_live_sync`, `omniverse_transfer_file` | omniverse |
| Building generator | `list_buildings`, `generate_building`, `building_floor`, `building_wall` | building |

## Confirmation values

Destructive or long tools refuse to run without `confirm`. The value is exact and
listed per tool in references/tools.md (for example `DELETE_OBJECT`,
`OVERWRITE_FILE` when an output file exists, `RENDER_WITH_CURRENT_SETTINGS`,
`REPLACE_CURRENT_PROJECT`). Pass it only when the user asked for that destructive
action in this request; never to get past an error.

## Untested operations

Status after the first live smoke run (2026-12-12, 268 tools, iClone 8.77): 153 tools
answered correctly, 57 failed, 58 were not run (iClone crashed in `generate_building`, or
the call was unsafe or had no target). The fixes for the failures were written offline
against `RLPy.py` and are **not yet re-run**: read the state back after each call.

Dangerous, keep behind the user's yes:

- `generate_building` crashed iClone (access violation) when called without a style. It
  now refuses unless `confirm="EXPERIMENTAL_MAY_CRASH_ICLONE"` and a complete style
  (name, unit sizes, wall files that exist). Save the project first; it is still unverified.
- `optimize_float_keys` crashed iClone (round 2) on a control with no keys; it now refuses
  under 2 keys. Native key operations on empty or missing data can crash iClone instead of
  raising: read the control's keys (`get_control_keys`) before editing them.
- `convert_hair` and `convert_fbx_to_rlmotion` can open a modal dialog (missing AutoSkin
  `.rlHair` content; FBX Import Settings) that blocks the plugin until the user closes it.
  They need `confirm` (`MAY_OPEN_DIALOG`, `OPENS_IMPORT_DIALOG`).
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

Still unfixed or unverified, cause unknown:

- `evaluate_path` returned (0,0,0) at every position; it now raises when the sample is all zero.
  `edit_path_points` insert_at 0.5, `release_path` (now checks the object follows a path),
  `set_physics` activate=false, `copy_material` between objects, `set_std_material_srgb`
  (maybe refused after the diffuse texture was removed), `mesh_selection` setting faces,
  `save_facial_profile`, `export_gozmesh`, `change_talking_style` (preset name),
  `save_light_file` (IES on a light without one), `set_floor_contact` (experimental API:
  applied but read back unchanged), `clone_object` on the Preview Camera,
  `control_motion_director` start (needs a ready Motion Director scene), `set_texture_weight`
  (scale 0-1 or 0-100 not checked), `get_material_image_color` (read back zeros).
- Camera and particle write tools had no target in the smoke scene.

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
