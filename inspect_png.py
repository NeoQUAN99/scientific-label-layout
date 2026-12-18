"""Verify staged inputs or create paired inspection crops, never mark a visual pass."""
import argparse
import hashlib
import json
from pathlib import Path
from PIL import Image


def read(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def inputs(case_path):
    case=read(case_path)
    root=case_path.resolve().parent
    for row in case["input_files"]:
        p=(root/row["path"]).resolve()
        if not p.is_relative_to(root) or not p.is_file():
            raise ValueError("missing input or path outside case directory: "+p.name)
        if p.stat().st_size!=row["bytes"] or digest(p)!=row["sha256"]:
            raise ValueError("size or SHA256 mismatch: "+p.name)
        if p.suffix.lower()==".png":
            with Image.open(p) as im:
                print(p.name,im.size,im.mode)
                im.verify()
    print(case["case_id"],json.dumps(case["output_contract"],ensure_ascii=False))


def pairs(source,figure,ledger,out):
    data=read(ledger)
    if (digest(source),digest(figure))!=(data["source_sha256"],data["output_sha256"]):
        raise ValueError("wrong image or stale ledger")
    out.mkdir(parents=True,exist_ok=False)
    with Image.open(source) as a,Image.open(figure) as b:
        if a.size!=b.size:
            raise ValueError("dimension mismatch")
        for i,row in enumerate(data["labels"],1):
            areas=[row["erase"],*row.get("ink",[])]
            x,y,r,t=[int(fn(box[j] for box in areas)) for j,fn in enumerate([min,min,max,max])]
            box=(max(0,x-16),max(0,y-16),min(a.width,r+16),min(a.height,t+16))
            w,h=box[2]-box[0],box[3]-box[1]
            scale=max(1,min(3,1800//w,900//h))
            w,h=w*scale,h*scale
            sheet=Image.new("RGB",(w,h*2+5),"#708090")
            for im,offset in [(a,0),(b,h+5)]:
                crop=im.crop(box).convert("RGBA").resize((w,h),Image.Resampling.NEAREST)
                base=Image.new("RGB",(w,h),"white")
                base.paste(crop,(0,0),crop)
                sheet.paste(base,(0,offset))
            name=f"{i:03d}.png"
            sheet.save(out/name)
            print(name,row["id"],box)
    print("Review original above / rendered below. SHA256",data["output_sha256"])


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(dest="cmd",required=True)
    sub.add_parser("inputs").add_argument("case",type=Path)
    p=sub.add_parser("pairs")
    for field in ["source","figure","ledger","out"]:
        p.add_argument(field,type=Path)
    args=parser.parse_args()
    try:
        if args.cmd=="inputs":
            inputs(args.case)
        else:
            pairs(args.source,args.figure,args.ledger,args.out)
    except (ValueError,KeyError,OSError,TypeError) as e:
        parser.exit(2,f"inspection failed: {e}\n")
