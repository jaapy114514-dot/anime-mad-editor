# Anime MAD Editor 1.8.5 · 深度知识库

本目录 22 份资料按问题查阅。每次启用的核心通读、访谈和缺页处理以[统一阅读要求](../../SKILL.md#reading)为准。脚本均从 Skill 根目录运行。没有 Python 时可直接打开下面的分册，按英文手法 ID 查找。

## 根据问题选择入口

| 现在要解决什么 | 先看哪里 | 需要继续核对时 |
|---|---|---|
| 高点无力、叙事不清，或方向没定 | [导演决策树](director_decision_tree.md) | [核心 45 项](../craft_knowledge_base.json)提供适用条件、反例和禁忌 |
| 按观众反馈做局部返修 | [十类问题与试剪方法](motion_prompt.md) | [离线动效索引](motion_prompt.json)含 264 个示范的名称与出处，其中 30 项附本包的 MAD 建议 |
| 多项手法能否一起用 | [组合、替代和冲突](technique_relations_matrix.md) | [关系数据](technique_relations.json)由 `from` 指向 `to`，同时看说明，避免把提醒当禁令 |
| 切口出现发灰、双脸或定格 | [转场硬规则](../editing.md#dissolve-gates)和[四类叠化](technical_implementation.md#dissolve) | [教学片与技术依据](research_sources_and_evidence.md#dissolve-evidence) |
| 追查镜头证据及范围 | [案例与时间码](cases_and_timecodes_index.md) | [扩展记录](cases_extended.json)、[原有案例索引](../learning/cases.json)与[记忆快切研究](../learning/rapid_memory.md) |
| 已选好手法，需要落实到工程 | [跨软件实操手册](technical_implementation.md) | 查[30 维主库](techniques_30d.json)的步骤、排错和验收，参数只作试剪起点 |
| 需要区分观察、推断和建议 | [研究来源](research_sources_and_evidence.md)与[尚未验证的内容](limitations_and_uncertainties.md) | [动效出处与改写范围](research_sources_and_evidence.md#motion-evidence)。历史观察不能充当本次看片记录 |
| 维护知识库 | [历史修订对照](changelog_45_techniques.md)与[候选说明](new_technique_candidates.md) | [候选数据](new_technique_candidates.json)只读，项目新增经验写到包外，不能直接当作正式手法 |

## 七册手法

每项先看条件、反例和退路。已有英文 ID 可用下节命令取出所需维度，避免全文展开大型 JSON。

| 分册 | 适合回答的问题 | 项数 |
|---|---|---:|
| [01 节奏与动作](guides/01_pacing_and_action.md) | 重拍是否到位，哪里需要起势、反应或呼吸 | 10 |
| [02 叙事与结构](guides/02_narrative_and_structure.md) | 先让观众知道什么，重复意象改变了什么 | 8 |
| [03 镜头与转场](guides/03_camera_staging_and_transitions.md) | 切口前后眼睛看向哪，接景有何作用 | 5 |
| [04 合成与叠画](guides/04_compositing_and_overlays.md) | 谁是主景，哪里允许第二层出现 | 6 |
| [05 字幕与排版](guides/05_subtitles_and_typography.md) | 哪个词要强调，手机上能否读全 | 9 |
| [06 声音与音画](guides/06_sound_and_audio_visual.md) | 可用声源如何引入下一场或承接反应 | 3 |
| [07 策划与审片](guides/07_director_planning_and_review.md) | 方案如何比较，何时该退回原剪 | 4 |

## 编号与查询

- 原库用英文 ID 定位。先用 `read-craft --index` 查本库的序号、名称和分册位置，再把英文 ID 传给 `--ids`。例如本库第 37 项对应 `transition_verb`。核心索引的 `guide_ref` 链接到分册锚点，`extended_kb_ref` 中井号后面是 JSON 条目的 ID。
- Motion Prompt 的全局号写成 `MP-042`，旧镜头表的组内编号写成 `camera:18`。这两者都是匹配剪辑。该查询器里的 `018` 指图形转场。交接时写明来源和名称。
- 作品 ID 用于查影片证据，例如 `BV1CRgP67Eq1`。动效示范不替代实片时间码。

```text
python scripts/director_craft.py read-craft --index
python scripts/director_craft.py read-craft --ids transition_verb
python scripts/director_craft.py read-craft --ids transition_verb --dims 07 15 25
python scripts/motion_prompt.py --problem "回忆叠得脏"
python scripts/motion_prompt.py MP-042
python scripts/motion_prompt.py --craft transition_verb --full
python scripts/director_craft.py query-refs --work-id BV1CRgP67Eq1
```

`--dims` 只返回指定条目和维度。若只想看前一镜、当前镜和后一镜，选 `09 10 11`。要判断该不该加效果，选 `06 24 25` 看条件、反例和修法。查整份文档时使用 `python scripts/read_all.py --deep-only --list`。

| 维度 | 内容 |
|---|---|
| 01–06 | 定义、目标、视觉机制、风格、情绪、适用前提 |
| 07–08 | 音乐信号与选材 |
| 09–14 | 前中后三镜、构图、动作相位、时值与对比 |
| 15–19 | 转场、叠画、光色、字幕、声音。遇到不适用字段时看原因，不补造参数 |
| 20–22 | 实施步骤、跨软件做法、组合关系 |
| 23–25 | 案例、反例与故障排查 |
| 26–30 | 审美取舍、执行前问题、验收、自动化边界、来源与置信度 |

## 判断与验收

1. 高点来自前后落差。剧情看选择与代价，意识流看意象和环境，技术或氛围向看设计变化与持续沉浸。允许宣泄、骤静或顿悟。先找具体差异，再决定切快还是留长。
2. 副歌前可以继续讲事。分清节奏细分和曲速变化，镜内动作也能接拍。回忆可借物件或光线直切，悲伤也能用明亮暖色。大字先保证可读。禁用项和锁镜优先。
3. 对照时先固定同段音轨和相同出入点，原速看情绪、静音查视线、逐帧核动作，再缩到手机尺寸读字。闪叠、打击和双脸依照[硬规则](../editing.md#dissolve-gates)。获得授权前保持生图、补帧、自动增强和附加氛围光关闭。
4. **案例实证**要注明版本与观察范围。**专业资料**给可查来源。**技术推断**写明依据和不确定性。**拓展建议**写适用条件、反例与试验办法。不能从成片倒推出作者一定用了什么参数。

## 包维护

用 `python scripts/read_all.py --check-structure` 离线检查清单、引用、分册、手法和动效编号。这里不会写阅读记录。项目的实际通读声明另用 `check-kb` 检查。
