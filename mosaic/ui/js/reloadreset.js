// A picture whose file comes back at another size (a linked file saved again, Refresh All
// Pictures, Replace…) starts again as a fresh import of the new file would: at 100% of it,
// uncropped, unstretched and with no crop shape. Its top-left corner, turn, flips, layer, group,
// name, border and everything else stay. A file back at the same size changes nothing: the
// picture keeps its crop and scale, as before.
//
// What it had is kept in it as before_reload {size: the old file's [w, h], frame: what showed
// [w, h], crop, mask (if it had a crop shape), shown: the frame the reload gave it [w, h]}, saved
// with the document, so the size fields can offer Restore previous adjustments (inspector.js)
// after a save and reopen too. Restoring maps them onto the new file the way mosaic did before
// pictures were reset: the crop as the same fractions of the new file, and the same scale across
// and down (so the frame is the new file's cropped part at the old per-axis scale), from the same
// top-left corner; the crop shape comes back as it was (it fits whatever frame it's given).
//
// The record only counts while the picture is as the reload left it (that frame size, no crop,
// no crop shape): resizing or cropping it by hand drops it (pruneReloads, after every change),
// and so does its file changing again (takeNewFile).
import { clone } from "./util.js";

export const SAME_SIZE = 1e-3;   // pt: a file within this of its old size is the same size

// The size of the page of its file a picture shows, in points
export const sourceSize = (asset, pageIndex) => (asset?.page_sizes && asset.page_sizes[pageIndex || 0]) || asset?.size_pt;
const sameSize = (a, b) => Math.abs(a[0] - b[0]) <= SAME_SIZE && Math.abs(a[1] - b[1]) <= SAME_SIZE;
const near = (u, v) => Math.abs(u - v) <= 1e-6 * Math.max(1, Math.abs(v));
const uncropped = (it) => (it.crop || [0, 0, 0, 0]).every((v) => v === 0) && !it.mask;

// A picture (in a change) takes its file's new version, oldSize -> newSize (sourceSize of each):
// true if it was reset to the new file's size, with its old adjustments kept to restore. A zoom
// inset keeps its place and scale (it follows its box), as does a picture whose file kept its size
export function takeNewFile(it, oldSize, newSize) {
  delete it.before_reload;
  if (!oldSize || !newSize) return false;
  const [ow, oh] = oldSize, [nw, nh] = newSize;
  if (!(ow > 0 && oh > 0 && nw > 0 && nh > 0)) return false;
  if (it.inset || it.part === "copy" || sameSize(oldSize, newSize)) {
    it.frame = [it.frame[0], it.frame[1], it.frame[2] * nw / ow, it.frame[3] * nh / oh];
    return false;
  }
  const crop = [...(it.crop || [0, 0, 0, 0])];
  const sx = it.frame[2] / (ow * (1 - crop[0] - crop[2])), sy = it.frame[3] / (oh * (1 - crop[1] - crop[3]));
  // (at 100%, uncropped already: nothing to restore, so nothing kept)
  const adjusted = !uncropped(it) || !near(sx, 1) || !near(sy, 1);
  if (adjusted) {
    it.before_reload = { size: [ow, oh], frame: [it.frame[2], it.frame[3]], crop, ...(it.mask ? { mask: clone(it.mask) } : {}),
      shown: [nw, nh] };
  }
  it.frame = [it.frame[0], it.frame[1], nw, nh];
  it.crop = [0, 0, 0, 0];
  delete it.mask;
  return adjusted;
}

// The adjustments a reload took off this picture, while it's still as the reload left it (else null)
export function previousAdjustments(it) {
  const b = it?.type === "picture" && it.before_reload;
  if (!b || !Array.isArray(b.shown) || !Array.isArray(b.size) || !Array.isArray(b.frame)) return null;
  return near(it.frame[2], b.shown[0]) && near(it.frame[3], b.shown[1]) && uncropped(it) ? b : null;
}

// Those adjustments back on the picture (in a change), for its file as it is now (size: sourceSize)
export function restoreAdjustments(it, size) {
  const b = previousAdjustments(it);
  if (!b || !size) return false;
  const [ow, oh] = b.size, [fw, fh] = b.frame, [nw, nh] = size;
  const crop = [...(b.crop || [0, 0, 0, 0])];
  const sx = fw / (ow * (1 - crop[0] - crop[2])), sy = fh / (oh * (1 - crop[1] - crop[3]));
  it.crop = crop;
  it.frame = [it.frame[0], it.frame[1], nw * (1 - crop[0] - crop[2]) * sx, nh * (1 - crop[1] - crop[3]) * sy];
  if (b.mask) it.mask = clone(b.mask);
  delete it.before_reload;
  return true;
}

// After every change: a record whose picture has since been resized or cropped goes
export function pruneReloads(doc) {
  const walk = (items) => {
    for (const it of items || []) {
      if (it.type === "group") walk(it.items);
      else if (it.before_reload && !previousAdjustments(it)) delete it.before_reload;
    }
  };
  for (const p of doc?.pages || []) walk(p.items);
}
