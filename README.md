# Scientific Label Layout · 科研图文字修正与中英双语排版

[中文](#中文) · [English](#english)

| Original · 原图 | Verified render · 渲染复核 |
| --- | --- |
| ![Original label](example.svg) | ![长度 and Length (µm)](preview.png) |

## 中文

这套工具用于按勘误表修正 PNG 和 SVG 科研图中的标签。你提供核准的文字、字体、排版范围和保护区，程序测量文字、换行并检查是否触碰周围图形。示例把拼错的 Lenght 改成两行双语标签，并保护右侧箭头。

**成绩**　玻尔 Playground 北京化工大学分站赛第二期「文字修正与中英双语排版」获 100/100 分。仓库中的六个核心脚本、SKILL.md 和 SUBMISSION.md 与获分版本一致。示例与快速入门为发布时新增。

### 快速开始

使用 Python 3.10+，准备支持中英文和 µ 符号的本地字体。以下为 Windows 示例，每次运行请指定新的输出目录。

~~~sh
python -m pip install -r requirements.txt
python demo.py C:/Windows/Fonts/msyh.ttc output
~~~

打开 output/preview.png，核对双语文字、单位和箭头。检查 rendered.json 的 pass 及各标签的 errors。修改 output/plan.json 后，可按下方命令应用到其他 SVG。请按实际图件重设对象 ID、原文、矩形和保护区。

## English

Correct labels in scientific PNG and SVG figures using approved text, fonts, placement boxes and protected regions. The example fixes “Lenght”, adds Chinese and English labels, and preserves the arrow. Supply the translation and scientific units yourself.

**Competition result**　100/100 for label correction and bilingual layout in the second round of the Bohrium Playground competition at Beijing University of Chemical Technology. The six core scripts and two original Chinese documents match the scored submission. The quick start and example were added for this release.

### Quick start

Use Python 3.10+ and a local font that includes Chinese, Latin and µ. Run the commands above, replacing the font path with a font on your machine. Choose a fresh output directory each time. Inspect preview.png and the per-label checks in rendered.json.

### Custom SVG · 自定义 SVG

~~~sh
python labels.py original.svg plan.json corrected.svg ledger.json
python check_svg.py corrected.svg plan.json ledger.json preview.png rendered.json
~~~

Use the demo plan as a starting point. Set required_ids to the full target list. Each edit needs an exact expected_old value. Choose zh, en, zh-en, en-zh or exact. Boxes use left, top, right and bottom coordinates with exclusive right and bottom edges. Always check the rendered text and science manually.

### PNG

~~~sh
python labels.py original.png plan.json corrected.png ledger.json
python inspect_png.py pairs original.png corrected.png ledger.json crops
~~~

PNG edits need a separate plan with verified erase regions. Review the before and after crops for missing strokes and damage to nearby objects. Complex textures and transformed SVG text may need manual preparation. Never reuse the SVG demo coordinates on a different figure.

PNG 请单独设置擦除范围并复核前后裁片。复杂纹理、旋转文字和嵌套变换需要额外处理。程序无法判断科学结论或翻译是否正确。

[使用手册与参数 · Chinese guide](SKILL.md) · [作品说明与验证范围 · Validation notes in Chinese](SUBMISSION.md)
