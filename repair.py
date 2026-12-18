"""Local PNG checks. A contrast measurement cannot establish the identity of a word."""
from PIL import Image, ImageChops, ImageDraw
from layout import get_font, check_glyphs


def contrast(a,b):
    bands=ImageChops.difference(a,b).split()
    level=bands[0]
    for band in bands[1:]:
        level=ImageChops.lighter(level,band)
    return level


def gradient(source,region):
    """Interpolate between clean opposing edges of an isolated label area."""
    x,y,r,b=region
    w,h=r-x,b-y
    if min(w,h)<4:
        raise ValueError("need a clean margin around old text")
    crop=source.crop(region)
    edges=[crop.crop(t) for t in [(0,0,w,1),(0,h-1,w,h),(0,0,1,h),(w-1,0,w,h)]]
    def ramp(n):
        m=Image.new('L',(n,1))
        m.putdata([round(i*255/(n-1)) for i in range(n)])
        return m
    top,bottom,left,right=[e.resize((w,h),Image.Resampling.NEAREST) for e in edges]
    vertical=Image.composite(bottom,top,ramp(h).transpose(Image.Transpose.TRANSPOSE).resize((w,h)))
    horizontal=Image.composite(right,left,ramp(w).resize((w,h)))
    if contrast(vertical,horizontal).getextrema()[1]>6:
        raise ValueError("uneven gradient edges: expand clean margin or supply masked repair_png")
    return Image.blend(vertical,horizontal,0.5)


def analyze(source,item,region,mask,restored):
    crop=source.crop(region)
    method=item.get("repair","patch" if restored is not None else "flat")
    if method=="patch":
        if restored is None or "mask" not in item:
            raise ValueError("patch requires aligned repair_png and explicit mask")
        patch=restored.crop(region)
    elif method=="gradient":
        patch=gradient(source,region)
    elif method=="flat" and "background" in item:
        patch=Image.new(source.mode,crop.size,item["background"])
    else:
        raise ValueError("choose flat with background, gradient, or patch with repair_png")
    local=mask.crop(region)
    signal=contrast(crop,patch)
    if method=="patch":
        # Outside a narrow repair mask the repair layer may be unrelated.
        signal=ImageChops.multiply(signal,local)
    cutoff={"gradient":4,"flat":0,"patch":3}[method]
    ink=signal.point(lambda x:255 if x>cutoff else 0)
    bounds=ink.getbbox()
    count=ink.histogram()[255]
    if count<3 or min(bounds[2]-bounds[0],bounds[3]-bounds[1])<2:
        raise ValueError(f"{item['id']}: insufficient change, check old text and mask")
    if method!="patch":
        if 0 in bounds[:2] or bounds[2]==crop.width or bounds[3]==crop.height:
            raise ValueError(f"{item['id']}: foreground touches edge, inspect erase margin or background")
        if ImageChops.subtract(ink,local).getbbox():
            raise ValueError(f"{item['id']}: residual foreground outside mask")
        # Only replace pixels distinct from the estimated background.
        if method=="gradient":
            local=ImageChops.multiply(local,signal.point(lambda v:255 if v>1 else 0))
    elif item.get("old_fill"):
        # Use only for isolated text of a known color on a contrasting texture.
        old=Image.new(source.mode,crop.size,item["old_fill"])
        before=contrast(crop,old).point(lambda v:255 if v<=12 else 0)
        after=contrast(Image.composite(patch,crop,local),old).point(lambda v:255 if v<=12 else 0)
        if not before.getbbox() or ImageChops.multiply(before,after).getbbox():
            raise ValueError(f"{item['id']}: missing or residual old-color strokes")
    x,y=region[:2]
    audit=dict(method=method,contrast_pixels=count,
               detected_bounds=[x+bounds[0],y+bounds[1],x+bounds[2],y+bounds[3]],
               coverage="mask only" if method=="patch" else "isolated region")
    return patch,local,audit,ink


def match(item,ink):
    """Rank approved fonts and sizes against the old single-line raster silhouette."""
    spec=item['match_old']
    old=item['expected_old']
    if not old.strip() or '\n' in old:
        raise ValueError("match_old needs a single known word or line")
    target=ink.crop(ink.getbbox())
    candidates=[]
    for i,style in enumerate(spec['fonts']):
        for size in spec['sizes']:
            font=get_font(style['font_file'],size,style.get('font_index',0))
            try:
                check_glyphs(font,old)
            except ValueError:
                continue
            l,t,r,b=font.getbbox(old)
            test=Image.new("L",(r-l,b-t))
            ImageDraw.Draw(test).text((-l,-t),old,font=font,fill=255)
            if not test.getbbox():
                continue
            test=test.crop(test.getbbox()).point(lambda v:255 if v else 0)
            w,h=target.size
            score=abs(test.width-w)/w+abs(test.height-h)/h
            diff=ImageChops.difference(target,test.resize(target.size))
            score+=sum(j*n for j,n in enumerate(diff.histogram()))/(255*w*h)
            candidates.append((score,i,size))
    if not candidates:
        raise ValueError("no matching font candidate")
    score,i,size=min(candidates)
    style=spec['fonts'][i]
    return dict(font_family=style["font_family"],size=size,error=round(score,4),candidate=i)
