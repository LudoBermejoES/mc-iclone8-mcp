# mc-iclone8-mcp

A local MCP server for controlling iClone 8 through its official Python API.

The iClone plugin provides a small start/stop window. The MCP endpoint is local
only and defaults to `http://127.0.0.1:8766/mcp`. All iClone commands are sent
back to iClone's main thread before they run.

## Requirements

- iClone 8 on Windows.
- A client supporting Streamable HTTP MCP, such as Codex.

## Install the iClone plugin

1. Copy this repository folder to:

   ```text
   <iClone 8>\Bin64\OpenPlugin\mc-iclone8-mcp
   ```

2. Start iClone 8 and load the plugin.
3. Open **Plugins → mc-iclone8-mcp → Open MCP server**.
4. Select **Start**. The status must show `http://127.0.0.1:8766/mcp`.

   With `"autostart": true` in `mcp_config.json` (the default) the server starts by
   itself when iClone loads the plugin; set it to `false` to start it only by hand.

### Character Creator 4

The same folder also runs inside Character Creator 4. Clone it to
`<Character Creator 4>\Bin64\OpenPlugin\mc-iclone8-mcp`. There it listens on
`cc_port` (default `8767`), so iClone (8766) and CC4 can run at the same time.
`get_application_info` reports which application answered. The RLPy module is the
same in both apps. Some calls behave differently in CC4: `load_fbx` takes
`characterize_dialog` for its characterize-profile dialog, `create_camera` fails, and
the timeline has length 0.

The server deliberately binds to `127.0.0.1`: it is intended for the computer
running iClone, not for a network connection.

## Install as a Codex MCP server

Keep iClone open and start the server first. Then run:

```powershell
codex mcp add mc-iclone8-mcp --url http://127.0.0.1:8766/mcp
```

Restart Codex (or start a new task) after adding it. Confirm the configuration
with:

```powershell
codex mcp list
```

Alternatively, add the following to `%USERPROFILE%\.codex\config.toml` (or to
the project’s `.codex\config.toml`):

```toml
[mcp_servers.mc-iclone8-mcp]
url = "http://127.0.0.1:8766/mcp"
startup_timeout_sec = 15
tool_timeout_sec = 60
```

An identical ready-to-copy sample is available at
[`examples/codex-config.toml`](examples/codex-config.toml).

Configuration examples for Claude Code, Pi coding agent, OpenClaw, Hermes, and
VS Code are collected in [`docs/agent-configs.en.md`](docs/agent-configs.en.md).
The reusable expert skill is available in
[`skills/iclone8-mcp`](skills/iclone8-mcp).

Prompts with scene prerequisites are available in
[`docs/usage-examples.en.md`](docs/usage-examples.en.md).

Detailed setup instructions for Claude Code, Pi coding agent, OpenClaw, Hermes,
and VS Code are available in [`docs/agent-configs.en.md`](docs/agent-configs.en.md).

## Updating the plugin and clients

1. Stop the MCP server with iClone’s **Stop** button.
2. Close or reload the iClone plugin if required by the installed build.
3. Download the new version from the [latest GitHub release](https://github.com/gorbabor/mc-iclone8-mcp/releases).
4. Replace the complete plugin folder:

   ```text
   <iClone 8>\Bin64\OpenPlugin\mc-iclone8-mcp
   ```

   Do not mix old files from `tools` with the new release.
5. Restart iClone 8, load the plugin, and click **Start**.
6. Confirm the local URL and restart/reload the MCP client so it refreshes the
   tool list.

The client configurations normally remain unchanged because they continue to
use `http://127.0.0.1:8766/mcp`. Restart the client or MCP session after an
update to avoid a stale tool list. Test new experimental operations in the
installed iClone build before using them on an important scene.

## Available capabilities

The registry defines 272 MCP tools covering the iClone 8 Python API as documented on
the [Reallusion wiki](https://wiki.reallusion.com/IC8_Python_API:Modules) (revision of
2026-10-21). Every RLPy class and method name the tools use is checked offline
against the `RLPy.py` shipped in the installed iClone (`tests/test_registry.py`), but
many operations have not yet been exercised in a running iClone: check new
operations on a scratch scene first.

Destructive or long operations (deleting objects, clips or keys, overwriting files,
rendering, baking, loading a project, starting mocap) require an explicit `confirm`
value; the tool's input schema names it.

| Area (module) | Tools |
| --- | --- |
| Connection (`tools/core.py`) | `get_api_version`, `ping_iclone`, `get_runtime_diagnostics` |
| Application and content folders (`tools/diagnostics.py`) | `get_application_info`, `get_content_roots`, `get_path`, `list_content_folders`, `list_content_files` |
| Scene and objects (`tools/scene.py`) | `list_objects`, `get_selection`, `get_object_info`, `get_scene_tree`, `select_object`, `set_visibility`, `delete_object`, `clone_object`, `rename_object`, `link_object`, `unlink_object`, `set_object_parent`, `align_object`, `set_static`, `update_object`, `scene_collection` |
| Props (`tools/props.py`) | `get_prop_info`, `set_prop`, `make_sub_prop`, `replace_prop_mesh`, `accessory_operation`, `unit_wall` |
| Meshes and mesh tools (`tools/mesh.py`) | `get_mesh_info`, `get_mesh_geometry`, `set_mesh_vertices`, `mesh_selection`, `mesh_operation`, `mesh_subdivision`, `mesh_analyze`, `mesh_repair`, `mesh_bake`, `mesh_preview` |
| Particles and PopcornFX (`tools/particles.py`) | `get_particle_info`, `set_particle`, `add_popcornfx_attribute_key`, `remove_popcornfx_emit_keys` |
| Physics (`tools/physics.py`) | `get_physics`, `set_physics`, `physics_weight_map` |
| Paths (`tools/path.py`) | `list_paths`, `get_path_info`, `follow_path`, `release_path`, `set_path_position`, `set_path_offset`, `clear_path_keys`, `create_path`, `get_path_points`, `set_path`, `edit_path_points`, `merge_paths`, `evaluate_path`, `get_path_follow_state`, `set_path_follow_state` |
| Transforms (`tools/transform.py`) | `get_transform`, `get_object_bounds`, `set_transform`, `delete_transform_key`, `move_transform_key`, `set_transform_key_transition`, `clear_transform_keys` |
| Clips and animation controls (`tools/animation.py`) | `get_clip_details`, `set_clip_properties`, `convert_clip_time`, `get_control_keys`, `get_control_value`, `set_control_value`, `set_control_key_value_at`, `set_control_key_transition`, `move_control_keys`, `remove_control_keys`, `optimize_float_keys` |
| Timeline and time (`tools/timeline.py`) | `get_timeline`, `set_timeline`, `set_timeline_range`, `convert_time`, `play_timeline`, `pause_timeline`, `stop_timeline`, `undo_redo`, `get_motion_settings`, `set_motion_settings`, `clear_scene_animations` |
| Project, import and export (`tools/project.py`) | `create_primitive`, `save_project`, `load_project`, `import_asset`, `get_project_info`, `load_motion`, `preload_motion`, `load_substance_painter_textures`, `export_fbx`, `export_glb`, `check_export_license`, `export_obj`, `load_object`, `load_alembic`, `save_thumbnail` |
| More file formats (USD, GoZ, BVH, typed saves) (`tools/file_io.py`) | `export_usd`, `export_gozmesh`, `export_bvh`, `save_file`, `load_fbx`, `load_clothes_from_fbx`, `convert_fbx_to_rlmotion`, `load_facial_profile`, `get_file_tags` |
| Content Manager search (`tools/content.py`) | `get_search_categories`, `search_content`, `get_search_results`, `get_content_id`, `get_content_path` |
| Rendering (`tools/render.py`) | `get_render_settings`, `set_render_settings`, `render_output`, `render_video`, `get_realtime_render_options`, `set_realtime_render_options` |
| Cameras (`tools/camera.py`) | `get_camera`, `get_camera_capabilities`, `set_camera`, `set_camera_transform`, `set_camera_focal_key`, `set_camera_dof`, `remove_camera_dof_key`, `remove_camera_focal_key`, `remove_camera_dof_keys`, `remove_camera_focal_keys`, `set_current_camera`, `set_camera_look_at`, `set_camera_location`, `set_camera_world_view` |
| Lights (`tools/lights.py`) | `get_light`, `list_lights`, `get_light_avatar`, `save_light_file`, `set_light` |
| Sky and visual settings (`tools/environment.py`) | `get_environment`, `set_environment`, `save_ibl_image` |
| Materials (`tools/materials.py`) | `get_materials`, `get_material_details`, `set_material_color`, `set_material_texture`, `set_material_value`, `set_material_color_channel`, `set_texture_weight`, `set_uv_data`, `remove_uv_data_key`, `load_video_texture`, `set_material_attribute`, `set_material_options`, `set_material_image_color`, `get_material_image_color`, `remove_material_texture`, `load_material_file`, `copy_material`, `read_material_image`, `merge_material_uv`, `set_material_wrinkle`, `get_std_materials`, `set_std_material_srgb` |
| Texture baking (`tools/bake.py`) | `precheck_bake_texture`, `bake_texture` |
| Avatars (`tools/avatar.py`) | `get_avatar_info`, `get_avatar_capabilities`, `get_skin_bones`, `get_animation_clips`, `set_clip_speed`, `set_clip_loop_count`, `get_avatar_parts`, `get_floor_contact`, `set_floor_contact`, `set_avatar_options`, `convert_avatar`, `replace_avatar_mesh`, `characterize_avatar`, `save_hik_profile`, `load_accessory_with_skin_weights` |
| Skeleton, HIK, reach, look-at, shaping, cloth (`tools/body.py`) | `get_skeleton_info`, `set_bone_tpose_position`, `edit_body_clips`, `bake_fk_to_ik`, `get_hik_state`, `set_hik_effector`, `add_reach_key`, `measure_reach`, `remove_reach_key`, `set_reach_offset_key`, `get_look_at_keys`, `add_look_at_key`, `remove_look_at_key`, `get_shaping_morphs`, `set_shaping_morph`, `get_cloth_info`, `set_cloth`, `convert_hair` |
| Headshot (`tools/headshot.py`) | `create_head_from_photo`, `import_head_from_obj` |
| Motion Director (`tools/motion_director.py`) | `get_motion_director_status`, `control_motion_director` |
| Morphs (`tools/morphs.py`) | `list_morphs`, `get_morph_weight`, `set_morph_weight`, `remove_morph_keys`, `create_morph_slider` |
| Face, visemes, facial profiles (`tools/facial.py`) | `get_face_info`, `set_auto_blink`, `set_face_expressiveness`, `add_expression_keys`, `get_expression_weights`, `get_expression_statuses`, `get_expression_bone_rotation`, `set_face_pose_mode`, `get_face_clips`, `add_face_clip`, `break_face_clip`, `delete_face_clip`, `import_expression`, `get_viseme_info`, `add_viseme_key`, `load_vocal`, `get_viseme_words`, `get_viseme_keys`, `remove_viseme_key`, `set_viseme_options`, `text_to_speech`, `text_to_viseme_data`, `change_talking_style`, `add_viseme_clip`, `add_viseme_clip_with_data`, `remove_viseme_clip`, `get_facial_profile_info`, `save_facial_profile`, `import_facial_morphs` |
| Motion capture (`tools/mocap.py`) | `get_mocap_status`, `get_network_capabilities`, `get_mocap_device`, `mocap_add_device`, `mocap_remove_device`, `set_mocap_device_avatars`, `mocap_start`, `mocap_stop`, `set_facial_look_at` |
| Audio, images, video (`tools/media.py`) | `add_audio_to_object`, `load_media`, `get_image_info`, `convert_image`, `list_audio_input_devices` |
| Viewport labels (`tools/ui.py`) | `set_viewport_labels`, `clear_viewport_labels` |
| Omniverse (`tools/omniverse.py`) | `omniverse_live_sync`, `omniverse_set_object_sync`, `omniverse_transfer_file` |
| Building generator (`tools/building.py`) | `list_buildings`, `get_building`, `generate_building`, `building_floor`, `building_update`, `building_wall`, `building_object_info` |

Not exposed on purpose: raw TCP/UDP sockets, modal dialogs and widgets (they would
block iClone's main thread), event callbacks, plugin-internal value containers, and
audio recording from the microphone.

The plugin targets iClone 8 exclusively through its official Python API.

## Example instructions for an agent

Give the agent a clear objective, object names, and numeric values. The agent
can inspect the scene first and then call the appropriate MCP tools.

| Category | Example instruction |
| --- | --- |
| Scene | “List the props in the scene, then select `MCP8_Live_Test_Box`.” |
| Creation | “Create a red box named `Logo_Block` at X=0, Y=0, Z=20, and add a floor beneath it.” |
| Transform | “Move `Logo_Block` to X=200 at frame 120 and scale it to 150%.” |
| Materials | “List the materials on `Logo_Block`, then set material 0 to royal blue and hide its diffuse texture.” |
| Texture maps | “Apply `C:\\Assets\\logo_basecolor.png` as the diffuse texture of material 0 on `Logo_Block`.” |
| Material animation | “At frame 300, set `Logo_Block` material 0 opacity to 0.25 and self-illumination to 0.8.” |
| Timeline | “Set the playhead to frame 0, play frames 0 through 300, then stop.” |
| Camera | “Read the active camera's focal length and set it to 50 mm.” |
| Animation | “Animate `Orbit_Sphere` around `Center_Cube` using transform keys at frames 0, 150, 300, 450, and 600.” |
| Avatar | “List the skin bones and animation clips on avatar `Character1`.” |
| Avatar playback | “Inspect `Character1` capabilities, then set clip 0 to loop three times at 1.2× speed.” |
| Morphs | “List the morphs on `Character1`, then set the specified facial morph to weight 0.5 at the current frame.” |
| Import/export | “Import this `.iProp` file, save the project, then export the selected object as FBX.” |
| Render | “Read the render dimensions. Only when I confirm, render the video using the project’s current iClone settings.” |
| Mocap | “Check whether iClone mocap is running; do not change or connect any device.” |

For a camera follow shot, use a real scene camera rather than the iClone
Preview Camera: “Create or activate `Camera1`, then key its transform at the
same frames as the subject, with a consistent relative offset.”

## Development

```powershell
python -m compileall -q .
python -m unittest discover -s tests -v
```

`tests/test_registry.py` also checks every RLPy name the tools use against the
installed iClone's `Bin64\RLPy.py` (set `ICLONE_RLPY` if iClone is elsewhere).
After adding or changing tools, regenerate the skill's tool catalog:

```powershell
python scripts/tool_catalog.py
```

The main technical reference is the official [iClone 8 Python API
documentation](https://wiki.reallusion.com/IC8_Python_API).
