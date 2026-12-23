"""A document's linked pictures read again from their files, without the app: what Refresh All
Pictures (⌘⇧R) does in the editor, for `mosaic build` (cli.py) and scripts.

Every linked file is re-read whatever its date says, and copies of a plot saved beside it since
it was placed (the same name in another format, the same size) are taken in. A picture whose
file changed size starts again at 100% of the new file, uncropped, from its top-left corner, with
its old crop and scale kept to restore, as in the editor (take_new_file; ui/js/reloadreset.js);
one whose file kept its size keeps its crop and scale.
"""
from __future__ import annotations

import copy

from .assets import AssetCache, get_cache, refresh_asset, resolve_link
from .model import iter_items


SAME_SIZE = 1e-3   # pt: a file within this of its old size is the same size (reloadreset.js's SAME_SIZE)


def source_size(asset: dict, page_index: int = 0):
    """The size of the page of its file a picture shows, in points."""
    sizes = asset.get("page_sizes")
    if sizes and 0 <= (page_index or 0) < len(sizes):
        return sizes[page_index or 0]
    return asset.get("size_pt")


def _near(u: float, v: float) -> bool:
    return abs(u - v) <= 1e-6 * max(1.0, abs(v))


def take_new_file(item: dict, old_size, new_size) -> bool:
    """A picture takes its file's new version, old_size -> new_size (source_size of each), as the
    editor does (ui/js/reloadreset.js takeNewFile, which says more). Another size: the picture
    goes to 100% of the new file, uncropped, no crop shape, its top-left corner and everything
    else kept, and what it had is kept in before_reload {size, frame, crop, mask, shown} for
    Restore previous adjustments (not when it was at 100% and uncropped already). The same size,
    or a zoom inset or a callout's enlarged copy: its crop and scale kept. True if it was reset with something to restore."""
    item.pop("before_reload", None)
    if not old_size or not new_size:
        return False
    (ow, oh), (nw, nh) = old_size, new_size
    if not (ow > 0 and oh > 0 and nw > 0 and nh > 0):
        return False
    f = item["frame"]
    if item.get("inset") or item.get("part") == "copy" or (abs(ow - nw) <= SAME_SIZE and abs(oh - nh) <= SAME_SIZE):
        item["frame"] = [f[0], f[1], f[2] * nw / ow, f[3] * nh / oh]
        return False
    crop = list(item.get("crop") or [0.0, 0.0, 0.0, 0.0])
    sx, sy = f[2] / (ow * (1 - crop[0] - crop[2])), f[3] / (oh * (1 - crop[1] - crop[3]))
    adjusted = any(crop) or bool(item.get("mask")) or not _near(sx, 1) or not _near(sy, 1)
    if adjusted:
        item["before_reload"] = {"size": [ow, oh], "frame": [f[2], f[3]], "crop": crop, "shown": [nw, nh]}
        if item.get("mask"):
            item["before_reload"]["mask"] = copy.deepcopy(item["mask"])
    item["frame"] = [f[0], f[1], nw, nh]
    item["crop"] = [0.0, 0.0, 0.0, 0.0]
    item.pop("mask", None)
    return adjusted


def refresh_document(doc: dict, doc_dir: str | None = None, cache: AssetCache | None = None) -> dict:
    """Refresh doc's linked pictures in place. Returns {"changed": [names of pictures whose
    files had changed], "missing": [names whose files weren't found], "linked": how many are
    linked at all, "warnings": [...]}."""
    from .plottext import lifted
    cache = cache or get_cache()
    changed, missing, warnings, linked = [], [], [], 0
    for aid, asset in doc.get("assets", {}).items():
        variants = asset.get("variants", {})
        if not any(v.get("src") for v in variants.values()):
            continue   # (stored in the document only)
        linked += 1
        name = asset.get("name") or aid
        prim = variants.get(asset.get("primary")) or next(iter(variants.values()))
        if not resolve_link(prim, doc_dir):
            missing.append(name)
            continue
        before = copy.deepcopy(asset)
        try:
            kinds = refresh_asset(asset, cache, doc_dir, force=True)
        except Exception as exc:   # noqa: BLE001 (an unreadable file: the picture stays as it was)
            asset.clear()
            asset.update(before)
            warnings.append(f"{name}: couldn't be read again ({exc}); kept as it was")
            continue
        if not kinds:
            continue
        changed.append(name)
        for page in doc.get("pages", []):
            for it in iter_items(page.get("items", [])):
                if it.get("type") != "picture" or it.get("asset") != aid:
                    continue
                page_index = it.get("page_index") or 0
                take_new_file(it, source_size(before, page_index), source_size(asset, page_index))
                if lifted(it):
                    warnings.append(f"{name}: has texts lifted out in dangerous mode and its file changed; "
                                    "open the figure in mosaic to check them")
    return {"changed": changed, "missing": missing, "linked": linked, "warnings": warnings}
