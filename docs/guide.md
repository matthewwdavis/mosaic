# mosaic user guide

Everything mosaic does, by topic. New to it? Start with the [tutorial](tutorial.md).
Shortcuts are written for a Mac; on Windows use **Ctrl** for **⌘**, **Shift** for **⇧** and **Alt** for **⌥**.

- [The window](#the-window)
- [Pages and page sizes](#pages-and-page-sizes)
- [Pictures](#pictures)
- [Text and panel labels](#text-and-panel-labels)
- [Equations](#equations)
- [Lines and arrows](#lines-and-arrows)
- [Shapes](#shapes)
- [The pen and editing points](#the-pen-and-editing-points)
- [Area fills](#area-fills)
- [Callouts](#callouts)
- [Dashes](#dashes)
- [Connecting lines to objects](#connecting-lines-to-objects)
- [Moving, sizing and arranging](#moving-sizing-and-arranging)
- [The Objects list](#the-objects-list)
- [Symbols](#symbols)
- [Right-click menus](#right-click-menus)
- [Align and distribute](#align-and-distribute)
- [Rulers, guides, grid and snapping](#rulers-guides-grid-and-snapping)
- [Checking and exporting](#checking-and-exporting)
- [Saving, linked files and recovery](#saving-linked-files-and-recovery)
- [History](#history)
- [PowerPoint slides](#powerpoint-slides)
- [AI agents](#ai-agents)
- [Settings](#settings)
- [Updates](#updates)
- [Keyboard shortcuts](#keyboard-shortcuts)
- [Accessibility](#accessibility)
- [Command line](#command-line)
- [Troubleshooting](#troubleshooting)
- [Removing mosaic](#removing-mosaic)

## The window

![The mosaic window, numbered](images/window-tour.png)

1. **Tabs** across the top:
   - **Home**: New, Open, Save, Refresh (every picture from its file); Undo, Redo; **Text** (font, size, colour, alignment and more: see
     [Text and panel labels](#text-and-panel-labels)); Cut, Copy, Paste, Painter; Duplicate,
     Again, Delete; Add page, Size, Fit page; Swatches, Text styles, Object styles, Fonts.
   - **Arrange**: Align, Distribute, Spacing, Align to, Rotate, Match size (with the **Scale
     text and lines** switch for resizing groups), Group and Grid, Order (see
     [Align and distribute](#align-and-distribute)).
   - **Figure**: [cropping pictures](#cropping-a-picture) (Crop ▾), scale bars (Scale bar,
     Measure), [callouts](#callouts) (Callout ▾, with [an area shown enlarged](#zoom-callouts)), significance brackets (Bracket, Stack), [symbols](#symbols) (Make
     symbol, Symbols…), [equations](#equations) and the [figure report](#checking-and-exporting).
   - **Combine**: Pathfinder (Unite, Minus front, Intersect, Exclude) and clipping masks (Make mask,
     Release).
   - **View**: Zoom (from 5% to 4000%: type one, or choose from ▾), Fit, Fit on resize, True
     size and Centre page; show or hide the Rulers, Grid and Guides; the
     [page's edge](#the-pages-edge-and-whats-off-it) over objects, dimming off the page, and
     Preview; a colour vision preview, and the page with each one side by side (Check colours);
     [Spelling](#spelling) (Check spelling, As you type); [SVG copies](#pictures) and
     [Dangerous mode](#dangerous-mode-editing-a-plots-own-text) (Plots); and
     [Glass](#settings) (Window). The grid's spacing is in Settings (View ▸ Grid Settings… on a
     Mac opens it there).
   - **AI Agents**: a chat with an agent program on your computer, which can work on the figure's
     files for you, with its model and what it may do (see [AI agents](#ai-agents)). It's
     optional: turned off in Settings, the tab isn't there.
2. Each tab's commands, in labelled groups.

**The tab follows what you select.** Selecting something shows the tab with its commands, and
clicking the empty page goes back to **Home**:

| Selected | Tab |
|---|---|
| Nothing (you click the empty page) | Home |
| A text box or panel label, or typing in any text | Home |
| A shape, an area fill, a line or an arrow | Home |
| A picture (a plot or a photo) or an equation | Figure |
| A scale bar, a significance bracket or a symbol | Figure |
| A zoom inset's box or one of its lines (in [older figures](#zoom-insets-in-older-figures)) | Figure |
| A group | Arrange |
| A clipping mask | Combine |
| Two or more objects | Arrange |

A tab you click yourself stays until you select something else (or start typing in other text),
and a command you run from a tab keeps that tab, whatever it selects: **Unite** on Combine leaves
Combine showing for the shape it makes. Settings turns each part off: **Show the selected
object's tab**, **Show the Home tab while text is selected or typed in** and **Show the Arrange
tab while several objects are selected**.

3. **Always in view:** **Snap** (on when highlighted), **Check**, **Export**, **Settings**, **Help**.
4. **Pages** of the document, and **Objects** on the current page, front to back. Each object has
   buttons to hide or lock it; click one to select it, or drag it to put it in front of or behind
   others (see [The Objects list](#the-objects-list)).
5. **Drawing tools**, beside the page.
6. **The page**, with rulers along the top and left.
7. **Properties** of the selection: its **X, Y, Width, Height and Rotation** (a line's **Angle**)
   at the top, in view whatever tab is open, then tabs: **Arrange** (alignment, connections), **Style** (shape,
   fill, line, arrowheads, outline), **Text**, **Picture**. With nothing
   selected, it shows the page, its guides and the document. The **AI agents** tab beside
   **Properties** holds the chat with an [AI agent](#ai-agents). Click a section heading to fold it;
   folded sections stay folded, and each kind of object opens on the tab you used last.
8. **Status bar:** messages, zoom, how far the arrow keys move a selection (click it to switch
   between following the zoom and a fixed 1 pt), the pointer's position, and whether the
   document is saved.

**Typing a zoom:** click the zoom percentage (in the status bar or on the View tab), type a
number and press Enter: **250** or **250%** zooms to 250%, about the middle of the window. Tab or
clicking elsewhere sets it too; Escape puts the zoom back as it was. A number past 5% or 4000%
goes to that limit. The **▾** beside it lists set zooms from 25% to 4000% and Fit page in window
(↓ opens it from the keyboard, ↑ ↓ and Enter choose).

**Fit on window resize:** at Fit, making the window bigger or smaller (dragging its edge, zooming
it, full screen) or changing a side panel's width fits the page to the new space. At a zoom of
your own, the zoom stays and the middle of the view stays in the middle. Turn it off with **Fit on
resize** on the View tab (or View > Fit on Window Resize, or Settings): Fit's zoom then stays too.

**Panel widths:** drag the inner edge of either side panel to make it wider or narrower (or
focus the edge and use the arrow keys). Double-click the edge to put the panel back. mosaic
remembers the widths. In a narrow panel the labels, buttons and headings get smaller together, so
each stays on one line, and go back to their usual size when there's room; a label still too long
ends in "…", with all of it in its callout. Descriptions still wrap, and what you type keeps its
size. The ribbon does the same in a narrow window: a tab's words get smaller first, and only then do
its last groups show icons alone. How small they may get is yours to set: Settings ▸ Interface ▸
**Smallest pane text**, a percentage of their usual size (75% unless you change it). At 100% they
never get smaller, and what doesn't fit ends in "…" straight away; under 75% some words are smaller
than 9 pixels.

**Selection:** the box around a selected object, and its handles, stand a few pixels outside the
object, so you can see the object's own edges while you move and resize it.

**The menu bar** (Mac): along the top of the screen, as for any Mac app.
- **mosaic:** About mosaic, Settings… (⌘,), Hide, Quit.
- **File:** New, Open…, Open Recent, Close, Save, Save As…, Save Checkpoint…, Rename…, AutoSave,
  [History…](#history), Compare with a Checkpoint…, Combine with a Copy…, Restore from Backup…,
  Refresh All Pictures, Export…, Export with History…, Check Before Export…, Figure Report…. New
  and Open open a window of their own (see
  [Saving](#saving-linked-files-and-recovery)), and the menus work in the window in front.
- **Edit:** Undo, Redo, Cut, Copy, Paste, Paste as Picture, Duplicate, Transform Again, Delete,
  Select All, Select Same, Copy Style, Paste Style, Pick Colour from Page (the
  [eyedropper](#colours-used-and-the-eyedropper)); Check Spelling… and Check Spelling While
  Typing. While you type in a box, they work on its text.
- **View:** zoom, True Size, Fit Page in Window, Fit on Window Resize and Centre Page; Rulers,
  Grid (with Grid Settings… after it), Guides and Snap, Arrow Keys Follow the Zoom, Scale Text and Lines with Groups and
  Dangerous Mode, ticked when on; Page Edge, Dim Off the Page, Preview and Show Plots from Their
  SVG Copies; Glass; the
  colour-vision preview, and Side by Side…; **AI Agents** (Chat, New Agent Conversation, Stop the
  Agent, AI Agents Settings…, while [AI agents](#ai-agents) are on); full screen.
- **Window** and **Help:** Minimize and Zoom; keyboard shortcuts and help, Search Commands…, the
  user guide, Open the Sample Figure, Cite mosaic…, and Report a Problem… or Suggest an Idea….
  Help's search box finds any menu command.
  - **Cite mosaic…** copies the reference to cite mosaic in a paper (APA, with the version you
    have), shows it, and offers BibTeX and RIS to copy for a reference manager (in Zotero: File ▸
    Import from Clipboard). On Windows and Linux it's in the Help window (**?**).

Each menu command shows its shortcut. While a dialog is open, the menus wait, as the keys do.

**Command search (⌘⇧P, or ⌘/):** type a few letters of what you want, such as "align", "swatch" or
"rulers", and press Return to run the command (the arrow keys choose another; Escape closes it).
Each one shows its shortcut and the menu it's in, so it's also a way to learn them. The letters
don't have to be side by side: "brfr" finds Bring to front. The commands you used last are at the
top, under **Recently used**, so a command you run often is one keystroke away. "Colour blind"
(or "color blind") finds the colour vision previews; British and American spellings find each
other.

![Command search with "align" typed](images/search.png)

The Objects list and properties panel are real form controls, usable from the keyboard and with
screen readers (see [Accessibility](#accessibility)).

## Pages and page sizes

With nothing selected (click the grey area or press Escape), the right panel shows the **Page**.

- **Standard size**:
  - **Paper:** A4 or US Letter.
  - **Slides:** 16:9 (33.87 × 19.05 cm), 4:3 (25.4 × 19.05 cm) or 16:10
    (25.4 × 15.88 cm).
  - **Posters:** 48 × 36 in, or A0 (84.1 × 118.9 cm). Swap width and height turns either around.

  New documents are A4, or the size chosen in Settings (**New documents**). New pages take the
  size of the page they're added after.
- **Journal** and **Figure type**: sets the page to that journal's column width and its greatest
  figure depth, e.g. Nature double column, 180 × 170 mm. Built in: Cell, G3, Genetics, Genome
  Biology, Genome Research, Heredity, Horticulture Research, Molecular Biology and Evolution,
  Molecular Plant, Nature, New Phytologist, Plant Cell, PLOS Genetics, PNAS, Science and The
  Plant Journal. The list groups them by publisher, as prose's Journal list does (Cell Press, Oxford
  University Press, Springer Nature, Wiley and so on, in alphabetical order; bioRxiv under **In
  house**, beside prose's in-house template; your own under **My journals**). Typing a journal's
  first letter still jumps to it. The note below says where each size comes from. Some journals don't publish sizes; for those the sizes
  were measured from a recent published article, and the note says so.
  - **bioRxiv** (for preprints) takes a figure of **any size** that
    fits a US Letter page's text area: up to 7 in (177.8 mm) wide and 9.5 in (241.3 mm) tall, and
    up to 180 mm wide (a Nature double-column figure), which prose prints scaled to the 7 in text
    width. **One column** (3.375 in, a column of a two-column preprint) and **Full width** (7 in) are
    only handy presets. Choosing bioRxiv keeps the page's own size when it fits (Figure type then
    says **Any size**); a width typed in keeps the page bioRxiv's; and Check only warns about a
    page wider than 180 mm or taller than 9.5 in. Its panel labels are bold lower-case letters
    (**a**, **b**, **c**) in 8 pt Helvetica, as prose's bioRxiv legends letter them.
  - A journal also gives the page's panel labels its look (see
    [Text and panel labels](#text-and-panel-labels)), Check judges the page by its rules (text
    sizes and fonts, line widths, pictures' resolution), and Export says which files it takes.
    **What … asks for**, below the size, opens to say what the journal asks for and where
    each rule comes from.
- **Width** and **Height**: any size. The button beside them swaps width and height.
- **Fit to content** (also **Fit page** in the Home tab): crops the page to what's on it, with
  no margin (objects parked wholly off the page don't count). On a journal page it keeps the column
  width and fits only the height; on a bioRxiv page, which takes any width, it crops all round and
  the page stays bioRxiv's.
- **Background**: transparent (the default, which journals prefer) or white.

**Size** (Home tab) offers the same sizes whatever is selected, with every journal's figure sizes
under **Journal**, under a heading for each publisher (bioRxiv's first entry, **any size**, keeps the page's own size), then **Swap width and height** and **Custom size…** to type the width and
height. The page's size now has a tick.

**Your own journals.** If the journal you're writing for isn't listed, add it: **Size ▸ My
Journals… ▸ Add a Journal…**. Give it a name, the figure widths it takes (each with a name, such
as "Single column", in millimetres) and the deepest a figure may be. It's then listed with the
others under **Size ▸ Journal** and in the Page panel, in a group of its own, **My journals**, and `mosaic export --journal` takes its
name. Your journals are kept on this computer, in one list that prose reads too (a journal added
in either app is in both); a page sized by one keeps its size on any computer. A journal of your own has no label or text
rules, so Check uses mosaic's general ones for its pages.

**A journal mosaic doesn't list takes a minute to add.** In **Size ▸ My Journals ▸ Add a
Journal**, click **Start from a Journal's Reference Style…** and type the journal's name or ISSN:
mosaic knows about 10,900 journals from the reference-style list behind Zotero (no connection
needed), and fills in its name, keeping its ISSN, publisher and guidelines link with it. Then
**Read Figure Sizes from the Author Guidelines…** reads the journal's instructions for authors
(the page is read only when you press **Read the Page**, or choose a copy you saved from your
browser with **File ▸ Save As**) and shows each width and depth it found beside the sentence it
came from. Untick anything wrong, **Use These**, and check the numbers before you save: the sizes
are often on a separate "preparing figures" page, and some sites turn programs away, in which
case save the page from your browser and choose it. Nothing is sent to any AI service.

**Find a Journal…** (**Size ▸ Find a Journal…**). Type a journal's name, its ISSN or its usual
abbreviation: mosaic looks through its own journals, yours, and the library of journals others
have shared (the one prose uses). Each shows a badge: **Verified** (a maintainer checked it
against the journal's own pages) or **Community** (shared and checked by machine, not yet by a
maintainer). Choose one, then its figure size, and the page takes that size. One from the
library is brought onto this computer the first time (checked to be exactly the file the library
lists), listed under **From the library** in **Size ▸ Journal**, and works offline from then on;
prose has it too. **Size ▸ My Journals… ▸ Share…** offers one of your own journals to the
library: for the public library it goes for review (a "pull request" on GitHub, made for you
with GitHub's tool `gh`), and mosaic shows the link.

**Journal files.** Each journal is one file shared with prose: its figure sizes, panel-label look
and figure rules, with their sources. A journal of your own is one too and can hold the same
rules. To check a journal file, run `python -m mosaic._labapp.journalfile validate FILE` in
mosaic's conda environment.

<img src="images/sizemenu.png" alt="The Size menu, with Slide 16:9 ticked" width="405">

<img src="images/journalmenu.png" alt="Size ▸ Journal, each publisher’s journals under its heading: AAAS (Science), BMC (Springer Nature), Cell Press and on" width="445">

**Around the page:** the grey area around the page works like the page. Scroll out to it, then
click, drag and resize objects there, draw there, and drop or paste pictures there. An object can
stick out past the page's edge, or sit wholly off the page as a place to keep things for later; it
saves with the document. Exports show only the page: anything past its edges is cut off there,
and objects wholly off the page are left out (PowerPoint export too). A click picks an object
anywhere it shows, its line's or border's outer half included.

In a dark theme, the area around the page is a dark grey rather than near-black, so black
objects there can still be seen (High contrast keeps it black).

**Pages:** the + button above the Pages list adds a page with the same size, background and
guides. The other buttons duplicate or delete the current page. Deleting the only page leaves an
empty page of the same size, background and guides in its place (a page with objects asks first;
⌘Z brings it back). Drag a page up or down the list to move it (the others slide apart to make
room), and double-click a page's name to rename it. Names are kept as you type them: mosaic's
name fields (pages, the document's Title, swatches, styles…) don't take the Mac's automatic
capitals or corrections, so `fig_1_overview` stays lower case. Text boxes don't either: typing in
one gets none of the Mac's own writing help (the suggestions macOS 27 underlines under words,
spelling corrected as you type, predicted words, its smart quotes). Drop a PowerPoint deck in the list
to add its slides as pages there. One document can hold versions of a figure side by side.

**Several pages at once:** ⌘-click (Ctrl-click on Windows) pages in the Pages list to add or
take away one, Shift-click (or Shift+↑/↓) for a run of them, ⌘A with the list focused for all.
The page showing is outlined. **Duplicate** and **Delete** (the buttons above the list, or a
page's right-click menu) then take every selected page, in one undo step; dragging one of them
moves them all; **Export** and the **Figure report** offer "The selected pages". With the Pages
list focused, **⌘C**, **⌘X** and **⌘V** copy, cut and paste pages: pasted pages go after the page
showing, in this figure or another.

**Pages between documents:** drag a page out of the Pages list into another mosaic window to
copy it there (on a Mac), or copy and paste it (anywhere). Several selected pages go together.
Over that window's Pages list a line shows where they will go; over its page, they go after the
page showing (the first taking a blank page's place). The pages stay in the first document too,
and their pictures, swatches, symbols and styles come with them, as when you drop a whole
mosaic document (`.mff`).

## Pictures

**Placing:** drag PDF, SVG, PNG, JPEG or TIFF files onto the page, or click **Picture** (I), or
copy the files in Finder or Explorer and paste them (⌘V). They land at **true size**, exactly as
the file says. Several files at once arrive in a cascade. Dropped on a page in the Pages list,
they go on that page. A PowerPoint deck dropped on the window brings in its slides instead (see
[PowerPoint slides](#powerpoint-slides)), and a mosaic document its pages (see
[Saving](#saving-linked-files-and-recovery)).

**Pasting** (⌘V, the Paste button, or right-click → Paste to paste where you clicked) takes
whatever was copied last:

- **Objects** copied in mosaic, in this document or another.
- **Files** copied in Finder or Explorer: placed linked, as if you'd dropped them.
- **Slides and shapes** copied in PowerPoint: as objects you can edit, where they were on the slide
  (see [PowerPoint slides](#powerpoint-slides)).
- **A picture** copied in another app, such as a screenshot or an image copied from a browser,
  at true size (its recorded resolution, or 300 dpi if it has none), stored in the document. On
  a Mac, shapes and drawings copied from Illustrator, Keynote or Preview arrive as a vector PDF,
  so they stay sharp. On Windows these arrive as a bitmap.
- **Text** as a text box in your default font and size (Settings → New objects), keeping bold,
  italic and line breaks.

Some apps copy text and a picture together (Word, Excel, PowerPoint). ⌘V then pastes the text, or
PowerPoint's slides and shapes as objects; right-click and choose **Paste as picture** for the
picture instead.

**Copying out to other apps** (Mac and Windows): objects copied in mosaic (⌘C) paste into other
apps too.

- **PowerPoint** gets editable shapes, lines, text boxes, pictures and groups, the same as the
  [PowerPoint export](#checking-and-exporting) makes them. Anything PowerPoint can't draw exactly
  arrives as an exact picture of itself. A placed plot arrives as its picture, with its SVG kept.
  The objects keep their sizes and their places relative to each other. PowerPoint puts them in
  the middle of the slide, as it does with anything pasted from another app.
- **Other apps** (Keynote, Preview, Slack, Inkscape…) get one picture of what you copied, cropped
  to it: a vector PDF (Mac) or SVG where the app takes one, else a 600 dpi PNG that pastes at
  its true size. It's see-through around the objects.
- **Text boxes alone** also go as their text, for an app that only takes text.
- **Copied pages** go to other apps as a picture of the first page.
- **Another mosaic window** still pastes the objects themselves. **Edit ▸ Paste as Picture**
  pastes a picture of them instead.

A plot saved as both PDF and SVG goes to other apps as the export of that kind draws it: the PDF
and the PNG from its PDF copy, the SVG and PowerPoint's picture from its SVG copy, whichever of the
two the page shows (see [What the page shows](#pictures), below). Where an app gets the other copy
than the one on the page, resting the pointer on **Copy** (or **Cut**), in the ribbon or the
right-click menu, says so.

A copy is of the figure as it was when you copied. If a plot is saved again after that, copy again
for the new one.

Copying stays instant. The shapes and pictures are drawn when another app asks for them, or in the
background a moment after you copy, so a whole figure page is usually ready before you've switched
to the other app. If you paste straight away, the app waits a few seconds for it. On Linux, other
apps get nothing from a mosaic copy; mosaic windows still paste it.

- **Linked and stored:** a placed file stays **linked**, so when the file changes (you re-run your
  R code and it saves under the same name), the picture updates within a couple of seconds. Saved
  at the same size, it keeps its crop and scale. Saved at **another size**, it starts again as if
  you'd just placed the new file: at 100%, uncropped and unstretched, with no crop shape, from the
  same top-left corner, and it keeps its rotation, name, group, layer, border and the rest (see
  [A file back at another size](#a-file-back-at-another-size)). Undo (⌘Z) puts back the version
  before, which then stays until the file is saved again.
  That undo asks first, naming the pictures it would roll back, so a run of ⌘Z can't undo an
  update by mistake: **Roll back** rolls them back, **Cancel** keeps the update.
  A copy is also stored in the document, so it opens complete anywhere. Hold **Option (Alt)**
  while dropping to store a copy without the link.
- **Copies:** if a plot was saved as PDF, SVG and PNG under one name, mosaic finds them all.
  Each export uses the matching copy unchanged:

  | Placed as | PDF export | SVG export | PNG / TIFF export |
  |---|---|---|---|
  | PDF | the PDF page, unchanged | converted to SVG, only if there's no SVG copy | drawn once from the vectors |
  | SVG | converted to PDF, only if there's no PDF copy | the SVG, unchanged | drawn once from the vectors |
  | PNG, JPEG, TIFF | the image data, unchanged | embedded, unchanged | resampled once to the export resolution |

  One exception: some see-through pictures hide a dark colour under their fully see-through
  parts. Pictures from PowerPoint, and pictures inside plots from R, often do. Chrome and prose
  show that colour as thin grey edges around the picture, but Preview doesn't. On export, mosaic
  fills those hidden parts with the colour of the picture next to them. Nothing you can see
  changes. Check lists the pictures this applies to.
- **What the page shows:** a plot saved as both PDF and SVG is drawn on the page from its PDF
  copy, the one the PDF, PNG, TIFF and JPEG exports draw, so what you see is what they export.
  R lays out a plot's PDF and SVG copies slightly differently: an italic label can be a fraction
  of a point wider in one than in the other, enough to touch a line beside it in one copy only.
  The SVG and PowerPoint exports use the SVG copy, so the Export window notes it when you choose
  them, the Picture tab says which copy the page shows, and **Copy** says when another app gets the
  other one. **SVG copies**, in the View tab, the
  View menu and Settings, draws the SVG copies instead, to see what those exports will show; its
  button in the View tab stays pressed while it's on.
  A picture set to one copy with **Export from** shows that copy, which every export then uses.
  Zoomed in far, the part of a plot in view is drawn sharper a moment after the rest.

The **Picture** tab of a selected picture shows its file, whether the link works, the copies found,
and its **scale**. A picture that isn't at 100% says so, with a warning that its text has shrunk
or grown. One stretched unevenly, its frame a different shape from the file (PowerPoint can leave
pictures like that), gives its scale across and down, such as "98.8% across, 90% down", with a
warning that its text and curves are distorted. Its buttons:

- **Copy** (the button beside the file's name) copies the name as shown, such as `plot_v3.svg`, to
  paste anywhere. **Option-click** (Alt-click) it, or press Option+Enter (Alt+Enter) on it, to copy
  the full path of the file on disk instead: the file the name is from (the PDF, SVG or PNG you
  placed), wherever the link status found it. A picture stored in the document only, or whose file
  isn't there, has no path to copy, and its callout says so. You can also drag over the name to
  pick out part of it and copy that with ⌘C (Ctrl+C). Right-click a picture on the page for
  **Copy file name** and **Copy file path** too; with several pictures selected (or a group with
  pictures in it) they copy every file's name or path, one per line, leaving out any picture with
  no file on disk (the status bar names them).
- **Crop**, or double-click the picture, or press Enter: drag the edges to crop, or drag the
  picture to move it inside its frame. Press Enter or Escape when done. **Reset crop** undoes it.
- **100%** puts it back to true size, both ways, so a stretched picture gets its proportions back
  too. Its top-left corner stays where it is.
- **Crop to shape**: the picture shows only inside a shape fitted to its frame
  (a circle, a rounded rectangle, a star…), with the shape's adjustments (a rounded rectangle's
  corner radius, say). Crop moves the picture within the shape; **None** takes it away. The
  shape clips the picture in every export, which still uses the picture's own PDF or SVG.

  ![A plot cropped to a rounded rectangle, with its Picture tab](images/cropshape.png)
- **Crop to width** and **Crop to height**: type the size of the part that shows. It's cropped
  equally from both sides (or uncropped, up to the whole picture), at the same scale. **Width** and
  **Height** at the top of the panel scale the picture instead.
- **Border** draws a line round the picture (round its crop shape, if it has one), with everything
  a line has: colour (swatches too), width, dashes or dots, ends, corners and transparency. Once it
  has a border, **Outline** puts a band of another colour round the border (Outside, Inside or
  Both sides of it), e.g. a dark edge that keeps a white border visible on a white page.
  The page shows the border and its outline as every export draws them, as a rectangle's line and
  outline are drawn; the picture's own **Transparency** fades the picture, not its border.
  Tick **Fades with the picture** under Border to fade the border and its outline with it, all as
  one, so the picture doesn't show darker under the half of the border that lies over it (not on
  a frame whose title tabs share its line, which goes round them too, nor on a border that's part of
  a fused outline).
  A picture's border can [fuse](#fusing-outlines) with lines and shapes, so one line runs round the
  photo and a box or arrow beside it.
  An equation has the same Border, and so has an older figure's zoom inset.

### Cropping a picture

**Crop** on the Figure tab crops the selected picture by its edges, as a double-click does. The
**▾** beside it has the other ways:

- **Aspect ratio**: 1:1; portrait 2:3, 3:4, 3:5, 4:5, 9:16; landscape 3:2, 4:3, 5:3, 5:4, 16:9,
  16:10; or **Custom…** (type 7:5, say, or 1.5). The picture is cropped to the largest window of
  that shape it holds, about the middle of what showed, and crop mode opens. Dragging a corner
  keeps the ratio until you finish; a side, or a corner with Shift, crops freely. Right-click a
  picture for the same list (**Crop to aspect ratio**).
- **Crop to shape**: the shape gallery, as in the Picture tab.
- **Crop to shape drawn over it**: draw any shape over the picture (a circle, a star, a freeform
  outline), select the picture and the shape, and choose this (or right-click). The picture shows
  only inside the shape, where the two overlap, and the shape is used up; if it had a line, the
  picture gets a border of the same colour and thickness. A shape square to the picture and wholly
  over it stays editable in the Picture tab (a rounded rectangle's corners, say); a turned one, a
  freeform one or one reaching past the picture keeps its outline as drawn. Undo brings the shape
  back.
- **Reset crop** shows the whole picture again.

A crop never rescales a picture: what shows stays where it was on the page, at the same scale, and
the frame shrinks to it.
- **Export from** forces one copy (always the PDF, say) instead of the best copy for each format.
  The page then shows that copy too.
- **Kind** (a PNG, TIFF or JPEG with no PDF or SVG copy): **Photo**, **Photo with text or lines**
  or **Line art (graphs, drawings)**. Journals ask for more resolution for line art than for
  photos (Cell: 300 dpi for photos, 1,000 for line art), and some want line art as vector files
  rather than pictures; Check goes by the kind. **Automatic**, the default, is mosaic's guess from
  the picture's pixels, and says what it guessed (a labelled photo saved as JPEG can pass for a
  plain one).
- **Replace…** swaps in another file, keeping the position. A file of the same size keeps the
  scale (uncropped); one of another size goes in at 100%, as a re-saved file does (below). Shift-drop
  a file onto a picture does the same.
- **Show file** reveals the linked file in Finder or Explorer.
- **Unlink** stops following the file and keeps the stored copy.

Its position, size (proportions kept), rotation and flips are at the top of the properties panel;
the Arrange tab has its **Transparency**.

### A file back at another size

When a picture's file comes back at a different size (saved again by R, **Refresh All Pictures**,
or **Replace…**), the picture is set to 100% of the new file, uncropped, with no crop shape, so
Check finds it at true size. Its top-left corner, rotation, flips, name, group, layer, border and
everything else stay. A file back at the same size changes nothing but the picture.

If it had been cropped or scaled, **Restore previous adjustments** shows under its size at the top
of the properties panel. It puts back what the picture had, on the new file: the crop as the same
share of each side (10% off the left stays 10% off the left), the same scale across and down, and
its crop shape, from the same top-left corner. That's one step ⌘Z undoes. The offer is saved with
the figure, so it's still there after closing and opening it; it goes once you resize or crop the
picture yourself (moving or turning it doesn't count), or when its file changes again.
For screen readers, give each picture a **Description** in the Object section.

### Dangerous mode: editing a plot's own text

Turn on **View ▸ Dangerous Mode** in the Mac menu bar, **Dangerous** in the ribbon's View tab, or
find it with command search (⌘⇧P). It stays on in that window until you turn it off, and mosaic
always opens with it off. While it's on, a red **⚠ Dangerous mode** badge sits in the status bar;
click it to turn it off.

In dangerous mode, the texts of a placed PDF or SVG are outlined in red as the pointer passes
over it, the one under the pointer solid. **Double-click** a text to lift it out of the plot: it
becomes an ordinary text box in the same font, size, colour, angle and place, ready to type in,
and the plot is drawn without it. From then on it's like any other text box: change its words,
font, size, colour or weight, move it, or delete it (the plot still leaves it out). It moves,
scales and turns with its picture. A double-click that misses the text crops the picture as usual.

- **The file never changes.** The picture is shown and exported from a copy without the texts
  you lifted, and the file you placed stays in the document as it was. Right-click a lifted text
  box and choose **Put back in plot** to delete it and show the plot's own text again;
  **Restore plot text** (right-click the picture, or its Picture tab) puts them all back.
- **Each placed copy has its own edits.** A copy of the picture made without its lifted boxes
  shows the plot's own text.
- **When R saves the file again,** the same texts are lifted out of the new file wherever they're
  still there, in the same words, size and place. An edit whose text has changed or moved (a new
  axis title, say) is dropped: its box goes, the status bar says so, and the Picture tab and
  **Check** list what it said. Undo (⌘Z) brings back the older version with the edits.
- R lays out a plot's PDF and SVG copies slightly differently (by up to about 1 pt), because it
  measures text differently for each. Texts are lifted from the copy mosaic shows, usually the
  PDF (see [Pictures](#pictures), What the page shows), so in an SVG export a lifted text can sit up
  to about a point from where the plot's own was.
- Lifted text is kerned with the installed font's pairs, which aren't quite R's (see
  [Kerning](#text-and-panel-labels)), so a lifted title can come out a fraction of a point longer
  than R drew it.
- Letters a program saved as outlines can't be lifted, nor can text in a flipped picture or an
  equation. An [enlarged copy](#zoom-callouts) of the picture doesn't show the lifted text box: made
  before the text was lifted, it shows the plot's own text.
- Check notes every picture with text lifted out, so it's never a surprise in a figure you send.

## Scale bars

A scale bar shows a real length on a photograph or micrograph, and stays right when the picture is
resized or cropped.

1. **Give the picture a scale** in its Picture tab's **Scale** section, in any of three ways:
   - **From the file:** microscope images saved by ImageJ/Fiji or as OME-TIFF carry their pixel
     size, and mosaic uses it when you place them (the section says "from the file").
   - **Type it:** the size of one pixel (e.g. 0.65 µm) and its unit, metric (nm, µm, mm, cm, m)
     or imperial (in, ft, yd, mi). For a PDF or SVG, it's the length of one point of the original.
   - **Measure it:** click **Measure…** (or **Measure** on the Figure tab, with the picture or one of its
     scale bars selected), drag along something of
     known length in the picture (a scale bar already in it, a ruler, a stage micrometer), and type
     its real length, such as `100 µm` or `2 in` (also `2"`, `1.5 ft`, `3 feet`, `1 mi`).
   - **Or skip this step:** draw the bar on a picture without a scale (next step) along something
     of known length, and type how long it is. That gives the picture its scale and makes the bar.
2. **Draw the bar:** click **Scale bar** on the Figure tab (or **Draw scale bar** in the Picture
   tab). With a picture selected, the pointer turns into a crosshair over it. With none, click a
   picture to choose it (the pointer shows a hand over pictures), or drag across any picture to
   draw on it straight away. Then drag across the picture:
   - The bar starts where you press and runs the way you drag, **level**, or **upright** if you
     drag more up or down than across (its length then reads upwards). Hold **Shift** for the
     drag's own angle.
   - Its length snaps to a **round number** (1, 2, 2.5 or 5 times a power of ten: 20 µm, 25 µm,
     50 µm…), shown as you drag. Hold **⌘** (Ctrl on Windows) for the length you dragged, to three
     figures (47.3 µm).
   - A **click** without dragging puts a round-length bar, about a fifth of the picture's width,
     centred where you click. **Enter** puts one just inside the picture's bottom right corner.
   - On a picture without a scale, drag along something of known length and type its length
     (`100 µm`, `2 in`): the picture gets its scale, and the bar is that long, where you drew.
   - The bar is white on photographs and micrographs, black on plots, and stays with the picture's
     corner nearest it. **Escape** leaves the tool without drawing.

The bar's own tab sets its length and unit (**Round length** picks one for you). The **Length
unit** list has metric and imperial units: picking another converts the length exactly, so the bar
stays the same size (50 mm becomes 1.9685 in; back to mm, 50 mm again). The **Label**
above, below, left or right of the bar, or none, its colour (swatches too), thickness, **Ends** (square, or round with the tip of
each rounded end where the length ends) and **Transparency** (the bar, its label and its outline
together). **Outline** has two switches, **round the bar** and **round the text** (each letter of
the label), sharing a colour, thickness and transparency: a dark edge keeps a white bar and its
length readable on a bright part of a photo. Its label has a **Text style** (it then
follows the style's font, size, bold and italic, like any text using it; its colour stays the
bar's), a **Font**, text size, bold and italic, and a **Gap to text**: the space from the bar to
the letters themselves, so 0 pt touches. Drag the yellow diamond on the label to change the gap
on the page; either way the bar stays where it is and the text moves. Beside the bar (Left or
Right), the numbers are centred on the bar's thickness (the tail of the µ hangs below, as type
sits) and the diamond drags sideways. Changing the label's side keeps the bar's length, and the
bar and label together keep the corner of the picture they stay with: the bar moves over to make
room for the text. Drag the bar where you want
it: it moves with its picture, keeping its place relative to the corner it's set to stay with,
and its length follows the picture's size, crop and scale.

**Turning a bar:** drag its round handle, type a **Rotation** above the tabs, or use Rotate 90°
(Arrange tab or right-click). The label turns with it, so a bar at 270° reads up its left side.
Bars don't flip (the label would read backwards).

**Turning or flipping the picture:** its scale bars go with it. Each stays at its place on the
picture, along the same edge, its label towards the same part of the picture, and the text stays
the right way up (so after a half turn or a flip, Label may say Below where it said Above).
Turned back, the bar is back as it was. A bar added
to a picture that's already turned lies along the picture's own bottom edge.

**Measuring again:** mosaic keeps the line you measured and the length you typed. **Measure
again…** (Picture tab) or **Measure scale again…** (the bar's tab) shows the old line, dashed,
with its length; drag a new line and the length box starts from the old one. To correct only
the length, change **Measured line's length** in the Picture tab: the scale is worked out again
from the same line. **Remove scale** starts over, with no scale and no line kept; the picture's
bars stay as they are until it has a scale again.

## Significance brackets

A significance bracket marks a comparison: a bar with a tick at each end and a label beyond it.
Click **Bracket** on the Figure tab and drag across the bars it compares; the bar goes at the
height you drag at, with the label above. Drag upright instead for one with its label to the right
(for a chart with horizontal bars).

![Brackets over a bar chart: two on one level, a wider one above them](images/brackets.png)

- **Its tab:** the **Label**: stars (`*` to `****`, `ns`), p-values (`p < 0.1` to `p < 0.0001`,
  only the *p* in italics), or **Other text…**; then **Label text**, where any label (a quick-set
  too) can be changed, its letters keeping their formatting (`p < 0.05` to `p < 0.04` keeps the
  italic *p*). The p-values are written as the page's journal writes P values (*P* for PNAS,
  Genetics, New Phytologist…, *p* for Cell, PLOS Genetics…, *p* where a journal doesn't say: the
  journals' house styles, read from their published articles); **p-values as** sets *p* or *P* for
  the whole figure instead. A quick-set label still as set follows when the page's journal or
  that choice changes (and in `mosaic export --journal`); once changed by hand, it stays as it is.
- **Typing in the label:** double-click it, press Enter, or **Edit on the page…**: highlight letters
  and use the Home tab's text tools on just them (bold, italic, underline, superscript and
  subscript, colour, size, font). Escape when done. The panel's **Font**, size, **B** and **I**
  set the whole label, every letter.
- The label's **Text style** and **Gap to text** (from the bar to the letters themselves, 0 pt
  touching; or drag the yellow diamond on the page). The bar stays put whatever the label does.
- **Line:** everything a line has: colour (swatches too), width, dashes or dots, ends (round to
  start), corners (sharp to start) and transparency. The label is in the line's colour and
  transparency.
- **Outline:** a band of another colour round its lines and, with its own switch, round each
  letter of its label, with the outline's colour, thickness, transparency and sides.
- **On the page:** drag its side handles to span other bars, and the top or bottom handle to
  lengthen the ticks.
- **Stack** (Figure tab, or the panel with several selected) tidies brackets pointing up into
  levels: the narrowest lowest, brackets that don't overlap side by side on one level, and each
  level just above the one below. Their ends stay where they are.
- **Several at once:** select several brackets (or several scale bars) and their tab changes them
  all, blank (**Mixed**) where they differ. With lines and shapes among them, the Style tab's Line
  and Outline go to their lines and outlines too. **Copy style** / **Paste style** and the Format
  Painter carry a bracket's whole look to another (or a scale bar's to a scale bar); onto a line
  or shape, the colour, width and outline. **Select Same** finds brackets and scale bars by line
  colour, line width, font, font size and text colour.

## Text and panel labels

- **Text (T):** click to type, or drag to make a box the text wraps in. Press **Escape** when
  done. Double-click any text, or select it and press Enter, to edit it again. In the editor, ⌘B,
  ⌘I and ⌘U make the selected words bold, italic or underlined, and ⌘⇧= and ⌘= superscript or
  subscript; Shift+Return starts a new line. As in a word processor, ⌘B makes the selected words
  bold unless they all are already (then it takes bold off them); with nothing selected it sets
  what you type next. What you see while typing is exactly what the box keeps when you finish.
  With text boxes selected rather than typed in, ⌘B, ⌘I and ⌘U change all their text.
- **Copy and paste in text:** words copied from mosaic text keep their font, size, colour, bold
  and so on when pasted into mosaic text. Text from other apps comes in as plain text, in the
  look of where it goes.
- **Typing in a shape:** double-click it (or select it and press Enter). What you type sits where
  it will be drawn: in the middle of the shape for a new shape's text, or at the top or bottom
  when its vertical position says so. Text taller than the shape spills out above and below.
  While you type, the Home tab shows with all its text tools, as in a text box (below).
- **Text** in the Home tab, in two rows: text style, font, size, **Bigger** and
  **Smaller** (⌘⇧> and ⌘⇧<, through 5, 5.5, 6, 6.5… pt), line spacing; bold, italic,
  underline, superscript, subscript, colour (swatches, the figure's colours, recent ones, or any
  colour) with the eyedropper beside it, left, centre or right, and top, middle or bottom of the box.
  - **Font** and **size**: type a font's name or any size (decimals too: 7.5, or 7,5), then Enter,
    Tab or click elsewhere; Escape puts it back. The **▾** beside each lists every font, or the
    sizes from 4 to 72 pt, the one in use ticked, whatever the box shows. Typing in the font box
    narrows its list to the fonts with what you've typed in their names. The properties panel's
    Font works the same way.
  - With text boxes selected, one or several, it changes all their text. It shows what they
    share: a blank font or size means they differ, and bold, italic or underline half pressed
    means some of the text has it and some doesn't.
  - While you type, it changes only the selected words, or with none selected what you type next.
    Alignment, line spacing and text styles go to the lines the selected words are in. Each change
    is an undo step of its own: ⌘Z straight after one takes it back, and you carry on typing.
  - Selecting a text box, or typing in any text (a shape's, or a bracket's label), shows the Home
    tab (see [the tab follows what you select](#the-window)). Settings turns this off (**Show the
    Home tab while text is selected or typed in**). Two or more text boxes show the Arrange tab
    instead (see [Align and distribute](#align-and-distribute)); the Text section still works on
    them all.
  - A shape with text in it that's only selected, not typed in, shows Home too, but the Text
    section stays greyed out: set its text in its properties, or double-click to type in it. Scale
    bar labels are set in their properties.

  ![The Home tab's Text section, with a bold 8 pt panel label selected](images/textribbon.png)

- **Superscript and subscript** (x² and x₂ on the Text tab) work on the selected words while you
  type, or on the whole box otherwise.
- **Symbols** (Text tab): µ, °, ±, ×, arrows, ⇌, ‰, primes, Å and the Greek letters, put in where
  the cursor is while you type, or at the end of the selected text box otherwise.
- The properties panel's **Text** tab sets the font, size (in points), colour, bold, italic and
  underline for the whole box, or while you type for the selected words, as the Home tab does
  (a blank box or "Mixed" means they differ), and alignment, vertical position,
  wrapping, **Resize the box to fit the text** and **Kerning**.
- **Where the words sit** in a shape or text box, on its Text tab:
  - **Line up by** says what top, middle and bottom go by. **Line box** (as before, and as PowerPoint places text)
    goes by the whole line, room for letters that hang below included, so "Wildtype" and "Clone" sit at different
    heights in the middle. **Capitals** goes from the top of the capitals to the baseline, leaving y, g and p hanging
    below, so words of one size share a baseline and look centred. **Ink** goes by the letters as drawn. With several
    lines, Capitals goes from the first line's capitals to the last line's baseline.
  - **Shift right** and **Shift up** move the words from there, in points (0.1 pt steps; below 0 is left or down),
    as the words read: on a box turned on its side, along its words. The box keeps its size.
  - Or press **⌘** (Ctrl) and the arrow keys with the shapes or text boxes selected: their words move 0.1 pt the way
    the arrow points on the page, 1 pt with **Shift**, and the boxes stay put (on a box turned on its side, → still moves
    them right on the page, and its Shift fields say how far that is along its words). Each press is one step to undo.
    Of a selection with pictures, lines or groups in it, only the words move; with no words selected, ⌘ and the arrow
    keys move the selection as the arrow keys do. While you type in a box, they move the cursor as ever.
  - Shapes and text boxes start on **Line box** with no shift, so nothing made before moves; title tabs go by the
    capitals. Copy style and Paste style carry both. PowerPoint export puts the words in the same place, as text you
    can still edit: their margins are set to put them there.
- **Kerning** sets letter pairs such as "To", "AV" and "Ty" closer, by as much as the font says
  (its own kerning table). New text is kerned, at every size; text made before mosaic kerned
  (November 2026) keeps its spacing until you tick **Kerning** on its Text tab. Text from a
  PowerPoint deck keeps PowerPoint's own setting, which by default kerns only text of 12 pt and
  more. PowerPoint export carries each box's setting, so PowerPoint spaces it the same way.
  - mosaic kerns with the installed font's pairs. Fonts differ: your Mac's Helvetica sets 105
    pairs, mostly capitals, while R's PDFs use Adobe's Helvetica metrics, which set more pairs
    and closer. So text lifted out of an R plot in
    [dangerous mode](#dangerous-mode-editing-a-plots-own-text) can still be spaced slightly
    differently from R's.
- **Panel label (P):** click to add the next free letter (a, b, c…) in bold 8 pt Helvetica, or
  in the look of the page's journal. Settings changes the size and case.
  - **A journal's look:** a page with a journal's size (Page panel or **Size**) gives its panel
    labels that journal's style: capitals or lowercase, brackets (New Phytologist's (a)), font,
    size and bold. It comes from the journal's guidelines, or, where they don't say, was measured
    in figures the journal has published. The Page panel says which (**What … asks for**).
  - Choosing the journal restyles the labels already on the page, as one undo step: the Label
    tool's, and any text box that's just a letter (a, (b), C.), as labels from PowerPoint are.
  - Switching to another journal restyles them again, but keeps what you've changed by hand in a
    label (one made bigger, say). New labels follow the journal.
  - A label put on or near a picture or group (within about 5 mm) stays with it, by the panel's
    nearest corner: it goes with the panel when the panel moves or changes size, and moves just
    once when you move both together. Selected, it shows its panel dashed and a line to the
    corner it keeps.
  - Drag it to another corner of its panel and it keeps that corner; drag it onto another panel
    and it stays with that one instead.
  - **Detach** (its Arrange tab, or right-click) lets it go, so it stays put when the panel moves;
    **Attach to the panel** there attaches any text box on or next to a picture or group.

  ![Label b selected: its plot outlined dashed, a line to the corner it keeps, and the Panel section of its Arrange tab](images/attached.png)

- Any shape can hold text: double-click it to type.
- **Text styles** keep text alike: **New style from this text…** on the Text tab names the selected
  text's format (font, size, colour, bold, italic, underline, alignment, spacing), and **Text
  style** gives a style to other text. Text using a style follows it:
  - To change a style, format one text the way you want and click **Update the style to match**.
    Every text using the style changes, but anything you changed by hand in a text (say, one label
    made bigger) stays. The Text tab says when a text differs from its style; **Clear changes**
    puts it back.
  - A style named **Panel label** is used for new panel labels.
  - **Text styles** (Home tab) renames and deletes styles, with what each looks like and how much
    text uses it. Deleting a style keeps the text's format.
- **Fonts** (Home tab, or **Fonts…** in Check) lists every font the figure's text uses, how many
  text objects use each, and whether it's on this computer (one that isn't is drawn with a
  stand-in). Type another font beside one and click **Replace** to swap it on every page, e.g.
  Arial from old slides for Helvetica. Text inside placed pictures keeps its own fonts.

Helvetica is used if you have it, Arial otherwise (it has the same letter widths). Text stays
real text in PDF and SVG exports, with the fonts embedded.

### Spelling

mosaic checks spelling with a plain dictionary on your computer: nothing is sent anywhere, and no
AI is involved.

- **While you type** in a text box, a shape's text or a bracket's label, misspelled words get a
  wavy red underline. The word you're typing waits until you move on from it. The underline only
  shows on screen: it isn't part of the text, and exports never have it.
- **Right-click an underlined word** (or press Shift+F10 with the cursor in it) for its guesses,
  **Learn Spelling** and **Ignore Spelling**. A guess replaces the word as if you'd typed it, in
  the same font and style. Ignore lasts until mosaic closes. Learn keeps the word for good.
- **Check Spelling…** (Edit menu, the View tab, ⌥⌘L; F7 on Windows and Linux) goes through every
  text in the figure, page by page, from the top: text boxes, shapes' text, panel labels,
  brackets' labels, symbols' text and the descriptions for screen readers. It shows each
  misspelled word in its sentence, selects its object, and offers **Change**, **Change All**
  (this word everywhere after it), **Ignore**, **Ignore All** and **Learn**. Every change is an
  ordinary edit that ⌘Z takes back.
- **The switch:** Edit ▸ **Check Spelling While Typing**, **As you type** in the View tab, or
  Settings ▸ Spelling. It's on unless you turn it off. Off, nothing is underlined, but Check
  Spelling still works.
- **Words learned are shared with prose.** Both apps keep them in one list. On a Mac they also go
  into the Mac's own dictionary, so other Mac apps know them too. Settings ▸ Spelling lists them,
  with **Forget** for each.
- **The English:** US, UK, Canadian or Australian (Settings ▸ Spelling). On a Mac the words are
  looked up in the Mac's own dictionary. On Windows and Linux mosaic uses the SCOWL word list
  (see THIRD_PARTY_NOTICES.md).

## Equations

**Equation** (Figure tab) draws maths written as in LaTeX, such as `\frac{\Delta F}{F_0}`,
`\mathrm{OD}_{600}` or `y = \alpha e^{-kt}`, with matplotlib's mathtext (which reads most of
LaTeX's maths, not whole LaTeX documents).

- It's placed as a picture with a PDF copy and an SVG copy of the same size, and its text is
  real text: the PDF holds its fonts, so the check measures it and PDF and PNG exports print it
  exactly. An SVG export names its fonts, so they need to be on the computer that opens it.
- Its **Equation** tab sets the **maths**, the **text size** (the figure's default to start with),
  the **colour** and the **font**: the figure's own font (Helvetica unless changed), with
  symbols it lacks from STIX Sans, or **Computer Modern**, as in LaTeX. Each change draws it
  again from the same corner, at the same scale. Double-click it (or press Enter) to change its
  maths.
- Resizing it scales its text, like any picture; the tab says what size its text prints at, and
  **100%** puts it back.
- Maths that can't be read leaves the equation as it was and says what's wrong.

![An equation beside the dose-response curve, selected, with its Equation tab](images/equation.png)

## Lines and arrows

- **Line (L)** and **Arrow (A):** drag from start to end, or click for a 2 cm line. Hold **Shift**
  to keep to multiples of 45°.
- **Curves:** select a line and drag the hollow handle halfway along it: it bends into a smooth
  curve through that point, and an arrowhead follows the curve. Drag other hollow handles to add
  more points (S-curves). Drag points to reshape it; double-click a point to remove it, or the
  line to add one. The **Points** section lists every point's position and switches between
  **Smooth curve** and **Straight segments**.
- **Style** tab: colour, width (in points), [dash](#dashes), line ends (round, flat or square),
  corners, transparency. Every list there shows a small picture of each choice (see
  [Shapes](#shapes)).
- **Several at once:** select several shapes, lines and arrows (or a group) and use the Style
  tab to change them all together: object style, shape and corner rounding, fill, line,
  arrowheads and outline. A field shows what they share; where they differ it's blank or reads
  **Mixed**, and setting it gives them all the same. Each change goes only to the objects that can
  take it, those inside groups too: a fill to the shapes, arrowheads to the lines, line settings
  to the ones that have a line. **No line** takes the shapes' lines away and leaves lines theirs.
  It's one undo step.
- **Arrowheads:** each end can be none, triangle, stealth, open arrow, circle or diamond, extra
  small to extra large. Sizes go with the line's width, taking any line thinner than 2 pt as 2 pt:
  on such a line a head is 3 pt across (Extra small), 4, 6, 10 or 16 pt (Extra large). PowerPoint
  has no extra small or extra large, so a line with either goes into a PowerPoint export as a
  picture. **Rounding** (0-100%) rounds a pointed head's tip, which still ends exactly on the
  line's end. **Swap ends** swaps them.
- **Pathway ends:** **Bar** (inhibition, ⊣), **Half arrow** (one barb, on the left of the way the
  line goes, so two lines in opposite directions make ⇌), **Open circle** and **Open triangle**
  (catalysis and stimulation in SBGN). The line stops at an open circle's or triangle's edge, so
  it doesn't show inside.
- **Outline** ([see Shapes](#shapes)) draws a band of another colour around the line and its head.

## Shapes

- **Tools beside the page:** Rectangle (R), Rounded rectangle (U), Ellipse (O), Triangle, Arc,
  Bracket. Drag to draw (Shift for squares and circles), or click for a 2 cm shape. With the
  keyboard: choose a tool and press Enter to place one in the middle of the view.
- **Shapes menu (S):** ready-made shapes in groups: rectangles, basic shapes, block arrows,
  stars, brackets and braces, equation symbols. Arrow keys move through it, typing a name jumps
  to it, Enter chooses.

  <img src="images/shapes.png" alt="The Shapes menu" width="560">

- **Yellow handles** adjust a shape (a rounded rectangle's corners, a
  star's inner radius, a block arrow's head). The **Shape** section of the Style tab names each
  adjustment so you can type it, and can change one shape into another.
- **Corner rounding** (0-100%) rounds every straight-edged shape's corners (triangles, polygons,
  stars, arrows). 100% is as round as the shape allows; a triangle becomes a circle.
- **Fill**: none, a colour with transparency, or a gradient. Every colour has a picker and a hex
  code (`#1A2B3C`) you can type or paste, the [swatch button](#colours-used-and-the-eyedropper)
  with the figure's colours and your recent ones, and an eyedropper to pick a colour from the page.
  - **Linear gradient**: a blend at any angle (90° runs top to bottom).
  - **Radial gradient**: circles from the middle or a corner, out to the far corner.

  A gradient has two or more **colour stops**, each with a position along it and its own
  transparency. **Add stop** puts one in the widest gap; **Reverse** swaps the ends. Gradients
  from PowerPoint slides come in as they were.

  **Fill reaches** sets where the fill stops against the shape's line: its **middle** (the
  default), its **inner edge** or its **outer edge**. The difference shows only where the line
  lets you see the fill's edge: in the gaps of a dashed or dotted line, or through a see-through
  one. With **Inner edge** the gaps are empty across the line's whole width; with **Outer edge**
  they're filled across it. For a solid line it's greyed out. PowerPoint export takes such a shape
  as an exact picture.
- **Outline around it**: a band in a second colour around everything the object draws, e.g. a white
  edge that keeps a black arrow visible on a photo. You set its thickness and transparency, and
  where it goes with two lists, offered on every object:
  - **Sides**, on something with an inside (a fill, or a line that goes all the way round):
    **Outside** (only outside the shape), **Inside** (only inside it, over any fill) or **Both
    sides** (along both sides of the line, or with no line, a band along the fill's edge, half
    over it).
  - **Sides**, on a line or an open shape such as an arc or a bracket: **Left side** or **Right
    side** (one side of the line, going from its start to its end) or **Both sides**.
  - **Gaps**: **Filled**, the band runs on through the gaps between dashes, or **Empty**, it goes
    only round each dash or dot. On a solid line it's greyed out, since it changes nothing until
    the line is dashed or dotted.
- **Make editable curve** (arcs): turns an arc into a curve with points you can drag.

**Pictures of the choices:** each list in the Style tab (the shape, fill, line, dash, ends,
corners, arrowheads and their size, the outline's sides and gaps, a connector's route) shows its
choice as a small picture beside its name. Click it, or press ↓, for a menu with a picture of
every choice, in the object's own colours and line width: an arrowhead or an outline looks
there exactly as it will on the page. Dashes are drawn 2 pt thick whatever the line's width, so
dots show and the styles are easy to tell apart. A colour too faint to see against the menu is
shown grey instead: a black line in a dark theme, a white or pale yellow one in a light theme.
The corners are drawn on a thick line's outline, so you can see whether its corner is square
(Sharp), rounded (Round) or cut across (Bevelled). A list greyed out changes nothing yet, and
says why underneath (an arrowhead's size before there's an arrowhead, say).

<img src="images/picturemenu.png" alt="The End arrowhead list open: a picture of each arrowhead beside its name" width="264">

## The pen and editing points

The **Pen** (B, beside the line tools) draws freeform paths and shapes:

- Click to place a corner; press and drag to pull out a smooth point's handles (the curve
  follows them).
- Click the first point to close the shape. Press **Enter** or **Escape**, or double-click, to
  finish an open path; **Backspace** takes back the last point.
- An open path of corners only becomes an ordinary line; anything with a curve, or closed,
  becomes a freeform shape you can fill, outline and give arrowheads (when it's open).
- Points snap like line ends do; hold ⌘ to place one without snapping.

The **Freeform** tool (N, under the Pen) draws with clicks and freehand drags:

- Click from point to point for straight lines between them.
- Press and drag to draw freehand: as you let go, the stretch you drew becomes a few smooth
  curves, within half a point of where the pointer went (or two pixels on the screen, zoomed out),
  so a hand's wobble goes. Sharp turns stay corners. Clicks and drags mix in one shape.
- Click the first point, or let go of a drag on it, to close the shape. **Enter**, **Escape** or a
  double-click finishes an open one. **Backspace** takes back the last point, or the whole last
  freehand stretch.
- What you draw is a freeform shape (straight clicks only, left open, an ordinary line), whose
  points and curves you can edit as below.

**Editing points:** double-click a freeform shape (or select it and press Enter, or **Edit points**
in its Style tab's Shape section) to see its points and their handles:

- Drag a point to move it, with its handles. Drag a handle to bend the curve: a smooth point's
  other handle turns to stay in line; hold **Option** to move one handle alone (a corner).
- Click the outline to add a point there (the curve stays as it is). Double-click a point to make
  a corner smooth, or a smooth point a corner. **Delete** removes the point you picked.
- **Escape** or **Enter**, or clicking away, finishes.

**Make editable shape** (a ready-made shape's Shape section, or right-click) turns a rectangle,
star, arrow or any other shape into a freeform shape of exactly the same outline, its corner
rounding and adjustments built in, so its points can be moved.

![A leaf drawn with the pen, its points being edited: a corner at each end and two smooth points with their handles](images/pen.png)

## Area fills

Fill the space that separate lines and shapes enclose: the parts of a Venn diagram, a region
between curves, a wedge outlined by lines.

![A Venn diagram whose three areas are filled](images/areafill.png)

Choose **Fill area** (F) in the tools on the left and click inside an enclosed space. mosaic
adds a fill that exactly covers it, behind the lines and shapes round it, and selects it so you
can choose its colour, or a gradient, in the Style tab.

- **It follows its lines.** Move a line, drag a corner or reshape a curve, and the fill reshapes
  with it. Dragging the fill, or nudging it with the arrow keys, moves its lines and shapes with
  it.
- Lines that look joined close an area, even with a hairline gap. A line's end within **3.5 pt**
  of another line counts as joined, too: nudge a line with the arrow keys, or drag an end a little
  off its corner, and the fill keeps going (with a short straight edge across the gap).
- A shape inside the area leaves a hole.
- **Fill reaches** (Style tab, Fill) sets where the fill stops against its lines: their middle
  (the default), their inner edge or their outer edge, as for a shape's fill. It shows in the gaps
  of dashed and dotted lines, or through see-through ones. A dashed line encloses an area just as
  a solid one does: the fill never leaks out through its gaps.
- If the lines no longer enclose the space (one is moved further away, or deleted), there's
  nothing to fill until they do again. Selected, the fill shows its last outline dashed, and the
  panel says so; join the gap again, or Undo, and it comes back. Deleting all of its lines and
  shapes deletes it too.
- **Make an ordinary shape** (Arrange tab or right-click) turns it into a plain shape of the area
  as it is, which stays put when the lines move. Copied on its own, without its lines, a fill
  becomes one of these.

## Combining shapes

The **Combine** tab's **Pathfinder** buttons make one freeform shape from the selected shapes:

- **Unite** joins them; **Intersect** keeps only where they all overlap; **Exclude** keeps where
  they don't overlap (where an odd number of them are).
- **Minus front** cuts the shapes on top out of the bottom one.

Curves stay true curves, so the result is as smooth as the shapes were and can be resized and
restyled like any shape. It takes the top shape's style (for Minus front, the bottom one's) and
its place in the stacking order. Text in the shapes isn't kept. An area fill can be combined once
it's an ordinary shape (**Make an ordinary shape** in its Arrange tab).

A freeform shape, these included, has **Round joins** in its Style tab's Shape settings: it rounds only
the corners that turn inwards, by the radius beside it in points. Its points stay where they are, so you
can still edit them, and unticking it makes the corners sharp again. Lines in it that aren't closed stay
as they are.

To keep the shapes as they are and only draw them joined, fuse their outlines instead.

## Fusing outlines

**Fuse outlines** draws lines, arrows, shapes and pictures' borders as one: a single outline runs round
them all, with no edges where they cross or touch. A box with arrows running into it becomes one silhouette.

![Two arrows and a box, three times: overlapping, fused in the box's look, and fused with round joins and the arrows' own colours, selected, with Fuse outlines ticked and the Fuse panel open in the properties](images/fuse.png)

- **Switch it on:** select the lines, arrows, shapes and pictures with a border and tick **Fuse outlines** in the
  properties panel, above its tabs. They become a group (a group you have already gets the same
  switch). It's in the right-click menu and command search (⌘/) too. Ticking it opens the **Fuse**
  panel, below the open tab's settings, and scrolls to it: everything else here is set there.
- **Switch it off:** untick it, and they overlap again with their own looks. Ungrouping them does
  the same.
- **Its look** is the top shape's: its line, as thick as it is there, and its fill. If that shape has
  no fill or no line, that part comes from the next one down that has it. A line or an arrow gives its
  own look only when none of the shapes has one to give. The Fuse panel names the objects whose look
  it is.
- **Line from** and **Fill from** use another object's instead. Each lists the group's objects, front
  first, and shows the one you point at on the page. The choice stays with that object when you reorder
  the group or add to it. If it leaves the group, the look is **Automatic** again, as above. A line can
  give its line, with its outline, but it has no fill to give.
- **Keep each line's colour** leaves lines and arrows in their own colours. Only colours change: the
  outline is the same as without it. A line's colour stops at the edge of a shape it runs into. Where
  two lines cross, the front one's colour is on top; where two of the same thickness end at one point,
  they meet along the middle of the angle; and a line that ends on a thicker one stops at its edge. With
  round joins, the rounded corner has the line's colour.
- **Keep each line's dashes:** each shape (or picture's border) keeps its own dashes along its part of the
  outline. A dashed box joined to a solid frame by lines, as in a hand-made zoom callout, stays dashed all
  round while the frame and the lines stay solid, and the lines come out of it as a callout's do. An outline
  round the line goes round each dash, as it does round the dashed shape on its own, and on round the solid
  parts and the lines as one. It's ticked by itself when you fuse objects whose lines are dashed differently,
  or change the dashes of one of them once they're fused (that shape alone changes); untick it and the whole
  outline has the dashes of the line round it, as fused groups made before it had, and it stays unticked.
  Lines and arrows keep their own dashes either way. **Dashes**, under it, says where they go:
  - **As they were** (to start): each dash just where it is when the shape is on its own. A line that meets
    the shape starts at its edge, whether it lands on a dash or between two.
  - **Spaced to the joins:** laid out again, with a dash centred where each line leaves the shape and the
    rest even between.
- **Keep each shape's line:** each shape (or picture's border) keeps its own line colour, transparency and
  width along its part of the outline, so you can give one box a different line once they're fused. Where
  two parts meet, the one in front goes over; a shape with no line has the outline's line there. An outline
  round the line goes round each part as wide as it is. Lines and arrows join it as before (**Keep each
  line's colour** keeps theirs).
- **Keep each shape's fill:** each shape keeps its own fill inside the outline; where shapes overlap, the one
  in front shows, as when they're apart, and an empty one stays open.
  Both are ticked by themselves when you change one shape's line colour, width or transparency (or its
  fill) once they're fused, and they differ; untick one and the outline has one object's line (or fill)
  again, and it stays unticked. Selecting the whole group and changing its line or fill gives every shape
  that look, so they all match again.
- **Leave out lines:** any part of the line round them can be left out, as for a callout's outlines. Each shape
  (and bordered picture) in the group is listed, with:
  - **Sides drawn:** a button for each side, as it is on the page (a turned shape's sides are the ones you
    see). Click one to leave that side out, and again to draw it. A side partly left out shows half pressed;
    a click draws all of it.
  - **Open between the lines**, for a shape that two lines from the same thing come to (a zoom box's
    connectors coming to the frame), or that only two lines come to (a flare's, from the two ends of what
    it starts at): leaves out the part of its line between where they come, so the outline opens into the
    lines. A line that stops short of it, as one drawn to a rounded box's corner does, is carried on to it.
  - **Choose on the page** shows every part: each side and corner, split where lines join. Click one to
    leave it out, or a dotted one to draw it again. Press Escape, or click away, when you're done.
  - **Show all lines** draws it all again.

  Where a part is left out, the line and its outline stop there, closed off with the line's own ends, or run
  on into a line that joins there. A line that runs along the part left out keeps its whole outline. Fills stay as they are. What's left out stays left out as the objects move,
  turn and change size, and it's the same in every export. A line attached to the fused outline stays where it
  is, a part left out included.
- **Shapes with no fill stay open.** Fuse an empty frame with a filled box and only the box is filled. Lines
  and shapes inside an empty one are drawn whole, with their own dashes; only a filled shape or a picture hides
  what's inside it.
- **A picture with a border** fuses as a shape with no fill would: its frame (or the shape it's cropped to)
  with its border as its line, and the border's outline as its outline. One line runs round the photo and
  what it's fused with, with no border line where they meet, and it goes over the photo, as the border did.
  The picture itself stays where it is in the group, drawn as it is. Nothing is filled over the photo,
  except where a filled shape or a line in front of it covers it anyway; a box behind it stays behind it.
  Its border can give the outline its line through **Line from** (Automatic takes it when the picture is
  the top shape with a line). Title tabs on the picture go with its border. A picture with no border is
  drawn as it is, as before, and unticking Fuse outlines gives the picture its own border back.
- **Lines stay solid when no shape has a fill.** An arrow fused with an empty box runs into the box's
  line. It takes that line's colour (unless lines keep their own), and keeps its own thickness, dashes and head. If it
  runs on inside the box, that part is drawn too. With a filled box, the arrow becomes part of its inside instead, filled and outlined like it.
- **Lines with an outline** join a shape whose line has an outline too as lines, filled or not: the callout
  lines of an inset run into its frame, with one outline round them all. (If the shape has a fill, a line
  in that colour, or a plain one, runs into its inside instead, unless it's the colour of the shape's line.)
- **An area fill** between lines you fuse comes into the group with them. It keeps its own colour, under the
  lines, and takes no line away: every line round it is drawn. To open a frame onto it, leave out that part with
  **Leave out lines** (Open between the lines, a side, or Choose on the page); the fill still fills the same area.
- **Fuse a fused group again** with more objects and you get what you'd get by fusing them all at once.
  Untick it and the groups you had are fused as before.
- **Round joins** rounds the inward corners where the objects meet, by the radius
  beside it in points (2 to start, then the last one you used). Untick it and they're sharp again. The
  objects' own corners stay as they are, arrowheads included, and objects that don't touch aren't
  joined. An open space between two objects fills in where it's narrower than twice the radius; a gap
  they enclose always stays, with smaller corners if it's too small for the radius.
- **Give other groups the same look:** **Copy look** copies the group's line and fill, its lines' look,
  and whether they keep their colours and dashes and have round joins. Select another group and press **Paste look**
  in its Fuse panel, or **Paint look** and click the group on the page. Copy style and Paste style
  (⌘⇧C, ⌘⇧V) do the same, and copying a group that isn't fused stops the fusing. The other group's lines
  keep their thickness, dashes and heads, and its Line from and Fill from go back to Automatic.
- **Make permanent** replaces the group with ordinary objects that look exactly the same: one freeform
  shape, or a few in a group if there's text, an outlined line, or more than one colour. A picture whose
  border was fused loses its border, and the line that went over it is a freeform over it. Pictures with
  no border and other things that don't fuse stay as they were. Undo brings the live group back. It's in the
  right-click menu and command search too.
- **The objects stay separate.** The group goes where it covers least of what was between its
  objects: a frame behind some panels stays behind them. Double-click the group to move, resize or
  change one, and the
  outline follows as you drag. Text in the shapes stays on top. The group moves, resizes, turns and
  flips like any other, its outline and any gradient with it.
- **What takes part:** lines and arrows with their heads and ends, shapes, and those in groups
  inside the group, and pictures' borders. A dashed line joins as its dashes. Pictures without a border, text
  boxes, scale bars, brackets, symbols and clipping masks in the group are drawn as they are.

Every export and copy has the same outline, with its curves. In PowerPoint it's one freeform shape; where
outlined lines join an outlined frame it's a group of them: the fill, the outline and the line.

## Callouts

A callout joins something on the page to what explains it or shows more of it. It's one object, and it follows
what it joins. There are four kinds, all from **Callout** on the Figure tab and **▾** beside it:

| To… | Use |
|---|---|
| show more of one thing in a panel or several | [Flaring lines to a frame](#flaring-lines-to-a-frame) (C) |
| show part of a picture larger | [Zoom with enlarged copy](#zoom-callouts) |
| join part of a picture to a frame for something else | [Zoom box or circle and lines](#zoom-callouts) |
| name something | [Leader line to a label](#leader-lines) (⇧C) |
| group several things, or mark a stretch of one | [Bracket or brace](#brackets-and-braces) |

One kind can become another at any time: choose it under **Kind**, at the top of the Callout panel. It goes from and to the same places
and keeps its looks.

### Flaring lines to a frame

Two lines flare from one thing to a frame round others, with a fade between them.

![A growth curve with a callout from one point on it to a frame round two more plots, opened towards the point, selected, with the Callout panel in the properties](images/callout.png)

**Draw one.** Choose **Callout** (C) in the tools on the left, press on what it starts from, and let go
on the panel it goes to. (Or click one, then the other.) An outline shows what you'd get as you go.

- **Where it starts:** a press on a picture starts from that point of it, so it can come from one dot
  on a plot. Press near the picture's edge, or hold **Option** (Alt on Windows), to start from the
  whole picture. Anything else, such as a bracket or a photo's label, is taken whole. Select several
  things first (two ticks, say) and press on one of them to start from all of them. Hold **⌘** (Ctrl) to
  start from that place on the page instead.
- **Where it goes:** let go on a panel and the frame goes round it, and round a letter attached to it. Select
  several panels first and it goes round them all. Let go on an empty frame and that becomes the
  callout's, as it looks. Let go on the empty page and you get an empty frame there. A bracket or a
  line gets no frame: the lines run right up to it.
- **From an area of a picture:** **▾** beside **Callout** on the Figure tab has the [zooms](#zoom-callouts), which
  start with a box or a circle that you drag on the picture.
- **To a label:** **⇧C** (Shift+C) draws a [leader line](#leader-lines) instead: one line from a place to its label.
- **From a bracket:** **Bracket or brace** in the same menu draws a [bracket or curly brace](#brackets-and-braces) along what you
  drag beside, with words, a line or flaring lines from its tip if you want them.
- **From what's selected:** select what it starts from and its panels, and choose **Make callout**
  (Figure tab, the right-click menu, or command search). It goes from the smallest to the rest. With a text box and
  one other object selected, it's a leader line from the object to the text.

A new callout looks like the last one you made or changed. The first is plain: thin black lines, a
closed frame and a grey fade.

![Four callouts with flaring lines: plain, from a square to a frame round two panels; with a bend, a double line and an open frame; dashed, from two ticks; and to a bracket, with no frame](images/calloutlooks.png)

### Zoom callouts

A zoom marks an area of a picture with a box or a circle, and joins it to a larger frame with two lines
along the outside of both. The frame shows that area enlarged, or it's empty, for a drawing or a closer picture you put
in it, or it goes round a panel you already have.

**To show an area enlarged:** on the Figure tab, press **▾** beside **Callout**, point at **Zoom with enlarged copy** and choose
**Box**, **Rounded box**, **Circle** or **Ellipse**. Drag round the area on the picture. That's all: the area is shown enlarged
beside the picture, joined to it by the two lines.

![A dose-response plot with its steep part boxed and shown enlarged beside it](images/zoominset.png)

- **It's the picture's own PDF or SVG**, so it stays sharp in every export, and it's never stretched. When the picture is moved,
  resized, cropped or replaced, or its file changes, the copy keeps showing the same part of it.
- **To show another area,** drag the area's round handle or its outline. Drag its corners to resize it.
- **To enlarge it more or less,** drag the frame's handles, or type **Enlarged** (3 is three times as large as on the picture)
  or **Frame width** in the Callout panel, under Frame. Drag the callout itself to place it.
- **Shapes:** **Area** changes the area's shape, and the frame's with it. Under **Shape** the frame can have one of its own, such as
  a circle on the picture with a rectangular frame.
- **Lines and colours** are set under Lines. The first one is Okabe-Ito orange, which shows on dark images and white pages
  alike, and a new one looks like the last enlarged one. Untick **Show the lines** for the area and its enlarged copy with nothing
  joining them.
- **A scale bar** works on the enlarged copy: with the callout selected, click **Scale bar** and drag across the copy. The bar moves
  and grows with it.

![A dose-response plot's steep part circled and shown enlarged in a circle](images/zoomshapes.png)

**For an empty frame, or a panel you have:**

![Three zooms: a circle joined to an empty circle; a box joined to a frame round a panel; and a rounded box whose frame lies over its corner](images/calloutzooms.png)

1. On the Figure tab, press **▾** beside **Callout** and choose **Zoom box and lines**, **Zoom circle and
   lines**, or the rounded box or the ellipse.
2. Drag round the area on the picture. A circle stays round. On the empty page, it marks that place on the page.
3. Click where the frame goes. On the empty page, or on the same picture, you get an empty frame of the area's
   shape. Click a panel and the frame goes round that instead, and follows it. You can also drag to draw the
   frame, or press **Enter** to put it beside the picture.

- **The lines are exact.** They touch circles, ellipses and rounded corners without crossing into them, and
  go from corner to corner between boxes, whichever way the frame lies and however either is turned. Where
  the frame overlaps the area, they run along the outside of both.
- **Move the area** by its round handle or its outline, and resize it by its corners. It keeps its place on the
  picture as that moves, is resized or is cropped. Drag it onto another picture and it marks that one.
- **An empty frame has the area's shape** until you choose it another under **Shape**, or type its corners.
- **Show enlarged copy** (in the Callout panel, under Frame) fills an empty frame with the area, enlarged, or empties it
  again. It's there for an area of one picture, while the frame isn't following panels.
- **Area**, in the panel, changes the shape of the mark by itself, and **Line of its own** under it lets its line differ from the
  others.

![A growth curve with a circle on it joined to a larger circle that shows the area enlarged, selected, with the Callout panel in the properties](images/calloutzoom.png)

#### Zoom insets in older figures

Figures made before 23 December 2026 can have zoom insets: a box on a picture, the area enlarged beside it, and two lines, each an
object of its own. They look and work as they did. Drag or resize the box and the inset follows. **Zoom shape**, **Corner
rounding** and **Same shape** are in the Zoom inset section of the box's panel (Arrange tab) and the inset's (Picture tab).

**Convert to callout**, in the same section and the right-click menu, makes the box, the lines and the inset one zoom callout that
looks the same, with everything the Callout panel can change. The picture can't be turned or mirrored for this. Undo gives you
the zoom inset back.

### Leader lines

A leader line goes from a place to its label. The first one is a white curved arrow with a black outline, which shows
on light and dark pictures alike. After that, each looks like the last one you made or changed.

![Four leader lines on a drawing of a plant: a white curved arrow with a black outline, a thin black elbow with a dot, a straight arrow, and a curved line with an outline round what it points at](images/leaderlooks.png)

1. Press **⇧C** (Shift+C), or choose **Leader line to a label** from **▾** beside **Callout** on the Figure tab.
2. Drag from the place it points at to where the label goes. (Or click one, then the other.) On a picture or a line,
   it points at the spot you press on. Anything else is pointed at as a whole, with the line ending at its edge; hold **⌘**
   (Ctrl on Windows) to point at the exact place instead.
3. Let go on the page, or on the same picture, and a text box is there to type in. Let go on a text box or another
   object, and the line goes to that. Hold **⌘** to get a new label whatever is there. Click away without typing for a line
   with no label.

- **It keeps up.** Move, turn or resize the label or what the line points at, and the line follows. It leaves the
  side of the label that faces the point, a small gap from the letters, and never runs over them. Text you add grows
  away from the line.
- **Curve it** with the diamond on the line: further out for a stronger curve, along the line to lean it, and across it to curve
  the other way. On an elbow, the diamond moves the corner. It pulls onto 30°, 45°, 60° and 90°; hold **⌘** for any other angle.
- **Choose where it leaves the label** with the diamond at its end, anywhere round the label. Hold **⌘** to put it over the label, such as
  beside the shorter of two lines of text. Drag it right off to send the line to something else. Double-click a diamond to put
  it back.
- **Its label** is part of it, so the two move, copy and delete together. Double-click the label to type. Untick **Label moves with
  the line** in the Callout panel to make it an object of its own, which the line still follows.
- **The Callout panel** also has the line's shape, curve or elbow angle; an arrowhead, a dot or nothing **At the point** and
  **At the label**; the gap at each end; and the line's colour, width, dashes and **Double line**. **Leaves from** takes the
  middle of a side or the nearest place on it.
- **Match leaders** gives every other leader line on the page this one's look. Their words and what they point at stay.
- **Arrows you drew yourself** become leader lines with **Make callout**: straight, elbow or curved, lines and arcs. They stay just where they
  are, and from then on they follow the label and the place they join. Text beside the whole of an arrow, rather than at its
  tail, isn't taken as its label.
- **Change the kind** at the top of the panel to flaring lines or a zoom, and back. Those frame the label, which becomes an object
  of its own. An arrowhead is kept for when it's a leader again.

![A growth curve with a white curved arrow from its label to a point on the curve, selected, with the Callout panel in the properties](images/leader.png)

### Brackets and braces

A bracket or curly brace says that some things belong together: rows of samples, part of an axis, one side of a picture. The
first one is a thin black square bracket by itself. After that, each looks like the last one you made or changed.

![Four callouts with brackets: two under the bars of a chart with words below them, a brace beside two boxes with a line to a third, a round bracket on each of two boxes with a line between, and a bracket whose lines flare out to a frame round two panels](images/bracketlooks.png)

1. Choose **Bracket or brace** from **▾** beside **Callout** on the Figure tab.
2. Drag along what it spans, from one end to the other. Beside a row of objects it takes in all of them; on a picture, the stretch you
   drag; elsewhere, a place on the page. Its ends pull onto edges and onto the ticks of a plot's axes, and a nearly level drag comes out level. Hold **⌘** (Ctrl on
   Windows) for exactly where you drag, on nothing. Or click an object for a whole side of it.
3. Click the side it goes on, or click a panel for it to open towards. **Enter** puts it where there's more room.

- **It keeps up.** Move, turn or resize what it spans, and it spans that still. With a panel to open towards, it changes
  sides when the panel moves round to another; choose a **Side** in the Callout panel to stop that.
- **Drag its two ends** (the squares) to span more or less. The diamond is its tip: drag it along the bracket to move the tip,
  or outwards for a deeper bracket. Double-click a square for the whole side again, or the diamond for the
  middle. The dot moves the bracket to something else.
- **The Callout panel** has the shape (**Square**, **Round** or **Curly brace**), side, depth, the gap to what it spans, where the tip is, and
  how round its corners or curves are.
- **From the tip:** **Nothing**; **A line**, straight, curved or with an elbow, to its label, an object or a place; or
  **Lines to a frame**, which flare out to a frame round panels as any callout's do. Those start from the bracket's two ends, or
  from its tip if you untick **From the ends of the bracket**.
- **Is on** chooses where the bracket goes when it has a panel to go to: on **What it spans**, on **What it goes to**, or one on **Both ends**.
- **Label** adds words at the tip, which go with the bracket. Drag them anywhere; **Put the label back** undoes that. Untick it, and the
  words are an object of their own.
- **Match brackets** gives every other bracket callout on the page this one's look. What they span, and their words, stay.
- **Brackets you drew yourself** become callouts with **Make callout**, square or curly, turned or flipped, in just the same place. A line from
  its tip and words at its tip come with it if you select them too. Words in a box of their own stay in that, and go with the
  bracket as its label.
- **Change the kind** at the top of the panel, and back. As a leader line, it points at the middle of what the bracket spanned. As flaring
  lines, it starts there.

[Significance brackets](#significance-brackets), over the bars of a chart, are something else, and stay as they are.

![Rows of coloured bars with a curly brace beside three of them, labelled Same clone, selected, with the Callout panel in the properties](images/bracket.png)

### Leaving out parts of the outlines

Any part of a callout's frame, and of the outline round what it starts from, can be left out: a whole side, a corner, a
stretch of a side, or the part between the two lines.

![Four callouts with parts left out: one open into its lines at both ends; one without the far side of the box it starts from; one whose frame has no far side; and a circle open into its zoom](images/calloutparts.png)

- **Open between the lines**, under Starts from and under Frame, leaves out the part between the two lines at that end, so
  that the outline and the lines are one.
- **Sides drawn** has a button for each side. Click one to leave that side out, and again to draw it.
- **Choose on the page** shows every part of both outlines. Click one to leave it out, or a dotted one to draw it again. The
  parts stop at the corners and where the lines land. Drag a round dot to move where a line stops along a side. Press Escape,
  or click away, when you're done.
- **Show all lines** draws the whole outline again.

![A growth curve joined to a frame round two plots, its parts being chosen on the page: the left side of the outline round the curve and the frame's side between the lines are dotted, left out, and the frame's right side is lit up under the pointer](images/calloutcut.png)

What's left out stays left out as things move, turn and change size. Fills and fades stay whole, and dashes run evenly along
what's drawn. To have a picture's or panel's own outline open like this, turn its border off and set **Mark** to **Outline**:
the callout draws the outline, and any part of that can be left out.

### Changing a callout

**It follows.** Move, turn or resize what it starts from and the lines go with it. A point on a picture
stays on that point when the picture is resized or cropped. The frame stays round its panels as they
move or change size, until you move or resize the frame yourself. Then it stays where you put it. To have it
follow again, tick **Follow what's in it**, which puts it back round its panels, or press **Frame what's
inside**, which keeps the frame where it is and follows everything in it from now on.

**Its handles** on the page:

- The round one is where it starts. Drag it to another point, or onto another object.
- The diamonds are where the lines leave, bend and land. Pale ones are where mosaic put them. Drag one
  to choose the place yourself, and double-click it to give it back.
- A zoom's area has four small squares too, which resize it.
- The squares round the frame resize it, and the round one above turns it. Drag the callout itself to move the
  frame.

**The Callout panel**, below the properties' tabs, has the rest:

- **Starts from:** all of the object or a point, box or circle on it; a **Mark** there (a dot or a
  ring on a point; an outline, a bracket or ticks round anything else); a **Gap** before the lines; and
  **Swap ends**. With an outline there, which parts of it are [drawn](#leaving-out-parts-of-the-outlines).
- **Frame:** shown or not, its margin, corners and shape, and which parts of it are
  [drawn](#leaving-out-parts-of-the-outlines). Opened between the lines, the lines and the rest of the frame are one line, so
  dashes run evenly all the way round. **Fill** puts a colour behind the panels. **Line of its own** lets the frame's line differ
  from the others.
- **Lines:** shown or not; straight, with a bend, or curved; to the side that faces or to the outside edges; where
  each one leaves and lands; colour, width and dashes; **Line ends** (round, flat or square) and **Line corners**. **Double
  line** adds an edge along both sides, black or white to stand out from the line, or the **Edge colour** you choose.
- **Between the lines:** nothing, a fade or a plain colour. **Darkest** says at which end, and **Fades to** whether the other
  end is clear or a colour.
- **Fuse outlines** and **Round joins** decide how the lines meet the frame, as in the [Fuse
  panel](#fusing-outlines).

**Match** gives every other callout of its kind on the page this one's look. What they join, their words and the parts
left out stay.

**In front and behind.** The callout goes just in front of what it starts from, so its lines show over a
picture, and behind anything already in front of that. To have a point on a plot cover the callout's tip, choose **Lies:
Behind it** under Starts from. The frame's fill always goes behind the panels it
frames, even when the callout is in front of them, so it never hides them. Change the order as for any
object.

**A callout you drew yourself**, from lines and a frame, can become one of these. Select its pieces and
choose **Make callout**. It looks the same and takes the pieces' place, and from then on it follows what it joins. Two circles or boxes joined by two lines become a zoom, with
its lines moved to where they touch exactly. White shapes that hide part of an outline become [parts left
out](#leaving-out-parts-of-the-outlines), if you select them too. An area fill between the pieces goes on following them. mosaic never does this without being asked.

**Taking it apart:** **Ungroup** gives you ordinary objects that look the same. The lines and frame stay
fused, so nothing shifts. A leader line becomes an arrow and a text box, and a bracket is a shape again, with its line and words beside it. **Make permanent** merges the lines and the frame into one shape.

Everything else works as for other objects: copy a callout with what it joins and the copy joins the copies;
**Copy style** and **Paste style** give one callout another's look. In PowerPoint it arrives as shapes
you can edit.

## Title tabs

A title tab is a small tab with words in it on the edge of a frame, such as "Wildtype" on the frame round a photo. The
frame's line runs round both as one, and the tab stays where it is on the frame as that moves, turns or changes size.

![Two plots in a frame with a title tab on its top edge, which is in hand: small squares and yellow diamonds round it on the page, and its settings in the properties](images/titletab.png)

**Make one.** Select what it's for, then choose **Title tab** (in **▾** beside **Callout** on the Figure tab, in the
right-click menu, or by command search), or tick **Title tab** in the properties, and type its words.

- On a **rectangle, rounded rectangle or ellipse**, or a **callout's frame**, the tab goes on its edge.
- On a **picture**, the tab goes on its border. A picture without a border gets a thin one, which goes again
  with its last tab.
- With **several objects** or a group selected, a frame is made round them with a tab on it. The frame follows them, with the
  **Room inside** you set, until you move it by hand.
- With **several frames** selected, each gets a tab.

A new tab looks like the last one you made or changed. It goes in the middle of the top, or beside what's there already: it
keeps clear of other tabs and of a panel's letter. If you delete all its words, the tab goes too.

![Eight frames with title tabs: joined to a double line, tinted, with round joins and no line between, across the edge, inside, on the left side, a row of three, and one with a line of its own](images/tablooks.png)

**On the page.** Click a tab to take it in hand. The frame stays selected, and what you do next is for the tab:

| Do this | To |
|---|---|
| drag it | move it along its side, and past a corner onto the next side, its words turned to suit. It snaps to the ends and the middle of the side, and to the other tabs |
| drag it past others in a row | change their order |
| drag it off the frame | make it an ordinary text box |
| hold **Option** (Alt) and drag it | make another one like it |
| press the arrow keys | move it 1 pt along its side: with **Shift** 10 pt, with **Option** (Alt) 0.1 pt |
| press **⌘** (Ctrl) and the arrow keys | move its words in it 0.1 pt, the way the arrow points: with **Shift** 1 pt |
| zoomed in, drag the dot on its words | move its words in it. Double-click the dot to put them back |
| double-click it, or press **Enter** | type in it. It grows and shrinks with its words. **Escape** finishes |
| drag the squares at its ends, or on its outer edge | leave more or less room round its words |
| drag the diamond on its inner edge | set how far it goes across the frame's edge, or the gap between them |
| drag the diamond at its corner | make its corners rounder or sharper |
| double-click a square, a diamond or the dot | put that back as it was at first |
| press **Delete** | delete that tab only |
| press **Tab** | go to the frame's next tab |

Hold **⌘** (Ctrl) as you drag to stop it snapping, or turn **Snap** off. **Escape** puts it back where it was. Each drag is
one step to undo. The dot on its words shows when the tab is big enough on screen to leave room round it (about 200%
zoom for 6 pt words); dragged near where the words would be with no shift, it snaps there.

**The Tab panel** has the same settings and the rest:

- **Words**, their size and colour. The Text tab and the ribbon have everything else a text box has, such as italic and
  subscript, and work on part of the words too.
- **Place:** the side; whether it sits outside, across the edge or inside; how far along; how far it keeps **clear of corners**;
  a gap; and on the left or right side, which way the words read.
- **Size:** the room beside, above and below the words, and the corners, which can be **as the frame's**.
- **Words in it:** **Left**, **Centre** or **Right**, and **Top**, **Middle** or **Bottom**: where the words go when the
  tab is wider or taller than they need (a row **all as wide as the widest**, or room you've dragged). **Line up by**
  is **Capitals** for tabs, so "Wildtype" and "Clone" share a baseline and look centred whatever hangs below; **Ink**
  and **Line box** are there too (see [Text](#text-and-panel-labels)). **Shift right** and **Shift up** nudge the words
  from there in points, without changing the tab's size. On a tab on the left or right side, right and up are as the
  words read, so along the tab. Match tabs, Copy style and the next tab you make carry all of these, but not the
  words.
- **Look:** **One outline with the frame** is what joins them. Clear it for a tab that lies over the frame as a box of its own, with
  the frame's line or its own. **Line between** is the frame's edge drawn on under the tab: clear it and the tab opens into the
  frame. **Round joins** rounds the two corners where they meet. The **Fill** is the frame's, a tint of the frame's line, a
  colour of its own, or none.
- **Spacing**, with several tabs on a side: each where it's put, **evenly along the side**, or **next to one another**, and **all as
  wide as the widest** if you like.

**Several alike.** **Match tabs** gives every other tab on the page this one's look; each keeps its words, its place and a
fill colour of its own. **Copy style** and **Paste style** do the same for the ones you choose, and a tab copied and pasted onto
another selected frame goes on the same place there.

**A tab you drew yourself**, a small box on a frame's edge with words in it or over it, can become one of these. Select the frame, the
box and the words (or a group of them, fused or not) and choose **Make title tab**. mosaic does it only where the live one
looks the same, and only when you ask. A text box on a frame's edge works too, and gets the look of your last tab.

**Taking it apart:** **Release tab** makes the tab an ordinary box or text box where it is. Clear **Title tab** and they all go,
leaving the frame as it was. **Ungroup** gives you the outline and the tabs as ordinary shapes that look the same.

Everything goes by the frame itself: aligning, sizes and [grid layouts](#align-and-distribute) line up the frames, and a grid
leaves its gap between the tabs. A line's end attached to the frame stops at the tab if there's one there. In PowerPoint a
frame with tabs is a group of shapes with its words as text. In a mosaic from before title tabs it's a group too: it looks the same, but
the tabs don't follow the frame there.

Tabs made before 24 December 2026 sat their words by the line box with a little lift. When their figure opens they go by
the capitals instead, with the same room above as below; the tab keeps its size and only the words move, by a few
hundredths of a point to about a quarter of a point. A mosaic from before then shows any words by the line box without
their shift.

## Dashes

Choose a dash in the **Line** section (round dot, short dash, dash, dash-dot, long dash…).

**Dash spacing** sets how close the dashes or dots are: their gaps as a percentage of the
style's. 100% is the style as it is, 50% twice as dense, 200% half as dense; the dashes and dots
keep their length. Like the styles themselves, it scales with the line's width. PowerPoint gets it
as a custom dash.

mosaic puts a dash (or a dot) **on every corner**, bend and line end, rounded corners
included, and spaces the dashes evenly between them. Untick **Even dashes** for PowerPoint's
spacing, which runs the pattern on regardless of corners, e.g. to match an existing figure.
Dashed lines from PowerPoint decks get even dashes too.

## Connecting lines to objects

Drop either end of a line or arrow on a **connection point** to attach it. The end then follows
the object when it moves, resizes or rotates.

- **Connection points** show as small circles while you draw a line or drag its end near an
  object:
  - the object's own corners and the middles of its sides (triangle tips, star points, the
    middle of a rounded corner);
  - 8 points round an ellipse;
  - a picture's or text box's corners and side middles;
  - a line's ends and middle;
  - a [fused group](#fusing-outlines)'s outline: its corners, the ones where its objects meet too, the
    middles of its sides, and points round its curves;
  - on dashed or dotted outlines, both ends and the middle of every dash.

  Area fills have none: a fill takes its shape from its lines, so an end let go where they meet
  attaches to a line there. (An end attached to a fill in an older figure is let go where it is.)
- **Which point an end takes:** the corners, side middles, a circle's 8 points and ends come
  first. A dash's points count only where none of those is in reach, so an end dropped near a
  dashed shape's corner takes the corner, not a dash beside it. Where a shape's point and another
  line's end are in the same spot, an end attaches to the shape, so two lines meeting at a corner
  each hang on the shape, and moving one never carries the other along.
- **An end on a dash** stays with that place on the outline: when the dashes change (another
  dash style, line width or spacing, or a resize that refits them) it moves to the dash point
  nearest where it was, and if the outline becomes solid, to the nearest corner or side middle.
- **An end on a fused outline** stays on it as the group moves, turns, resizes or flips, as you change
  the objects in it, and as you switch Round joins on or change its radius. Switch Fuse outlines off,
  or ungroup it, and the end goes to the nearest point of the objects themselves; switch it on again
  and the end is back where it was. Make permanent, and it's on the nearest point of the shape that
  takes the group's place. To attach an end to one object in the group rather than to the
  outline, double-click the group first, and drop the end on that object's own points. An end the
  group itself depends on (one of its lines is attached to that line) can't attach to its outline.
- An attached end is a **green** dot. The arrow's Arrange tab lists what each end is attached to,
  with **Detach** buttons.
- Hold **⌘** while dropping an end to leave it unattached. Moving the line on its own (dragging
  it, arrow keys, align) lets go of both ends; moving it together with its objects keeps them.
- Copying a line and its objects together keeps the copies attached to each other.

![An attached arrow, with its Connections](images/annotated.png)

**Elbow connectors:** set a line's **Route** to **Elbow** (its Arrange tab's Connections section,
or right-click → **Elbow connector**) and it runs in level and upright stretches:

- An end attached to an object leaves or reaches it square to that side: from a right side to a
  left side it goes across, up or down, and across again; from a side to a top or bottom, it
  turns once.
- It keeps its shape as the objects move. Drag the handle on its middle stretch to move that
  stretch along.
- **Straight** (the same list, or the menu again) makes it a straight line between its ends.

![Three steps joined by elbow arrows; the second arrow selected, with the handle on its middle stretch](images/elbow.png)

## Moving, sizing and arranging

- **Select:** click. Tab and Shift+Tab step through objects.
- **What a click picks:** a shape by what's drawn of it: inside its fill, or on its line, so a
  circle isn't picked at the corners of the box around it. A shape with no fill, or a fully clear
  one, is picked only by its line or its text; a click inside it reaches what's underneath, and a
  drag there starts a selection box. Once it's selected, you can drag it from inside, while a
  click there without dragging picks what's underneath. Text boxes, pictures and lines are picked
  anywhere they show.
- **Select several:** ⌘-click (Ctrl-click) or Shift-click another object to add it, or one
  that's selected to take it away. ⌘-drag (Ctrl-drag) an object to add it and move the whole
  selection, without snapping. Or drag on empty page: the box selects everything wholly inside
  it. Hold ⌘ or Shift to add to what's selected, and Option (Alt) to take everything the box
  touches; its edge turns solid while Option is held.
- **Select same:** right-click an object and point at **Select same** (on a Mac, also
  Edit ▸ Select Same) to select every object with the same fill colour, line colour, line
  width, fill and line, font, font size, text colour or kind of object, such as every text box,
  every rectangle, every arrow or every copy of a symbol. With several objects selected, it
  matches any of them; an object with no fill matches others with no fill. It looks at the
  page's objects, or the parts of the group you're working inside, and leaves out locked and
  hidden objects.

  ![Label a right-clicked, with Select same open beside the menu, on Font size](images/selectsame.png)
- **Move:** drag, or arrow keys: one step per press, 10 steps with Shift, a tenth of a step with
  Option (Alt). The step follows the zoom: a round amount in your units (0.01, 0.02, 0.05, 0.1…)
  that's smaller when you zoom in and bigger when you zoom out, so a press moves about the same
  distance on screen. In centimetres it's 0.05 cm at 100%, 0.01 cm at 400% and 0.2 cm at 25%.
  The status bar shows the step (**Arrows 0.05 cm**); click it for a fixed 1 pt at every zoom,
  and again to follow the zoom (also View ▸ Arrow Keys Follow the Zoom). Option-drag (Alt-drag)
  makes a copy.
- **Duplicate (⌘D)** puts the copy 10 pt down and right. Move the copy where you want it, then
  Duplicate again: the next copy goes at that same offset. Keep pressing ⌘D
  for a row of evenly spaced copies.
- **Transform again (⌘⇧D)** repeats your last move, resize or turn on whatever
  is selected: a drag, arrow-key nudges, or numbers typed at the top of the properties panel. If the last move was
  an Option-drag (Alt-drag) copy, it makes another copy the same distance on.
- **Resize:** drag a handle. Corners keep a picture's proportions (Shift does the opposite).
  Option (Alt) resizes from the centre. Option+Shift+arrows change the size by one step.
- **Resize a group or several objects together:** a selected group, or several selected objects,
  have eight handles round their outline as a whole. A corner keeps their proportions (Shift
  lets go); a side handle stretches everything one way, pictures included. Option (Alt) resizes
  from the centre, and Escape during the drag puts them back. Text sizes and line widths stay as
  they are, so 5 pt text stays 5 pt; to scale them too, turn on **Scale text and lines** (the
  small button beside **Width** and **Height** in the Arrange tab's Match size group, the box
  under Width and Height in the properties panel, View ▸ Scale Text and Lines with Groups, or
  Settings). With it on, text and lines grow or shrink with the objects, as if they were a
  picture. A turned group resizes along its own sides, not the page's.
- **Rotate:** drag the round handle above the object. With snapping on, it clicks onto 0°, 45°,
  90°, 135° and so on when it comes within 4° of one, and turns freely in between; the angle shows
  beside the pointer, with a dashed guide when it's on one of those. Hold ⌘ (Ctrl) to turn freely
  for one drag, or Shift to keep to 15° steps. Escape during the drag puts it back.
- **Rotate a group or several objects together:** they have a round handle too, above their
  outline. Everything goes round the middle of the outline (or the pivot, below) and turns by as much, so they keep their
  places beside each other; snapping, ⌘, Shift and Escape work as for one object. A group remembers
  its angle: its outline and handles stay along its own sides, and **Rotation** in the properties
  panel shows the angle; type 0 there and it's level again. (Ungroup it and group it again to
  count from 0 where it is.) Several selected objects have no angle of their own as a whole: the
  number beside the pointer is how far they've turned in this drag, and their outline is level
  again once you let go. Locked objects stay put; a grid layout's parts turn in their cells.
- **Reset angle**, the button in the Rotation box, turns a group back to 0° about its pivot. It's in
  the right-click menu under **Rotate and flip** and in command search too, and grey when the group
  is level.
- **The pivot** is the point a group turns about: the ringed cross in its middle. Drag it anywhere, on
  the group or off it, and the round handle, a typed Rotation, Rotate 90°, Reset angle and Transform
  Again all turn the group about that point.

  ![A group turned 25° about the middle of its left side, where its pivot is](images/pivot.png)

  - With snapping on, it clicks onto the outline's corners, the middles of its sides and its middle.
    Hold ⌘ (Ctrl) to put it anywhere for one drag. Escape during the drag puts it back.
  - Double-click it to put it back in the middle.
  - A group keeps its pivot: it moves, turns, resizes and flips with the group, and is saved and
    copied with it. Several selected objects have one too, but only until you select something else.
  - Flips still mirror a group about its middle, wherever the pivot is.
  - A pivot in the middle of a group that's small on the screen isn't shown, so it doesn't get in the
    way; zoom in for it. Grid layouts have none, as they stay level.
- **Exact values:** X, Y, Width and Height at the top of the properties panel, whatever tab is
  open. They follow a drag as it happens; type a number and press Enter to set it. They're in
  centimetres (change the unit in Settings). A group's are its outline's (a turned group's along
  its own sides, as a turned shape's are): typing its width or
  height scales everything in it from its top-left corner, keeping its proportions (text sizes
  and line widths stay as they are unless **Scale text and lines** is ticked). Several selected
  objects show their outline's X, Y, Width and Height the same way: X and Y move them together,
  Width and Height resize them together. **Rotation** (degrees, clockwise) is there too, with buttons
  to rotate 90° and flip (below). A group remembers how far it has turned as a whole: type an angle and everything in it
  turns together about its pivot, which is its middle until you drag it. With several objects selected, Rotation shows the angle they
  share and turns them all together; when their angles differ it's blank, and a typed number
  turns them all by that much. Locked objects stay put.
- **A line's angle:** a selected line has **Angle** at the top of the properties panel: the way
  from its start to its end, clockwise from pointing right (0° points right, 90° down). Type an
  angle and the line turns about its middle; an end attached to an object lets go.
- **Rotate 90° and flip:** **Rotate right 90°**, **Rotate left 90°**, **Flip horizontally** and
  **Flip vertically** are in the Arrange tab's **Rotate** group, in the right-click menu
  under **Rotate and flip**, and beside Rotation (or a line's Angle) at the top of the properties
  panel. They work on anything: shapes, pictures, text boxes, lines, brackets, symbols, groups,
  and several objects at once, which turn about their pivot or flip about their middle as a whole (their places
  mirror too, as if they were grouped). A flip mirrors an object as it looks on the page: a shape
  turned 30° flipped horizontally is a mirrored shape at 330°. A shape's or picture's flip button
  shows when it's flipped; click it again to flip it back.
  - Text boxes keep reading the right way: flipped with other objects they move to their mirrored
    place (a slanted one takes the mirrored slant) but their text isn't mirrored, so a level text
    box flipped on its own stays as it is. Text in a shape (an arrow with words in it) is never
    mirrored either; a vertical flip turns it upside down.
  - A significance bracket stays level or upright: a quarter turn moves its label to the next
    side round and a flip across its bar moves it to the other side, with its ticks as long.
  - Lines that turn or flip with an object stay attached to it; a line that turns or flips
    without the object it's attached to lets go. A line left out keeps its end where it is when
    the object still has a point of that kind there (a circle or rectangle flipped looks the
    same, so its lines don't swing round it); otherwise the end goes with its point.
  - Locked objects, area fills (they follow their lines) and scale bars (they follow their
    pictures) stay put. Rotate right or left counts for Transform again (⌘⇧D).
- **Distances:** with something selected, hold **Option** (Alt) and point at another object to see
  the gap between them (or, when one is inside the other, the four distances between their
  edges); point at empty space for the distances to the page's edges. They're in your position
  unit, and a screen reader hears them.

  ![Plot a selected, Option held over plot b: the gap between them](images/distances.png)
- **Group (⌘G), Ungroup (⌘⇧G)**; **Order**: bring to front (⌘⇧] or ⌘⇧F), forward (⌘]),
  backward (⌘[), to back (⌘⇧[ or ⌘⇧B), or drag the object's row in the [Objects list](#the-objects-list).
  A group's lines, arrows and shapes can be drawn as one: [fuse their outlines](#fusing-outlines).
- **Clipping mask (⌘7)**, on the Combine tab: put a shape on top of the objects it
  should clip, select them all and click **Make mask**. Only what's inside the shape shows, and
  the shape itself isn't drawn. They stay together as a clipping mask: double-click it to move
  things within the shape, or to change the shape (pick it by its edge). **Release** separates
  them again, the shape as it was.
- **Editing inside a group:** double-click a group (or select it and press
  Enter) to work on its parts without ungrouping it. The rest of the page fades and can't be
  picked, and a note over the page names the group. Click a part to select it on its own; move,
  resize, restyle, add or delete parts; anything you draw or paste goes into the group. Double-click
  a group inside it to go deeper. **Escape** (with nothing selected), a double-click outside the
  group or **Leave group** brings you back out, with the group selected.

  ![Editing inside a group: the bar chart picked on its own, the rest of the page faded](images/isolation.png)
- **Lock** stops an object being selected or moved on the page; **Hide** hides it (it isn't
  exported). Both are in the Object section, the Objects list and the right-click menu.

## The Objects list

The Objects list, under Pages, shows everything on the page from front to back: the top row is in
front of everything else. A group is one row; click its triangle (or press → with the list focused)
to open it, and its parts show under it, indented.

- **Click** a row to select the object; Shift-click or ⌘-click (Ctrl-click) adds or removes one.
  Picking a part of a group works inside that group, as double-clicking it on the page does.
- **Drag a row** up or down to put the object in front of or behind others. The other rows slide
  apart where it will go, and the page already draws the objects in the new order, so you can see
  what ends up in front before you let go. **Escape** puts everything back. Several selected
  objects move together, keeping their order.
- **Into and out of groups:** drop a row between a group's parts to put it in the group there.
  Below a group's last part, move the pointer left to take the row out of the group, or right to
  keep it in; its indent shows which. Hold a row over the middle of a closed group to put it in the
  group, in front of its parts; hold it there a moment and the group opens, so you can place it
  among them. An object dragged into a group stays selected, worked on inside the group.
- **To another page:** drop rows on a page in the Pages list. The objects keep their place on the
  page and go in front of what's already there.
- A **clipping mask**'s shape stays its top part: it doesn't drag, and nothing goes in front of
  it. A **symbol** being edited takes only what symbols can hold, and a **grid layout** doesn't take
  attached panel labels, which stay with their panels.
- **From the keyboard**, with the list focused: ↑ and ↓ move through the rows, Home and End go to
  the first and last; → opens a group (and then goes to its first part), ← closes it (or goes from
  a part to its group). **Option+↑** and **Option+↓** (Alt) bring the selection forward or send it
  backward; **Option+→** moves it into the group just above it in the list, as the group's back
  part (so nothing changes on the page), and **Option+←** takes it out of its group. The last two
  are in the list's right-click menu too.

![Label c being dragged into a group, between its two plots: the rows below slide down to make room](images/objects.png)

## Copying a style

Give objects the same look in one go:

- **Copy style (⌘⇧C)** takes the selected object's style; **Paste style (⌘⇧V)** puts it on
  everything selected. Both are in the right-click menu too.
- **Painter** (Home tab) takes the selected object's style; then click an object to paint it on.
  Double-click Painter to paint several objects, one click each, until you press Escape. From the
  keyboard, Tab to an object and press Enter to paint it.

A style is everything the object it's pasted onto can take: the line (colour, thickness, dashes,
ends and corners), the fill (gradients included), the outline, arrowheads, corner rounding and
text formatting (font, size, bold, italic, colour, alignment and spacing). "No fill" and "no line"
are copied too, except that a line never loses its own line. A line's style gives a shape its line
and outline and leaves the shape's fill alone; a picture's style is its transparency. The style of a group
with [its outlines fused](#fusing-outlines) is the look it's drawn in, and goes to other groups with its
fuse settings. A [callout](#callouts)'s goes whole to other callouts, and its line to anything else.

## Object styles

Named looks for lines and shapes that stay linked, like [text styles](#text-and-panel-labels):
the line (colour, width, dashes, ends, corners), the fill, the outline and the arrowheads.

- **New style from this object…** (the **Object style** section at the top of a line's or
  shape's **Style** tab) names the selected object's look and links the selected objects to it.
  A line's style has no fill; a closed shape's has no arrowheads.
- **What the style sets:** the same window has a tick box for each part of the look, with the
  object's value beside it, all ticked at first. Untick what each object should keep for itself:
  untick the line colour, say, and the style gives every arrow its width, dashes and arrowheads
  but leaves each its own colour. The tick box beside a group's name (Line, Fill, Outline,
  Arrowheads) ticks or unticks the whole group.
  - **Line:** colour (or no line), transparency, width, dashes (with their spacing), ends,
    corners.
  - **Fill:** colour or gradient (or no fill), transparency.
  - **Outline:** colour and transparency (or no outline), width, sides and gaps.
  - **Arrowheads:** both ends together.
- **Object style** in the same section gives another object a style: what the style sets changes,
  and nothing else. It's one step to undo.
- Objects using a style follow it, in what it sets. To change a style, give one object the look
  you want and click **Update the style to match**: every object using the style changes too,
  except for what you've changed by hand in an object (its colour, say, or its line width), which
  it keeps. What the style doesn't set stays as each object has it.
- When an object differs from its style in what the style sets, the section says so; **Clear
  changes** puts that back. A style that sets only part of the look says which part.
- **Edit style…** (in the section, or **Edit…** in the Object styles list) renames a style and
  changes its tick boxes. Objects using it take what you tick now; what you untick stays as they
  have it.
- **Object styles** (Home tab) lists them, with what each looks like, labels for what each sets
  ("Line" for all of it, "Line: width, dashes" for part of it; rest the pointer on them for what it
  leaves to each object) and how many objects use it: edit one, or delete it (the objects keep
  their look). Copy style and Paste style carry the link to an object style along (with the
  copied object's whole look), and colours in a style can be [swatches](#swatches).
- Styles from figures made before tick boxes set everything, as they did.

<img src="images/objectstyles.png" alt="An arrow made thicker by hand: its Style tab says it differs from the Callout arrow style" width="264">

<img src="images/styleaspects.png" alt="The New object style window: tick boxes for the line, outline and arrowheads, with the line colour unticked" width="420">

<img src="images/styleslist.png" alt="The Object styles list: three styles, each with labels of what it sets, such as Line: width, dashes, ends" width="420">

## Swatches

**Swatches** (Home tab) are named colours saved in the figure, such as one per genotype or
treatment, so every panel uses exactly the same colours.

![The Swatches dialog with the Okabe-Ito palette added](images/swatches.png)

- **The swatch button** beside every colour (line, fill, gradient stops, outline, text) lists the
  figure's swatches. Pick one to use it; the panel says **Swatch:** and its name. **Add this colour
  as a swatch** saves the colour you have.
- **A colour picked from a swatch stays linked to it.** Change the swatch's colour in the Swatches
  dialog and every object using it changes too, in one step (one Undo). Picking or typing a
  colour by hand unlinks that object.
- **Ready-made palettes:** Okabe-Ito and Paul Tol's bright, muted and vibrant colours stay
  distinct for colour-blind readers; viridis steps are for ordered values. Click one to add its
  colours. Check the figure with **Colour vision** on the View tab.
- **Add the figure's colours** makes a swatch of every colour the figure uses and links the objects
  using it, so you can recolour an existing figure.
- **My library:** **Save as a palette** keeps the figure's swatches on this computer, offered in
  every figure, e.g. your lab's colours. Swatches you rename or delete in a figure don't change
  the library.
- Deleting a swatch keeps the colours; only the links go. Copy style and Paste style carry links.

### Colours used and the eyedropper

Every colour menu (the swatch button beside a fill, line, outline, gradient stop, scale bar or
text colour, and **Text colour ▾** on the Home tab) ends with two rows of colours under the
swatches:

- **This figure:** the colours the open figure already uses (fills, lines, outlines, text), the
  most used first, up to two rows of ten.
- **Recent:** the last 10 colours you applied in any figure, newest first, each once. mosaic
  remembers them between launches, and every window shares them. A colour counts once it's
  applied: chosen from a menu, typed as a hex code, picked with the eyedropper, or chosen in the
  system's colour picker (once you stop dragging in it, not at every step).

Click a colour to use it; rest the pointer on it for its hex code (and its swatch's name, if it has
one) and how it's used. In the menu, ← and → move along a row, ↓ and ↑ to the next line.

**The eyedropper** (the pipette beside every colour, or **⇧I**, Shift+I off the Mac) picks a colour from the page:
click anywhere on it and the colour drawn there is used, a placed plot's own colours too. It reads
the figure as it exports, so the screen's colour profile and the colour-vision preview don't
change what you get. While it's on, the pointer over the page is a pipette and the button is lit.
**Escape**, **⇧I** again or a click outside the page cancels it. Each colour picked goes first in
**Recent**.

- **⇧I** works on the selection without opening anything: it picks for the colour you changed
  last (fill, line, text or outline) when the selection has one, and otherwise for its main
  colour: a shape's fill, else its line, else its text (so a text box's text). With a group
  selected it colours what's inside. With nothing selected, the colour just goes into **Recent**,
  to use later.
- **I** on its own is Insert picture. While you type in a box, **I** and **⇧I** are just letters.
- While you type in a box, the eyedropper beside **Text colour** (Home tab or properties panel)
  colours the words highlighted, or with only the caret what you type next, and you go on typing
  (⌘Z straight after takes it back). **I** there types the letter.

## Symbols

A symbol is one object used many times and changed everywhere at once: a cell, a tree or an
instrument drawn once and placed wherever it's needed.

- **Make symbol** (Figure tab, or right-click) turns the selected objects into a symbol and
  leaves one copy where they were. A symbol can hold shapes, lines, text, brackets and groups of
  them, but not pictures (a picture placed twice already shares its file).
- **More copies:** copy and paste a copy, duplicate it (⌘D), or **Place a copy** in **Symbols…**.
  Resize a copy and its lines and text scale with it (it keeps its proportions unless you hold
  Shift); turn and flip copies like any object. The check counts a copy's lines and text at the
  size they print.
- **Edit symbol:** double-click a copy (or select it and press Enter). The symbol's objects appear
  where the copy is, at the symbol's own size, and you work on them as inside a group while the
  rest of the page fades. Press **Escape**, double-click outside or click **Leave group** when
  you're done: the symbol changes, and every copy with it, each at its own size.
- **Break link** makes a copy its own objects again, looking as it did: scaled, turned and flipped.
- **Symbols…** lists the figure's symbols, with how many copies each has: rename one, place a
  copy, or delete one that has no copies left.
- Swatches, text styles and **Fonts** reach the objects inside symbols too.

![One cell drawn as a symbol and used three times, at 100%, 160% and 70%; the big copy selected, with its Symbol section](images/symbols.png)

## Right-click menus

Right-click (or Control-click on a Mac) for a menu of what you can do, with each command's
shortcut beside it:

- **An object:** Cut, Copy, Paste, Duplicate, Delete; Select same, Copy style, Paste style;
  Group, Ungroup, Fuse outlines (and Make fused outlines permanent once they are), Grid layout; the four Order
  commands; Lock position, Hide. A picture adds Crop,
  Crop to aspect ratio, Replace and Show the picture's file, and Restore plot text once text has
  been lifted out of it in
  [dangerous mode](#dangerous-mode-editing-a-plots-own-text); a text box or shape adds Edit text,
  and a lifted text box Put back in plot; a line attached to objects adds Detach the ends; a
  group adds Edit inside the group.
  - Right-clicking an object that isn't selected selects it.
  - Right-clicking one of several selected objects keeps them all selected, so **Group** groups
    the lot.
- **Empty page:** Paste, Select all, Refresh all pictures, Insert picture, Fit page to content,
  and the Rulers, Grid, Guides and Snap switches; Leave the group while editing inside one.
- **A guide** (on the page, over objects too, or its mark on a ruler): Remove guide, Remove all
  guides, Hide guides.
- **Paste** from a right-click puts things where you clicked. When the clipboard holds both text
  and a picture, **Paste as picture** appears beside it (see [Pictures](#pictures)).
- **A page in the Pages list:** Add, Duplicate, Delete, Move up or down, Rename.
- **An object in the Objects list:** the object's menu, with Move into the group above and Move
  out of the group. This is the way to unlock an object, since a locked one can't be clicked on
  the page.

From the keyboard, **Shift+F10** (or the menu key on a Windows keyboard) opens the menu for
whatever has the focus: the selection, the page, or the current page or object in a list. Arrow
keys move through it, a letter jumps to a command, Enter chooses, and Escape closes it. On a
line with an arrow, such as Select same, → or Enter opens its commands beside the menu, and ← or
Escape goes back.

## Align and distribute

Select objects and use the **Arrange** tab, or the panel on the right. Selecting two or more
objects shows the Arrange tab by itself (text boxes too), and so does a group. Selecting one
object afterwards shows its own tab, and clicking the empty page shows Home (see [the tab follows
what you select](#the-window)). Settings turns this off (**Show the Arrange tab while several
objects are selected**).

- **Align**: left edges, centres, right edges, tops, middles, bottoms. With **Align to**
  **Selection**, the selection's own edges: **Top** lines them up with the highest object, **Left**
  with the leftmost, and so on. One object on its own aligns to the page.
- **Distribute**: spreads three or more objects so their left edges (centres, right edges, tops,
  middles or bottoms) are evenly spaced. The outer two stay put.
- **Spacing**: equal gaps between neighbours, **Space evenly across** or **Space evenly down** (the
  two small buttons, one above the other; their names show when the pointer rests on them), as even
  as fits between the outer two (with **Align to** **Page**, the outer two go to the page's edges).
  - **Gap across** and **Gap down** show the gaps between the selected objects as they are now
    (in your position unit): between those side by side, and between those one above another. When
    the gaps differ they show the range, such as 0.18–0.35. They follow as you move things.
  - Type a gap and press Return to space them exactly that far apart, counted out from the key
    object (or the leftmost or topmost). Rows and columns are kept, so a grid of panels stays a
    grid.
- **Align to**:
  - **Selection** (the default): lines up with the selection's edges.
  - **Page**: lines up with the page's edges; distributing moves the outer objects to the edges.
    It stays chosen until you change it.
  - **Key object**: lines up with one object that doesn't move. **Option-click** (Alt-click) one
    of the selected objects, without dragging, to make it the key. It gets a thick outline;
    Option-click it again to stop. Choosing Key object here makes the first selected the key. A
    key lasts only while the same objects are selected: select anything else and Align to goes
    back to Selection (or Page, if that was chosen).
- **Match size**: **Width** (Same width) or **Height** (Same height) makes the selected objects
  as wide (or as tall) as the key object, or with no key as the widest (or tallest), keeping
  their proportions and their top-left corners. Use it for panels of equal height in a row. Line widths and text
  sizes stay as they are.
- **Grid layout** (Arrange tab → **Grid**, or right-click): puts the selected panels in rows and
  columns, in the order they lie (rows from the top, each left to right), and keeps them there.
  - Panels keep their sizes. Each column is as wide as its widest panel and each row as tall as
    its tallest, with each panel at the top left of its cell. The gaps start as the gaps between
    the panels as they lay, or 3 mm.
  - Frames with [title tabs](#title-tabs) line up by the frames, and the gaps are left between the tabs.
  - It stays a grid: when a panel grows, shrinks or is replaced, the others move to make room.
    It moves as one, and attached panel labels go with their panels.
  - The last panel of a short last row reaches across the columns left, so a wide plot under a
    row of narrower ones doesn't widen the first column.
  - Its Arrange tab sets the **Columns** and the **Gap across** and **Gap down**. Double-click it
    to work inside it, and drag a panel onto another cell to move it there.
  - **Stop grid layout** leaves an ordinary group, with the panels where they are; **Ungroup**
    separates them. A grid can hold grids, for a row that's laid out differently.

  ![The three plots in a grid: two in the top row, the wide one across the bottom, and the grid's Arrange tab](images/gridlayout.png)

## Rulers, guides, grid and snapping

![Rulers, guides and the grid](images/guides.png)

- **Rulers** (⌘R) run along the top and left, in your position unit, with 0 at the page's
  top-left corner. They mark the selection and the pointer.
- **Guides:** click a ruler to put a guide at that spot: the top ruler gives a vertical guide, the
  left one a horizontal guide. Pointing at a ruler shows where it would go first, with its
  position. A click rounds to a fine step of the ruler's ticks (1 mm at 100%, finer zoomed in), so
  clicking a tick puts the guide on it; hold **⌘** while clicking, or turn Snap off, for exactly
  where you click. Or drag one out of a ruler onto the page, where it follows the pointer.
  - Drag a guide to move it. Guides lie over objects: on a guide, the pointer turns to ↔ and a
    drag takes the guide, not the object under it. To reach the object there instead, hold
    **Shift**, **⌘** or **Option** (to add it to the selection, drag it, or duplicate it), or
    press it away from the guide. A line or thin box lying along a guide is picked first, since
    there's nowhere else to grab it; a guide covered that way can be dragged by its mark on the
    ruler.
  - **Right-click** a guide (or its mark on the ruler) for **Remove guide**, **Remove all guides**
    and **Hide guides**. Dragging it back onto a ruler removes it too.
  - With nothing selected, the **Guides** section of the right panel lists them, to add one, type
    exact positions, or remove them.

  Each page has its own guides. Show or hide them with ⌘;.
- **Grid** (⌘'): graph paper over the page, 1 cm squares whose 1 mm lines appear as you zoom in.
  The spacing is in Settings (View tab → Settings).
- **Snapping:** a dragged object snaps to the page's edges and centre, to other objects' edges
  and centres, to **equal gaps** between objects (the gaps show with their size), and to guides
  and the grid while they're shown. Hidden guides and a hidden grid never pull. Grid lines give
  way to everything else. Magenta lines show what it snapped to.
- **Snapping to plots:** placed PDF and SVG plots have more to snap to: their axis lines and
  panel frames (long straight lines, not tick marks, error bars or light grid lines), and the
  edges of their ink (what's drawn, ignoring white). Only the part a crop shows counts. A plot
  being dragged snaps by its own axis lines and ink edges too, so two plots' x axes line up even
  when their tops don't. Turned pictures snap by their frame only.

  ![Plot b, cropped at the top, dragged into line with plot a: a magenta line along both x axes](images/plotsnap.png)

- **Getting around snapping:** hold **⌘** while dragging, just that once; turn the **Snap**
  button off (⌘⇧;); or press **Escape** mid-drag to cancel the drag. Typed values and arrow keys
  never snap.

Guides and the grid are never exported.

### The page's edge and what's off it

Objects can run past the page's edge, and exports cut them off there. Three switches in the
**View** tab's **Page edge** group show where (they're in the View menu and the page's right-click
menu too):

- **Page edge** (on at first): the page's edge is drawn over the objects as a thin coloured line,
  so it stays in view where a picture covers it. It's vermilion in most themes; teal in Lab
  notebook and cyan in Blueprint, whose guides or selection are red or orange already.
- **Dim off page** (on at first): whatever lies off the page is faded toward the grey around it.
- **Preview** (**W**): only what's on the page shows, cut off at its edge as the export will be,
  with no guides or grid (they don't snap meanwhile). A note at the top says it's on; its
  **Stop** button, or **W** again, turns it off, and so does dragging a new guide out of a ruler.
  While it's on, a click off the page picks nothing. Preview isn't saved: every window opens
  without it.

Page edge and Dim off page are kept with the other view switches, and are in Settings too. None
of the three is ever exported.

## Checking and exporting

**Check** (⌘⇧E) looks at the current page and lists:

- the smallest text after scaling: against the page's journal's sizes where it gives them
  (Nature 5–7 pt, PLOS Genetics 8–12 pt), else 5 pt. With a journal, text larger than it allows
  is flagged too (panel labels have a size of their own);
- text in fonts the page's journal doesn't accept (Cell takes only Arial), or a note where it
  prefers others;
- panel labels not in the page's journal's style;
- the thinnest line after scaling, including the lines inside placed PDFs and SVGs (only the
  part their crop shows), and every object with a line thinner than the page's journal allows
  (Cell 0.5 pt, Science 0.5 pt, Nature 0.25 pt), or than 0.25 pt on a page without one. Where a
  journal sets a thickest line too (Cell 1.5 pt, Nature 1 pt), thicker lines get a note. A line
  set to 0 pt, a hairline, is flagged too: it prints as thin as the printer can make it, or not
  at all. A border in a fill's own colour doesn't count, so ggplot's points drawn with
  `stroke = 0` aren't flagged;
- the page's size against a journal's figure widths and greatest depth: the page's own journal
  size, or the journal chosen at the top of the window (remembered for next time);
- pictures (PNG, TIFF, JPEG) whose resolution is too low at their printed size: on a journal
  page, the journal's resolution for the picture's kind (see **Kind** on the Picture tab:
  PNAS asks 300 dpi for photos, 600 for photos with text or lines, 1,000 for line art), or
  that it wants it as vector artwork instead (Nature and Heredity take graphs only as vector
  files, and text over photos only as editable text). Elsewhere, 300 dpi;
- pictures stretched unevenly (their frame a different shape from the file), whose text and
  curves come out distorted; **100%** on the Picture tab puts one back;
- conversions an export would need (an SVG with no PDF copy, say);
- placed files that can't be found.

Each item can select the object it's about. Fonts missing from placed PDFs (R's `pdf()` leaves
Helvetica out) are embedded automatically on export.

**Colour vision** (View tab → Check colours) shows the page as people with colour blindness see
it: **Red-green: deuteranopia** (the most common), **Red-green: protanopia**, **Blue-yellow:
tritanopia**, or **Greyscale** (as printed in black and white). Use it to check that colours that
carry meaning stay apart. Only the page and its objects change, never the exported files; a note
over the page says the preview is on, and its **Stop** button (or **Normal**) ends it. Each is
the full form, the strictest test: colours that stay apart there stay apart for the milder, more
common forms too.

**Side by side** (beside the list) shows the page all five ways at once, to compare at a glance.
Click one to keep previewing it on the page. Command search finds each view too: type "colour
blind" (or "color blind"), or a name such as "deuter".

![The page normally and with each colour vision preview](images/colourvision.png)

**Export** (⌘E):

- **Formats:** PDF, SVG, PNG, TIFF (LZW-compressed), PowerPoint (below). **More options:** JPEG, EPS
  (transparency is flattened), CMYK colour (TIFF, JPEG, PDF; only if a journal asks), and
  embedding missing fonts (on).
- **Resolution** for PNG, TIFF and JPEG: 300, 600 or 1200 dpi, or any other.
- **Pages:** this page, the selected pages, or all pages. **Background:** transparent or white.
- **PDF pages** (with PDF ticked and more than one page chosen): **One PDF with every page**, or
  **A separate PDF for each page**, named as the PNGs are (`birch_figures_v4_01_Fig_1.pdf`).
- **The page's journal:** for a page with a journal's size, the window says which files the
  journal takes, in what colour and how big, and flags the settings it doesn't take as you
  choose them: a format (PLOS Genetics takes only TIFF and EPS), too low or high a resolution
  for the page (line art needs more than photos), CMYK or RGB, fonts left unembedded, or a
  transparent background where the journal takes no transparency. Your settings stay as you
  set them. Once written, files bigger than the journal takes are flagged in the note.

Click **Export…** and choose a name and folder (it offers the document's own name, `birch_figures_v4` for
`birch_figures_v4.mff`, with the first ticked format's extension); one file is written per format.
Whatever extension the name ends in is dropped and each format's own added. A PDF holds all the
chosen pages, unless PDF pages says a separate PDF for each; the other formats write one file per
page, the name followed by the page's number and name (`birch_figures_v4_01_Fig_1.png`). A single
page is just the name (`birch_figures_v4.png`).
Your choices are remembered for next time.

What the window and the note say name only the formats being written: PNG, TIFF, JPEG and EPS
are drawn from a PDF made in memory, which isn't mentioned unless you export a PDF too.

**While it exports** (a 6-page figure as PDF, PNG and SVG takes about 25 seconds), the window's
settings are greyed out and a bar at the top fills as it goes, saying what it's on ("Drawing PNG
at 600 dpi, page 4 of 6") and, after a few seconds, about how long is left.

- **Keep working** closes the window and the bar carries on in a note over the page, so you can
  edit meanwhile. The export is of the figure as it was when you clicked Export…
- **Stop** stops it after the step it's on and removes the files it had written, so no
  half-finished set is left.

The **Figure report** shows the same bar, with Keep working and Stop. **Check** shows one while it
looks over a large page, with Stop, and **Refresh all pictures** (⌘⇧R) shows one over the page
while it reads the files, whose Stop leaves every picture as it was.

When the files are written, the window closes and a note at the top of the page names them, with
**Show in Finder** (Show in Explorer on Windows). It goes after 10 seconds, but stays while you
point at it. If the export has warnings (a font that doesn't allow embedding, say), the note lists
them and stays until you close it (×). Fonts mosaic embedded for placed PDFs (R's `pdf()`
leaves Helvetica out) are listed as a plain line, since that's it doing its job; they don't keep
the note open. If the export fails, the window stays open and says why.

**PowerPoint** export writes an editable .pptx, each page a slide, for a collaborator who works in
PowerPoint or a talk:

- Shapes (PowerPoint's own, with their adjustments; freeforms), lines and arrows, text boxes and
  text in shapes, pictures and groups go in as PowerPoint's own objects, so they can be moved,
  restyled and edited there. A placed PDF or SVG goes in as an SVG with a PNG copy for older
  versions (as PowerPoint itself stores pictures), cropped, turned and faded as placed. Corner
  rounding is built into a freeform outline; an area fill becomes a freeform of its area.
- Anything PowerPoint can't draw exactly goes in as an exact picture of itself (an SVG with a
  PNG copy), named like the object: outlines, even dashes, the pathway, rounded, extra small and
  extra large arrowheads, scale bars, brackets, symbols' copies, clipping masks, and pictures
  cropped to a shape or with a border. The export's notes say how many went in that way, and why.
- PowerPoint has one slide size, so every page sits at the top left of a slide the size of the
  largest page.

**Figure report** (Figure tab) writes down what each picture is and how it's placed: for a methods
section, a reviewer, or whoever rebuilds the figure next. For every picture on the chosen pages
it gives:

- where it comes from (the linked file, and whether it's still there; "kept in the figure" for a
  copy stored in it; an equation's maths);
- its copies (PDF, SVG, PNG…), its size and place on the page in your position unit, and its
  scale (against its true size);
- its crop, turns and flips, and its resolution at that size (or "vector");
- its calibration (the size of a pixel, and how it was set) and its scale bars.

Choose the formats, none of them ticked to start with: **HTML** (a page to open in a browser),
**Markdown** (notes, a README), **CSV** (a spreadsheet, one row per picture) and **PDF** (to print
or attach). Then **Write report…** and choose where; each format is written next to the others
under one name. As with exporting, the window then closes and a note names the files.

<img src="images/report.png" alt="The Figure report window: HTML, Markdown, CSV and PDF, none ticked" width="508">

## Saving, linked files and recovery

- **Save** (⌘S) writes a `.mff` document ("mosaic figure file"). It holds your pages, the links to placed files, and
  a copy of each file, so it opens complete on another computer. **Save as** (⌘⇧S) saves a copy.
- **Figures saved before November 2026 are `.mosaic` files** (and `.figasm`, from when mosaic was
  called FigAssemble). They open in every way a `.mff` does, and **Save** keeps them as they are,
  under their own names. **Save as** offers the `.mff` name;
  the old file stays beside it, unchanged.
- **Rename** the file while it's open: on a Mac, **double-click its name** in the window's title
  bar (in full screen, move the pointer to the top of the screen to show it), or use **File ▸ Rename…** (on Windows, find Rename in command search, Ctrl+Shift+P). Type the
  new name (the `.mff`, or an older figure's `.mosaic`, stays) and press Rename. The file is renamed where it is, Open Recent
  follows, and linked pictures still link up. A name another file in that folder has, or one
  with `/`, `\` or `:`, is refused, and the dialog says why. Unsaved changes stay unsaved: the
  title still says "edited". A figure never saved is named and then saved: the Save dialog
  opens with that name.
- **Right-click the name** in the title bar (or Control-click or ⌘-click it) for **Rename…**,
  **Show in Finder**, **Copy File Path** (handy for R scripts), and the file and each folder it's
  in, as ⌘-click on a title gives in Mac apps: choose one to show it in Finder. Elsewhere on the
  title bar, a double-click zooms or minimises the window as usual.
- **Open** a `.mff` (or older `.mosaic`) document by double-clicking it in Finder or Explorer, or by dropping it on
  mosaic in the Dock. Or use **Open** (⌘O), which also opens slides from a PowerPoint deck
  (see [PowerPoint slides](#powerpoint-slides)).
- **Each document has a window of its own.** New (⌘N), Open and Open Recent open a new window,
  unless the window in front is blank (nothing on its pages and nothing unsaved): then they use
  it. A document that's open already comes to the front instead of opening twice. **Close** (⌘W)
  closes a window, and closing the last one quits mosaic. On Windows, each document
  double-clicked in Explorer opens in a mosaic window of its own.
- **Closing with unsaved changes** asks first, naming the figure, in a sheet on its window:
  - **Save** (Return) saves it, asking where if it was never saved, then closes it. If you
    cancel that or the save fails, the window stays open.
  - **Don't Save** (⌘D) closes it. mosaic keeps a copy of the changes and offers it back the
    next time it starts.
  - **Cancel** (Escape) leaves it open.

  Quitting (⌘Q) asks the same about each unsaved figure in turn, bringing its window to the
  front, and a Cancel stops the quit. On Windows the question's Yes saves and No doesn't.
- **Rulers, grid, guides and snapping** are switched for each window on its own. A new window
  starts with the ones you switched last. Settings apply to every window.
- **A mosaic document (`.mff` or `.mosaic`) dropped on the window** adds its pages to the figure that's open: after the page
  you drop it on, or where you drop it in the Pages list. A blank page takes the first one's
  place, as for slides. The swatches, symbols and styles those pages use come with them.
- **Linked files** are checked every couple of seconds while the document is open and its window
  is showing (if it's minimised, as soon as you come back to it; if it was closed, when you open
  the document). A changed file updates its picture; a missing one falls back to the stored copy.
  A figure saved under a new name (`plot_v2.svg`) isn't followed: point the picture at it once
  with **Replace…**.
- **Refresh All Pictures** (⌘⇧R; **Refresh** in the Home tab, File ▸ Refresh All Pictures, or
  right-click the page) reads every linked picture on every page again from its files now,
  without waiting for the check. It takes an update you undid before, and copies of a plot saved
  beside its file since you placed it (a PDF or SVG that wasn't there yet), so each export can use
  its own copy. Pictures keep their place (and their crop and scale, unless the file changed size:
  [A file back at another size](#a-file-back-at-another-size)), the status bar says what changed
  and which files weren't found, and ⌘Z undoes it in one step.
- **Recovery:** unsaved work is copied 10 seconds after you stop changing things, at once when
  you switch to another app or window, at least once a minute while you keep working, and as a
  window closes without saving. If mosaic closes unexpectedly, it offers the work back next time:
  **Recover** opens it as the document it was (Save puts it back in its file). This works the
  same with [History](#history) on or off. **Earlier copies…** lists the copies an earlier mosaic
  kept every 10 minutes while you edited (until December 2026); a saved figure's earlier states
  are in File ▸ History… now. That window can also **Delete** copies you don't need, one at a time
  or all together. **Settings → Unsaved work** shows how many copies are kept and can delete
  them. Deleting always asks first, since these are the only copies of work that was never
  saved.
- **AutoSave:** the **AutoSave** switch in the status bar (or **File ▸ AutoSave**) saves the
  figure into its file as you work, 10 seconds after you stop changing things and when you
  switch away. It's the figure's own switch, saved with it, so it's on
  again next time. A figure never saved is saved first. Closing it saves without asking.
  Turning it off saves once more.
- **Earlier versions:** [History](#history) keeps them, on unless you turn it off. The earlier
  versions mosaic kept before History (until December 2026: the file as it was each time a figure
  was saved over, and copies every 10 minutes while you edited) are brought into History, and
  File ▸ History… shows them.

## History

History keeps each figure's past on this computer, so you can go back to any point, name the
ones that matter and keep drafts side by side. It's on unless you turn it off in **Settings ▸
History**. If you used mosaic before History was on for everyone (December 2026), a notice in the
status bar says once that it's on now, with **Settings ▸ History…** to turn it off; if you had
turned it off, it stays off, and the notice says so.

- **History off:** nothing new is kept: no checkpoint when you save or edit, and no earlier
  version of any other kind (Settings ▸ History says so beside its switch, and asks the first time
  you turn it off). The one exception: a figure's file changed by another program is still kept
  before mosaic saves over it (below). What History already has stays: File ▸ History… still
  shows it, restores it and opens a copy of it.
- **Checkpoints:** with History on, mosaic keeps a checkpoint of the figure each time you save it
  (with AutoSave, at most one every 10 minutes) and every 10 minutes while you edit without
  saving (Settings ▸ History sets those 10 minutes for both: 5, 10, 30 or never). Saving a figure that hasn't changed keeps none. Checkpoints are kept in the `.mosaic`
  folder in your home folder, outside the figure's file: a `.mff` you send to someone holds the
  figure only. A picture used by many checkpoints, or by several figures, is kept once.
- **File ▸ History…** (⌘⇧H) lists the figure's checkpoints, newest first, under each day, with
  a small picture of each one's page 1 and the ones that have a name in bold. (The pictures are
  drawn as you look at the list and go when their checkpoints do; Settings ▸ History ▸ **Show a
  picture of each checkpoint** turns them off.) Choose one, then:
  - **Restore** makes it the figure again and saves it. What was there stays in History (as the
    checkpoint before): **Undo Restore**, in the panel and in the status bar at the foot of the
    window, puts it back in one click; Undo (⌘Z) also puts the figure back. A restored figure's
    linked pictures stay as they were at that checkpoint: they update again when their files
    change on disk, or when you choose **Refresh All Pictures**.
  - **Open as Copy…** saves it as a new figure under a name you choose, and opens it. The copy's
    history starts with this figure's, up to that checkpoint.
  - **Compare…** opens it beside the figure as it is now (unsaved changes too), to look at,
    changing nothing. Above each side you can choose what it shows: the figure as it is now, or
    any checkpoint of any draft; **Swap Sides** swaps them. Pages are matched up side by side (a
    page added or removed shows beside an empty space). What changed is outlined over the pages:
    green for what was added (on the right), orange for what was removed (on the left), blue for
    what changed (on both), each with a word or two. The list beside them says it all in words,
    page by page ("Text box “a” — moved, text changed"; pages added, removed, moved or changed;
    the figure's own settings). Click a line, or go through the list with ↑ and ↓, to pick its
    object out on both sides and scroll to it. **Zoom** (Fit width, or 25% to 400%: type one or
    choose from ▾) sizes both sides alike; scrolling one scrolls the other unless you untick
    **Scroll together**, and **Marks** hides the outlines. Pages are drawn as they come into view,
    so a large figure opens at once. It works with History off too. **File ▸ Compare with a
    Checkpoint…** (⌥⌘C; also in command search, ⌘⇧P) opens it without the panel: the newest
    checkpoint (the one before it when nothing is unsaved) beside the figure as it is.
  - **Name…** gives it a name (or changes or removes one). **Delete…** removes it (the newest
    stays: it's the figure as it is).
  - **Combine…** (shown while you look at another draft's checkpoints) brings the changes made in
    that draft since the two parted into the draft that's open. A window says what comes in and
    lists anything changed differently in both (or changed in one and deleted in the other), one
    per row, with a small picture of it in each: choose **Keep this figure's** (the start) or
    **Use the other's** for each, then **Combine**. Changes to different things, or to different
    parts of one thing (moved in one, recoloured in the other), all come in. The result is one
    Undo step and is saved; **Undo Combine**, in the panel and in the status bar, puts the figure
    back as it was. Combine needs History on.
  - **While editing** shows or hides the checkpoints kept while you edited; **Named only** shows
    just the named ones. The foot of the list says how much room the figure's history takes.
- **File ▸ Save Checkpoint…** (⌥⌘S) keeps the figure as it is now under a note, such as "Sent to
  the journal". Unsaved changes are saved first (and a copy made outside mosaic, or a figure
  saved before History, is saved first too, so the checkpoint is in its own history). A
  checkpoint with a name is kept until you delete it.
- **Drafts:** **New Draft…** starts another draft of the figure from the chosen checkpoint (a
  layout for a talk, say), puts it in the window and saves it; the draft you were on stays as it
  was. The **Draft** menu shows another draft's checkpoints, and **Switch to This Draft** opens
  it. Each draft keeps its own checkpoints. **Rename Draft…** renames a draft and **Delete
  Draft…** removes one you're not on (**Bring Back a Draft…** brings it back within 30 days).
  While a draft other than the figure's first is open, the status bar says which (click it for
  File ▸ History…).
- **Thinning:** as checkpoints age, fewer are kept: all from the last hour, then one an hour for a
  day, one a day for a month, one a week for a year, then one a month. Named checkpoints, and the
  ones a draft or a copy started from, are always kept.
- **Save As** gives the new file a history of its own that starts with the original's past. A copy
  made outside mosaic (duplicated in the Finder, say) does the same the first time it's saved, or
  as Settings ▸ History says: share the original's history, start empty, or ask each time.
  Until then, File ▸ History… on such a copy says so rather than showing the original's.
- **File ▸ Combine with a Copy…** (greyed while History is off; from command search it says why
  and opens Settings ▸ History) brings the changes made in a copy of this
  figure back into it: one made with Save As or Open as Copy, or one copied in the Finder and
  since saved in mosaic. Choose the copy's file; the same Combine window as for a draft follows.
  It says so when the file is this figure itself, has no history of its own (saved while History
  was off, or a Finder copy not yet saved in mosaic: open it and save it once), has changes its
  history doesn't have yet (open it and save it), or shares no past with this figure.
  Renaming the file (File ▸ Rename…) keeps its history.
- **What mosaic kept before History** (until December 2026: the earlier versions of a file saved
  over, and the copies kept every 10 minutes while you edited) is brought into History when mosaic
  starts, History on or off, with their dates. It happens in the background: you can open and
  save figures meanwhile, and quitting part way is fine (it goes on at the next start). If it
  takes more than a few seconds, the status bar shows how far it is ("Bringing earlier versions
  into History: 120 of 2,400…"). The old copies stay where they were, untouched (in the `.mosaic`
  folder in your home folder: `versions`, `autosave/history` and `kept-assets`); mosaic never
  changes or removes them, and no more are kept. A figure saved before History shows them in File
  ▸ History… straight away; its file takes them up when it's next saved (even if you renamed or
  moved it in the Finder meanwhile), and that first save keeps the file as it was first. Save As
  before then carries them into the new file's history too. Copies an older mosaic keeps later
  (on another computer sharing the folder, say) are brought in at the next start.
- **Settings ▸ History** has every option: a checkpoint each time you save; one while you edit
  every 5, 10 or 30 minutes, or never; how many to keep as they age (or none past a year); whether
  the versions brought in from before History thin out too (they're kept as they were unless you
  tick it); copies made outside mosaic; a notice when all history together passes a size (2 GB;
  0 never; said once, in the status bar: nothing is deleted to stay under it, and thinning keeps
  each figure's history from growing without end); **Show a picture of each checkpoint** (on; off,
  none is drawn or kept, and those there are removed); and **Clean Up Now**, which thins every
  figure's checkpoints by those rules and frees the room nothing uses any more.
- **File ▸ Export with History…** saves the figure, then writes a copy of its file that carries
  its whole History (every draft, checkpoint and name), to send to someone or move to another
  computer. It opens like any figure, in any mosaic. Opened where History is on, its History
  comes in, joined with what's there (never twice; drafts that went another way come in as
  “… (imported)”, and a newer checkpoint than the file's is put in the window); with History off,
  mosaic offers to turn it on first. Saved again, the file holds the figure only.
- **Backups to GitHub** (not set up yet in this copy of mosaic: Settings ▸ History says so, and
  nothing is sent; once it is, off until you turn them on in Settings ▸ History): each figure's History
  goes to a private backup on GitHub of its own, in your account, made for it the first time
  (GitHub's site lists it among your “Repositories”, named `mosaic-<the figure's name>-…`), after each named checkpoint, once a day, or only when you click
  **Back Up Now** in File ▸ History…, whose foot says when it was last backed up, or why not, and
  how much of GitHub's large-file storage it uses (files over 100 MB go there: 1 GB is free).
  Backups have a GitHub sign-in of their own, apart from the one for updates: Settings ▸ History
  has **Sign In to GitHub…** (a code you type on GitHub's page, once on this computer), then says
  which account. The GitHub app that makes the backups needs installing once on your GitHub
  account (any account can have it; it reaches only the backups it makes): **Install on GitHub…**
  opens GitHub's page for that, before you sign in or whenever it's missing; once backups work,
  **Manage on GitHub…** opens the same page, to install it on another account too. If it isn't
  allowed something backups need, Settings ▸ History says what, with **Review on GitHub…** and
  **Check Again**; **Sign Out of GitHub** forgets the sign-in here (the backups stay on GitHub).
  Until then backups aren't offered and nothing is sent. A backup renamed on
  GitHub is followed; one deleted there is made again. A backup never replaces checkpoints this
  computer doesn't have: bring them in first with Restore from Backup.
- **File ▸ Restore from Backup…** lists the figures backed up to your GitHub account (or takes a
  backup's address), brings the one you choose into History (on a new computer, say, or after
  another computer backed it up), and keeps the figure where you say, carrying on with that
  History.

## PowerPoint slides

Slides from your PowerPoint decks come into mosaic in four ways. Whichever way, their
pictures, text, lines, arrows and shapes come in as objects you can edit, and every PowerPoint
shape comes in as itself.

<img src="images/slides.png" alt="The slide picker: four slides drawn small, two of them chosen, with Open 2 slides" width="750">

- **Open** (⌘O) a `.pptx` file to make a new document of the slides you choose. Or right-click
  the deck in Finder or Explorer and choose **Open With** → **mosaic** (PowerPoint stays the
  app a double-click opens it in). When the deck has more than one slide, the **slide picker**
  shows each one small, with its number, its title and **Hidden** for a slide hidden in the slide
  show:
  - click a slide to choose it, Shift-click to choose a run, ⌘-click to add or take away one, or
    click **All slides**, then **Open**;
  - double-click a slide to open just that one;
  - with the keyboard: the arrow keys move and choose, Shift extends, Space adds or takes away,
    Return opens.
- **Drag a deck file** from Finder or Explorer onto the window to add slides to the figure that's
  open. The same picker asks which ones.
  - Dropped on the page, the slides' objects go there, at the point you dropped them. Several
    slides' objects land a little apart. Anything parked beside a slide stays behind. On a blank
    page, see **A blank page takes the slide's size** below.
  - Dropped in the Pages list, the slides become new pages there. While you drag, a line shows
    where they'll go.
- **Copy and paste:** in PowerPoint, select slides in the slide list, or shapes on a slide, and
  copy (⌘C). Paste (⌘V) in mosaic. They come in where they were on the slide, or at the point
  you right-clicked if you chose Paste from the menu there. **Paste as picture** (right-click)
  pastes a picture of them instead. The other way, objects copied in mosaic paste into
  PowerPoint as its own shapes (see **Copying out to other apps** in [Pictures](#pictures)).
- **Drag slides out of PowerPoint** (Mac) onto the page or into the Pages list, as with a deck
  file. PowerPoint only hands over which slides they are, so mosaic reads them from the deck
  as it was last saved, and says so. Save the deck in PowerPoint first if you've changed those
  slides. If more than one deck open in PowerPoint has slides like them, mosaic asks which
  deck you dragged from. On Windows, use copy and paste instead.
  - PowerPoint lets only its own windows accept dragged slides, so mosaic watches the drag
    itself. While the pointer is over mosaic's window, the page or the Pages list shows where
    the slides will go. When you let go, the slide flies back to PowerPoint, as it does whenever
    PowerPoint thinks a drop was refused, but the slides still come into mosaic.
    *Bringing in the slide…* shows on the page while the deck is read, which takes a few seconds
    the first time for a big deck.
  - If you press Escape to cancel a drag while it's over mosaic's window, the slides still
    come in when you let go. Undo (⌘Z) takes them out.

**A blank page takes the slide's size.** Slides added to a page with no objects on it (guides don't
count), whether pasted, dragged or picked from a dropped deck, make that page the first slide: it
takes the slide's size, and the slide's objects sit where they were on the slide. Any other slides
become new pages after it. The page keeps its name and guides. On a page that already has
objects, the slides' objects are added at the point you dropped them, and the page keeps its size.
Copied shapes, rather than whole slides, never change the page's size.

Slides or shapes added to a figure come out again with one undo, which also puts back a blank
page's size.

**Pictures** are relinked to the original figure files where they can be found, so the PDF or SVG
your R code saved is used instead of PowerPoint's copy. mosaic looks in the nearest folder
called **Figures** above the deck (where R notebooks usually save plots), or else in the deck's own
folder. For pasted shapes it looks near the deck they came from. Pasted slides don't say which deck
they came from, so on a Mac it looks near each deck PowerPoint has open. It also looks near the
figure you're working on.

Opening or dropping a deck shows a report of what came across and anything that couldn't. Pasting
shows one only when something couldn't come across.

## AI agents

The **AI Agents** tab lets you ask an AI agent to work on your figure's files: re-make a plot with
different colours in the R script that draws it, rename a set of files, explain what a script
does. It doesn't bring an AI of its own. It talks to an agent program you already have on your
computer, signed in with your own account: **Claude Code**, **Codex**, **Gemini CLI**, or a
command of your own. mosaic runs it in the background, in the folder your figure is saved in.

**It's optional.** The tab is there from the start, but nothing is sent anywhere and no agent runs
until you send a message. To turn it off, untick **AI agents** in **Settings ▸ AI agents** (⌘,):
the AI Agents tab, the chat, its menu items and its commands all go, any agent that's working
stops, and mosaic doesn't look for agent programs any more. Tick it again to bring it all back.

The tab, after View:

- **Agent:** **Chat** shows the chat in the right-hand panel, on an **AI agents** tab beside
  **Properties** (click Chat again, or the Properties tab, to go back). Beside it, choose which
  agent program to use, from those mosaic found on this computer. With none found, the chat says
  so, with a link to each one's install page.
- **Model:** which model the agent program uses, and below it, for a program that has one, its
  **effort** (how much it thinks before it answers: more is slower and uses more of your plan).
  **Default** is the program's own setting, and says what that is where mosaic can read it, such
  as "Default (High)". **Other…** takes a model's name typed in. Rest the pointer on a choice for
  what it means. Both apply from your next message.
- **What it may do:** a slider with four steps, from the most careful to the least. Rest the
  pointer on a step for what it means.
  - **Look only:** it reads files and answers. It changes nothing and runs no commands.
  - **Ask me first** (where it starts): it asks you before it changes a file or runs a command.
    Each question shows in the chat with **Allow** and **Deny**.
  - **Edit files, ask before commands:** it changes files in the figure's folder by itself, and
    asks before it runs a command.
  - **Work on its own:** it changes files and runs commands without asking you. mosaic asks you
    once before allowing this, since the agent then works with your account's access. Use it only
    for work you'd let it do unwatched.

  Some programs can't ask questions inside mosaic: with Codex and Gemini CLI, **Ask me first**
  only looks, and **Edit files, ask before commands** is greyed out (the slider skips it and says
  why). The step applies from your next message.
- **Conversation:** **New conversation** starts again, clearing the conversation so far; **Stop**
  stops what the agent is doing now (Escape in the chat does too). Each is greyed while it would do
  nothing.
- **Settings** opens Settings ▸ AI agents.

**Chatting:** type in the box at the foot of the chat and press **Return** to send (Shift-Return
for a new line). The agent sees which figure is open and the objects you have selected (by their
names in the Objects list), and works in the figure's folder; the line under the box says which
folder. Save a figure before chatting about it: an unsaved figure has no folder yet, so the chat
says so and **Send** waits until it's saved. Its answers, the files it reads and changes, and the
commands it runs show in the chat as it works. The next message carries on the same conversation.

**When the agent changes files:**

- A **placed plot** whose file it re-makes updates on the page, as it does when your R script
  saves it again; Undo (⌘Z) puts the picture back.
- If it changes **the figure's own file**, mosaic asks when it has finished: **Open the File's
  Version** shows its version in the window (Undo puts yours back), or keep yours. If you keep
  yours, the file's version isn't lost: the next save keeps it first, in [History](#history), on or
  off (a file that isn't a figure any more is copied beside it as “… (changed outside mosaic
  <date>)”), and the status bar says so.

**Settings ▸ AI agents**, while it's on, lists each agent program mosaic found and where (with a
box for its place, if mosaic can't find it) and **Look Again**; a **custom command** (its name and
command line; **What mosaic expects of the program** explains what it's sent and what it should
answer); and the **Activity** list: what was sent to an agent, what you allowed or refused, and
what it changed, never what was said.

Closing a window stops the agents it started; quitting mosaic stops them all.

## Settings

The gear button (⌘,):

- **Theme:** how the interface looks. Click a picture to switch at once:
  - mosaic's own Light, Dark and High contrast;
  - a dozen code-editor themes: Textmate, Tomorrow, Solarized Light, Dawn, Xcode, Tomorrow Night,
    Solarized Dark, Monokai, Dracula, Cobalt, Material and Twilight;
  - some originals: Pistachio, Walnut, Alfalfa, Lab notebook, Blueprint, Chalkboard and Terminal.

  **Match the system** (the default) follows your computer's light and dark mode, using the
  themes you pick for **By day** and **At night**. Themes colour the interface only: the page
  stays white, so a figure looks the way it will print. Every theme keeps text readable (WCAG AA
  contrast). In the dark themes the area around the page is a dark grey, so black objects off the
  page still show.
- **Glass** (View > Glass, or the View tab's Window group): the ribbon, the tool bar, the side
  panels, the status bar and the title bar are see-through, like frosted glass, so whatever is
  behind the window shows through them, blurred, as in the Mac's own apps. The page and the canvas
  around it stay solid, so a figure's colours look as they'll print. Menus and dialogs are frosted
  over what's under them. **Standard** is the usual; **Subtle** shows less of what's behind,
  **Clear** the most, and **Off** makes everything solid as before. Every theme keeps enough of its
  own colour that its words stay easy to read over anything behind the window; the High contrast
  theme stays solid. With Reduce Transparency on (System Settings > Accessibility > Display) mosaic
  is solid whatever you choose, and with Increase Contrast nearly solid. On a Mac it's the system's
  own glass (Liquid Glass on macOS 26 and later, the frosted look of Finder's sidebar before that);
  on Windows and Linux mosaic imitates it, and Windows' Transparency effects switch turns it off.
  With glass on, the side panels, the tool bar and the canvas stand apart from each other as raised
  panes, with a little glass between them, and parts that stay put while a panel scrolls (the
  properties panel's size and tabs) are solid, so nothing scrolled shows through them.
- **Measurements:** the unit for positions and sizes (cm by default; mm, points or inches) and for
  page sizes (mm). Font sizes and line widths are always in points.
- **Interface:** text size, how small the words of a narrow panel may get (Smallest pane text), labels under toolbar buttons, the ribbon's tab following what you
  select (the selected object's tab, Home for text, Arrange for several objects: each on unless
  you turn it off), button callouts, reduced motion. With button callouts on (the default), resting
  the pointer on a button for ¾ second shows its name, its keyboard shortcut and what it does;
  move straight on to the next button and its callout shows at once, and a
  click, a key or scrolling takes it away. Off, the buttons' plain tooltips come back.
- **Rulers, grid, guides and the page edge:** what's shown, snapping, Scale text and lines, the
  page's edge over objects and dimming off the page, plots shown from their SVG copies, Fit on
  window resize, the grid's spacing and how many finer lines each square has.
- **AI agents:** the switch for the AI Agents tab (on unless you turn it off), the agent programs
  found on this computer and where, a command of your own, and the activity list (see
  [AI agents](#ai-agents)).
- **Spelling:** check spelling as you type (on unless you turn it off), the English the words are
  checked in, and the words learned, with Forget (see [Spelling](#spelling)).
- **Unsaved work:** recovery copies kept from earlier sessions, with Delete all.
- **History:** keep a history of your figures (on unless you turn it off), and every option for
  it (see [History](#history)).
- **Updates:** whether new versions install by themselves, ask first or aren't looked for; test
  versions; going back a version (see [Updates](#updates)).
- **New documents:** the page size each new document starts with (A4 unless you choose another):
  paper, a slide, a poster or a journal's figure size.
- **New objects:** default text size, line width, and panel label size and case.

<img src="images/themes.png" alt="The theme gallery in Settings" width="420">

The version number is at the bottom. Settings are kept in a `.mosaic` folder in your home
folder, along with recovery copies, History's checkpoints, downloaded updates and a cache of
rendered previews.

## Updates

mosaic updates itself, on a Mac, on Windows and on Linux. Shortly after it starts, and every few
hours while it's open, it looks on GitHub for a newer version. **Settings → Updates** chooses what happens then, and shows
the version you have, whether a newer one is ready and when it last looked:

- **Install it automatically** (the default): the new version downloads in the background, and
  the status bar says when it's ready. It installs when you quit mosaic, in about a minute (a
  few minutes when the tools mosaic uses are updated too). Click the note to see what's new,
  or **Restart now** to install it straight away: mosaic closes, installs it and opens again.
  Unsaved changes are saved first, or kept as a copy that mosaic offers back when it opens.
- **Ask me first:** the status bar says a new version is out, and nothing downloads or installs
  until you click **Update now**. **Skip this version** waits for the one after it.
- **Don't check for updates:** mosaic doesn't look. **Check for updates** (in the mosaic
  menu on a Mac, or type it in the command search, ⌘⇧P) still looks when you ask.

More:

- **Test versions:** **Get test versions too** installs versions that are newer but less tried,
  before everyone else gets them. Switch it off to wait for the full releases.
- **Going back:** if a new version breaks something, **Go back to** (the version before) in
  Settings → Updates installs that version and opens mosaic again. Automatic updates then
  skip the version you went back from; the one after it installs as usual.
- **What's new** shows once after each update.
- **Every update is checked.** Each release is signed with mosaic's release key, and
  mosaic installs only a release whose signature matches. Anything else is refused.
- **No GitHub account needed.** mosaic's repository is public, so updates download without
  signing in. Only if GitHub ever turns mosaic away (a busy shared network, say) does mosaic offer
  **Sign in for updates** in the status bar (or **Sign in to GitHub…** in Settings → Updates):
  click it, then **Copy the code and open GitHub**, paste the code and click **Authorize**. The
  sign-in is kept in the Mac's Keychain or Windows' Credential Manager; **Sign out of GitHub**
  forgets it.
- **Documents saved by a newer version.** A document records which version of mosaic saved
  it. Opened in an older version (say, by a co-author who doesn't update), mosaic says so:
  things that version doesn't know about may not show, and saving over the document could lose
  them. Update first, or save your changes as a copy (**Save as**).
- **Several mosaic windows open** (Windows): the update installs when the last one closes.

Copies of mosaic installed before it updated itself need one last update by hand: version 0.1.0
anywhere, and on Linux any version before 0.3.0. Run the one-line installer from the README again,
or download the newest release and run its installer; your settings and figures are kept.

## Keyboard shortcuts

Press **?** in mosaic for this list.

| Action | Mac | Windows |
|---|---|---|
| New, Open, Save, Save as | ⌘N, ⌘O, ⌘S, ⌘⇧S | Ctrl+N, Ctrl+O, Ctrl+S, Ctrl+Shift+S |
| Close the window | ⌘W | Alt+F4 |
| Export, Check before export | ⌘E, ⌘⇧E | Ctrl+E, Ctrl+Shift+E |
| History, Save checkpoint, Compare with a checkpoint | ⌘⇧H, ⌥⌘S, ⌥⌘C | Ctrl+Shift+H, Ctrl+Alt+S, Ctrl+Alt+C |
| Undo, Redo | ⌘Z, ⌘⇧Z | Ctrl+Z, Ctrl+Y or Ctrl+Shift+Z |
| Cut, Copy, Paste, Duplicate | ⌘X, ⌘C, ⌘V, ⌘D | Ctrl+X, Ctrl+C, Ctrl+V, Ctrl+D |
| Transform again (repeat the last move, resize or turn) | ⌘⇧D | Ctrl+Shift+D |
| Copy style, Paste style | ⌘⇧C, ⌘⇧V | Ctrl+Shift+C, Ctrl+Shift+V |
| Make clipping mask | ⌘7 | Ctrl+7 |
| Bold, Italic, Underline | ⌘B, ⌘I, ⌘U | Ctrl+B, Ctrl+I, Ctrl+U |
| Bigger text, Smaller text | ⌘⇧>, ⌘⇧< | Ctrl+Shift+>, Ctrl+Shift+< |
| Superscript, Subscript (while typing) | ⌘⇧=, ⌘= | Ctrl+Shift+=, Ctrl+= |
| Search commands | ⌘⇧P or ⌘/ | Ctrl+Shift+P or Ctrl+/ |
| Check spelling | ⌥⌘L | F7 |
| Delete | Delete | Delete or Backspace |
| Select all | ⌘A | Ctrl+A |
| Group, Ungroup | ⌘G, ⌘⇧G | Ctrl+G, Ctrl+Shift+G |
| Bring to front, Bring forward | ⌘⇧] or ⌘⇧F, ⌘] | Ctrl+Shift+] or Ctrl+Shift+F, Ctrl+] |
| Send backward, Send to back | ⌘[, ⌘⇧[ or ⌘⇧B | Ctrl+[, Ctrl+Shift+[ or Ctrl+Shift+B |
| In the Objects list: forward, backward | ⌥↑, ⌥↓ | Alt+↑, Alt+↓ |
| In the Objects list: into the group above, out of its group | ⌥→, ⌥← | Alt+→, Alt+← |
| In the Objects list: open or close a group | →, ← | →, ← |
| Menu for the selection | Right-click, Control-click or Shift+F10 | Right-click, Shift+F10 or the menu key |
| Zoom in, Zoom out, Fit page in window, True size | ⌘+, ⌘−, ⌘0, ⌘1 | Ctrl+Plus, Ctrl+Minus, Ctrl+0, Ctrl+1 |
| Centre page (keeping the zoom) | ⌘⇧0 | Ctrl+Shift+0 |
| Rulers, Grid, Guides | ⌘R, ⌘', ⌘; | Ctrl+R, Ctrl+', Ctrl+; |
| Preview: only what's on the page, no guides or grid | W | W |
| Refresh all pictures from their files | ⌘⇧R | Ctrl+Shift+R |
| Snap on or off | ⌘⇧; | Ctrl+Shift+; |
| Select, Text, Panel label | V, T, P | V, T, P |
| Line, Arrow, Pen, Freeform | L, A, B, N | L, A, B, N |
| Rectangle, Rounded rectangle, Ellipse | R, U, O | R, U, O |
| Shapes menu | S | S |
| Fill an enclosed area | F | F |
| Callout | C | C |
| Leader line to a label | ⇧C | Shift+C |
| Insert picture | I | I |
| Eyedropper: pick a colour from the page (Escape cancels) | ⇧I | Shift+I |
| Add page | ⌘⇧N | Ctrl+Shift+N |
| Settings, Help | ⌘, (comma), ? | Ctrl+, (comma), ? |

In a text field, the editing keys (⌘A, ⌘C, ⌘V, ⌘Z…) work on the text, and Save, Open, New and
Export still work, saving what you've typed.

**On the page:**

- Tab / Shift+Tab: select the next or previous object.
- ⌘-click (Ctrl-click) or Shift-click: add an object to the selection, or take it away.
- Drag on empty page: select what's inside the box; with ⌘ or Shift, added to the selection; with
  Option (Alt), everything the box touches.
- Arrow keys: move by one step, which follows the zoom (the status bar shows it); Shift: 10 steps;
  Option (Alt): a tenth of a step. Option+Shift+arrows: resize by one step.
- ⌘ (Ctrl) + arrows: move the words in the selected shapes, text boxes or title tab 0.1 pt the way the arrow
  points, without moving them; with Shift, 1 pt.
- Enter: edit text, or crop a picture. Escape: finish, deselect, or cancel a drag.
- With a drawing tool chosen, Enter places a 2 cm shape in the middle of the view.
- While dragging: Shift keeps lines straight and shapes square; Option (Alt) duplicates;
  ⌘ ignores snapping (and leaves line ends unattached).
- Space + drag, or scroll: move around, past the page's edges too, as far as keeps a little of the
  page and what's beside it in view. ⌘ + scroll, or pinch: zoom. ⌘0 fits the page in the window;
  ⌘⇧0 centres it at the zoom it has.

## Accessibility

- Every tool and setting is a labelled control you can reach with the keyboard. The toolbar, tabs,
  menus and lists move with the arrow keys; Tab moves between groups. Shift+F10 opens the
  right-click menu for whatever has the focus.
- Screen readers hear what's selected, where it is, and what each action did. Pictures can carry
  a description.
- **Describing a figure for readers who can't see it (alt text):** with nothing selected, the
  Page panel has **Description (alt text)**. Say what the figure shows in a sentence or two
  ("Bar chart: treated plants are 30% taller than controls at day 14"). It's saved with the
  figure and written into the SVG export (as its description) and the PDF export (as its
  Subject), which is where journals' submission systems and screen readers look. A manuscript
  written in prose picks it up for its accessible PDF, so it's typed once.
- **Settings:** interface text size, a High contrast theme (and every other theme meets WCAG AA
  contrast), labels under toolbar buttons, reduced motion. The system's dark mode, contrast and
  reduced-motion settings are followed too.

## Command line

mosaic can also run from a terminal, with its conda environment active
(`conda activate mosaic`):

```sh
mosaic                                    # open the app
mosaic figure.mff                         # open a document (an older figure.mosaic too)
mosaic export figure.mff -f pdf,svg,png --dpi 600
mosaic build figure.mff -f pdf,png        # read every linked plot again from its file, then export
mosaic info figure.mff                    # its pages, their sizes, descriptions and panel labels (--json for other programs)
mosaic import-pptx deck.pptx --slides 13  # PowerPoint slides -> deck.mff
mosaic --browser                          # use a web browser instead of the app window
mosaic update                             # look for an update (--install installs it)
```

### Figures that rebuild themselves

`mosaic build` is `mosaic export` with one step first: every linked plot is read again from its
file, as **Refresh All Pictures** (⌘⇧R) does in the app, each keeping its place (one whose file
changed size goes to 100% of it, with its old crop and scale kept for **Restore previous
adjustments** in the app). Run it
at the end of the script that makes the plots and the finished figure follows the data, without
opening mosaic:

```sh
Rscript make_plots.R && mosaic build birch_figures.mff -f pdf,png
```

The document itself is left as it is; add `--save` to save it with the new plots too (with
[History](#history) on, the save keeps a checkpoint; its first save keeps the file as it was
first). A plot whose file isn't found uses the copy
stored in the document, with a warning. `--journal`, `--pages`, `-o` and the rest work as for
`mosaic export`, and `--json` reports what changed.

**From R**, the [ggenomics](https://github.com/matthewwdavis/ggenomics) package has two helpers:

```r
# Saves plot.pdf, plot.png and plot.svg at one size (whole points, so mosaic takes the three as
# one picture), each written under a temporary name first so an open mosaic never reads half a file
save_for_mosaic(growth.plot, "./Figures/growth/birch_growth", width = 60, height = 45, units = "mm")

# Runs `mosaic build`: returns the exported files
mosaic_build("./Figures/birch_figures.mff", formats = c("pdf", "png"))
```

With the figure open in mosaic, the first is enough: mosaic notices the new files within a
couple of seconds and updates the plot where it is.

### In a web browser

`mosaic --browser` runs the same editor in your web browser instead of mosaic's own window.
It's the way to use mosaic on a computer without a desktop, and a fallback anywhere the app
window won't open. Files are opened and saved by typing their path (there's no file chooser),
and drags from PowerPoint and the system clipboard's pictures aren't available; everything else
works the same.

**On a cluster or another remote computer**, where your plots are, run mosaic there and look at
it from your own computer through an SSH tunnel:

```sh
# 1. On the remote computer (in its mosaic environment): pick a port, say 8765
mosaic gui --browser --port 8765
#    It prints an address like http://127.0.0.1:8765/3f9c.../ui/index.html and keeps running.

# 2. On your own computer, in another terminal: carry that port over SSH
ssh -N -L 8765:127.0.0.1:8765 you@cluster.example.edu

# 3. Open the printed address in your own browser.
```

The address holds a key that's new each time mosaic starts, and mosaic answers only on the
remote computer itself, so nobody else on the cluster can open your figures without that
address. Paths you type are the remote computer's. Press Ctrl+C in the first terminal to stop.

## Troubleshooting

**Moving a dialog.** Any dialog (Export, Settings, Check…) can be dragged by its title, to see the
figure under it. Once moved, the figure behind it is no longer dimmed. Double-click the title to put
the dialog back in the middle.

**Reporting a problem.** Choose **Help ▸ Report a Problem** (on Windows and Linux: press **?**
for the help window, then **Report a Problem…**; or type "report" in Search Commands). Say what
happened in the box if you like and click **Save Report**. mosaic puts `mosaic-report-….zip` on
your Desktop: its version and the versions of the libraries it uses, your operating system, how
it was installed, your settings, and the last messages it logged (errors it met, mostly). It
holds no figures, pictures or documents and no names of your files or folders; your home
folder's path is written `~`. Open the ZIP to see exactly what's in it, then attach it to the
problem form or an email.

**The Mac installer won't open.** macOS blocks scripts downloaded from the internet until you
allow them. After the warning, open **System Settings → Privacy & Security** and click **Open
Anyway**. Or run it in Terminal: type `bash `, drag `install-mac.command` into the window, and
press Return.

**Windows says it protected your PC.** Click **More info**, then **Run anyway**. Make sure you
extracted the ZIP first and are running the installer from the extracted folder.

**The installer stopped with a message.** It says which step failed. Most often it's the internet
connection or disk space. Fix that and run the installer again; it carries on from where it got
to. If it keeps failing, [report a problem](https://github.com/matthewwdavis/mosaic/issues/new?template=problem.yml)
and paste the last lines of the installer's window.

**An update didn't install.** The status bar says so: click it for the reason, and **Show the log**
for the installer's messages. mosaic tries again when you next quit it, and after a second
failure waits for you to click **Try again now**. You can always update by hand: download the
newest release and run its installer. If it keeps failing, [report a problem](https://github.com/matthewwdavis/mosaic/issues/new?template=problem.yml)
with the log attached.

**Updates say mosaic can't reach its releases.** Check the internet connection. On a shared
network GitHub sometimes turns away requests that aren't signed in: use **Sign in to GitHub…** in
Settings → Updates (any GitHub account works), or run the README's one-line install again.

**A picture says "Linked file not found".** The file has moved or been renamed. The picture uses
the copy stored in the document, so nothing is lost. Use **Replace…** to link it to the file's new
location.

**Text looks different from my R plot.** mosaic shows placed files exactly as they are.
If R saved Helvetica without embedding it, mosaic embeds it on export, using Arial (same
widths) if Helvetica isn't on your computer.

**Something else.** Please [report a problem](https://github.com/matthewwdavis/mosaic/issues/new?template=problem.yml),
with a screenshot if you can.

## Removing mosaic

**Mac:** drag **mosaic** from Applications to the Trash. To remove what it installed too, open
Terminal and run `~/miniforge3/bin/conda env remove -n mosaic` (use your own conda if you
had one before). If the installer installed Miniforge and you don't use conda for anything else,
delete the `miniforge3` folder in your home folder. Settings, recovery copies and downloaded
updates are in `~/.mosaic`; the GitHub sign-in is the "mosaic GitHub sign-in" item in
Keychain Access. From when mosaic was called FigAssemble, there may also be a `~/.figassemble`
folder and a "FigAssemble GitHub sign-in" item; mosaic copied what it needed from them.

**Windows:** delete the mosaic shortcuts from the desktop and Start menu. So that `.mff`
and `.mosaic` files and decks no longer open in mosaic, run these two lines in a Command Prompt:

```bat
for %k in (.mff .mosaic .figasm mosaic.Document mosaic.Deck) do reg delete HKCU\Software\Classes\%k /f
for %e in (.pptx .pptm .potx) do reg delete HKCU\Software\Classes\%e\OpenWithProgids /v mosaic.Deck /f
```

Run `%USERPROFILE%\miniforge3\Scripts\conda.exe env remove -n mosaic` in a Command Prompt. If the
installer installed Miniforge, you can uninstall it under **Settings → Apps**. Settings, recovery
copies and downloaded updates are in `%USERPROFILE%\.mosaic`; the GitHub sign-in is the
"mosaic GitHub sign-in" entry in Credential Manager (Windows Credentials).
