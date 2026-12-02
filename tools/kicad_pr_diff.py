#!/usr/bin/env python3
"""KiCad design diff for pull requests: schematic, netlist and PCB changes.

Two subcommands, split so the part that needs KiCad can run in the KiCad container
and the part that needs image libraries can run on the plain runner:

  export  <tree> <outdir>        run kicad-cli on every project under <tree>/hardware
                                 (netlist XML, schematic PDF, per-layer PCB PDFs)
                                 and copy each .kicad_pcb for the textual PCB diff.
  report  <base_out> <head_out> <outdir> [--asset-url-prefix URL]
                                 compare two export directories and write
                                 <outdir>/comment.md plus overlay PNGs in <outdir>/img/.

Visual diffs are overlays: black = unchanged, red = only in the PR, cyan = only in the base.
Text diffs: schematic components and nets (from the netlist, so they follow what is
actually connected rather than how the sheet is drawn) and PCB footprints, tracks, vias,
zones, nets and the board outline (from the .kicad_pcb file itself).
"""

import argparse
import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

MARKER = "<!-- kicad-pr-diff -->"
COMMENT_LIMIT = 60000  # GitHub's hard limit is 65536 characters.
POS_EPS = 0.005  # mm; below this a footprint has not moved.

# Layers worth a visual overlay. Copper layers come from the board file; these are added.
EXTRA_LAYERS = ["F.SilkS", "B.SilkS"]


# --------------------------------------------------------------------------- export


def find_projects(tree: Path):
    """Every KiCad project (.kicad_pro) under hardware/, as paths relative to the tree."""
    return sorted(p.relative_to(tree) for p in (tree / "hardware").rglob("*.kicad_pro"))


def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode != 0:
        print(f"$ {' '.join(map(str, cmd))}\n{r.stdout}{r.stderr}", file=sys.stderr)
    return r


def board_layers(pcb: Path):
    """Copper layer names plus the silkscreen layers, in stackup order."""
    text = pcb.read_text(errors="replace")
    block = re.search(r"\(layers\s(.*?)\n\t\)", text, re.S)
    names = re.findall(r'\(\d+ "([^"]+)" (\w+)', block.group(1)) if block else []
    cu = [n for n, kind in names if n.endswith(".Cu")]
    present = {n for n, _ in names}
    return cu + [n for n in EXTRA_LAYERS if n in present]


def cmd_export(args):
    tree, out = Path(args.tree).resolve(), Path(args.outdir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    manifest = {}
    for pro in find_projects(tree):
        name = pro.stem
        sch = tree / pro.with_suffix(".kicad_sch")
        pcb = tree / pro.with_suffix(".kicad_pcb")
        d = out / name
        d.mkdir(exist_ok=True)
        entry = {"dir": str(pro.parent)}
        if sch.exists():
            run(["kicad-cli", "sch", "export", "netlist", "--format", "kicadxml",
                 "-o", str(d / "netlist.xml"), str(sch)])
            r = run(["kicad-cli", "sch", "export", "pdf", "--exclude-pdf-property-popups",
                     "--exclude-pdf-hierarchical-links", "--exclude-pdf-metadata",
                     "-o", str(d / "schematic.pdf"), str(sch)])
            entry["schematic"] = r.returncode == 0 and (d / "schematic.pdf").exists()
        if pcb.exists():
            shutil.copy(pcb, d / "board.kicad_pcb")
            layers = board_layers(pcb)
            entry["layers"] = []
            for layer in layers:
                fname = layer.replace(".", "_")
                r = run(["kicad-cli", "pcb", "export", "pdf", "--mode-single",
                         "--black-and-white", "--cl", "Edge.Cuts", "-l", layer,
                         "-o", str(d / f"pcb-{fname}.pdf"), str(pcb)])
                if r.returncode == 0 and (d / f"pcb-{fname}.pdf").exists():
                    entry["layers"].append([layer, f"pcb-{fname}.pdf"])
        manifest[name] = entry
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1))
    print(f"exported {len(manifest)} project(s) to {out}")


# ------------------------------------------------------------------ s-expression parse


_TOKEN = re.compile(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()"]+')


def parse_sexpr(text: str):
    """Minimal KiCad s-expression parser: nested lists of str (strings unquoted)."""
    stack, cur = [], []
    for tok in _TOKEN.findall(text):
        if tok == "(":
            stack.append(cur)
            cur = []
        elif tok == ")":
            done, cur = cur, stack.pop()
            cur.append(done)
        elif tok[0] == '"':
            cur.append(tok[1:-1].replace('\\"', '"').replace("\\\\", "\\"))
        else:
            cur.append(tok)
    return cur[0] if cur else []


def children(node, key):
    return [c for c in node if isinstance(c, list) and c and c[0] == key]


def child(node, key):
    r = children(node, key)
    return r[0] if r else None


def fnum(x, default=0.0):
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


# ----------------------------------------------------------------- schematic text diff


def load_netlist(path: Path):
    root = ET.parse(path).getroot()
    comps = {}
    for c in root.findall("./components/comp"):
        ref = c.get("ref")
        props = {p.get("name"): p.get("value") for p in c.findall("property")}
        for f in c.findall("./fields/field"):
            props[f.get("name")] = f.text or ""
        sp = c.find("sheetpath")
        comps[ref] = {
            "value": (c.findtext("value") or ""),
            "footprint": (c.findtext("footprint") or ""),
            "lib": (c.find("libsource").get("part") if c.find("libsource") is not None else ""),
            "sheet": sp.get("names") if sp is not None else "",
            "props": {k: v for k, v in props.items()
                      if k not in ("Sheetname", "Sheetfile", "ki_keywords", "ki_description")},
        }
    nets = {}
    for n in root.findall("./nets/net"):
        nets[n.get("name")] = {f'{m.get("ref")}.{m.get("pin")}' for m in n.findall("node")}
    sheets = [(s.get("number"), s.get("name")) for s in root.findall("./design/sheet")]
    return {"comps": comps, "nets": nets, "sheets": sheets}


UNNAMED = re.compile(r"^(Net-\(|unconnected-\()")


def _short(v, n=60):
    v = v.replace("`", "'").replace("\n", " ")
    return v if len(v) <= n else v[: n - 1] + "…"


def ref_key(ref):
    m = re.match(r"([A-Za-z#]+)(\d+)(.*)", ref)
    return (m.group(1), int(m.group(2)), m.group(3)) if m else (ref, 0, "")


def diff_netlists(base, head):
    """Returns (summary_lines, detail_lines)."""
    out = []
    bc, hc = base["comps"], head["comps"]
    added = sorted(set(hc) - set(bc), key=ref_key)
    removed = sorted(set(bc) - set(hc), key=ref_key)
    changed = []
    for ref in sorted(set(bc) & set(hc), key=ref_key):
        b, h = bc[ref], hc[ref]
        deltas = []
        for k in ("value", "footprint", "lib"):
            if b[k] != h[k]:
                deltas.append(f"{k} `{b[k]}` → `{h[k]}`")
        for k in sorted(set(b["props"]) | set(h["props"])):
            bv, hv = b["props"].get(k) or "", h["props"].get(k) or ""
            if bv != hv:
                deltas.append(f"{k} `{_short(bv)}` → `{_short(hv)}`")
        if b["sheet"] != h["sheet"]:
            deltas.append(f"sheet `{b['sheet']}` → `{h['sheet']}`")
        if deltas:
            changed.append((ref, deltas))

    def line(ref, c):
        return f"`{ref}` {c['value']} ({c['lib']}, `{c['footprint'].split(':')[-1]}`) on `{c['sheet']}`"

    if added:
        out.append(f"**Components added ({len(added)})**")
        out += [f"- ➕ {line(r, hc[r])}" for r in added]
    if removed:
        out.append(f"**Components removed ({len(removed)})**")
        out += [f"- ➖ {line(r, bc[r])}" for r in removed]
    if changed:
        out.append(f"**Components changed ({len(changed)})**")
        out += [f"- `{r}`: " + "; ".join(d) for r, d in changed]

    # Nets. Named nets compare by name. Unnamed nets (Net-(R1-Pad1)) get their name from their
    # members, so a rename is not a change: compare those by member set instead.
    bn, hn = base["nets"], head["nets"]
    net_lines = []
    for name in sorted(set(bn) | set(hn)):
        if UNNAMED.match(name):
            continue
        b, h = bn.get(name), hn.get(name)
        if b is None:
            net_lines.append(f"- ➕ net `{name}`: {', '.join(sorted(h, key=_pin_key))}")
        elif h is None:
            net_lines.append(f"- ➖ net `{name}`: {', '.join(sorted(b, key=_pin_key))}")
        elif b != h:
            plus, minus = sorted(h - b, key=_pin_key), sorted(b - h, key=_pin_key)
            parts = []
            if plus:
                parts.append("+ " + ", ".join(plus))
            if minus:
                parts.append("− " + ", ".join(minus))
            net_lines.append(f"- `{name}`: " + "  ".join(parts))
    bu = {frozenset(v) for k, v in bn.items() if UNNAMED.match(k)}
    hu = {frozenset(v) for k, v in hn.items() if UNNAMED.match(k)}
    for s in sorted(hu - bu, key=lambda s: sorted(s)):
        net_lines.append(f"- ➕ unnamed net: {', '.join(sorted(s, key=_pin_key))}")
    for s in sorted(bu - hu, key=lambda s: sorted(s)):
        net_lines.append(f"- ➖ unnamed net: {', '.join(sorted(s, key=_pin_key))}")
    if net_lines:
        out.append(f"**Net connectivity changes ({len(net_lines)})**")
        out += net_lines

    bs = {n for _, n in base["sheets"]}
    hs = {n for _, n in head["sheets"]}
    for s in sorted(hs - bs):
        out.insert(0, f"- ➕ sheet `{s}`")
    for s in sorted(bs - hs):
        out.insert(0, f"- ➖ sheet `{s}`")
    summary = (f"{len(added)} added, {len(removed)} removed, {len(changed)} changed components; "
               f"{len(net_lines)} net changes")
    return (summary if out else None), out


def _pin_key(p):
    ref, _, pin = p.rpartition(".")
    return (ref_key(ref), int(pin) if pin.isdigit() else 0, pin)


# ---------------------------------------------------------------------- PCB text diff


def load_pcb(path: Path):
    tree = parse_sexpr(path.read_text(errors="replace"))
    pcb = {"footprints": {}, "length": defaultdict(float), "segs": defaultdict(int),
           "vias": defaultdict(int), "zones": defaultdict(int), "nets": set(),
           "outline": "", "layers": [], "stackup": "", "width": defaultdict(set)}
    outline = []
    for n in tree:
        if not isinstance(n, list) or not n:
            continue
        k = n[0]
        if k == "net" and len(n) >= 3:
            pcb["nets"].add(n[2])
        elif k == "footprint":
            props = {p[1]: p[2] for p in children(n, "property") if len(p) >= 3}
            at = child(n, "at")
            ref = props.get("Reference", "?")
            pcb["footprints"][ref] = {
                "name": n[1], "value": props.get("Value", ""),
                "x": fnum(at[1]) if at else 0.0, "y": fnum(at[2]) if at and len(at) > 2 else 0.0,
                "rot": fnum(at[3]) if at and len(at) > 3 else 0.0,
                "layer": (child(n, "layer") or ["", ""])[1],
                "pads": sorted((p[1], _net_name(p, pcb)) for p in children(n, "pad")),
            }
        elif k == "segment" or k == "arc":
            netn = _net_name(n, pcb)
            layer = (child(n, "layer") or ["", ""])[1]
            if k == "segment":
                s, e = child(n, "start"), child(n, "end")
                ln = math.hypot(fnum(e[1]) - fnum(s[1]), fnum(e[2]) - fnum(s[2]))
            else:
                ln = _arc_len(n)
            pcb["length"][(netn, layer)] += ln
            pcb["segs"][(netn, layer)] += 1
        elif k == "via":
            pcb["vias"][_net_name(n, pcb)] += 1
        elif k == "zone":
            layer = child(n, "layer") or child(n, "layers") or ["", ""]
            pcb["zones"][(_net_name(n, pcb), ",".join(layer[1:]))] += 1
        elif k in ("gr_line", "gr_arc", "gr_rect", "gr_circle", "gr_poly", "gr_curve"):
            if (child(n, "layer") or ["", ""])[1] == "Edge.Cuts":
                outline.append(_strip(n))
        elif k == "setup":
            st = child(n, "stackup")
            pcb["stackup"] = json.dumps(_strip(st)) if st else ""
    pcb["outline"] = hashlib.sha1(json.dumps(sorted(map(json.dumps, outline))).encode()).hexdigest()
    return pcb


def _strip(node):
    """Drop uuids so identical geometry compares equal."""
    if isinstance(node, list):
        return [_strip(c) for c in node if not (isinstance(c, list) and c and c[0] in ("uuid", "tstamp"))]
    return node


def _net_name(n, pcb):
    net = child(n, "net")
    if not net or len(net) < 2:
        return ""
    # KiCad 10 writes (net "NAME"); older files write (net N "NAME").
    return net[2] if len(net) > 2 else net[1]


def _arc_len(n):
    try:
        s, m, e = (child(n, k) for k in ("start", "mid", "end"))
        p = [(fnum(c[1]), fnum(c[2])) for c in (s, m, e)]
        return math.dist(p[0], p[1]) + math.dist(p[1], p[2])  # chord-pair estimate
    except Exception:
        return 0.0


def diff_pcbs(base, head):
    out = []
    bf, hf = base["footprints"], head["footprints"]
    added = sorted(set(hf) - set(bf), key=ref_key)
    removed = sorted(set(bf) - set(hf), key=ref_key)
    if added:
        out.append(f"**Footprints added ({len(added)})**")
        out += [f"- ➕ `{r}` {hf[r]['value']} `{hf[r]['name'].split(':')[-1]}` at "
                f"({hf[r]['x']:.2f}, {hf[r]['y']:.2f}) {hf[r]['layer']}" for r in added]
    if removed:
        out.append(f"**Footprints removed ({len(removed)})**")
        out += [f"- ➖ `{r}` {bf[r]['value']} `{bf[r]['name'].split(':')[-1]}`" for r in removed]
    moved = []
    for r in sorted(set(bf) & set(hf), key=ref_key):
        b, h = bf[r], hf[r]
        d = []
        if b["layer"] != h["layer"]:
            d.append(f"layer {b['layer']} → {h['layer']}")
        dist = math.hypot(h["x"] - b["x"], h["y"] - b["y"])
        if dist > POS_EPS:
            d.append(f"moved {dist:.2f} mm ({b['x']:.2f}, {b['y']:.2f}) → ({h['x']:.2f}, {h['y']:.2f})")
        if abs((h["rot"] - b["rot"] + 180) % 360 - 180) > 0.01:
            d.append(f"rotated {b['rot']:g}° → {h['rot']:g}°")
        if b["name"] != h["name"]:
            d.append(f"footprint `{b['name'].split(':')[-1]}` → `{h['name'].split(':')[-1]}`")
        if b["value"] != h["value"]:
            d.append(f"value `{b['value']}` → `{h['value']}`")
        if b["pads"] != h["pads"]:
            bp, hp = dict(b["pads"]), dict(h["pads"])
            diffs = [f"pad {p}: `{bp.get(p, '')}` → `{hp.get(p, '')}`"
                     for p in sorted(set(bp) | set(hp)) if bp.get(p) != hp.get(p)]
            d.append("pad nets: " + ", ".join(diffs[:6]) + (" …" if len(diffs) > 6 else ""))
        if d:
            moved.append(f"- `{r}`: " + "; ".join(d))
    if moved:
        out.append(f"**Footprints changed ({len(moved)})**")
        out += moved[:60] + ([f"- … and {len(moved) - 60} more"] if len(moved) > 60 else [])

    # Routing, per net and layer.
    keys = set(base["length"]) | set(head["length"])
    rows = []
    for k in keys:
        dl = head["length"].get(k, 0.0) - base["length"].get(k, 0.0)
        ds = head["segs"].get(k, 0) - base["segs"].get(k, 0)
        if abs(dl) > 0.01 or ds:
            rows.append((k, dl, ds))
    if rows:
        rows.sort(key=lambda r: -abs(r[1]))
        out.append(f"**Track changes ({len(rows)} net/layer pairs)**")
        out += [f"- `{n or '(no net)'}` on {layer}: {dl:+.2f} mm, {ds:+d} segments"
                for (n, layer), dl, ds in rows[:40]]
        if len(rows) > 40:
            out.append(f"- … and {len(rows) - 40} more")
    vr = [(n, head["vias"].get(n, 0) - base["vias"].get(n, 0))
          for n in sorted(set(base["vias"]) | set(head["vias"]))]
    vr = [(n, d) for n, d in vr if d]
    if vr:
        out.append(f"**Via changes ({sum(d for _, d in vr):+d} total, {len(vr)} nets)**")
        out += [f"- `{n or '(no net)'}`: {d:+d}" for n, d in vr[:40]]
    zr = []
    for k in sorted(set(base["zones"]) | set(head["zones"])):
        d = head["zones"].get(k, 0) - base["zones"].get(k, 0)
        if d:
            zr.append(f"- zone `{k[0] or '(no net)'}` on {k[1]}: {d:+d}")
    if zr:
        out.append("**Zone changes**")
        out += zr
    nets_added = sorted(head["nets"] - base["nets"])
    nets_removed = sorted(base["nets"] - head["nets"])
    if nets_added or nets_removed:
        out.append("**Board nets**")
        out += [f"- ➕ `{n}`" for n in nets_added] + [f"- ➖ `{n}`" for n in nets_removed]
    if base["outline"] != head["outline"]:
        out.append("**Board outline (Edge.Cuts) changed**")
    if base["stackup"] != head["stackup"]:
        out.append("**Stackup changed**")
    return out


# ------------------------------------------------------------------------ image diff


def rasterize(pdf: Path, dpi: int, outprefix: Path):
    """PDF -> list of PNG paths (one per page) via pdftoppm."""
    r = run(["pdftoppm", "-r", str(dpi), "-png", "-gray", str(pdf), str(outprefix)])
    if r.returncode != 0:
        return []
    return sorted(outprefix.parent.glob(outprefix.name + "-*.png"))


def overlay(base_png, head_png, out_png, crop_dir=None, crop_prefix=None, max_crops=4):
    """Write an overlay and return (changed_fraction, crops) or None if identical.

    black = unchanged, red = only in head (added), cyan = only in base (removed)."""
    from PIL import Image, ImageChops, ImageDraw, ImageFilter

    def load(p):
        return Image.open(p).convert("L") if p else None

    b, h = load(base_png), load(head_png)
    w = max((i.width for i in (b, h) if i), default=1)
    ht = max((i.height for i in (b, h) if i), default=1)
    blank = Image.new("L", (w, ht), 255)
    for name, im in (("b", b), ("h", h)):
        canvas = blank.copy()
        if im:
            canvas.paste(im, (0, 0))
        if name == "b":
            b = canvas
        else:
            h = canvas
    # Crop both to the drawing's content (union of both), so a small board on a big page is
    # not drowned in white margin. Same crop for both keeps them aligned.
    content = [x for x in (ImageChops.invert(b).getbbox(), ImageChops.invert(h).getbbox()) if x]
    if content:
        m = 12
        box = (max(0, min(c[0] for c in content) - m), max(0, min(c[1] for c in content) - m),
               min(w, max(c[2] for c in content) + m), min(ht, max(c[3] for c in content) + m))
        b, h = b.crop(box), h.crop(box)
        w, ht = b.size
    diff = ImageChops.difference(b, h).point(lambda v: 255 if v > 48 else 0)
    bbox = diff.getbbox()
    if not bbox:
        return None
    ink = sum(diff.histogram()[255:])
    composite = Image.merge("RGB", (b, h, h))  # R from base, G/B from head
    # Not "added = red": with R=base, a pixel only in head is R=255,G=B=0 -> red. OK.
    # A pixel only in base is R=0,G=B=255 -> cyan. OK.
    # Frame the changed areas on the overview.
    grown = diff.filter(ImageFilter.MaxFilter(25))
    boxes = _cluster(grown, merge_gap=int(0.04 * max(w, ht)))
    marked = composite.copy()
    dr = ImageDraw.Draw(marked)
    for bx in boxes:
        dr.rectangle(bx, outline=(255, 140, 0), width=max(2, w // 700))
    # Shrink very large overviews for the comment, but keep it readable.
    scale = min(1.0, 2000 / max(marked.size))
    if scale < 1.0:
        marked = marked.resize((int(w * scale), int(ht * scale)), Image.LANCZOS)
    marked.save(out_png, optimize=True)
    crops = []
    if crop_dir is not None:
        boxes.sort(key=lambda bx: -(bx[2] - bx[0]) * (bx[3] - bx[1]))
        for i, bx in enumerate(boxes[:max_crops]):
            pad = 20
            bx = (max(0, bx[0] - pad), max(0, bx[1] - pad), min(w, bx[2] + pad), min(ht, bx[3] + pad))
            c = composite.crop(bx)
            if max(c.size) < 400:  # make tiny changes legible
                f = 400 / max(c.size)
                c = c.resize((int(c.width * f), int(c.height * f)), Image.LANCZOS)
            if max(c.size) > 1600:
                f = 1600 / max(c.size)
                c = c.resize((int(c.width * f), int(c.height * f)), Image.LANCZOS)
            p = crop_dir / f"{crop_prefix}-crop{i + 1}.png"
            c.save(p, optimize=True)
            crops.append(p)
    return ink / (w * ht), crops, len(boxes)


def _cluster(mask, merge_gap):
    """Bounding boxes of changed regions, merging boxes closer than merge_gap."""
    from PIL import Image
    small = mask.resize((max(1, mask.width // 8), max(1, mask.height // 8)), Image.BOX)
    w, h = small.size
    px = small.load()
    seen = [[False] * w for _ in range(h)]
    boxes = []
    for y in range(h):
        for x in range(w):
            if px[x, y] > 0 and not seen[y][x]:
                stack, x0, y0, x1, y1 = [(x, y)], x, y, x, y
                seen[y][x] = True
                while stack:
                    cx, cy = stack.pop()
                    x0, y0, x1, y1 = min(x0, cx), min(y0, cy), max(x1, cx), max(y1, cy)
                    for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                        if 0 <= nx < w and 0 <= ny < h and not seen[ny][nx] and px[nx, ny] > 0:
                            seen[ny][nx] = True
                            stack.append((nx, ny))
                boxes.append([x0 * 8, y0 * 8, (x1 + 1) * 8, (y1 + 1) * 8])
    merged = True
    while merged:
        merged = False
        for i in range(len(boxes)):
            for j in range(i + 1, len(boxes)):
                a, b = boxes[i], boxes[j]
                if (a[0] - merge_gap <= b[2] and b[0] - merge_gap <= a[2]
                        and a[1] - merge_gap <= b[3] and b[1] - merge_gap <= a[3]):
                    boxes[i] = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]
                    del boxes[j]
                    merged = True
                    break
            if merged:
                break
    return [tuple(b) for b in boxes]


# ------------------------------------------------------------------------------ report


def cmd_report(args):
    base_out, head_out, out = Path(args.base_out), Path(args.head_out), Path(args.outdir)
    img = out / "img"
    img.mkdir(parents=True, exist_ok=True)
    work = out / "work"
    work.mkdir(exist_ok=True)
    prefix = args.asset_url_prefix.rstrip("/") + "/" if args.asset_url_prefix else None
    bm = json.loads((base_out / "manifest.json").read_text()) if (base_out / "manifest.json").exists() else {}
    hm = json.loads((head_out / "manifest.json").read_text()) if (head_out / "manifest.json").exists() else {}

    def image_md(path, alt):
        if prefix:
            return f"![{alt}]({prefix}{path.name})"
        return f"*(image `{path.name}` is in the workflow artifact)*"

    sections, any_change = [], False
    for proj in sorted(set(bm) | set(hm)):
        b, h = bm.get(proj), hm.get(proj)
        title = f"### {proj}"
        if b is None:
            sections.append(f"{title}\n\nNew project in this PR.\n")
            any_change = True
            continue
        if h is None:
            sections.append(f"{title}\n\nProject removed in this PR.\n")
            any_change = True
            continue
        parts = []

        # Schematic: text diff then page overlays.
        sch_summary, sch_lines = None, []
        bn, hn = base_out / proj / "netlist.xml", head_out / proj / "netlist.xml"
        sheets_h, sheets_b = [], []
        if bn.exists() and hn.exists():
            nb, nh = load_netlist(bn), load_netlist(hn)
            sheets_b, sheets_h = nb["sheets"], nh["sheets"]
            sch_summary, sch_lines = diff_netlists(nb, nh)
        sch_imgs = []
        bpdf, hpdf = base_out / proj / "schematic.pdf", head_out / proj / "schematic.pdf"
        if bpdf.exists() and hpdf.exists():
            bp = rasterize(bpdf, 150, work / f"{proj}-sch-base")
            hp = rasterize(hpdf, 150, work / f"{proj}-sch-head")
            bnames = [n for _, n in sheets_b]
            hnames = [n for _, n in sheets_h]
            if len(bp) != len(bnames) or len(hp) != len(hnames):  # fall back to page numbers
                bnames = [f"/page {i + 1}" for i in range(len(bp))]
                hnames = [f"/page {i + 1}" for i in range(len(hp))]
            bmap, hmap = dict(zip(bnames, bp)), dict(zip(hnames, hp))
            for name in [n for n in hnames] + [n for n in bnames if n not in hmap]:
                tag = re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_") or "root"
                o = img / f"{proj}-sch-{tag}.png"
                res = overlay(bmap.get(name), hmap.get(name), o, img, f"{proj}-sch-{tag}", max_crops=3)
                if res:
                    sch_imgs.append((name, o, res))
        if sch_lines or sch_imgs:
            parts.append(f"#### Schematic" + (f" — {sch_summary}" if sch_summary else ""))
            if sch_lines:
                parts.append("<details><summary>Component and net changes</summary>\n\n"
                             + "\n".join(sch_lines) + "\n\n</details>\n")
            for name, o, (frac, crops, n) in sch_imgs:
                body = image_md(o, f"{proj} {name}")
                for c in crops:
                    body += "\n\n" + image_md(c, f"{proj} {name} detail")
                parts.append(f"<details open><summary>Sheet <code>{name}</code> — {n} changed "
                             f"area{'s' if n != 1 else ''}</summary>\n\n{body}\n\n</details>\n")

        # PCB.
        pcb_lines = []
        bb, hb = base_out / proj / "board.kicad_pcb", head_out / proj / "board.kicad_pcb"
        if bb.exists() and hb.exists():
            pcb_lines = diff_pcbs(load_pcb(bb), load_pcb(hb))
        pcb_imgs = []
        bl, hl = dict(b.get("layers", [])), dict(h.get("layers", []))
        for layer in list(hl) + [l for l in bl if l not in hl]:
            if layer not in bl or layer not in hl:
                pcb_imgs.append((layer, None, "layer added/removed"))
                continue
            bp = rasterize(base_out / proj / bl[layer], 300, work / f"{proj}-{layer}-base")
            hp = rasterize(head_out / proj / hl[layer], 300, work / f"{proj}-{layer}-head")
            if not bp or not hp:
                continue
            o = img / f"{proj}-pcb-{layer.replace('.', '_')}.png"
            res = overlay(bp[0], hp[0], o, img, f"{proj}-pcb-{layer.replace('.', '_')}", max_crops=3)
            if res:
                pcb_imgs.append((layer, o, res))
        if pcb_lines or pcb_imgs:
            parts.append("#### PCB")
            if pcb_lines:
                parts.append("<details open><summary>Footprint, routing and net changes</summary>\n\n"
                             + "\n".join(pcb_lines) + "\n\n</details>\n")
            for layer, o, res in pcb_imgs:
                if o is None:
                    parts.append(f"- Layer `{layer}`: {res}\n")
                    continue
                frac, crops, n = res
                body = image_md(o, f"{proj} {layer}")
                for c in crops:
                    body += "\n\n" + image_md(c, f"{proj} {layer} detail")
                parts.append(f"<details><summary>Layer <code>{layer}</code> — {n} changed "
                             f"area{'s' if n != 1 else ''}</summary>\n\n{body}\n\n</details>\n")
        if parts:
            any_change = True
            sections.append(title + "\n\n" + "\n".join(parts))

    legend = ("Overlay colours: **red** = added in this PR, **cyan** = removed, black = unchanged. "
              "Orange boxes frame the changed areas.")
    if any_change:
        body = f"{MARKER}\n## KiCad design diff\n\n{legend}\n\n" + "\n".join(sections)
    else:
        body = f"{MARKER}\n## KiCad design diff\n\nNo schematic or PCB changes against the merge base.\n"
    footer = f"\n---\n<sub>{args.footer}</sub>\n" if args.footer else ""
    if len(body) + len(footer) > COMMENT_LIMIT:
        body = body[: COMMENT_LIMIT - 400] + ("\n\n… *comment truncated; the full images are in the "
                                              "workflow artifact.*\n")
    (out / "comment.md").write_text(body + footer)
    (out / "changed").write_text("1" if any_change else "0")
    shutil.rmtree(work, ignore_errors=True)
    print(f"report: {'changes' if any_change else 'no changes'}; {len(list(img.glob('*.png')))} images; "
          f"{len(body)} chars")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("export")
    e.add_argument("tree")
    e.add_argument("outdir")
    e.set_defaults(fn=cmd_export)
    r = sub.add_parser("report")
    r.add_argument("base_out")
    r.add_argument("head_out")
    r.add_argument("outdir")
    r.add_argument("--asset-url-prefix", default="")
    r.add_argument("--footer", default="")
    r.set_defaults(fn=cmd_report)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
