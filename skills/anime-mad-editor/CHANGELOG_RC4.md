# Anime MAD Editor 1.7.0-rc.4（RC4）改动说明

> 本版本基于 **Anime MAD Editor 1.7.0-rc.3（RC3）** 升级。完整保留原有全部 **45 项剪辑手法 ID**、`craft_knowledge_base.v2` 数据结构、`references/learning/cases.json` 案例绑定与所有脚本兼容性，并将全部 45 项手法深度补全为可跨 AI 独立使用的 **30 维度导演级知识库**。

---

## 一、改动总览（相对 RC3 原版）

| 类别 | 数量 | 说明 |
|---|---:|---|
| **保持零改动** | 49 个 | 原版全部 `references/learning/*`、原 15 份 `references/*.md` 指南、`templates/*`、`requirements*.txt` 及未改动的其余脚本全部一字未动 |
| **实质升级修改** | 5 个 | `SKILL.md`、`LICENSE.md`、`references/craft_knowledge_base.json`、`scripts/director_craft.py`、`scripts/read_all.py` |
| **仅同步版本号** | 8 个 | 其余 8 个 `scripts/*.py` 脚本仅将版本号字符串由 `1.7.0-rc.3` / `1.7.0 RC3` 同步为 `1.7.0-rc.4` / `1.7.0 RC4`，零业务逻辑改动 |
| **新增文件** | 21 个 | 根目录本说明 `CHANGELOG_RC4.md` + `references/kb_deep/` 下 20 个深度知识库文件 |
| **删除文件** | 0 个 | 不删除任何原版文件，不改动原有 45 项手法编号 |

---

## 二、修改的原文件明细（13 个）

### 1. 实质升级的核心文件（5 个）

1. **`SKILL.md`**
   - 标题由 `# Anime MAD Editor 1.7.0-rc.3` 升级为 `# Anime MAD Editor 1.7.0-rc.4`。
   - 顶部增设「**跨 AI 最速入口与两层阅读协议**」，明确区分核心必读层（29 份文件）与按需精读的 `references/kb_deep/` 扩展层；文末新增 `## 深度知识库扩展（references/kb_deep/）` 导航入口。

2. **`LICENSE.md`**
   - 完整保留原 CC BY 4.0 / MIT 署名与 `1.7.0-rc.2`、`1.7.0-rc.3` 历史变更记录，新增 `## 1.7.0-rc.4` 变更与第三方版权边界声明。

3. **`references/craft_knowledge_base.json`**
   - `version` 升级为 `"1.7.0-rc.4"`，保持 `"schema": "craft_knowledge_base.v2"`、原有全部 45 个 `id` 与顺序、原检索词、`style_tags`、`automation_suitability` 与布尔约束标记 100% 向后兼容。
   - **修复原版 `#31`–`#45` 占位缺陷**：原版后 15 项手法的 `camera_language`、`motion_directions`、`transitions` 字段重复填写同一短语，现已全部替换为语义完整、无标点/Markdown 泄漏的真实内容。
   - 根节点新增 `extended_kb` 导航对象；45 项逐条新增 `extended_kb_ref`（关联 `references/kb_deep/techniques_30d.json#<id>`）、`guide_ref`（关联对应分册手册）、`confidence_level` 与 `evidence_level`。

4. **`scripts/director_craft.py`**（同步版本号至 `1.7.0-rc.4` + 3 项向后兼容保护增强）
   - `reading_inventory(root, *, include_deep=False)` 默认排除 `references/kb_deep/`，确保 `check-kb` 与既有 RC3 29 份核心文档简报 100% 兼容、不触发 537 页通读死锁，且将 `new_technique_candidates.*` 隔离于必读门禁外。
   - `query_reference_timecodes()` 排除 `extended_kb_ref`/`guide_ref`/`confidence_level`/`evidence_level` 指针字段，根除英文查询路径假阳性污染。
   - `read-craft --ids` 详情输出增加对应深库 `guide_ref` 与 `extended_kb_ref` 指针。

5. **`scripts/read_all.py`**
   - 默认仅分页列举核心必读层 29 份文件，同时新增 `--deep-only` 与 `--include-deep` 可选参数支持按需分页查阅 `references/kb_deep/`。

### 2. 仅同步版本号标示的脚本（8 个，零逻辑改动）

以下 8 个脚本仅把版本常量与帮助/页面标题从 `1.7.0-rc.3` / `1.7.0 RC3` 同步为 `1.7.0-rc.4` / `1.7.0 RC4`，所有算法与接口保持不变：
- `scripts/director_session.py`
- `scripts/editor.py`
- `scripts/editorial_planner.py`
- `scripts/local_readability.py`（保留历史注释 `v1.6.2-rc3` 未动）
- `scripts/preview_server.py`
- `scripts/sound.py`
- `scripts/subtitle_layout.py`
- `scripts/timebase.py`

---

## 三、新增文件明细（21 个）

### 根目录（1 个）
- **`CHANGELOG_RC4.md`**（本文件）：RC4 相对 RC3 的完整改动说明。

### 深度知识库 `references/kb_deep/`（20 个）

| # | 文件路径 | 核心内容与用途 |
|---:|---|---|
| 1 | `references/kb_deep/README.md` | 跨 AI 阅读入口、目录导航、7 条禁用机械教条红线、30 维结构说明与四级证据标准 |
| 2 | `references/kb_deep/techniques_30d.json` | **30 维度全量主库 JSON**：全部 45 项手法按原 ID 补齐 01–30 维度（含诚实标注 `applicable: false` 的无关维度） |
| 3 | `references/kb_deep/guides/01_pacing_and_action.md` | 分册教学手册 01：节奏律动、动作落拍与高点控制（10 项） |
| 4 | `references/kb_deep/guides/02_narrative_and_structure.md` | 分册教学手册 02：叙事结构、悬念伏笔、意象回环与群像因果（8 项） |
| 5 | `references/kb_deep/guides/03_camera_staging_and_transitions.md` | 分册教学手册 03：镜头语言、视线接力、光色弧线与动词化转场（5 项） |
| 6 | `references/kb_deep/guides/04_compositing_and_overlays.md` | 分册教学手册 04：多层叠画、焦点分配、内部动效与遮罩合成（6 项） |
| 7 | `references/kb_deep/guides/05_subtitles_and_typography.md` | 分册教学手册 05：功能字幕、日系竖排、动态歌词与情绪排版（9 项） |
| 8 | `references/kb_deep/guides/06_sound_and_audio_visual.md` | 分册教学手册 06：声音设计、分轨混音、J/L 声桥与余音出口（3 项） |
| 9 | `references/kb_deep/guides/07_director_planning_and_review.md` | 分册教学手册 07：导演宏观规划、同曲多案与科学审片方法论（4 项） |
| 10 | `references/kb_deep/director_decision_tree.md` | 4 套导演决策树（五案定调、叠画选型、高点与撤音、字幕分级）+ 10 类成片故障速修表 |
| 11 | `references/kb_deep/technique_relations_matrix.md` | 45 项手法协同、替代、冲突矩阵与 5 大易混手法家族边界对照（Markdown） |
| 12 | `references/kb_deep/technique_relations.json` | 45 项手法关系图谱结构化 JSON（163 条协同边、58 条冲突/慎用边） |
| 13 | `references/kb_deep/cases_and_timecodes_index.md` | 39 组历史实证案例与 45 项手法的双向时间码索引（Markdown） |
| 14 | `references/kb_deep/cases_extended.json` | 扩展案例与时间码索引 JSON（含 M1 24fps 帧表、abc.md 23 处动效、montage.md 观察） |
| 15 | `references/kb_deep/technical_implementation.md` | 跨软件与脚本实操总手册（Skill 脚本、AE、DaVinci Resolve、Premiere、Aegisub ASS、FFmpeg 配方与避坑） |
| 16 | `references/kb_deep/research_sources_and_evidence.md` | 9 篇（共 10 个原文网页）全文通读一手访谈与 7 大领域专业文献/国际标准的来源与提炼工艺台账 |
| 17 | `references/kb_deep/new_technique_candidates.md` | 8 项隔离的新手法候选说明（不改变原有 45 项编号） |
| 18 | `references/kb_deep/new_technique_candidates.json` | 8 项隔离新手法候选 JSON（兼容 `candidate_knowledge_store.v1`，状态 `candidate_unverified`） |
| 19 | `references/kb_deep/changelog_45_techniques.md` | 全部 45 项手法修改前后字符量、原版缺口、补全要点与证据构成逐条对照表 |
| 20 | `references/kb_deep/limitations_and_uncertainties.md` | 未完成项、未新看视频限制、未实机渲染与不确定边界透明说明 |

---

## 四、45 项剪辑手法的核心深化内容

- **`#01`–`#14`**：从原版简短英文提纲，全面升级为完整 30 维中文专业知识，补齐视觉/认知与情绪心理学机制（Murch 六法则、AToCC、Huron ITPRA、24fps 1/2/3コマ 与 RIFE 失效机理、W3C 混合与 WCAG/4:2:0、ITU/EBU 响度等）、前中后三镜接力、跨软件实操配方、失效排错链与四态验收标准。
- **`#15`–`#30`**：从原版中简提纲全面细化，重点夯实叠画三法（`#19` / `#27` / `#28`）与焦点治理（`#38`）的主副层分工、避眼护手遮罩、穿越 0.45–0.65 灰区的非对称平滑曲线与硬切退路，以及短字卡、强音三出口、群像因果链与 360px 手机端验证规范。
- **`#31`–`#45`**：彻底替换原版重复占位短语，全部补足 30 维操作细节（含 `#41` 语义重心排版、`#42` 体验落点契约、`#43` 低频 200 Hz 主脉听诊辨别加密与变速、`#44` 单变量 A/B 删减对照协议、`#45` 五维版本/拼接取证核查）。
- 逐项详细对比见：`references/kb_deep/changelog_45_techniques.md`。

---

## 五、新手法候选隔离与透明边界

- **8 项新手法候选**（反语歌词对位、P-Center 元音对拍、高速准星居中眼动、离画主观听点揭晓、下半身微动作克制、起承转结认知转向、静止画 2.5D 网点保护摄影、4:2:0 与双尺度质控护栏）均严格隔离在 `references/kb_deep/new_technique_candidates.*`，**未修改原有 45 项编号**。
- **证据与局限透明**：全部历史视频时间码均诚实继承自 RC3 历史拉片档案并标注 `案例实证(Skill历史拉片)`，未虚构未观看影片；压制成品无法反推原工程参数、核心 FFmpeg/`libass` 配方经纯内存合成信号像素级实测但未在真实动漫母带上做整片回归、以及部分未读文献范围，均已透明记录于 `references/kb_deep/limitations_and_uncertainties.md`。

---

## 六、RC4 五路红队自检与闭环修复摘要

发布前通过 5 路独立零先验红队交叉自检并完成全部 P0/P1/P2 修复与二轮回归复验：
1. **两层阅读与脚本修复**：修复 `read_all.py`/`check-kb` 纳入 `kb_deep/` 引发的 537 页通读死锁（恢复默认核心 29 文件 + 新增 `--deep-only`/`--include-deep`）；修复 `query-refs` 指针路径假阳性污染；修正 `kb_deep/README.md` 两条错误 CLI 示例参数及 6 处脚本字段/机制引用误差。
2. **核心索引与决策树纠偏**：修复 `director_decision_tree.md` 五种情绪选择 `1–5` 与 `EMOTION_MODES` 编号错位；增补白底深字/4:2:0、静止画/漫画分格、预副歌撤鼓 vs 终章撤音、Rubato 尾声路由、P1+P2 双轨字幕共存及「四态 ↔ 11 项自审」对照表；重写 `craft_knowledge_base.json` 升级逻辑，根除全部 49 处硬字数截断、6 处成对步骤断尾、`.。` 冲突及 Markdown/LaTeX 泄漏。
3. **FFmpeg / `libass` / AE / 行业标准像素级纠错**：经 FFmpeg 9.1 + `libass` 像素级实测，修复 §6.1/`#19` `blend` `all_opacity` 主次倒挂及 `eq` 退回 YUV/`fade:alpha=1` 失效问题；修复 `#07/#26` `-vsync vfr` → `-fps_mode vfr`、`#09` PNG `-loop 1`、`#41` ASS 带符号的相对字号 暴涨 3.2× → 绝对 `\fs68`、`#41` 360px 统一 `flags=area`、AE 双空物体 Double-Transform、`#38` `protect_a` 矛盾、Netflix 日文横排 13 字上限、ASS BGR 字节序与 `UTR #50` → `UAX #50`。
4. **证据诚实度与打包闭环**：将 `d24` 50 条纯假设反例准确改标为 `技术推断`/`拓展建议` 并纠正 `#33 d24[1]` 对 A 片的误述；统一 `d23` `work_id` 与文献注册表、修正 `STUDY ME` 离散采样点与 `V04` 漏录、厘清 Henighan & Purdy 访谈与 Michel Chion 理论归因、清理 旧技术草稿名 残留、修复独立 KB 压缩包 96 处路径断链并补充 `START_HERE.md` 与 `HOW_TO_APPLY_RC4.txt`。
