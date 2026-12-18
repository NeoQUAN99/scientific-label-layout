"""Apply one language variant and produce an independently inspectable label ledger."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import xml.etree.ElementTree as ET

from PIL import Image, ImageChops, ImageDraw

from layout import contains, get_font, overlap, reconstruct, rect, solve
from repair import analyze, match

SVG = "{http://www.w3.org/2000/svg}"
ET.register_namespace("", SVG[1:-1])
ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def index(root):
    nodes = {}
    for node in root.iter():
        key = node.get("id")
        if key:
            if key in nodes:
                raise ValueError(f"duplicate SVG id {key}")
            nodes[key] = node
    return nodes


def canvas_for(root):
    if root.tag != SVG+"svg":
        raise ValueError("SVG namespace required")
    if "viewBox" in root.attrib:
        x,y,w,h = map(float,root.get("viewBox").replace(","," ").split())
        return rect([x,y,x+w,y+h])
    return rect([0,0,float(root.get("width").removesuffix("px")),float(root.get("height").removesuffix("px"))])


def svg(source, plan, out):
    if any("runs" in e for e in plan["edits"]):
        raise ValueError("formula runs require PNG")
    if any(e.get("action")=="delete" for e in plan["edits"]):
        raise ValueError("explicit deletion is supported on PNG inputs only")
    tree = ET.parse(source)
    root = tree.getroot()
    nodes = index(root)
    parents = {child:parent for parent in root.iter() for child in parent}
    original = copy.deepcopy(root)
    layouts = solve(plan,canvas_for(root))
    for item,layout in zip(plan["edits"], layouts):
        key = item["id"]
        node = nodes[key]
        if node.tag != SVG+"text" or any(c.tag != SVG+"tspan" for c in node):
            raise ValueError(f"{key}: expected dedicated SVG text")
        parent = node
        while parent is not None:
            if parent.get("transform") or "transform:" in parent.get("style","").replace(" ",""):
                raise ValueError(f"{key}: convert transformed geometry to root coordinates before layout")
            parent = parents.get(parent)
        old = "".join(node.itertext())
        if item.get("expected_old",old) != old:
            raise ValueError(f"{key}: stale source text")
        layout["old"] = old
        node.text = None
        for child in list(node):
            node.remove(child)
        for attr in ("dx","dy","rotate","textLength","lengthAdjust","baseline-shift"):
            node.attrib.pop(attr,None)
        style = {"font-size":str(layout["font_size"])+"px","font-family":item["font_family"],
                 "text-anchor":"start","dominant-baseline":"alphabetic","letter-spacing":"normal",
                 "word-spacing":"normal","font-weight":str(item.get("weight","normal")),
                 "font-style":item.get("font_style","normal"),"white-space":"pre"}
        if "fill" in item:
            style["fill"] = item["fill"]
        parts = [s for s in node.get("style","").split(";")
                 if s.strip() and s.split(":")[0].strip() not in set(style)|{"font","baseline-shift"}]
        node.set("style",";".join(parts+[k+":"+v for k,v in style.items()]))
        for prop,value in style.items():
            if prop!="white-space":
                node.set(prop,value)
        node.set("{http://www.w3.org/XML/1998/namespace}space","preserve")
        node.set("x",str(layout["positions"][0][0]))
        node.set("y",str(layout["positions"][0][1]))
        fonts=[item,*item.get("fallback_fonts",[])]
        for text,(x,y),i in zip(layout["lines"],layout["positions"],layout["font_choices"]):
            ET.SubElement(node,SVG+"tspan",{"x":str(x),"y":str(y),
                          "font-family":fonts[i]["font_family"]}).text=text
    tree.write(out,encoding="utf-8",xml_declaration=True)
    result = ET.parse(out).getroot()
    actual = index(result)
    for entry in layouts:
        spans = list(actual[entry["id"]])
        entry["actual"] = reconstruct([c.text or "" for c in spans], entry["joins"])
        if entry["actual"] != entry["expected"]:
            raise ValueError(f"{entry['id']}: text readback failed")
    def shield(root):
        ids = index(root)
        for entry in layouts:
            node = ids[entry["id"]]
            tail = node.tail
            node.clear()
            node.set("id",entry["id"])
            node.tail = tail
        return ET.tostring(root)
    if shield(original) != shield(result):
        raise ValueError("unexpected changes outside target nodes")
    return layouts, {"check":"SVG tree outside approved text nodes","pass":True}


def raster(source,plan,out):
    with Image.open(source) as original:
        if original.format!="PNG" or original.mode not in ("RGBA","RGB","P"):
            raise ValueError("expected RGB, RGBA or indexed PNG")
        image = original.convert("RGBA" if "transparency" in original.info else "RGB") if original.mode=="P" else original.copy()
        dpi = original.info.get("dpi")
        profile = original.info.get("icc_profile")
    canvas = (0,0,*image.size)
    plan=copy.deepcopy(plan)
    allowed = Image.new("L",image.size,0)
    original = image.copy()
    if "repair_png" in plan:
        with Image.open(plan["repair_png"]) as repaired:
            if repaired.size!=image.size:
                raise ValueError("repair image size mismatch")
            restored = repaired.convert(image.mode)
    else:
        restored = None
    audits=[]
    for item in plan["edits"]:
        entry={"id":item["id"]}
        if not item.get("expected_old","").strip():
            raise ValueError("PNG requires expected_old and visual location check")
        region = rect(item["erase"])
        if not contains(canvas,region) or any(int(x)!=x for x in region):
            raise ValueError("erase coordinates must be integers inside the image")
        if "mask" in item:
            with Image.open(item["mask"]) as m:
                mask = m.convert("L")
            if mask.size!=image.size or not mask.getbbox() or not contains(region,mask.getbbox()):
                raise ValueError("erase mask must be full size, nonempty and confined to erase region")
            if mask.histogram()[1:255].count(0)!=254:
                raise ValueError("use an explicit binary mask")
        else:
            mask = Image.new("L",image.size)
            mask.paste(255,region)
        for area in plan.get("protected",[]):
            if mask.crop(area).getbbox():
                raise ValueError(f"{entry['id']}: erase would change protected pixels")
        if ImageChops.multiply(mask,allowed).getbbox():
            raise ValueError("overlapping erase masks")
        patch,local,audit,ink=analyze(original,item,region,mask,restored)
        if "match_old" in item:
            best=match(item,ink)
            audit["font_match"]=best
            if item["match_old"].get("apply"):
                if best["error"]>0.15 or not item["min_font_size"]<=best["size"]<=item["font_size"]:
                    raise ValueError("uncertain match or size outside limits; inspect font_match first")
                font=item["match_old"]["fonts"][best["candidate"]]
                item.update(font_file=font["font_file"],font_family=font["font_family"],
                            font_index=font.get("font_index",0),font_size=best["size"])
        image.paste(patch,region,local)
        mask.paste(local,region)
        entry["repair_check"]=audit
        allowed = ImageChops.lighter(allowed,mask)
        entry["erase"] = region
        entry["old_declared"] = item.get("expected_old")
        audits.append(entry)
    layouts=solve(plan,canvas)
    for entry,audit in zip(layouts,audits):
        entry.update(audit)
    for item,entry in zip(plan["edits"],layouts):
        if entry.get("action")=="delete":
            area=entry["erase"]
            delta=ImageChops.difference(original.crop(area),image.crop(area))
            if not any(b.getbbox() for b in delta.split()):
                raise ValueError(f"{entry['id']}: deletion did not change any pixels")
            entry.update(actual=None,needs_visual_readback=True)
            continue
        fonts=[item,*item.get("fallback_fonts",[])]
        alpha = Image.new("L", image.size)
        painter = ImageDraw.Draw(alpha)
        fragments=[(line,pos,i,entry["font_size"]) for line,pos,i in
                   zip(entry["lines"],entry["positions"],entry["font_choices"])]
        if "runs" in entry:
            fragments=[(r["text"],(r["x"],r["y"]),entry["font_choices"][0],r["size"])
                       for r in entry["runs"]]
        for line,position,i,size in fragments:
            style=fonts[i]
            font=get_font(style["font_file"],size,style.get("font_index",0))
            painter.text(position,line,font=font,anchor="ls",fill=255)
        if not alpha.getbbox() or not contains(entry["box"],alpha.getbbox()):
            raise ValueError("text ink extends beyond assigned bounds")
        for area in plan.get("protected",[]):
            if alpha.crop(area).getbbox():
                raise ValueError("protected region intersects ink")
        background = image.copy()
        image.paste(Image.new(image.mode,image.size,item.get("fill","#111111")),(0,0),alpha)
        if not any(b.getbbox() for b in ImageChops.difference(image,background).split()):
            raise ValueError("label is invisible against background")
        allowed = ImageChops.lighter(allowed,alpha.point(lambda x:255 if x else 0))
        entry["drawn_text"] = reconstruct(entry["lines"],entry["joins"])
        if entry["drawn_text"] != entry["expected"]:
            raise ValueError("drawing string mismatch")
        entry["actual"] = None
        entry["needs_visual_readback"] = True
    options = {k:v for k,v in {"dpi":dpi,"icc_profile":profile}.items() if v}
    image.save(out,format="PNG",**options)
    with Image.open(out) as actual:
        if actual.mode != original.mode or actual.size != original.size:
            raise ValueError("raster dimensions or mode changed")
        diff = ImageChops.difference(actual,original)
        for band in diff.split():
            if ImageChops.multiply(band,ImageChops.invert(allowed)).getbbox():
                raise ValueError("pixels outside allowed masks changed")
    return layouts, {"check":"all decoded channels outside erase and glyph masks",
                     "outside_changed_pixels":0,"pass":True}


def run(source, plan, target, evidence):
    if len({p.resolve() for p in [source,target,evidence]})<3:
        raise ValueError("source, target and evidence paths must differ")
    if target.exists() or evidence.exists():
        raise FileExistsError("use fresh output paths")
    kind=source.suffix.lower()
    if kind not in {".svg",".png"} or target.suffix.lower()!=kind:
        raise ValueError("expected matching SVG or PNG extensions")
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        art = Path(tmp)/target.name
        entries, guard = (svg if kind==".svg" else raster)(source,plan,art)
        report = {"case_id":plan.get("case_id"),"mode":plan["mode"],"source_sha256":digest(source),
                  "output":target.name,"output_sha256":digest(art),"labels":entries,
                  "protection":guard,"render_review":"pending","target_count":len(entries)}
        evidence.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
        art.replace(target)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    for arg in ("source","plan","target","evidence"):
        parser.add_argument(arg,type=Path)
    args=parser.parse_args()
    if args.plan.resolve() in {args.target.resolve(),args.evidence.resolve()}:
        parser.error("plan file is read only")
    try:
        run(args.source,json.loads(args.plan.read_text(encoding="utf-8-sig")),args.target,args.evidence)
    except (ValueError,KeyError,TypeError,OSError,ET.ParseError) as err:
        parser.exit(2,f"layout failed: {err}\n")
