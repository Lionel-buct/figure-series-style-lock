# FigureLock · 科研系列图的素材与风格锁

FigureLock 是一个可复用的科研绘图 Skill：在不重画、不捏造科学内容的前提下，把一组已有 SVG 系列图锁到同一套配色、字体、线宽、虚线、画布与语义角色规则，并把明确提供的 SVG 素材放回对应槽位。输出不仅包含真实图稿，也包含可继续约束新增面板的 `style_config.json`、带来源哈希的 `asset_mapping.json`、逐项可核验的 `verification.json` / `changes.json` / `previews/preview_status.json` 和最终 `result.json`。

- 入口与给 AI 的操作规程：[SKILL.md](SKILL.md)
- 评审说明（好任务 / 好作品 / 好效果）：[SUBMISSION.md](SUBMISSION.md)
- 输入格式：[docs/input-formats.md](docs/input-formats.md)
- 边界、失败恢复与核验清单：[docs/limits-and-recovery.md](docs/limits-and-recovery.md)
- 可直接改用的人工覆盖模板：[templates/](templates/)

## 快速运行

```bash
python3 -B /skills/weekly-skill/scripts/figurelock.py run \
  --input /input --out /app/output --work /app/work
python3 -B /skills/weekly-skill/scripts/figurelock.py check \
  --output /app/output --json
```

后续新增或替换一张图时，把已经确认的规范配置传回去：

```bash
python3 -B /skills/weekly-skill/scripts/figurelock.py run \
  --input /new-case/input --out /new-case/output --work /new-case/work \
  --style-config /confirmed/style_config.json
```

核心脚本只依赖 Python 标准库；PNG 预览优先调用 CairoSVG、`svglib + reportlab` 或无头 Chrome/Edge，也可使用 Firefox、wkhtmltoimage、rsvg-convert、Inkscape、resvg 或 ImageMagick。每个 PNG 都会逐块核对 `IHDR/IDAT/IEND` 与 CRC32；全部渲染器不可用时才使用明确标记为 `approximate: true` 的标准库降级预览。锁定画布时保留源 `viewBox` 并用 `preserveAspectRatio="xMidYMid meet"` 等比适配目标页面，降级光栅器也遵守目标页尺寸、背景色与等比居中。

## 本地验证

```bash
python3 -B scripts/selftest.py --root /tmp/figurelock-selftest --clean
python3 -B scripts/selftest_boundaries.py \
  --root /tmp/figurelock-boundaries \
  --style-config /tmp/figurelock-selftest/case-0101/output/style_config.json
```

第一组是八个明确标注 `LOCAL SYNTHETIC` 的端到端案例，60/60 条断言通过，覆盖样式闭包、素材复用、整条标签术语匹配、JSON Schema 合同与对象型证据、放置模式、内联素材/术语表、`path` 槽位，以及嵌套色板、角色字重、字符串画布、显式 `rules`、camelCase 语义属性、行式素材表、外部合同与 PNG CRC 完整性。第二组验证缺素材、无样式、复用配置、未知合同字段与真实证据绑定，5/5 通过。`scripts/selftest_compat.py --render` 另提供 6/6 兼容性断言（4 个端到端流程加直接 PNG 完整性检查），`scripts/selftest_extended.py` 提供 3/3 扩展回归：下划线色名与语义别名、位置色板与顶层字号/字重表、保留源 `viewBox` 的画布锁定及降级光栅器的页面尺寸、背景与留白像素。它们是本地合成回归，不是官方隐藏案例，也不产生平台分数。

## 原则

**科学内容冻结，表示层统一；明确规则才改结构或措辞；未知保持原样，缺失如实标为未完成。**
