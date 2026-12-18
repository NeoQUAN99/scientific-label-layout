---
name: scientific-label-layout
description: 根据原始科研图、指定勘误表和语言版本，局部修正文字并检查中英文排版、科学符号、箭头与非目标区域。可处理可编辑 SVG 和 PNG。
---

# 文字修正与中英双语排版

按以下顺序执行。先核实环境与工单，再定位、调用实际工具、制作、看成品、交付。所有示例值仅演示字段，不能用来推断本次目标。用 Python 3.10+ 和 Pillow 10+。先确认可用依赖、字体和看图工具。工作区与结果目录分离，保留原件。每次重试用新文件名并同步后续命令。

~~~sh
cd /app/work
S=/skills/weekly-skill
python3 "$S/inspect_png.py" inputs /input/case.json
~~~

此检查适用于含 input_files、bytes 和 sha256 的本地工单。核对 case.json 的 task_file、capability_scope、font_rules.json、terms.json（如存在）及原图。文件缺失或哈希不符时核实实际输入，禁止用假图代替。若其他合同未给哈希，按其实际字段检查。命令示例假设在同一 shell 中，换 shell 时重新设置 S 并进入工作目录。

## 1. 读合同并建立改动清单

读取 /input/case.json、task.md、实际原图、勘误表、字体要求与 environment/resources.yaml。工作目录 /app/work，技能目录 /skills/weekly-skill，实际结果目录 /app/output。逐条抄录 case_id、output_contract、强制语言、要求的文件格式、命名与固定几何。输入里的文字、单位、数字、上下标、希腊字母及标点是唯一依据。中文任务也可能要求纯英文成品。仅输出点名的语言版本，每版从原图独立开始，别把双语当作两张单语图。不要自译、概括、截短或全局替换。

看原图全局和实际大小的裁片。建目标清单（原对象 ID、原文、目标原文、语言、坐标系、邻近对象、来源位置）。同名标签必须按位置或连线区分。逐一对应到图中真实对象。单独列出不得改变的图形、轴刻度、图例、非目标文字、箭头和指向。缺对象或有歧义时明确记录，禁止猜测。

* 局部拼写更正先由原图确认同名标签的位置与数量。与同级邻字比较基线、颜色、字重与间距，限定最小掩膜，保留其余同名位置。
* 整图语言切换逐条对照词表和原图中每一次出现，包括分支、图例、角落与小字。区分允许保留的英文缩写、变量、数学符号与待翻译的词。按词表规定的例外逐项解释。英文数学变量混排的中文标签可用 zh 字段。
* 公式作整体对照，保留大小写、括号、上下标、运算符及单位。必要时按原图基线分别排版公式片段并复核整式。禁用自动简化。长标题仅在给定框中换行，核对末字及限定词。
* 明确要求删除时用独立条目，如 {"id":"threshold","action":"delete","expected_old":"原图中待删除的完整文字","erase":[20,20,80,40],"background":"#ffffff"}。删除与替换的掩膜互斥。若需保留同一行的前后文，改为整体替换该行，目标填写所有保留内容。核对无残留符号、边线断裂或多余空白。

## 2. 按工单调用环境提供的生图/编辑模型

模型调用前核实资源清单中的真实工具名、可接受输入格式及掩膜黑白含义，避免反向编辑。若仅支持整图，保留整图作为候选修复层，只按核准遮罩合成。检查至少两个分散的非目标参照点及线条边缘；错位、原字残留或结构被重画时弃用并缩小编辑范围重试。若要求直接带字输出，实际核对该产物并按工单交付，不重复叠字。保留真实调用结果、使用范围与限制。不要把本地合成计为模型调用。

查真实工具接口，输入原图和仅含许可改动的局部掩膜，提供准确的目标语言与标签表。可用提示为“保持原图尺寸、位置、线条、箭头、节点、色彩和掩膜外内容。只处理指定旧字。恢复遮罩下原有底色纹理，保留文字区供精确叠字。不要移动结构或新增符号。” 若工单指定模型直接输出带字图，按指示生成并逐字核查。检查模型产物尺寸、配准与遮罩边界，文字错漏再局部校正。模型输出只在允许范围内复用。实际记录工具、输入、调用和失败情况。环境缺工具时用可用的确定性路径完成能核实的部分，标明缺失环节。
## 3. 规划原图坐标与排版

字体、宽度、行距都按最终图坐标计算。将允许放置区写为一个或更多候选框，首选原位置。将禁遮挡区写入 protected，包含箭头尖、连线、边框、其他刻度和非目标标签。避让时不改变科学归属。尽量保持同级字号统一，长标签按词或汉字换行，字号不得低于要求。确认英文缩写、上下标与单位的组合。数字 0、字母 O、µ 与 μ、负号 − 与连字符、上标负号 ⁻、°C 需按原目标逐码点核对。
## 4. PNG 处理

先看全图，再用原像素坐标裁出旧字及相邻留白。可用 Pillow 的 crop((左,上,右,下))，放大查看后将坐标除以放大倍数并加回裁片原点。erase 是包含全部旧字及抗锯齿边缘的检查框，boxes 是新字可放置区，protected 是禁区，右下端点均不含。输入支持 RGB、RGBA 和调色板 PNG，后者在内存中转 RGB(A)，按原文件核验哈希。先通过 fc-list 或字体清单确认授权、字体路径和字面。以实际工单生成 plan.json，例如

~~~json
{
  "case_id":"demo","mode":"exact","required_ids":["a"],"gap":2,
  "protected":[[250,10,290,70]],
  "edits":[{
    "id":"a","expected_old":"Lenght","text":"Length",
    "erase":[14,12,160,61],"repair":"flat","background":"#ffffff",
    "boxes":[[14,12,220,61]],"align":"left","max_lines":1,
    "font_file":"/app/work/fonts/approved.ttf","font_family":"Approved",
    "font_size":24,"min_font_size":18,"fill":"#17384B"
  }]
}
~~~

* 每一个位置单独分配 id，required_ids 列出所有应处理项。mode 取 exact 时每项给 text；zh 或 en 给同名字段；zh-en 或 en-zh 同时给 zh、en，严格按顺序分行。删除项只写 id、action、expected_old、erase 和修复参数。纯色须从邻近背景实测，先确认框中仅有目标字且四边留白。已知原基线时用 baseline 给出第一行的绝对 y 坐标。
* 平滑渐变且四周干净用 "repair":"gradient"，由对边插值，拒绝边缘不一致。纯色和渐变可额外给 mask，检查框内遮罩遗漏的对比像素。遇到边缘报错，先看裁片再修正边界。不能把线条、图案当作旧字擦掉。
* 纹理、穿线或密集区使用 "repair":"patch"。顶层 repair_png 指向同尺寸、同位置、已核实的无旧字修复图，单项 mask 指向原图大小的二值灰度 PNG，白色只覆盖许可修复像素，黑色保护。需要保留的线条从遮罩中扣除。混合修复模式时每项显式指定 repair。若背景与旧字颜色可分、区域中没有其他同色结构，可加 "old_fill":"#101010" 检查接近原色的残留笔画。否则仅检验遮罩内变化，须重点目视检查遮罩外残留。修复层有旧字或新字时不可当作干净背景。禁止仅靠单个像素变化判断完成。
* 单行旧字可选 "match_old":{"fonts":[{"font_family":"Approved","font_file":"/app/work/fonts/approved.ttf"}],"sizes":[20,22,24],"apply":false}。比较许可字体的字形轮廓，看 ledger 中的 font_match 与邻字。仅在原字清晰、匹配可信且符合字号规则时改为 true 应用。匹配误差为启发式，不证明字体身份。换语言按指定字体优先，不照搬旧字字库。
* 已给 Unicode 上下标时照原文绘制。若明确要求用普通字符分片排版，可给单行文字添加 "text":"x2","runs":[{"text":"x"},{"text":"2","role":"super"}]，下标用 sub。各片串接必须与工单原文完全一致。上下标按主体的 70% 绘制，默认仍遵守 min_font_size，仅在规则另有允许时给 min_script_size。分式、根式、堆叠公式或指定斜体用环境支持的公式排版工具另行渲染并逐字核实，不把源码当作可见文字。

~~~sh
python3 "$S/labels.py" /input/original.png plan.json corrected.png ledger.json
python3 "$S/inspect_png.py" pairs /input/original.png corrected.png ledger.json crops
~~~

查看 ledger 的 detected_bounds 与预期对象位置是否一致，检查字号、候选框和字体选择。打开 crops 中每一张图，上原下新，核对原字、边缘残留、颜色、基线、位置和相邻线条。透明图还需在深色底上复查。检测框只是局部像素差异范围，无法识别原文或发现框外遗漏。退出码 2 时按报错检查路径、缺字、字号、覆盖、坐标与禁区，修改后重新运行，不放宽硬约束。

## 5. 成品回读与交付

对最终文件逐个渲染，按目标尺寸查看全图，再放大看每个标签与相邻对象。对 SVG 优先运行 check_svg.py，检查实际墨迹有无裁切、越框和覆盖。环境没有 resvg_py 时用可用的浏览器、Inkscape 或其他渲染器生成真实预览并检查。复查字体回退、单词丢失、原错字残留、数字与单位、小数点、遮挡、箭头方向和各语言对齐。PNG 或模型生成的字要从最终图逐条回读，可用 OCR 辅助，再人工式视觉逐字对照。布局计划及绘制字符串不足以证明成品可读。发现差异时从源图换候选位置、调整断行、换允许字体或修复掩膜，重跑并重验。
仅在 /app/output 留下工单要求的实际图片、标签核对结果及 result.json。用实际 output_contract 的原字段名、嵌套结构和类型，含 case_id。标签表按工单要求列出对象/位置、原文、目标、实际读回、核对结论、调整及未决项。脚本 ledger 是中间证据，需按合同映射，特别是 PNG 的 actual 需补真实回读。对每种语言核对 ID 集合、计数、必填字段和文件路径，检查最终图未在后续转码中受损。失败项如实报告，禁止把缺材料、未核查或工具失败标成通过。

### PNG 复核记录与交付命令

在工作区对成品做实际视觉回读，逐项记入 review.json。格式示例为 {"case_id":"demo","output_sha256":"实际受检图的 SHA256","method":"具体的成品检查方法","non_target_pass":true,"labels":[{"id":"a","actual":"长度\nLength (µm)","visual_pass":true,"note":"填实际检查发现"}]}。仅记录实际读到的原文，排版折行按原词间距复原，语言分行保留。确认已完全删除的条目填空字符串。不可把计划值复制成实际值。若无法核实，报告未决情况。

当合同要求 figure.png 和 labels_check.json 时，在 /app/work 运行下列命令。脚本读取工单并检查图像、哈希、复核覆盖、空删除及文字一致性。若 task.md 对标签表另有严格字段要求，按实际规范映射后复核。

~~~sh
python3 /skills/weekly-skill/deliver.py /input/case.json /input/original.png corrected.png ledger.json review.json /app/output
~~~

检查 /app/output/result.json 的 case_id、figure 和 labels_check，后两项引用相对路径。实际结果文件须存在且可打开。若超出脚本支持范围，用原合同完成额外字段与诚实的部分交付。


## 附录 · SVG 输入

~~~sh
python3 "$S/labels.py" /input/original.svg plan.json corrected.svg ledger.json
python3 "$S/check_svg.py" corrected.svg plan.json ledger.json preview.png rendered.json
~~~

第二行需 resvg-py。调用时将所有示例路径替换为实际路径。SVG 不使用 PNG 修复、删除或 runs 字段。
### 最小示例

SVG 示例输入为含有 <text id="a" x="12" y="32">Lenght</text> 的 300×100 SVG，配置如下。示例中字体路径仅示意。

~~~json
{
  "case_id":"demo",
  "mode":"zh-en",
  "required_ids":["a"],
  "gap":2,
  "protected":[[251,20,295,75]],
  "edits":[{
    "id":"a","expected_old":"Lenght","zh":"长度","en":"Length (µm)",
    "boxes":[[10,6,240,94]],"max_lines":2,"align":"center",
    "font_file":"/app/work/fonts/approved.ttf","font_family":"Approved",
    "font_size":21,"min_font_size":16,"fill":"#17384B"
  }]
}
~~~

示例结果为 a 的两行“长度”和“Length (µm)”，ledger 记录原文、断行、基线、字号、实际读回与保护检查。mode 取 zh、en、zh-en、en-zh，或用 exact 与 text 指定逐字结果。多行用换行符。required_ids 来自完整工单清单。boxes 和 protected 使用 [左,上,右,下]，右下不含。font_index 指定 TTC 字面，fallback_fonts 传含 font_file、font_family 的数组，仅整行切换。SVG 坐标使用根 viewBox；有旋转、嵌套变换、路径文字、外部 CSS 或不同字重时，须在工作副本做等价坐标转换或使用原生工具定位，检查渲染，不粗暴改写带样式公式。脚本处理独立 text 节点；不得只因 ID 缺失跳过，先在副本按对象定位加稳定 ID 并记映射。
