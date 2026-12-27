# FigureLock 提交说明

## 好任务

**任务选择。** 本作品面向科研论文、汇报与课题申报中“同一系列的多张矢量图需要长期保持素材和视觉规则一致”的任务，尤其是新增一张图、替换一张图，或把不同作者绘制的图表汇总为同一套视觉规范的情况。

**适用对象与场景。** 典型输入是一组可编辑的 SVG 科研图，加一份明确的风格规范（命名色板、语义角色色、字体及字号层级、线宽、虚线、画布）、可用 SVG 素材及对应关系、可选的规范术语表，以及平台 `case.json` 中的 `output_contract`。例如：同一实验的剂量柱状图、时间曲线与流程图需要统一；流程图新增一个阶段时，培养箱、试管、酶标仪等对象必须继续使用已确认的素材，标题、图例、坐标轴与数据几何不能走样。

**典型输入与期望产出。** 输入为 `/input/case.json`、`task.md` 和案例文件；产出是科学内容保真的 SVG 成图、由交付 SVG 实际光栅化的 PNG 预览、归一化后的可复用素材副本、可继续约束新图的 `style_config.json`、记录真实素材来源和每次使用的 `asset_mapping.json`、术语变更审计 `terminology.json`、逐图内容与样式核验 `verification.json`、实际改动账本 `changes.json`、渲染状态 `previews/preview_status.json`，以及满足案例合同的 `result.json`。

**明确不处理的情况。** 不把只有 PNG/PDF 的扁平图谎称为可编辑矢量，不根据参考图凭空编造数据、斜率、误差棒、显著性标记或标签，不从模糊描述反推一个未经确认的“顶刊风格”，不把没有方向的术语表当成全局改字授权，不捏造官方分数。独立图像生成模型若脱离这些限制，可能改掉定量几何或科学措辞；本作品选择可审计的确定性矢量处理，把“不改变科学内容”放在首位。

**为什么值得做。** 科研系列图的一致性通常靠人工逐张调色、换字体、重画图标，成本高且容易漏改；直接让生成模型“统一风格”又有篡改数据、标签和节点结构的风险。把规则写成一个能真实执行、能检查、能把结果继续传给下一张图的 Skill，既能减少重复劳动，也让每次视觉修改有来源、有范围、有证据。

## 好作品

**入口与分工。** 根目录 [SKILL.md](SKILL.md) 是唯一入口，包含有效的 `name`、`description` YAML frontmatter，并给执行 Agent 一套明确操作规程：先读题面和真实合同，再运行，按 QA 与验收证据处理歧义，最后如实交付并复用配置。`scripts/figurelock.py` 提供 `run` 与 `check` 两个命令；`scripts/figurelock/` 按职责拆为：`pipeline.py` 编排、QA 与三份验收证据，`common.py` 多形态样式归一（对象/有序/下划线命名色板、语义角色别名、顶层字号字重表与 `font_map`）及 Lab 色差，`svg_ops.py` 仅改表示层的 XML/CSS 重写与保留源 `viewBox` 的等比画布锁定，`fl_assets.py` 素材解析、路径/圆形/矩形槽位拟合与保比例或显式放置，`text_terms.py` 整条标签精确匹配的术语替换、富 CSV/JSON 别名解析与审计，`fl_contract.py` 多形态合同解析、严格类型检查和最终证据内嵌，`render.py` 真实渲染、容器浏览器发现与降级披露。`templates/` 给出不依赖固定上游词表的样式、映射、术语、槽位和证据绑定模板；`docs/` 记录所有输入形式、失败恢复与边界。

**主要步骤与判断规则。**

1. **发现与对齐合同。** 同时尊重 `task.md`、内联/文件样式、资产表、术语表和 `output_contract`；支持常见科学图的颜色与样式同义词，不要求出题方采用作者私有格式。
2. **科学层冻结。** 只改颜色、字体、字号、描边、虚线、画布和表述属性；用原始文本多重集、`path.d` 多重集、横纵方向、可绘制节点数及调色板闭包逐图检查。术语表只允许匹配某个 `<text>` 的完整可见文本；长句、带单位标注、句中短语、子串和 `<tspan>` 合成的整句均不改，避免为了“统一措辞”篡改科学陈述。
3. **样式归一与闭包。** 命名色和显式 remap 优先，下划线或连字符色名（如 `data_main`）在归一化后解析，有序色板同时提供位置角色与默认系列顺序；其余颜色用 Lab 距离匹配到目标色板。语义角色（含 `semantic_role_colors`、`object_type_colours` 等别名）如 treated/control 在通用映射之后应用且每张图重新起算。字体、角色字号与字重（兼容 `typography.sizes/weights` 及顶层 `font_sizes/font_weights/type_scale/type_weights`）写入所有可编辑文本，描边和虚线按元素及祖先语义信号匹配。画布统一时保留源 `viewBox` 作为坐标系，只改目标宽高并设 `preserveAspectRatio="xMidYMid meet"`，整图等比居中、不裁切不拉伸，不同长宽比只产生同色留白带；已有全画布背景矩形被复用并同步根页面底色，如果原图没有该矩形，只在根元素记背景，不新增会改变节点数的矩形。
4. **素材真正落地。** 按显式槽位选择器或资产键/别名匹配占位对象；支持项目内联/外部数组或对象素材表，以及样式内嵌素材表。带可见标签的组保留标签，只替换其中的图形槽；保留槽位原变换，支持显式 placement、`natural-size`、`preserve_aspect: false`、圆形中心锚定，以及 rect/image/use/g/ellipse/解析后的 `path.d` 包围盒拟合。每个输出素材都有 SHA-256，`used_total` 只统计实际发生的替换，找不到来源或槽位时如实列为 `unmatched`。
5. **可解释的合同与状态。** `result.json` 始终包含 `case_id` 和原生交付摘要；合同解析覆盖字段映射、`fields`/`required_fields`、`required_outputs`、JSON Schema `properties + required`、类型、枚举状态同义词与对象型证据字段，也能把任务特需文件物化到指定路径。最终 `verification.json` 先落盘，再重建 `result.json`，确保内嵌的 `verification`、`changes`、`preview_status` 等对象是最终版本而非中间态。对于无法自动理解的必填字段，只能通过 `work/bindings.json` 绑定真实存在的文件、真实 JSON 数值或操作者实际观察到的事实；没有证据就保持 `partial`，不会伪造 `complete`。
6. **实际渲染与交付。** 先尝试 CairoSVG，再尝试 `svglib + reportlab`、无头 Chrome/Edge（包括 PATH、常见安装位和 Playwright 缓存）、Firefox、wkhtmltoimage 及 rsvg-convert、Inkscape、resvg、ImageMagick；PNG 必须由交付 SVG 产生并通过 `IHDR/IDAT/IEND` chunk 与 CRC32 完整性校验。只有全部不可用时才用标准库降级光栅器：它按锁定后的页面宽高建图，把源 `viewBox` 等比居中放入，并以声明的根背景色填充留白带；同时在 `preview_status.json` 里如实标记 `approximate: true`。`check` 再独立核对声明产物、`verification.json`、`changes.json`、`preview_status.json` 与最终清单哈希。

**如何调用与复用。** 运行入口是 `python3 -B /skills/weekly-skill/scripts/figurelock.py run --input /input --out /app/output --work /app/work`。新增或替换图稿时传入上次已确认的规范文件：`... run --input /new-case/input --out /new-case/output --work /new-case/work --style-config /confirmed/style_config.json`。新运行会把来源记为 `cli`，继续沿用同一组 token、角色、字号、线宽和虚线，而不是另起风格。遇到真实歧义时，Agent 只写 `work/overrides.json`（槽位、placement、已授权术语）、`work/style_overrides.json`（已批准样式事实）或 `work/bindings.json`（真实合同证据），然后重跑并检查渲染结果；不修改挂载的 Skill，也不靠手改 `result.json` 掩盖失败。

## 好效果

**实际做过的验证。** 所有验证均在本机 Windows、Python 3.12.16 上真实运行，测试输入由作品自备并逐项标注 `LOCAL SYNTHETIC`、`official: false`，不是官方隐藏案例，也不产生官方分数。

- `scripts/selftest.py`：8 个端到端合成案例，**60/60 条断言通过**。最新一次运行的流程状态依次为 `complete / complete / complete / complete / ok / complete / complete / COMPLETE`（`0105` 按合同枚举映射为 `ok`，`0108` 按合同枚举返回大写 `COMPLETE`），全部本地 QA 通过。覆盖：两图与三图的色板/字体/画布/语义角色统一，嵌套 `palette.colors` 与 `palette.series.values`、对象列表色板、字体映射、角色字重、角色描边、虚线与数据路径保持；三个真实 SVG 素材替换、旋转槽位原变换保留、显式 placement、标签保留与可复用素材副本；术语只匹配完整 `<text>` 标签，句子、单位、嵌套 tspan 与 `microtube`/`colorimetric` 子串不受影响；有背景矩形时不增删节点，无背景矩形时不新增矩形；JSON Schema 合同、状态同义词、`verification`/`changes`/`preview_status`/`content_preservation` 等对象型证据字段均嵌入最终版本，`manifest.json` 覆盖最终验收文件；`natural-size`、`preserve_aspect: false`、圆形中心锚定；项目内联数组素材表、内联 JSON 术语、字体栈列表与 `path.d` 槽位拟合；新增 `0108` 覆盖嵌套色板、`800x560` 字符串画布、`typography.weights`、显式 `rules`（含后代/子选择器与视觉属性安全过滤）、camelCase `dataStyleRole`、CSS selector 名不误计为颜色、行式素材表、外部 `output_contract.json` 与 PNG CRC32 损坏检测。
- `scripts/selftest_boundaries.py`：**5/5 条边界断言通过**，五个场景的实际流程状态依次为 `partial / complete / complete / partial / complete`。验证了缺失素材不会被计为使用；没有样式规范时输出快照与输入相等；上次导出的 `style_config.json` 能约束新增面板到同一调色板、Arial 字体和 800×560 画布；未知必填合同字段会如实使结果为 `partial`；只有提供明确证据绑定后，该字段才解析且结果转为 `complete`。
- `scripts/selftest_compat.py --render`：**6/6 条兼容性断言通过**，四个业务状态依次为 `complete / complete / COMPLETE / Complete`。覆盖显式规则在 `<defs>` 与普通元素中的生效范围及 `display`/`d` 安全拒绝、行式素材表 `figure_id/node_id/object_type/label/asset_file/icon_id` 双槽位映射、外部 `contracts/result_contract.json` 路径、`expectedType`/`allowedValues` 与 `sources`/`reproducibility`/`self_checks`/`asset_to_stage_mapping`/`previews` 别名、自动发现 `contract.json` 及枚举大小写归一、PNG `IHDR/IDAT/IEND`/CRC32/截断检测。
- `scripts/selftest_extended.py`：**3/3 条扩展回归通过**。验证 `data_main` 等下划线色名经归一化解析为语义角色、`semantic_role_colors` 别名生效、有序 `palette.colors` 生成位置角色与系列顺序、顶层 `font_sizes`/`type_weights` 进入角色表；画布锁定为 800×560 时源 `viewBox="0 0 640 480"` 保留并设 `xMidYMid meet`，根页面声明的背景色写入 `style` 与数据属性；直接调用降级光栅器生成 800×560 PNG，解码像素确认左右留白带为声明的 `#F0F4F8`、图形按统一缩放居中绘制。
- 独立 `figurelock.py check --json`：最新 `selftest-v7` 的 9 个输出目录、`compat-v7` 的 4 个输出目录与 `extended-v7` 的 1 个画布输出目录共 **14 个全部 `ok: true`、`issues: []`**。`manifest.json` 分别核对 selftest 的 19、22、22、16、17、15、15、17、17，compat 的 16、14、17、16，以及扩展画布的 14 个声明文件/哈希。需要 PNG 的案例由真实 `chrome-headless` 生成且通过 `IHDR/IDAT/IEND` chunk 与 CRC32 校验；`0106` 是纯放置回归，主动关闭了渲染，扩展画布场景也关闭了真实渲染而由单独的降级光栅器像素断言覆盖。收尾时重新打开了 v7 的 `series_a.png` 与 `series_b.png`：坐标、柱高、曲线与标签完整，锁定到 800×560 后源比例较宽的 `series_b` 上下适配带与图面同为 `#F8FAFC`，不再出现异色白边；此前素材案例中已目视确认试管、培养箱、酶标仪位于对应槽位、标题标签无遮挡、旋转槽位方向保留。JSON 模板均可解析，样式模板经实际 `StyleModel` 解析得到 7 个颜色 token、3 个语义角色和完整字号/线宽/画布。
- 公开同题作品只用于理解评测维度；没有复制其代码作为本作品实现。官方测试数据因下载需要独立 Bohr/Wenyon 登录而未取得实体，因此这里不声称跑过官方隐藏案例，也不把本机 QA 当作平台得分。

**仍会失败或有限制的实际情况。** 纯位图/损坏 SVG/不支持的可视构造无法保证保真；嵌入素材若自带位图或可见文字，当前颜色与文本 QA 会保守暴露差异；缺少字体的环境只能保证 SVG 声明的字体族，不能保证预览字形逐像素一致；复杂 `path.d` 的曲线/弧段包围盒采用采样估计，如果与视觉槽位不完全一致，需要显式 placement 并人工看渲染；非矩形或旋转槽位自动拟合只保证包围盒级别，不保证艺术构图；术语规则只做整条标签精确匹配，不做句中替换或语义推断；无全画布背景矩形时只在根元素声明背景，可能不画出实色纸面；没有完整渲染器时会明确降级为近似 PNG。这些情况不会被包装成成功：作品会保留 `partial`、警告、限制和失败原因，供执行 Agent 继续修复或向用户准确说明。
