---
name: anime-mad-editor
description: Plan, edit and review offline anime MAD or AMV projects. Use for 音乐卡点、鼓点硬切、分镜选镜、镜头语言、意识流、含蓄告别、动作混剪、创意排版、动态歌词、审片返修和工程交换, or アニメMAD・歌詞演出. Support text-only planning without opening media.
---

# Anime MAD Editor 1.7.0-rc.1

先确认本次委托范围。文字方案只用已提供信息，不打开媒体。保留用户明确指定的鼓点硬切、剧透边界、锁镜、声音与字幕选择。原工程格式保持兼容，新增渲染与诊断选项默认关闭。

用委托人的语言工作。先读现有要求和已确认的选择，只补问会影响本次交付的缺口。客户要文字就交文字，不擅自打开文件或试剪。**用户已授权自行判断时直接执行至约定阶段，不反复打断追问。** 记录每一步的版本、禁用项和待改项，参考 [需求表](templates/client-brief.txt) 与 [审片记录](templates/review.md)。

- 默认使用获准的原画、原帧和音乐。**默认关闭 AI 生图、AI 补帧、画质增强与额外氛围光效**。缺镜先改剪或索取素材。画质处理、光效和加入片源声音各自按明确选择执行。只授权封面不延伸到正片。见 [画质指南](references/quality.md)。
- 音乐分析、影片分析、可选本地模型、自动剪辑按已有授权分别执行。脚本的 approved 参数用于记录已获得的授权。不得自行下载权重、联网推理、索要云端密钥或上传素材。模型只用用户明确提供的本地文件，见 [视觉接口](references/vision.md)。

## 每次创作先读手法

1. 制作、策划、审片或局部返修时，从本 Skill 根目录运行 `python scripts/director_craft.py read-craft`，逐条看完所有手法的做法、适用条件和失效情形。若输出截断或没有 Python，分段读完[手法库](references/craft_knowledge_base.json)。本次委托已读且内容未变可复用，单纯安装、查轨、转码或设备排查只读相关操作。
2. 按当前乐句、表情、动作相位、运动方向、文字用途与声音权限选候选。用 `read-craft --ids 手法ID …` 展开有关条目的字幕、声音和禁忌。命中为空也要从完整手法中人工选择。没有合适方法时保留原剪。只做候选对照，不擅自加入对白、黑帧或效果。
3. 在方案里写清要改变哪段、支持判断的可见或可听细节、备用剪法和撤回条件。先看实际素材，避免把标签命中当成素材事实。只登记已经阅读的文件。

**明确剪法优先。** 用户指定根据鼓点硬切时，在需求中记录 constraints.drum_hard_cut，按指定范围选鼓击与切口并用 bind-drums 保护。按 [导演工作流](references/director_workflow.md) 操作。未获自主执行授权时只给方案。知识库加载声明必须与实际阅读相符。

## 按任务阅读

先按委托范围查[制作流程与交付检查](references/production.md)。局部任务只读对应小节和下列相关指南。完整 MAD 或完整方案须通读制作流程、[导演工作流](references/director_workflow.md)、上方手法库与表中五份核心文档及下方学习参考目录。运行 `check-kb --brief` 核对实读清单，缺项只出草案。剪前完成九项方案，剪后逐项做十一项自审。授权范围内局部返修，保留原版、对比依据和回滚快照。

| 任务 | 核心文档 | 按需补读 |
|---|---|---|
| 选镜、节奏、动作与混音 | [剪辑与混音](references/editing.md)、[强拍与声音](references/impact_editing.md) | [基础分析](references/analysis.md)、[视觉接口](references/vision.md) |
| 动态排版、字幕与手机检查 | [乐句与画面](references/phrase_design.md)、[动态歌词](references/kinetic_lyrics.md) | [原片字幕](references/subtitles.md)、[试剪与返修](references/rehearsal.md) |
| 分段剪辑、渲染与工程交换 | [引擎用法](references/editing_engine.md) | [试剪与返修](references/rehearsal.md)、[画质指南](references/quality.md) |

## 学习参考

[学习参考目录](references/sources.md)将作品、作者、链接、时码与观察单独归档。按题材或用户点名的风格读相关笔记，需核实时用 `query-refs` 查证。只把可迁移的动作、构图、光色和声音关系用于本片。片名、作者和原时间码仅写在学习参考栏。历史观察不能算作本次看片。
