# Roadmap

## First version

- [x] Repository, environment, design decisions
- [x] Engine: geometry (DrawingML presets, arrowheads, dashes), fonts, PowerPoint-compatible text layout
- [x] Assets: probing, sibling variants (PDF/SVG/PNG under one name), cache, linked + embedded
- [x] Export: PDF (placed PDFs unchanged, lossless images, embedded font subsets), SVG (inline, scoped),
      PNG/TIFF/JPEG via PDFium; CMYK and EPS via Ghostscript (opt-in)
- [x] .mosaic document file; command-line export
- [x] PowerPoint importer (test slide: a manuscript figure slide), relinking to R originals
- [x] Linear gradient fills (PDF shading + soft mask, SVG linearGradient)
- [x] Embed fonts missing from placed PDFs (R's pdf() Helvetica) without touching drawing instructions
- [x] App window: canvas, selection, move/resize/rotate, snapping, crop, text editing, drawing tools,
      panel labels, inspector, pages, objects list, undo/redo, drag and drop (link + embed, Shift-drop
      to replace), clipboard, linked-file refresh, autosave and recovery, export dialog
- [x] Pre-export check (smallest text after scaling, image resolution, conversions, missing links)
- [x] Accessibility, first pass: labelled controls, keyboard operation of the page and lists,
      screen-reader announcements, interface text size, light/dark/high-contrast, reduced motion
- [x] Mac launcher app (`packaging/macos/make_app.py`)
- [x] Editor self-test in headless Chrome and in the app's WebKit window (now 137 checks)
- [x] Curved arrows and lines: smooth curve through draggable points (centripetal Catmull-Rom),
      add/remove points on the page or in the panel, straight-segment mode, PowerPoint arcs
      convertible on demand ("Make editable curve")
- [x] Outlines in a second colour around arrows and shapes; hex codes beside every colour
- [x] Shapes menu: 88 PowerPoint shapes (rectangles, basic shapes, block arrows, stars,
      brackets and braces, equation symbols) drawn from PowerPoint's published formulas, with
      yellow adjust handles; all 187 presets import from .pptx as themselves
- [x] Corner rounding for every straight-edged shape; rounded arrowheads (tip stays on the end point)
- [x] Rulers, a grid and per-page guides; snapping to guides, the grid, objects and equal gaps,
      with a Snap button, ⌘/Ctrl-drag and Escape to override it
- [x] Even dashes: a dash or dot on every corner, bend and line end, whole repeats between them,
      no seams on curves (PowerPoint's corner crowding fixed); per-object switch back
- [x] Faster yellow-handle drags (one request per step, no 30 ms wait)
- [x] Recovery copies can be deleted (recovery offer and Settings, with warnings)
- [x] Ribbon tabs (Home, Arrange, View), drawing tools beside the page, tabbed properties panel
      with folding sections
- [x] Align and distribute as in Illustrator (key object, exact gaps, align to page)
- [x] Connectors: line ends attach to corners, side middles and dashes, and follow their objects
- [x] Docs for collaborators: README (install, quick start, feedback), step-by-step tutorial and
      user guide with screenshots from the real editor (`tools/doc_shots.py`), sample plots in
      `examples/`; one-step installers for Mac and Windows (Miniforge if needed) tested on fresh
      machines in CI; GitHub issue forms for problems and ideas
- [ ] First real use: feedback round (in progress)
- [ ] Windows: try the app window and the installer on a real machine (the installer runs in CI)

## Illustrator-style and figure tools (asked for 2026-10-31)

The author's choices are in brackets.

- [x] Outlines under see-through lines and arrowheads kept off them (like see-through fills)
- [x] Colour-blind preview of the page (deuteranopia, protanopia, tritanopia, greyscale), never exported
- [x] Smart duplicate on ⌘D (a moved copy sets the offset for the next) and Transform Again on ⌘⇧D [both]
- [x] Copy style / Paste style (⌘⇧C / ⌘⇧V) and a Format Painter button [everything that applies]
- [x] Match sizes: same width / height / size, keeping proportions
- [x] Find and replace fonts
- [x] Document swatches, linked (editing one recolours its objects), saved in the figure plus a
      personal library; colour-blind-safe palettes (Okabe-Ito, Paul Tol) [linked; figure + library]
- [x] Text styles, linked, with changes to one text kept as overrides [linked]
- [x] Isolation mode: double-click a group to edit inside it, nested too [Illustrator's way]
- [x] Crop pictures to a shape, and clipping masks for any objects [both]
- [x] Pathfinder: unite, minus front, intersect, exclude, with exact curves (skia-pathops) [exact]
- [x] Scale bars that stay right when the picture is resized or cropped; scale typed as a pixel
      size, measured from a known length, or read from TIFF / ImageJ / OME metadata [all three]
- [x] Zoom insets: a box on a picture, an enlarged copy of that area, lines between, kept in step
- [x] Significance brackets: a bracket with asterisks or a p-value, tidy heights and gaps

## Ideas from other figure tools (asked for 2026-10-31, second round)

The author's choices are in brackets.

- [x] Pathway arrowheads: bar (inhibition), half arrow, open circle, open triangle [all four]
- [x] Superscript and subscript (⌘⇧= / ⌘= while typing, and buttons) and a symbol picker [PowerPoint's keys]
- [x] Command search: type to find and run any command [⌘/]
- [x] Command search shared with prose (labapp's web/cmdsearch.js): ⌘⇧P as well as ⌘/, each
      command's menu shown, letters in order find one, the ones used last on top [2 Dec 2026]
- [x] Distances on hover: hold Option with something selected to see its distance to what's under the pointer
- [x] More in Check: the thinnest line, placed plots' lines included, and the figure's size against the
      journal's limits [placed plots too]
- [x] Panel labels that stay with their panel (a picture or group) [attached automatically]
- [x] Snapping to placed plots' axis and frame lines and their visible edges [no tick marks]
- [x] Grid layout: rows and columns with set gaps, kept when a panel changes [keep sizes, align top left]
- [x] Symbols: one object used many times, edited once [copies scale lines and text; edited in place]
- [x] Object styles: named, linked line and shape styles, like text styles
- [x] Equations: LaTeX maths drawn as real text [matplotlib mathtext]
- [x] Figure report: each panel's source, copies, size, scale, crop, turns, resolution and scale
      [HTML, Markdown, CSV and PDF offered, none ticked by default]
- [x] Pen tool and point editing; elbow connectors
- [x] Export to editable PowerPoint [what PowerPoint can't draw goes in as exact SVG pictures]

## Feedback (asked for 2026-11-01)

The author's choices are in brackets.

- [x] Drag objects in the Objects list to change what's in front [groups open in the list, and rows
      drag into and out of them; the rows slide apart; the page shows the new order while dragging;
      the Pages list drags the same way; rows dropped on a page in the Pages list move there]
- [x] Open a chosen slide of a deck, and bring slides into an open figure [a slide picker with a
      picture of each slide, one or several chosen; a deck dropped on the page puts the slides'
      objects there, dropped in the Pages list makes them pages there; slides and shapes copied
      in PowerPoint paste as objects; slides dragged out of PowerPoint (Mac) come from their deck
      as last saved, since PowerPoint hands over only which slides they are]
- [x] The Mac menu bar says mosaic, not python, and has the menus a Mac app has [File,
      Edit, View, Window and Help, with the shortcuts; not Insert or Arrange; Mac only, as the
      ribbon does this job on Windows]
- [x] Slide drags out of PowerPoint actually come in: PowerPoint refuses them to other apps, so
      mosaic follows the drag itself [take them anyway, though the slide flies back]
- [x] A blank page takes the size of the slides put on it, pasted, dragged or from a dropped deck
      [any page with no objects; it becomes the first slide, and more slides become pages after it]
- [x] Arrow keys move less when zoomed in and more when zoomed out [round steps in the panels'
      units; Shift, Option and Option+Shift scale with it; the status bar shows the step and a
      click there switches to a fixed 1 pt]
- [x] Tests for linked files updating, for rolling out to early adopters; they found that undo
      couldn't get past an update from a file (the next look put it back), so an undone update now
      stays undone until the file is saved again
- [x] Updates for early adopters: mosaic looks for new versions on GitHub, installs them when
      it quits (or asks first, or not at all), and checks each one's signature [private repo with
      a one-time GitHub sign-in, ready to go public; a release command with a key backup; going
      back a version, test versions first, a warning for documents from newer versions]
- [x] Ready for a public license: MIT code, CC BY 4.0 docs, THIRD_PARTY_NOTICES.md for what
      comes from others [icons after Feather and Lucide credited, theme authors credited,
      Ecma's notice for the shape formulas; mentions of unpublished work reworded]
- [x] ⌘-click (Ctrl-click) adds objects to the selection on the page [as in Keynote, PowerPoint
      and the Finder: a ⌘-drag still moves without snapping, now the whole selection; a ⌘-click
      on a selected object takes it away only if let go without a drag]; also a box with Option
      held takes what it touches, and Select Same (fill colour, line colour, line width, fill and
      line, font, font size, text colour, kind of object) [chosen over Shift-click runs and
      Shift+arrows in the Objects list]
- [x] Double-clicking a .mosaic in Finder or Explorer opens it (the Mac app owns the type; the
      Windows installer registers it for the account), and each document has a window of its own:
      New, Open and Open Recent open a new window unless the front one is blank, a document open
      already comes to the front, closing the last window quits [the author's choices, over replacing
      the figure and over staying open with no windows]; decks have mosaic under Open With; a
      .mosaic dropped on the window adds its pages; rulers, grid, guides and snap are each
      window's own
- [x] Slide and poster sizes beside paper: 16:9, 4:3 and 16:10 slides, 48 × 36 in and A0
      posters; a Size menu in the Home tab, whatever is selected (journals' sizes too, Swap, Custom
      size…); the size new documents start at, in Settings [the author's choices]
- [x] Colour vision side by side: the page normally and with each preview at once (View tab),
      and the previews in command search ("colour blind", "color blind", "deuter") [the author's
      choices, over a shortcut stepping through them]
- [x] Deleting the only page leaves an empty page like it (size, background, guides) instead of
      refusing; one with objects asks first, as any page does [the author's choices]
- [x] Export and Figure report close by themselves once the files are written; a note over the
      page names them, with Show in Finder and any warnings [the author's choices: the note, closing
      even with warnings, the report too]; fonts embedded for placed PDFs are a plain line that
      doesn't keep the note open
- [x] Pictures for every Style-tab list (shape, fill, line, dash, ends, corners, arrowheads and
      sizes, outline sides and gaps, route): picture menus, drawn by the engine where exactness
      matters; outline sides on everything (Left side and Right side on lines and open shapes,
      Both sides on fills with no line); lists that change nothing yet greyed out with the reason
      [the author's choices]
- [x] Click a ruler for a guide at that spot (top: vertical, left: horizontal), rounded to a fine
      step of its ticks, with a preview while pointing; drags out of a ruler stay as they were;
      right-click a guide or its ruler mark: Remove guide, Remove all guides, Hide guides
      [the author's choices]
- [x] Corner pictures on a thick line's outline (square, rounded, cut across); in the pictures,
      colours too faint against the menu drawn grey (black in dark themes, white or pale yellow
      in light ones) [the author's choices]
- [x] Journal styles: a page's journal gives its panel labels the journal's look (case, brackets,
      font, size, bold; measured from published figures where the guidelines don't say) and Check
      its text sizes and fonts; switching journals keeps hand changes [the author's choices]
- [x] Journal checks: Check holds each page to its journal's line widths and to its resolution for
      each kind of picture (photo, photo with text or lines, line art; guessed from the pixels, set
      on the Picture tab), and the Export window flags formats, resolution, colour, fonts and
      transparency the journal doesn't take, and files too big [line widths, resolution and export;
      guessed kind with an override; the publisher's rules, else mosaic's; flag, don't change]
- [x] Text section in the Home tab: style, font, size, bigger and smaller (⌘⇧> and ⌘⇧<), line
      spacing, bold, italic, underline, superscript, subscript, colour, alignment, top/middle/bottom;
      on the text boxes selected (several at once) or the highlighted words while typing (each an
      undo step); selecting text shows Home and the tab before comes back (switch in Settings);
      ⌘B, ⌘I and ⌘U on selected boxes [the author's choices]
- [x] Closing with unsaved changes asks Save, Don't Save or Cancel, naming the figure, in a sheet on
      its window (on Windows, a message box); quitting asks about each unsaved figure in turn;
      Don't Save keeps an up-to-date recovery copy [the author's choices]
- [x] Fill reaches the middle, inner edge or outer edge of its lines, for shapes and area fills
      (shows through dashed, dotted or see-through lines) [the author's choices]
- [x] Clicks go through shapes with no fill (or a clear one), which are picked by their line or
      text; shapes are picked by their real outline; a selected empty shape drags from inside
      [the author's choices]
- [x] Drag a page from one window's Pages list into another window: a copy goes in, where a
      line shows in its Pages list or after the page showing (Mac) [the author's choices]
- [x] The area around the page works like the page: scroll past its edges, select, move, resize,
      draw, drop and paste there, park objects wholly off it (left out of every export); a click
      picks an object anywhere it shows [the author's choices]
- [x] Zoom insets as rounded rectangles, ellipses and circles: ▾ beside Zoom inset and a Zoom shape
      list later; box and inset share the shape unless told not to; the lines touch both outlines
      [the author's choices]
- [x] Renamed mosaic, always lower case, inside and out (package, command, settings, app id,
      GitHub repo, folder); documents save as .mosaic and .figasm ones still open; settings and
      recovery copies copied over from ~/.figassemble once; a new icon, figure panels fitted
      together as a mosaic [the author's choices]
- [x] Documents are .mff ("mosaic figure file", 2026-11-16); .mosaic and .figasm ones open
      everywhere and save under their own names; Save As offers .mff [the author's choice]
- [x] Dangerous mode (asked 2026-11-09; the 11-04 idea of editable text from placed figures): in the
      View menu, off at launch, a red status-bar badge; a double-click lifts a plot's text out as a
      text box (anything about it editable, and movable); each placed copy its own; edits re-applied
      when R saves the file again, the rest dropped and listed by Check; the file itself untouched
      [the author's choices]
- [x] Kerning (asked 2026-11-09): the font's own pairs; new text kerned at every size, a Kerning
      box on the Text tab, PowerPoint text as each run says, saved figures unchanged [the author's choices]
- [x] Refresh All Pictures (asked 2026-11-09): every linked picture on every page read again now,
      undone updates and newly saved copies included; Home tab, File menu, page menu, ⌘⇧R [the author's choices]
- [x] Arrange tab for several objects (asked 2026-11-10): two or more selected show it, text boxes
      included; one or none brings the tab before back; a Settings switch, on [the author's choices]
- [x] Aligning to the highest (leftmost…) object (asked 2026-11-10): key objects by Option-click only,
      for that selection only and never saved; Same width / height with no key match the largest [the author's choices]
- [x] Position and size always in view (asked 2026-11-10): X, Y, Width, Height above the properties
      panel's tabs, following drags, typed to change; groups scale from their top-left [the author's choices]
- [x] Dash spacing (asked 2026-11-10): the gaps between dashes and dots as a percentage of the
      style's, in the Line section; Dash menu pictures at 2 pt so dots show [the author's choices]
- [x] Several objects' styles at once (asked 2026-11-10): a Style tab for several selected or a
      group, blank (Mixed) where they differ, each change to those that can take it, groups'
      objects included, shape kind and rounding too [the author's choices]
- [x] Freeform tool (asked 2026-11-10): clicks for straight lines, drags drawn freehand and
      smoothed into curves, as in PowerPoint; beside the Pen, N [the author's choices]
- [x] Black off the page shows white in a dark theme (asked 2026-11-10): near-black too, only the
      part off the page, pictures included, never exported; a Settings switch [the author's choices];
      taken out 2026-11-11 (slow), see below
- [x] Area fills that vanished when a line was moved or an end dragged off a corner (reported
      2026-11-10): gaps up to 3.5 pt bridged; past that, a dashed outline and a note [the author's choices]
- [x] Angle snapping and typed angles (asked 2026-11-11): the rotation handle pulls onto 0°, 45°,
      90°… within 4° with the angle shown; Rotation above the tabs; a line's Angle; groups and
      several objects turned by a typed angle [the author's choices]
- [x] Typing in a shape starts in its middle (reported 2026-11-11): the editor's text sits where it
      will be drawn, at the top, middle or bottom of the shape
- [x] Slow in a dark theme (reported 2026-11-11): black off the page in white taken out; the dark
      themes' area around the page is a dark grey instead (High contrast stays black) [the author's choice]
- [x] Double-clicking to highlight while typing put back the text from before (reported 2026-11-11)
- [x] Crop pictures to shapes and sizes (asked 2026-11-11): aspect ratios (PowerPoint's and
      custom, corners keeping it), a typed width or height from the middle, a shape drawn over
      the picture (used up, its line the border), and a Crop ▾ menu on the Figure tab [the author's
      choices]
- [x] Guides can be grabbed over objects (reported 2026-11-12); Shift, ⌘ and Option still reach
      the object, and a rule lying along a guide is picked first [the author's choices]
- [x] Line ends attach where meant (reported 2026-11-12): corners before dash points, shapes before
      other lines' ends at one spot, ends on dashes kept by place when the dashes change, and no
      moves before a shape's own points are known [the author's choices]
- [x] Extra small and extra large line ends (asked 2026-11-12): 3 and 16 pt on a thin line; a
      picture in PowerPoint exports [the author's choices]
- [x] Rotate 90° and flip for every object (asked 2026-11-12), lines, groups and several objects
      included: in the Arrange tab, the right-click menu and the properties panel; the selection as
      a whole, flips as seen on the page, text boxes kept readable [the author's choices]
- [x] Seeing the page's edge under a picture (asked 2026-11-13): the edge drawn over objects, what's
      off the page dimmed (both on at first), and Preview (W): only what's on the page, no guides
      or grid [the author's choices]
- [x] Renaming the file from the title bar (asked 2026-11-13): double-click the name for a Rename
      dialog; right-click for Rename…, Show in Finder, Copy File Path and its folders; File ▸
      Rename…; a figure never saved is named, then saved [the author's choices]
- [x] Several pages selected (asked 2026-11-13): ⌘-click and Shift-click in the Pages list;
      duplicate, delete, drag, copy/cut/paste (between documents too), drop in another window and
      export them together [the author's choices]
- [x] Protection against crashes (asked 2026-11-13): recovery copy 10 s after changes and on
      switching away (was once a minute); a history of recovery copies; earlier versions of saved
      files with Browse Versions; AutoSave into the file (per figure); recovering as the document
      it was [the author's choices]
- [x] Progress while exporting (asked 2026-11-13): a filling bar with what it's on and the time
      left, settings greyed out, Keep working (the bar carries on over the page) and Stop (files
      removed); the figure report, Check and Refresh all pictures too [the author's choices]
- [x] Scale bars (asked 2026-11-17): measure a picture's scale again (from the bar's tab too),
      with the last line shown and its length offered; correct the measured length; remove a
      scale to start over; the label's font, italic and text style; turning a bar (its label
      with it); the gap from bar to letters, typed or dragged by a handle [the author's choices]
- [x] Round ends for scale bars (asked 2026-11-17): an option (square stays the default), the
      rounded tips at the length's ends [the author's choices]
- [x] Figure-tab objects with what lines and shapes have (asked 2026-11-17): outlines for scale bars
      and brackets (round the bar or lines, and on its own switch round the text), the full Line
      section for brackets and picture borders (an outline round the border too), scale bar
      transparency, bracket labels as scale bar labels (font, italic, text style, gap and its
      handle), quick-set p-values beside the stars, copy/paste style and the Format Painter,
      several at once with Mixed, Select Same [the author's choices]
- [x] Bracket labels with only the p in italics (asked 2026-11-18): quick-set p-values as the page's
      journal writes P values (house_style.p; a figure-wide p/P switch), following journal changes
      while still as set; labels typed in on the page with the Home tab's text tools on highlighted
      letters; the Label text box for every label, keeping letters' formatting [the author's choices]
- [x] Typing in a shape shows the Home tab (asked 2026-11-18): every Text section tool on the words
      typed in a rectangle, ellipse or other shape, the tab before back when typing ends; a shape
      only selected keeps the tab [the author's choices]
- [x] Names kept as typed (asked 2026-11-19): no automatic capitals or corrections from the Mac's
      typing settings in any one-line field (page names, the document's Title, swatch/style/symbol
      names…); text boxes and notes unchanged; default names (Page 1, Untitled figure) kept
      [the author's choices]
- [x] Scale bars drawn (asked 2026-11-19): the Scale bar button is a tool, the draw cursor over the
      picture selected (or a click picks one); a drag draws the bar level or upright (Shift: any
      angle), a round length (⌘: as dragged); a picture without a scale is measured as it's
      drawn; imperial units (in, ft, yd, mi), a bar's unit list converting exactly [the author's choices]
- [x] Groups and several objects resized together (asked 2026-12-01): eight handles round them all,
      corners in proportion (Shift lets go), sides stretching everything one way, pictures too;
      text sizes and line widths kept unless Scale text and lines is on (small button beside Match
      size, a box under Width and Height, View menu, Settings); several objects get X, Y, Width and
      Height; Transform Again repeats it as one [the author's choices]

## Since version 0.2.0 (2026-11-20 to 2026-12-08; not released yet)

- [x] Liquid Glass (View > Glass): the ribbon, tool bar, side panels, status bar and title bar
      see-through, the page and canvas solid [Off, Subtle, Standard, Clear; the system's own glass
      on a Mac, imitated on Windows and Linux]; over the glass, the panes stand apart as raised
      panes, and nothing scrolled shows through (shared with prose)
- [x] The ribbon shows the tab for what you select (Home for text, Arrange for several objects,
      Home when you click the empty page), each part with its own switch in Settings
- [x] Help ▸ Cite mosaic copies the reference (APA, BibTeX, RIS); the README says how to cite mosaic
- [x] The README as a landing page: a download button, how to cite, window pictures from the real
      Mac window, light and dark
- [x] Typing in a text box no longer brings the Mac's own suggestions, corrections or predictions
- [x] Area fills take no line ends (they looped with their lines); Arrange ▸ Spacing's **Gap
      across** and **Gap down** show the gaps as they are and set them
- [x] A file let go of as it comes over the window is placed, and the window never leaves the
      editor; a window back on screen (after a full-screen swipe) redraws all of itself
- [x] Button callouts: a button's name, shortcut and what it does after ¾ second (shared with
      prose; Settings ▸ Interface)
- [x] Type a zoom (status bar or View tab), and a ▾ list of zooms; zoom now goes to 4000%
- [x] Export fixes: PowerPoint line spacing, tiny objects, line ends filled to round corners,
      control characters pasted into text, large photos in SVGs, CMYK PDFs again; a failed export
      writes its whole error to the log
- [x] One test figure with every kind of object and option, exported in every format; each part of
      the editor self-test can run on its own (`tools/selftest_parts.py`)
- [x] mosaic.app runs Python inside its own program, so macOS's privacy prompts say "mosaic"
- [x] Groups and several objects resized together (see above, asked 2026-12-01)
- [x] Copy out to other apps: a copy pastes into PowerPoint as its own editable shapes, and into
      other apps as a picture cropped to the objects (PDF on a Mac, SVG, a 600 dpi PNG)
- [x] History: checkpoints of each figure, File ▸ History… (⌘⇧H) with a small picture of each,
      Save Checkpoint… (⌥⌘S), Restore and Undo Restore, Open as Copy, Drafts, thinning as they
      age, Settings ▸ History; earlier versions and recovery copies brought in
- [x] History's Compare (⌥⌘C): a checkpoint beside the figure as it is, or two checkpoints, what
      changed marked on the pages and listed in words
- [x] History's Combine: a draft's or a copy's changes brought in, anything changed in both chosen
      side by side, Undo Combine; File ▸ Combine with a Copy…
- [x] File ▸ Export with History…: one file carrying the figure's whole History, joined with what's
      there when opened
- [ ] History backups to GitHub and Restore from Backup: built and tested against a stand-in, but
      off in every copy until mosaic's GitHub app for backups is set up
- [x] Command search on ⌘⇧P (as in prose), finding commands by letters in order, the ones used last
      on top
- [x] Reset a picture to 100% when its file comes back at another size
- [x] Fit the page again when the window or a side panel changes size, at Fit (Fit on resize)
- [x] Export names files by the chosen name, says only what it's writing, and a PDF for each page
- [x] The text size and font boxes: type one in, or ▾ for the whole list; Helvetica and the
      figure's own fonts offered on every computer
- [x] Object styles: tick boxes for what each style sets
- [x] Colour tools: This figure and Recent rows in every colour menu, and the eyedropper (⇧I)
- [x] Spelling: misspelled words underlined while typing, the right-click menu, Learn and Check
      Spelling (the dictionary checker shared with prose)
- [x] Text formatting through one model of the text, from the Home tab, the keys and the panel to
      the saved document and every export
- [x] A figure's own file changed outside mosaic is kept before mosaic saves over it (in History,
      on or off; one that isn't a figure any more, beside it)
- [x] AI agents: a ribbon tab (AI Agents) with a chat beside Properties, using an agent program
      already on the computer (Claude Code, Codex, Gemini CLI or a custom command), with a slider
      for what it may do; on by default, and off in Settings ▸ AI agents leaves no trace
- [x] History the one way while it's on: nothing of the older copies (Browse Versions) is kept or
      removed then; those kept before are brought in when History is turned on and at each start
      while some wait (someone turning it on later, or copies kept with it off for a while), stay
      where they are, and Browse Versions reads them until they're all in. A figure renamed in the
      Finder before its first save with History still takes up what was brought in for it
- [x] History on by default (2026-12-09, to
      remove old code): on unless the person turns it off (someone who had turned it off keeps it
      off); one notice in the status bar for someone who used mosaic before; the older keeping
      retired (kept.py's earlier versions and copies kept while editing, their thinning, File ▸
      Browse Versions, the one-time offer to turn History on); what it kept brought in for
      everyone at each start while some aren't in yet, History on or off, and never removed; with
      History off nothing new is kept but a file changed outside mosaic; the first save with
      History keeps the file as it was first
- [x] Fuse outlines (asked 2026-12-21): a group's lines, arrows and shapes drawn as one merged
      outline by a switch in the properties panel; they stay separate, and overlap again with it off;
      the corners where they meet sharp, or rounded by a radius (Round joins); fused groups fused
      again with more, and outlined lines running into an outlined frame, as a callout's do
- [x] A Fuse panel of its own (asked 2026-12-22): whose line and fill, each line's own colour, round joins,
      the look copied to other groups, and Make permanent (ordinary shapes); Round joins on a
      freeform shape by itself too, a Pathfinder result included
- [x] Groups and several objects turned together (asked 2026-12-21): a round handle above their
      outline, with one object's snapping and keys; a group keeps its angle, its outline and size
      along its own sides, and goes back to 0; area fills stay in place as their lines turn or flip
- [x] A pivot for groups (asked 2026-12-22): the point they turn about, dragged on the page and kept
      with the group; Reset angle beside Rotation
- [x] Line ends attached to a fused group's outline (asked 2026-12-22), staying on it as the group or
      its objects change, and on the objects themselves with Fuse outlines off
- [x] Dotted lines draw every dot (2026-12-22): one at a corner or a join could be missing
- [x] Callouts, first kind (asked 2026-12-22): lines flaring from a point, an area or an object to a frame round
      panels, drawn with a tool (C) or made from a selection; following what they join; the frame opened between
      the lines as one line; a callout drawn by hand taken over on request; a Callout panel; PowerPoint shapes
- [x] Callouts, zooms (asked 2026-12-22): a box, rounded box, circle or ellipse on a picture joined to an empty frame, or
      to a panel that's clicked, by lines that touch both exactly; the area shown enlarged in it if wanted; zooms drawn by hand
      and zoom insets turned into them on request; the kind switched on a callout there is
- [x] Callouts, leader lines (asked 2026-12-22): one line from a place to a label, straight, with an elbow or curved, an
      arrowhead or a dot at either end, the first a white curved arrow with a black outline; drawn with ⇧C and typed
      in, or made from a selection; arrows drawn by hand taken over on request; Match the page's leaders
- [x] Callouts, brackets and braces (asked 2026-12-22): square, round or curly along a row of objects, a side or part of one, or a
      place on the page; on what it spans, on the panel it goes to, or both (his choice for each); from its tip nothing, a line or
      flaring lines; an optional label; ones drawn by hand taken over on request; significance brackets kept separate
- [x] Callouts, finishing (asked 2026-12-22): parts of the outlines at either end left out (a side, a corner, a stretch, or the part
      between the lines), chosen in the panel or on the page; line ends and corners, an edge colour of its own, a fade that ends
      clear or in a colour; in front of what it starts from or behind; a box with words or a group as a label; area fills kept
      when a drawing's taken over; brackets that pull onto a plot's ticks; Match for every kind
- [x] The Zoom inset button gone (asked 2026-12-23): Callout ▾ > Zoom with enlarged copy does what it did in one drag, with how
      large it is typed, its lines shown or not, and a scale bar on it; zoom insets in older figures stay as they were
- [x] Title tabs (asked 2026-12-23): small tabs with words on the edge of a frame, picture, callout frame or a frame made round a
      group, in one outline with it or a box of their own; any number, on any side, outside, across or inside; dragged along,
      round corners, off and back in order, resized and typed in on the page; ones drawn by hand taken over on request; a look
      like the last one, Match and Paste style; shapes and text in PowerPoint
- [ ] Release the above as the next version

## Acceptance test (test slide)

- Imported all 52 objects; 8 of 9 SVGs relinked to the R originals with their PDF copies (the 9th is
  parked off the slide and has no original on disk; the author's own figure script couldn't match it either)
- Text baselines within 0.15 pt of PowerPoint's own export (PowerPoint snaps to a 0.24 pt grid)
- Arrowheads within 0.02 pt of PowerPoint's; dashes/dots identical
- All fonts embedded; 0.2% of pixels differ from the figure the author's own script makes
  (text now uses real Helvetica instead of the viewer's stand-in); file 2.07 MB vs 2.23 MB

## Later

- Importer coverage for every figure deck (vertical text, bullets)
- Exports that meet a journal's file-size limit by themselves (Export only flags them for now)
