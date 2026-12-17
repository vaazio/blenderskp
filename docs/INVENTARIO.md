# Inventário funcional

SketchUp 27.0.300 en-US · [dados locais](evidencias/skp27.json) · [índice de ajuda](pesquisas/ajuda.md). O ID identifica o recurso local. A presença no catálogo não comprova que o comando esteja habilitado.

<a id="inf"></a>
## INF · isolamento da extensão

[INF](CRONOGRAMA.md#inf) · INF-01 a INF-07 · mode_manager.py · test_workspace_isolation

Leituras sugeridas · [Getting Started in SketchUp](https://help.sketchup.com/en/sketchup/getting-started-sketchup) · [SketchUp Hardware and Software Requirements](https://help.sketchup.com/en/sketchup/system-requirements) · [Improving Performance](https://help.sketchup.com/en/sketchup/improving-performance) · [Using SketchUp in Virtual Environments](https://help.sketchup.com/en/sketchup/virtualization) · [Developing Tools with the SketchUp Ruby API and Console](https://help.sketchup.com/en/sketchup/developing-tools-sketchup-ruby-api-and-console)

Sistema transversal ou fluxo composto. Ver critérios individuais no cronograma.

<a id="ctx"></a>
## CTX · contexto mínimo de edição

[CTX](CRONOGRAMA.md#ctx) · CTX-01 a CTX-06 · mode_manager.py · tool_select.py

Leituras sugeridas · [Grouping Geometry](https://help.sketchup.com/en/sketchup/grouping-geometry) · [Editing Components](https://help.sketchup.com/en/sketchup/editing-components)

- 21202 · Close Group/Component · `edit/close group/component`
- 21586 · Hide Rest of Model · `view/component edit/hide rest of model`
- 21587 · Hide Similar Components · `view/component edit/hide similar components`

<a id="ui"></a>
## UI · janela e barras

[UI](CRONOGRAMA.md#ui) · UI-01 a UI-09 · ui/toolbar.py · ui/tray_overlay.py · test_immersive

Leituras sugeridas · [Navigating the SketchUp Interface](https://help.sketchup.com/en/sketchup/user-interface) · [Model Templates](https://help.sketchup.com/en/sketchup/setting-templates) · [Toolbars](https://help.sketchup.com/en/sketchup/toolbars) · [Dialog Boxes and Trays](https://help.sketchup.com/en/sketchup/dialog-boxes-and-trays) · [Preferences](https://help.sketchup.com/en/sketchup/preferences) · [Accessibility](https://help.sketchup.com/en/sketchup/accessibility-0) · [Voluntary Product Accessibility Template (VPAT)](https://help.sketchup.com/en/sketchup/vpat) · [Searching in SketchUp](https://help.sketchup.com/en/sketchup/search-tools-commands-and-extensions)

- 21415 · View Crosshairs · `display crosshairs`
- 35026 · Home · `home tab`
- 35005 · Settings · `launch settings`
- 35003 · Reset Shortcuts · `reset shortcuts`
- 24488 · Search SketchUp · `search`
- 10522 · View Axes · `view/axes`
- 24491 · View Grid · `view/grid`
- 24182 · Welcome to SketchUp · `welcome to sketchup`
- 10521 · View Preferences · `view preferences`
- 40000 · Open Workspace Settings · `workspace preferences`
- 40002 · Open Shortcuts Settings · `shortcuts preferences`
- 40003 · Open Accessibility Settings · `accessibility preferences`
- 40008 · Configure Workspace · `workspace editor`

<a id="hud"></a>
## HUD · retorno durante o gesto

[HUD](CRONOGRAMA.md#hud) · HUD-01 a HUD-06 · cursors.py · vcb.py · ui/statusbar.py

Leituras sugeridas · [Navigating the SketchUp Interface](https://help.sketchup.com/en/sketchup/user-interface) · [Dialog Boxes and Trays](https://help.sketchup.com/en/sketchup/dialog-boxes-and-trays) · [I Lost My SketchUp Status Bar (PC)](https://help.sketchup.com/en/sketchup/i-lost-my-sketchup-status-bar-pc)

Sistema transversal ou fluxo composto. Ver critérios individuais no cronograma.

<a id="evt"></a>
## EVT · eventos compartilhados

[EVT](CRONOGRAMA.md#evt) · EVT-01 a EVT-09 · keymap_manager.py · test_shortcuts

Leituras sugeridas · [Shortcuts](https://help.sketchup.com/en/sketchup/shortcuts) · [Using Your Mouse](https://help.sketchup.com/en/sketchup/using-your-mouse)

Sistema transversal ou fluxo composto. Ver critérios individuais no cronograma.

<a id="und"></a>
## UND · histórico

[UND](CRONOGRAMA.md#und) · UND-01 a UND-06 · tool_line.py · tool_pushpull.py

Leituras sugeridas · [Erasing and Undoing](https://help.sketchup.com/en/sketchup/erasing-and-undoing)

- 57644 · Redo · `edit/redo`
- 57643 · Undo · `edit/undo`

<a id="nav"></a>
## NAV · câmera

[NAV](CRONOGRAMA.md#nav) · NAV-01 a NAV-11 · tool_navigation.py · test_navigation_and_selection_skp2021

Leituras sugeridas · [Viewing a Model](https://help.sketchup.com/en/sketchup/viewing-model) · [Using Your Mouse](https://help.sketchup.com/en/sketchup/using-your-mouse)

- 21035 · Align View · `align view`
- 21494 · Field of View · `camera/field of view` · ajuda local
- 10508 · Orbit · `camera/orbit` · ajuda local
- 10523 · Pan · `camera/pan` · ajuda local
- 10630 · Parallel Projection · `camera/parallel`
- 10519 · Perspective · `camera/perspective`
- 10509 · Zoom · `camera/zoom` · ajuda local
- 10527 · Zoom Extents · `camera/zoom extents`
- 10526 · Zoom Window · `camera/zoom window` · ajuda local
- 10505 · Back View · `view/back`
- 10506 · Bottom View · `view/bottom`
- 10502 · Front View · `view/front`
- 10507 · Isometric View · `view/iso`
- 10504 · Left View · `view/left`
- 10503 · Right View · `view/right`
- 10501 · Top View · `view/top`
- 10629 · Camera Next · `zoom next`
- 10529 · Camera Previous · `zoom previous`
- 21469 · Zoom Selection · `zoom selection`

<a id="geo"></a>
## GEO · vértices e segmentos

[GEO](CRONOGRAMA.md#geo) · GEO-01 a GEO-09 · cad_geometry.py · test_loose_and_line_parity

Leituras sugeridas · [Introducing Drawing Basics and Concepts](https://help.sketchup.com/en/sketchup/introducing-drawing-basics-and-concepts) · [Dividing, Splitting, and Exploding Lines and Faces](https://help.sketchup.com/en/sketchup/dividing-splitting-and-exploding-lines-and-faces)

- 21287 · Divide · `divide`
- 141 · Weld Edges · `edit/weld edges`

<a id="fac"></a>
## FAC · faces lógicas

[FAC](CRONOGRAMA.md#fac) · FAC-01 a FAC-10 · cad_geometry.py · test_virtual_faces_holes_skp2021

Leituras sugeridas · [Dividing, Splitting, and Exploding Lines and Faces](https://help.sketchup.com/en/sketchup/dividing-splitting-and-exploding-lines-and-faces) · [Stretching Geometry](https://help.sketchup.com/en/sketchup/stretching-geometry) · [When I Select a Face, the Reverse Face is Selected (PC)](https://help.sketchup.com/en/sketchup/when-i-select-face-reverse-face-selected-pc) · [Clipped or Missing Faces](https://help.sketchup.com/en/sketchup/clipping-and-missing-faces)

- 21168 · Orient Faces · `orient faces`
- 21042 · Reverse Faces · `reverse faces`

<a id="snp"></a>
## SNP · inferências

[SNP](CRONOGRAMA.md#snp) · SNP-01 a SNP-12 · inference.py · test_ux_styles_and_internal_snaps

Leituras sugeridas · [Introducing Drawing Basics and Concepts](https://help.sketchup.com/en/sketchup/introducing-drawing-basics-and-concepts) · [Adjusting the Drawing Axes](https://help.sketchup.com/en/sketchup/adjusting-drawing-axes)

- 24492 · Grid Snapping · `enable grid snapping`

<a id="vcb"></a>
## VCB · campo de medidas

[VCB](CRONOGRAMA.md#vcb) · VCB-01 a VCB-08 · vcb.py · scripts/test_in_blender.py

Leituras sugeridas · [Precise Modeling with Measurements](https://help.sketchup.com/en/sketchup/measuring-angles-and-distances-model-precisely) · [Drawing](https://help.sketchup.com/en/sketchup/drawing)

Sistema transversal ou fluxo composto. Ver critérios individuais no cronograma.

<a id="sel"></a>
## SEL · seleção

[SEL](CRONOGRAMA.md#sel) · SEL-01 a SEL-11 · tool_select.py · test_shortcuts · test_skp2027_ui_select_cursors

Leituras sugeridas · [Selecting Geometry](https://help.sketchup.com/en/sketchup/selecting-geometry) · [Inspecting an Entity](https://help.sketchup.com/en/sketchup/inspecting-entity)

- 21233 · Area · `area > selection`
- 30008 · Deselect Edges · `deselect edges`
- 30009 · Deselect Faces · `deselect faces`
- 21021 · Delete · `edit/delete`
- 21101 · Select All · `edit/select all`
- 21102 · Select None · `edit/select none`
- 24447 · Invert Selection · `invert selection`
- 21027 · Lasso · `tools/lasso` · ajuda local
- 21022 · Select · `tools/select` · ajuda local

<a id="lin"></a>
## LIN · Lápis

[LIN](CRONOGRAMA.md#lin) · LIN-01 a LIN-20 · tool_line.py · test_loose_and_line_parity

Leituras sugeridas · [Drawing Lines, Shapes, and 3D Objects](https://help.sketchup.com/en/sketchup/drawing-lines-shapes-and-3d-objects) · [Introducing Drawing Basics and Concepts](https://help.sketchup.com/en/sketchup/introducing-drawing-basics-and-concepts) · [Drawing Basic Shapes](https://help.sketchup.com/en/sketchup/drawing-basic-shapes)

- 21020 · Line · `tools/line` · ajuda local

<a id="ret"></a>
## RET · retângulos

[RET](CRONOGRAMA.md#ret) · RET-01 a RET-06 · tool_rectangle.py · test_pencil_pushpull

Leituras sugeridas · [Drawing Basic Shapes](https://help.sketchup.com/en/sketchup/drawing-basic-shapes)

- 21094 · Rectangle · `tools/rectangle` · ajuda local
- 24223 · Rotated Rectangle · `tools/rotated rectangle` · ajuda local

<a id="cur"></a>
## CUR · curvas e polígonos

[CUR](CRONOGRAMA.md#cur) · CUR-01 a CUR-10 · tool_rectangle.py · test_virtual_faces_holes_skp2021

Leituras sugeridas · [Drawing Basic Shapes](https://help.sketchup.com/en/sketchup/drawing-basic-shapes) · [Drawing Arcs](https://help.sketchup.com/en/sketchup/drawing-arcs) · [Drawing Freehand Shapes](https://help.sketchup.com/en/sketchup/drawing-freehand-shapes)

- 21065 · 2 Point Arc · `tools/2 point arc` · ajuda local
- 21071 · 3 Point Arc · `tools/3 point arc` · ajuda local
- 21069 · Arc · `tools/arc` · ajuda local
- 21096 · Circle · `tools/circle` · ajuda local
- 21031 · Freehand · `tools/freehand` · ajuda local
- 21070 · Pie Arc · `tools/pie` · ajuda local
- 21095 · Polygon · `tools/polygon` · ajuda local

<a id="ers"></a>
## ERS · borracha

[ERS](CRONOGRAMA.md#ers) · ERS-01 a ERS-06 · tool_eraser.py · test_loose_and_line_parity

Leituras sugeridas · [Erasing and Undoing](https://help.sketchup.com/en/sketchup/erasing-and-undoing) · [Softening, Smoothing, and Hiding Geometry](https://help.sketchup.com/en/sketchup/softening-smoothing-and-hiding-geometry)

- 21019 · Eraser · `tools/erase` · ajuda local
- 21383 · Soften/Smooth Edges · `soften/smooth edges`

<a id="ppl"></a>
## PPL · Push/Pull

[PPL](CRONOGRAMA.md#ppl) · PPL-01 a PPL-11 · tool_pushpull.py · test_pushpull_sketchup2021 · experimentos/W3.md

Leituras sugeridas · [Pushing and Pulling Shapes into 3D](https://help.sketchup.com/en/sketchup/pushing-and-pulling-shapes-3d) · [Stretching Geometry](https://help.sketchup.com/en/sketchup/stretching-geometry)

- 21041 · Push/Pull · `tools/push/pull` · ajuda local

<a id="off"></a>
## OFF · Offset

[OFF](CRONOGRAMA.md#off) · OFF-01 a OFF-10 · tool_offset.py · cad_geometry.py · pesquisas/offset.md

Leituras sugeridas · [Offsetting a Line from Existing Geometry](https://help.sketchup.com/en/sketchup/offsetting-line-existing-geometry)

- 21100 · Offset · `tools/offset` · ajuda local

<a id="mov"></a>
## MOV · mover e copiar

[MOV](CRONOGRAMA.md#mov) · MOV-01 a MOV-10 · tool_move_rot_scale.py

Leituras sugeridas · [Moving Entities Around](https://help.sketchup.com/en/sketchup/moving-entities-around) · [Stretching Geometry](https://help.sketchup.com/en/sketchup/stretching-geometry)

- 57634 · Copy · `edit/copy`
- 57635 · Cut · `edit/cut`
- 57637 · Paste · `edit/paste`
- 21939 · Paste in Place · `edit/paste in place`
- 24199 · Move Rotation Grips · `move rotate grips`
- 21048 · Move · `tools/move` · ajuda local

<a id="rot"></a>
## ROT · rotação

[ROT](CRONOGRAMA.md#rot) · ROT-01 a ROT-06 · tool_move_rot_scale.py

Leituras sugeridas · [Flipping, Mirroring, and Rotating](https://help.sketchup.com/en/sketchup/flipping-mirroring-rotating-and-arrays)

- 21129 · Rotate · `tools/rotate` · ajuda local

<a id="scl"></a>
## SCL · escala e espelho

[SCL](CRONOGRAMA.md#scl) · SCL-01 a SCL-07 · tool_scale.py

Leituras sugeridas · [Scaling Your Model or Parts of Your Model](https://help.sketchup.com/en/sketchup/scaling-your-model-or-parts-your-model) · [Flipping, Mirroring, and Rotating](https://help.sketchup.com/en/sketchup/flipping-mirroring-rotating-and-arrays)

- 21029 · Flip · `flip along tool` · ajuda local
- 21236 · Scale · `tools/scale` · ajuda local

<a id="fol"></a>
## FOL · Siga-me

[FOL](CRONOGRAMA.md#fol) · FOL-01 a FOL-07 · tool_followme.py · test_followme

Leituras sugeridas · [Extruding with Follow Me](https://help.sketchup.com/en/sketchup/extruding-follow-me)

- 21525 · Follow Me · `tools/follow me` · ajuda local

<a id="int"></a>
## INT · interseções

[INT](CRONOGRAMA.md#int) · INT-01 a INT-06 · cad_geometry.py

Leituras sugeridas · [Modeling Complex 3D Shapes with the Solid Tools](https://help.sketchup.com/en/sketchup/modeling-complex-3d-shapes-solid-tools) · [Dividing, Splitting, and Exploding Lines and Faces](https://help.sketchup.com/en/sketchup/dividing-splitting-and-exploding-lines-and-faces)

- 21526 · Intersect Faces with Context · `intersect faces with context`
- 21524 · Intersect Faces with Model · `intersect faces with model`
- 21527 · Intersect Faces with Selection · `intersect faces with selection`

<a id="grp"></a>
## GRP · grupos e componentes

[GRP](CRONOGRAMA.md#grp) · GRP-01 a GRP-09 · tool_select.py · cad_geometry.py

Leituras sugeridas · [Grouping Geometry](https://help.sketchup.com/en/sketchup/grouping-geometry) · [Components](https://help.sketchup.com/en/sketchup/components) · [Interacting with Dynamic Components](https://help.sketchup.com/en/sketchup/interacting-dynamic-components) · [Snaps](https://help.sketchup.com/en/sketchup/snaps) · [Editing All Instances of a Component](https://help.sketchup.com/en/sketchup/editing-all-instances-component) · [Changing a Single Component Instance](https://help.sketchup.com/en/sketchup/changing-single-component-instance) · [Making a Dynamic Component](https://help.sketchup.com/en/sketchup/making-dynamic-component) · [Referencing Dynamic Component Attributes, Functions, HTML Tags, and Operators](https://help.sketchup.com/en/sketchup/referencing-dynamic-component-attributes-functions-html-tags-and-operators)

- 30005 · Lock · `edit/lock`
- 21083 · Make Component · `edit/make component`
- 21182 · Make Group · `edit/make group`
- 21914 · Unlock All · `edit/unlock all`
- 21915 · Unlock Selected · `edit/unlock selected`
- 21058 · Explode · `explode`

<a id="tag"></a>
## TAG · organização

[TAG](CRONOGRAMA.md#tag) · TAG-01 a TAG-08 · ui/default_tray.py · properties.py

Leituras sugeridas · [Organizing a Model](https://help.sketchup.com/en/sketchup/organizing-model) · [Hierarchies in the Outliner](https://help.sketchup.com/en/sketchup/working-hierarchies-outliner) · [Controlling Visibility with Tags](https://help.sketchup.com/en/sketchup/controlling-visibility-tags) · [Applying Dashed Lines to Tags](https://help.sketchup.com/en/sketchup/applying-dashed-lines-layers)

- 21540 · Color By Tag · `color tags`
- 21052 · Hide · `edit/hide`
- 21053 · Unhide All · `edit/unhide all`
- 21099 · Unhide Last · `edit/unhide last`
- 21152 · Unhide Selected · `edit/unhide selected`
- 24210 · Show New Tags · `show new tags`
- 21028 · Tag · `tools/tag` · ajuda local
- 21155 · View Hidden Geometry · `view/hidden geometry`
- 21153 · View Hidden Objects · `view/hidden objects`

<a id="med"></a>
## MED · medição

[MED](CRONOGRAMA.md#med) · MED-01 a MED-11 · tool_tape.py · vcb.py

Leituras sugeridas · [Adding Text, Labels, and Dimensions to a Model](https://help.sketchup.com/en/sketchup/adding-text-labels-and-dimensions-model) · [Adjusting the Drawing Axes](https://help.sketchup.com/en/sketchup/adjusting-drawing-axes) · [Precise Modeling with Measurements](https://help.sketchup.com/en/sketchup/measuring-angles-and-distances-model-precisely)

- 21940 · 3D Text · `3d text` · ajuda local
- 21044 · Delete Guides · `edit/delete guides`
- 21126 · Axes · `tools/axes` · ajuda local
- 21410 · Dimensions · `tools/dimension` · ajuda local
- 21057 · Protractor · `tools/protractor` · ajuda local
- 21024 · Tape Measure · `tools/tape measure` · ajuda local
- 21405 · Text · `tools/text` · ajuda local
- 21980 · View Guides · `view/guides`

<a id="mat"></a>
## MAT · materiais

[MAT](CRONOGRAMA.md#mat) · MAT-01 a MAT-09 · materials.py · tool_paint.py · test_paint_materials_skp2021

Leituras sugeridas · [Materials, Textures, and Environments](https://help.sketchup.com/en/sketchup/adding-colors-and-textures-materials) · [Applying Materials](https://help.sketchup.com/en/sketchup/applying-materials) · [Editing Materials](https://help.sketchup.com/en/sketchup/editing-materials) · [Positioning Textures](https://help.sketchup.com/en/sketchup/positioning-textures) · [Calculating Material Area](https://help.sketchup.com/en/sketchup/calculating-material-area)

- 30011 · Make Unique Texture · `make unique texture`
- 21515 · Position Texture · `position texture` · ajuda local
- 30012 · Project Texture · `project texture`
- 21516 · Reset Texture · `reset texture`
- 21074 · Paint Bucket · `tools/paint bucket` · ajuda local
- 21255 · Sample Material · `tools/sample material`
- 40009 · Make Hatch Unique · `make hatch unique`

<a id="sty"></a>
## STY · estilos

[STY](CRONOGRAMA.md#sty) · STY-01 a STY-09 · theme_manager.py · test_backfaces_skp2021

Leituras sugeridas · [Choosing a Style](https://help.sketchup.com/en/sketchup/choosing-style) · [Creating and Editing a Style](https://help.sketchup.com/en/sketchup/creating-and-editing-style) · [Edge Styles](https://help.sketchup.com/en/sketchup/edge-styles) · [Letting the Fog Roll into Your Model](https://help.sketchup.com/en/sketchup/letting-fog-roll-your-model)

- 10600 · Ambient Occlusion · `ambient occlusion`
- 10540 · View Watermarks · `view watermarks`
- 10619 · View Back Edges · `view/edge style/back edges`
- 10606 · View Dashes · `view/edge style/dashes`
- 10615 · Depth Cue · `view/edge style/depth cue`
- 10614 · View Edges · `view/edge style/edges`
- 30006 · View Endpoints · `view/edge style/endpoints`
- 21492 · View Extensions · `view/edge style/extension`
- 21493 · View Jitter · `view/edge style/jitter`
- 21491 · View Profiles · `view/edge style/profiles`
- 10511 · Hidden Line · `view/face style/hidden line`
- 10593 · Monochrome · `view/face style/monochrome`
- 10512 · Shaded · `view/face style/shaded`
- 10541 · Photoreal Materials · `view/face style/shaded with photoreal materials`
- 10539 · Shaded with Textures · `view/face style/shaded with textures`
- 10510 · Wireframe · `view/face style/wireframe`
- 10513 · X-ray · `view/face style/x-ray`
- 10618 · View Fog · `view/fog`
- 21875 · Color Edges all the Same · `view/rendering/edge/all same`
- 21879 · Color Edges by Axis · `view/rendering/edge/by axis`
- 21877 · Color Edges by Material · `view/rendering/edge/by material`
- 24463 · View Ground · `view/rendering/ground`
- 24462 · View Sky · `view/rendering/sky`
- 24460 · Toggle Transparency · `view/rendering/transparent materials`

<a id="luz"></a>
## LUZ · luz e ambiente

[LUZ](CRONOGRAMA.md#luz) · LUZ-01 a LUZ-07 · test_shadows_eevee_fix · ui/default_tray.py

Leituras sugeridas · [Casting Real-World Shadows](https://help.sketchup.com/en/sketchup/casting-real-world-shadows) · [Adding an Environment to a Model](https://help.sketchup.com/en/sketchup/adding-environment-to-models) · [I'm Unable to Set the North Angle for My Model](https://help.sketchup.com/en/sketchup/im-unable-set-north-angle-my-model)

- 21402 · Set Sun Location · `set sun location`
- 21435 · Point Light · `tools/point light`
- 21436 · Spot Light · `tools/spot light`
- 21400 · Use Environment as Skydome · `use environment as skydome`
- 21401 · Use Environment for Reflections · `use environment for reflections`
- 24461 · Use Sun for Shading · `view/rendering/use sun for shading`
- 10545 · View Shadows · `view/shadows`

<a id="cam"></a>
## CAM · câmera humana

[CAM](CRONOGRAMA.md#cam) · CAM-01 a CAM-08 · tool_navigation.py

Leituras sugeridas · [Walking through a Model](https://help.sketchup.com/en/sketchup/walking-through-model) · [Photo Matching](https://help.sketchup.com/en/sketchup/matching-photo-model-or-model-photo)

- 10525 · Look Around · `camera/look around` · ajuda local
- 21169 · Position Camera · `camera/position camera` · ajuda local
- 10627 · Two-Point Perspective · `camera/two-point perspective`
- 10520 · Walk · `camera/walk` · ajuda local

<a id="sec"></a>
## SEC · planos de seção

[SEC](CRONOGRAMA.md#sec) · SEC-01 a SEC-06 · Sem operador dedicado identificado

Leituras sugeridas · [Creating and Using Section Planes](https://help.sketchup.com/en/sketchup/slicing-model-peer-inside)

- 21337 · Section Plane · `tools/section plane` · ajuda local
- 21348 · View Section Cuts · `view/section cuts`
- 30007 · View Section Fill · `view/section fill`
- 21347 · View Section Planes · `view/section planes`

<a id="cen"></a>
## CEN · cenas

[CEN](CRONOGRAMA.md#cen) · CEN-01 a CEN-07 · properties.py · ui/default_tray.py

Leituras sugeridas · [Creating Scenes](https://help.sketchup.com/en/sketchup/creating-scenes) · [Animating Scenes](https://help.sketchup.com/en/sketchup/animating-scenes)

- 35027 · Create Scene · `create scene`
- 30003 · Next Scene · `next scene`
- 30002 · Play Animation · `play animation`
- 30004 · Previous Scene · `previous scene`
- 35028 · Scenes · `scenes`

<a id="sol"></a>
## SOL · sólidos

[SOL](CRONOGRAMA.md#sol) · SOL-01 a SOL-08 · cad_geometry.py · verificar booleanas nativas

Leituras sugeridas · [Editing a Component with Solid Tools](https://help.sketchup.com/en/sketchup/editing-component-solid-tools) · [Modeling Complex 3D Shapes with the Solid Tools](https://help.sketchup.com/en/sketchup/modeling-complex-3d-shapes-solid-tools)

- 24200 · Intersect · `tools/intersect` · ajuda local
- 24198 · Outer Shell · `tools/outer shell` · ajuda local
- 24204 · Split · `tools/split` · ajuda local
- 24202 · Subtract · `tools/subtract` · ajuda local
- 24203 · Trim · `tools/trim` · ajuda local
- 24201 · Union · `tools/union` · ajuda local

<a id="pro"></a>
## PRO · modelagem procedural

[PRO](CRONOGRAMA.md#pro) · PRO-01 a PRO-06 · Avaliar Geometry Nodes

Leituras sugeridas · [Modeling Complex 3D Shapes with the Solid Tools](https://help.sketchup.com/en/sketchup/modeling-complex-3d-shapes-solid-tools) · [Extruding with Follow Me](https://help.sketchup.com/en/sketchup/extruding-follow-me)

- 21192 · Procedural Copy Along Entire Path · `tools/procedural copy along entire path` · ajuda local
- 21191 · Procedural Copy Along Each Segment · `tools/procedural copy along each segment` · ajuda local
- 21190 · Procedural Copy Along On Corners · `tools/procedural copy along on corners` · ajuda local
- 21186 · Procedural Follow Me · `tools/procedural follow me` · ajuda local
- 21187 · Procedural Intersect · `tools/procedural solid intersect` · ajuda local
- 21188 · Procedural Union · `tools/procedural solid union` · ajuda local
- 21189 · Procedural Subtract · `tools/procedural solid subtract` · ajuda local

<a id="ter"></a>
## TER · terreno e classificação

[TER](CRONOGRAMA.md#ter) · TER-01 a TER-07 · Sem módulo dedicado identificado

Leituras sugeridas · [Classifying Objects](https://help.sketchup.com/en/sketchup/classifying-objects) · [Generating an Attribute Report](https://help.sketchup.com/en/sketchup/generating-attribute-report) · [Geolocation and Terrain](https://help.sketchup.com/en/sketchup/modeling-terrain-and-other-rounded-shapes) · [Site Context and Terrain](https://help.sketchup.com/en/sketchup/site-context-and-terrain) · [Creating 3D Terrain](https://help.sketchup.com/en/sketchup/creating-terrain-scratch) · [Sculpting and Fine Tuning Terrain](https://help.sketchup.com/en/sketchup/sculpting-and-fine-tuning-terrain) · [Placing Models and Objects on Terrain](https://help.sketchup.com/en/sketchup/placing-models-and-objects-your-terrain)

Sistema transversal ou fluxo composto. Ver critérios individuais no cronograma.

<a id="arq"></a>
## ARQ · arquivos

[ARQ](CRONOGRAMA.md#arq) · ARQ-01 a ARQ-09 · app_template · mode_manager.py

Leituras sugeridas · [Files](https://help.sketchup.com/en/sketchup/files-and-general) · [Saving a Model](https://help.sketchup.com/en/sketchup/saving-model) · [Opening a Saved Model](https://help.sketchup.com/en/sketchup/opening-saved-model) · [Using SketchUp with Other Applications](https://help.sketchup.com/en/sketchup/using-sketchup-data-other-modeling-programs-or-tools) · [Exporting a SketchUp Model to LayOut](https://help.sketchup.com/en/sketchup/sending-sketchup-model-layout) · [Working with USD Files](https://help.sketchup.com/en/sketchup/working-usdz-files) · [Working with GLTF Files](https://help.sketchup.com/en/sketchup/working-gltf-files) · [Printing Views of SketchUp Models](https://help.sketchup.com/en/sketchup/printing-views-sketchup)

- 35018 · Create New Model · `create new model`
- 35021 · Insert · `insert`
- 24446 · New from Template · `new from template`
- 35020 · Open · `open`
- 35004 · Print · `print`
- 21093 · Purge Unused · `purge unused`
- 35019 · Save As · `save as`
- 35031 · Optimize Memory Usage · `optimize memory`
- 40006 · Close Model · `file/close`
- 40007 · Close All · `file/close all`

<a id="ext"></a>
## EXT · serviços e extensões

[EXT](CRONOGRAMA.md#ext) · EXT-01 a EXT-06 · Serviços externos sujeitos a disponibilidade

Leituras sugeridas · [Using SketchUp’s Generate Report Service](https://help.sketchup.com/en/sketchup/generate-report) · [Generate Textures](https://help.sketchup.com/en/sketchup/ai-materials) · [Components in 3D Warehouse](https://help.sketchup.com/en/sketchup/components-3d-warehouse) · [Online Services and Connectivity Issues](https://help.sketchup.com/en/sketchup/connecting-online-features)

- 21931 · Check for Update · `check for update`
- 35029 · AI Render · `diffusion`
- 35032 · AI Material · `ai material`
- 35030 · AI Assistant · `ai assistant`
- 35024 · Download SKP · `download`
- 24257 · Extension Manager · `extension manager`
- 24211 · Extension Warehouse · `extension warehouse`
- 21988 · 3D Warehouse · `launch 3dw`
- 24465 · Manage Licensing · `manage licensing`
- 24454 · PreDesign · `predesign`
- 21184 · Add Comment · `tools/comment` · ajuda local
- 22001 · View Comments · `view/comments`
- 40004 · Analysis Hub · `analysis hub`

<a id="io51"></a>
## IO51 · intercâmbio 3DS

[IO51](CRONOGRAMA.md#io51) · IO51-01 a IO51-05 · Verificar suporte Blender e SketchUp por formato

Leituras sugeridas · [Importing and Exporting 3DS Files](https://help.sketchup.com/en/sketchup/importing-and-exporting-3ds-files)

- 35011 · Export 3DS · `export 3ds`

<a id="io52"></a>
## IO52 · intercâmbio DAE

[IO52](CRONOGRAMA.md#io52) · IO52-01 a IO52-05 · Verificar suporte Blender e SketchUp por formato

Leituras sugeridas · [Importing and Exporting COLLADA Files](https://help.sketchup.com/en/sketchup/importing-and-exporting-collada-files)

- 35012 · Export Collada · `export dae`

<a id="io53"></a>
## IO53 · intercâmbio DWG (2D)

[IO53](CRONOGRAMA.md#io53) · IO53-01 a IO53-05 · Verificar suporte Blender e SketchUp por formato

Leituras sugeridas · [Importing and Exporting CAD Files](https://help.sketchup.com/en/sketchup/importing-and-exporting-cad-files)

- 35007 · Export DWG (2D) · `export dwg (2d)`

<a id="io54"></a>
## IO54 · intercâmbio DWG (3D)

[IO54](CRONOGRAMA.md#io54) · IO54-01 a IO54-05 · Verificar suporte Blender e SketchUp por formato

Leituras sugeridas · [Importing and Exporting CAD Files](https://help.sketchup.com/en/sketchup/importing-and-exporting-cad-files)

- 35008 · Export DWG (3D) · `export dwg (3d)`

<a id="io55"></a>
## IO55 · intercâmbio DXF (2D)

[IO55](CRONOGRAMA.md#io55) · IO55-01 a IO55-05 · Verificar suporte Blender e SketchUp por formato

Leituras sugeridas · [Importing and Exporting CAD Files](https://help.sketchup.com/en/sketchup/importing-and-exporting-cad-files)

- 35009 · Export DXF (2D) · `export dxf (2d)`

<a id="io56"></a>
## IO56 · intercâmbio DXF (3D)

[IO56](CRONOGRAMA.md#io56) · IO56-01 a IO56-05 · Verificar suporte Blender e SketchUp por formato

Leituras sugeridas · [Importing and Exporting CAD Files](https://help.sketchup.com/en/sketchup/importing-and-exporting-cad-files)

- 35010 · Export DXF (3D) · `export dxf (3d)`

<a id="io57"></a>
## IO57 · intercâmbio FBX

[IO57](CRONOGRAMA.md#io57) · IO57-01 a IO57-05 · Verificar suporte Blender e SketchUp por formato

Leituras sugeridas · [Exporting FBX Files](https://help.sketchup.com/en/sketchup/exporting-fbx-files)

- 35013 · Export FBX · `export fbx`

<a id="io58"></a>
## IO58 · intercâmbio KMZ

[IO58](CRONOGRAMA.md#io58) · IO58-01 a IO58-05 · Verificar suporte Blender e SketchUp por formato

Leituras sugeridas · [Exporting KMZ Files for Google Earth](https://help.sketchup.com/en/sketchup/exporting-kmz-files-google-earth)

- 35014 · Export KMZ · `export kmz`

<a id="io59"></a>
## IO59 · intercâmbio OBJ

[IO59](CRONOGRAMA.md#io59) · IO59-01 a IO59-05 · Verificar suporte Blender e SketchUp por formato

Leituras sugeridas · [Exporting OBJ Files](https://help.sketchup.com/en/sketchup/exporting-obj-files)

- 35015 · Export OBJ · `export obj`

<a id="io60"></a>
## IO60 · intercâmbio PNG

[IO60](CRONOGRAMA.md#io60) · IO60-01 a IO60-05 · Verificar suporte Blender e SketchUp por formato

Leituras sugeridas · [Importing and Exporting Image Files](https://help.sketchup.com/en/sketchup/importing-and-exporting-image-files)

- 35022 · Export Image · `export png`

<a id="io61"></a>
## IO61 · intercâmbio STL

[IO61](CRONOGRAMA.md#io61) · IO61-01 a IO61-05 · Verificar suporte Blender e SketchUp por formato

Leituras sugeridas · [Importing and Exporting STL Files for 3D Printing](https://help.sketchup.com/en/sketchup/importing-and-exporting-stl-files-3d-printing)

- 35023 · Export STL · `export stl`

<a id="io62"></a>
## IO62 · intercâmbio VRML

[IO62](CRONOGRAMA.md#io62) · IO62-01 a IO62-05 · Verificar suporte Blender e SketchUp por formato

Leituras sugeridas · [Exporting VRML Files](https://help.sketchup.com/en/sketchup/exporting-vrml-files)

- 35016 · Export VRML · `export vrml`

<a id="io63"></a>
## IO63 · intercâmbio XSI

[IO63](CRONOGRAMA.md#io63) · IO63-01 a IO63-05 · Verificar suporte Blender e SketchUp por formato

Leituras sugeridas · [Exporting XSI files](https://help.sketchup.com/en/sketchup/exporting-xsi-files)

- 35017 · Export XSI · `export xsi`

<a id="pil"></a>
## PIL · piloto arquitetônico

[PIL](CRONOGRAMA.md#pil) · PIL-01 a PIL-08 · experimentos/W3.md · matriz de paridade

Leituras sugeridas · [Creating a 3D Model](https://help.sketchup.com/en/sketchup/creating-3d-model) · [Modeling Specific Shapes, Objects, and Building Features in 3D](https://help.sketchup.com/en/sketchup/modeling-specific-shapes-objects-and-building-features-3d)

Sistema transversal ou fluxo composto. Ver critérios individuais no cronograma.

## Ajuda sem correspondência direta de ID

- CAM · 900 Photo Point, 10631 Image Igloo e 23006 Match Photo
- LUZ · 21162 North Angle
- TER · 21075 Classifier

Validar a disponibilidade pela interface antes de especificar implementações.
