# Custom UI Reference & Line-by-Line Technical Guide — OpenCE Ultimate Fork

Complete technical reference of all C source files, Python asset generators, layout scripts, menu manifest/XML definitions, and custom image assets defining the **MCC-style UI & animated 3D Halo Horizon background** in `OpenCE - Ultimate Fork` (commit `1a278cffe` on `main` / `uichange/main`, relative to upstream `61fd80aaf`, plus local untracked asset generators and `Faber_data` runtime mirrors).

---

## Architecture & Render Flow Overview

```text
menus.json + port/assets/menus/ce/**/*.png + port/assets/titles/*.png
        │
        ▼ (loaded at startup & on demand via halo_menus_art_register())
render_ui_widgets() [source/interface/ui_widget.c#L9064-L9068]
  ├── 1. ui_render_halo_horizon_background()   (when at main menu, player 0)
  │       ├── Pass 1: base_scene.png (skipped when live 3D b30_a BSP active)
  │       ├── Pass 2: 8 twinkling cross-stars + 7 diagonal shooting-star meteors
  │       ├── Pass 3: Dual scrolling clouds_far.png sky layers
  │       ├── Pass 4: 28×20 tilted 3D sphere (planet_surface + 2 shear cloud decks + planet_atmos)
  │       ├── Pass 5: halo_ring_arch.png pixel-aligned foreground occlusion mask
  │       ├── Pass 6: Dual scrolling clouds_near.png valley mist layers
  │       ├── Pass 8: 40×32 3D curved scrolling hillside mesh (ground_seamless.png)
  │       └── Pass 9: 5 depth-sorted 16-frame walking Halo squad sprites (char_0..4.png)
  │
  └── 2. widget_instance_render_recursive()    (all UI screens & widgets)
          ├── Header widescreen shift & clip expansion [L7791-L7814]
          ├── Thumbnail crop (140×114) & chamfered cyan border [L7846-L7928]
          ├── Fullscreen gradient → ui_draw_submenu_footer_and_header_flare() [L8478-L8501]
          ├── Description box     → ui_draw_submenu_left_list_frame()         [L8503-L8534]
          ├── Social card         → social_menu_home_draw() [social_menu.c]
          └── Docked/open chat    → social_chat_open_draw() / social_chat_draw_in() [social_chat.c]
```

---

## 1. Advanced Line-by-Line C Source Breakdown

### 1.1 [`source/interface/ui_widget.c`](../source/interface/ui_widget.c) (~1,018 lines added/modified)

| Line Range | Symbol / Location | Exact Purpose & Behavior |
|---|---|---|
| [L681-L682](../source/interface/ui_widget.c#L681-L682) | Header includes | Includes `"structures/structure_bsp_definitions.h"` and `"game/game.h"` so `ui_render_halo_horizon_background()` can inspect `game_in_progress()` and `global_structure_bsp_get()->clusters.count` to detect the live 3D `b30_a` Silent Cartographer beach backdrop. |
| [L7605-L7606](../source/interface/ui_widget.c#L7605-L7606) | Forward declarations | Forward-declares `ui_draw_submenu_footer_and_header_flare(short x0, short x1, real alpha)` and `ui_draw_submenu_left_list_frame(real alpha)` ahead of `widget_instance_render_recursive()`. |
| [L7791-L7800](../source/interface/ui_widget.c#L7791-L7800) | `widget_instance_render_recursive()` | Detects submenu header bitmaps authored at `(35, 11)` whose widget name starts with `"header_"`, shifts them left into the widescreen margin by `MIN(extra, 55)`, and offsets vertically by `+16` (if `vertical_offset == -21 || offset.y == -21`) or `-5` to match MCC banner placement. |
| [L7813-L7814](../source/interface/ui_widget.c#L7813-L7814) | `widget_instance_render_recursive()` | Expands `clip->x0` left by `(short)extra` whenever `bounds.x0 < offset.x` so widescreen-shifted headers are not clipped at `x = 0`. |
| [L7846-L7854](../source/interface/ui_widget.c#L7846-L7854) | `widget_instance_render_recursive()` | Flags right-side preview widgets (`is_right_pic`): `replay_level_right_pic`, `load_level_right_pic`, `mp_map_right_pic`, `gametype_right_pic`, `tag_preview`, `map_picture`, `steam_picture`, and `archive_picture`. |
| [L7870-L7876](../source/interface/ui_widget.c#L7870-L7876) | `widget_instance_render_recursive()` | Clamps unstretched stock `is_right_pic` bitmaps (`bitmap->width >= 140 && bitmap->height >= 114`) to an exact `140×114` texel crop (`texels.x1 = 140, texels.y1 = 114`) so map/gametype previews fit cleanly without scaling distortion. |
| [L7890-L7897](../source/interface/ui_widget.c#L7890-L7897) | `widget_instance_render_recursive()` | Injects submenu chrome right after `draw_bitmap_in_rect()`: full-width `"gradient"` triggers `ui_draw_submenu_footer_and_header_flare(bounds.x0, bounds.x1, alpha)`; `"sel_list_desc_bkd"` or `"description_box"` triggers `ui_draw_submenu_left_list_frame(alpha)`. |
| [L7898-L7928](../source/interface/ui_widget.c#L7898-L7928) | `widget_instance_render_recursive()` | Draws a procedural sci-fi frame around `is_right_pic` widgets (`width >= 130 && height >= 90`): 1px cyan edges (`0xDC38A8FF`), a `13px` top-right diagonal chamfer cut filled with navy backdrop (`0xFF06152D`), and a 2px glowing cyan diagonal bevel highlight (`0xF08CE8FF`). |
| [L7995-L7998](../source/interface/ui_widget.c#L7995-L7998) | `widget_instance_render_recursive()` | Extends child focus detection so `column_list` children with `number_of_sprite_frames >= 2` and `current_frame_index == 1` also receive focus/highlight state. |
| [L8111-L8142](../source/interface/ui_widget.c#L8111-L8142) | Texture registry & enum | Declares `rasterizer_bitmap_new()` and `halo_menus_art_register()`, defines the 23-slot `_halo_bg_tex_*` enum (`0..22`), and allocates `static struct bitmap_data g_halo_bg_bitmaps[NUMBER_OF_HALO_BG_TEXTURES]`. |
| [L8144-L8167](../source/interface/ui_widget.c#L8144-L8167) | `ui_init_halo_bg_bitmap()` | Lazily creates a 4×4 `_bitmap_format_a8r8g8b8` hardware bitmap handle via `rasterizer_bitmap_new()`, sets logical dimensions `(width, height)`, and registers `png_path` via `halo_menus_art_register()`. |
| [L8169-L8194](../source/interface/ui_widget.c#L8169-L8194) | `ui_ensure_halo_bg_bitmaps()` | Initializes and registers all 23 PNG layers under `ce/shell/bitmaps/halo_bg/` with exact logical resolutions (`2048×1024` down to `4×4` placeholders). |
| [L8196-L8203](../source/interface/ui_widget.c#L8196-L8203) | `ui_halo_bg_tex_is_wrapped()` | Enables UV wrap addressing for scrolling/tiling layers (`planet_surf`, `planet_clouds`, `clouds_far`, `clouds_near`, `ground_seamless`). |
| [L8205-L8255](../source/interface/ui_widget.c#L8205-L8255) | `ui_draw_halo_bg_quad_uv()` | Draws an axis-aligned screen-space textured quad with uniform ARGB color via `rasterizer_psuedo_dynamic_screen_quad_draw()`. |
| [L8257-L8306](../source/interface/ui_widget.c#L8257-L8306) | `ui_draw_halo_bg_free_quad_uv()` | Draws an arbitrary 4-vertex quad with per-vertex position, UV, and ARGB color (powers the 3D planet sphere and 3D curved hillside mesh). |
| [L8308-L8349](../source/interface/ui_widget.c#L8308-L8349) | `ui_eval_3d_hill_surface()` | Parametric 3D cylindrical hillside projection `(u, p) -> (x, y)`: applies `q = 0.24p + 0.76p²` perspective foreshortening, a plateaued ridge silhouette (`y_top`), foreground fan (`x_bot`, `y_bot`), and sinusoidal footpath S-curve meander centered around `u = 0.605`. |
| [L8351-L8365](../source/interface/ui_widget.c#L8351-L8365) | `ui_eval_3d_hill_vertex_color()` | Computes per-vertex hillside lighting: warm sunset rim light near `p = 0.12`, deeper twilight shadow in the lower-left foreground (`p > 0.65 && u < 0.35`), and `alpha = 0` along the top crest edge for soft anti-aliased horizon blending. |
| [L8367-L8424](../source/interface/ui_widget.c#L8367-L8424) | `ui_draw_halo_bg_rotated_quad()` | Draws a quad centered at `(cx, cy)` with `(length, thickness)` rotated by `angle_rad`; used for diagonal shooting-star meteors. |
| [L8426-L8437](../source/interface/ui_widget.c#L8426-L8437) | `ui_draw_unsc_crest_watermark()` | Exported helper drawing `_halo_bg_tex_unsc_crest` (`unsc_crest.png`); called from `social_menu.c`. |
| [L8439-L8450](../source/interface/ui_widget.c#L8439-L8450) | `ui_draw_social_card_frame()` | Exported helper drawing `_halo_bg_tex_social_card_frame` (`social_card_frame.png`); called from `social_menu.c`. |
| [L8452-L8476](../source/interface/ui_widget.c#L8452-L8476) | `ui_draw_chat_bar_textures()` | Exported helper drawing `_halo_bg_tex_chat_bar_frame` and `_halo_bg_tex_chat_tab_active`; called from `social_chat.c`. |
| [L8478-L8501](../source/interface/ui_widget.c#L8478-L8501) | `ui_draw_submenu_footer_and_header_flare()` | Renders the full-width 3D metallic footer rail (`footer_bar.png`) across `y = 403..449` and an anamorphic cyan lens flare (`star_streak.png`, `0xD8A8F0FF`) on the header line at `x = 375..505, y = 59..65`. |
| [L8503-L8534](../source/interface/ui_widget.c#L8503-L8534) | `ui_draw_submenu_left_list_frame()` | Draws the translucent dark-blue glass container (`0x2805142C`) + 1px cyan side borders (`0x583098E8`) at `x = 18..362, y = 64..404`, plus left (`x = 5..27`) and right (`x = 345..367`) `<<<` metallic chevron badges (`list_chevrons.png`, `y = 212..234`). |
| [L8536-L8558](../source/interface/ui_widget.c#L8536-L8558) | `ui_render_halo_horizon_background()` setup | Computes widescreen bounds (`screen_left = -extra - 2`, `screen_right = 640 + extra + 2`), animation clock `t = system_milliseconds() * 0.001f`, `live_3d_beach_bg` flag, and ensures all 23 textures are registered. |
| [L8560-L8572](../source/interface/ui_widget.c#L8560-L8572) | Horizon Pass 1: Base scene | Draws `base_scene.png` full-screen (skipped when `live_3d_beach_bg` is true so the live 3D `b30_a` beach renders underneath). |
| [L8574-L8661](../source/interface/ui_widget.c#L8574-L8661) | Horizon Pass 2: Stars & meteors | Renders 8 pulsing cross-flare twinkling stars (`s_twinkles[8]`, `L8599-L8634`) and 7 periodic diagonal shooting stars (`s_meteors[7]`, angle `0.38 rad`, `L8578-L8597` & `L8636-L8660`) using `star_streak.png`. |
| [L8663-L8687](../source/interface/ui_widget.c#L8663-L8687) | Horizon Pass 3: Far clouds | Draws two parallax `clouds_far.png` layers scrolling at `0.009` and `0.0055` UV/s, with reduced alpha/raised Y bounds when `live_3d_beach_bg` is active. |
| [L8689-L8875](../source/interface/ui_widget.c#L8689-L8875) | Horizon Pass 4: 3D planet mesh | Builds a `28×20` lon/lat sphere tilted `-0.32 rad` (`L8696-L8788`, computing upper-left crescent sun lighting, coral-amber terminator scattering, Fresnel limb glow, and atmospheric shimmer), then renders: **4.1** rotating surface (`planet_surface.png`, `0.0042` UV/s, `L8790-L8806`), **4.2A** lower cyclone/trade-wind deck with equatorial shear & Rossby wave (`planet_clouds.png`, `0.0165` UV/s, `L8808-L8833`), **4.2B** upper jet-stream wisps (`planet_clouds.png`, `0.0310` UV/s, inverted latitude, `L8835-L8853`), and **4.3** dual-layer pulsing atmospheric rim (`planet_atmos.png`, `L8855-L8874`). |
| [L8877-L8880](../source/interface/ui_widget.c#L8877-L8880) | Live 3D BSP early-out | Returns after the sky/planet passes when `live_3d_beach_bg` is active so the 3D `b30_a` beach & walking bipeds remain visible below the sky. |
| [L8882-L8892](../source/interface/ui_widget.c#L8882-L8892) | Horizon Pass 5: Halo arch mask | Draws pixel-aligned `halo_ring_arch.png` full-screen so stars, far clouds, and planet atmosphere pass cleanly behind the Halo ring arch and mountains. |
| [L8894-L8912](../source/interface/ui_widget.c#L8894-L8912) | Horizon Pass 6: Near clouds | Draws two drifting `clouds_near.png` sunset/mist layers (`0.014` and `0.0085` UV/s). |
| [L8914-L8958](../source/interface/ui_widget.c#L8914-L8958) | Horizon Pass 8: 3D hillside mesh | Evaluates `ui_eval_3d_hill_surface` and `ui_eval_3d_hill_vertex_color` over a `40×32` grid (`1,280` quads) textured with `ground_seamless.png` scrolling continuously at `walk_scroll = fmodf(t * 0.055f, 1.0f)`. |
| [L8960-L9035](../source/interface/ui_widget.c#L8960-L9035) | Horizon Pass 9: 3D squad walkers | Depth-sorts 4 Marines + Master Chief (`s_walkers[5]`, `char_0..4.png`, 4×4 16-frame walk cycles at `12.4–13.1 fps`) along `u = 0.574..0.630` with soft ground contact shadows (`0x880C1008`) under their boots. |
| [L9064-L9068](../source/interface/ui_widget.c#L9064-L9068) | `render_ui_widgets()` | Invokes `ui_render_halo_horizon_background()` before widget traversal when `we_are_at_the_main_menu && first_players_render && s_enable_orange_horizon_bg`. |
| [L9386-L9392](../source/interface/ui_widget.c#L9386-L9392) | `spinner_list_update()` | Relaxes focused child sprite check from `number_of_sprite_frames == 2` to `>= 2`. |
| [L9409-L9418](../source/interface/ui_widget.c#L9409-L9418) | `column_list_update()` | Updates focused child frame index (`1` vs `0`) for both 2-frame and 3-frame sprites while preserving frame `2` (disabled state). |

---

### 1.2 [`port/linux/game/social_menu.c`](../port/linux/game/social_menu.c#L3494-L3585) (`social_menu_home_draw`)

| Line Range | Exact Purpose & Behavior |
|---|---|
| [L3497-L3518](../port/linux/game/social_menu.c#L3497-L3518) | Replaces the flat `campaign_score_panel_quad` / `campaign_score_panel_frame` with `ui_draw_social_card_frame()` spanning `(x0 - 2, y0 - 2)` to `(x1 + 2, y1 + 2)` and overlays a right-shifted `ui_draw_unsc_crest_watermark()` (`wm_cx = x0 + box_w - 58.0f`, `0x52FFFFFF` translucent white). |
| [L3520-L3543](../port/linux/game/social_menu.c#L3520-L3543) | Removes the header rank/emblem icons and formats `"%ld MATCH%s   KDA %s"` (checking `social_account_totals` → `firefight_stats_get_career` → `"0 MATCHES   KDA 0.00"`) left-aligned at `left` in icy white (`0.96, 0.98, 1.0`). |
| [L3545-L3564](../port/linux/game/social_menu.c#L3545-L3564) | Always renders right-aligned friend status: amber `"%d REQUESTS"` if incoming requests exist, otherwise cyan-white `"%ld ONLINE"` (`0.72, 0.88, 1.0`), then advances `y += line + 7.0f` (removing the old horizontal divider rule). |
| [L3568-L3584](../port/linux/game/social_menu.c#L3568-L3584) | Centers empty-list status messages inside `left .. (right - 24.0f)` so text clears the UNSC crest watermark, tinted icy blue-white (`0.82, 0.90, 0.98` and `0.68, 0.78, 0.90`). |

---

### 1.3 [`port/linux/game/social_chat.c`](../port/linux/game/social_chat.c#L3515-L3980) (`social_chat_open_draw` & `social_chat_draw_in`)

| Line Range | Exact Purpose & Behavior |
|---|---|
| [L3518-L3535](../port/linux/game/social_chat.c#L3518-L3535) | Draws the glowing cyan chamfered channel bar (`chat_bar_frame.png`) behind the channel header row using `ui_draw_chat_bar_textures()`. |
| [L3544-L3571](../port/linux/game/social_chat.c#L3544-L3571) | Measures each channel label (`name_w`), draws the slanted active tab (`chat_tab_active.png`) behind `channel == social_chat.channel`, renders active tab text in white instead of plain blue, and adds `+6px` spacing between channel tabs. |
| [L3622-L3657](../port/linux/game/social_chat.c#L3622-L3657) | Draws a translucent navy quad (`0x70020814`) behind the typed input row, offsets input bounds & hit-test rect down by `+6px`, and renders idle `"A or click: write"` prompt text in pale ice-blue (`0.72, 0.80, 0.88`). |
| [L3660-L3671](../port/linux/game/social_chat.c#L3660-L3671), [L3870-L3871](../port/linux/game/social_chat.c#L3870-L3871) | Restricts the `"(fork chat offline)"` notice and its reserved footer row height to `social_chat.open && !social_chat_online()` so the docked closed chat stays clean. |
| [L3954-L3965](../port/linux/game/social_chat.c#L3954-L3965) | Draws navy glass (`0xB8041024`) when chat is open/dock-chosen, or a subtle message-only backing strip (`0x58020A18`) when docked & idle so the Horizon background remains unobstructed. |

---

### 1.4 Supporting Menu Art Loading Infrastructure (Upstream Pipeline Used by Custom UI)

- [`port/linux/src/menu_files.c#L1079`](../port/linux/src/menu_files.c#L1079) — Implements `halo_menus_art_register(texture, png)` to map hardware bitmap handles to embedded PNG assets listed in `menus.json`.
- [`port/linux/include/halo_menus.h#L162`](../port/linux/include/halo_menus.h#L162) — Public header declaration for `halo_menus_art_register()`.
- [`port/linux/game/menu_tags.c#L1151`](../port/linux/game/menu_tags.c#L1151) — Registers XML widget bitmaps with `halo_menus_art_register()`.
- [`port/forge/src/forge_3d_mode.c#L1078`](../port/forge/src/forge_3d_mode.c#L1078) — Registers Forge/Faber UI textures with `halo_menus_art_register()`.

---

## 2. Python Asset Generators & Menu Layout Tools

### 2.1 [`tools/port_settings.py`](../tools/port_settings.py)
- [`L62-L66`](../tools/port_settings.py#L62-L66): Adjusts main-menu social card geometry to `SOCIAL_HOME = (316, 156, 302, 130)` and `SOCIAL_HOME_CHAT = (316, 290, 302, 136)`.
- [`L175-L181`](../tools/port_settings.py#L175-L181): Tightens Video Setup row spacing (`28 → 26`) and help bounds (`help_top = 364, help_height = 46`) so 11 desktop rows fit cleanly.
- [`L341-L344`](../tools/port_settings.py#L341-L344): Moves `INSTANT AIM` (`display.direct_camera`) into Mouse Setup.
- [`L685-L742`](../tools/port_settings.py#L685-L742): Adds the `Campaign AI` and `Campaign AI -> Aim & Fire` settings menus.

### 2.2 [`tools/content_extended_menus.py`](../tools/content_extended_menus.py) & [`tools/ce_menus.py`](../tools/ce_menus.py)
- [`tools/content_extended_menus.py#L404-L426`](../tools/content_extended_menus.py#L404-L426): Widens `header_standard`, `header_firefight`, and `header_forge` from `363` to `512` px.
- [`tools/content_extended_menus.py#L464-L467`](../tools/content_extended_menus.py#L464-L467): Centers Forge menu items at `x="192"`.
- [`tools/content_extended_menus.py#L765-L776`](../tools/content_extended_menus.py#L765-L776): Centers Firefight menu rows at `x="192"`, `y="208 + 32 * index"`, Back at `y="304"`, and repositions `main_menu/halo_logo` to `y="-44"`.
- [`tools/ce_menus.py`](../tools/ce_menus.py): Upstream menu compiler that reads `port_settings.py` and title/menu assets to build `port/assets/menus/`.

### 2.3 `tools/generate_mcc_ui_assets.py` *(untracked local generator — 1,658 lines)*
- `L39-L145`: Supersampling canvas (`get_scale`, `new_canvas`), PNG writer (`save_png`), Gaussian glow (`add_glow`), anamorphic cyan lens flare (`draw_lens_flare`), horizontal/vertical gradient helpers, polygon gradient fills, and glowing polygon strokes (`stroke_polygon_with_glow`).
- `L147-L360`: `GeneratedUIKit` & `get_ui_kit()` — extracts and cleans the 3D Halo ring icon, UNSC silhouette crest, metallic hex/chrome bars, directional arrows, and social/chat frames from external source sheets.
- `L365-L479`: `generate_main_menu_logo_and_overlays()` — exports `unsc_crest.png`, `list_chevrons.png`, `social_card_frame.png`, `chat_bar_frame.png`, `chat_tab_active.png`; builds the `1024×128` `footer_bar.png` with stepped glowing cyan armor rails & wing flares (`L380-L448`); and super-resolves `halo_logo__0.png` to `2048×512` with gradient micro-specular highlights (`L450-L478`).
- `L484-L753`: `fill_polygon_with_generated_hex_bar()` & `render_nav_button_pair()` — renders all 15 main-menu & campaign navigation button pairs (normal + focused electric-blue hexagonal bar states).
- `L755-L845`: `draw_halo_ring_emblem()` & `render_header_bitmap()` — renders all 54 beveled screen header bitmaps with the 3D Halo ring emblem and `OpenCE-Regular` typography.
- `L847-L1141`: `render_chamfer_bar()`, `render_server_header_cell()`, `render_arrows()` — generates chamfered list bars (`sel_list_item_bkd*`, `list_item_bkd*`), option boxes (`option_bkds*`, `port/skulls/option*`, `name_input_box*`), trapezoid footer buttons (`text_button_background*`), server browser rows/headers, and directional arrows.
- `L1143-L1458`: `make_chamfer_rect_pts()`, `draw_scifi_panel_box()`, `render_panels_and_frames()` — generates `alert_bkd`, `controller_border`, `device_border`, `join_game_border`, `list_field`, `sel_list_desc_bkd`, `gradient*`, `spinner_list_3_wide_item_background`, `badge_gradient`, and all `pausebox_*` / `objectives_*` frames.
- `L1463-L1498`: `sync_titles_directory()` — regenerates all 34 `port/assets/titles/*.png` overrides driven by `port/assets/titles/titles.json`.
- `L1500-L1658`: `main()` — runs all 5 generation passes in sequence.

### 2.4 `tools/generate_halo_horizon_assets.py` *(untracked local generator — 845 lines)*
- `L43-L73`: Multi-directory output helper (`OUT_DIRS`: `port/assets/menus/ce/shell/bitmaps/halo_bg`, `port/forge/assets/ui/halo_bg`, `build/windows/Faber_data/ui/halo_bg`, `Faber_data/ui/halo_bg`) and cosine-blended horizontal/toroidal seamless tiling (`make_horizontally_seamless`, `make_toroidally_seamless`).
- `L75-L149`: `build_base_and_arch_occlusion()` — outputs `2048×1024` `base_scene.png` and traces the exact pixel-aligned `halo_ring_arch.png` foreground occlusion mask.
- `L151-L363`: `build_external_planet_assets()` — converts source planet sphere & map into seamless equirectangular `planet_surface.png` (`1024×512`), `planet_clouds.png` (`1024×512`), and `planet_atmos.png` (`512×512`).
- `L365-L416`: `build_clouds_and_stars()` — creates `clouds_far.png`, `clouds_near.png`, and `star_streak.png`.
- `L418-L465`: `build_valley_water()` — generates `valley_water.png` and `water_glints.png` placeholders.
- `L467-L548`: `build_meadow_ground_and_foliage()` — generates seamless `ground_seamless.png` (`1024×1024` wildflower meadow & footpath) and `foliage_clusters.png`.
- `L550-L781`: `color_grade_character_to_sunset_halo()` & `extract_characters_and_walk_cycles()` — extracts 4 Marines + Master Chief from the squad sheet, sunset-grades them, and synthesizes 5× `512×512` 4×4 16-frame walk-cycle sprite sheets (`char_0.png`–`char_4.png`).
- `L783-L845`: `build_assembled_preview()` & `main()`.

---

## 3. Menu Manifest & XML Definitions (85 XML Files + `menus.json`)

### Manifest & Bitmap Registry
- [`port/assets/menus/menus.json`](../port/assets/menus/menus.json#L330-L352) — Master asset manifest for the embedded menu bundle; registers all 23 `ce/shell/bitmaps/halo_bg/*.png` assets at lines `330–352`.
- [`port/assets/menus/ce/bitmaps.xml`](../port/assets/menus/ce/bitmaps.xml#L625-L631) — Adds `<bitmap name="main_menu/halo_logo">` (`ce/shell/main_menu/halo_logo__0.png`, `1024×256`) and resizes `main_menu/multiplayer_type_select/gamemode/forge_name_input_box` from `184×28` to `256×32`.

### 3.1 Substantively Modified & Added Screen XMLs (34 files + `bitmaps.xml` = 35 total)

| XML File | Changes Made |
|---|---|
| [`main_menu.xml`](../port/assets/menus/ce/main_menu.xml) | Widens `build_number` (`100→150`) and `renderer` (`130→190`), sets `current_profile_name` to `#FFE8F4FF` at `left="14"`, lifts `x_butn_news`/`y_butn_social` to `y="396"`, moves `main_menu_select_list` items up to `y="160..352"`, removes `build_tag`. |
| [`main_menu.play.xml`](../port/assets/menus/ce/main_menu.play.xml) | Aligns `main_menu_item_load_camp` (`194→192`) and `menu_item_daily` (`160→192`) horizontally at `x="192"`. |
| [`main_menu.campaign_select.xml`](../port/assets/menus/ce/main_menu.campaign_select.xml) | Centers menu items at `x="192"` (`y="283..379"`), widens `header_load_game` to `512`, aligns right preview/data widgets (`left="407..410"`). |
| [`main_menu.forge_select.port.xml`](../port/assets/menus/ce/main_menu.forge_select.port.xml) | Widens `header_standard`/`header_firefight`/`header_forge` to `512×59`, centers Forge & Firefight menu items at `x="192"`, sets `halo_logo` `y="-44"`. |
| [`main_menu.solo_level_select.xml`](../port/assets/menus/ce/main_menu.solo_level_select.xml) | Aligns right-hand mission preview picture, difficulty badges (`x="436..518"`), name, and description (`left="407..410"`). |
| [`main_menu.solo_level_select.port.xml`](../port/assets/menus/ce/main_menu.solo_level_select.port.xml) | Widens `header_maps` (`512×59`), aligns `map_state` (`x="224"`) and `replay_level_right_record` (`left="410"`). |
| [`main_menu.multiplayer_type_select.mp_map_select.xml`](../port/assets/menus/ce/main_menu.multiplayer_type_select.mp_map_select.xml) | Aligns left map list (`x="20"`), `mp_map_right_*` preview/info (`left="407..410"`), and difficulty badges (`x="436..518"`). |
| [`main_menu.gametype_select.xml`](../port/assets/menus/ce/main_menu.gametype_select.xml) | Aligns left list (`x="20"`), chooser spinner (`x="48"`), and `gametype_right_*` preview/info (`left="407..410"`). |
| [`main_menu.new_select.xml`](../port/assets/menus/ce/main_menu.new_select.xml) | Narrows `list_item_0..10` (`390→340`), shifts `list_item_text` to `x="60"`, positions `sel_list_desc_bkd` at `left="380" top="62"`. |
| [`main_menu.new_select.port.xml`](../port/assets/menus/ce/main_menu.new_select.port.xml) | Resizes `list_item_0_map_kind` (`232×24`) and spinner (`216×20`), aligns `mcc_folder_name`/`mcc_folder_help` (`left="410"`). |
| [`main_menu.daily.xml`](../port/assets/menus/ce/main_menu.daily.xml) | Shifts Daily Challenge history table headers & rows (`history_heading_*` / `history_row_*`) right (`x="64..522"`) to clear the left chevron rail. |
| [`main_menu.mods.xml`](../port/assets/menus/ce/main_menu.mods.xml) | Widens `header_mods` (`512×59`), aligns `mod_state` (`x="276"`) and `ce_maps/browse/archive_picture` (`left="426"`). |
| [`main_menu.social.xml`](../port/assets/menus/ce/main_menu.social.xml) | Widens `header_social` (`512×59`) and aligns `social_state` columns (`x="224"`). |
| [`main_menu.theater.xml`](../port/assets/menus/ce/main_menu.theater.xml) | Widens `header_theater` (`512×59`) and aligns `theater_replay_length` (`x="252"`). |
| [`main_menu.settings_select.player_setup.player_profile_edit.gameplay.tag_injector.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.gameplay.tag_injector.xml) | Aligns `tag_state` columns (`x="224"`) and tag preview layout. |
| [`main_menu.settings_select.player_setup.player_profile_edit.network_setup.steam_workshop.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.network_setup.steam_workshop.xml) | Widens `header_steam` and aligns `map_state` columns (`x="224"`). |
| [`error.xml`](../port/assets/menus/ce/error.xml) | Resizes confirmation dialogs (`width="280"`), aligns `header_warning` (`x="204, y="182"`) and button bars (`x="203, y="308"`). |
| [`main_menu.quit_select.xml`](../port/assets/menus/ce/main_menu.quit_select.xml) | Sets `quit_screen` (`left="180" top="160" width="280" height="160"`), `quit_button_bar` (`x="191, y="292"`), `header_are_you_sure` (`x="192, y="166"`). |
| [`main_menu.multiplayer_type_select.xml`](../port/assets/menus/ce/main_menu.multiplayer_type_select.xml) | Raises `multiplayer_options_txt` (`y="37" → y="20"`). |
| [`main_menu.multiplayer_type_select.coop.xml`](../port/assets/menus/ce/main_menu.multiplayer_type_select.coop.xml) | Widens `header_player_2` to `512×59`. |
| [`main_menu.multiplayer_type_select.join_game.xml`](../port/assets/menus/ce/main_menu.multiplayer_type_select.join_game.xml) | Widens `header_internet`, `header_join_game`, and `header_lan` to `512×59`. |
| [`main_menu.multiplayer_type_select.join_game.port.xml`](../port/assets/menus/ce/main_menu.multiplayer_type_select.join_game.port.xml) | Widens `header_server_browser` and `header_direct_link` to `512×59`. |
| [`main_menu.multiplayer_type_select.join_game.filters.xml`](../port/assets/menus/ce/main_menu.multiplayer_type_select.join_game.filters.xml) | Widens `header_filters` to `512×59`. |
| [`main_menu.multiplayer_type_select.lobby.xml`](../port/assets/menus/ce/main_menu.multiplayer_type_select.lobby.xml) | Widens `header_lobby` and `header_add_player` to `512×59`. |
| [`main_menu.multiplayer_type_select.server_settings.xml`](../port/assets/menus/ce/main_menu.multiplayer_type_select.server_settings.xml) | Widens server-settings sub-screen headers (`coop_options`, `voice_options`, `map_share_options`, `bots_options`, `ff_*_objectives`, etc.) to `512×59`. |
| [`main_menu.settings_select.multiplayer_setup.floodfection_options_edit.port.xml`](../port/assets/menus/ce/main_menu.settings_select.multiplayer_setup.floodfection_options_edit.port.xml) | Widens Floodfection sub-page headers (`fl_loadout`, `fl_last_stand`, `fl_infected`, `fl_camera`, `header_floodfection`) to `512×59`. |
| [`main_menu.settings_select.multiplayer_setup.name_edit.xml`](../port/assets/menus/ce/main_menu.settings_select.multiplayer_setup.name_edit.xml) | Widens `header_gametype_name` to `512×59`. |
| [`main_menu.settings_select.multiplayer_setup.opence_options_edit.port.xml`](../port/assets/menus/ce/main_menu.settings_select.multiplayer_setup.opence_options_edit.port.xml) | Widens `header_opence` to `512×59`. |
| [`main_menu.settings_select.player_setup.player_profile_edit.name_edit.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.name_edit.xml) | Widens `header_profile_name` to `512×59`. |
| [`main_menu.settings_select.player_setup.player_profile_edit.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.xml) | Adjusts `profile_label` (`x="294, y="366"`) and `profile_edit_extended_desc_text` placement. |
| [`main_menu.settings_select.player_setup.player_profile_edit.video_settings.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.video_settings.xml) | Re-packs Video Setup rows to `26px` step, lowers `help` box (`y=364`), moves `op_direct_camera` out, adds Campaign AI entry. |
| [`main_menu.settings_select.player_setup.player_profile_edit.mouse_settings.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.mouse_settings.xml) | Receives `op_direct_camera` (`INSTANT AIM`) from Video Settings (`y="193"`, `op_menu_cursor` shifted to `y="223"`). |
| [`main_menu.settings_select.player_setup.player_profile_edit.video_settings.campaign_ai.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.video_settings.campaign_ai.xml) | *(Added)* Campaign AI / MendicantCE doctrine & navmesh settings screen. |
| [`main_menu.settings_select.player_setup.player_profile_edit.video_settings.campaign_ai.aim_fire.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.video_settings.campaign_ai.aim_fire.xml) | *(Added)* Campaign AI Aim & Fire sub-screen. |

### 3.2 XML Files with CRLF Line-Ending Normalization Only (50 files)
Touched in commit `1a278cffe` with no structural or coordinate changes (`git diff -w` is empty):

- [`custom_campaign.xml`](../port/assets/menus/ce/custom_campaign.xml)
- [`main_menu.difficulty_select.randomizer.xml`](../port/assets/menus/ce/main_menu.difficulty_select.randomizer.xml)
- [`main_menu.difficulty_select.skulls.xml`](../port/assets/menus/ce/main_menu.difficulty_select.skulls.xml)
- [`main_menu.multiplayer_type_select.host.xml`](../port/assets/menus/ce/main_menu.multiplayer_type_select.host.xml)
- [`main_menu.multiplayer_type_select.local.xml`](../port/assets/menus/ce/main_menu.multiplayer_type_select.local.xml)
- [`main_menu.news.xml`](../port/assets/menus/ce/main_menu.news.xml)
- [`main_menu.profile_manager.port.xml`](../port/assets/menus/ce/main_menu.profile_manager.port.xml)
- [`main_menu.settings_select.multiplayer_setup.item_options_edit.port.xml`](../port/assets/menus/ce/main_menu.settings_select.multiplayer_setup.item_options_edit.port.xml)
- [`main_menu.settings_select.multiplayer_setup.player_options_edit.port.xml`](../port/assets/menus/ce/main_menu.settings_select.multiplayer_setup.player_options_edit.port.xml)
- [`main_menu.settings_select.multiplayer_setup.playlist_edit.firefight_edit.port.xml`](../port/assets/menus/ce/main_menu.settings_select.multiplayer_setup.playlist_edit.firefight_edit.port.xml)
- [`main_menu.settings_select.multiplayer_setup.teamplay_options_edit.port.xml`](../port/assets/menus/ce/main_menu.settings_select.multiplayer_setup.teamplay_options_edit.port.xml)
- [`main_menu.settings_select.multiplayer_setup.vehicle_options_edit.port.xml`](../port/assets/menus/ce/main_menu.settings_select.multiplayer_setup.vehicle_options_edit.port.xml)
- [`main_menu.settings_select.player_setup.player_profile_edit.audio_settings.sound_processing.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.audio_settings.sound_processing.xml)
- [`main_menu.settings_select.player_setup.player_profile_edit.audio_settings.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.audio_settings.xml)
- [`main_menu.settings_select.player_setup.player_profile_edit.controller_appearance.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.controller_appearance.xml)
- [`main_menu.settings_select.player_setup.player_profile_edit.controller_remapping.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.controller_remapping.xml)
- [`main_menu.settings_select.player_setup.player_profile_edit.controls_setup.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.controls_setup.xml)
- [`main_menu.settings_select.player_setup.player_profile_edit.credits.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.credits.xml)
- [`main_menu.settings_select.player_setup.player_profile_edit.gamepad_setup.dead_zones.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.gamepad_setup.dead_zones.xml)
- [`main_menu.settings_select.player_setup.player_profile_edit.gamepad_setup.gyro.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.gamepad_setup.gyro.xml)
- [`main_menu.settings_select.player_setup.player_profile_edit.gamepad_setup.layout.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.gamepad_setup.layout.xml)
- [`main_menu.settings_select.player_setup.player_profile_edit.gamepad_setup.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.gamepad_setup.xml)
- [`main_menu.settings_select.player_setup.player_profile_edit.gameplay.community.social.chat.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.gameplay.community.social.chat.xml)
- [`main_menu.settings_select.player_setup.player_profile_edit.gameplay.community.social.friends.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.gameplay.community.social.friends.xml)
- [`main_menu.settings_select.player_setup.player_profile_edit.gameplay.community.social.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.gameplay.community.social.xml)
- [`main_menu.settings_select.player_setup.player_profile_edit.gameplay.community.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.gameplay.community.xml)
- [`main_menu.settings_select.player_setup.player_profile_edit.gameplay.ragdolls.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.gameplay.ragdolls.xml)
- [`main_menu.settings_select.player_setup.player_profile_edit.gameplay.randomizer.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.gameplay.randomizer.xml)
- [`main_menu.settings_select.player_setup.player_profile_edit.gameplay.scoring.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.gameplay.scoring.xml)
- [`main_menu.settings_select.player_setup.player_profile_edit.gameplay.skulls.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.gameplay.skulls.xml)
- [`main_menu.settings_select.player_setup.player_profile_edit.gameplay.third_person.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.gameplay.third_person.xml)
- [`main_menu.settings_select.player_setup.player_profile_edit.gameplay.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.gameplay.xml)
- [`main_menu.settings_select.player_setup.player_profile_edit.network_setup.discord_account.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.network_setup.discord_account.xml)
- [`main_menu.settings_select.player_setup.player_profile_edit.network_setup.in_game.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.network_setup.in_game.xml)
- [`main_menu.settings_select.player_setup.player_profile_edit.network_setup.map_import_page.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.network_setup.map_import_page.xml)
- [`main_menu.settings_select.player_setup.player_profile_edit.network_setup.map_sharing.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.network_setup.map_sharing.xml)
- [`main_menu.settings_select.player_setup.player_profile_edit.network_setup.mcc_download.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.network_setup.mcc_download.xml)
- [`main_menu.settings_select.player_setup.player_profile_edit.network_setup.mcc_downloads.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.network_setup.mcc_downloads.xml)
- [`main_menu.settings_select.player_setup.player_profile_edit.network_setup.mcc_import.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.network_setup.mcc_import.xml)
- [`main_menu.settings_select.player_setup.player_profile_edit.network_setup.mcc_packages.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.network_setup.mcc_packages.xml)
- [`main_menu.settings_select.player_setup.player_profile_edit.network_setup.multiplayer_hud.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.network_setup.multiplayer_hud.xml)
- [`main_menu.settings_select.player_setup.player_profile_edit.network_setup.server_browser.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.network_setup.server_browser.xml)
- [`main_menu.settings_select.player_setup.player_profile_edit.network_setup.streamer_mode.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.network_setup.streamer_mode.xml)
- [`main_menu.settings_select.player_setup.player_profile_edit.network_setup.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.network_setup.xml)
- [`main_menu.settings_select.player_setup.player_profile_edit.video_settings.dynamic_lighting.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.video_settings.dynamic_lighting.xml)
- [`main_menu.settings_select.player_setup.player_profile_edit.video_settings.extra_effects.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.video_settings.extra_effects.xml)
- [`main_menu.settings_select.player_setup.player_profile_edit.video_settings.fov_viewmodels.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.video_settings.fov_viewmodels.xml)
- [`main_menu.settings_select.player_setup.player_profile_edit.video_settings.graphics.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.video_settings.graphics.xml)
- [`main_menu.settings_select.player_setup.player_profile_edit.video_settings.hdr_calibration.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.video_settings.hdr_calibration.xml)
- [`main_menu.settings_select.player_setup.player_profile_edit.video_settings.performance.xml`](../port/assets/menus/ce/main_menu.settings_select.player_setup.player_profile_edit.video_settings.performance.xml)

---

## 4. Custom UI Image Catalog (228 Tracked PNGs + Mirrors & Fonts)

### A. 3D Halo Horizon Background & Custom Chrome (`port/assets/menus/ce/shell/bitmaps/halo_bg/`, 23 newly added PNGs)
Loaded directly by `ui_ensure_halo_bg_bitmaps()` in [`source/interface/ui_widget.c`](../source/interface/ui_widget.c#L8169-L8194):

- **Scene, Sky, Planet & Terrain Layers (12):**
  - [`base_scene.png`](../port/assets/menus/ce/shell/bitmaps/halo_bg/base_scene.png) (2048×1024)
  - [`halo_ring_arch.png`](../port/assets/menus/ce/shell/bitmaps/halo_bg/halo_ring_arch.png) (2048×1024)
  - [`planet_surface.png`](../port/assets/menus/ce/shell/bitmaps/halo_bg/planet_surface.png) (1024×512)
  - [`planet_clouds.png`](../port/assets/menus/ce/shell/bitmaps/halo_bg/planet_clouds.png) (1024×512)
  - [`planet_atmos.png`](../port/assets/menus/ce/shell/bitmaps/halo_bg/planet_atmos.png) (512×512)
  - [`clouds_far.png`](../port/assets/menus/ce/shell/bitmaps/halo_bg/clouds_far.png) (1024×256)
  - [`clouds_near.png`](../port/assets/menus/ce/shell/bitmaps/halo_bg/clouds_near.png) (1024×256)
  - [`star_streak.png`](../port/assets/menus/ce/shell/bitmaps/halo_bg/star_streak.png) (256×64)
  - [`ground_seamless.png`](../port/assets/menus/ce/shell/bitmaps/halo_bg/ground_seamless.png) (1024×1024)
  - [`foliage_clusters.png`](../port/assets/menus/ce/shell/bitmaps/halo_bg/foliage_clusters.png) (4×4 placeholder)
  - [`valley_water.png`](../port/assets/menus/ce/shell/bitmaps/halo_bg/valley_water.png) (4×4 placeholder)
  - [`water_glints.png`](../port/assets/menus/ce/shell/bitmaps/halo_bg/water_glints.png) (4×4 placeholder)
- **3D Walking Halo Squad Sprite Sheets (5):**
  - [`char_0.png`](../port/assets/menus/ce/shell/bitmaps/halo_bg/char_0.png), [`char_1.png`](../port/assets/menus/ce/shell/bitmaps/halo_bg/char_1.png), [`char_2.png`](../port/assets/menus/ce/shell/bitmaps/halo_bg/char_2.png), [`char_3.png`](../port/assets/menus/ce/shell/bitmaps/halo_bg/char_3.png), [`char_4.png`](../port/assets/menus/ce/shell/bitmaps/halo_bg/char_4.png) (4 Marines + Master Chief, 512×512 4×4 walk cycles)
- **Custom High-Res UI Chrome Overlays (6):**
  - [`unsc_crest.png`](../port/assets/menus/ce/shell/bitmaps/halo_bg/unsc_crest.png)
  - [`footer_bar.png`](../port/assets/menus/ce/shell/bitmaps/halo_bg/footer_bar.png)
  - [`list_chevrons.png`](../port/assets/menus/ce/shell/bitmaps/halo_bg/list_chevrons.png)
  - [`social_card_frame.png`](../port/assets/menus/ce/shell/bitmaps/halo_bg/social_card_frame.png)
  - [`chat_bar_frame.png`](../port/assets/menus/ce/shell/bitmaps/halo_bg/chat_bar_frame.png)
  - [`chat_tab_active.png`](../port/assets/menus/ce/shell/bitmaps/halo_bg/chat_tab_active.png)

### B. Custom 3D Metallic Halo Logo (1 newly added PNG)
- [`halo_logo__0.png`](../port/assets/menus/ce/shell/main_menu/halo_logo__0.png)

### C. Shell UI Bitmaps (`port/assets/menus/ce/shell/bitmaps/`, 51 modified PNGs)
- **Alerts, Borders & Gradients (6):**
  - [`alert_bkd__0.png`](../port/assets/menus/ce/shell/bitmaps/alert_bkd__0.png), [`controller_border__0.png`](../port/assets/menus/ce/shell/bitmaps/controller_border__0.png), [`device_border__0.png`](../port/assets/menus/ce/shell/bitmaps/device_border__0.png), [`join_game_border__0.png`](../port/assets/menus/ce/shell/bitmaps/join_game_border__0.png), [`gradient__0.png`](../port/assets/menus/ce/shell/bitmaps/gradient__0.png), [`gradient_big__0.png`](../port/assets/menus/ce/shell/bitmaps/gradient_big__0.png)
- **Arrows (12):**
  - [`arrow_sm_down__0.png`](../port/assets/menus/ce/shell/bitmaps/arrow_sm_down__0.png), [`arrow_sm_down__1.png`](../port/assets/menus/ce/shell/bitmaps/arrow_sm_down__1.png)
  - [`arrow_sm_up__0.png`](../port/assets/menus/ce/shell/bitmaps/arrow_sm_up__0.png), [`arrow_sm_up__1.png`](../port/assets/menus/ce/shell/bitmaps/arrow_sm_up__1.png)
  - [`arrow_sm_left__0.png`](../port/assets/menus/ce/shell/bitmaps/arrow_sm_left__0.png), [`arrow_sm_left__1.png`](../port/assets/menus/ce/shell/bitmaps/arrow_sm_left__1.png), [`arrow_sm_left__2.png`](../port/assets/menus/ce/shell/bitmaps/arrow_sm_left__2.png), [`arrow_sm_left__3.png`](../port/assets/menus/ce/shell/bitmaps/arrow_sm_left__3.png)
  - [`arrow_sm_right__0.png`](../port/assets/menus/ce/shell/bitmaps/arrow_sm_right__0.png), [`arrow_sm_right__1.png`](../port/assets/menus/ce/shell/bitmaps/arrow_sm_right__1.png), [`arrow_sm_right__2.png`](../port/assets/menus/ce/shell/bitmaps/arrow_sm_right__2.png), [`arrow_sm_right__3.png`](../port/assets/menus/ce/shell/bitmaps/arrow_sm_right__3.png)
- **Lists, Options, Buttons & Spinners (22):**
  - [`list_field__0.png`](../port/assets/menus/ce/shell/bitmaps/list_field__0.png), [`list_item_bkd__0.png`](../port/assets/menus/ce/shell/bitmaps/list_item_bkd__0.png), [`list_item_bkd__1.png`](../port/assets/menus/ce/shell/bitmaps/list_item_bkd__1.png), [`list_item_bkd_top__0.png`](../port/assets/menus/ce/shell/bitmaps/list_item_bkd_top__0.png), [`list_item_bkd_top__1.png`](../port/assets/menus/ce/shell/bitmaps/list_item_bkd_top__1.png)
  - [`option_bkds__0.png`](../port/assets/menus/ce/shell/bitmaps/option_bkds__0.png), [`option_bkds__1.png`](../port/assets/menus/ce/shell/bitmaps/option_bkds__1.png), [`option_bkds_sm__0.png`](../port/assets/menus/ce/shell/bitmaps/option_bkds_sm__0.png), [`option_bkds_sm__1.png`](../port/assets/menus/ce/shell/bitmaps/option_bkds_sm__1.png), [`option_bkds_sm2__0.png`](../port/assets/menus/ce/shell/bitmaps/option_bkds_sm2__0.png), [`option_bkds_sm2__1.png`](../port/assets/menus/ce/shell/bitmaps/option_bkds_sm2__1.png)
  - [`sel_list_desc_bkd__0.png`](../port/assets/menus/ce/shell/bitmaps/sel_list_desc_bkd__0.png), [`sel_list_item_bkd__0.png`](../port/assets/menus/ce/shell/bitmaps/sel_list_item_bkd__0.png), [`sel_list_item_bkd__1.png`](../port/assets/menus/ce/shell/bitmaps/sel_list_item_bkd__1.png), [`sel_list_item_bkd__2.png`](../port/assets/menus/ce/shell/bitmaps/sel_list_item_bkd__2.png), [`sel_list_item_bkd_top__0.png`](../port/assets/menus/ce/shell/bitmaps/sel_list_item_bkd_top__0.png), [`sel_list_item_bkd_top__1.png`](../port/assets/menus/ce/shell/bitmaps/sel_list_item_bkd_top__1.png), [`sel_list_item_bkd_top__2.png`](../port/assets/menus/ce/shell/bitmaps/sel_list_item_bkd_top__2.png)
  - [`spinner_list_3_wide_item_background__0.png`](../port/assets/menus/ce/shell/bitmaps/spinner_list_3_wide_item_background__0.png), [`spinner_list_3_wide_item_background__1.png`](../port/assets/menus/ce/shell/bitmaps/spinner_list_3_wide_item_background__1.png)
  - [`text_button_background__0.png`](../port/assets/menus/ce/shell/bitmaps/text_button_background__0.png), [`text_button_background__1.png`](../port/assets/menus/ce/shell/bitmaps/text_button_background__1.png)
- **Server Browser Headers & Rows (11):**
  - [`server_header_background_0__0.png`](../port/assets/menus/ce/shell/bitmaps/server_header_background_0__0.png), [`server_header_background_0__1.png`](../port/assets/menus/ce/shell/bitmaps/server_header_background_0__1.png), [`server_header_background_1__0.png`](../port/assets/menus/ce/shell/bitmaps/server_header_background_1__0.png), [`server_header_background_1__1.png`](../port/assets/menus/ce/shell/bitmaps/server_header_background_1__1.png), [`server_header_background_2__0.png`](../port/assets/menus/ce/shell/bitmaps/server_header_background_2__0.png), [`server_header_background_2__1.png`](../port/assets/menus/ce/shell/bitmaps/server_header_background_2__1.png), [`server_header_background_3__0.png`](../port/assets/menus/ce/shell/bitmaps/server_header_background_3__0.png), [`server_header_background_3__1.png`](../port/assets/menus/ce/shell/bitmaps/server_header_background_3__1.png)
  - [`server_item_bkds__0.png`](../port/assets/menus/ce/shell/bitmaps/server_item_bkds__0.png), [`server_item_bkds__1.png`](../port/assets/menus/ce/shell/bitmaps/server_item_bkds__1.png), [`server_item_bkds__2.png`](../port/assets/menus/ce/shell/bitmaps/server_item_bkds__2.png)

### D. Shell Main Menu Items & Submenu Headers (`port/assets/menus/ce/shell/main_menu/`, 49 modified PNGs)
- **Main Menu Buttons (10):**
  - [`menu_load_campaign__0.png`](../port/assets/menus/ce/shell/main_menu/menu_load_campaign__0.png), [`menu_load_campaign__1.png`](../port/assets/menus/ce/shell/main_menu/menu_load_campaign__1.png)
  - [`menu_multiplayer__0.png`](../port/assets/menus/ce/shell/main_menu/menu_multiplayer__0.png), [`menu_multiplayer__1.png`](../port/assets/menus/ce/shell/main_menu/menu_multiplayer__1.png)
  - [`menu_profile__0.png`](../port/assets/menus/ce/shell/main_menu/menu_profile__0.png), [`menu_profile__1.png`](../port/assets/menus/ce/shell/main_menu/menu_profile__1.png)
  - [`menu_settings__0.png`](../port/assets/menus/ce/shell/main_menu/menu_settings__0.png), [`menu_settings__1.png`](../port/assets/menus/ce/shell/main_menu/menu_settings__1.png)
  - [`menu_quit__0.png`](../port/assets/menus/ce/shell/main_menu/menu_quit__0.png), [`menu_quit__1.png`](../port/assets/menus/ce/shell/main_menu/menu_quit__1.png)
- **Campaign Select Buttons & Header (9):**
  - [`header_load_game__0.png`](../port/assets/menus/ce/shell/main_menu/campaign_select/header_load_game__0.png)
  - [`item_back__0.png`](../port/assets/menus/ce/shell/main_menu/campaign_select/item_back__0.png), [`item_back__1.png`](../port/assets/menus/ce/shell/main_menu/campaign_select/item_back__1.png)
  - [`item_continue__0.png`](../port/assets/menus/ce/shell/main_menu/campaign_select/item_continue__0.png), [`item_continue__1.png`](../port/assets/menus/ce/shell/main_menu/campaign_select/item_continue__1.png)
  - [`item_load_game__0.png`](../port/assets/menus/ce/shell/main_menu/campaign_select/item_load_game__0.png), [`item_load_game__1.png`](../port/assets/menus/ce/shell/main_menu/campaign_select/item_load_game__1.png)
  - [`item_new_campaign__0.png`](../port/assets/menus/ce/shell/main_menu/campaign_select/item_new_campaign__0.png), [`item_new_campaign__1.png`](../port/assets/menus/ce/shell/main_menu/campaign_select/item_new_campaign__1.png)
- **Submenu Headers (30):**
  - [`header_choose_difficulty__0.png`](../port/assets/menus/ce/shell/main_menu/difficulty_select/header_choose_difficulty__0.png)
  - [`header_select_gametype__0.png`](../port/assets/menus/ce/shell/main_menu/gametype_select/header_select_gametype__0.png)
  - [`header_direct_ip__0.png`](../port/assets/menus/ce/shell/main_menu/multiplayer_type_select/direct_ip/header_direct_ip__0.png)
  - [`header_multiplayer__0.png`](../port/assets/menus/ce/shell/main_menu/multiplayer_type_select/header_multiplayer__0.png)
  - [`header_filters__0.png`](../port/assets/menus/ce/shell/main_menu/multiplayer_type_select/join_game/filters/header_filters__0.png)
  - [`header_internet__0.png`](../port/assets/menus/ce/shell/main_menu/multiplayer_type_select/join_game/header_internet__0.png)
  - [`header_lan__0.png`](../port/assets/menus/ce/shell/main_menu/multiplayer_type_select/join_game/header_lan__0.png)
  - [`header_select_map__0.png`](../port/assets/menus/ce/shell/main_menu/multiplayer_type_select/mp_map_select/header_select_map__0.png)
  - [`header_server_settings__0.png`](../port/assets/menus/ce/shell/main_menu/multiplayer_type_select/server_settings/header_server_settings__0.png)
  - [`header_select_profile__0.png`](../port/assets/menus/ce/shell/main_menu/player_profiles_select/header_select_profile__0.png)
  - [`header_indicator_options__0.png`](../port/assets/menus/ce/shell/main_menu/settings_select/multiplayer_setup/indicator_options_edit/header_indicator_options__0.png)
  - [`header_item_options__0.png`](../port/assets/menus/ce/shell/main_menu/settings_select/multiplayer_setup/item_options_edit/header_item_options__0.png)
  - [`header_gametype_name__0.png`](../port/assets/menus/ce/shell/main_menu/settings_select/multiplayer_setup/name_edit/header_gametype_name__0.png)
  - [`header_player_options__0.png`](../port/assets/menus/ce/shell/main_menu/settings_select/multiplayer_setup/player_options_edit/header_player_options__0.png)
  - [`header_rules__0.png`](../port/assets/menus/ce/shell/main_menu/settings_select/multiplayer_setup/playlist_edit/game_type_select/header_rules__0.png)
  - [`header_edit_multiplayer_gametype__0.png`](../port/assets/menus/ce/shell/main_menu/settings_select/multiplayer_setup/playlist_edit/header_edit_multiplayer_gametype__0.png)
  - [`header_set_options__0.png`](../port/assets/menus/ce/shell/main_menu/settings_select/multiplayer_setup/playlist_edit/header_set_options__0.png)
  - [`header_select_gametype_to_edit__0.png`](../port/assets/menus/ce/shell/main_menu/settings_select/multiplayer_setup/playlist_select/header_select_gametype_to_edit__0.png)
  - [`header_teamplay_options__0.png`](../port/assets/menus/ce/shell/main_menu/settings_select/multiplayer_setup/teamplay_options_edit/header_teamplay_options__0.png)
  - [`header_vehicle_options__0.png`](../port/assets/menus/ce/shell/main_menu/settings_select/multiplayer_setup/vehicle_options_edit/header_vehicle_options__0.png)
  - [`header_profile_audio_settings__0.png`](../port/assets/menus/ce/shell/main_menu/settings_select/player_setup/player_profile_edit/audio_settings/header_profile_audio_settings__0.png)
  - [`header_profile_color__0.png`](../port/assets/menus/ce/shell/main_menu/settings_select/player_setup/player_profile_edit/color_edit/header_profile_color__0.png)
  - [`header_profile_controller_setting__0.png`](../port/assets/menus/ce/shell/main_menu/settings_select/player_setup/player_profile_edit/controller_edit/header_profile_controller_setting__0.png)
  - [`header_profile_controls_settings__0.png`](../port/assets/menus/ce/shell/main_menu/settings_select/player_setup/player_profile_edit/controls_setup/header_profile_controls_settings__0.png)
  - [`header_edit_profile_settings__0.png`](../port/assets/menus/ce/shell/main_menu/settings_select/player_setup/player_profile_edit/header_edit_profile_settings__0.png)
  - [`header_profile_mouse_settings__0.png`](../port/assets/menus/ce/shell/main_menu/settings_select/player_setup/player_profile_edit/mouse_settings/header_profile_mouse_settings__0.png)
  - [`header_profile_name__0.png`](../port/assets/menus/ce/shell/main_menu/settings_select/player_setup/player_profile_edit/name_edit/header_profile_name__0.png)
  - [`header_profile_network_settings__0.png`](../port/assets/menus/ce/shell/main_menu/settings_select/player_setup/player_profile_edit/network_setup/header_profile_network_settings__0.png)
  - [`header_profile_video_settings__0.png`](../port/assets/menus/ce/shell/main_menu/settings_select/player_setup/player_profile_edit/video_settings/header_profile_video_settings__0.png)
  - [`header_load_level__0.png`](../port/assets/menus/ce/shell/main_menu/solo_level_select/header_load_level__0.png)

### E. Port / Content Extended UI Bitmaps (`port/assets/menus/ce/port/`, 70 modified PNGs)
- **Gamemode Name Input Box (2):**
  - [`name_input_box__0.png`](../port/assets/menus/ce/port/gamemode/name_input_box__0.png), [`name_input_box__1.png`](../port/assets/menus/ce/port/gamemode/name_input_box__1.png)
- **Main Menu & Mode Buttons (20):**
  - [`menu_daily__0.png`](../port/assets/menus/ce/port/main_menu/menu_daily__0.png), [`menu_daily__1.png`](../port/assets/menus/ce/port/main_menu/menu_daily__1.png)
  - [`menu_firefight__0.png`](../port/assets/menus/ce/port/main_menu/menu_firefight__0.png), [`menu_firefight__1.png`](../port/assets/menus/ce/port/main_menu/menu_firefight__1.png)
  - [`menu_firefight_variants__0.png`](../port/assets/menus/ce/port/main_menu/menu_firefight_variants__0.png), [`menu_firefight_variants__1.png`](../port/assets/menus/ce/port/main_menu/menu_firefight_variants__1.png)
  - [`menu_forge__0.png`](../port/assets/menus/ce/port/main_menu/menu_forge__0.png), [`menu_forge__1.png`](../port/assets/menus/ce/port/main_menu/menu_forge__1.png)
  - [`menu_mods__0.png`](../port/assets/menus/ce/port/main_menu/menu_mods__0.png), [`menu_mods__1.png`](../port/assets/menus/ce/port/main_menu/menu_mods__1.png)
  - [`menu_play__0.png`](../port/assets/menus/ce/port/main_menu/menu_play__0.png), [`menu_play__1.png`](../port/assets/menus/ce/port/main_menu/menu_play__1.png)
  - [`menu_single_player__0.png`](../port/assets/menus/ce/port/main_menu/menu_single_player__0.png), [`menu_single_player__1.png`](../port/assets/menus/ce/port/main_menu/menu_single_player__1.png)
  - [`menu_solo__0.png`](../port/assets/menus/ce/port/main_menu/menu_solo__0.png), [`menu_solo__1.png`](../port/assets/menus/ce/port/main_menu/menu_solo__1.png)
  - [`menu_tag_injector__0.png`](../port/assets/menus/ce/port/main_menu/menu_tag_injector__0.png), [`menu_tag_injector__1.png`](../port/assets/menus/ce/port/main_menu/menu_tag_injector__1.png)
  - [`menu_theater__0.png`](../port/assets/menus/ce/port/main_menu/menu_theater__0.png), [`menu_theater__1.png`](../port/assets/menus/ce/port/main_menu/menu_theater__1.png)
- **Port Submenu Headers (27):**
  - [`header_randomizer.png`](../port/assets/menus/ce/port/main_menu/difficulty_select/randomizer/header_randomizer.png)
  - [`header_skulls.png`](../port/assets/menus/ce/port/main_menu/difficulty_select/skulls/header_skulls.png)
  - [`header_maps.png`](../port/assets/menus/ce/port/main_menu/map_manager/header_maps.png)
  - [`header_mods.png`](../port/assets/menus/ce/port/main_menu/mods/header_mods.png)
  - [`header_player_2.png`](../port/assets/menus/ce/port/main_menu/multiplayer_type_select/coop/header_player_2.png)
  - [`header_firefight.png`](../port/assets/menus/ce/port/main_menu/multiplayer_type_select/header_firefight.png)
  - [`header_forge.png`](../port/assets/menus/ce/port/main_menu/multiplayer_type_select/header_forge.png)
  - [`header_standard.png`](../port/assets/menus/ce/port/main_menu/multiplayer_type_select/header_standard.png)
  - [`header_direct_link.png`](../port/assets/menus/ce/port/main_menu/multiplayer_type_select/join_game/header_direct_link.png)
  - [`header_password.png`](../port/assets/menus/ce/port/main_menu/multiplayer_type_select/join_game/header_password.png)
  - [`header_server_browser.png`](../port/assets/menus/ce/port/main_menu/multiplayer_type_select/join_game/header_server_browser.png)
  - [`header_add_player.png`](../port/assets/menus/ce/port/main_menu/multiplayer_type_select/lobby/header_add_player.png)
  - [`header_lobby.png`](../port/assets/menus/ce/port/main_menu/multiplayer_type_select/lobby/header_lobby.png)
  - [`header_bots_options.png`](../port/assets/menus/ce/port/main_menu/multiplayer_type_select/server_settings/bots_options/header_bots_options.png)
  - [`header_coop_options.png`](../port/assets/menus/ce/port/main_menu/multiplayer_type_select/server_settings/coop_options/header_coop_options.png)
  - [`header_ff_round_objectives.png`](../port/assets/menus/ce/port/main_menu/multiplayer_type_select/server_settings/ff_round_objectives/header_ff_round_objectives.png)
  - [`header_ff_set_objectives.png`](../port/assets/menus/ce/port/main_menu/multiplayer_type_select/server_settings/ff_set_objectives/header_ff_set_objectives.png)
  - [`header_fork_settings.png`](../port/assets/menus/ce/port/main_menu/multiplayer_type_select/server_settings/fork_settings/header_fork_settings.png)
  - [`header_game_settings.png`](../port/assets/menus/ce/port/main_menu/multiplayer_type_select/server_settings/game_settings/header_game_settings.png)
  - [`header_lobby_settings.png`](../port/assets/menus/ce/port/main_menu/multiplayer_type_select/server_settings/lobby_settings/header_lobby_settings.png)
  - [`header_map_content.png`](../port/assets/menus/ce/port/main_menu/multiplayer_type_select/server_settings/map_content/header_map_content.png)
  - [`header_map_share_options.png`](../port/assets/menus/ce/port/main_menu/multiplayer_type_select/server_settings/map_share_options/header_map_share_options.png)
  - [`header_objective_settings.png`](../port/assets/menus/ce/port/main_menu/multiplayer_type_select/server_settings/objective_settings/header_objective_settings.png)
  - [`header_voice_options.png`](../port/assets/menus/ce/port/main_menu/multiplayer_type_select/server_settings/voice_options/header_voice_options.png)
  - [`header_gameplay.png`](../port/assets/menus/ce/port/main_menu/settings_select/player_setup/player_profile_edit/gameplay/header_gameplay.png)
  - [`header_social.png`](../port/assets/menus/ce/port/main_menu/social/header_social.png)
  - [`header_theater.png`](../port/assets/menus/ce/port/main_menu/theater/header_theater.png)
- **Pause Menu & Objectives Frames (18):**
  - [`objectives_left__0.png`](../port/assets/menus/ce/port/pause/objectives_left__0.png), [`objectives_left__1.png`](../port/assets/menus/ce/port/pause/objectives_left__1.png), [`objectives_center__0.png`](../port/assets/menus/ce/port/pause/objectives_center__0.png), [`objectives_center__1.png`](../port/assets/menus/ce/port/pause/objectives_center__1.png), [`objectives_right__0.png`](../port/assets/menus/ce/port/pause/objectives_right__0.png), [`objectives_right__1.png`](../port/assets/menus/ce/port/pause/objectives_right__1.png)
  - [`pausebox_left__0.png`](../port/assets/menus/ce/port/pause/pausebox_left__0.png), [`pausebox_left__1.png`](../port/assets/menus/ce/port/pause/pausebox_left__1.png), [`pausebox_left__2.png`](../port/assets/menus/ce/port/pause/pausebox_left__2.png), [`pausebox_left__3.png`](../port/assets/menus/ce/port/pause/pausebox_left__3.png)
  - [`pausebox_center__0.png`](../port/assets/menus/ce/port/pause/pausebox_center__0.png), [`pausebox_center__1.png`](../port/assets/menus/ce/port/pause/pausebox_center__1.png), [`pausebox_center__2.png`](../port/assets/menus/ce/port/pause/pausebox_center__2.png), [`pausebox_center__3.png`](../port/assets/menus/ce/port/pause/pausebox_center__3.png)
  - [`pausebox_right__0.png`](../port/assets/menus/ce/port/pause/pausebox_right__0.png), [`pausebox_right__1.png`](../port/assets/menus/ce/port/pause/pausebox_right__1.png), [`pausebox_right__2.png`](../port/assets/menus/ce/port/pause/pausebox_right__2.png), [`pausebox_right__3.png`](../port/assets/menus/ce/port/pause/pausebox_right__3.png)
- **Records & Skulls (3):**
  - [`badge_gradient__0.png`](../port/assets/menus/ce/port/records/badge_gradient__0.png)
  - [`option__0.png`](../port/assets/menus/ce/port/skulls/option__0.png), [`option__1.png`](../port/assets/menus/ce/port/skulls/option__1.png)

### F. Custom Title & Header Art (`port/assets/titles/`, 34 modified PNGs)
- [`4way_profile_select__header_select_profile__0.png`](../port/assets/titles/4way_profile_select__header_select_profile__0.png)
- [`advanced_controls__header_advanced_controls__0.png`](../port/assets/titles/advanced_controls__header_advanced_controls__0.png)
- [`color_edit__header_profile_color__0.png`](../port/assets/titles/color_edit__header_profile_color__0.png)
- [`controller_edit__header_profile_controller_setting__0.png`](../port/assets/titles/controller_edit__header_profile_controller_setting__0.png)
- [`coop__header_select_profile_player_1__0.png`](../port/assets/titles/coop__header_select_profile_player_1__0.png)
- [`coop__header_select_profile_player_2__0.png`](../port/assets/titles/coop__header_select_profile_player_2__0.png)
- [`difficulty_select__header_choose_difficulty__0.png`](../port/assets/titles/difficulty_select__header_choose_difficulty__0.png)
- [`game_type_select__header_rules__0.png`](../port/assets/titles/game_type_select__header_rules__0.png)
- [`gametype_select__header_select_gametype__0.png`](../port/assets/titles/gametype_select__header_select_gametype__0.png)
- [`indicator_options_edit__header_indicator_options__0.png`](../port/assets/titles/indicator_options_edit__header_indicator_options__0.png)
- [`item_options_edit__header_item_options__0.png`](../port/assets/titles/item_options_edit__header_item_options__0.png)
- [`main_menu__menu_game_demos__0.png`](../port/assets/titles/main_menu__menu_game_demos__0.png), [`main_menu__menu_game_demos__1.png`](../port/assets/titles/main_menu__menu_game_demos__1.png)
- [`main_menu__menu_load_campaign__0.png`](../port/assets/titles/main_menu__menu_load_campaign__0.png), [`main_menu__menu_load_campaign__1.png`](../port/assets/titles/main_menu__menu_load_campaign__1.png)
- [`main_menu__menu_multiplayer__0.png`](../port/assets/titles/main_menu__menu_multiplayer__0.png), [`main_menu__menu_multiplayer__1.png`](../port/assets/titles/main_menu__menu_multiplayer__1.png)
- [`main_menu__menu_settings__0.png`](../port/assets/titles/main_menu__menu_settings__0.png), [`main_menu__menu_settings__1.png`](../port/assets/titles/main_menu__menu_settings__1.png)
- [`mp_map_select__header_select_map__0.png`](../port/assets/titles/mp_map_select__header_select_map__0.png)
- [`multiplayer_type_select__header_multiplayer__0.png`](../port/assets/titles/multiplayer_type_select__header_multiplayer__0.png)
- [`name_edit__header_gametype_name__0.png`](../port/assets/titles/name_edit__header_gametype_name__0.png)
- [`name_edit__header_profile_name__0.png`](../port/assets/titles/name_edit__header_profile_name__0.png)
- [`player_options_edit__header_player_options__0.png`](../port/assets/titles/player_options_edit__header_player_options__0.png)
- [`player_profile_edit__header_edit_profile_settings__0.png`](../port/assets/titles/player_profile_edit__header_edit_profile_settings__0.png)
- [`player_profiles_select__header_select_profile__0.png`](../port/assets/titles/player_profiles_select__header_select_profile__0.png)
- [`player_setup__header_select_profile_to_edit__0.png`](../port/assets/titles/player_setup__header_select_profile_to_edit__0.png)
- [`playlist_edit__header_edit_multiplayer_gametype__0.png`](../port/assets/titles/playlist_edit__header_edit_multiplayer_gametype__0.png)
- [`playlist_edit__header_set_options__0.png`](../port/assets/titles/playlist_edit__header_set_options__0.png)
- [`playlist_select__header_select_gametype_to_edit__0.png`](../port/assets/titles/playlist_select__header_select_gametype_to_edit__0.png)
- [`pregame__header_enlisted_players__0.png`](../port/assets/titles/pregame__header_enlisted_players__0.png), [`pregame__header_enlisted_players__1.png`](../port/assets/titles/pregame__header_enlisted_players__1.png)
- [`server_list__header_found_games__0.png`](../port/assets/titles/server_list__header_found_games__0.png)
- [`solo_level_select__header_load_level__0.png`](../port/assets/titles/solo_level_select__header_load_level__0.png)

### G. Untracked Horizon Mirrors & Faber Runtime UI Assets (Local Workspace Only)
- `port/forge/assets/ui/halo_bg/` — Mirror of the 17 Horizon scene/planet/cloud/ground/character PNGs (`base_scene.png`, `char_0.png`–`char_4.png`, `clouds_far.png`, `clouds_near.png`, `foliage_clusters.png`, `ground_seamless.png`, `halo_ring_arch.png`, `planet_atmos.png`, `planet_clouds.png`, `planet_surface.png`, `star_streak.png`, `valley_water.png`, `water_glints.png`).
- `Faber_data/ui/` — Runtime mirror of those 17 `halo_bg/*.png` layers plus Faber's UI definition and panel PNGs:
  - `Faber_data/ui/forge_ui.xml`
  - `Faber_data/ui/escape_menu_background.png`, `Faber_data/ui/panel_top_bar.png`, `Faber_data/ui/panel_bottom_bar.png`, `Faber_data/ui/panel_modal.png`, `Faber_data/ui/panel_preview.png`, `Faber_data/ui/panel_spawn_menu.png`

### H. Fonts Used by `tools/generate_mcc_ui_assets.py`
- [`OpenCE-Regular.ttf`](../port/assets/fonts/OpenCE-Regular.ttf), [`Overpass-900.ttf`](../port/assets/fonts/Overpass-900.ttf), [`Overpass-750.ttf`](../port/assets/fonts/Overpass-750.ttf) (plus [`fonts.json`](../port/assets/fonts/fonts.json))

---

> **Note:** The original external AI-generated `.jpg` sheets referenced at the top of `tools/generate_halo_horizon_assets.py` and `tools/generate_mcc_ui_assets.py` are no longer present in the external scratch directory—only their processed PNG outputs inside the repository remain.
