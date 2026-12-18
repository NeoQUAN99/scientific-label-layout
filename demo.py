"""Run the bilingual example with a local CJK font."""
from pathlib import Path
import sys, json, subprocess
from PIL import ImageFont

root = Path(__file__).resolve().parent
font = Path(sys.argv[1]).resolve()
out = Path(sys.argv[2]).resolve()
out.mkdir(parents=True, exist_ok=False)
family = ImageFont.truetype(str(font), 21).getname()[0]
plan = dict(case_id="demo", mode="zh-en", required_ids=["a"], gap=2,
            protected=[[251,20,295,75]], edits=[dict(
                id="a", expected_old="Lenght", zh="长度", en="Length (µm)",
                boxes=[[10,6,240,94]], max_lines=2, align="center",
                font_file=str(font), font_family=family, font_size=21,
                min_font_size=16, fill="#17384B")])
(out/"plan.json").write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding="utf8")
for script, args in [
    ("labels.py", [root/"example.svg","plan.json","corrected.svg","ledger.json"]),
    ("check_svg.py", ["corrected.svg","plan.json","ledger.json","preview.png","rendered.json"])]:
    subprocess.run([sys.executable,root/script,*args],cwd=out,check=True)
