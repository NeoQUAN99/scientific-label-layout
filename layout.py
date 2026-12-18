"""Plan text in pixel or SVG user coordinates. All rectangles are [left, top, right, bottom)."""
import math
import re
from functools import lru_cache

from PIL import ImageFont

HAN = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")
TOKEN = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]|\s+|[^\s\u3400-\u9fff\uf900-\ufaff]+")
CLOSING = set("，。；：、）】,.;:)]%")
OPENING = set("（【([")
# Do not break between a quantity and its following unit.
QUANTITY = re.compile(r"[−+\-]?\d+(?:\.\d+)?(?:[eE][+\-]?\d+)?$")
UNIT = re.compile(r"(?:[µμmnpkMG]?g|[µμmnpkM]?m|mol|[µμmn]?L|[µμmn]?M|°[CF]|K|s|h|%|Pa|Hz)(?:$|[/⁻²³·)])")


def rect(values):
    if len(values) != 4 or any(not isinstance(v, (int, float)) or not math.isfinite(v) for v in values):
        raise ValueError("invalid rectangle")
    l, t, r, b = values
    if l >= r or t >= b:
        raise ValueError(f"empty rectangle {values}")
    return tuple(values)


def contains(outer, inner):
    return all((outer[0] <= inner[0], outer[1] <= inner[1], outer[2] >= inner[2], outer[3] >= inner[3]))


def overlap(a, b, gap=0):
    return a[0] < b[2]+gap and b[0] < a[2]+gap and a[1] < b[3]+gap and b[1] < a[3]+gap


def terms(item, mode):
    if mode == "exact":
        values = [item["text"]]
    elif mode in ("zh", "en"):
        values = [item[mode]]
    elif mode in ("zh-en","en-zh"):
        values = [item[k] for k in mode.split("-")]
    else:
        raise ValueError(f"unsupported language mode {mode}")
    if not all(isinstance(v, str) and v.strip() for v in values):
        raise ValueError(f"empty target for {item['id']}")
    if "en" in mode and HAN.search(item["en"]):
        raise ValueError(f"unexpected Chinese text in English field {item['id']}")
    return "\n".join(values)


@lru_cache(maxsize=96)
def get_font(path, size, index):
    return ImageFont.truetype(path, size, index=index)


@lru_cache(maxsize=8192)
def mask_signature(font, char):
    mask = font.getmask(char)
    return mask.size, bytes(mask)


def check_glyphs(font, text):
    unknown = mask_signature(font, "\u0378")
    bad = sorted(c for c in set(text) if not c.isspace() and mask_signature(font,c) == unknown)
    if bad:
        raise ValueError("missing glyphs " + repr(bad))


def units(text):
    chunks = []
    for atom in TOKEN.findall(text):
        if not chunks:
            chunks.append(atom)
        elif atom.isspace() or atom[0] in CLOSING or chunks[-1][-1] in OPENING:
            chunks[-1] += atom
        elif QUANTITY.search(chunks[-1].strip()) and UNIT.match(atom):
            chunks[-1] += atom
        elif atom.startswith("(") and atom.endswith(")") and len(atom)<=12:
            chunks[-1] += atom
        else:
            chunks.append(atom)
    return chunks


def wrap(text, font, width):
    """Keep the original whitespace as explicit joiners so an audit can reconstruct exact text."""
    lines, joins = [], []
    for paragraph in text.split("\n"):
        if not paragraph.strip():
            raise ValueError("empty line in target")
        if lines:
            joins.append("\n")
        current = ""
        for piece in units(paragraph):
            if current and font.getlength((current + piece).rstrip()) > width:
                lines.append(current.rstrip())
                joins.append(current[len(current.rstrip()):])
                current = ""
            current += piece
        lines.append(current)
    return lines, joins


def shape(item, text, fonts, box, gap):
    left, top, right, bottom = box
    width, height = right-left, bottom-top
    lines, joins, used = [], [], []
    for paragraph,(font,style) in zip(text.split("\n"),fonts):
        segment, separators = wrap(paragraph, font, width)
        if lines:
            joins.append("\n")
        lines.extend(segment)
        joins.extend(separators)
        used.extend([(font,style)]*len(segment))
    if len(lines) > item.get("max_lines", 100):
        return
    bounds = [f.getbbox(line,anchor="ls") for (f,_),line in zip(used,lines)]
    size = fonts[0][0].size
    asc = max(-b[1] for b in bounds)
    desc = max(b[3] for b in bounds)
    step = max(asc+desc+gap, math.ceil(size * item.get("spacing", 1.2)))
    needed = asc+desc + (len(lines)-1)*step
    if needed > height:
        return
    alignment = {"left":0, "center":.5, "right":1}[item.get("align","center")]
    baseline = item.get("baseline",math.ceil(top)+(math.floor(bottom)-math.ceil(top)-needed)//2+asc)
    positions, ink = [], []
    for i, (l,t,r,b) in enumerate(bounds):
        x = round(left + alignment*(width-r+l) - l)
        y = baseline + i*step
        bb = (x+l,y+t,x+r,y+b)
        if not contains(box,bb):
            return
        positions.append([x,y])
        ink.append(bb)
    return dict(lines=lines, joins=joins, positions=positions, ink=ink, font_size=size,
                font_choices=[style for _,style in used], box=box)


def formula(item,text,style,index,size,box):
    runs=item["runs"]
    if "\n" in text or "".join(r["text"] for r in runs)!=text:
        raise ValueError("formula runs must reproduce one exact line")
    x=0
    parts=[]
    for run in runs:
        role=run.get("role","normal")
        scale,shift={"normal":(1,0),"super":(.7,-.43),"sub":(.7,.23)}[role]
        n=round(size*scale)
        if n<item.get("min_script_size",item["min_font_size"]):
            return
        font=get_font(style["font_file"],n,style.get("font_index",0))
        dy=round(size*shift)
        l,t,r,b=font.getbbox(run["text"],anchor="ls")
        parts.append(dict(text=run["text"],role=role,size=n,x=round(x),y=dy,
                          bounds=[round(x)+l,t+dy,round(x)+r,b+dy]))
        x+=font.getlength(run["text"])
    l,t,r,b=[fn(p["bounds"][i] for p in parts) for i,fn in enumerate([min,min,max,max])]
    align={"left":0,"center":.5,"right":1}[item.get("align","center")]
    dx=round(box[0]-l+align*(box[2]-box[0]-r+l))
    dy=item.get("baseline",round((box[1]+box[3]-b-t)/2))
    bb=[dx+l,dy+t,dx+r,dy+b]
    if not contains(box,bb):
        return
    for p in parts:
        p["x"]+=dx
        p["y"]+=dy
        del p["bounds"]
    return dict(lines=[text],joins=[],positions=[[dx,dy]],ink=[bb],font_size=size,
                font_choices=[index],box=box,runs=parts)


def candidates(item, text, canvas, protected, gap):
    boxes = [rect(b) for b in item["boxes"]]
    largest, smallest = item["font_size"], item["min_font_size"]
    if not 0 < smallest <= largest <= 2048 or not boxes:
        raise ValueError("invalid size or empty box list")
    styles = [item,*item.get("fallback_fonts",[])]
    selected = []
    for paragraph in text.split("\n"):
        for index,style in enumerate(styles):
            try:
                check_glyphs(get_font(style["font_file"],largest,style.get("font_index",0)),paragraph)
            except ValueError:
                if index==len(styles)-1:
                    raise
            else:
                selected.append(index)
                break
    for size in range(largest, smallest-1, -1):
        fonts=[(get_font(styles[i]["font_file"],size,styles[i].get("font_index",0)),i) for i in selected]
        for box in boxes:
            if "runs" in item:
                layout=formula(item,text,styles[selected[0]],selected[0],size,box)
            else:
                layout = shape(item, text, fonts, box, gap)
            if layout and all(contains(canvas,a) and not any(overlap(a,p,gap) for p in protected)
                              for a in layout["ink"]):
                yield layout


def solve(plan, canvas):
    gap = plan.get("gap",2)
    if not isinstance(gap,int) or gap < 0:
        raise ValueError("gap must be a nonnegative integer")
    protected = [rect(p) for p in plan.get("protected",[])]
    edits = plan["edits"]
    ids = [e["id"] for e in edits]
    if not ids or len(ids)!=len(set(ids)) or any(not key for key in ids):
        raise ValueError("empty or duplicate label id")
    if "required_ids" in plan and sorted(plan["required_ids"]) != sorted(ids):
        raise ValueError("label inventory mismatch")
    choices = {}
    for item in edits:
        key = item["id"]
        action = item.get("action","replace")
        if action == "delete":
            if not item.get("expected_old","").strip() or any(item.get(k) for k in ("text","zh","en")):
                raise ValueError(f"{key}: deletion requires original text and no replacement")
            choices[key] = [dict(id=key,action=action,expected="",ink=[],lines=[])]
            continue
        if action != "replace":
            raise ValueError(f"unknown action {action}")
        text = terms(item,plan["mode"])
        choices[key] = [dict(id=key,expected=text,**c) for c in candidates(item,text,canvas,protected,gap)]
        if not choices[key]:
            raise ValueError(f"{key}: no legal fit within bounds, font limits and protected regions")
    order = sorted(ids, key=lambda k:len(choices[k]))
    chosen = {}
    budget = 50000

    def place(i):
        nonlocal budget
        if i == len(order):
            return True
        key = order[i]
        for layout in choices[key]:
            budget -= 1
            if budget < 0:
                raise ValueError("layout search budget exceeded; narrow candidate boxes")
            if any(overlap(a,b,gap) for a in layout["ink"] for c in chosen.values() for b in c["ink"]):
                continue
            chosen[key] = layout
            if place(i+1):
                return True
            del chosen[key]
        return False

    if not place(0):
        raise ValueError("label collision: supply alternate approved boxes")
    return [chosen[key] for key in ids]


def reconstruct(lines, joins):
    if len(joins)+1 != len(lines):
        raise ValueError("wrong number of rendered lines")
    return lines[0]+"".join(j+s for j,s in zip(joins,lines[1:]))
