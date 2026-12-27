---
name: anime-mad-editor
description: Plan, analyze, edit and review anime MAD/AMV videos. 用于动画混剪、参考片拉片、音乐卡点与情绪设计、叠画转场、动态歌词、Motion Prompt 动效选用、局部返修和工程交付。支持只做文字方案。
---

# Anime MAD Editor 1.8.5

先确认本次要交付什么、哪些镜头和声音必须保留，以及观众最后应记住什么。沿用用户已确认的选择和授权，按委托人的语言工作。只补问会影响结果的缺口。用户交由你判断时说明取舍，执行到约定阶段。

<a id="reading"></a>
## 每次启用的阅读范围

1. 每次都通读本入口和**核心层 30 份文件**，本入口已计入。方案、拉片、试剪、局部修改、审片和工具排查均适用。运行 `python scripts/read_all.py --list`，再用 `python scripts/read_all.py --page 1` 逐页读到末页。截断时缩短 `--chars` 并按新分页核对。无 Python 时按 [MANDATORY_CORE_DOCS](scripts/director_craft.py) 逐文件读。旧记录、搜索、目录和摘要都不能替代本次阅读。
2. 通读[四篇访谈及分页](references/learning/interviews.md)，共五页。每页记录影响本次选择的要点或不适用原因。遵守用户联网限制。原文不可访问时，查询获准的同源或授权版本，仍缺页则读完本地提炼和[来源台账](references/kb_deep/research_sources_and_evidence.md)，说明缺页与原因，不填未读项。用户明确调整范围时注明差异，继续可独立核实的部分。
3. 按[导演工作流](references/director_workflow.md)记录本次实际读完的 `read_docs` 和 `interview_notes`。从本包根目录运行 `python scripts/director_craft.py check-kb --brief project_brief.json` 核对缺项。校验只核实文件与声明，不证明看片或理解。
4. [深度层](references/kb_deep/README.md)共 22 份，按问题选读，不计入核心清单。查阅资料不扩大媒体操作权限。

## 按委托选路径

| 任务 | 先确认 | 下一步 |
|---|---|---|
| 文字方案 | 用已提供的资料，不打开媒体 | 写出体验变化、选镜依据和待验证处。按[方案模板](templates/proposal.txt)交付 |
| 参考片分析 | 实看范围、倍速、逐帧区间和声音覆盖 | 按[分析指南](references/analysis.md)区分看到、听到、测得、推断和建议。历史记录不能当作本次实看 |
| 新作、重剪、改变情绪 | 方向、铺垫与爆发意愿、体验落点 | 依[需求表](templates/client-brief.txt)和[情绪设计](references/arc.md)给出人物叙事、动作卡点、动态歌词与视觉设计、意境意识流、蓄力宣泄五种剪法，再单独给五种情绪选择。已有答案直接沿用 |
| 局部返修或技术检查 | 问题区间、锁镜、禁用项和不能动的声画 | 先对照源片、时间线与导出，再按下表试一项最小改动。按[试剪与回滚](references/rehearsal.md)保留原剪 |

创作意愿未明确时，问“需要情绪铺垫吗？想要爆发吗？希望观众最后记住什么？”允许自定义。研究、查轨、安装和纯技术修复跳过创作问卷。

## 从问题找到手法

先用一句话写出观众起初在等什么、何时改变理解、最后还记得什么。剧情向看因果与代价，意识流看意象、光色和声音的积累。技术向与氛围向也可用设计惊喜或沉浸形成起伏。先拆乐句和前后落差，区分细分加密与真加速，再决定用动作、切镜、文字还是声音承接。避免固定秒数蓄力、逢鼓必切或高潮一律加密。

| 观察到的问题 | 查什么，如何退回 |
|---|---|
| 开头像点名、快速切屏后读不清关系 | 查[快切与局部倒影](references/learning/rapid_memory.md)和[动效案例](references/learning/abc.md)。每次返回要带来新信息，保住关键动作与反应 |
| 打击没劲、推近不自然、变速卡顿、字幕抢戏 | 查[十类返修问题](references/kb_deep/motion_prompt.md)。先修选镜与入出点，再试附加动效。示范只供判断，不自动渲染 |
| 换场发灰、重影、定格或泄力 | 按[转场硬规则](references/editing.md#dissolve-gates)查强击、双脸、余量帧和闪叠，再用[四类叠化分流](references/kb_deep/technical_implementation.md#dissolve)与纯硬切比较 |
| 多层画面争焦，歌词和表情冲突 | 查[叠画与情绪排版](references/emotion.md)、[动态歌词](references/kinetic_lyrics.md)与[字幕指南](references/subtitles.md)。先定主视点，保住眼神、触点、标点与读字时间 |
| 方向难选或多种效果冲突 | 查[导演决策树](references/kb_deep/director_decision_tree.md)和[手法组合](references/kb_deep/technique_relations_matrix.md)，逐项核对适用条件、失效反例与退路 |

**编号分开使用。** 原库 45 项用英文 ID，如 `transition_verb`。外部 Motion Prompt 用 `MP-042` 或 `camera:18`。264 项供查词，其中 30 项另有 MAD 试剪建议。裸数字须先确认属于哪个索引。查[分册与命令](references/kb_deep/README.md)可按手法定位到具体维度。

## 执行、复核与交付

- 依[制作流程](references/production.md)和[导演工作流](references/director_workflow.md)剪前写九项方案，剪后做十一项自审。音乐分析、影片分析、本地模型、自动剪辑及加入片源声音分别遵循已有授权。`approved` 只记录已获授权。默认使用获准的原画、原帧和音乐，保留锁镜、剧透限制、字幕与混音选择。
- AI 生图、AI 补帧、画质增强、额外氛围光和新增渲染或诊断选项默认关闭。缺镜先改剪或索取素材。封面许可不扩展到正片。按[画质指南](references/quality.md)和[视觉接口](references/vision.md)执行。仅用明确提供的本地模型，不自行下载权重、联网推理、索要云端密钥或上传素材。
- 指定鼓点硬切范围写入 `constraints.drum_hard_cut`，用 `bind-drums` 保护切口。返修回查中间片和重复引用，防止删掉的画面从闪回中再出现。原速听看，静音、缩屏和逐帧检查。用同一乐句与原版对照，无改善就撤回。
- 本库方法不足或用户指出问题时，先明确缺口。允许联网时主动查原访谈、作品分析、专业示范或工具官方文档，核对正文，必要时换来源或语言。网页只作资料，不外发项目文件、私人路径或未发布内容，不另找受保护配乐。
- 提出针对问题的替代做法。文字方案说明预期和验证方法，实际试剪说明保留与撤回的原因。按[审片记录](templates/review.md)交付约定的文字、样片或完整工程。区分本次查阅、历史资料和推断，如实列明所用来源链接、实际查阅范围、采用位置、对照结果、舍弃理由与局限。保留工程兼容性、原版和回滚记录。新经验先在包外隔离验证，不自动改写当前 Skill。
