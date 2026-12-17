> Proposta histórica do MOSAICO, aguardando revisão. As instruções de execução estão suspensas.

# Implementation Plan — SketchUp 2027 Offset Tool (`F`) Full Parity

## Goal Description
Upgrade BlenderSKP's **Offset (`F`)** tool (`tool_offset.py`, `cad_geometry.py`, `cursors.py`) to match the live SketchUp 2027 Pro (`27.0.300`, `COffsetTool`) technical report from `MOSAICO-VM`:

- Replace the approximate radial-scale preview with **exact constant-perpendicular mitered polygon offsetting**.
- Implement **Trim Overlap** (default: removes collapsed edges & splits pinched concave waists into clean non-intersecting loops — zero bow-ties!) + **`Alt` toggle (`Allow Overlap`)**.
- Match SketchUp 2027 visual feedback: **`#0001FF` 8×8 stipple hover** + **sliding red `On Edge` square marker** on the nearest contour edge + **black live offset contour** + **dashed black measurement guide line** + **external 3D snap projection**.
- Support all SketchUp 2027 target modes: free hover on any flat face (including **holed Virtual Faces**), **1 pre-selected face**, and **≥2 simply-connected coplanar edges** (both open chains like L/U and closed inner hole loops — rejecting 1 isolated edge, T-junctions, non-coplanar sets, and curved/smoothed surfaces).
- Add **Click-Move-Click & Click-Drag-Release**, **double-click repeat**, **zero-distance guard**, and **retroactive VCB distance entry** (with negative values flipping inward ↔ outward).

---

## Proposed Changes

### 1. Exact 2D Offset Engine & Topology Builders (`cad_geometry.py`)

#### [MODIFY] [cad_geometry.py](../../blenderskp/tools/cad_geometry.py)
- **Exact Constant-Perpendicular 2D Offset Solver (`offset_polygon_2d(poly_2d, signed_dist, trim_overlap=True)`):**
  - Given a CCW 2D polygon `poly_2d` and `signed_dist` (`> 0` inward, `< 0` outward):
  - **Raw Miter Mode (`trim_overlap=False`, `Alt = Allow Overlap`):** exact line-line intersection of adjacent perpendicularly shifted edges (`o_i = ±d · (n_P × t_i)`), preserving acute miter extensions without beveling.
  - **Trim Overlap Mode (`trim_overlap=True`, default):**
    - Event-driven iterative advancing solver (straight-skeleton step):
      1. Computes exact collapse distance `t_edge` for every edge shrinking toward length `<= 0` (when adjacent miter rays converge before reaching `remaining_dist`).
      2. Advances to the earliest edge collapse event `t_step = min(remaining_dist, t_min)`, removes collapsed 0-length edge(s), and continues advancing cleanly (eliminates bow-ties on short edges, narrow walls, and L/U corners!).
      3. Detects reflex-vertex / opposite-edge self-intersections (concave waist pinch) on the resulting loop and splits cleanly into **2+ simple CCW non-overlapping loops** (discarding inverted negative-area loops; returns `[]` if the polygon collapses completely so preview vanishes cleanly instead of inverting!).
- **Open Edge Chain Offset (`offset_open_chain_2d(pts_2d, signed_dist, trim_overlap=True)`):**
  - Shifts each segment of an open chain perpendicularly by `signed_dist`, miters interior joints cleanly (collapsing short interior edges when `trim_overlap=True`), and terminates start/end points perpendicularly to the first/last segment.
- **Upgraded `offset_face(obj, face_index, distance, *, trim_overlap=True)`:**
  - Expands `face_index` to its full Virtual Face (`get_virtual_face`) so Offset works seamlessly on **holed faces** (offsetting their `outer_loop`) as well as simple faces!
  - **Fast exact path** for simple convex non-collapsed single-BMFace offsets (`len(vfaces) == 1`, `len(out_loops) == 1`, `len(out_loops[0]) == len(orig_verts)`): keeps `test_cad_robustness.py` 100% compatible (`5` faces on a quad, hidden radial `skp_bridge_edge = 1` on rim miters so Push/Pull extrudes the whole rim as 1 Virtual Face!).
  - **General multi-loop / concave / collapsed-edge path (`trim_overlap=True`):**
    - **Inward (`distance > 0`):** builds each resulting inner loop as a clean inner face + rebuilds the surrounding holed Virtual Face via `_rebuild_holed_virtual_face` (preserving existing holes & hidden bridges!).
    - **Outward (`distance < 0`):** builds the clean outer annular Virtual Face between `orig_outer` and `new_outer` with inherited orientation (`eff_n`) and hidden `skp_bridge_edge = 1` bridges (so zero visible diagonals!).
- **New `validate_offset_edge_selection(obj, edge_indices)` & `offset_edge_chain(context, obj, edge_indices, distance, *, trim_overlap=True)`:**
  - Validates `len(edges) >= 2`, strict coplanarity (`plane_dist < 1e-4`), single connected component, max vertex degree `<= 2` (rejects T-junctions & disconnected pairs), and returns `(is_closed, ordered_world_pts, plane_normal)` or an exact error message (`"You must first select a single face or two or more simply connected, coplanar edges."`).
  - Commits closed loops (e.g. offsetting an inner hole loop) via planar face cut / `add_polygon_face`, and open chains via `add_line_segment` (auto-splitting any coplanar host face they cross or leaving clean coplanar edges in space).

---

### 2. SketchUp 2027 Interactive Offset Tool & Cursor Badge (`tool_offset.py`, `cursors.py`)

#### [MODIFY] [tool_offset.py](../../blenderskp/tools/tool_offset.py)
- **Authentic Hover Feedback:**
  - Uses **`OVERLAY_STATE.stipple_polys`** (`#0001FF` 8×8 staggered stipple, identical to Select & Push/Pull) instead of the old orange quad!
  - Computes the closest point on the hovered face's `outer_loop` edges and draws SketchUp's sliding **red `SQUARE` `On Edge` marker** (`COL_ON_EDGE`) as the measurement anchor!
  - Rejects closed Groups/Components (`"Group/Component — Double-click to edit"`) and curved/smoothed surfaces (`is_face_curved_or_smoothed` → `"Cannot Offset curved or smoothed surfaces"`).
- **Pre-Selection Handling:**
  - On invoke / click, checks for:
    1. **1 pre-selected face** (in Object Mode loose mesh or Edit Mode) → allows clicking anywhere to start measuring offset.
    2. **≥2 pre-selected edges** → validates via `validate_offset_edge_selection`; if valid, highlights the chain and offsets it (both open chains and closed inner hole loops!); if invalid (e.g. 1 edge or T-junction), shows SketchUp's official message `"Select a single face or 2+ simply connected coplanar edges"`.
- **Exact Live Drag Preview & Measurement:**
  - Measures true signed perpendicular distance from the clicked `On Edge` anchor (projected onto the anchor edge's inward normal in the face plane; supports **external 3D snaps** via `_find_screen_snap` projected into the face plane!).
  - Draws the **exact mitered/trimmed offset loop(s)** in crisp **black (`#000000`, 1.8px)** + a **dashed black measurement guide line** from the clicked `On Edge` anchor to the cursor's offset target point!
  - If Trim Overlap collapses the polygon completely (`loops == []`), hides the contour preview and shows `"Offset collapsed"` (never draws an inverted polygon!).
- **Modifiers, VCB, Click-Drag-Release & Repeat:**
  - **`Alt` toggle:** switches between **Trim Overlap** (default, hint: `"Pick point to define offset or enter value. Alt = Allow overlap."`) and **Allow Overlap** (hint: `"Pick point to define offset or enter value. Alt = Trim overlap."`), updating the live preview immediately.
  - **Zero-distance guard:** typing `0` + Enter shows `"A zero length offset is not allowed."` and stays active.
  - **Retroactive VCB:** stores pre-commit BMesh snapshot (`_snapshot_mesh_bm` / `_restore_mesh_bm`) so typing a new distance (positive or negative!) + Enter right after confirming immediately updates the offset!
  - **Click-Move-Click & Click-Drag-Release** (`moved_px > 6.0`) + **Double-click repeat** (repeats `last_offset_dist` with its exact inward/outward sign).
  - Properly passes through UI regions (`UI`, `TOOLS`, `TOOL_HEADER`, `HEADER`) and respects `is_sketchup_context` / `active_tool == 'OFFSET'`.

#### [MODIFY] [cursors.py](../../blenderskp/cursors.py)
- Show `"Ov"` modifier pill on the `OFFSET` cursor mini-icon when `Alt` (Allow Overlap) is active.

---

## Verification Plan

### Automated Tests
1. **New dedicated suite `test_offset_skp2027.py`** (Headless + GUI in Blender 5.3.0 with isolated `BLENDER_USER_CONFIG`):
   - **Constant perpendicular miter math:** non-square 10×2m rectangle inset by `0.5m` produces exact `9×1m` inner rectangle (NOT distorted radial scale!).
   - **Trim Overlap (default) vs Allow Overlap (`Alt`):**
     - L-shaped polygon inset cleanly trims collapsed inner notch without bow-ties.
     - Dumbbell / pinched concave polygon splits cleanly into **2 independent inner loops** when the waist collapses!
     - Over-large inward distance collapses cleanly to `[]` (no inverted polygon!).
     - `trim_overlap=False` returns raw miter intersection points.
   - **Topology & Virtual Faces:**
     - Inward offset on a face creates 2 Virtual Faces (outer frame with hidden bridges + inner face ready for Push/Pull).
     - Outward offset on a face creates annular rim with inherited normal and hidden bridges.
     - Offset on a **holed face** offsets its `outer_loop` without corrupting the existing hole.
     - Offset of a **24-segment circle** preserves 24 concentric segments (`R' = R ± d`), and subsequent Push/Pull automatically marks its side walls `soft + smooth`!
   - **Pre-selected Edge Chains:**
     - Open 2-edge L-chain offsets cleanly with exact miter corner and perpendicular endpoints.
     - Closed inner hole loop pre-selection offsets the inner loop cleanly.
     - Rejects 1 isolated edge and T-junctions (degree 3).
   - **Curved-surface guard:** rejects cylinder side wall (`is_face_curved_or_smoothed == True`).
   - **Visual GUI Screenshot:** Capture and inspect live GUI screenshot showing Offset `#0001FF` stipple hover + red `On Edge` marker + live black offset contour + dashed measurement guide line on an L-shaped face + concentric circle offset!
2. **Full Blender 5.3.0 Regression:** Run all 23 suites (`set -e -o pipefail`), repackage `dist/blenderskp-0.1.0.zip`, reinstall via Flatpak Blender CLI, sync `bl_app_templates_user/BlenderSKP/`, and update `walkthrough.md`.

### Manual Verification
1. Press **`F` (Offset)** and hover over a rectangle, an L-shape, and a circle: confirm `#0001FF` stipple hover + sliding red square `On Edge` marker.
2. Drag inward on an L-shape past the narrow leg width: confirm clean Trim Overlap (no bow-ties!), press `Alt` to verify Allow Overlap toggle, and type an exact distance (or negative distance) in `Measurements` right after clicking to verify retroactive VCB.
3. Pre-select 2 connected edges in L (or an inner hole loop), press `F`, and drag to confirm edge-chain offsetting.
