"""Package a reviewed PNG according to the case's actual path contract."""
import argparse
import hashlib
import json
from pathlib import Path
from PIL import Image


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def deliver(case_path, original, figure, ledger_path, review_path, out):
    case, ledger, review = map(read,(case_path,ledger_path,review_path))
    cid=case["case_id"]
    if ledger["case_id"] != cid or review["case_id"] != cid:
        raise ValueError("case id mismatch")
    spec=case["output_contract"]
    if set(spec)!={"figure","labels_check"} or any(v["type"]!="path" for v in spec.values()):
        raise ValueError("adapt to this case's additional output fields before delivery")
    paths={k:v["value"] for k,v in spec.items()}
    if paths!={"figure":"figure.png","labels_check":"labels_check.json"}:
        raise ValueError("unexpected output filenames; use actual contract")
    if sha(original)!=ledger["source_sha256"] or sha(figure)!=ledger["output_sha256"]:
        raise ValueError("image hash changed after layout")
    if review["output_sha256"]!=ledger["output_sha256"]:
        raise ValueError("stale review")
    if ledger["protection"]["pass"] is not True or ledger["protection"]["outside_changed_pixels"]!=0:
        raise ValueError("pixel protection failed")
    with Image.open(original) as src, Image.open(figure) as dst:
        dst.load()
        mode=("RGBA" if "transparency" in src.info else "RGB") if src.mode=="P" else src.mode
        if dst.format!="PNG" or src.size!=dst.size or dst.mode!=mode:
            raise ValueError("image format, dimensions or mode changed")
    checks=review["labels"]
    reviews={r["id"]:r for r in checks}
    if len(reviews)!=len(checks) or sorted(reviews)!=sorted(r["id"] for r in ledger["labels"]):
        raise ValueError("incomplete or duplicate review ids")
    rows=[]
    for label in ledger["labels"]:
        record=reviews[label["id"]]
        if record.get("actual")!=label["expected"] or record.get("visual_pass") is not True:
            raise ValueError(f"{label['id']}: missing review or text mismatch")
        rows.append({**label,"actual":record["actual"],"needs_visual_readback":False,
                     "visual_pass":True,"review_note":record.get("note","")})
    if review.get("non_target_pass") is not True or not review.get("method","").strip():
        raise ValueError("missing structural review or method")
    report={"case_id":cid,"mode":ledger["mode"],"labels":rows,"protection":ledger["protection"],
            "non_target_pass":True,"method":review["method"],"output_sha256":ledger["output_sha256"]}
    out.mkdir(parents=True,exist_ok=True)
    if any((out/name).exists() for name in [*paths.values(),"result.json"]):
        raise FileExistsError("use a fresh output directory")
    (out/paths["figure"]).write_bytes(figure.read_bytes())
    for name,data in [(paths["labels_check"],report),("result.json",{"case_id":cid,**paths})]:
        (out/name).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
    if sha(out/paths["figure"])!=report["output_sha256"] or read(out/paths["labels_check"])!=report:
        raise ValueError("output readback failed")


if __name__=="__main__":
    p=argparse.ArgumentParser()
    for name in ("case","original","figure","ledger","review","out"):
        p.add_argument(name,type=Path)
    args=p.parse_args()
    try:
        deliver(args.case,args.original,args.figure,args.ledger,args.review,args.out)
    except (KeyError,TypeError,ValueError,OSError) as error:
        p.exit(2,f"delivery failed: {error}\n")
