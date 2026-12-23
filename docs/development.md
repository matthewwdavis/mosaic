# Developing mosaic

How mosaic is built, run from source and tested. Design decisions are in
[design.md](design.md); progress in [roadmap.md](roadmap.md).

## Running from source

You need [conda](https://github.com/conda-forge/miniforge) (Miniforge, Miniconda or Anaconda).

```sh
git clone git@github.com:matthewwdavis/mosaic.git
cd mosaic
conda env create -f environment.yml
conda activate mosaic         # (made before the rename to mosaic: figassemble)
pip install -e .              # editable: code changes take effect on the next start
python -m mosaic              # or: mosaic
```

`python packaging/macos/make_app.py` builds a double-clickable `dist/mosaic.app` that starts
mosaic from the active environment. The environment's Python is linked into the app and
runs from there, so macOS takes the app's name, icon and version from the bundle; started any
other way, mosaic tells macOS its name itself (`macmenu.name_app`), or the menu bar would
say "python". The bundle declares the .mff type (and the older .mosaic and .figasm), so double-clicking a document opens it in
the app. Built anywhere but `dist/` (`--dest /Applications`, as the installer does), the script
registers it with LaunchServices (`lsregister -f`) as it makes it. A copy in `dist/` isn't
registered, since macOS would then choose between two apps of the same name for the documents
(starting it registers it, though; `lsregister -u dist/mosaic.app` takes it back off). A
mosaic started from a terminal isn't the bundle, so a double-clicked document starts the
app beside it. `mosaic --browser` serves the editor to a web browser instead of opening the
app window.

On a Mac the menu bar (mosaic, File, Edit, View, Window, Help) is made by
`mosaic/app/macmenu.py` from the editor's description of it (`app.menuSpec` in `main.js`),
so it always has the editor's commands and their shortcuts.

## Layout

```
mosaic/
  model.py, docfile.py      the document (JSON) and the .mff file (zip)
  assets.py                 placed files: copies, links, sizes, change detection
  geometry.py, presets.py   paths, corner rounding, arrowheads; PowerPoint's 187 shapes
  dashes.py, connect.py     even dash spacing; connection points
  fonts.py, textlayout.py   fonts and PowerPoint-compatible text layout
  resolve.py                items -> drawing primitives, shared by every writer and the editor
  export/                   PDF, SVG, PNG/TIFF/JPEG writers, conversions, pre-export check
  importers/                PowerPoint slides -> pages
  app/                      local server, JSON-RPC API, the app's windows
  updates.py                updates: finding, checking, downloading and installing new versions
  ui/                       the editor: HTML, CSS and JavaScript (no build step)
examples/                   sample plots for the tutorial (made by make_examples.R)
packaging/                  the Mac app; the Windows shortcuts and file types
tools/                      self-test runner, screenshots, render comparisons, releases
```

The engine (Python) is the single source of geometry and text layout. The editor sends items to
it and draws the SVG it returns, so what's on screen and what's exported come from the same code.

## Tests

```sh
python -m pytest -q                            # engine tests + the editor self-test (needs Chrome)
python tools/ui_selftest.py plot.svg plot.pdf  # the editor self-test on your own files
```

The **editor self-test** (`mosaic/ui/js/selftest.js`) drives the real editor with pointer
and keyboard events: drawing, snapping, guides, align, connectors, dashes, right-click menus,
export, PowerPoint slides, updates, windows, page sizes, colour vision, the Home tab's Text section, journal
checks and more, about 1,300 checks. `tests/test_ui.py` runs it in headless
Chrome. Besides a plot's SVG and PDF it takes PowerPoint's files from `tests/data/powerpoint`: a
deck and a copy of it, and what PowerPoint put on the clipboard for a copied slide (`.slides`) and
shapes (`.gvml`). `tools/ui_selftest.py ... --only slides` runs just the PowerPoint part, and
`--only links` just linked files updating (a test figure re-saved while placed), `--only
reloadreset` a picture reset to 100% when its file comes back at another size (Restore previous
adjustments, undo, saving and opening, Refresh All, Replace…), `--only fittext` the side panels' words in a narrow panel (one line, smaller, back again, and Settings ▸ Smallest pane text),
`--only ribbonfit` the ribbon in a narrow window, `--only
updates` the update screens (with the updater saying what each case needs), `--only
selection` selecting several objects and Select Same, `--only windows` New and Open with
several windows (opening a window stood in for) and a mosaic document dropped on the page, `--only
sizes` page sizes (the Size menu, new documents' size), `--only vision` colour vision side by
side and in command search, `--only export` the Export and Figure report windows closing with a
note, `--only guides` guides from clicking the rulers and a guide's right-click menu, `--only
offpage` the page's edge over objects, dimming off the page and Preview, `--only rename`
renaming the document's file (the editor side of the title bar's rename) and the document's
extension (.mff new; a .mosaic or .figasm opening, saving and renaming under its own name, Save As
offering .mff, each dropped), `--only pageselect`
several pages selected in the Pages list (and copied, dragged, dropped, exported), `--only
keeping` recovery copies, AutoSave, History keeping the saves (on by default) and recovering as the document (about 25 s
of waiting for autosave's 10 s pauses), `--only history` History (Settings ▸ History, Save
Checkpoint, and in File ▸ History…: thumbnails, restore and Undo Restore from the status bar, a
new draft (named in the status bar), switching back, Open as Copy; a copy made outside mosaic
saved first by Save Checkpoint; the panel while History is off; `tests/test_history.py` has the engine side's glue), `--only
transfer` History beyond this computer (Export with History and opening it again; Settings ▸ History's backups offered only
while signed in to GitHub, and its Sign In to GitHub…, against labapp's stand-in GitHub (`selftest_github`); the panel's backup line; Restore from Backup's question;
`tests/test_history_transfer.py` has backups and restores against labapp's stand-in GitHub, `fakegithub.FakeGitHubSync`), `--only
combine` History's Combine (two drafts, the Combine window with a picture of the one changed in
both on each side, Combine, Undo Combine in the panel and the status bar, Combine with a Copy…
refusing the figure itself; `tests/test_history_combine.py` has the merge rule by rule and the
API's flow), `--only
compare` History's Compare window (opened from the panel and from command search, History off too:
the list in words, pages drawn lazily at the engine's widths, the marks, picking from the list,
one zoom without a CSS scale, scrolling together, sides changed and swapped, closing letting the
engine drop them; `tests/test_history_compare.py` has figurediff's cases and the held states), `--only progress` the progress bars of export (in the
window, carried over the page, Stop) and Refresh all pictures, with the engine stood in for
(headless Chrome's clock stands still while a request is out, so a page can't watch a job there;
in the app's window it also watches a real export's own progress), `--only
pictures` the Style tab's picture menus, `--only textribbon` the Home tab's Text section
(several boxes at once, the highlighted words while typing, typing in shapes, switching to Home
and back), and
`--only spelling` spelling (underlines while typing that leave the text alone, the right-click
menu, Learn shared through the learned-words file, the switch, Check Spelling through every text,
Settings ▸ Spelling, exports the same with underlines showing; `tests/test_spelling.py` has the
engine side's glue), `--only journallabels` panel labels following a page's journal, `--only journalchecks` the
journal's line widths, resolution by picture kind and Export window flags, and `--only previewexport` a plot saved as PDF and SVG shown as its exports draw it (the made-up plot in `tests/data/preview_export`, measured on the page and in the exported files; the switch to SVG copies; a new zoom's drawing replacing the old only once loaded), `--only previewperf` timings of placed plots drawn on the page, from each copy (not part of the full run: give the plots as `perffiles=a.svg,b.svg` in the query), `--only copyname` a picture's file name copied (the Picture section's Copy button, Option-click
for the path, the name picked out and ⌘C, the right-click menu, several pictures, one stored in the
document only), `--only groupnudge` a group holding every kind of object (an area fill with its lines, a zoom
inset, a lifted text, a grid...) moved by arrow keys, dragging, typed X, Transform Again, copies, a
turn and a resize, each part going the same way, `--only fuse` lines, arrows and shapes with their
outlines fused (the switch, the one outline drawn, clicks, a drag inside the group, undo, copies, saving, Round joins and its radius, a fused group turned, flipped and resized once turned, a callout: fused lines fused again with the frame they flare to, and the area fill between them, the Fuse panel: opened by the switch, whose look, each line's colour, Copy look, Paste look and Paint look, Make permanent, and Round joins on a freeform shape by itself;
`tests/test_fuse.py` has the engine side and the exports), `--only callout` the Callout tool, its handles and panel,
Make callout, following and stacking, leader lines, brackets and braces, zooms, parts left out, every kind changed to every other, and callouts
at random (give it a picture, as the whole run has: `selftest_callout.js`, `selftest_calloutparts.js`; `--random 1,20,60` with it does only the random ones: first run, runs, steps), `--only calloutdrafts` one of each kind through
Compare's and Combine's windows (
`tests/test_callout.py` has the geometry of all kinds, parts left out, taking over ones drawn by hand, zoom insets converted, exports and Combine), `--only grouprotate` groups and several objects
turned together, with a group's pivot and Reset angle (`selftest_pivot.js`), `--only attach` where line ends
attach and stay, with those on fused outlines (`selftest_fusedends.js`; `tests/test_connect.py` has the
engine side), `--only zoombox`
the zoom percentage to type into and its ▾ list (labapp's zoombox.js), `--only resizefit` the page
fitting the view again as its size changes (and the switch), `--only textcombo` the text size and
font boxes' ▾ lists (labapp's zoombox.js as a combo box), `--only textmodel` the text model's
changes and the editor's conversion of runs to HTML and back (`tests/test_text_format.py` runs it,
with the engine and exports' side), `--only textformat` every character setting × selection ×
way in (Home tab, keys, panel) × way out of typing, with undo, copy and paste and save and open
(what's shown while typing must be what's read and what's kept), `--only cmdsearch` command
search (⌘⇧P and ⌘/, labapp's cmdsearch.js), `--only colourtools` the colour menus' This figure and
Recent rows and the eyedropper (its buttons, ⇧I, Escape; colourtools.js; `tests/test_colour_tools.py` has the
engine side: the settings' recent colours and the colour drawn at a point), `--only objectstyles` object styles' tick boxes for
what each sets (made, applied, matched, edited, undone, saved and opened; the same rules run in
Node by `tests/test_object_styles.py` where Node is installed), `--only themes` every theme's words as drawn, with the glass
off and on (the ribbon with its AI Agents tab, the panels, the chat, the status bar and History's
panel: 4.5:1 to what's behind them, over the glass at its worst; `tests/test_themes.py` has the colours
themselves), and `--only agents` AI agents
(on by default: the ribbon's AI Agents tab, View ▸ AI Agents, command search, the chat beside
Properties in step with the ribbon; a turn with stand-in agents from `tests/data/fake_agent.py`,
never a real one, and the figure's file changed on disk taken in; switched off in Preferences:
nothing of it anywhere). The self-tests (`MOSAIC_SMOKETEST`, and `MOSAIC_SELFTEST`, which
`ui_selftest.py` sets) look for no agent program of their own: only the stand-ins whose paths they give. To run it in
the app's own window (WebKit on a Mac):

```sh
D=tests/data/powerpoint
MOSAIC_HOME=$(mktemp -d) MOSAIC_SMOKETEST=1 \
  MOSAIC_SMOKE_QUERY="selftest=1&files=/path/plot.svg,/path/plot.pdf,$D/example_deck.pptx,/path/copy_of_the_deck.pptx,$D/copied_slide.slides,$D/copied_rect.gvml" \
  python -m mosaic
```

Self-tests of mosaic, prose and archive started on one computer wait their turn instead of running
together (each takes most of the computer, and all then fail checks that pass on their own): a
whole run, or the real-window checks without a self-test, waits until no other is going; runs of one
part (`only=<part>`, here or with `tools/ui_selftest.py --only`) go two together. A run that waits
says so in one line (`SELFTEST QUEUE waiting since …`), and its own time limit starts after the wait
(a `timeout` around the whole command doesn't know of it). `SELFTEST_QUEUE=0` runs at once;
`SELFTEST_QUEUE_WAIT=<minutes>` (120) is the longest wait, after which it runs anyway;
`SELFTEST_QUEUE_SHARE=<n>` (2) is how many one-part runs go together. There's no queue on GitHub
(`CI=true`), for a normal start, for `MOSAIC_SMOKETEST=launch`, or for the headless self-test inside
`pytest` (`mosaic/_labapp/selftestqueue.py`).

The self-test prints `SELFTEST {...}` with every result, then `SMOKE ready errors=[]`. The figures it saves
and its exports go in a temporary folder, unless the query gives one (`&out=/path`). As each part
ends it says so: `SELFTEST PART links: 4/4 passed in 12.1 s (40 s so far)`; `tools/ui_selftest.py`
prints the same as Chrome goes. The whole run takes about 4 to 5 minutes. It waits up to 90
(`MOSAIC_SMOKE_LIMIT`, in seconds, for another limit), then says which part it was in.

macOS runs a hidden window's page in the background class, and after a minute or two the app too (App
Nap); with the display asleep WebKit all but suspends the page (a 20 ms timer took 37 s). So until 22
December 2026 the whole run took about 28 minutes, and on a busy Mac with its display asleep it crawled
or looked stalled. The smoke tests, and only they, now switch that off for their own process
(`_labapp/mac/fullspeed.py`, which prose's and archive's use too). With the display asleep and the
screen locked, 1319 of 1319 then passed in 256 s, at a load over 120. A Mac that itself goes to sleep
still stops the run until it wakes: start a long one with `caffeinate -i`.

Without
`MOSAIC_SMOKE_QUERY` (keep `MOSAIC_HOME`, so it can't meet your own recovery copies
and preferences) it checks that
the editor starts and that an edit switches on the close confirmation. On a Mac it then presses
every keyboard shortcut with real key events, through AppKit and pywebview as a key press goes
(`mosaic/app/keycheck.py`), since the self-test's own key presses never leave the page;
⌘-clicks with real mouse events; and pastes text, a PDF, a copied file and a screenshot from the
real clipboard (put back afterwards): `SMOKE keys: 104 of 104 passed`; then bold, italic, underline, superscript and subscript from
real key presses while typing, ended by Escape and by a click on the page, and ⌘Z/⌘⇧Z after them
(the Edit menu's undo, as AppKit sends it): `SMOKE text formatting: 12 of 12 passed`. A dialog open at the start
(such as the offer to recover unsaved work) is closed first, as Not now closes it. Then it hands the web view drags from PowerPoint (made up, since a
hidden window can't be dragged onto) through the drag methods `mosaic/app/macdrag.py` wraps,
and plays a slide drag to the `SlideWatch` that follows PowerPoint's real ones, with a scripted
drag pasteboard, mouse button and pointer: `SMOKE PowerPoint drags: 9 of 9 passed`. Then the
menu bar: its menus, the app's name, the shortcuts, and items run as AppKit would run them:
`SMOKE menus: 11 of 11 passed`. Then the file's name in the title bar (`mosaic/app/mactitle.py`):
presses on the title handed to its event monitor, and double-clicks posted to mosaic's own
event queue, with the hidden window put on screen unseen for them: one on the title (Rename, no
zoom), and one beside it that must zoom the window and another that puts it back (or whatever
System Settings ▸ Desktop & Dock says a double-click does): `SMOKE title bar: 8 of 8 passed`
(also with `titlecheck=1` in a self-test's
`MOSAIC_SMOKE_QUERY`, without the real key presses). The same in full screen is only checked when
asked for, since it takes the screen for about 20 seconds: with `MOSAIC_SMOKE_SHOW=1` and
`MOSAIC_SMOKE_QUERY="fullscreencheck=1"` the window goes into full screen and back twice, the name
double-clicked and right-clicked each time: `SMOKE title bar in full screen: 22 of 22 passed`. Then a window coming back on screen
(`_labapp/mac/redraw.py`: the page paints itself again, the log's line, the page's own picture, which
the check once the window has settled compares it with): `SMOKE return redraw: 4 of 4 passed`; with
`MOSAIC_SMOKE_QUERY="returncheck=1"` that runs on its own, without the real key presses (or after a
self-test, with `selftest=1&returncheck=1`). Last, documents and windows (`mosaic/app/macopen.py`):
documents sent as the Finder sends them, as real "open documents" Apple events to the app
itself, opening in the blank window, then in windows of their own, or bringing one open already
to the front; File > New; a menu command going to the window in front; closing a window; a deck;
and a mosaic document dropped on the page (one of them an older .mosaic): `SMOKE windows: 12 of 12 passed`. Then closing and quitting
with unsaved changes (`mosaic/app/macclose.py`), with its buttons pressed as AppKit presses them:
- the sheet, its wording and keys;
- Cancel, Save, and Don't Save keeping a copy;
- a real quit (`terminate:`) asking about each figure in turn, which a Cancel stops, and a
  second quit meanwhile changing nothing.

`SMOKE closing: 10 of 10 passed`. A sheet shows its window, so these windows appear on screen
briefly.

To check a double-click end to end (LaunchServices choosing the app, macOS launching it with the
document), open a test figure with `open`, which can hand the app its own settings folder and a
light check that reports which windows have which documents, then quits:

```sh
H=$(mktemp -d)
python -c "from mosaic import docfile, model; docfile.save(model.new_document('Test'), '$H/test.mff')"
open -g --env MOSAIC_HOME=$H --env MOSAIC_SMOKETEST=launch --stdout $H/out.txt "$H/test.mff"
cat $H/out.txt   # SMOKE launch: {"ready": true, "windows": 1, "documents": [".../test.mff"]}
```

Only do this while no mosaic.app is running: macOS hands the document to a running one.

Slides and shapes copied in PowerPoint come from its own clipboard formats, and a slide dragged
out of it is only a reference to the slide (see the PowerPoint decision in [design.md](design.md)).
To see what an app puts on the Mac clipboard, read `NSPasteboard.generalPasteboard()`'s types
with PyObjC; PowerPoint's AppleScript can copy a slide (`copy object slide 2 of presentation
"deck.pptx"`) or a shape (`copy shape`), so this needs no clicking. The last drag's contents stay
on the drag pasteboard (`NSPasteboard.pasteboardWithName_(NSPasteboardNameDrag)`), and its change
count goes up with each drag. PowerPoint refuses slide-thumbnail drags to other apps, so macOS
sends the window no drag calls for them; only a person dragging can show what a real drag does.

Paste reads the system clipboard on the Python side (`mosaic/app/clipboard.py`): AppKit on
a Mac, the Windows clipboard API on Windows. Copy writes it there too (`write()`, through
`mosaic/app/copyout.py`): mosaic's own type, plus PowerPoint shapes and a picture promised and
drawn when an app asks (`mosaic/export/selection.py`, `gvmlwriter.py`). The editor self-test sets
`MOSAIC_FAKE_CLIPBOARD=1`, which swaps in a clipboard of mosaic's own, so tests never
touch the real one; `tests/test_copy_out.py` checks the Mac's promises on a pasteboard of its
own (`MacClipboard(name)`), and Windows' delayed rendering in CI only.

To check a copy in PowerPoint without clicking: write a copy to the clipboard from a script that
keeps the main run loop going (promises are drawn on the main thread), then have PowerPoint
`paste object (view of document window 1)` into a new presentation and `copy object slide 1` of
it, and read its slide package (`com.microsoft.PowerPoint-14.0-Slides-Package`) to see what it
made. Save and restore the clipboard around it, and don't have PowerPoint save to a folder outside
its sandbox: it waits for a Grant Access click.

GitHub Actions runs the tests on Windows and Linux for every push (`.github/workflows/tests.yml`).
`installers.yml` runs both installers on fresh Mac and Windows machines when they, what they
install or the updates change, or when started by hand from the Actions tab; then the installed
copy updates itself for real (see [Releases and updates](#releases-and-updates)).

## Test branches

Work that has only run on a Mac is tried on Windows and Linux before it reaches `main`, on a branch
named `test/<name>`. `tests.yml` runs there as for any push (about a quarter of an hour), and a newer
push to the same test branch stops the run before it; runs of `main` are never stopped.
`installers.yml` doesn't run for test branches (start it by hand where the installers changed).

```sh
git push --force-with-lease origin <branch>:refs/heads/test/<name>
gh run list --workflow tests.yml --branch test/<name>      # then: gh run watch <id>
git push origin :refs/heads/test/<name>                    # when it has passed
```

A test branch is public, like the rest of the repository: run `python -m pytest
tests/test_public_words.py` before pushing one.

The maintainer's `tools/test_branch.py`, in the shared library's own repository, does all of it for a
branch or commit: it checks the public words first, pushes, waits, names each failed job and step,
saves their logs, and deletes the test branch once the tests have passed.

## Documentation pictures

```sh
Rscript examples/make_examples.R   # the sample plots (PDF, PNG and SVG each), with R and ggplot2
python tools/doc_shots.py          # every screenshot in docs/images/, taken in the real editor
python tools/doc_shots.py export   # just one scene
```

The scenes are in `mosaic/ui/js/docshots.js`; each builds the tutorial figure up to one
step. Re-run `doc_shots.py` after changing the interface.

The README's window pictures (`docs/images/readme-window-light.png` and `-dark.png`) are taken
in the real Mac window instead, so they show the window's title bar and glass:

```sh
python tools/readme_shots.py       # on a Mac with the screen unlocked; mosaic comes to the front briefly
```

It runs mosaic with a scratch `MOSAIC_HOME`, builds the `window` scene in each theme and captures
only mosaic's own windows over a soft backdrop. The README's download button is
`docs/images/download-light.svg` and `download-dark.svg`, and its icon `docs/images/icon.png` is
cut from `packaging/macos/mosaic.icon/Assets/panels.png`.

## Installers

`install-mac.command` and `install-windows.bat` install Miniforge if there's no conda, make or
update the `mosaic` environment from `environment.yml`, install mosaic into it (not
editable, so the downloaded folder can be deleted), and add the app (Mac) or shortcuts (Windows).
For testing without touching a real installation: `MOSAIC_ENV` (environment name),
`MOSAIC_APP_DIR` (Mac app folder) and `MOSAIC_NO_OPEN=1` (don't start mosaic or
wait for a key at the end). On a development machine, always set `MOSAIC_ENV`: the default
environment name is the same as the development environment's, and the installer would replace
the editable install with a copy.

The installers also leave notes in the environment's `etc/mosaic` folder: `installer` (this
copy may update itself), `environment.sha256` (what the environment was made from) and, on a Mac,
`app_dir`. Updates run the new version's installer with `MOSAIC_UPDATE=1` (no questions),
`MOSAIC_PREFIX` (the environment; conda runs only if `environment.yml` changed),
`MOSAIC_WAIT_PID` (wait for mosaic to close), `MOSAIC_RESULT` (where to write `ok`
or `failed: why`) and `MOSAIC_LOCK` (removed at the end).

## Licenses

The code is under the MIT License (`LICENSE`), the documentation and pictures (README, `docs/`,
the example plots) under CC BY 4.0 (`LICENSE-docs`). Anything that comes from others goes in
`THIRD_PARTY_NOTICES.md` with its notice, as PowerPoint's shape formulas (Ecma's notice), the
icons after Feather and Lucide, the theme colours, the palettes and the test decks' python-pptx
template do. Libraries the installers install aren't part of mosaic, but are listed there
too.

## Releases and updates

Installed copies update themselves from GitHub releases (`mosaic/updates.py`; how it looks
to people is in the [guide](guide.md#updates)). A release is the repository at its tag as a ZIP,
which is also what people install from, and `release.json`: the version, the ZIP's SHA-256 and
size, the SHA-256 of `environment.yml` and what's new, signed with the release key (Ed25519).
Installed copies accept only releases signed with a key listed in
`mosaic/data/updates.json`. Collaborators on a personal repository can push and make
releases, so the key, not GitHub, decides what installs on everyone's computer.

### Setting up, once

1. **The GitHub app, for signing in while the repository is private.** Open
   [this pre-filled form](https://github.com/settings/apps/new?name=mosaic%20Updates&description=Lets%20mosaic%20download%20its%20updates%20from%20its%20private%20repository&url=https://github.com/matthewwdavis/mosaic&public=true&webhook_active=false&contents=read)
   (name, homepage, no webhook, Contents: read-only, installable by any account so collaborators
   can authorize it; it reads only repositories it's installed on). Tick **Enable Device Flow**,
   then **Create GitHub App**. Put its **Client ID** in `mosaic/data/updates.json`
   (`github_app_client_id`). Then **Install App** → your account → **Only select repositories** →
   mosaic. Keep user tokens expiring (the default); mosaic renews them itself.
2. **The release key.** In your own Terminal window (not through Claude: it shows the private
   key, and a Claude session keeps everything shown in its transcript):

   ```sh
   conda activate mosaic
   python tools/release.py key new
   ```

   It keeps the key in the Mac's Keychain, adds its public half to `mosaic/data/updates.json`
   and shows a backup line to keep off the computer (the Passwords app, a password manager, or on
   paper). Commit `data/updates.json`; installed copies trust the key once a release with it is
   installed.

### Publishing

```sh
python tools/release.py publish                # main as the next version (0.2.1 after 0.2.0)
python tools/release.py publish 0.3.0 --test   # a test version, for those who take them
python tools/release.py promote 0.3.0          # the test version, tried, goes to everyone
python tools/release.py list                   # the releases, and how often each was downloaded
```

`publish` needs a clean `main` that matches GitHub's and passed the tests on GitHub (or
`--skip-ci-check`). It drafts What's new from the commit messages since the last release for you
to rewrite in plain words, then sets the version in `mosaic/__init__.py` (the one place it's
written; `pyproject.toml` reads it from there), commits and tags it, builds and signs the ZIP,
pushes, and makes the GitHub release. A test version is a GitHub pre-release; `promote` makes it
a full one. The same commit sets the version and date in `CITATION.cff` and its copy in
`mosaic/data/CITATION.cff` (what Help ▸ Cite mosaic reads; `tests/test_citation.py` checks the
two match the version). Zenodo is switched on for the repository, so each release also gets a
DOI (Zenodo reads `.zenodo.json`).

### The key on another computer, and if it's lost or leaks

- **A new computer:** `python tools/release.py key restore` and paste the backup;
  `key check` says whether installed copies trust it.
- **Lost, with no backup:** `key new --replace`, commit `data/updates.json` and publish. Installed
  copies don't trust the new key, so everyone installs that release by hand once (download it,
  run the installer); after that they update as before. Then take the old key out of
  `data/updates.json`.
- **Leaked:** make a new key (`key new --replace`, which lists it beside the old one), commit, put
  the old key back for one release (`key restore` with its backup) and publish: installed copies
  accept it and from then on trust the new key too. Then `key restore` the new key, take the old
  one out of `data/updates.json`, commit and publish again.

### When the repository goes public

Nothing needs changing: an installed copy that isn't signed in looks without a sign-in first,
finds the releases and stops asking. The GitHub app can stay or be deleted (copies signed in with
it then carry on without). Take the GitHub-account step out of the README's install section.

### How an update installs

The updater looks shortly after mosaic starts and every 6 hours, and downloads what it
finds to `~/.mosaic/updates` (`release.json` checked against the trusted keys, then the ZIP
against its SHA-256 and size), and unpacks it. When mosaic quits (or after Restart now),
it starts the new version's installer in update mode and writes a lock with its process; a
mosaic opened meanwhile waits for it (`wait_for_install`). The installer writes `ok` or
`failed: why`, which the next start reads: What's new, or the reason, retried at the next quit
(twice). The last mosaic to close installs an update (`updates/running`). A copy run from a
checkout or an editable install never updates itself (`install_kind`).

### Testing updates

- `tests/test_updates.py` runs the updater against a stand-in for GitHub
  (`tools/fake_github.py`): private and public repositories, sign-in and refresh, redirects to a
  file host that refuses a sign-in, tampered or wrongly signed releases, channels, skip and going
  back, installing at quit, and what the last install left.
- `tools/update_e2e.py` (in `installers.yml`) has a copy made by the installer update itself
  through the real installers, go back, and take a test version.
- By hand: `python tools/release.py testkey key.txt` (prints the public key) and
  `python tools/release.py local --version 9.9.9 --key-file key.txt --out releases/` make a
  release; `python tools/fake_github.py serve releases/ --token T` serves it. Point a copy
  installed for testing (never the development environment) at it with `MOSAIC_UPDATE_API`
  and `MOSAIC_UPDATE_WEB` (the address it prints) and `MOSAIC_UPDATE_TEST_KEY`.
