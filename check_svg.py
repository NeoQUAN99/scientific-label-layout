"""Rasterize the finished SVG and measure each target's visible contribution at output scale."""
import argparse
import copy
import hashlib
import io
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

from PIL import Image, ImageChops, ImageFilter
import resvg_py
from labels import index, canvas_for
from layout import contains


def render(root, fonts):
    content = ET.tostring(root,encoding="unicode")
    png = resvg_py.svg_to_bytes(svg_string=content,font_files=fonts)
    return Image.open(io.BytesIO(png)).convert("RGBA")


def visible_delta(first,second):
    channels=ImageChops.difference(first,second).split()
    diff=channels[0]
    for band in channels[1:]:
        diff=ImageChops.lighter(diff,band)
    return diff.point(lambda n:255 if n else 0)


def audit(path,plan,ledger,preview):
    if hashlib.sha256(path.read_bytes()).hexdigest()!=ledger["output_sha256"]:
        raise ValueError("SVG changed since layout")
    root = ET.parse(path).getroot()
    x0,y0,x1,y1 = canvas_for(root)
    fonts = sorted({f["font_file"] for e in plan["edits"] for f in [e,*e.get("fallback_fonts",[])]})
    actual = render(root,fonts)
    sx,sy = actual.width/(x1-x0),actual.height/(y1-y0)
    if abs(sx-sy)>0.001:
        raise ValueError("nonuniform viewport requires explicit coordinate mapping")
    def pixels(box):
        return (math.floor((box[0]-x0)*sx),math.floor((box[1]-y0)*sy),
                math.ceil((box[2]-x0)*sx),math.ceil((box[3]-y0)*sy))
    actual.save(preview)
    occupied=Image.new("L",actual.size)
    results=[]
    for entry in ledger["labels"]:
        variant=copy.deepcopy(root)
        node=index(variant)[entry["id"]]
        node.set("style",node.get("style","")+";display:none")
        delta=visible_delta(actual,render(variant,fonts))
        bounds=delta.getbbox()
        errors=[]
        if bounds is None:
            errors.append("no visible ink")
        elif not contains(pixels(entry["box"]),bounds):
            errors.append("rendered label outside box")
        if any(delta.crop(pixels(p)).getbbox() for p in plan.get("protected",[])):
            errors.append("ink on protected region")
        if ImageChops.multiply(delta,occupied).getbbox():
            errors.append("overlapping labels")
        # Enforce one pixel separation even when bounding boxes only just touch.
        occupied=ImageChops.lighter(occupied,delta.filter(ImageFilter.MaxFilter(3)))
        results.append(dict(id=entry["id"],visible_bounds=bounds,errors=errors))
    return {"labels":results,"pass":all(not r["errors"] for r in results),
            "preview":preview.name,"size":actual.size}


if __name__=="__main__":
    p=argparse.ArgumentParser()
    for arg in ["svg","plan","ledger","preview","report"]:
        p.add_argument(arg,type=Path)
    args=p.parse_args()
    if len({v.resolve() for v in vars(args).values()})!=5 or args.preview.exists() or args.report.exists():
        p.error("use separate fresh output paths")
    data=audit(args.svg,json.loads(args.plan.read_text(encoding="utf-8-sig")),
               json.loads(args.ledger.read_text(encoding="utf-8")),args.preview)
    args.report.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
    raise SystemExit(0 if data["pass"] else 2)
