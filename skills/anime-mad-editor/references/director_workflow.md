# 导演决策、知识库调用与审美自我审查工作流（Group G）

本文件规定完整 MAD 委托制作时的**强制工艺召回、导演方案、11 项审美自审、主动可逆二次返修与候选知识隔离沉淀**流程，配套工具为 `scripts/director_craft.py` 与结构化索引 [剪辑知识库](craft_knowledge_base.json)。

## 1. 职责分工边界（严禁假装 Python 能独立完成全部审美判断）

| 维度 | Codex / 导演（Agent）必须亲自承担 | Python 引擎（`scripts/director_craft.py` 及分析工具）承担 |
|---|---|---|
| 知识库调用 | 按[阅读范围](../SKILL.md#reading)通读核心层及四篇原访谈和分页，深度资料按问题查阅 | 校验文件与阅读声明（`check-kb`），按音乐/画面特征检索多手法组合与禁忌（`recommend`） |
| 导演方案 | 确立核心创作概念、情感叙事、信息延迟悬念、同歌该燃还是该静、主动留白理由 | 强制生成/校验 9 项标准方案结构（`plan`），自动记录授权执行模式与安全底线 |
| 初剪审片 | **静音看视线与衔接、原速听落拍与混音平衡、实看开场抓眼力/情绪曲线/结尾余韵** | 计算 11 项检查中的客观信号（切镜/接触率、连续重复转场、变速拍律、360w 可读性、眼睛/手部框碰撞、连续压低抽吸等），**严禁输出单一审美总分** |
| 二次返修 | 判断某处属于“真实瑕疵”还是“刻意艺术表达”，决定保留或微调 | 在授权范围内执行局部可逆修订（`revise`），自动跳过锁定/艺术保护镜头，输出画面/声音/时间线前后对比与无损回滚快照 |
| 持续学习 | 审核新经验是否经过独立复现与反例校验 | 按需检索历史参考精确时间码（`query-refs`），把新经验隔离写入外部候选库（`stage-lesson`），**硬阻断任何对现役 Skill 的自动覆盖** |

## 叠画与字幕的选用

涉及记忆、群像、环境或情绪排版时，按[乐句、叠画与情绪排版](emotion.md)选法。把叠画最后留下的主体、不能遮住的动作与文字的阅读任务分别写进现有的主视觉、视线衔接与创意字幕栏。按需求在 constraints 里记录 allow_overlays 为 false，或在 forbidden_techniques 中填“叠画”排除这组叠画。两种设置均只约束手法推荐，执行前仍要核对实际画面和锁定区间。单处禁止应按局部范围处理，避免禁掉全片。

## 2. 完整 MAD 制作六步闭环

1. **每次通读核心层与原访谈。** 遵循[统一阅读要求](../SKILL.md#reading)。`read_all.py --list` 给出相对路径、页数和原文链接。逐项填本次 `project_brief.json`。`read_docs` 是读完的本地文件相对路径数组，也可用 `--loaded` 逐项传入。`interview_notes` 是以 `wells_1`、`wells_2`、`tamano`、`rogers`、`murch` 为键的对象，各值写本次通读该页后的具体取舍。缺读、只读搜索摘要或只读本地提炼时不填对应键。不得由脚本自动签收。`project_needs` 仍标记要执行的工具，不缩小阅读范围。运行 `python scripts/director_craft.py check-kb --brief project_brief.json`。
   创作再写 `emotion_choice`（整数 1–5 或 `"custom"`）、`emotion_intent`（含铺垫和爆发两项意愿、落点、委托代选的依据）和 `directions`（例如 `["D","E"]`）。不要把未答当成委托。具体参见[情绪设计](arc.md)。缺答时方案保持草案。研究和诊断不需要填写创作意愿。

2. **按本片选择。** 运行 `python scripts/director_craft.py recommend --brief project_brief.json`。记录用户要求到 `request`。把实际核对的音乐段落、画面、明确禁止项分别写进 `music_profile`、`visual_profile` 和 `constraints.forbidden_techniques`。中文提示词只是补充，漏选时通读手法自行补选，不能仅用词频推断语义或权限。逐条运行 `python scripts/director_craft.py read-craft --ids 手法ID` 核对禁忌。补查[指定维度](kb_deep/README.md)时追加 `--dims 06 24 25`，分别取适用前提、反例和修法。锁定切口、禁用手法和可读性要求优先。列出支持判断的动作、备用选择和退回条件。
3. **正式剪辑前生成 9 项导演方案**：
   - 运行 `python scripts/director_craft.py plan --brief project_brief.json --out director_plan.json --out-md director_plan.md`；
   - 必含 9 项：核心创作概念、开场抓眼设计、情绪曲线与叙事结构、音乐段落与镜内重拍、主视觉与色彩语言、镜头运动与视线衔接、创意字幕与动态排版、意象回环与结尾设计、主动留白的位置及理由。
   - **当客户已授权自行判断时（`autonomous_authorized`），添加 `--authority autonomous_authorized`，并在 `draft_only=false` 时推进至约定交付阶段，不反复打断追问。**
4. **初剪后执行 11 项审美自我审查（禁用单一总分）**：
   - 运行 `python scripts/director_craft.py review --timeline timeline.json [--readability ...] [--layout ...] [--sound-audit ...] [--director-notes ...]`；
   - 逐项核查全部 11 个问题（开场吸引力、卡点准确与冲击力、动作接触帧落重音、镜头衔接自然度、速度曲线流畅度、无意义炫技/重复转场、字幕美感与阅读稳定、不遮挡眼睛表情关键动作、情绪递进与高低反差、声音过度压低/冲突/主次倒挂、结尾记忆点）；
   - 输出明确拆分为 `machine_objective_check` 与 `director_aesthetic_judgment`，`single_aesthetic_score` 永远为 `null`（`single_aesthetic_score_forbidden = true`）。
5. **授权范围内的主动二次返修（可逆 + 艺术保护）**：
   - 发现明确问题后运行 `python scripts/director_craft.py revise --timeline timeline.json --review review.json ... --out revision.json`；
   - 对比修改前后的**画面、声音与时间线**差异，完整保存 `original_version`、`revised_version`、`revision_rationale` 与 `rollback_secondary_revision()` 回滚能力；
   - 凡标记 `locked`、`artistic_expression_protected` 或 `intentional_negative_space` 的镜头/字幕/音轨事件，自动跳过机械修改，绝不为刷数值破坏原有艺术表达。
6. **精确时间码按需复查与候选知识隔离沉淀**：
   - 仅在学习参考栏按需通过 `python scripts/director_craft.py query-refs --query "..."` 检索已验证案例与精确时间码，必要且有权限时仅打开对应源时间窗，无须每次重看全部参考影片；
   - 新项目总结先通过 `python scripts/director_craft.py stage-lesson --store <project_dir>/candidate_lessons.json --lesson new_lesson.json` 写入隔离候选库（`status = candidate_unverified`），经独立验证后由 `export_verified_promotion_proposal` 导出待审提案，**严禁自动修改或覆盖现役 Skill**。

## 3. 安全底线（默认全部关闭）

- `ai_image_generation = false`（禁用 AI 生图）
- `ai_frame_interpolation = false`（禁用 AI 补帧）
- `auto_quality_enhancement = false`（禁用自动画质增强）
- `extra_atmosphere_glow = false`（禁用额外氛围光效）

## 具体执行与边界

完整制作以带 `--brief` 的检查和 `plan` 为准。不带 `--brief` 时无法核实访谈笔记。缺文档或原文阅读记录时检查失败，创作方向或情绪意愿未落实时方案也只作草案。文件指纹可校验，实际阅读仍由执行者如实申报。不得用路径清单冒充阅读。技术工具支持单独运行，不代表完成导演流程。

用户指定「根据鼓点硬切」时，在 constraints 中置 drum_hard_cut 为 true，并把听辨确认的鼓击换算成从零起算的输出帧。可逐拍连切。旋律起音、齿音或视觉峰值均不能擅自替代鼓击。用以下命令在副本绑定已有边界。

    python scripts/director_craft.py bind-drums --timeline edit.json --frames 12 24 36 --out drum-decisions.json

只有返回码为 0 时才可将结果中的 timeline 交给下一步。unaligned_frames 要先在纸剪中排好切口，protected_conflicts 留给导演。镜内运动只是补充。处理其他需求时不要把硬切变成默认方案。重复转场和长留白可以是有意表达，按需标记 artistic_expression_protected。

review 使用同一版时间线。revise 产出的是编辑决策副本，字幕重排属于候选，必须另行确定具体位置、渲染并复看。锁镜、留白、锁音、锁字不可越过。回滚时复核快照指纹。候选库使用项目独立目录、单写入者，晋升须另行人工审查。


## 逐句试剪与移动切口

处理手机复核、渲染真实候选、移动鼓击边界和撤销时，请遵循[导演试剪流程](rehearsal.md)。旧版 revise 在没有完整布局证据时只生成建议，不代替实际渲染。
