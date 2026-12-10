"""Makes tests/data/v020_kept/home: what mosaic 0.2.0 (the release before History) kept in its
settings folder (versions/, autosave/ with autosave/history/, kept-assets/), and docs/: the figure
files those copies are of, for tests/test_history.py's import of a realistic folder. Made by 0.2.0's
own code, never by hand:

    git archive v0.2.0 | tar -x -C <scratch>/mosaic-v0.2.0
    PYTHONPATH=<scratch>/mosaic-v0.2.0 python tests/data/v020_kept/make_v020_kept.py <scratch>/work tests/data/v020_kept

Figure A.mff (a picture and text): saved four times an hour apart (three earlier versions), then one
AutoSave save, then edited unsaved (two copies kept while editing, window w1). Figure B.mff (text):
saved twice (one earlier version). An untitled figure never saved: two copies kept while editing
(window w2), which History's import leaves where they are. The picture is placed as a copy (no link
to its file), and the paths in info.json and the recovery copies' .json are changed afterwards to
a made-up /Users/someone/Figures/<name> (nothing of the computer that made them): the test puts its
copies of docs/ elsewhere and rewrites them again.
"""
import json
import os
import shutil
import sys
import time

work, out = (os.path.abspath(a) for a in sys.argv[1:3])
home, docs = os.path.join(work, "home"), os.path.join(work, "docs")
os.environ["MOSAIC_HOME"] = home

import mosaic  # noqa: E402
from PIL import Image  # noqa: E402

assert mosaic.__version__ == "0.2.0", mosaic.__version__
from mosaic import model  # noqa: E402
from mosaic.app import kept  # noqa: E402
from mosaic.app.api import Api  # noqa: E402

kept.HISTORY_EVERY = 0   # (a copy kept at each recovery copy, not one each 10 minutes)
os.makedirs(docs, exist_ok=True)
os.makedirs(work, exist_ok=True)
api = Api()
T0 = time.mktime((2026, 11, 2, 9, 0, 0, 0, 0, -1))

png = os.path.join(work, "plot.png")
Image.new("RGB", (40, 30), (200, 30, 30)).save(png)
[asset] = api.add_files([png], embed_only=True)
a = model.new_document("Figure A")
a["assets"][asset["asset_id"]] = asset["asset"]
a["pages"][0]["items"].append(model.picture_item(asset["asset_id"], asset["asset"], 10, 10))
path_a = os.path.join(docs, "Figure A.mff")
for k in range(4):
    a["pages"][0]["items"].append(model.text_item(f"A{k}", 10 + 10 * k, 50))
    api.save_document(a, path_a)
    os.utime(path_a, (T0 + k * 3600, T0 + k * 3600))
a["pages"][0]["items"].append(model.text_item("AutoSave", 10, 70))
api.save_document(a, path_a, True)
os.utime(path_a, (T0 + 5 * 3600, T0 + 5 * 3600))
for k in range(2):
    a["pages"][0]["items"].append(model.text_item(f"unsaved {k}", 10, 90 + 10 * k))
    api.autosave(a, "w1", path_a)
    time.sleep(1.1)   # (copies named by the second)

b = model.new_document("Figure B")
path_b = os.path.join(docs, "Figure B.mff")
for k in range(2):
    b["pages"][0]["items"].append(model.text_item(f"B{k}", 10, 10 + 10 * k))
    api.save_document(b, path_b)
    os.utime(path_b, (T0 + 86400 + k * 600, T0 + 86400 + k * 600))

u = model.new_document("Untitled figure")
for k in range(2):
    u["pages"][0]["items"].append(model.text_item(f"U{k}", 10, 10 + 10 * k))
    api.autosave(u, "w2", None)
    time.sleep(1.1)

keep = os.path.join(out, "home")
for part in ("versions", "autosave", "kept-assets"):
    shutil.copytree(os.path.join(home, part), os.path.join(keep, part), copy_function=shutil.copy2,
                    ignore=shutil.ignore_patterns("*.lock"))
shutil.copytree(docs, os.path.join(out, "docs"), copy_function=shutil.copy2)
for folder, _, names in os.walk(keep):   # (the places inside: made up, see above)
    for n in names:
        if n.endswith(".json"):
            p = os.path.join(folder, n)
            with open(p, encoding="utf-8") as fh:
                got = json.load(fh)
            if got.get("path"):
                got["path"] = "/Users/someone/Figures/" + os.path.basename(got["path"])
                with open(p, "w", encoding="utf-8") as fh:
                    json.dump(got, fh)
print(json.dumps({part: sorted(os.path.relpath(os.path.join(f, n), keep) for f, _, ns in os.walk(os.path.join(keep, part)) for n in ns)
                  for part in ("versions", "autosave", "kept-assets")}, indent=1))
