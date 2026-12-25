# mosaic design

mosaic is a small desktop app for assembling multi-panel scientific figures:
place plots and images on a page of any size, add text, lines, arrows and shapes,
and export PDF, SVG, PNG or TIFF without the format conversions that degrade
PowerPoint figures.

## Core rule: never convert a file unless the output format forces it

PowerPoint rewrites inserted SVGs, wraps inserted PDFs in EMF frames, and its PDF
export draws every picture as a ~300 dpi bitmap (some JPEG). mosaic keeps each
placed file in its original form and writes it once, straight into the output:

| Placed file | PDF export | SVG export | PNG / TIFF export |
|---|---|---|---|
| PDF | page embedded unchanged as a Form XObject (qpdf/pikepdf) | PDF -> SVG conversion, only if no SVG copy exists | rendered once from the vectors (PDFium) |
| SVG | SVG -> PDF conversion, only if no PDF copy exists | markup copied in unchanged (IDs prefixed) | rendered from the PDF copy or converted SVG |
| PNG / JPEG / TIFF | image data embedded losslessly (JPEG bytes passed through) | embedded as a data URI, byte-identical | resampled once to the export DPI |

One exception to "unchanged" (2026-11-16): a picture with transparency, on its own or inside a
placed PDF, whose fully see-through pixels hide a contrasting colour (black, as Cairo and
PowerPoint leave it) has that hidden colour filled from the visible pixels around it before it
is written to a PDF (and so to PNG/TIFF/JPEG exports and PDF previews). Visible pixels and the
transparency stay byte for byte; PDFium (Chrome, prose) otherwise shows the hidden colour as thin
grey edges. See [alpha-bleed.md](alpha-bleed.md).

R notebooks save every plot as PDF + SVG + PNG under one name. mosaic links all
copies of a plot ("variants") and uses the matching original for each export, so the
normal case involves no conversion at all. When a conversion is unavoidable, the
pre-export check says so.

## Decisions (2026-10-30)

- **Users and platforms:** the author and collaborators. macOS is the primary build; everything
  stays cross-platform (Python + web UI, no Mac-only APIs) so Windows works too.
  Helvetica falls back to Arial (identical letter widths) where it isn't installed.
- **Linked and embedded, both by default:** a dropped file is linked (refreshes when R
  re-saves it) and a copy is stored inside the document, so a file sent to a collaborator
  still opens complete. Option/Alt-drop embeds without a link. Pictures can be relinked,
  unlinked or replaced later. Drag and drop is a primary way of working.
- **Multi-page documents**, so a figure's versions can live side by side.
- **First-version features:** pictures (PDF, SVG, PNG, JPEG, TIFF) with non-destructive
  cropping; text boxes (Helvetica mostly 5-8 pt; bold, italic and mixed runs; rotation);
  lines with widths, round caps, dash/dot styles and arrowheads; rectangles, rounded
  rectangles, ellipses, arcs, brackets, triangles and freeform paths (drawing/editing
  freeform points comes later); groups, flips, rotation, transparency.
- **Exports:** PDF, SVG, PNG, TIFF with a DPI setting and transparent or white
  background. CMYK, EPS and file-size limits are available but never the default.
- **Fonts in placed PDFs:** R's `pdf()` leaves Helvetica unembedded. PowerPoint hid this
  by rasterising every panel. PDF export embeds missing fonts without touching the
  drawing instructions (on by default); the pre-export check reports it.
- **PowerPoint import:** open slides from existing figure decks as editable pages
  (positions, crops, text, lines, shapes), pulling pictures out of the deck and relinking
  them to the R output files where they match. Grown from the test slide outwards.
- **Accessibility, all three meanings:** easy to learn and use (labeled tools, tooltips
  with shortcuts, PowerPoint-like behaviour, undo for everything); disability access
  (full keyboard control, screen-reader labels and announcements, high contrast,
  colour-blind-safe interface, adjustable interface text size, reduced motion); easy
  to install for collaborators on Mac and Windows without the command line.
- **Units:** positions and sizes of objects in centimetres (changed from points on
  2026-10-31); font sizes and line widths always in points; page sizes in millimetres.
  Anyone can switch. Settings files store only real choices, so changed defaults reach everyone.
- **Page sizes:** new pages are A4. The Page panel has a Standard size dropdown (paper, slides
  and posters since 2026-11-02, below), a Journal dropdown and a Figure type dropdown; a journal type sets the column
  width and the journal's maximum figure depth (e.g. Nature 90/180 mm x 170 mm; Science
  5.7/12.1/18.4 cm x 19.9 cm, leaving room for the legend). 14 journals (2026-10-31): Cell, G3,
  Genetics, Genome Biology, Genome Research, Heredity, MBE, Molecular Plant, Nature, New
  Phytologist, Plant Cell, PLOS Genetics, PNAS, Science; Horticulture Research added 2026-11-05
  and The Plant Journal 2026-11-06 (below). Where a journal publishes no sizes (Genetics, G3,
  Genome Research, Heredity, MBE, Horticulture Research; The Plant Journal's depth), they were
  measured from a published 2025-26 open-access article, as the author chose; the app's note says so. On journal pages "Fit to
  content" keeps the column width. Data and sources: `journals.py`.
- **Shapes (2026-10-31):** a Shapes menu (S, now in the drawing tools beside the page) with PowerPoint's rectangles,
  basic shapes, block arrows, stars, brackets and braces, and equation symbols (88 in all),
  as a grid of icons in groups, usable from the keyboard (arrows, type-ahead, Enter). A click
  or Enter with any drawing tool places a 2 cm shape, so no pointer is needed. Shapes keep
  PowerPoint's yellow adjust handles; the properties panel names each adjustment (Inner
  radius, Shaft width, Head length...). The existing toolbar buttons stay.
- **Corner rounding:** every shape with corners between straight edges (triangles,
  polygons, stars, block arrows, freeforms) has Corner rounding 0-100%: one radius for all
  corners, 100% being the largest that fits (a triangle becomes its inscribed circle, a
  rectangle a stadium). Corners next to curves are left alone.
- **Rounded arrowheads:** each triangle, stealth, open or diamond head has its own rounding
  0-100% on the same scale. A pointed head slides forward so its rounded tip still ends on
  the line's end point, and the line's end moves with it, kept hidden inside the head.
- **Rulers, grid and guides (2026-10-31):** rulers along the top and left (⌘R), in the units
  positions are shown in, 0 at the page's top-left corner like the X and Y fields. Guides are
  dragged out of the rulers and belong to each page (pages can differ in size); new and duplicated
  pages start with the current page's guides, and "Fit to content" moves them with the objects.
  Objects take precedence over guides under the pointer; a guide covered by objects can be dragged
  by its mark on a ruler or typed in the Page panel. The grid is graph paper (1 cm squares, 1 mm
  lines that appear when zoomed in far enough to see them apart). Neither is ever exported. The
  View tab holds the three switches; Snap has its own button, always in view.
- **Snapping must be easy to override (the author's requirement):** the Snap button (⌘⇧;) turns it
  all off and always shows its state; holding ⌘/Ctrl frees a single drag; Escape cancels a drag.
  Nothing snaps to lines that can't be seen: the grid only while it shows (the author's choice), and
  hidden guides don't snap either. Targets: page edges and centre, other objects' edges and
  centres, equal gaps between objects (PowerPoint-style smart guides, with the gap's size shown),
  guides, then the grid, which only counts when nothing chosen on purpose is near. Resizing doesn't
  snap (not chosen). Keyboard nudges and typed values never snap.
- **Even dash spacing (2026-10-31):** PowerPoint runs a dash pattern continuously along a path,
  so dashes straddling a corner sit closer than anywhere else (up to ~30% for dots) and closed
  outlines have a squeezed seam; the author asked for this to be fixed. Like Illustrator's "align
  dashes to corners", a dash is centred on every corner (a dot sits on it), including bends in
  lines and the middles of rounded corners (curves between straight stretches turning 45 degrees or
  more); lines start and end on a whole dash; each stretch holds a whole number of repeats, dashes
  and gaps scaled together (the author's choice); closed curves fit whole repeats, so no seam; gaps are
  measured straight across, so dots on tight curves don't bunch. On for every dashed stroke,
  imported ones too, with a per-object "Even dashes" tick box (`stroke.even_dashes: false`) for
  PowerPoint's spacing. Exports carry each dash as its own subpath with a solid stroke (dots are
  0.001 pt round-capped strokes; square caps become flat ones on lengthened dashes, which PDF and
  SVG draw alike); outlines re-cut the same dashes.
  - *The missing dot (2026-12-22, the author's choice: fixed everywhere, so an older figure may
    gain a dot):* a stretch ends on a dash, whose start the fit works out and whose end is the
    stretch's. For a dot the two differed by what the fit was off by, some 1e-9 pt: too long to
    count as a dot, too short for the curve's own pieces, so it came out as a move with nothing
    drawn after it, at a line's end or on the middle of a bend (185 of 800 random dotted lines). A
    dot now ends where it starts, and a dash under 1e-6 pt is a dot. The same check found bunched
    dots and gaps up to 2.4 times too wide round hairpins, where the fit never settled (straight
    across, a gap can jump a hairpin): it is now narrowed down, then tried with a repeat more or
    fewer, then measured along the curve. `tests/test_dashes.py` counts and spaces the dots of
    random lines, and counts them in the PDF, SVG and PowerPoint files.
- **Window layout (2026-10-31, as the app grew crowded):** PowerPoint-style ribbon tabs (Home,
  Arrange, View) with labelled groups, and Snap, Check, Export, Settings and Help always in view at
  the right of the tab row; the drawing tools in a vertical bar beside the page (between the
  Pages/Objects panel and the page, as in Illustrator and Photoshop); the properties panel in tabs
  (Arrange, Style, Text, Picture) over sections that fold away, like PowerPoint's Format pane. The
  last tab for each kind of object and the folded sections are remembered (prefs). Zoom is also in
  the status bar, since a different tab is usually open. The earlier View menu is now the View tab.
- **Align and distribute (2026-10-31), Illustrator's full set (the author's choice):** align ×6;
  distribute by edges or centres ×6 (outer objects stay, or go to the page's edges when aligning
  to the page); equal spacing across/down, or an exact gap counted out from the key object (or the
  first object); align to selection / key object / page. Clicking (without dragging) one of several
  selected objects makes it the key object and switches to key mode, as in Illustrator; clicking it
  again stops (an Option-click since 11-10, below). Controls in the ribbon's Arrange tab and the properties panel stay in step.
  - *Arrange tab follows the selection (2026-11-10, the author's choices):* two or more objects show
    it (text boxes too, ahead of the Text section's switch to Home); one or none brings the tab
    before back unless another was picked meanwhile; a Settings switch, on by default
    (`several_arrange_tab`). The one group Group makes keeps it showing, so the tab doesn't flip
    away under the button just pressed; a group selected by itself doesn't show it.
    `panels.followSelection` holds both rules and one tab to go back to. *Replaced 2026-11-22*
    by the ribbon rule below. The tabs' panels now
    share one grid cell (hidden ones invisible but still taking room), since Arrange was 1.4 px
    taller than Home and the page jumped by that whenever the tab changed by itself.
  - *Position and size strip (2026-11-10, the author's choices):* X, Y, Width and Height moved from
    the Arrange tab to a strip above the properties panel's tabs, sticky with them, so they're in
    view on the Picture and Style tabs too (where pictures, shapes and lines open) and follow a
    handle drag (`inspector.sizeStrip`, refreshValues). Groups got editable fields: their
    outline's, a width or height scaling everything from the top-left (`scaleItem`, as Match size
    and Transform Again do; groups have no resize handles). Lines keep their points in Arrange;
    area fills have none; scale bars have X, Y and Rotation (their size comes from their picture's
    scale). Several objects selected show no size.
  - *Groups and several objects resized together (2026-12-01, the author's choices; reverses "no
    resize handles" and "several show no size" above):* eight handles round a group, or round
    several selected objects (`canvas.boxHandles`, level and upright on the page), drag as one
    (`boxResizeTo`): corners keep proportions (Shift lets go), sides stretch one way, pictures
    too, Option from the middle, never past the other side. `scaleTogether` scales about a point
    of their outline without lines' half widths (`shapeBox`), so the side held still stays put
    exactly; a turned object's own sides grow by how much the stretch lengthens them; a grid
    layout's origin and gaps scale too. Text sizes and line widths stay unless the setting
    `scale_text_lines` (Scale text and lines: a small button beside Match size so the Arrange tab
    stays one row in WebKit at 1440 px, with ribbon groups' padding 0.3 → 0.2 rem for room; a box
    under Width and Height; View menu; Settings) is on, then `scaleLooks` scales them by the mean
    of the two ways (text sizes, margins and spacing, line/outline/border widths, brackets' and
    scale bars' sizes). Several objects get their outline's X, Y, Width and Height; typed sizes
    come out exact (`sizeFactor`: lines' half widths don't grow). Transform Again repeats a
    together-resize about the next selection's outline (`together` in the note).
  - *Groups and several objects turned together (asked 2026-12-21):* a round handle above their
    outline (`canvas.boxHandles`, `startBoxTurn`, `boxTurnTo`), with one object's snapping, keys and
    Escape. The handle, typed Rotation, Rotate 90° and Transform Again share
    `canvas.turnTogether`, always worked out from the objects as they were when the drag began.
    A group's angle is the `group.rot` it already kept; it now also sets its outline, handles and
    X, Y, Width and Height (`turnedFrame`, `groupTurn`), worked out from its parts, so nothing new is
    saved, nothing draws it, and older figures open as they were (one with a group turned before
    shows its outline along the group's sides). It turns about that outline's middle, which stays
    put, so back at 0 it's exactly where it was; a resize turns it level, scales it and turns it
    again (`scaleTogether`'s `turned`). Several objects keep nothing: the drag shows how far
    they've gone, then their outline is level again. Grid layouts keep a level outline, as their
    parts are laid out level. An area fill keeps its place as its lines turn or flip: the point
    it fills from goes with them (`carryFills`, `region.at`, dropped once the engine has found
    the area again); before, a fill in one of two crossing circles jumped to the other's part.
  - *A group's pivot and Reset angle (2026-12-22):* every turn of a group goes about `canvas.turnPoint`:
    its pivot, else its outline's middle. It's saved as `group.pivot`, [u, v] fractions of the outline
    along the group's own sides, so it travels, turns and scales with it; absent is the middle, so older
    figures are as they were. `turnTogether` gives the outline turned about the pivot, so the pivot is at the same
    fractions after it, and back at 0 a group that only turned is exactly where it was. A drag
    of it (`startPivot`, `pivotTo`) is one undo step and snaps like other drags (`snapEnabled`: the Snap
    switch, ⌘/Ctrl for one drag). Several objects have a pivot only while they stay selected
    (`loosePivot`, saved nowhere). Flips mirror about the outline's middle as before, taking the pivot
    to its mirrored place: a flip changes which way a thing faces, not where it is. Where the pivot and
    a resize handle overlap, a press takes the nearer. In the middle it's shown only when the outline
    is 44 px or more across, so a small group can still be dragged by its middle.
  - *Dash spacing and dash pictures (2026-11-10, the author's choices):* `stroke.dash_spacing`
    scales a dash style's gaps (dash_pattern in geometry.py; the dashes keep their length), shown
    as a percentage in the Line section; PowerPoint gets a custDash. The Dash menu's pictures are
    drawn at 2 pt: at the line's 1 pt, Dot and Round dot all but vanished in WebKit (checked in a
    WKWebView snapshot). On 2026-11-12 a screenshot from a 1x monitor (dark theme)
    showed some or all of the dots still missing: the Mac app's on-screen drawing leaves out some
    of the engine's dots (0.001 pt strokes made round by their caps), though offscreen snapshots,
    even at 1x, draw them all. So the pictures alone (pictures.js filledDots) draw each dot as a
    filled circle as wide as the line, and dash pictures are always evenly spaced, so a line with
    PowerPoint's spacing gets drawn dots too; the page and exports keep the engine's dots
    (the author's choice: only the pictures showed it).
  - *Area fills keep going through small gaps (2026-11-10, the author's report and choices):* a
    corner's two ends are usually one attached to the other, so dragging the attached end, or
    moving that whole line, opened a gap and the fill vanished, though it stayed selectable by its
    last outline. Now regions.py bridges an open end within BRIDGE (3.5 pt; an arrow nudge is 2.8)
    of another line with a short edge (`_bridges`, STRtree), and `find` falls back to the face most
    of its items edge when the seed drifts outside after a big change. Past that, the canvas marks
    the fill areaLost: selected, its last outline dashed (warn colour), and a note on both tabs.
  - *Black off the page in a dark theme (2026-11-10, the author's choices):* objects reaching past
    the page's edge get a `<use>` copy in a layer over the items (canvas.drawOffPage), clipped to
    outside the page, through an SVG filter (#fa-offpage): pixels whose linear luminance is below
    the 2:1-contrast threshold against the theme's --stage turn white, unless light pixels lie
    within two screen pixels (a blurred light mask), so black text on a white box or a
    white-backed plot stays black. Pictures too; display only, never exported; a Settings switch
    (offpage_light). Checked in a WKWebView snapshot on a real transparent R plot.
  - *Freeform tool (2026-11-10, the author's choices):* PowerPoint's Freeform beside the Pen (N):
    clicks are corners with straight lines, a drag draws freehand, fitted as it's let go
    (pen.fitFreehand: Schneider's curve fitting, corners where the path turns more than 70°,
    end directions from a little way along) within max(0.5 pt, 2 px); the Pen keeps its curve
    handles. Shares the pen's state (pen.freeform), finishing, closing and Backspace (a whole
    freehand stretch, by its run). The window's grid column is now minmax(0, 1fr): a long status
    message (editing points) had widened the window past the screen.
  - *Several objects' Style tab (2026-11-10, the author's choices):* several selected, or one group,
    get a Style tab (`inspector.lookTab`) working on every line and shape among them, inside groups
    too (not a clipping mask's shape). The single-object sections are reused: built from a
    representative look (the first object's, each part from the first that has it), with the
    fields that differ blank or "Mixed" (`mixedLooks`, `mx`, numField/colorField/pictureField/
    checkField `mixed`), and their `edit` swapped for one that goes to each target that can take the
    change (`editLooks`: fills to shapes, arrowheads to lines and open shapes, line and outline
    settings to those that have one). Shape kind and corner rounding too (not freeforms' kind).
  - *Key objects (2026-11-10, the author's choices):* the author found Top aligning to the first selected
    object, not the highest. A plain click on one of several selected objects had switched Align
    to into Key mode, which was saved in the author's settings, and with no key clicked it took the first
    selected. Now an Option-click makes the key (a plain click can't), and it lasts for that
    selection only (`app.keySel`), never saved: once the selection changes, Align to goes back to
    the saved Selection or Page. Same width / Same height with no key match the widest / tallest.
  - *Angle snapping and typed angles (2026-11-11, the author's choices):* the rotation handle pulls
    onto multiples of 45° within ROT_SNAP (4°) and turns freely between, under the Snap button
    (⌘ ignores it for one drag); Shift still keeps to 15° steps. While turning, the angle shows
    beside the pointer, with a dashed guide along the object's up when it's on a multiple of 45°
    (`canvas.drawRotateLabel`). Only the handle snaps: drawing lines and dragging their points keep
    Shift for 45°. Rotation (with the flips) moved from the Arrange tab into the strip above the
    tabs (`inspector.rotationRow`); a picture's Transparency stays in Arrange. A line's strip has
    Angle: start to end, clockwise from pointing right like Rotation, turning about its middle
    (none for elbow connectors, zoom inset lines or ends that meet). Groups got Rotation: `group.rot`
    keeps count of turns as a whole (`rotateItem` adds to it, so Transform Again does too; nothing
    draws it). Several objects get a strip with Rotation: their shared angle, or blank (Mixed) with a
    typed angle turning them all by that much; locked objects and area fills stay out (scale bars
    turn since 2026-11-17).
    Typed turns of lines, groups and selections go through `inspector.turnTogether` (as Transform
    Again: about the outline's middle, `detachMoved` first). `rotateItem` turns quarter turns
    exactly.
  - *Typing in a shape at its text's place (2026-11-11, the author's report):* the editor had always
    started its text at the top of the shape, so a shape's centred text (new shapes' default)
    jumped to the middle when typing stopped. `canvas.positionEditor` now follows the anchor
    (data-anchor): a flex column in app.css, centred or at the end, with AUTOFIT_EXTRA under it as
    textlayout.py has; a fixed height unless the box grows to fit (autofit shape), so taller text
    spills out both ways as it's drawn. The flex is in the stylesheet, before `.text-editor[hidden]`:
    set inline at first, it outranked the hidden attribute and the editor stayed after a click off.
  - *A dark grey around the page instead of black off the page in white (2026-11-11, the author's
    choice):* the off-page filter (2026-11-10 above) made the editor very slow in a dark theme. The
    `<use>` copy took a whole object whenever any of it reached the edge (a full-page picture 4 pt
    over it), and WebKit ran the filter, blur included, over its full area on every repaint. It's
    gone, with its Settings switch (offpage_light). Every dark theme but High contrast now has a
    dark grey --stage instead, its own tint at the luminance of the Dark theme's #3a3b3e (OKLCH,
    chroma at most 0.03), so black off the page shows at about 1.9:1. That's as light as it can be
    while selection and guide colours keep 3:1 on both the white page and the stage
    (themes.RULES); the selection, guide and guide-line colours that fell short were made a little
    lighter.
  - *Crops to a ratio, a typed size and a drawn shape (2026-11-11, the author's choices):* crop.js,
    with a Crop button and ▾ menu at the start of the Figure tab (Picture group) and right-click
    entries. Every crop goes through `canvas.cropped(o, [l, t, r, b])`, which keeps the picture's
    scale and where it lies (the full-picture matrix) and fits the frame to the window; cropTo
    uses it too. Aspect ratio (PowerPoint's list and Custom…): the largest window of that ratio in
    the whole picture, centred on what showed, so choices don't shrink each other; crop mode then
    has `canvas.cropRatio`, and a corner keeps it (the opposite corner fixed, following whichever
    side the pointer changed more for its size) until endCrop; sides and Shift crop freely. Typed
    Crop to width or height (Picture tab): about the middle, the rest from the other side at an
    edge. Crop to shape drawn over it: `api.outline_in` maps the shape's area into the picture's
    own points; the window is its box within the picture (only where they overlap). A preset
    shape at the picture's turn and flips, wholly over it, becomes mask {geom, adj, rounding}; any
    other becomes mask geom custom with path {subpaths} in the new frame's points (each subpath's
    w and h the frame's, so it stretches with it as presets do) and even_odd; `resolve.item_area`
    now passes a mask's path. The shape is removed and its line becomes the border.
    `canvas.fullFrame` now takes a page's own size (page_sizes), as renderPicture draws it.
  - *Double-clicking in the text being typed (2026-11-11, the author's report):* retyping a
    duplicated text box, then double- or triple-clicking to highlight, put the duplicated text
    back. The stage's dblclick handler hit-tested the box under the editor and called startEdit
    again, which refilled the editor from the document, where nothing typed had gone yet.
    `canvas.doubleClick` now leaves a double-click inside the editor to the browser, and
    `startEdit` carries on when it's already typing in that box (and commits typing in another
    first).
  - *Guides over objects (2026-11-12, the author's report and choices):* a guide could only be
    grabbed where no object covered it. `canvas.guideOver(pt, hit, e)` now decides for a press,
    the hover cursor and the right-click menu: the guide wins within GUIDE_HIT px, except when
    the object lies along it (its box across the guide within 2 × GUIDE_HIT px either side, so a
    rule or thin box on a guide can still be picked) or the press has Shift, ⌘ (Ctrl) or Option,
    which only act on objects. A selected object's handles still come first, and so does crop
    mode and point editing. Inside a selected empty shape, that shape counts as the object.
  - *Where line ends attach (2026-11-12, the author's reports and choices):* an end dropped near a
    dashed shape's corner usually took a dash's point beside it (about 70% of drops 2-4 px off),
    and links name a dash by number ("d55e"), which is another dash once the dashes change: a
    new dash style sent ends 80-110 pt round the shape, and solid quietly detached them.
    `siteNear` now ranks main points (corners, side middles, ellipse points, ends) before dash
    points, which count only where no main point is in reach, and at one spot (within 1 px) a
    shape's point before a line's, so lines meeting at a corner each attach to the shape. A link
    to a dash's point keeps `at`, its place in the object's own terms (frame fractions; a line's
    offset from its first point), set as it attaches (`linkTo`); `linkSite` then takes the dash
    point of the same kind nearest there, or the nearest main point with no dashes, and old links
    without `at` start from the end as drawn. followLinks also waits for a shape's own points
    (`sitesKnown`): before the engine sends them, sitesOf stands in the frame's corners, whose
    numbering differs (a triangle's c0 isn't the frame's), so a change right after opening a file
    or showing a page could move ends there.
  - *Extra small and extra large line ends (2026-11-12, the author's choices):* sizes xs and xl beside
    DrawingML's sm / med / lg, at 1.5 and 8 times the base (the line's width, at least 2 pt): 3 and
    16 pt on a thin line, against 4, 6 and 10. One size still sets w and len together. PowerPoint
    has neither, so pptxwriter puts a line with one in as an exact picture ("an extra small or
    extra large arrowhead"). The arrowhead pictures are 18 pt tall (HEAD_BOX) to hold an extra
    large head whole; a picture list's name now wraps onto a second line rather than being cut
    off, and two picture lists side by side stretch to the same height.
  - *Rotate 90° and flip for every object (2026-11-12, the author's choices):* Rotate right / left 90°
    and Flip horizontally / vertically (`rotateRight90`, `rotateLeft90`, `flipHorizontal`,
    `flipVertical`) in the Arrange tab (Rotate: four small buttons in two rows, `panels.turnFlipGroup`,
    so the tab stays one row at 1440 px in WebKit, whose text is wider than Chrome's), the right-click menu (Rotate and flip) and the strip above
    the panel's tabs, for lines, groups and several objects too (`inspector.turnFlipButtons`). The
    selection goes as a whole about its outline's middle: `app.turnItems` (also behind typed
    Rotation and Angle, which `inspector.turnTogether` now hands to it) and `app.flipItems` with
    `flipItem`, which mirrors as seen on the page: a framed object's middle mirrors, its flip
    toggles and its turn reverses (`frameMatrix` flips before turning, so mirror · R(θ) · F =
    R(-θ) · mirror · F), so the panel's flip toggles changed from flipping along a turned shape's
    own sides to this. Text boxes keep reading the right way: they move and their turn reverses but
    they never take a flip (the engine turns a vertically flipped shape's text upside down, as
    PowerPoint does); a flip that changes nothing (a level text box alone, a bracket along its bar)
    says so and leaves no undo step. Brackets, which the engine draws level or upright whatever
    their rot, no longer take a turn: a quarter turn moves dir to the next side round with the
    frame turned about its middle (upright to across, as tall as the label's room and the ticks,
    from where the ticks end; across to upright, `tick` keeps their length), a flip swaps up/down or
    left/right, and their strip has no Rotation. A grid layout keeps its order, each part mirrored
    in its cell. Lines among the objects keep their links to what moves with them (`detachMoved`);
    `canvas.keepEnds` then keeps a left-out line's end where the object still has a point of the
    same kind (within 0.01 pt), else it follows its point, and turns or mirrors `at` for ends on a
    moved line's dashes (held from its first point). `sitesKnown` now also waits for a line's dashes
    to be drawn for its current shape (`geomKey`): turned or flipped, the old ones (only shifted
    along) sent such an end to the wrong dash.
  - *The page's edge over objects, dimming off the page, and Preview (2026-11-13, the author's
    choices):* a picture over the page's edge hid it (the edge was only the page rect's shadow,
    under the objects). Three switches, in the View tab (Page edge group), the View menu, the
    page's right-click menu and Settings: **Page edge** draws the page's outline over the objects
    (`canvas.pageEdge`, 1 px, above the grid, under the guides), in a theme colour of its own
    (`page_edge`, `--page-edge`, held to 3:1 on the white page and the stage in themes.RULES like
    the guides): vermilion, but teal in Lab notebook (red guides) and cyan in Blueprint (orange
    selection). **Dim off the page** lays the stage colour at 60% over everything off the page
    (`canvas.offPageVeil`, an even-odd path round the page). Both start on and are saved per window
    like rulers and grid (`show_page_edge`, `dim_off_page`). **Preview** (W, as in InDesign)
    clips the objects layer to the page (`#fa-page-clip`) and hides guides and the grid, which
    then don't snap (`canvas.showsGuides`/`showsGrid`, used wherever show_guides/show_grid were
    read); a click off the page picks nothing; selection handles still show, so editing goes on.
    A note on the page says it's on, with Stop; dragging a guide out of a ruler ends it. It's
    the window's, never saved, like Dangerous mode. None of the three is ever exported.
  - *Renaming the file from the title bar (2026-11-13, the author's choices):* the title bar is
    macOS's, so a local NSEvent monitor (`mosaic/app/mactitle.py`) takes only presses on the
    title's text (the title bar's NSTextField showing the window's title, as wide as its text):
    a double-click runs the editor's `rename` command (the release is taken too, so the window
    doesn't also zoom); a right-click, Control- or ⌘-click pops a native menu: Rename…, Show in
    Finder, Copy File Path, then the file and each folder up to its disk with Finder's icons and
    names, a folder shown with the next one down selected (as ⌘-click on a document title does).
    Other presses on the title bar go on to macOS. In full screen AppKit moves the title bar into
    a window of its own, shown with the pointer at the top of the screen, and the monitor follows
    it there. Mac only: Windows renames through command
    search. The dialog is mosaic's own (`panels.renameDialog`): the name selected without its
    extension, the folder (home as ~), and the reason a name is refused, shown there to fix.
    `api.rename_document` renames in place, keeping .mff (or an older .mosaic or .figasm), never over another file
    (a change of case alone is allowed), and moves the file's place in Open Recent and the
    window's record; unsaved changes stay unsaved (store.path changes and "saved" is emitted
    without clearing dirty). Linked pictures keep working since their relative paths are from the
    same folder. A document never saved is named and then saved: the Save dialog with that name.
    File > Rename… is in the menu bar.
  - *Several pages selected (2026-11-13, the author's choices):* ⌘-click (Ctrl-click) adds or takes
    away a page and Shift-click or Shift+arrows a run, as in the Objects list and the Finder
    (Control-click stays a right-click on a Mac). `store.pageSel` holds the other selected pages'
    ids beside the one showing (`store.selectedPages()`, `selectPages()`); an ordinary change of
    page clears it. Duplicate (`duplicatePages`: copies after the last, selected), Delete
    (`deletePages`, one question and one undo step; all of them leaves a blank page), a drag
    (`movePages`, the page showing staying so), a drop in another window (`copyPageAway` with a
    list) and Export / Figure report ("The selected pages", `pagesChosen`) take them all. ⌘C, ⌘X
    and ⌘V with the Pages list focused copy, cut and paste pages: the clipboard's mosaic copy
    carries `pages` (`pagesPacket`, figure_pages' shape), and Paste puts them after the page
    showing through `addFigurePages`, here or in another document.
  - *Protection against crashes (2026-11-13, the author's choices):* unsaved work was copied once a
    minute. Now `app.noteChange`/`keepNow` keep it 10 s after the last change (`KEEP_QUIET`), at
    once on the window's blur, and at least once a minute (`KEEP_AT_LEAST`), by `store.version`
    (counting edits, undo and redo); a copy (~0.6 s for an 8 MB, 19-picture figure) runs on the
    server's thread. Each recovery copy has a `<key>.json` saying which file it's of, so Recover
    opens it as that document (it used to come back untitled, and `open_document` put the copy in
    Open Recent; `read_kept` reads mosaic's own copies without that). `mosaic/app/kept.py` keeps
    a history of recovery copies (one per 10 minutes, the last 18, 14 days) and each file saved
    over as an earlier version (its last 10, by the file's own time; AutoSave's saves at most one
    per 10 minutes), within 2 GB all together, oldest first; renaming moves versions along.
    File > Browse Versions lists both; Put back replaces the figure as one undo step. *(Retired
    2026-12-09 with History on by default: kept.py only reads what it kept, for History's import
    and the Recover dialog's Earlier copies…; below.)* AutoSave is
    the figure's switch (`meta.autosave`, the status bar and File menu): `keepNow` saves into the
    file instead (`save_document(auto)`), changes made meanwhile staying unsaved; closing saves
    without asking (closing.ask, from doc_state's `autosave`); a failed save keeps a recovery copy
    and says so in the status bar.
  - *History (2026-12-01):* checkpoints, the History panel, drafts and Open as Copy,
    shared with prose (the shared library's history.py, historyservice.py and web/history.js;
    mosaic's side is `mosaic/app/figurehistory.py`). *(Until 2026-12-09, then on by default and
    the older keeping retired: "History on by default" below.)* Off until turned on in Settings ▸
    History (every rule a setting there); while it's on, kept.py's earlier versions and editing history
    stop (their folders stay as they are) and Browse Versions gives way to File > History…
    (⇧⌘H) and Save Checkpoint… (⌥⌘S). *(Phase 7, 2026-12-09, the author's decisions:)* History is
    the one way while it's on: nothing in versions/, autosave/history/ or kept-assets/ is written
    or removed then (deleting a recovery copy leaves the copies kept while editing it before
    History; a file changed outside mosaic that History can't take is kept as an earlier version,
    `keep_version(tidy=False)`, nothing trimmed or pruned). The import (`historyimport.import_mosaic`,
    read only) runs at the switch-on and at each start while copies wait
    (`historyimport.mosaic_waiting` through HistoryService's `waiting`: copies of saved figures not
    in imports.json, less those it couldn't read), and Browse Versions stays (`kept_waiting`,
    `app.browseVersionsShown`, looked at every 20 s) until none waits. A figure with no id renamed
    or moved outside mosaic before its first save with History still takes up its imported history
    (`Store.adoptable`: the same file by device, inode, size and time; else, its old file gone,
    `figurehistory.kin`: the same `meta.created`, or most of the same page ids). kept.py's keeping
    and Browse Versions stay for History off: they're the only earlier versions a figure has then,
    and History is off until the person turns it on, so retiring them waits on what replaces them
    (labapp's docs/versioning_plan.md). All figures' checkpoints are in one store in the settings
    folder (`history/`), outside the files, so a picture used by many checkpoints or figures is
    kept once. A figure is known by `meta.document_id`, given at its first save with History on
    (none is added while it's off, so a figure saved before History takes up the history its
    earlier versions were brought into, by its path, when next saved); Save As and a copy made in
    the Finder get their own, their history starting with the original's. A checkpoint is
    `document.json` as the file holds it (`docfile.prepared`) without `meta.modified` and
    `meta.saved_by` (and its id and linked pictures' `held` marks), so an unchanged figure keeps no new one, plus `assets/<sha256><ext>` handed
    over as the cache's files. Checkpoints come from saves (AutoSave's at most one per the
    "while editing" setting's minutes), that many minutes of unsaved editing (where the recovery copy is written, for figures History
    knows at that file) and Save Checkpoint; `mosaic build --save` saves as the app does.
    Restoring or switching versions puts the checkpoint in the editor as one undo step and saves
    it; the figure's id belongs to its file, so Undo never brings an old one back (`store.restore`).
    *(2026-12-07, the author's decisions):* what the History engine calls versions are "Drafts" in
    all of mosaic's text. A figure put back from History (Restore, Undo Restore, a switch of
    draft, Open as Copy) holds its linked pictures as they were then: `figurehistory.hold_pictures`
    marks each linked file that differs as `held` (its mtime and size now), and
    `assets.refresh_asset` passes it by until the file changes again or Refresh All Pictures
    forces it. Undo Restore is one click in the status bar too (`restoreNotice`), as is the
    one-time size notice (HistoryService's `notify`, each window asked to fetch its notices). Off,
    the panel still looks back, restores and opens copies (`keep_current` keeps what was there).
    Thumbnails: page 1 of a checkpoint at 96 px, drawn lazily from only that page's pictures and
    kept in `history-thumbs/<id>/<what page 1 is drawn from>.png`. *(2026-12-22:)* these and Compare's
    pages (below) go with their checkpoints (`_labapp/historypictures.py`, the service's
    `pictures`): a checkpoint deleted or cleaned up takes its own at once, unless one that's left has
    the same; mosaic's start removes any left over; Settings ▸ History ▸ Show a picture of each
    checkpoint, off, removes them all and draws none (Compare then draws its pages for as long as
    it's open, in memory, as it always does the figure as it is in the editor). The status bar names an open draft that
    isn't the figure's first (`history_draft`).
    *(2026-12-07, phases 4-6, app side; branch history-phase36):* `figurediff.py` matches objects
    (in groups too) and pages by id and says how each changed; `figuresides.py` holds states of a
    figure (checkpoints, or the editor's figure) by token for Compare and Combine, draws their
    pages once each (`history-thumbs/pages/<page key>-<width>.png`, 240/480/960/1920 px, served
    at `sides/<token>/<side>/<page>`) and gives each object's box. Restores keep their checkpoint
    as mosaic's next save makes it (`figurehistory.normalise`). Export with History saves first
    and exports a copy without `held` marks; opening a file that carries `history.bundle` takes it
    in after the figure is open (`history_import_file`), offering to turn History on; what History
    keeps of a file as it is (`figurehistory.file_files`) leaves the bundle out. Backups use labapp's shared
    GitHub sign-in and backups (`_labapp/githubaccount.py`, `_labapp/historybackup.py`; api
    `backups`): a sign-in of their own ("mosaic GitHub sign-in (backups)", apart from updates'),
    through the suite's GitHub App; one private repository per figure,
    `mosaic-<name[:60]>-<id[:8]>`, made empty, the mapping in settings (`history_backups`; entries
    from before, `{owner, name, main}`, are found by name and checked by the "backed up by mosaic"
    mark), renamed ones followed, deleted ones made again. `HistoryService(backup_ready=…)` offers
    backups in Settings and the panel only while set up and signed in. Settings ▸ History's line is
    labapp's `historyAccount` (api `history_backup(action, payload)` → `Backups.handle`), with the
    not-set-up line shown. Restore from Backup lists the account's `mosaic-*` backups, restores
    (`Backups.source` → `restore_backup`, then `Backups.restored`), and keeps the figure with its id
    (`history_backup_open`). All of it is inert until the App's client ID is in labapp's
    `githubapp.json` (or `MOSAIC_BACKUP_CLIENT_ID`); the self-test stands in for GitHub with
    `selftest_github` (labapp's `fakegithub`, only with MOSAIC_FAKE_CLIPBOARD).
    *History on by default (2026-12-09, so old code could be removed; reverses 12-01's
    off-until-turned-on):* the preferences' "history" is read whole
    (`figurehistory.rules` = labapp's `history.settings`): on unless the person turned it off;
    "chosen" says the switch is theirs (settings from 8 Dec without it: an "enabled" there was only
    ever written by the switch, so it counts). The older keeping is retired: kept.py's earlier
    versions, copies kept while editing, thinning and pruning, File > Browse Versions
    (`kept_copies`, `kept_waiting`, `browseVersions`, `versionsDialog`), the one-time offer
    (`history_offer`, pref `history_offered`, now in RETIRED_PREFS). kept.py only reads (`load`,
    `is_kept`, `history_of` for the Recover dialog's Earlier copies…); crash recovery (`autosave`,
    `autosaved`, `delete_autosaves`, `discard_autosave`, locks) is api.py's and the same on or off.
    `app_info` runs the import for everyone at the first editor's start, in a thread of its own
    (`_history_starting`: counting 1,800 copies takes over a second; `close_history` sets
    `_history_quitting` so a count that ends after it begins nothing) (`resume_import`: on or off,
    whenever copies wait; Store.claim_for_import claims each figure's record first so a save of it
    meanwhile takes it up), then `welcome`: one status-bar notice for someone who used mosaic before
    (never chosen: History is now on; off by choice: it stays off), fetched by the page at its start
    (`historyNotices`); a long import's progress joins it (`importing` count/total, `import`
    notice), news queued behind restores (`historyStatusNotice`). With History off nothing new is
    kept except a file changed outside mosaic (`_keep_outside`: HistoryService.keep_outside, the
    figure given the id History would give it; one that isn't a figure any more copied beside it).
    The first save with History at a file (an id given or taken up) keeps the file as it was first
    (`_keep_first`, HistoryService.keep_first): mosaic kept the file saved over before, History
    keeps saves. A figure without an id but with an imported history shows it in File > History…,
    on or off (`history_adopted`); the panel's beforeChange gives the figure that id first.
    *Combine (2026-12-07):* `mosaic/app/figurecombine.py` merges three ways by id (base: the
    engine's `ancestor`; mine: the editor's figure; theirs: the other draft's checkpoint or a
    copy's newest): objects (a group's own keys apart from its objects; dicts key by key, a
    frame number by number), their container (page or group) and order (this figure's unless
    it kept the base's), pages, pictures, styles, swatches, symbols, settings and the title.
    Conflicts (changed differently in both, changed/deleted) are listed with a key and settled
    per key, this figure's by default; a page deleted on one side and changed on the other is one
    conflict, its objects going with it. No common checkpoint: refused, never guessed. The API
    (`history_combine_start` / `_finish` / `history_combined`) holds the three states as a
    figuresides session (previews: `sides/<token>/<side>/<page>`, cropped to the object's box in
    combine.js); the result is put in the editor as one undo step, kept with
    `HistoryService.combined` from the editor's own figure before its save (so that save keeps no
    second checkpoint), then saved; Undo Combine is the panel's and the status bar's
    (`restoreShown` is the combine's id). File ▸ Combine with a Copy… refuses the figure itself,
    a copy without its own history (History off, or a Finder copy not yet saved in mosaic) and a
    copy whose file differs from its newest checkpoint.
    *Compare (2026-12-07):* `ui/js/compare.js` shows two held states (`figuresides.py`: any
    checkpoint, or the editor's figure) side by side, pages matched by id, and outlines what
    `figurediff.compare` says was added, removed or changed (one line weight, Okabe-Ito colours,
    words too); each page is drawn and its boxes fetched only as it scrolls into view, at the
    engine's set widths, and both sides are sized by width and height (no CSS scale).
  - *Progress bars (2026-11-13, the author's choices):* an export of a 6-page figure took ~25 s
    (PDF 13 s, PNG 600 dpi 11 s, 1200 dpi 19 s) with only "Exporting…" at the window's foot.
    `mosaic/progress.py`: a job plans weighted steps (run.py's W_* rough seconds at 600 dpi, images
    by (dpi/600)²), says each (`step`, where a Stop takes effect) and moves on (`advance`);
    `Cancelled` stops it, export and report removing the files they'd written. The editor names
    the job in its request's options; `api.job_progress` (polled every 250 ms over the threaded
    server) and `api.cancel_job`. `panels.dialogJob`: settings in a disabled fieldset, the bar at
    the top, Keep working (`progressNote` over the page, made directly: headless Chrome never
    fires the dialog's close event; that event is kept for Escape) and Stop. Time left comes from
    the pace so far, after 2 s. Check and Refresh show their bar after 300 ms, so quick ones don't
    flash. Headless Chrome's virtual clock stands still while a request is out, so the self-test
    stands in for the engine there (fetch held, progress made up); in WebKit it also watches a
    real 1200 dpi export's bar fill.
- **Connectors (2026-10-31):** line and arrow ends attach to connection points and follow them
  (`start_link` / `end_link`: {item, site}). Points come from each shape's own outline (the author's
  choice): corners (sharp ones and rounded corners' middles) and side middles; 8 points round
  smooth outlines; ends of open ones; frame corners and side middles for pictures, text boxes and
  groups; a line's ends and middle; and on dashed outlines each dash's start, middle and end (the author's
  reading of "connect to either end of the dash, or the middle"). The engine gives shapes' points
  as fractions of the frame (connect.py), so the editor follows resizes and turns at once and
  takes the exact points when the engine answers. Links are kept up inside every change's undo
  step; a link to a deleted object is dropped, one whose dash has gone takes the nearest dash.
  Holding ⌘/Ctrl drops an end unattached (the same override as snapping); moving a line on its own
  (drag, arrows, align) lets go; copies keep links only among themselves.
  - *Ends on fused outlines (2026-12-22):* a fused group is one thing to attach to, by its merged
    outline (`fuse.outline`, `connect.fused_sites`: every closed curve of it, holes too), so its objects' points buried
    inside aren't offered. While the group is open for editing, its objects' own points are instead.
    The outline's points are numbered afresh each time it's worked out, so an end is held by place:
    {item: the group, site, on, at}, `on` being the line or shape in it the point belongs to (the line where
    they meet) and `at` the place in that object's own terms: a shape's frame fractions, or for a line
    how far along from start to end and how many points to its right. So the end keeps up before the
    engine has drawn the change, then takes the outline's nearest point, one of the same kind unless
    another is 6 pt nearer (`canvas.fusedSite`). Fused into a bigger group, the end is on the outermost outline
    (`fusedRound`). Unfused or ungrouped, it takes the nearest point of the objects and keeps what it
    had as `was`, for when they're fused again (`linkNow`). Made permanent, it takes the nearest point of the new
    shape or shapes, waiting until the engine has drawn them, as only then are their points known. A line the group's outline depends on, by being in it or by one of its
    lines being attached to it, isn't attached to it (`hangsOn`): each would move the other for ever.
    History's Compare counts such a link as changed only when it's on another object.
- **Recovery copies (2026-10-31):** kept per unsaved document in the settings folder's
  `autosave/`; the recovery offer and Settings can delete them (each delete warns first). A
  recovered document keeps its copy's name, so saving it clears the copy.
- **Journal styles for panel labels and text (2026-11-04):** each journal in `journals.py` has its
  labels' look (font, size, bold, case, and form: "a" or "(a)") and its rules for figure text
  (smallest and largest size, accepted fonts). The author chose: all of a page's labels follow its
  journal; the Label tool's labels and lone-letter text boxes count; journals that don't say how
  labels look get them measured from published figures; and Check follows each journal's text
  sizes and fonts.
  - *Sources:* the journals' own guidelines, read by three research agents on 2026-11-04 (quotes
    and URLs). Some publisher pages refuse scripted reads, so archived copies of the same official
    URLs were read instead.
    Measured labels come from the publisher PDFs of 2025–26 open-access articles in PubMed
    Central's open data (vector labels read exactly; pictured ones from letter height and weight).
    Where stated and printed differ, the stated rule wins: Genome Research asks for 12 pt and
    prints about 9 pt. The Plant Cell's current page gives 12 pt bold but no case; its figures now
    use lowercase, though its 2020 guide says capitals. Molecular Plant had no figure PDF to
    measure, so its labels follow Cell's measured ones (same publisher and figure rules).
  - *Restyling:* choosing a journal restyles the page's labels in the same undo step. With no
    journal before, labels take its whole look; switching journals changes only what still matches
    the old journal's look, so hand changes stay (like text styles' overrides; `labels.js`).
  - *Check:* per page, the journal's smallest and largest sizes (labels left out of the largest),
    its fonts (from mosaic's text and placed PDFs' fonts; "only" lists warn, preferred ones note),
    and labels not in its style. Sizes a journal gives roughly ("about 6–8 pt") are notes. Pages
    without a journal keep the 5 pt smallest size.
- **Journal checks: lines, resolution and files (2026-11-04):** each journal in `journals.py` also has
  its line widths (`lines`), the resolution it asks of each kind of placed picture (`pictures`:
  photo, photo with text or lines, line art, or kinds it wants as vector artwork) and the files it
  takes (`export`: formats, colour, largest file, highest resolution, embedded fonts, alpha
  channels). The author chose all three, a guessed picture kind with an override on the Picture tab,
  the publisher's rules where a journal states none (mosaic's 0.25 pt and 300 dpi where nothing is
  stated), and an Export window that flags what the journal doesn't take without changing the
  settings.
  - *Sources:* three research agents on 2026-11-04 (quotes and URLs; archived copies of the same
    official URLs where a site refuses scripted reads). Cell and Molecular Plant take Cell Press's
    rules (Molecular Plant's own 0.35–1.5 pt lines are from a 2023 page, gone since); New
    Phytologist's resolution and files are Wiley's; Heredity's are Nature Portfolio's artwork
    guide's; Genetics, G3, MBE and The Plant Cell take OUP's where they say nothing (OUP calls its
    guide tips). Judgement calls: Heredity's house style says "rules" no thinner than 1 pt without
    saying whether that means figures, so mosaic's 0.25 pt applies; Science's 0.5 pt (its
    instructions page, 2025) over its 2022 guide's 0.28 pt, and that guide's CMYK only as a note;
    Nature's main figures as vector files (its figure guides refuse JPEG, TIFF and PNG, though its
    final-submission page takes TIFF for photos) and 300 dpi photos (one checklist line says
    450); The Plant Cell's current page (TIFF, JPEG, EPS) over its 2020 guide's PDF.
  - *Picture kind:* `picturekind.py` guesses from 16 px blocks of the pixels (flat colour with sharp
    edges is line art; grain everywhere is a photo; one exact colour meeting the grain with a jump
    is something drawn on it). Tuned on scikit-image's and macOS's photos, the example plots and
    photos with letters, scale bars and axes added: all 44 right, JPEG plots included; a labelled
    photo saved as JPEG passes for plain. `picture_kind` on the item overrides it.
  - *Check:* per page, the journal's thinnest line replaces 0.25 pt (thicker than its thickest is a
    note) and each picture is held to the journal's dpi for its kind, or flagged if the journal
    wants that kind as vector artwork. *Export:* `export_check` runs on every change in the window;
    file sizes are checked once written (`size_limits`; a limit asked "where possible" is a note).
- **Horticulture Research (2026-11-05):** the 15th journal (OUP, Nanjing Agricultural University).
  Its instructions (academic.oup.com/hr/pages/general-instructions, read 2026-11-05) give capital
  A, B, C labels at each panel's upper left, 350 dpi pictures and 600 dpi line art (1200 for
  complex), TIFF/EPS/AI/PDF and no Word or JPEG, but no sizes, text or lines; for those they
  link OUP's artwork guide (2022 PDF: text no less than 7 pt in Arial, Times New Roman, Courier
  or Symbol; lines 0.25–1 pt; combination half-tones 600–900 dpi; RGB recommended; fonts
  embedded; "tips rather than strict rules").
  - *Sizes:* measured from three 2026 articles' publisher PDFs (PMC13091401, PMC13102514,
    PMC13255517), identical in all three: 85.7 mm columns, 177.8 mm (7 in) text width, 241.5 mm
    text depth, so 85.5 / 178 x 241 mm by the usual rounding.
  - *Labels:* the journal doesn't restyle authors' figures, so labels vary. In 13 articles (2026),
    12 used capitals, 7 of 12 measured were bold, sizes ran 8.5–16 pt with 10 pt the middle;
    the only label kept as text was 8.95 pt Arial Bold. The author chose 10 pt Arial Bold capitals.
  - *Text:* The author chose OUP's 7 pt as a note (it's a tip), with its four fonts preferred.
    Genetics, G3 and MBE also fall back on OUP's guide but keep no text rule (the author's choice: leave
    them). On the way, a journal's rough smallest size ("about") no longer lifts mosaic's 5 pt for
    all pages, so Cell and Molecular Plant pages now warn below 5 pt too (before: only a note).
- **The Plant Journal (2026-11-06):** the 16th journal (Wiley, Society for Experimental Biology),
  listed by its full name as the author chose. Wiley's site refuses scripted reads, so its author
  guidelines come from the Wayback Machine's latest copy (2022-10-25): figures 8 cm wide, or up
  to 16.8 cm for full-page composite photographs; lettering "in 8pt Helvetica if possible"; panels
  in lowercase letters. They link Wiley's figure guidelines (2016 PDF; the current
  authorservices.wiley.com page agrees): images 300 dpi, line art 600 dpi and figures with both
  as line art; PDF/EPS for line art, TIFF/PNG for images, any standard type after acceptance;
  under 10 MB each preferred; no line widths or colour mode.
  - *Sizes:* in 17 publisher PDFs (2026) the columns are 79.9 mm and the full width 168.6 mm,
    matching the guidelines, and figures of every kind use the full width, so 80 / 168 mm; the
    text block is 226.5 mm deep (PMC13725933, PMC13732550, PMC13720327 and others), so 226 mm,
    as New Phytologist (also Wiley) states.
  - *Labels:* Wiley re-letters every panel label: in 81 figures from 15 articles, all were
    bracketed, regular weight, about 9 pt (brackets 8.4–8.6 pt tall, capital A 6.5 pt, a 5.0 pt);
    case follows the authors (7 articles (A), 8 (a)). The author chose the guidelines' 8 pt Helvetica
    and lowercase, with the published brackets and weight: (a) in regular 8 pt Helvetica.
  - *Text:* The author chose 8 pt as a note ("if possible"), with Helvetica preferred.
- **Dangerous mode (2026-11-09):** editing the text of placed PDFs and SVGs, the 2026-11-04 idea
  ("Later" on the roadmap) as the author asked for it: a mode switched on in the View menu (and the
  ribbon's View tab, command search), off whenever mosaic opens, with a red status-bar badge;
  everything about a text editable, and movable; each placed copy with its own edits; edits
  re-applied when R saves the file again, those whose text is gone dropped and listed by Check.
  - *Lifting rather than editing in place:* "everything about it" (any font) rules out rewriting
    the file's own strings, so a double-clicked text becomes an ordinary mosaic text box and only
    that text leaves the plot. Only touched texts become objects, so the 11-04 timing worries
    (130-160 labels a figure) don't arise, and untouched text keeps R's kerning and minus signs.
  - *The never-convert rule:* the placed file stays in the document unchanged; the picture keeps
    `lifted_text.hidden` (each text as found: words, size, angle, the middle of its baseline,
    font) and `plottext.derived` makes copies without those texts, cached by content, which the
    editor shows and `with_lifts` gives every export and Check (a synthetic asset per picture,
    never saved). A PDF text-showing operator is swapped for a TJ moving as far, so text after
    it on the line stays put; an SVG `<text>` is removed, part of one hidden.
  - *Matching:* by the same words (a minus sign counts as a hyphen), angle, size within 0.6 pt
    (R's pdf() writes 4.8 pt text at 5 pt) and middle within 1.5 pt or half the size, as R's
    PDF and SVG of one plot sit up to ~1.4 pt apart (it measures text differently for each). The
    box is placed from the copy the editor shows (the PDF since 2026-12-14; see below).
  - *Boxes:* `lift_box` sets the frame so mosaic's first baseline lands on the plot's, lined up
    as the SVG's text-anchor says (PDFs don't say: left), not auto-fitted (it would grow from the
    left); `followLifted` keeps them on their picture through moves, crops, scaling (sizes too)
    and turns. A copy of the picture alone shows the texts whose boxes still exist elsewhere.
- **What the page shows (2026-12-14):** a placed plot is drawn from the copy its PDF export uses
  (`canvas.previewVariant`, in `SourceResolver.for_pdf`'s order, `it.source` first), so what's
  seen is what the PDF, PNG, TIFF and JPEG exports and prose draw. Found on a real figure: R's
  `pdf()` lays out an italic "P." label ~0.6 pt wider than svglite does, so labels touched dashed
  lines in the export only. Options weighed: the PDF export drawing from the SVG (rsvg's
  conversion, and the PDF the author relies on lost), making R's PDF match (the author's R code, not mosaic),
  pdftocairo's SVG of the PDF (vector, but 5-6x R's SVG: 34 MB for a 60,000-point plot, slower to
  scroll than R's). Chosen: the PDF rendered (pdfium), with the fonts R leaves out embedded as the
  export embeds them (`pdffix.with_fonts`; pdfium's stand-in Helvetica Oblique ended a label
  0.12 pt off). Measured in the editor (WebKit, four copies of a plot, `previewperf`): rendered PDFs
  scroll at the display's rate at every zoom, where a large SVG doesn't (a 60,000-point plot at Fit:
  13 ms a frame against 355 ms; 13 against 63 at 200%); they cost a first drawing ~0.35 s later
  (rendered once, then kept) and, zoomed in, a sharper drawing 0.03-1.1 s after the zoom, the
  earlier one showing meanwhile, where an SVG is redrawn sharp at once. A new zoom's drawing goes
  over the old until loaded (no blank picture); a whole drawing is at most `PREVIEW_PIXELS` (16
  million), past that only the part in view is drawn sharper over it (`previewDetail`, the
  server's `clip=`). SVG and PowerPoint exports still use the SVG: the Export window notes it, the
  Picture tab says which copy shows, and SVG copies is the switch: a button in the View tab's Plots
  group (with Dangerous), View ▸ Show Plots from Their SVG Copies and Settings, all in step
  (`plot_preview_svg`). The View tab had 2 px left in WebKit without it, so on 2026-12-15 the
  Grid group's Settings button (the same Settings window as the button always on the ribbon's
  right) moved to View ▸ Grid Settings…, which opens Settings at the grid, and Plot text became
  Plots. Tests: `tests/test_preview_export.py`, self-test
  `previewexport` (a made-up plot, `tests/data/preview_export`), timings `previewperf`.
- **Kerning (2026-11-09):** letter pairs set as the font says. The author chose: new text kerned at
  every size (with a Kerning box on the Text tab), text from PowerPoint as each run's own setting
  (`kern`, hundredths of a point: kerned from that size up, so PowerPoint's default 12 pt leaves
  figure text unkerned), and saved figures left as they are (a run kerns only with `kern: true`).
  - *Source:* `Face.kern` reads the font's GPOS kern feature (pair positioning, glyph pairs and
    classes, extension lookups), else its kern table; no shaping library. Pairs stop at the
    characters a line can break after, so no kerning crosses a line break.
  - *Exports:* the layout's advances carry the kerning; PDF writes a TJ with the gaps (unkerned
    runs are the same Tj as before); SVG keeps textLength, so a viewer's own kerning is held to
    mosaic's width; PowerPoint gets `kern="100"` (from 1 pt up) or `kern="0"`.
  - *R:* R's pdf() kerns with Adobe's Helvetica AFM (about 250 pairs, "Ty" -120/1000); macOS's
    Helvetica has 105 pairs ("Ty" -55), so lifted text gets closer to R's spacing, not identical.
- **Refresh All Pictures (2026-11-09):** The author's choices: re-read everything (every linked file
  whatever its date, an undone update included, and copies saved beside a file since it was
  placed), every page, a Refresh button in the Home tab's File group plus File menu, the page's
  right-click menu and command search, and ⌘⇧R. `refresh_asset(force=True)` re-reads each
  variant and `_new_copies` adds siblings as `new_asset` would (same name, same size within
  0.05 pt; PDF and SVG, PNG only for a picture without vector copies). It's one "Update from file"
  step, so its undo asks first as an automatic update's does, and texts lifted out in dangerous
  mode are matched again in the new files.
- **Text section in the Home tab (2026-11-04):** font, size and the rest in the ribbon, beside the
  properties panel's Text tab (`ui/js/textribbon.js`). The author chose all the extra controls
  (superscript and subscript, bigger and smaller, top/middle/bottom, the text style list, line
  spacing), changes to just the highlighted words while typing, a switch to Home and back, and
  text boxes only (one or several; not shapes with text, nor scale bar and bracket labels).
  Since 2026-11-18 (the author's choices) typing in anything the editor opens on counts: bracket
  labels, and any shape (rectangle, ellipse…), which shows Home with the whole section while
  typing; a shape with text only selected still leaves the tab alone and the section greyed out.
  - *Layout:* two rows of small controls, as in PowerPoint's Font group, no taller than the
    ribbon's other buttons, between Edit and Clipboard (moved there from after Clipboard at
    the author's request). The Home tab still fits one row at 1440 px.
  - *While typing:* a change to highlighted words puts what's been typed into the document as
    one undo step and the change as another, then fills the editor again with the same words
    highlighted (`canvas.retype`). Text and its positions ([paragraph, character]) are read
    from the editor the way typing is read back, so they always agree (`readEditor`). ⌘Z
    before any more typing undoes the change and typing carries on (`canvas.undoTyping`); after
    more typing, ⌘Z is the text's own again. Bold, italic, underline, superscript and subscript
    use the editor's own commands, as their keys do.
  - *Only the caret:* a change applies to what's typed next, through a marker at the caret (a
    zero-width space in a span of the new look, `canvas.pendingStyle`), taken out when the text
    is read back.
  - *The tab:* selecting text shows Home, remembering the tab before. When no text is selected
    any more, that tab comes back, unless one was picked by hand meanwhile. It isn't saved as
    the tab to open with. Settings: `text_home_tab`. (Since 2026-11-22: the ribbon rule below.)
  - *The properties panel's Text tab* now goes through the same changes, so what it changes
    while typing stays when typing ends (before, the editor's copy of the text overwrote it).
- **Closing with unsaved changes (2026-11-03):** asks Save, Don't Save or Cancel, naming the
  figure (`app/closing.py`). The author chose the Mac's standard wording, each figure in turn
  when quitting, Don't Save keeping an up-to-date recovery copy, and Windows too.
  - *The question:* on a Mac, a sheet on the window (`app/macclose.py`); on Windows, a message
    box where Yes saves.
  - *Closing a window:* the window stays open while it asks (pywebview's closing event is
    answered "not now"). mosaic then closes it once the editor has saved it
    (`app.saveToClose`) or kept its copy (`app.keepCopy`, waited for up to 5 s).
  - *Quitting:* goes through pywebview's application delegate, with mosaic's own
    `applicationShouldTerminate_` in its place. With unsaved figures that answers "not now" and
    asks about each in turn (front window first). Once each is saved or answered Don't Save,
    mosaic quits itself. A Cancel, or a save that doesn't happen, leaves every window as it was.
    A second quit while it asks is ignored.
  - *Not NSTerminateLater:* while a reply is pending, a second quit (⌘Q again, the Dock) ends
    the app at once without asking the delegate (seen in a test on 2026-11-03: the changes were
    lost). The cost
    of answering "not now" instead: a logout or shutdown is called off, and has to be started
    again once the figures are answered.
  - *Fallback:* pywebview's own two-button question still asks if any of this fails.
- **Collaborators (2026-10-31):** installers that set up conda too (the author's choice):
  `install-mac.command` / `install-windows.bat` install Miniforge if there's no conda, then the
  environment, a non-editable mosaic and the app or shortcuts; re-running updates. Docs:
  README (install, quick start, feedback) + tutorial + user guide, with screenshots of neutral
  sample plots (the author's unpublished figures stay out); feedback through GitHub issue forms.
- **Objects list (2026-11-01):** a tree of the page's objects, front to back, groups opening to
  show their parts (the author's choice, over a list of one level). The selection stays at one
  working level, as before, so picking a part of a group in the list works inside that group
  (isolation mode), as double-clicking it on the page does. Rows drag like the Finder's: the row
  follows the pointer and the others slide apart (the author's choice, over a line marking the place);
  the depth a row goes to follows how far across it's dragged; the page draws the new order while
  dragging (a copy of the page put back for each new place, one undo step on letting go). Rows go
  into and out of groups and onto pages in the Pages list; a clipping mask's shape stays its top
  part. The Pages list drags the same way (layers.js, listdrag.js).
- **Selecting several (2026-11-02):** ⌘-click (Ctrl-click on Windows, where Control-click isn't a
  right-click) adds an object at once, so ⌘ held from the press of a drag moves the whole
  selection unsnapped, as in Keynote, PowerPoint and the Finder (the author's choice, over a ⌘-drag
  that moves the pressed object alone); on a selected object it takes it away only on letting go
  without a drag. Shift-click still adds or takes away at once. A ⌘- or Shift-press on empty page
  keeps the selection (a missed ⌘-click loses nothing) and its box adds. With Option held as the
  box is let go, it takes what it touches where a click would pick it: a line within half its
  width, an area fill's area, anything else its frame. **Select Same** (selectsame.js, the author's
  choice of extras) matches any selected object's fill colour, line colour or width, fill and line
  (with dash), the fonts, sizes or colours of its text runs, or its kind (a preset's name, text
  box, line or arrow, picture, equation, zoom inset, one symbol's copies); "none" matches "none".
  It keeps to the working level like every selection, so a group's parts count only inside it.
- **Documents and windows (2026-11-02):** a mosaic document double-clicked opens in mosaic, and each
  document has a window of its own (the author's choice, over replacing the open figure). The Mac
  app owns the types (`io.github.matthewwdavis.mosaic.mff` for .mff since 2026-11-16,
  `io.github.matthewwdavis.mosaic.document` for .mosaic, and
  `org.figassemble.figasm` for .figasm, from when it was called FigAssemble; declared in its
  Info.plist, registered with LaunchServices as the app is made) and takes decks as an
  alternative, for Open With. macOS
  sends documents as an "open documents" Apple event, at launch and while running; mosaic
  installs its own handler for it (macopen.py) in applicationWillFinishLaunching, as Apple
  documents, rather than going through pywebview's delegate. The windows share one process and
  one engine: each editor sends its window's number with every request, so dialogs, the title
  and the close confirmation go to the right window. New, Open and Open Recent use the window in
  front if it's blank (nothing on any page, nothing unsaved, no dialog open; the author's rule), else open
  a new one. A document open already comes to the front, and closing the last window quits (the author's
  choice, over staying open with no windows). Documents arriving before the first editor has
  started wait until the launch has finished (applicationDidFinishLaunching), so a double-click
  that starts mosaic opens the document in the first window. The Mac menu bar works in the
  window in front, which sends its own ticks when it comes to the front. On Windows the installer
  registers the type in HKEY_CURRENT_USER (no administrator needed), and each double-click starts a
  mosaic of its own, as Notepad does (the author's choice, over sending it to the open window).
  Rulers, grid, guides, snap and the interface's state are each window's own (the author's choice), while
  Settings are shared: a window takes changes from another when it comes to the front. A mosaic document
  dropped on the window adds its pages (the author's choice, over opening it), with the swatches,
  symbols, styles and pictures they use. One that's the same here is shared, and one whose id
  means something else here gets a new id. Recovery copies a window is writing are locked
  (flock, or msvcrt on Windows), so another mosaic running at the same time doesn't offer
  them back as lost work. The lock goes when the window closes or the process ends, however it
  ends.
- **Slides, posters and the Size menu (2026-11-02, the author's choices):** the standard sizes come
  in groups: paper (A4, US Letter), slides as PowerPoint makes them (16:9 its default, exactly
  960 x 540 pt; 4:3 its old Standard; 16:10) and posters (48 x 36 in, A0). The author didn't take the
  smaller 16:9 (Google Slides' 10 x 5.625 in). Size, in the Home tab, offers these and every
  journal's figure sizes (one Journal submenu, as menus here go one level deep) whatever is
  selected, with Swap width and height and Custom size…; the Page panel shows only with nothing
  selected, which hid the sizes (the author's choice, recommended). Settings → New documents gives the
  size new documents start at, any of the same sizes (the author's choice); a size this version doesn't
  have falls back to A4.
- **Colour vision side by side (2026-11-02, the author's choices):** Side by side (View tab, beside
  the preview's list) shows the page normally and with each preview at once, from copies of what
  the page shows: each copy has its own colour matrix filter, loses its ids (so its references
  to clips and gradients reach the page's own definitions) and isolation mode's fading. Clicking
  one previews it on the page. Command search finds each preview by "colour blind", "color
  blind" or a kind's name. The author didn't take a shortcut to step through the views.
- **Deleting the only page (2026-11-02, the author's choices):** a document always has a page, so
  deleting the only one puts an empty page like it in its place (its size, standard or journal
  size, background and guides, named Page 1) rather than refusing; one with objects asks first, as
  any page does. + Add page makes the same empty page, now keeping the page's standard or journal
  size too.
- **Export and report windows close when done (2026-11-02, the author's choices):** once the files
  are written the window closes, even with warnings (the author's choice), and a note at the top of the
  page names them, with Show in Finder (Explorer) and the warnings. It goes after 10 seconds but
  not while pointed at or focused, and one with warnings stays until closed so they're read (a
  failed export keeps its window, with the error). The figure report's window does the same. The
  notes along the top of the page now stack in one column (the colour vision note, then this
  one), and presses on any note stay off the page: before, a click on a note's button also reached
  the canvas underneath, which could select or deselect what lay under the note. Fonts embedded for
  placed PDFs are reported as a note, not a warning (export results have `notes` beside
  `warnings`), so they show as a plain line and don't keep the note open (the author's choice).
- **Picture menus; every outline choice on every object (2026-11-02, the author's choices):** each
  list in the Style tab is a picture menu (inspector.pictureField): a button showing the choice's
  picture and name, opening a menu (contextmenu.js, with pictures, group headings and greyed lines)
  with a picture of every choice in the object's own colours and width (the author's choice over picture
  buttons or a picture beside the list). Dashes, arrowheads and outlines are drawn by the engine
  (one resolve request for a menu's pictures, kept by what they draw), so they look as on the page;
  ends, corners, fills and routes are simple SVG drawings (pictures.js). This replaces the 10-31
  rule of offering only outline choices that look different (the author's request): lines and open shapes
  now have Left side and Right side (left or right going from start to end; resolve.with_outline
  clips Both sides to a one-sided buffer of the line drawn whole, carried past its ends for the
  arrowheads), the author's choice over "as if the ends were joined"; a fill with no line has Both sides (a
  band along the edge, half over the fill). Choices that change nothing yet are greyed out with the
  reason (the author's choice over hiding them or allowing them): Gaps on a solid line, Sides on something
  with neither line nor fill, an arrowhead's size before there's an arrowhead.
- **Guides from a click on a ruler; a guide's menu (2026-11-02, the author's choices):** clicking a
  ruler puts a guide at that spot, across it (the top ruler a vertical guide), while a drag out of
  a ruler still brings one out along it (the author's choice, as in Illustrator). The author chose rounding to the
  ruler's ticks over snapping to objects. The visible ticks are 5 mm apart at 100% (finer ones would
  crowd), so a click rounds to the finest step that divides them and is at least 2.5 px on screen:
  1 mm at 100%, and a click on a tick lands on it. ⌘ (Ctrl) or Snap off gives exactly where
  clicked, per the author's rule that automatic behaviour has an override. Pointing at a ruler previews
  the guide with its position (the author's extra). A press that moves less than 4 px is a click. A guide's
  right-click menu (on the page where no object covers it, or its mark on a ruler) has Remove
  guide, Remove all guides and Hide guides (the author's choices; not under objects).
- **Where a fill stops (2026-11-03, the author's choices):** a fill stops at its lines' middle (as
  drawn, the default: the author's choice, so nothing changes), their inner edge or their outer edge
  (fill_reach), for a shape's own fill and for an area fill (the author's choice). It shows only in the gaps
  of dashed or dotted lines or through see-through ones, so the list is greyed out otherwise.
  skia-pathops traces each line's whole outline, dashes left out (fillreach.reach): inner is the
  fill less what the lines cover, outer the fill with what they cover, kept to the area grown by
  the widest half line so lines running on past an area's corner add no stubs. Curves stay curves.
  Area fills keep finding their area from the lines' centres; only the drawn fill changes.
  PowerPoint export takes such a shape as an exact picture; an area fill's freeform takes the
  drawn area. Pathfinder's skia conversions moved into fillreach.py.
- **Fused outlines (2026-12-21; a live switch, the author's choice over a one-time command):** a group
  with `fuse: true` draws its lines, arrows and shapes as one outline (fuse.py); without it nothing
  changes, so older figures open as they were. The switch, above the properties panel's tabs, groups
  a loose selection first. `fuse.parts` gives the objects a fused group is drawn as: one freeform
  (or a few, below) where its lowest line or shape was (so a label or picture over it stays over it), each shape's text
  over that, the rest as they are. The resolver, the PowerPoint writer and Check all go through it,
  so the editor and every export agree. The freeform's edge is a shape's own
  path, and round a line half the fused line's width outside what it paints, so the
  line keeps its thickness inside its outline and the outline keeps its weight. skia-pathops
  strokes and joins the areas at 64 times their size (its curves are within a quarter of a unit) and
  keeps curves; shapely checks each result, closes hairline gaps along edges that only touch,
  and stands in with 0.002 pt straight edges if skia fails. A curve's stroke is checked too: at some widths
  skia's missed by up to half a point beside it (about 3% of random smooth lines), and is then
  traced from straight edges, which it doesn't miss.
  *Fused groups fused again (2026-12-21, from a callout: two fused pairs of outlined lines and the frame they
  flare to):* the frame filled with the lines' colour, came in front of the panels in it, and kept a bump
  and a stub at its corners. Now groups in the group make no difference, however deep. The look comes
  from the shapes, line and fill each from the top one that has it (`look_from`), and a line's only
  where no shape has one: a line's colour is made for a line. What was empty stays empty: the
  freeform has a path for the fill and one for the line where they differ. An outlined line meeting a shape
  whose line is outlined is the same double line, so it joins as a line (`is_band`, `_banded`):
  what they paint is one area, and that grown by the outline's width another under it, each a freeform.
  A line drawn round so narrow an area as one line can't meet the other at a shallow angle without a
  blunt end; two areas can. A line in the frame's fill colour, or a plain one of another colour, is
  still part of the inside. Where nothing is filled there's no inside to be part of, so every line joins the
  shapes' line as a line and stays solid (2026-12-22, the author's choice; an arrow on an empty box came out
  hollow before), whatever that line's dashes or outline. It takes the colour of the shapes' line, since one
  outline in two colours would show a seam where they join, and keeps its own width and dashes. A shape with
  nothing to see (a clear fill, no line) has no part in it. An area fill whose lines are being fused comes along
  (`fuse.js areasWith`): it's drawn under the line in its own colour. It was counted as inside, so the frame opened
  onto it; since 2026-12-24 it takes no line away (below). The group goes to the place in the stack where it swaps the fewest overlapping objects
  (`fusePlace`), rather than the top one's. Shapes that touch by less than the line's width (two
  circles at a point) keep their own outlines there: joined, the opening would be a slit across the line.
  A mitred line's sharp corners where objects meet are cut off by a few hundredths of a point
  (`_blunted`), so its point there doesn't run far into the shape; the objects' own corners keep theirs.
  *Round joins (2026-12-21, an option; sharp by default, the author's choice):* `fuse_round` on the group is
  a radius in points (up to 72), along the middle of the line round it; without it nothing changes
  (`fuse.rounded`). Growing the area by the radius and shrinking it back fills just its inward corners. A
  filled corner is kept only where two objects make it (one alone wouldn't have), so arrowheads and
  stars keep theirs, and objects that don't touch aren't joined. A gap the objects enclose never goes:
  its corners take the radius halved until it fits, or stay sharp. The shapely result only says where
  the corners are; the outline keeps its own curves, cut there, with true arcs between (fine straight
  edges if they can't be traced). The last radius used is the `fuse_round` setting.
  The freeform's frame is along the sides of the shape whose look it has (its rotation and flips), and the
  outline is worked out there, so turning or flipping the group turns all of it, its gradient and its
  dashes too (with an upright frame, a gradient ran across the page however the group was turned).
  *The Fuse panel (2026-12-22, the author's choices):* the switch stays above the tabs, one line, and ticking it
  opens a Fuse section under whichever tab is open and scrolls to it. It's a folding section after the tabs'
  panels rather than a tab, so it's there beside Arrange and Style alike.
  *Whose look:* `fuse_line` and `fuse_fill` are ids of objects in the group; one that isn't there, or has
  none to give, counts as absent (Automatic, the rule above), but stays noted, so an undo or putting the object back
  brings the choice back. Choosing the object Automatic picks changes nothing in the drawing. A line chosen
  where shapes have lines of their own gives its line and outline as if they were a shape's. A line's colour isn't
  offered as a fill.
  *Each line's own colour* (`fuse_colors`; `_layers`, `_fills`): only colours change, so the outline can't move when it's
  switched. The fused inside, or the fused line, is cut into one area per colour, bottom to top: the lines in the
  group's order, the shapes' own part over them, which puts the seam at a shape's edge (for lines that join its line,
  that line's outer edge). An opaque colour runs on under the one over it, so no hairline of the page shows
  between them; a see-through one is cut off there. Lines crossing overlap in order; one ending on another as wide or
  wider stops at its edge, and two as wide as each other ending at a point are cut along the middle of their angle.
  What Round joins adds to a corner goes to the line there. If every line has the look's colour anyway, the drawing is
  the one without it.
  *Make permanent* (`fuse.permanent`) takes `fuse.parts` as they are and only strips what marks them as fused, so it
  can't differ from the live drawing: one freeform, or a plain group of the pieces, texts and unfused objects. Area
  fills that followed a line that's gone become ordinary shapes. It's rounded for good, without `round_joins`.
  *Copied settings:* a part of the copied style (styles.js), not a tool of its own. A fused group's style is the look it's
  drawn in, plus on or off, the radius, the colours switch and its top line's look. Whose look isn't copied, as the ids mean
  nothing in another group: the look itself is put on the target's shapes instead.
  *Round joins on a freeform (2026-12-22):* `round_joins`, a radius in points, applied where a shape's paths are made
  (`resolve.own_paths`, the one place for drawing, clipping, connecting and picking), by the same `fuse.rounded`. The
  path itself doesn't change, so its points can still be edited. Contours that cross are joined first; ones that
  don't close stay. PowerPoint gets the rounded outline. Rounded, the outline starts somewhere else round, so its
  connection points take the names of the sharp one's nearest them (`connect._round_joins_sites`): a line's end on a corner
  stays on that corner.
  `fuse.outline(group)` gives the merged outline as one path on the page, for connectors and callouts to go by.
  In the editor (fuse.js) the merged outline is a drawing of its own among the group's objects, from the
  engine, moved with the group without being drawn again; the objects' own drawings are hidden but
  for text, and still take the clicks inside the group.
  *Pictures' borders (2026-12-24, asked for as "fuse outlines with photo border"):* a picture with a border is a
  member (`fuse.fusable`), fused as `fuse.as_shape` makes it: an unfilled shape of its frame or crop shape, turned and
  flipped, with the border as its line (flat ends and sharp corners unless the border says otherwise, `fade` left out)
  and the border's outline as its outline, the twin `resolve.picture_border` already draws. A picture with no border
  stays out, drawn exactly as before (`tests/data/fuse_pictures_golden.json`, made from main before the change). The
  picture keeps its place in the stack and is drawn without border or outline. The fused drawing splits in two: what's
  filled stays where the lowest member was (id `<group>`), and the line, its outline and any fill over a picture go in
  `<group>-over`, just over the topmost bordered picture (inside its own subgroup if it's nested), as the borders
  were over their pictures. The fill follows the stack (`fuse._on_pictures`): it's never painted over what showed of a
  photo, except where a filled shape or line in front of that photo covered it anyway, all of that object then going
  over (an opaque fill runs on under it too, so no seam shows; a see-through one is cut so it isn't doubled). The
  rejected ways: moving the pictures down under the fill (breaks "the picture stays in its place"), clipping holes in
  the photos (doubles edges with transparency and PowerPoint can't keep it), or the whole drawing over the top picture
  (it would cover the texts and pictures between). A picture counts as an area with no fill of its own: not an "empty"
  shape (the panel's "Shapes with no fill stay open" leaves it out), and a filled shape's Round joins corner next to a
  picture is filled (`_with_corners`), since the photo has nothing to fill it with. The outline round the line
  (`_under`, `_banded` with `pics`) keeps off what's filled where no photo shows, and goes round the line over the
  photos and round what's filled over one. Keep each line's colour works as with shapes: only lines keep theirs, so
  the border takes the edge's colour unless it is the edge (Automatic, or Line from). Line from lists the picture,
  shown by its border. A frame with title tabs whose base is a picture already had its line on its `edge` shape round
  frame and tabs; that edge now fuses as the picture's border would (`fuse.picture_edges`, the editor's drawing marks
  it `picture_edge`), so it's consistent with a bordered picture and the line goes over the photo. A shape frame's
  tabs in a fused group stand apart as closed shapes; the picture frame keeps its edge, as the tabs reaching into
  the frame to hide their seam would otherwise be filled over the photo. `border.fade` doesn't apply in a fuse (the
  line is all the members'): the tick gives way to a note, as on a frame whose line goes round its tabs, and the
  picture fades alone. *Make permanent:* the pieces as drawn, so the picture loses border and outline and keeps its
  id, the `-over` freeform over it. *Editor:* the drawing (`fusedDrawing`, LOOK keys now with `border`, `mask`) leaves
  the pictures out (`parts` with `fused`), `Resolver` gives the over part apart (`Resolved.fused_over`) and
  `Api.resolve` returns it as `over`, with the outline and connection points of both; `canvas.syncFused` keeps it in
  an element of its own (`e.over`) that `syncChildren` puts just after the top picture's element and `renderVector`
  moves with the drawing. A picture in it gets `fused-border`, hiding only its `.picture-border`. PowerPoint and
  copy-out get the pieces as freeforms with the picture, unbordered and so no longer an exact picture of itself,
  between them, as on the page. Existing fused groups with a bordered picture in them now draw it joined; that was
  the request.
  *Keep each line's dashes (2026-12-24, asked for with a hand-built zoom callout from PowerPoint: a small dashed
  rounded rectangle, the big solid frame and two solid connectors, all white 0.75 pt with a black 0.5 pt outline):* before, the fused outline was drawn all round in the edge's line (the top shape's, the solid frame), so the
  small box came out solid, with Keep each line's colour too: that only recolours lines, and the "keeps its own width
  and dashes" in fuse.py's notes is about lines that join the line as lines (a dashed line was always drawn as its
  dashes), never a shape's edge. Now `fuse_dashes` true (a choice of its own, next to the colours') splits the line
  round the shapes in stretches (`fuse._stretches`): along the outline, every 0.2 pt and then closely where it changes,
  whose edge it runs on (the top one within 0.08 pt; the edge's own dashes along none), solid where a line that joins
  it as a line lies over it, a stretch shorter than the line is wide going with the one before. If that's all the
  line's own dashes nothing changes (a group of solid shapes is drawn as ever). Otherwise the line is drawn as areas
  through `_banded` (as lines that join it already were), its band from `_kept_band`: each solid stretch stroked as a
  line with its corners, on round into the first dash either side by half the band's width so a corner where they meet
  is whole; each dashed stretch laid out by `dashes.layout` from end to end (a dash at each end, as `even_dashes` does
  for an open line, so there's no stub where it meets the solid line); a whole closed curve in one dash pattern laid
  out round it with no seam. The outline round it is the same band grown, so round each dash as `with_outline` goes
  round a dashed line (gaps filled for "both_filled"), and one band round the solid stretches and the lines. The
  dash pattern is the stretch's shape's (dash, spacing, even), at the fused line's width and ends. *Defaults:* a key
  absent (every group fused before) or false draws as before (`tests/data/fuse_dashes_golden.json`, from main); the
  editor sets it true when it fuses objects dashed differently (`main.group(true)`, `fuseOutlines`), and when an edit
  changes a member's dashes so they differ (`fuse.keepDashes`, run by `store.update` for every route), and unticking it
  stores false, so fusing them again later doesn't tick it again. Make permanent strips it with the other keys; Copy
  look (styles.js `fuse.dashes`) and a callout's kept join settings carry it; Compare and Combine see it as any key.
  PowerPoint and copy-out get the line as filled freeforms, as for outlined lines joining an outlined frame.
  *Each shape's own line and fill (2026-12-24, asked for after one box in a fused group was given another line
  colour and nothing changed):* `fuse_lines` true: each closed member's runs of the line round them (the same runs
  kept dashes use, `fuselines.kept`, a run's owner the top member whose edge it lies on) have that member's colour,
  opacity and width (`Run.stroke`); `bands_by_look` paints them grouped by look, each run joined to the next by half
  the narrower's width past where they meet, and `_banded` layers them over the lines that join (`_layers`: the top
  member's over where two meet). A member with no line, and a stretch along no member's edge, has the fused line.
  The outline round it grows from each run's own width. `fuse_fills` true: `_fills` gives each filled shape's own
  area its fill, bottom to top, so the top one's shows where they overlap (an opaque fill runs on under, no seam);
  lines inside keep the fill they'd have (their own colours with `fuse_colors`). Where all are alike (with the
  fused line's look, or its fill) either key changes nothing, and a group without them draws as before
  (`tests/data/fuse_own_golden.json` "before", from main; "own", the new drawing). The editor sets each true when
  an edit changes a member's line look or fill and they then differ (`fuse.keepOwn`, with the dashes, in
  `store.update`), never at fusing; unticking stores false. Copy look carries them (styles.js `ownLines`,
  `ownFills`), as do a callout's kept join keys; Make permanent strips them. PowerPoint and copy-out get filled
  freeforms, one per colour, as for kept dashes.
  *Kept dashes laid out two ways, and parts left out (2026-12-24, after trying it on the same zoom callout):* the
  per-stretch layout above made the small box's dashes start again at every join and drew it solid under each
  connector; he wanted the whole dashed box to stay as it was with the connectors coming out of it like a callout's,
  and the frame's left side between the connectors gone. The stretch code went; fuselines.py has what replaced it.
  `fuse_dashes` true ("As they were", the default, and what groups saved with true now draw) maps each member's own
  dashes, laid out on its own outline as `even_dashes` does unfused (`_member_dashes`), onto its part of the fused
  line (`kept`: runs along the fused outline by owner, sampled every 0.2 pt then bisected, and the dashes' middles
  measured onto the run), so they're exactly where they were, with the member's own dash ends. `"joins"` ("Spaced
  to the joins") lays them out again with `dashes.layout(..., centre=)`: each place a line joins becomes an anchor
  as a corner is, corners within half a repeat of one dropped, and the dash on it re-centred (its two halves are fitted
  to the runs either side, so they differ) by `_centred`. Unlike true, it applies even where every member shares the
  fused line's dashes. `fuse_hide` is `[[member id, from, to], ...]`, clockwise on the member's own outline in its own
  frame, so it goes with moves, turns, flips and resizes: a place is k + f along the member's stretches (`Outline`: a
  box's eight, as callouts number them, an oval's quarters, else between its corners) or a line's id, found where
  that line's nearer end, carried straight on, lands on the outline, else where a straight line from the end touches
  it on the drawn side, else nearest (`place_of_line`). Nearest made a hook at his connectors, whose ends stop about
  1.9 pt off the frame's rounded corners; the ray and tangent don't. Hidden runs draw nothing; the band (`band`)
  closes with the line's cap or runs into a joining line's band, and a line whose end a hidden part starts from gets a
  bridge (`_bridges`/`bridge`: the line carried on to the outline, with its band), so the opening is clean. The editor
  asks `Api.fuse_choices` (pieces: per closed member, split at corners and joins; members: page sides with on/off/mixed,
  Open between the lines where two lines from one cluster, by footprint distance, come to it) and `Api.fuse_edit` for
  the new list (a piece toggled, a side, an opening, all). Choosing on the page is `fusecut.js`'s canvas mixin, drawn
  with the callout cut classes; each click is one undo step. Connection points and attachments ignore `fuse_hide`
  (a line attached to a left-out part keeps its place). Copy look carries it by member position (`styles.js`), a copy
  remaps its ids (`copyItems`, symbols), Make permanent keeps the look, Compare and Combine see it as any key.
  Two more of his figures, the same day: a flare callout (a fused group holding a fused group of two ticks and two
  lines flaring out to a rounded box's top corners, and the box, with words) and a photo with a dashed bracket and
  dashed connectors. A line now comes to a member by one end (`comes_to`: the end nearer meeting, by its line or, for
  a box, its frame's edge, so a flare line whose tick end is 2.5 pt above the box comes to it at the corner); `NEAR`
  went from 1 to 0.5 pt between the bands' edges (the ticks no longer count); a box's frame-edge test reaches as far
  as its corners can be rounded (`_inset`); and where no one thing has two lines coming to a member but exactly two
  lines do, those two can open it. `_banded` cuts a line's band away inside the shapes, as their line covers that
  edge; along what's left out nothing does, so the cut there is taken back (`fuselines.strip`), or a flare lying just
  above the box loses the underside of its outline. A report that the small dashed box's right side went when both
  connectors were fused wasn't reproduced, in the engine or in the editor's drawing, on main or here, in any mix of
  members, order, dashes, colours or round joins tried; `tests/test_fuse.py` and the fuse self-test now hold it.
  *An area fill among them (2026-12-24, "I want the entire dashed box here"):* that report was his group's first
  member, which none of those copies had: an area fill (geom region) in the wedge between the small box's right side,
  the connectors and the big box's left side. A fill counts as inside the fused outline, so the edges it runs along
  were inside too, and went: the small box's right side, the dashes at its right corners cut off where the fill
  starts, and the big box's left side between the connectors. With kept dashes (either layout) a member with dashes
  of its own that an area fill touches is now drawn whole along its own outline (`fuselines._beside_fills`/`_whole`:
  its runs of the fused outline hidden, its own outline added as runs with its own dashes and `fuse_hide`), its band
  kept by the strip cut, over the fill, as unfused; true counts as in use for it even where every member is dashed
  alike. Solid members and groups without kept dashes drew as before (the big box stayed open there).
  *An area fill takes no line away (2026-12-24, the author's choice, "the fusing on the circle callout I made in
  overview makes the left of the circle disappear and I would like it to stay"):* his circle callout (two circles,
  two lines, the wedge between them filled) lost the big circle's arc facing the small one, solid lines, no dashes:
  the same fill rule. So a fill no longer counts as inside, in any look (`fuse._fused` leaves area fills out of
  `each`, and `outline` out of what it unites): every line round it is drawn, the fill under them where it was, in
  its own colour; the special case above is gone (`fuselines` as before it). A line beside a fill that should go is
  left out on purpose, by Sides, Open between the lines or Choose on the page, as for any member, ovals included;
  the fill fills the same wedge, as it takes its shape from its lines drawn or not. The figure-2 zoom callout's big
  box gets its left side back; Open between the lines on it gives the old look. Fused groups with no area fill draw
  byte for byte as before this change (844 groups: the test corpus, flare and dash cases, and random mixes).
  *Lines inside an empty shape are drawn (2026-12-24, "I am having trouble fusing the dashed lines in the inner box
  in figure 3"):* his hand-built callout opens a dashed box's left end into a bracket inside it: two dashed
  connectors from the box's top and bottom sides in to a solid bracket. Fused, the connectors and the bracket went,
  kept dashes or not: `_banded` cut every band away inside the shapes, as their line covers the edge where a band
  pokes in. Now only a filled shape or a picture hides what's inside it (`_inside_cuts`): inside an empty one only
  what pokes in past its edge goes (a band's parts inside it whose every point is within a band's half width, the
  outline and the round joins of its edge), and a line that runs on inside it is drawn whole, its dashes kept. Of the
  844 groups 89 change, each by a line drawn on inside an empty shape (one golden case, `dashed_line_into_a_box`,
  written again; the arrow on an empty box's test now draws its part inside). The rule of 2026-12-22, empty shapes
  stay open, now holds for lines too. Open between the lines takes the part of a member's line between the joins on
  the side the lines go to (`openings`, by mean distance to what they go to), which for his box is its left end, the
  short way round; nested in a fused group of their own as saved, it draws as the flat group.
- **Callouts (2026-12-22, the author's choices):** lines from a detail to a frame round the panels that show it. A
  callout is a group with a `callout` key: the key holds where it goes, its objects how it looks (model.py). After every
  change `followCallouts` (callout.js, from `canvas.followLinks`) draws the objects again from the key and from where what
  it joins is now. So an older mosaic opens, draws and exports it as the group it is, and exports, Check and History need to know
  almost nothing about it. An object changed by hand inside it (the frame resized, a part deleted) is taken into the key
  first, unless the change came from the key (`set`).
  *Geometry* (calloutgeom.js, no page or document in it): two ends, each a point, a box with round corners or an oval, turned or
  not; the lines between them, which never cross and never run through an end; the area between; and the opened frame as one path.
  `tests/test_callout.py` checks all of that on thousands of random callouts. The side of the frame the lines come to is kept
  until another is clearly nearer, so it doesn't flicker as something is dragged.
  *Opened frames:* the lines and what's left of the frame are one path with one line, not a frame with a white shape over its
  side. So nothing is hidden, dashes run evenly through the corners, and Round joins is the freeform's own.
  *Closed frames* are joined to the lines by the ordinary fuse, on a group inside the callout (`part: "join"`), whose switch and Round
  joins the Fuse panel shows as the callout's.
  *Stacking:* the callout has to be over what it starts from (its lines cross the picture) and its frame's fill under the
  panels, which may be under the callout. One group has one place, so the fill is an object of its own: inside the callout
  when that is under all its panels, else beside it, just under the lowest of them, locked, with `callout_of`. It moves between the
  two as the order changes, is copied and deleted with the callout, and Ungroup makes it a shape like any other.
  *Following:* the frame goes round its panels' outlines by a margin on each side (turned with them when they're all turned
  alike). Moved or resized by hand it stays (`hand`), unless its panels moved with it.
  *Taking over one drawn by hand* (calloutadopt.js, only when asked): lines that reach a frame, or two objects, in pairs; ticks, a
  bracket or a photo they start from stay as they are and are followed; frames drawn twice, white shapes over a side, blank helper
  lines and the fill between are recognised, and become settings. Where it can't tell, it takes nothing. A fused group
  with the fill between opens the frame only where it leaves part of the frame's line out (`fuse_hide`): since
  2026-12-24 an area fill takes no line away, so without that the frame is drawn whole, and so is the callout made of it.
  *PowerPoint:* closed, it's shapes through the fuse. An opened frame with a double line or even dashes, which PowerPoint has no
  line for, goes in as what it paints (`fuse.fused` on the one path): filled shapes, not a picture.
  *Combine:* where a callout's objects are isn't a change of its own (`figurecombine._settled`), so a panel moved on each
  side is no conflict; the figure put together is followed once.
  *Parts left out* (calloutcut.js; asked for by the author, who had hidden them under white shapes): an outline is eight stretches, a corner
  and a side in turn from the top left, and `hide` lists parts of them, `[which, from, to]`, a number along the stretch or the line that lands
  there (`"1"`, `"2"`), so a part that ends at a line follows that. `open` is the part between the lines. A frame's are by its own
  sides; the source outline's by the sides of the object it's round, so they turn and mirror with that. What's left is drawn as open paths, never covered: the
  fuse, dashes, second lines, exports and PowerPoint need nothing new, and fills are shapes of their own. A piece that meets a line runs on
  a little along it unless both have round ends, so the corner between them is closed. Only the callout's own outlines can be cut: a picture's border and
  a shape's line are drawn whole, so to open a panel the callout draws its outline (`mark`) in place of the panel's. White
  shapes over an outline drawn by hand become parts left out when it's taken over, if they hide nothing else.
  *Order:* `followCallouts` draws a callout after any it starts from or frames (in a group too), so one pass settles all of them.
  *Area fills* name the lines round them. Taken over, the fill is found again among the callout's lines (`regions.carried`): the same area, or it
  becomes an ordinary shape. A fill goes when the last of its lines does, by itself or with a callout.
  *A plot's ticks* (`vectors.plot_lines`): short marks that stand on an axis line, or, where a plot has no axis lines, rows of them. A bracket's ends pull onto
  ticks before anything else beside an axis, as plots have edges all round them.
  *More kinds* go in the same key: `kind` picks how the target end and the lines are made; ends, marks, look, area, following and
  the panel's parts are shared, so switching kind keeps what both have.
  *Zooms* (kinds `zoombox` and `zoomcircle`, calloutzoom.js; the author's choices: the frame starts empty, a clicked panel is framed
  instead, and an enlarged copy is an option) are the same two ends and lines. The source is an area kept in fractions of its picture
  (`from.at`: a box with its corners' share, or an oval), outlined by default. An empty frame has the area's shape while `to.like` is
  set. Between two ovals the lines are the common tangents; between boxes, corners. Ends that overlap still have lines, which a flare's
  don't: the two edges of the hull that go from one end to the other, with the area cut off where the outlines meet. One end inside the
  other, or two boxes crossing like a plus, has no such pair, so no lines. `tests/test_callout.py` measures the
  tangents of thousands of random pairs with formulas of its own, to 0.01 pt.
  *The enlarged copy* (`to.copy`, part `copy`) is the source's own picture again with its crop, turn, mirroring and mask set from the area and the
  frame at every draw. The frame keeps its width and takes the area's proportions, so the copy is never stretched. An older mosaic
  shows it as the cropped picture it is.
  *A mark with a line unlike the frame's* is drawn beside the fused group, since a fused outline has one look.
  *In place of the Zoom inset button* (2026-12-23, the author's choice: one way in, Callout's): `startCallout(how, null, true)` needs only
  the drag on the picture; `enlargeArea` cuts the area to what the picture shows and puts the frame beside it. It's an entry of its own
  in the menu, not a remembered tick, so the plain zooms always start empty. `lines.show: false` leaves the lines out, though a new
  callout always starts with them. Enlarged ones keep a look of their own (`callout_looks.zoombox_copy`…), the first
  orange as insets were, with no fade: that would lie over the rest of the picture. Scale bars follow a second time after the callouts, as one on an enlarged copy depends on it. Insets
  (zoom.js) are only drawn, edited and converted now; `app.addZoomInset` is there for the self-tests.
  *Zoom insets converted* (`calloutFromInset`): the box, lines and inset become the callout's parts with their ids, so what's
  attached to them stays attached. Nothing is converted without being asked, and the inset code is untouched.
  *Leader lines* (kind `leader`; the author's choices: a white curved arrow with a black outline first, then like the last) have one
  line, `line1`, whose first point is what it points at, so `arrow_start` is always the mark there. Its geometry is calloutlead.js: the label
  is a box round its letters (the engine measures them, `Resolved.words`, as a text box is often much larger than its words), and
  the line leaves its outline along the normal, by a gap. A curve is one cubic: a circle's arc, leaned (`lean`) or an ellipse's (`pull`). The
  side it curves to and the side of the label it leaves are the ones that keep it off the label, and change only when another is clearly
  better, so neither flickers. If the bow asked for would cross the label, it's drawn with less. An elbow leaves the label straight and
  turns by the angle set.
  *The label* is the leader's own text box (`to.label`, part `label`), an object of the page's (`to.on`), a place on one (`to.spot`), or
  nothing. Its own one is user data inside a drawn group: Combine takes its place from the side that moved it, as it does an end on nothing.
  As it's typed in, the edge the line is at stays put.
  *Taking arrows over* (calloutleader.js): a line or an arc's own path has to come out within 0.2 pt of where it was, or it's left alone.
  *Kinds:* a leader made a flare or a zoom frames its label, which becomes an object of the page's; a flare made a leader goes to its
  first panel, and an empty frame becomes a label. Arrowheads wait in `kept.ends`.
  *PowerPoint:* a line with an outline, or an arrowhead of a size PowerPoint hasn't got, goes in as what it paints, two filled shapes.
  *Brackets and braces* (kind `bracket`; calloutbrace.js the geometry, calloutbracket.js the key, calloutspan.js the tool): what it spans is
  `from`, the side of an object or of the box round several, or a *stretch*: a box with no thickness, kept in fractions of those, so it stays on the
  same part of a picture that's resized. The bracket is an ordinary bracket shape (`brace1`; `brace2` on what it goes to), turned to face outwards and
  never mirrored, so an older mosaic and PowerPoint draw it as their own; `rightBrace`'s curve and tip are its adjust values. The line from its
  tip is a leader's, and the lines that flare are a flare's, from a stretch as long as the bracket's straight part or from the tip, so there's one
  geometry for each. A line that would go back over the bracket is drawn with less of a curve, bent the other way, or straight.
  *Where it sits* (the author's choice for each one: on what it spans, on the panel, or both) starts on what it spans. With a panel to face, the side is the
  one that faces it, kept until another is clearly better; a side chosen is kept whatever moves.
  *Its label* is kept as how far its letters are from the tip, along and out. Combine takes its place from this figure's, as for the shapes, and
  the callout puts it back that far off.
  *Taking brackets over:* the shape drawn stays what's drawn, with its id. One drawn again more than 0.05 pt off is left alone. A line that starts
  within 1.6 pt of its tip is the bracket's. Words are its label only if they're beside it in the same group, in no box of their own, and nothing
  lies between the two in the stack. Significance brackets (type `bracket`) are another thing (the author's choice) and are never taken.
  *PowerPoint:* a plain one is PowerPoint's own bracket; with an outline or even dashes it goes in as what it paints.
- **Title tabs (2026-12-23, asked for by the author, who built each from a small box, its words and a fuse):** a frame with tabs is a
  group with a `tabs` key: the frame (`part: "base"`), its tabs (shapes with their words and a `tab` key each) and the outline that goes round
  them all (`part: "edge"`), which has the frame's line meanwhile. As for callouts, the keys say where things go and the objects how they
  were last drawn, so exports, Check, History and an older mosaic have an ordinary group. `followTabs` (tabs.js, from
  `canvas.followLinks`, before labels and callouts) places and draws them again after each change. A callout's tabs are in its own group, on its frame
  or its opened outline (`withTabs` in callout.js), and wait in its key (`away`) while it has no frame.
  *The defaults* are what twelve of his own look like: the middle of the top, standing on the edge, a line between tab and frame, corners of
  0.8 pt, 2.7 pt beside the words, which sat 0.04 of their size above the middle, where they looked centred (by their capitals since
  2026-12-24, below).
  *Geometry* (tabgeom.js, no page in it): a side of a box, turned or not, or of an ellipse, as a line to go along; a tab's feet are
  where its sides meet the outline, round corners included. One outline is built directly, once round the frame by way of each tab, not by merging areas: so it's
  a single closed path, its dashes run evenly, and Round joins is an arc that touches the edge and the tab's side. `tests/test_tabs.py` checks thousands of
  random ones with shapely. The line between is a second stretch of the same path.
  *One frame, a list of tabs.* Those on the same side at the same depth are a row (`rows`, by side and depth): each where it's put, evenly spaced, or packed and
  moved as one; `n` is their order. A tab's place is a share of the room its side has, clear of the corners, so it keeps its place as the frame changes size.
  *Following its words:* a tab's box is its words' box and its `pad`. The engine measures words, so a tab typed in is
  resized as a text box is, then placed again.
  *In hand:* `canvas.tabPick` with the frame's group selected, not a mode one goes into. `inspector.shown()` gives the panel the tab, or the frame with its line back on
  it (`frameAlone`), and an edit there goes through `changeFrame`, so the Style tab, styles and the eyedropper need to know nothing of the group.
  Handles are drawn again on each press, and Chromium (the window on Windows) makes no click of a press whose element has gone, so the overlay lets the pointer through
  (`.overlay` in app.css) and handles are found by where they are; the key check double-clicks and drags with real mouse events.
  *What a tab inherits* is noted as last drawn (`seen`), so a colour given to a tab itself, by any means, is told from the frame's changing.
  *A frame made for its tabs* goes round `on` with a `margin`, like a callout's, till it's moved (`hand`). What goes by that frame itself is left out, or
  each would send the other off; frames round callouts and attached lines are drawn again once those have moved (`tabsBehind`).
  *In a fused group* the tabs are closed shapes with the frame's line that fuse with it like the rest, a hair apart where there's a line between.
  *Taking over one drawn by hand* (tabadopt.js, only when asked): a small box on a frame's edge with words in or over it, fused or not. The live one is made
  and measured, and kept only where the box, its words and its look are where they were.
  *PowerPoint:* the shapes and words as they are. A double line or even dashes become a line each (`pptxwriter._apart`), an outline kept off the inside an area.
  *Combine* leaves out what follows from the frame, and has a tab's inherited colours in this figure's (`figurecombine._dressed`).
- **Where words sit in their box (2026-12-24, the author's choices):** title tabs' words were in the middle of their line box, lifted 0.04
  of their size, so words with y, g or p looked off. Two keys on any text (model.py): `anchor_by` (what top, middle and bottom go by:
  `caps`, the first line's capitals' top to the last line's baseline; `ink`, the letters' outlines; absent or `line`, the line box as before)
  and `shift` ([right, down] in points, as the words read). He chose both meanings as a choice, for every shape and text box, with title
  tabs on Capitals and everything else on Line box so no figure moves.
  *Applied by the engine, not baked into insets.* `textlayout.layout_text` lays out by the line box as before, then moves the words by the
  band and the shift (`TextLayout.offset`), so the canvas (the engine's SVG), PDF, SVG and PNG agree, and sizes (`autofit_height/width`)
  don't change: a shift never resizes a tab, and `followTabs` stays idempotent. Capitals use the font's cap height (the H's outline for a
  font that doesn't say: `Face.caps`) at the size of each line's largest letters; Ink uses each glyph's outline, raised letters too.
  Insets keep meaning what they did, so the panels, the editor and an older mosaic need nothing new; an older mosaic draws them by the line
  box unshifted. Baking the offset into insets instead would have needed the engine's measurements fed back into the document on each change.
  *PowerPoint* places by the line box, so `drawn_insets` gives the insets and anchor that put the words where mosaic draws them: the offset
  taken from one inset to the opposite one (the room between, and a fitted box, unchanged), else only the inset that places them, else
  another anchor; never below 0 vertically. Still editable text; GVML copy-out shares it. Tested by laying the words out again PowerPoint's way.
  *The editor* moves the typing box by the offset the engine sends (`text_off`), in the box's own turn.
  *Title tabs:* a new one has the same room above and below. Room beyond what the words need (a width, a height, a row all as wide) goes on
  the side away from their alignment (`spareRoom`), so Left/Top/etc. matter. Its look (next tab, Match, Copy style) carries `anchor`,
  `anchor_by`, `shift` and the paragraphs' align. ⌘ (Ctrl off the Mac) with the arrow keys nudges a tab in hand's words 0.1 pt (Shift 1 pt);
  Ctrl with the arrow keys is the Mac's (Spaces, Mission Control) and plain ones move the tab. A dot on the words, shown when the tab is at
  least 24 px tall on screen so the rest of it still drags the tab, drags them (snapping to no shift, ⌘ or Snap off not), double-click resets.
  *Tabs from before* are brought over as brackets are, when a figure opens or is pasted, not counted as a change (`wordplace.upgradeWords`
  from `brackets.upgradeItems`): `anchor_by: "caps"`, and the extra room below that lifted the words (up to twice the 0.04 lift) moved
  above, in `pad` and insets alike, so the box keeps its size and only the words move. Compare against a checkpoint from before shows such
  tabs restyled, which they are.
- **⌘ (Ctrl) with the arrow keys on shapes and text boxes (2026-12-24, "yes"):** as on a title
  tab in hand, they move the words of the shapes and text boxes selected (`text.shift`) 0.1 pt,
  1 pt with Shift, the way the arrow points on the page (`app.nudgeWords`, through
  `wordplace.asRead` with the object's turn, half a turn more when it's flipped upside down as
  the engine draws its words), one undo step a press as plain arrow nudges are. The rest of a
  mixed selection stays put; with nothing with words selected they move the selection as plain
  arrows do, as before. Typing keeps them for the caret (a field's keys never reach it).
- **Clicking through empty shapes (2026-11-03, the author's choices):** a shape with no fill, or a
  fully clear one, is picked only by its line (and its text: the author's choice), so a click inside it
  reaches what's underneath; a fill you can see catches clicks (the author's choice over faint fills too).
  Shapes are picked by what's drawn: the engine sends each shape's own fill and line paths with its
  drawing (resolve.shape_outline), and the canvas tests them with a 2D canvas's isPointInPath and
  isPointInStroke (canvas.hits), shifted for a move since (a move doesn't redraw); a shape not yet
  drawn as it is goes by its frame. An empty box's text counts by its drawn text's box. A selected
  empty shape drags from inside, and a click there without a drag picks what's under it (⌘: adds
  it) (the author's choice). Text boxes, pictures, lines and the rest keep their hit tests.
- **Pages dragged between windows (2026-11-03, the author's choices):** a page dragged out of one
  window's Pages list into another mosaic window is copied there (the author's choice over moving it): into
  its Pages list where a line shows, or onto its page, after the page showing (a blank page takes
  its place), as for a dropped .mosaic file (the author's choice), arriving as a one-page figure through
  addFigurePages with its pictures, swatches, symbols and styles. The windows share one process, so
  the source's drag (listDrag's `away`: the pointer outside the window, still captured) asks
  api.page_drag_over / page_drop, which find the other window under the real pointer with nothing
  covering it (macdrag.page_target, Sense.where) and call its editor (FA.pageDragOver / pageDrop)
  with the point in it. Mac only for now: Windows would need its own pointer and window lookup.
- **Around the page (2026-11-03, the author's choices):** the grey area works like the page. Scrolling
  goes past the page's edges (it's no longer held centred while it fits: this replaces the 10-31
  rule), stopping while the last 64 px of the page and its objects are in view (canvas.keepInReach),
  so nothing gets lost; Fit (⌘0) and Centre page (⌘⇧0) still centre it. Selecting, moving,
  resizing, drawing, dropping and pasting work there; Enter with a drawing tool places the shape in
  the middle of the view even off the page. Objects can be parked wholly off the page and save with
  the document; exports leave them out (PowerPoint export now too) and cut what sticks out at the
  page's edge (the author's choice, as before), and they're drawn as normal (the author's choice over faded). Fit page
  to content ignores parked objects. A click picks an object by all that shows of it, its line's
  or border's outer half and its outline included, not only its frame and 4 px. The author reported that
  clicks on an object's part outside the page did nothing; it didn't reproduce (clicks select there
  in Chrome and in the app's WebKit window, with real clicks too, now a smoke check), and the author's
  figure's panel labels stick out only 2-3 pt. Fixed on the way: Fit page to content used where
  objects were last drawn, so it went wrong after moving them (a move only shifts the drawing).
- **Zoom inset shapes (2026-11-03, the author's choices):** a zoom inset can be a rectangle, a rounded
  rectangle, an ellipse or a circle (Circle stays round when resized, as well as a free Ellipse: the author's
  choice over Ellipse with Shift). Chosen when adding (▾ beside Zoom inset; a plain click is still a
  rectangle) and later (Zoom shape in the box's and the inset's Zoom inset sections). The box is a
  shape (geom rect + rounding, or ellipse; zoom.circle keeps its frame square); the inset is cropped
  to the box's shape (mask), the same unless zoom.own_shapes (the author's choice: the same, with a way to
  make one different later; an inset on its own keeps the box's proportions). Rounding starts at 20%,
  the same share on both, so it scales up (the author's choice). The lines are the two edges of the convex
  hull of both outlines that bridge them (outlines sampled finely enough to stay within 0.01 pt);
  two rectangles keep the corner rule, so existing figures don't change. Found on the way: the
  canvas clipped a picture cropped to a shape in its file's units (a clip-path on the nested svg),
  so a scaled or cropped one showed the wrong area; it's now clipped by a group in the frame's
  units. The zoom tool takes the picture under the pointer even when another box is on top.
- **Renamed mosaic (2026-11-03, the author's choices):** FigAssemble became mosaic, always lower
  case, wherever people see it and inside too: the Python package and command `mosaic`, MOSAIC_*
  settings, the Mac app's id io.github.matthewwdavis.mosaic, Windows' mosaic.Document and
  mosaic.Deck, the GitHub repo and the source folder. Documents
  save as .mosaic; a .figasm opens, and saves as itself (its "figassemble" format key reads as
  "mosaic"). The settings folder is ~/.mosaic, made the first time from ~/.figassemble (settings,
  recovery copies renamed .mosaic, math fonts; not the caches), which stays as it was. The GitHub
  sign-in moves to "mosaic GitHub sign-in", read once from FigAssemble's entry. The release key's
  Keychain entry and its backup's prefix keep FigAssemble's names, since renaming them means key
  steps only the author runs. The icon is figure panels fitted together as a mosaic of tiles, in the
  Okabe-Ito colours (the author's choice over a tiled "m" and stone-like tesserae).
- **PowerPoint slides in (2026-11-01):** Open goes through a slide picker (a picture of each
  slide, drawn by the PDF export at 320 px; one or several chosen), and a deck imported once is
  kept for the picker and the slides then chosen. Where slides dropped on the window go depends
  on where they land (the author's choice): on the page, their objects at the drop point; in the
  Pages list, new pages in the gap, a line showing where meanwhile. Copied slides and shapes come
  from PowerPoint's own clipboard formats, checked by having PowerPoint for Mac 16.114 copy from
  a test deck: copied slides are a small deck with its parts under clipboard/ ("PowerPoint 14.0
  Slides Package"), copied shapes a DrawingML locked canvas ("Art::GVML ClipFormat") whose shapes
  are rewrapped as PresentationML's and read by the slide importer, plus an OLE object descriptor
  naming the deck they came from. A slide dragged out of PowerPoint carries only a reference
  (com.microsoft.PowerPoint.internal.Slide: session id, slide id, in-memory creation id), so the
  slide is found by its id in the decks PowerPoint's process has open (lsof) and read as last
  saved, asking which deck when several match (slide ids start at 256 in every deck); the author's choice,
  over not taking slide drags. The web view, which doesn't take drags of types it doesn't know, is
  registered for PowerPoint's and its drag methods are wrapped (macdrag.py, powerpoint.py,
  importers/gvml.py). PowerPoint also offers its copied slides as web data ("ppt/slides"), which a
  Chromium web view (Windows) may be handed for a drag; that's taken too, untested.
- **Slide drags followed by hand; blank pages take the slide's size (2026-11-01):** a real slide
  drag out of PowerPoint for Mac 16.114 never reached the web view: a logging copy of the window
  got no drag calls at all, though the drag pasteboard held the slide's reference. PowerPoint lets
  only its own windows take slide thumbnails, so macOS offers other apps nothing. The author chose to
  take them anyway, over a note suggesting copy and paste. So macdrag.SlideWatch follows the drag
  itself, needing no permission: a global monitor sees the mouse go down in another app, and until
  it comes up the drag pasteboard is watched (its change count). Once it holds PowerPoint's slide
  reference, the pointer is followed (CGEventGetLocation, and CGWindowListCopyWindowInfo for the
  frontmost window there, looking through layers 100 and up such as the drag image), the editor
  shows where the slides would go while it's over the window, and letting go there is a drop.
  PowerPoint still animates the slide flying back. Pressing Escape over the window and then
  letting go still counts as a drop (nothing shows that the drag ended). A drag AppKit does hand
  the web view is left to the wrapped methods, so it isn't dropped twice. Slides added to a page
  with no objects (guides don't count) make it the first slide, at the slide's size with its
  objects where they were, keeping the page's name and guides; more slides become pages after it
  (the author's choices, over all of them on one page, and over only pages at the default size).
  Copied shapes don't change the page. While dragged slides are read (5.5 s the first time for
  a large deck of figures), the drop area stays on the page saying so.
- **Mac menu bar (2026-11-01):** macOS names an app from its main bundle, and conda's Python has
  none, so the menu bar said "python". mosaic.app now links the environment's Python into
  itself and runs it from there, which makes the app the main bundle (its name, icon and
  version), as for any Mac app; started from a terminal, it sets LaunchServices' display name
  (the call Java's -Xdock:name makes). Changing the bundle's CFBundleName at run time doesn't
  rename it. pywebview's menus have no shortcuts, so the menu bar is made with AppKit
  (macmenu.py) from the editor's description of it: mosaic, File, Edit, View, Window, Help
  (the author's choice of menus; not Insert or Arrange, and Mac only, since on Windows the ribbon
  does this job, as in Office). Menu items run the editor's commands as their keys do, and wait
  while a dialog is open. Cut, Copy, Paste, Undo, Redo, Select All and Delete ask the editor
  first: in a text field they're the web view's own. macOS's Dictation and Emoji & Symbols items
  in Edit have hidden copies for their other shortcuts, so they look doubled when the menu is
  read, though each shows once.
- **Arrow keys follow the zoom (2026-11-01):** a press moves the smallest round amount (1, 2 or 5
  times a power of ten) in the units the panels show that is at least 1 pt at 100% zoom, so it's
  about the same distance on screen (1⅓ to 3⅓ px) at any zoom and positions stay on round numbers:
  in centimetres 0.05 cm at 100%, 0.01 cm at 400%, 0.2 cm at 25% (the author's choices, over round
  steps in points and over an exact screen distance with uneven numbers). Shift is 10 steps,
  Option a tenth, Option+Shift resizes by one. Per the author's rule for automatic behaviour, the status
  bar shows the step and a click there switches to the old fixed 1 pt (the nudge_zoom setting;
  also View ▸ Arrow Keys Follow the Zoom and the command search).
- **Undoing an update from a linked file (2026-11-01):** the editor looks at linked files every
  2 s, and an update is an undo step. Undoing it used to last only until the next look, which
  found the file newer than the picture and updated it again as a new step, so ⌘Z could never get
  past it. Now the version undone is remembered (by its copies' content hashes) and not taken
  again; the next save of the file, or Redo, brings an update. It's remembered only while the
  document is open, so a document opened later catches up with its files. Looks also wait while
  a drag is in progress. Found by the linked-files tests (tests/test_links.py, linkedFileChecks).
- **Updates (2026-11-01):** installed copies update themselves from GitHub releases, for rolling
  out to early adopters while changes come often. The author's choices: the repository stays private
  for now, with a one-time GitHub sign-in in mosaic, made so that going public needs no
  change; new versions install automatically by default, with Ask me first and Off in Settings
  (the author's rule for automatic behaviour: the setting always shows its state, and Check for updates
  works whichever is chosen); releases come from a command on the author's Mac, with a backup of the key
  for a new computer; going back a version, test versions first, and a warning on opening a
  document saved by a newer version. How:
  - *Not Sparkle or WinSparkle:* they replace a self-contained app, and mosaic lives in a
    conda environment made by its installers. An update runs the new version's own installer
    (already tested in CI on fresh machines) in an update mode, after mosaic closes: Windows
    can't replace files a running Python has open. conda runs only when `environment.yml`
    changed (its SHA-256 is kept in the environment), so most updates take seconds.
  - *Signed with a key on the author's Mac, not just downloaded from GitHub:* collaborators on a
    personal repository can push and make releases, so GitHub's word isn't enough for code that
    installs on everyone's computer. Ed25519 (`cryptography`), the public keys in
    `data/updates.json`; a key in GitHub's secrets would be readable by the same collaborators.
  - *Signing in:* a GitHub App with Contents: read-only, signed in to with a code (the device
    flow, which needs no client secret, so nothing secret ships in the app). Its tokens can read
    only repositories the app is installed on and the person can see, and expire after 8 hours
    (renewed with a refresh token). An OAuth app would need the `repo` scope: every private
    repository the person has, writable. A token built into the app would leak with it and
    couldn't be replaced once it expired. Without a sign-in mosaic looks anyway, so a
    public repository needs none. A sign-in is never sent on to the host GitHub redirects
    downloads to (redirects are followed by hand).
  - *Install at quit:* a downloaded update installs when the last mosaic window closes, or
    straight away with Restart now (unsaved work saved first, or kept as a recovery copy). It
    stops trying by itself after two failures. A mosaic opened while one installs waits.
  - *Test versions* are GitHub pre-releases; `release.py promote` makes one a full release,
    without rebuilding it (the signature covers the files, not the channel). *Going back*
    installs the newest release before the running version and skips the one gone back from
    until a newer one comes.
  - *Newer documents:* every save records the version that saved it (`meta.saved_by`); an older
    version says so on opening, and a document in a newer format version explains itself
    instead of "unsupported document version".
- **Licenses, for a public release (2026-11-01):** MIT for the code and CC BY 4.0 for the
  documentation and pictures (the author's choice; Creative Commons advises against its licenses
  for software). Checked for others' material first: no code from other projects; the icons
  were drawn for mosaic, but compared with Feather, Lucide and Tabler (6,705 icons) four
  simple ones are identical to Feather's and six follow Feather's or Lucide's designs, which the author
  chose to keep with credit (both are MIT/ISC); the twelve RStudio-favourite themes keep their
  names, with their authors credited; PowerPoint's shape formulas carry Ecma's notice, whose
  terms allow implementing the standard in products. All in THIRD_PARTY_NOTICES.md. Mentions of
  the author's unpublished manuscript decks and scripts were reworded out of the current files (they
  remain in the git history). Open: whether the author's employer should be the copyright
  holder.
- **Document extension .mff (2026-11-16, the author's choice):** "mosaic figure file". New
  documents and Save As take .mff; .mosaic (until then) and .figasm documents open everywhere a
  document opens (double-click, File ▸ Open, Open Recent, a drop, the command line, recovery) and
  Save keeps them under their own names, as Word keeps a .doc a .doc. `docfile.EXTENSION` and
  `docfile.LEGACY_EXTENSIONS` are the one list (the editor gets it through `app_info`); the Mac
  app declares a type for each, all one kind with one document icon. Recovery copies and kept
  versions are written as .mff and read as any of them; a recovery copy left as .mosaic goes on
  being written under that name once recovered. A journal copy named without an extension
  (`--copy`) is .mff. The settings folder stays ~/.mosaic, the conda environment as it was.
- **Scale bars measured again, turned, and their label's font and gap (2026-11-17, the author's
  choices):** a picture keeps the line last measured on it and the length typed
  (`picture.measured`, the line in the source's own points so it survives moves, resizes and
  crops). Measure again… (Picture tab), Measure scale again… (the bar's tab) and the Figure
  tab's Measure with a bar selected all measure its picture; the old line shows dashed with
  "Last time: 100 µm", and the length box starts from it. The Picture tab's Measured line's
  length corrects the scale from the same line; Remove scale starts over (no scale, no line;
  bars stay as they are). Labels take a font (any installed), italic and a linked text style
  (font, size, bold, italic; the colour stays the bar's, one colour for both). The gap is
  measured to the letters' outlines (`Face.ink`, fontTools' BoundsPen; 0 touches, so "µm"
  touches with the µ's tail), set in the tab or by a yellow diamond on the page, and keeps the
  bar where it is (`scalebar.keepBar`). A bar without a gap draws exactly as before; the engine
  reports where its letters are (about 2 pt above, 3.6 pt below at 6 pt), shown in the field.
  Bars turn any angle (rotate handle, Rotation strip, Rotate 90°; not flips, which would mirror
  the text), the label turning with them, and keep the corner of their outline as turned at its
  offset from the picture's corner. A turned or flipped *picture* came later (2026-12-09, below).
- **Scale bars on a turned or flipped picture (2026-12-09):** a bar's anchor is kept in its
  picture's own space: the picture's frame as if it weren't turned or flipped (`scalebar.ownPoint`
  and `pagePoint`, through the picture's frameMatrix with its flips). The corner and offset are
  its outline's there, `turn` is the bar's way along there, and `mirror` says the picture was
  flipped one way when it was measured (which side "above" is there). `seen` adds the picture's
  turn and flips to its frame and crop, so turning or flipping the picture is a change to follow
  like a resize: `barPlace` puts the bar back at its place on the picture, turned with it. Each
  export draws the frame and rot the editor keeps, so PDF, SVG, PNG, PowerPoint and copying out
  all follow (tests/test_scalebars.py checks each). The text stays the right way up: when the
  picture's turn or flip has changed the bar's way on the page, it takes whichever of the two
  ways along that line reads upright (never upside down; upright reads upwards, as drawn bars
  do), and the label changes side to stay where it was on the picture: a flip across the label's
  side swaps above and below (or left and right along the bar), and a half turn swaps both, which
  draws the same bar with the letters upright. Once placed, the anchor's `turn` and `mirror` are
  taken again from the bar as drawn, so the next turn starts from the side the label is on now
  (Rotate right twice: 90° and then 180°, each followed once). A bar turned by hand on a picture that hasn't
  changed keeps whatever angle it's given, upside down too. A bar turned together with its
  picture (a selection turned as a whole) is already where its anchor puts it, so it moves once.
  A bar from before (an anchor without `turn`, a `seen` without the turn and flips) is measured
  again where it is the first time it's followed, so nothing jumps, and follows from then on. Add
  scale bar on a turned picture lays the bar along the picture's own bottom edge (turn 0), and a
  label side chosen on a turned picture keeps the page corner the anchor's corner is at now.
  Checked in Node (tests/scalebar_checks.mjs: 90°, 180°, 270°, 30°, 200°, flips, both, turned and
  flipped; turned step by step; following twice changes nothing; turned back, the bar is back) and in the editor's
  self-test (scalebars: turned with Rotate 90°, flipped, a typed Rotation; the SVG and PNG
  exports read back).
- **Scale bars drawn, and imperial units (2026-11-19, the author's choices):** Scale bar (Figure
  tab, the Picture tab's Draw scale bar) is a tool (`canvas.tool === "scalebar"`, the button
  pressed) that draws on the selected picture: crosshair over it, a hand over other pictures (a
  click selects one, so choosing a picture in the Objects list works too; a drag on any picture
  draws there at once). The bar starts where the drag does, level or upright by whichever way the
  drag goes more (upright reads upwards, rot 270); Shift follows the drag's angle, text never
  upside down (`scalebar.drawnDirection`). Its length snaps to the nearest of 1, 2, 2.5 or 5 times
  a power of ten (2.5 for 25 µm and a quarter inch), ⌘ keeping the length dragged to three
  figures (`barPreview`, which the drag's preview and the bar both use). A click puts a
  niceLength bar centred there; Enter, the old corner bar. A picture without a scale is measured
  by the drag (its length typed, as Measure; `setMeasured` now returns it) and the bar made at
  that length. A new bar keeps the corner of the picture nearest its middle (`drawnBar`).
  Imperial units in, ft, yd, mi (scalebar.UNITS, lists grouped Metric/Imperial, typed lengths
  `parseLength` with ″/′ and words, file calibrations "inch" etc.). A bar's Length unit converts
  exactly (`convertLength`: full precision, tidied to ≤ 9 significant digits when it's really a
  short number, so 13,851 three-unit round trips all came back exact; trimming to 15 digits
  failed 1,882). The engine's label is still `{length:g} {unit}`: 1.9685 in.
- **Figure-tab objects get lines' and shapes' features (2026-11-17/18, the author's choices):**
  brackets now have a `stroke` like a line's (round ends and mitred corners to start), so the
  Line section, the multi-object Style tab, copy/paste style and Select Same work on them as on
  lines; brackets from before (color, line_width, swatch) are upgraded when a figure opens
  (store.setDoc) or is pasted (copyItems), and the engine still draws the old keys. The label
  takes the line's colour and transparency. Picture borders take a line's keys too (flat ends,
  sharp corners to start), edited through the same Line section, with an outline round the
  border only. *(2026-12-24, reported as "the tick doesn't work":)* the editor drew a picture's
  border itself as a plain SVG rect (colour and width only), so the outline, dashes and
  transparency were kept and exported but never shown. It now draws the engine's drawing
  (`resolve.picture_border`, the code `_picture` uses; `Api.picture_border` gives it in the
  frame's own points, asked again only when the border, outline, frame size or crop shape
  change), and the picture's transparency fades only the picture, as the exports always did.
  A frame with title tabs was never affected: its line and outline are on its `edge` shape.
  *Fades with the picture (2026-12-24, "it would be a nice option"):* `border.fade` true makes
  the picture's opacity fade its border and outline too, off by default so nothing made before
  changes. Faded as one layer (`resolve._picture`: picture at full strength, then border and
  outline, in one `DrawGroup` with the picture's opacity; the canvas fades the item's `<g>`
  instead of the picture's), not each by the same amount: half the border lies over the
  picture, and fading them apart would show the picture through it, darker there than over the
  page. PDF draws it as a transparency group, SVG as a faded `<g>`, PNG from the PDF; PowerPoint
  and copy-out already take a bordered picture as an exact picture of itself, so it's faded
  there too. The key lives on `border`, so it goes with the border and Copy style, Compare and
  Combine carry it as part of it; the panel's Line fields edit a stand-in stroke and put it
  back. On a frame whose line is on its title tabs' `edge` part the line goes round the tabs
  too, a separate shape, so the tick isn't offered there (a hint says why while the picture is
  faded); a key already set does nothing while the tabs share the line.
  Scale bars get transparency (the whole bar, label and outline as one group).
  Scale bars and brackets get the Outline section with two switches, round the bar or lines and
  round the text: the text's is a halo, each glyph's outline (fontTools, cached per glyph)
  filled and drawn round at twice the thickness under everything, always outside. Bracket
  labels got the scale bar label's fields (font, italic, text style, gap to the letters with a
  diamond handle; the room across is a line of text and the gap) and quick-set p-values beside
  the stars (p < 0.1 to p < 0.0001; "p < 0.5" in the request read as 0.05). Several brackets or
  several scale bars get their own tab with Mixed (mixedFigure); mixed with lines and shapes,
  their lines and outlines join the Style tab (hasPart). Copy style between two of a kind takes
  the whole look; onto lines and shapes, colour, width and outline (a scale bar's thickness as
  a width); from a text box onto a label, its font, size, bold and italic. Object styles stay
  for lines and shapes.
- **Bracket labels typed in, p-values as the journal writes them (2026-11-18, the author's choices):**
  a bracket's label can be rich, `text` like a text box's, so the text box's in-place editor and
  the Home tab's text tools work on it (the editor goes over the label's box as the engine laid it
  out, `text_box`; the bar stays in view; runs get the whole label's look while typed in and are
  trimmed back to what differs at the end, so the panel's whole-label font, size, bold and italic
  still reach every letter: brackets.setLabelKey). `label` is kept as its letters (syncLabels, on
  every change) for the list, descriptions and Select Same. Quick-set p-values (p < 0.1 to
  p < 0.0001) have only the p in italics and keep `pset` {v, sig: the letters and their italics}
  while as set: choosing a page's journal, the figure's p/P switch (meta.p_letter) and
  `mosaic export --journal` (relabel.follow_p_values, the Python twin) re-letter them; a hand
  change ends the link. Journals' P styles come from the shared library's house_style.p (prose's
  manuscript style; all 12 read from published articles, "print"): P for Genetics, G3, Genome
  Research, New Phytologist, Plant Cell, The Plant Journal and PNAS, p for Cell, Molecular Plant
  and PLOS Genetics, unsaid (so p) for Nature and MBE. The Label text box edits any label keeping
  letters' formatting (a common prefix and suffix kept, new letters like the one before).
- **The ribbon follows the selection (2026-11-22, the author's rule, the same in prose):** selecting
  something shows its tab; clicking the empty page goes back to Home; a tab picked by hand stays
  until something else is selected. Picture, equation, scale bar, bracket, symbol and a zoom
  inset's box and lines: Figure; group: Arrange; clipping mask: Combine; several objects:
  Arrange; text boxes, panel labels, typing, shapes, area fills, lines: Home (no tab of their own;
  Home has the Text section, styles and the painter). The mapping is `ribbonfollow.js`
  (`objectTab`, `selectionTab`); `panels.followSelection` moves the tab only when what's selected
  (or typed in) changes, so a click elsewhere in the text being typed keeps a hand-picked tab.
  A command run from a ribbon tab's button keeps the tab while it runs (`panels.keepTab`), since
  Unite on Combine would otherwise leave for Home with the shape it makes. A click on the empty
  page with nothing selected goes Home too (`canvas.onEmptyClick`). No tab to go back to any more:
  the old "tab before comes back" is gone. Settings: `object_tabs` (new), `text_home_tab`,
  `several_arrange_tab`, each on by default.
- **Copy out to other apps (2026-12-01, the author's choices):** a copy used to be `"mosaic:" + JSON` as plain text,
  which every other app pasted as that string. Now `clipboard_copy` (app/copyout.py) writes one
  clipboard item from Python (Mac and Windows together; Linux keeps the text, written by the page):
  mosaic's own type (`io.github.me.mosaic.objects` / "mosaic objects"), which `plan()` reads
  before anything else, so mosaic-to-mosaic is unchanged and the old text still pastes;
  PowerPoint's copied shapes (export/gvmlwriter.py: the pptx writer's shapes rewrapped into a
  locked canvas, the reverse of importers/gvml.py); one picture cropped to the objects (PDF on a
  Mac, SVG, PNG at 600 dpi with its dpi recorded, see-through, alpha-bled); and plain text only
  for text boxes alone. Copied pages give a picture of the first page, no shapes. A whole figure
  page takes about 5 s to draw, so everything but the own copy and the text is promised
  (NSPasteboardItem data provider; on Windows delayed rendering through a message-only window of
  mosaic's own in its own thread, `_WinOwner`, also drawing what's still promised at quit) and
  drawn ahead in the background 0.3 s after the copy (export/selection.py keeps each kind once
  drawn). mosaic's own windows asking for a kind of their own copy draw it directly, never
  through the clipboard (AppKit warns about a promise fulfilled on a background thread).
  Checked in PowerPoint for Mac 16.115 by script (paste object, then copy object of the slide to
  read what it made): shapes, text and groups arrive editable; pictures keep their SVG;
  PowerPoint centres the set on the slide; a ready-made shape with only some of its adjustments
  pasted nothing (a star with `adj` but not `hf`/`vf`), so the pptx writer now writes all of a
  shape's adjustments whenever one is set. The author's choices: 600 dpi,
  see-through PNG; a lone picture is just the picture; groups stay editable. Since every copy
  now carries a picture, Edit ▸ Paste as Picture of a mosaic copy pastes that picture (it used to
  paste the objects again).
  Which copy of a plot each kind draws (2026-12-22): the one its file export draws, whatever the
  page shows (`plot_preview_svg`): PDF and PNG its PDF, SVG and the shapes' picture its SVG (that
  picture's PNG stand-in, for apps that don't read the SVG, is drawn from the PDF, as in the
  PowerPoint export). The copy's PDF now embeds the fonts placed PDFs lack, as the export does:
  without them its PDF and PNG ended an italic label 0.12 pt off the page and the exported file.
  It had been left out for taking 11 s; since `collect_codes` reads only text operators a figure
  page's copy takes as long with it as without (0.7 s). Copy's callout and menu line say when other
  apps get the other copy than the page shows (`panels.copiedCopyNote`). A copy stays as it was when
  made: it holds the document as sent, files by SHA-256, so a plot saved again meanwhile changes
  neither what was drawn ahead nor what's drawn later. Pasting objects back gives a picture whose
  file has changed since an asset of its own (`pasteObjects`, as pasted pages do), where the old
  asset used to replace the current one under the picture already on the page.
- **A file back at another size resets its picture (2026-12-06, the author's request):** a picture
  used to keep its crop fractions and per-axis scale when its file came back at a new size, so a
  re-rendered plot stayed stretched or scaled and Check kept flagging it. Now (ui/js/reloadreset.js
  `takeNewFile`, refresh.py `take_new_file` for `mosaic build`), on every way a file is swapped
  (a linked file saved again, Refresh All Pictures, Replace…/Shift-drop), a size change of more
  than 0.001 pt on the page shown puts the picture at 100% of the new file, crop and crop shape
  cleared, top-left corner and every other property kept; the same size keeps everything, as
  before (Replace… at the same size keeps its old behaviour: same scale, uncropped). Zoom insets
  keep the old rule (they follow their box). What it had goes in the item as `before_reload
  {size, frame, crop, mask, shown}` (none if it was at 100% and uncropped already), saved with the
  document; Restore previous adjustments (under the size fields) maps it onto the new file as the
  old refresh did: the same crop fractions, the same scale across and down (frame = new cropped
  size × old scale), the crop shape back, from the same top-left. The record counts only while
  the picture's frame size is `shown`, uncropped, with no crop shape; `store.update`/`endLive`
  drop it once that's no longer so (a hand resize or crop; moves and turns don't count), and a
  new version of the file replaces it. Reset and restore are one undo step each.
- **Character formatting is one model, the runs (2026-12-07, the author's report: bold undid
  itself while typing, then came back on clicking away; colour too):** a text is paragraphs of
  runs, and that is all the editor, the ribbon, the panel, the undo history and every export
  know. The editor (a contenteditable `div`, `richtext.js`) only shows runs: `fillEditor` writes a
  span per run (inline CSS plus `data-run`), and `readEditor` reads the runs back, each from its
  nearest `data-run` corrected by what the browser actually draws there (computed weight, style,
  underline, raised/lowered, size, first font, colour), so what's shown is always what's saved.
  Formatting never goes through `execCommand`: the cause of the report was that the browser's
  bold/italic/underline took the span's CSS off but left `data-run` saying bold, and the old
  reader trusted `data-run` (shown plain, committed bold; WebKit also switched a part-bold
  selection off where the model switched it on). Now ⌘B/⌘I/⌘U, ⌘⇧=/⌘=, the Home tab and the
  properties panel all change the runs (`textformat.formatText`) and refill the editor, two
  undo steps ("Edit text" for typing so far, then the change itself); with no words selected the
  change goes in a marker span the next typing fills. Switches follow word processors: on for all
  unless all have it already; buttons show on, off or mixed (`aria-pressed="mixed"`). A run's
  own `false` (a not-bold letter in a bold box or label) is kept and drawn. Copy, cut and paste
  in the editor carry runs (`application/x-mosaic-text`, plain text and HTML for other apps);
  anything from elsewhere is pasted as plain text in the look where it goes. Elements marked
  `data-decor` in the editor (spelling underlines, say) are not read as text. The web view's own
  undo takes back typing only back to the last refill: past that its one page-wide list would
  reach other fields (it focused and changed the page's name field). Checked by the self-test
  parts `textmodel` and `textformat` and the Mac smoke test's real key presses (`SMOKE text
  formatting`).
- **Object styles set chosen aspects (2026-12-07, the author's decision):** a style used to give an
  object its whole look, so a style meant for line weight also recoloured. Now each style has tick
  boxes for its aspects (objectstyles.js `ASPECT_GROUPS`, drawn from what styles store): Line
  (colour, which carries "no line" and the swatch link; transparency; width; dashes with dash
  spacing and even dashes; ends; corners), Fill (colour or gradient, carrying "no fill";
  transparency), Outline (colour and transparency, carrying "no outline"; width; sides and gaps),
  Arrowheads (both ends, whole). A part's first aspect takes every field the others don't name,
  so all ticked is exactly the old whole look. Object styles don't hold text, rounding or fill
  reach, so there are no aspects for them (text styles hold text). Ticked when the style is made
  (panels.objectStyleDialog: everything the object has) and in Edit style…; applying, "differs",
  Clear changes, Update the style to match and the follow-the-style restyle all go by the ticked
  aspects only (field by field inside them, as before). A part the object lacks comes whole only
  with its presence aspect ticked (a style's line on a shape with none brings its width too; width
  alone gives no line). Update the style to match changes only the ticked aspects' values; a part
  the style didn't have comes in ticked. Ticking an aspect later applies it to the objects using
  the style (one undo step, `setObjectStyleAspects`); unticking leaves them as they are. Copy and
  Paste style still copy an object's whole look with its link. The list shows a label per group
  set ("Line", or "Line: width, dashes" for part), with a callout naming what's left to objects.
  - *File format:* a style gains `aspects: [keys]`, the ticked ones, written only when some are
    unticked; absent means all, so every older style (and file) is unchanged and no new
    FORMAT_VERSION. The style keeps every value it was made with, ticked or not, so an aspect
    ticked later has a value. An older mosaic opening a newer file ignores `aspects` and applies
    the whole look, as it always did, and keeps the field when it saves.
  - *Fixed with it:* the old match check took a missing `even_dashes` as false; absent is even
    dashes (true), as model.py and the Style tab say. The list's style pictures were empty (the
    shapes were passed to `s()`, which takes no children).
- **A group's parts move together (2026-12-14, the author's report: some parts of a group took
  bigger steps with the arrow keys than others, and stayed apart):** two causes, both moving a
  part twice. `withRegionLines` (canvas.js) added an area fill's lines to a move even when they
  were already inside a group being moved, so they (and the fill) went twice as far with each
  press, typed X, Transform Again, and Option-drag or Transform Again copies copied them twice;
  it now leaves out everything inside the groups moving (`idsWithin`). And a zoom inset's box and
  a lifted text's box follow their picture after every change (`followZooms`, `followLifted`),
  so one moved, resized or turned together with its picture (in one group, or selected with it)
  went along with it and then followed it as well; Duplicate put such a copy twice the offset
  away. Each now keeps its own frame as last seen (`zoom.own`, `lifted.own`, with its turn) and
  follows only when it hasn't changed itself in the same step. A figure saved before has no
  `own` (and a very old one no `seen`): they're noted as the boxes are, moving nothing, not an
  edit or an undo step (canvas `noteFollowers`), when a figure is opened (`store.afterLoad`), put
  back (the file's version, a checkpoint, a kept version), combined, its pages added, and when
  objects are copied, before the copies are moved. Panel labels and scale bars
  were already placed from their picture, not moved by it, so were never moved twice. Checked by
  the self-test's `groupnudge` part (every kind of object in one group, each way of moving it).
- **Repository:** GitHub repo `matthewwdavis/mosaic` (public since 2026-11-20);
  tests run on Windows and Linux via GitHub Actions (macOS is tested locally).
  Called FigAssemble, a working name, until 2026-11-03, when the author named it mosaic.
- **Acceptance test for the first version:** rebuild a slide of one of the author's manuscript
  figure decks and match or beat the figure the author's own script makes from the same R files (from
  their PDFs, and from their SVGs), using PowerPoint's own export of the slide as the layout
  reference.

## Architecture

```
mosaic/
  model.py        document JSON: defaults, validation, ids
  docfile.py      .mff container (zip: document.json + embedded assets); the extensions
  assets.py       linked/embedded files, sibling variants, intrinsic sizes, change detection
  geometry.py     matrices, paths, corner rounding, arrowheads, dashes
  presets.py      PowerPoint's 187 preset shapes from their formulas; handles; the Shapes menu
  dashes.py       even dash spacing: dashes fitted to corners, ends and closed curves
  connect.py      connection points for attaching line ends (corners, side middles, dashes)
  data/           presets.json (from the standard's presetShapeDefinitions.xml)
  fonts.py        font discovery and fallback; metrics
  textlayout.py   paragraphs/runs -> positioned glyph runs (PowerPoint-compatible)
  resolve.py      items -> drawing primitives in page space (shared by every writer and the UI)
  export/         pdfwriter (+ font embedding), svgwriter, raster, conversions, preflight
  importers/      PowerPoint (.pptx) slides -> pages; relinking media to originals
  app/            local HTTP server + JSON-RPC, pywebview window, native drag and drop
  ui/             HTML/CSS/JS editor (no build step, no framework); canvas.js draws the page,
                  grid and guides and does the snapping, rulers.js the rulers
  updates.py      updates: GitHub releases, signatures, the GitHub sign-in, installing at quit
  cli.py          `mosaic` (GUI), `mosaic export|import-pptx|update`
```

- **Python is the single source of geometry and text layout.** The UI sends items to the
  engine and draws the SVG fragments it returns, so what is on screen and what is exported
  come from the same code. During drags the UI previews with transforms and refreshes from
  the engine afterwards.
- **The UI holds the document state** (JSON) and undo history; the engine is stateless
  apart from an asset cache. Save, export and preflight send the whole document.
- **Coordinates:** points (1/72 in), page space, origin top-left, y down. Rotation is
  clockwise about the frame centre; flips apply before rotation (same as PowerPoint).
- **Document file:** `.mff` (older ones `.mosaic`, `.figasm`), a zip holding `document.json` (stored uncompressed, readable
  with `unzip -p`) and `assets/<sha256>.<ext>` copies of every placed file and its variants.
- **Shapes follow DrawingML** (PowerPoint's model): preset names, adjust values, line
  ends, dash presets and text-box insets, so imported slides render the same and the
  behaviour is familiar.
- **Preset shapes come from PowerPoint's own definitions.** The Office Open XML standard
  (ECMA-376 Part 1) publishes the formulas of all 187 presets; `tools/build_presets.py`
  turns them into `data/presets.json`, and `presets.py` evaluates them in points for each
  frame: paths, the text area, darker/lighter faces (cubes, cylinders) and handle positions.
  Every preset in a .pptx imports as itself (the author's decks use braces, block arrows,
  equals signs...). Items store adjust values as fractions or, for angles, degrees.
- **Adjust handles** are solved numerically: the engine searches each handle's range for
  the adjust value that puts it nearest the pointer (and polishes two-value handles with
  Newton steps), so every preset's handles work without per-shape code.
