# 实证案例、精确时间码与文献双向总索引（Cases & Timecodes Index）

<a id="dissolve-cases"></a>
**1.8.2 补录 · 转场型叠化**　[八支教学片与官方资料](research_sources_and_evidence.md#dissolve-evidence)按原视频 ID 和本地时码登记。进入 `transition_verb`（#37），不新增手法编号。可用 `python scripts/director_craft.py query-refs --work-id oWXJXXrOxD4` 取海边同素材的对照区间。机器索引含 48 项作品和 25 项资料。以下旧表保留原有版本的取样范围。

1.8.0 新增 [BV1CRgP67Eq1 记忆快切研究](../learning/rapid_memory.md)，原有 45 项编号保留。按作品查询可运行 `python scripts/director_craft.py query-refs --work-id BV1CRgP67Eq1`。核心层已收录十五个判断，下方主体保留 RC5 的历史案例记录。

> **配套机器可读数据**：[`cases_extended.json`](cases_extended.json)（Schema: `cases_extended.v1`）  
> **证据标签体系**：本索引严格区分 **`案例实证(Skill历史拉片)`**（全部时间戳与帧号直接溯源至 Skill 既有档案 `learning/cases.json`、`abc.md`、`narrative.md`、`montage.md`）与 **`专业资料(公开文献/访谈)`**（已核验的公开出版书籍、国际标准与创作者原访谈）。  
> **核心方法论免责声明**：
> 1. **禁止从成片反推工程参数**：仅凭已压缩的参考成品视频，只能客观描述可见先后秩序与构图现象，**绝不能断言原作者原工程实际使用的软件、插件、图层轨道数、精确混合模式、个位数透明度或混音数值**。
> 2. **历史档案不等同于当前重看**：本表收录的全部时间码均忠实汇总自 Skill 历史拉片档案，零虚构时间码；用于新项目参考时，必须按新片源与当前音乐重新定帧，严禁把参考镜长/闪帧数照搬为模板。
> 3. **研究去重说明（sources.md P3-3）**：`E02` 与 `E03` 同源预告段合并计权；`M1` 与 `M3` 归入同构组管理不重复叠加权重（`M3` 独立叙事段落可单作对照）。

## 目录

1. [双向索引 A：按作品编号查阅时间码与关联手法（Works → Techniques）](#works-to-techniques)
2. [双向索引 B：按 45 条手法查阅全部验证案例（Techniques #01–#45 → Cases）](#techniques-to-cases)
3. [核心基准作品 M1（24fps · 6769 帧）逐段结构解剖表](#m1-24fps-table)
4. [三片深研（study_A / B / C）23 处逐帧动效与转场索引](#abc-23-breakdowns)
5. [MV 与蒙太奇研究目录（montage.md 第一批 15 支 / 第二批 32 支复核与统计边界）](#montage-study-catalog)
6. [专业资料与核心原访谈注册表（Published Literature & Interviews）](#published-literature-and-interviews)

---

<a id="works-to-techniques"></a>
## 1. 双向索引 A：按作品编号查阅时间码与关联手法（Works → Techniques）

*证据类型：全部标为 `案例实证(Skill历史拉片)`*

### A 组：字幕、排版与光色基准样本（A01–A06）

| 作品编号 | 作品名称（含来源链接） | 关联手法 ID | 关键时间码与实证要点 |
| :--- | :--- | :--- | :--- |
| **`A01`** | RADWIMPS - Suzume · *RADWIMPS* | `stable_side_rail_tategaki_with_bright_guard` | **时间码**：02:22.0 (clean over darker wall)；00:49.0 (stroke-thinning risk over sunlit stone)<br>**要点**：暗墙干净竖排与阳光石墙 360w 细衬线缩屏坍缩风险对照。 |
| **`A02`** | Sodagreen - Applause Falling (Official Lyric MV) · *Sodagreen* | `section_polarity_and_letterbox_isolation` | **时间码**：00:42.0 (40/60 dark right lyric rail)；01:36.2 (layout crossfade in progress)<br>**要点**：40/60 右侧深色专用歌词栏与乐段交叉版面过渡。 |
| **`A03`** | Early Typography Review Sample A03 (montage.md) | `no_box_crisp_outline_functional_subtitles` | **时间码**：01:03.8；03:11.3<br>**要点**：早期复核笔记记录：01:03.8 与 03:11.3 奶油色边缘、黄白花朵和浅色字的局部对比检查。 |
| **`A04`** | Ado - Fleeting Lullaby (4K 30fps Official MV) · *Ado* | `artistic_foreground_text_occlusion` | **时间码**：00:24.1 (bold display text behind walking legs)；01:44.5 (behind silhouette)；02:16.7 (circular wrap kinetic title)<br>**要点**：装饰性大字前景遮挡与环形字效（仅作装饰艺术参考，不代表真实图层结构，非功能字幕）。 |
| **`A05`** | Blender Open Movie - Spring (incl. Shot 06_030_A Breakdown) · *Blender Studio* | `in_shot_action_contact_sync`, `color_temperature_lighting_arc` | **时间码**：B08 00:11.67-00:14.26 (Blocking anticipation)；B08 00:19.45-00:24.63 (paw/hand contact & weight recoil)；A05 04:26.708-04:31.958 (verified sample span vs B08 25.5-30.75, crop title bars first)；03:32.7 (cold misty blue spirit scale contrast)；04:11.4 (warm orange staff spark inside cold forest)；06:07.4 (golden backlit sunrise release)<br>**要点**：冷蓝→暖橙火花→金色日出无对白光色弧，以及动作预备/接触/回弹分解样本。 |
| **`A06`** | Eve - Hanaarashi (4K Official MV) · *Eve* | `stable_side_rail_tategaki_with_bright_guard` | **时间码**：01:26.7 (clean right-rail dark blue)；02:05.3 (FAIL over white wing)；03:22.4 (FAIL over bright backlit leaves)<br>**要点**：深蓝右轨竖排正面示例（01:26.7）与白翼/逆光树叶扫过吞字反例（02:05.3、03:22.4）。 |

### B 组：同曲对照、意象叙事、抠像与动作分解基准（B01–B08）

| 作品编号 | 作品名称（含来源链接） | 关联手法 ID | 关键时间码与实证要点 |
| :--- | :--- | :--- | :--- |
| **`B01`** | Yorushika - Haru Official MV · *Yorushika* | `pre_chorus_breath_and_contrast`, `same_song_editorial_divergence`, `motif_return_with_state_delta`, `color_temperature_lighting_arc` | **时间码**：01:20.8 (warm dusk silhouette hold during chorus 1)；B01 00:35.4 vs B02 00:34.6 (+0.84s matched)；B01 01:20.8 vs B02 01:20.0；B01 03:38.838 vs B02 03:38.000 (audio), B01 03:38.867 (picture cut)；00:35.4 (opening boy upward gaze)；03:38.867 (B01 frame 6566, return to upward gaze)；00:11-01:20 (warm dusk)；01:43-02:52 (cold rain)；03:15-04:02 (clear sunlit blue sky)<br>**要点**：三幕天气光色弧（暖暮→冷雨→晴空）、仰望意象闭环，以及与 B02 同曲异构对照（+0.84s 对齐）。 |
| **`B02`** | Haru - Frieren Special MV · *Frieren Special MV* | `same_song_editorial_divergence`, `section_polarity_and_letterbox_isolation` | **时间码**：B01 00:35.4 vs B02 00:34.6 (+0.84s matched)；B01 01:20.8 vs B02 01:20.0；B01 03:38.838 vs B02 03:38.000 (audio), B01 03:38.867 (picture cut)；00:34.6；01:20.0；03:38.0 (clean JP+EN bilingual subtitles locked inside bottom letterbox bar)<br>**要点**：与 B01 同曲双解法对照，以及底黑边锁日英双语（未测原始裁切比例）。 |
| **`B03`** | YOASOBI - Shukufuku Official MV · *YOASOBI* | `same_song_editorial_divergence`, `no_box_crisp_outline_functional_subtitles` | **时间码**：B03 00:08.9 vs B04 00:08.0 (+0.85s)；offset estimates +6.50s and +103.91s in different windows, not splice positions；00:24.7 (bright sky washout)；00:57.5 (white text swallowed by giant bright eye sclera)<br>**要点**：细无边白字在亮天（00:24.7）与巨大亮眼白（00:57.5）处吞字反例；并与 B04 做 Full vs TV-Size 多窗口偏移实测。 |
| **`B04`** | Shukufuku TV-Size OP (Witch from Mercury) · *Mobile Suit Gundam: The Witch from Mercury* | `pre_chorus_breath_and_contrast`, `same_song_editorial_divergence` | **时间码**：00:51.0 (wide sky-water reflection breath hold)；01:20.0 (climax title lockup)；B03 00:08.9 vs B04 00:08.0 (+0.85s)；offset estimates +6.50s and +103.91s in different windows, not splice positions<br>**要点**：副歌前宽广水天镜像蓄力留白（00:51.0）与高潮片名锁止（01:20.0）；并与 B03 证伪全局单一偏移假设。 |
| **`B05`** | Nostromo - Magic Pad · *Nostromo* | `multi_source_roto_compositing` | **时间码**：B05 02:44.2 (finished multi-source masked composite)；B06 02:58.4 (explicit AMAZING NUTS + JIGOKU SHOUJO layer monitors)<br>**要点**：跨番精细抠像多源合成成品（02:44.2）；与 B06 Making Of 对照证明仅看成片无法可靠反推图层数。 |
| **`B06`** | Nostromo - Magic Pad Making Of · *Nostromo* | `multi_source_roto_compositing` | **时间码**：B05 02:44.2 (finished multi-source masked composite)；B06 02:58.4 (explicit AMAZING NUTS + JIGOKU SHOUJO layer monitors)<br>**要点**：明确展示 AMAZING NUTS + JIGOKU SHOUJO 多源图层监视器（02:58.4），证明重度多源抠像远超安全自动剪辑边界。 |
| **`B07`** | Porter Robinson & Madeon - Shelter · *Porter Robinson & Madeon / A-1 Pictures* | `motif_return_with_state_delta`, `delayed_revelation_and_restraint`, `no_box_crisp_outline_functional_subtitles` | **时间码**：01:16.3 (bright bedroom tablet setup)；03:18.5 (dim cold bedroom, tablet set aside, hugging knees)；03:49.0 (childhood sandbox memory framed by red swing)；04:19.5 (delayed Mirai Satellite disaster reveal)；05:20.6 (emotional release in bright meadow)；05:20.6 ('because of you.' white text with crisp black outline over bright saturated grass)<br>**要点**：卧室平板状态增量回环、后三分之一延后揭示星球危机、高饱和草地无框黑细边功能字幕典范（05:20.6）。 |
| **`B08`** | Blender Open Movie - Spring Shot 06_030_A Breakdown · *Blender Studio* | `in_shot_action_contact_sync` | **时间码**：B08 00:11.67-00:14.26 (Blocking anticipation)；B08 00:19.45-00:24.63 (paw/hand contact & weight recoil)；A05 04:26.708-04:31.958 (verified sample span vs B08 25.5-30.75, crop title bars first)<br>**要点**：单镜不断开呈现预备蓄势（00:11.67–00:14.26）到爪/手接触与重量回弹（00:19.45–00:24.63）。 |

### T 组：混音、Master vs M+E 与多轨 Stem 实测基准（T01–T03）

| 作品编号 | 作品名称（含来源链接） | 关联手法 ID | 关键时间码与实证要点 |
| :--- | :--- | :--- | :--- |
| **`T01`** | Sintel Master vs M+E Audio Measurement · *Blender Studio* | `layered_sound_and_jl_bridge` | **时间码**：T01 00:00-00:30 (Master -16.1 LUFS vs M+E -13.1 LUFS residual -5.06 dBFS)；T02 430.36s no-music bed；T03 23 multitrack stems<br>**要点**：实测 00:00–00:30 Master -16.1 LUFS vs M+E -13.1 LUFS，反相残余高达 -5.06 dBFS，实证 Master 减 M+E 无法得到干净对白。 |
| **`T02`** | Spring No-Music Mix · *Blender Studio* | `layered_sound_and_jl_bridge` | **时间码**：T01 00:00-00:30 (Master -16.1 LUFS vs M+E -13.1 LUFS residual -5.06 dBFS)；T02 430.36s no-music bed；T03 23 multitrack stems<br>**要点**：430.36s 独立无配乐环境/拟音基底轨样本。 |
| **`T03`** | Cosmos Laundromat (Gooseberry) 23 SFX Stems · *Blender Studio* | `layered_sound_and_jl_bridge` | **时间码**：T01 00:00-00:30 (Master -16.1 LUFS vs M+E -13.1 LUFS residual -5.06 dBFS)；T02 430.36s no-music bed；T03 23 multitrack stems<br>**要点**：23 条独立多轨 SFX Stem，实证独立分轨混音可保证非活动区间绝对零残留。 |

### E 组：官方 MV、本予告与同乐句双路线 TV SPOT（E01–E05）

| 作品编号 | 作品名称（含来源链接） | 关联手法 ID | 关键时间码与实证要点 |
| :--- | :--- | :--- | :--- |
| **`E01`** | [宇多田ヒカル『One Last Kiss』官方MV](https://www.youtube.com/watch?v=0Uhh62MUEic) · *Hikaru Utada / 庵野秀明* | `dropout_three_exits` | **时间码**：03:42.4–03:52.0<br>**要点**：03:42.4–03:52.0 巷中动作转水边侧脸，长音渐退时保留人物与环境光。 |
| **`E02`** | [『シン・エヴァンゲリオン劇場版』本予告【公式】](https://www.youtube.com/watch?v=10ict3GCxGY) · *株式会社カラー khara inc.official* | `title_shrink_vocal_release` | **时间码**：00:06.0–00:26.1<br>**要点**：00:06.0–00:26.1 白色片名在 160px 宽代理上跨度约 138→130→122→112px 单变量缓慢收窄；与 E03 同源段合并计权。 |
| **`E03`** | [『シン・エヴァンゲリオン劇場版』本予告・改２](https://www.youtube.com/watch?v=d8mf0qDD3Qg) · *株式会社カラー khara inc.official* | `title_shrink_vocal_release` | **时间码**：00:06.0–00:26.1<br>**要点**：00:06.0–00:26.1 复核 E02 同一视觉设计，两版音乐本地偏移约 37ms；与 E02 同源段合并计权。 |
| **`E04`** | [Khara 15秒 TV SPOT](https://www.youtube.com/watch?v=Giq8AZQFIGo) · *株式会社カラー khara inc.official* | `one_phrase_two_routes` | **时间码**：00:00.0–00:10.5<br>**要点**：00:00.0–00:10.5（对应原曲约 97.269s 起），以红色、机械与冲撞连续动作剪同乐句，与 E05 形成一乐句双路线对照。 |
| **`E05`** | [TV SPOT B 15秒『シン・エヴァンゲリオン劇場版』](https://www.youtube.com/watch?v=nMxgkG3ENjI) · *株式会社カラー khara inc.official* | `one_phrase_two_routes` | **时间码**：00:00.0–00:10.5<br>**要点**：00:00.0–00:10.5（对应原曲约 97.247s 起），近似同乐句走钓竿→转头→残墙→水面→草地的抒情环境路线。 |

### M 组：《One Last Kiss》同曲五支 MAD 对照组（M1–M5）

| 作品编号 | 作品名称（含来源链接） | 关联手法 ID | 关键时间码与实证要点 |
| :--- | :--- | :--- | :--- |
| **`M1`** | [感谢你曾来过我的世界:│▌ One Last Kiss](https://www.bilibili.com/video/BV1254y187SE/) · *阿虚子KYONKO / Bilibili* | `motif_return_with_state_delta`, `question_or_answer_open`, `memory_shutters`, `one_fixed_plane`, `dropout_three_exits`, `burst_then_linger`, `ensemble_response_chain`, `horizon_light_match`, `memory_plane_handoff`, `memory_resolve_face`, `lyric_anchor_over_cuts`, `recognition_card_hierarchy` | **时间码**：02:32.875–02:33.375；03:54.54–04:15.84；00:04.0–00:18.4；01:48.3–01:54.8；02:54.3–02:57.5；00:23.667–00:28.667；01:23.50–01:25.25；03:45.8–03:54.0；03:46.208–03:52.792；00:38.875–00:41.333；01:17.83–01:21.60；01:36.33–01:37.63；02:47.83–02:48.50；03:17.17–03:29.04；02:26.917–02:30.083；03:48.50–03:52.79；02:53.708–03:00.750；03:31.458–03:46.208；01:29.04–01:33.38；03:54.54–04:05.45；00:17.333–00:19.375；03:29.042–03:31.458；04:35.00–04:37.80<br>**要点**：24fps 全片 6769 帧详查核心样本（含先问开场、琴键意象回环、眼部 7f 连切、光带海面 12/16f、站台主次交接叠画、笑脸残影退净、稳锚跨镜字、片名/1f回顾/缩角字卡、暗场余音出口）；与 M3 归入同构组管理不重复叠加权重。 |
| **`M2`** | [【EVA】One Last Kiss城市剪影｜庵野秀明风格](https://www.bilibili.com/video/BV1uf4y1Z7WM/) · *耶耶耶ayyy(片尾wyq.) / Bilibili* | `memory_shutters`, `text_pause_return` | **时间码**：01:41.0–01:46.0；02:44.2–02:48.2；02:47.4–02:49.0<br>**要点**：01:41.0–01:46.0（160×90 代理去边 120 帧中 59 帧近黑分五段穿插室内/眼/手）、02:44.2–02:48.2 与 02:47.4–02:49.0 近黑细字过渡落日。 |
| **`M3`** | [\[孤独摇滚/MAD\] One Last Kiss 再见了，所有的小孤独](https://www.bilibili.com/video/BV1Pe4y137fw/) · *LordPratt / Bilibili* | `memory_shutters`, `one_fixed_plane`, `return_by_subtraction` | **时间码**：01:49.0–01:53.9；03:29.0–03:47.1；03:55.0–03:59.0<br>**要点**：01:49.0–01:53.9 无暗隙双人连续靠近对照、03:29.0–03:47.1 固定窗框一主一淡叠画、03:55.0–03:59.0 舞台群像→空舞台→回人物缺席回环。 |
| **`M4`** | [再见了，所有的 EVA](https://www.bilibili.com/video/BV13L411K7ht/) · *LOLO的奇妙冒险 / Bilibili* | `question_or_answer_open`, `dropout_three_exits` | **时间码**：00:00.2–00:15.6；03:37.8–03:52.3<br>**要点**：00:00.2–00:15.6 先答倒叙开场（取颈圈→递手→交握→背向离开）、03:37.8–03:52.3 高潮撤音转向绿意轨道与流水；早期笔记另记约 73–80s 对白核对及 165.75s 眼区明暗色彩变化。 |
| **`M5`** | [AYANAMI (60FPS)](https://www.youtube.com/watch?v=0gQVnKifM_8) · *caliburn / YouTube* | `dropout_three_exits` | **时间码**：03:37.6–03:42.9<br>**要点**：03:37.6–03:42.9 强音撤出后随身听滚远接倾斜建筑与天空（物体余动出口）；注：60fps 文件不代表片源或补帧方式。 |

### S 组：环境叙事、缺席回环与注意力接力组（S1–S5）

| 作品编号 | 作品名称（含来源链接） | 关联手法 ID | 关键时间码与实证要点 |
| :--- | :--- | :--- | :--- |
| **`S1`** | [【AMV】Songbirds - 利兹与青鸟](https://www.bilibili.com/video/BV1yN411d73A/) · *Brethland / Bilibili* | `attention_relay` | **时间码**：04:23.4–04:44.0<br>**要点**：04:23.4–04:44.0 脚步→裙摆→谱页→窗边人物→教室由动到静的注意力接力链。 |
| **`S2`** | [【芙莉莲/静止系MAD】想不想看花海盛开](https://www.bilibili.com/video/BV1c3411K7Mt/) · *折木Lz / Bilibili* | `return_by_subtraction`, `text_pause_return` | **时间码**：01:35.0–01:37.8；01:06.3–01:10.3；02:44.4–02:49.0<br>**要点**：01:35.0–01:37.8 桌边群像逐减落向留下的人（缺席表现时间）；01:06.3–01:10.3 与 02:44.4–02:49.0 短白底竖排字卡与人物旁文字区分。 |
| **`S3`** | [ヨルシカ - ノーチラス (OFFICIAL VIDEO)](https://www.youtube.com/watch?v=j83OVgv6woA) · *ヨルシカ / n-buna Official (导演Kohta Morie)* | `return_by_subtraction` | **时间码**：01:08.4–01:14.1；03:55.3–04:03.9<br>**要点**：01:08.4–01:14.1 与 03:55.3–04:03.9 两次夕空远景在拨弦与尾音中承担不同情感职能。 |
| **`S4`** | [ヨルシカ - 春泥棒（OFFICIAL VIDEO）](https://www.youtube.com/watch?v=Sw1Flgub9s8) · *ヨルシカ / n-buna Official (导演Kohta Morie)* | `return_by_subtraction` | **时间码**：00:29.8–00:46.0；01:57.6–02:13.4；04:26.2–04:41.8<br>**要点**：00:29.8–00:46.0、01:57.6–02:13.4、04:26.2–04:41.8 狗、伸手、长椅与书在不同光线下多次回返。 |
| **`S5`** | [『言の葉の庭』予告篇](https://www.youtube.com/watch?v=udDIkl6z8X0) · *新海诚 / CoMix Wave Films* | `attention_relay` | **时间码**：01:10.1–01:17.0<br>**要点**：01:10.1–01:17.0 雨亭人物退至背景，带水滴的枝条成为清晰前景焦点。 |

### ABC 组：剧情/意象/宣泄三片逐帧深研样本（study_A / B / C）

| 作品编号 | 作品名称（含来源链接） | 关联手法 ID | 关键时间码与实证要点 |
| :--- | :--- | :--- | :--- |
| **`study_A`** | Engraved [Anime NYC Best Drama] [O-6yA5aMqcE] · *Reference Study A (abc.md)* | `return_new_task`, `delayed_answer`, `active_preparation`, `offset_peaks`, `motif_relation`, `transition_verb`, `overlay_attention`, `residue_reaction`, `experience_target`, `remove_and_compare` | **时间码**：00:41；01:35；02:30；03:44；00:43；01:07；03:39；02:15–02:30；03:56；02:25；03:17；00:06<br>**要点**：剧情向三片深研样本 A（24000/1001 fps）：四次问句递进、戒圈/花冠延后解释与意象易主、声势/理解/告别三峰分离、6 处逐帧动效转场解剖（abc.md #01–06）。 |
| **`study_B`** | 【回忆爱玛侬⧸科幻】Love Song【静止画MAD⧸风华回战2025】 [BV1JQaeztEa2] · *Reference Study B (abc.md)* | `motif_relation`, `internal_motion`, `transition_verb`, `overlay_attention`, `familiar_burst`, `residue_reaction`, `type_semantic_peak`, `pulse_or_subdivision`, `version_or_refrain` | **时间码**：02:31.2；09:25；02:37；01:50；02:08–02:31；09:16；02:07；02:07–02:31；00:00；03:14；06:19.3<br>**要点**：意象/静止画向三片深研样本 B：三轮版本复现与新叙事改写（00:00 / 03:14 / 06:19.3）、人定外围动、7 处逐帧动效转场解剖（abc.md #07–13）。 |
| **`study_C`** | [AMV] don't look back in anger [amDEn1ZKsZE] · *Reference Study C (abc.md)* | `return_new_task`, `active_preparation`, `offset_peaks`, `internal_motion`, `transition_verb`, `familiar_burst`, `residue_reaction`, `type_semantic_peak`, `pulse_or_subdivision`, `remove_and_compare` | **时间码**：01:10.5；01:34.5；00:59–01:11；01:45–01:52；02:02；01:18.87；01:44；01:45.355–01:46.356；01:49.359–01:52.321；01:49；01:10.5–01:12.7<br>**要点**：宣泄向三片深研样本 C（24000/1001 fps）：练画代价铺垫、人先跑字后到、1秒10组已知画压缩（4,4,2×8 源帧）、门口停 71 源帧、10 处逐帧动效转场解剖（abc.md #14–23）。 |

### HIST 组：Skill 历史专项核验参考组

| 作品编号 | 作品名称（含来源链接） | 关联手法 ID | 关键时间码与实证要点 |
| :--- | :--- | :--- | :--- |
| **`HIST_IRIS_OUT`** | [Historical study reference: IRIS OUT (phrase_design.md / impact_editing.md / montage.md)](https://www.youtube.com/watch?v=ux3QETpLcPs&t=132s) · *Historical Skill Reference* | `in_shot_action_contact_sync` | **时间码**：00:08-00:18；00:54-01:12<br>**要点**：动作完成干净落于主重音、不盲碎切次细分拍；montage.md 另记片头 133.342s 切闭眼 vs 同曲 MV 132.174s 躯干延动及片尾 147.02s/147.11s 字卡对照。 |
| **`HIST_LILAS_BLUEBOX`** | Historical study references: LilaS / Blue Box / STUDY ME (editing.md & phrase_design.md) · *Historical Skill Reference* | `gaze_and_direction_continuity` | **时间码**：phrase_design.md indexed study windows；editing.md silent gaze pass<br>**要点**：静音通看核查跨镜视线与运动方向接力；montage.md 另记 LilaS×86 183.016–191.024s 表情转折与 STUDY ME 22.708s/48.5s/64s/86s/165s/200s 笔画与亮点复核。 |
| **`HIST_IMPACT_CADENCE`** | Anime MAD Editor cadence & impact studies (editing.md / impact_editing.md / editing_engine.md) · *Historical Skill Reference* | `original_drawing_cadence_speed_ramp` | **时间码**：impact_editing.md cadence & 1-frame accent guidelines<br>**要点**：24fps 3コマ 稀疏原画 >2× 极端变速导致抖动与漏画，以及 1 帧冲击重音保护规范（--cadence preserve）。 |

### V 组：早期局部可读性与动作截停复核笔记（V01–V04）

| 作品编号 | 作品名称（含来源链接） | 关联手法 ID | 关键时间码与实证要点 |
| :--- | :--- | :--- | :--- |
| **`V01_V04`** | Early Readability & Action Cutoff Review Samples V01–V04 (montage.md) | `no_box_crisp_outline_functional_subtitles`, `in_shot_action_contact_sync` | **时间码**：V01–V03 (未列具体秒码，见 montage.md 早期复核表)；V04 (未列具体秒码，动作截停与完整落点，见 montage.md 早期复核表)<br>**要点**：早期复核笔记汇总：V01–V03 查亮斑/雾气/细线/前景对文字可读性影响（V02 另查反色与重字）；V04 查动作截停与完整落点。 |

---

<a id="techniques-to-cases"></a>
## 2. 双向索引 B：按 45 条手法查阅全部验证案例（Techniques #01–#45 → Cases）

*证据类型：全部映射记录标为 `案例实证(Skill历史拉片)`*

| # | 手法 ID | 分类 | 中文传统名 | 实证案例与精确时间码 |
| :-: | :--- | :--- | :--- | :--- |
| 01 | `in_shot_action_contact_sync` | `pacing_and_action` | 动作落拍 | **`B08_A05`**（Blender Open Movie Spring & Shot 06_030_A Breakdown）：B08 00:11.67-00:14.26 (Blocking anticipation), B08 00:19.45-00:24.63 (paw/hand contact & weight recoil), A05 04:26.708-04:31.958 (verified sample span vs B08 25.5-30.75, crop title bars first) — Demonstrates separation of anticipation pose from physical contact and weight rebound inside one unbroken shot.<br>**`HIST_IRIS_OUT`**（Historical study reference: IRIS OUT (phrase_design.md / impact_editing.md)）：00:08-00:18, 00:54-01:12 — Action completion lands on main accent while cut stays clean instead of chopping every sub-beat. |
| 02 | `pre_chorus_breath_and_contrast` | `pacing_and_action` | 副歌前的蓄力与动静反差 | **`B04`**（Shukufuku TV-Size OP (Witch from Mercury)）：00:51.0 (wide sky-water reflection breath hold), 01:20.0 (climax title lockup) — Wide calm horizon breath directly amplifies the subsequent climax burst and title hold.<br>**`B01`**（Yorushika - Haru Official MV）：01:20.8 (warm dusk silhouette hold during chorus 1) — Proves a lyrical chorus can deliberately hold still warmth instead of forcing rapid action cuts. |
| 03 | `same_song_editorial_divergence` | `narrative_and_camera` | 同曲多案与局部对齐 | **`B01_B02`**（Haru Official MV (B01) vs Frieren Special MV (B02)）：B01 00:35.4 vs B02 00:34.6 (+0.84s matched), B01 01:20.8 vs B02 01:20.0, B01 03:38.838 vs B02 03:38.000 (audio), B01 03:38.867 (picture cut) — Identical music downbeats support completely opposite valid directorial treatments (intimate dusk restraint vs magical combat burst).<br>**`B03_B04`**（Shukufuku Full MV (B03) vs TV-Size OP (B04)）：B03 00:08.9 vs B04 00:08.0 (+0.85s), offset estimates +6.50s and +103.91s in different windows, not splice positions — TV-size rearrangement splices sections non-linearly and compresses opening exposition. |
| 04 | `motif_return_with_state_delta` | `narrative_and_camera` | 让反复出现的意象发生变化 | **`B07`**（Porter Robinson & Madeon - Shelter）：01:16.3 (bright bedroom tablet setup), 03:18.5 (dim cold bedroom, tablet set aside, hugging knees) — Same room and tablet prop transform from playful creation to quiet isolation via lighting and posture delta.<br>**`B01`**（Yorushika - Haru Official MV）：00:35.4 (opening boy upward gaze), 03:38.867 (B01 frame 6566, return to upward gaze) — Matched portrait framing closes the emotional loop across the whole song arc.<br>**`M1`**（感谢你曾来过我的世界:│▌ One Last Kiss）：02:32.875–02:33.375, 03:54.54–04:15.84 — 红色废墟中约半秒黑白琴键，尾声展开为两人并肩弹琴。黑白形状的短暂出现，后来才有明确的人物关系。 |
| 05 | `delayed_revelation_and_restraint` | `narrative_and_camera` | 延后揭示关键信息 | **`B07`**（Porter Robinson & Madeon - Shelter）：03:49.0 (childhood sandbox memory framed by red swing), 04:19.5 (delayed Mirai Satellite disaster reveal), 05:20.6 (emotional release in bright meadow) — Withholding the planetary crisis until the final third maximizes emotional payoff of the earlier quiet world. |
| 06 | `color_temperature_lighting_arc` | `transitions_and_lighting` | 冷暖与明暗推进情绪 | **`A05`**（Blender Open Movie - Spring）：03:32.7 (cold misty blue spirit scale contrast), 04:11.4 (warm orange staff spark inside cold forest), 06:07.4 (golden backlit sunrise release) — Full non-dialogue emotional arc carried purely by natural lighting progression and scale contrast.<br>**`B01`**（Yorushika - Haru Official MV）：00:11-01:20 (warm dusk), 01:43-02:52 (cold rain), 03:15-04:02 (clear sunlit blue sky) — Three-act weather and lighting palette tracks song emotional resolution cleanly. |
| 07 | `gaze_and_direction_continuity` | `narrative_and_camera` | 跨镜衔接视线和运动方向 | **`HIST_LILAS_BLUEBOX`**（Historical study references: LilaS / Blue Box / STUDY ME (editing.md & phrase_design.md)）：phrase_design.md indexed study windows, editing.md silent gaze pass — Silent watch verifies whether each cut carries eye trace smoothly without disorientation. |
| 08 | `no_box_crisp_outline_functional_subtitles` | `subtitle_and_typography` | 功能字幕的轮廓与阅读位置 | **`B07`**（Porter Robinson & Madeon - Shelter）：05:20.6 ('because of you.' white text with crisp black outline over bright saturated grass) — Remains instantly readable over bright daylight grass without adding any murky box or obscuring the crying subject.<br>**`B03`**（YOASOBI - Shukufuku Official MV (failure counterexample)）：00:24.7 (bright sky washout), 00:57.5 (white text swallowed by giant bright eye sclera) — Thin unoutlined white subtitles fail immediately when an incoming cut places bright sclera or sky behind the text. |
| 09 | `stable_side_rail_tategaki_with_bright_guard` | `subtitle_and_typography` | 外侧竖排与整句避让 | **`A06`**（Eve - Hanaarashi (4K Official MV)）：01:26.7 (clean right-rail dark blue), 02:05.3 (FAIL over white wing), 03:22.4 (FAIL over bright backlit leaves) — Same thin right-rail tategaki looks refined on dark blue but breaks completely when bright foreground elements sweep through the right rail.<br>**`A01`**（RADWIMPS - Suzume）：02:22.0 (clean over darker wall), 00:49.0 (stroke-thinning risk over sunlit stone) — Thin serif strokes collapse at 360w mobile downscale whenever sunlight hits the vertical text rail. |
| 10 | `section_polarity_and_letterbox_isolation` | `subtitle_and_typography` | 按段落切换字色与双语分区 | **`A02`**（Sodagreen - Applause Falling (Official Lyric MV)）：00:42.0 (40/60 dark right lyric rail), 01:36.2 (layout crossfade in progress) — Zero intra-phrase flicker; achieves maximum contrast via deliberate layout composition.<br>**`B02`**（Haru - Frieren Special MV）：00:34.6, 01:20.0, 03:38.0 (clean JP+EN bilingual subtitles locked inside bottom letterbox bar) — Bilingual text occupies the lower matte in the sample. The original crop fraction was not measured. |
| 11 | `artistic_foreground_text_occlusion` | `subtitle_and_typography` | 用前景遮挡装饰性标题 | **`A04`**（Ado - Fleeting Lullaby (4K 30fps Official MV)）：00:24.1 (bold display text behind walking legs), 01:44.5 (behind silhouette), 02:16.7 (circular wrap kinetic title) — Observed overlap suggests depth. Actual layer construction is unknown. Keep functional captions clear. |
| 12 | `multi_source_roto_compositing` | `transitions_and_lighting` | 多层画面合成与遮罩复核 | **`B05_B06`**（Nostromo - Magic Pad (B05) & Making Of (B06)）：B05 02:44.2 (finished multi-source masked composite), B06 02:58.4 (explicit AMAZING NUTS + JIGOKU SHOUJO layer monitors) — Making Of proves finished frames cannot reliably reveal layer count by inspection alone; far outside safe automated editing. |
| 13 | `original_drawing_cadence_speed_ramp` | `pacing_and_action` | 按原画拍律变速并保留单帧重音 | **`HIST_IMPACT_CADENCE`**（Anime MAD Editor cadence & impact studies (editing.md / impact_editing.md / editing_engine.md)）：impact_editing.md cadence & 1-frame accent guidelines — Extreme ramps (>2x) on sparse 24fps on-3s anime cause ugly judder and drop key drawings. |
| 14 | `layered_sound_and_jl_bridge` | `sound_design` | 分轨混音、声音先入与延留 | **`T01_T02_T03`**（Sintel Master vs M+E (T01), Spring No-Music Mix (T02), Gooseberry 23 SFX Stems (T03)）：T01 00:00-00:30 (Master -16.1 LUFS vs M+E -13.1 LUFS residual -5.06 dBFS), T02 430.36s no-music bed, T03 23 multitrack stems — T01 subtraction left a measured residual. This does not identify the processing chain or certify a clean dialogue stem. T02 and T03 document other source layouts. |
| 15 | `question_or_answer_open` | `narrative_and_camera` | 用未完成的动作提问，或先给结果 | **`M1`**（感谢你曾来过我的世界:│▌ One Last Kiss）：00:04.0–00:18.4 — 先听问答，游乐设施与空旷远景逐渐显出人物，随后出现字卡。<br>**`M4`**（再见了，所有的 EVA）：00:00.2–00:15.6 — 取下颈圈、递手、交握、背向离开。先交代离开的结果。 |
| 16 | `title_shrink_vocal_release` | `typography` | 片名定轴缩小，首唱交给人物 | **`E02`**（『シン・エヴァンゲリオン劇場版』本予告【公式】）：00:06.0–00:26.1 — 160 像素宽代理上，白色片名在 6、12、18、25 秒的水平跨度约 138、130、122、112 像素。<br>**`E03`**（『シン・エヴァンゲリオン劇場版』本予告・改２）：00:06.0–00:26.1 — 复核同一视觉设计。两版音乐的本地偏移相差约 37 毫秒。 |
| 17 | `one_phrase_two_routes` | `pacing_and_action` | 同一句乐句对照动作与环境 | **`E04`**（Khara 15秒 TV SPOT）：00:00.0–00:10.5 — 红色、机械和冲撞连续出现，结尾收至片名。<br>**`E05`**（TV SPOT B 15秒『シン・エヴァンゲリオン劇場版』）：00:00.0–00:10.5 — 近似同一乐句，从钓竿和转头走到树影与草地。 |
| 18 | `memory_shutters` | `pacing_and_action` | 用短暗隙分隔回忆，或连续靠近 | **`M1`**（感谢你曾来过我的世界:│▌ One Last Kiss）：01:48.3–01:54.8 — 从表情、面对面到局部细节和动作结果。<br>**`M2`**（【EVA】One Last Kiss城市剪影｜庵野秀明风格）：01:41.0–01:46.0, 02:44.2–02:48.2 — 第一窗近黑片段之间有室内、眼睛和手。第二窗主画面近黑时仍有短字卡。<br>**`M3`**（[孤独摇滚/MAD] One Last Kiss 再见了，所有的小孤独）：01:49.0–01:53.9 — 同段可用延续的双人构图和靠近动作承重，不必切黑。 |
| 19 | `one_fixed_plane` | `compositing_and_motion` | 一主一淡，让记忆掠过主体 | **`M3`**（[孤独摇滚/MAD] One Last Kiss 再见了，所有的小孤独）：03:29.0–03:47.1 — 人物与窗框构图反复可辨，叠入街景和其他人物，视觉变化可以发生在内部。<br>**`M1`**（感谢你曾来过我的世界:│▌ One Last Kiss）：02:54.3–02:57.5 — 站台空间中短暂叠出人物，作为较短对照。<br>**`M1`**（感谢你曾来过我的世界:│▌ One Last Kiss）：00:23.667–00:28.667, 01:23.50–01:25.25 — 先见正面人物，约 25 秒后其他片段在相近位置短暂交叠，最终转暗。另一处面部的暖色和水面的高光短暂共存。只借前半段关系便能保留主画面。 |
| 20 | `dropout_three_exits` | `narrative_and_camera` | 强音撤走后选暗场、空景或物体余动 | **`M1`**（感谢你曾来过我的世界:│▌ One Last Kiss）：03:45.8–03:54.0 — 笑脸之后主画面近黑，随后亮起海浪与天空。<br>**`M4`**（再见了，所有的 EVA）：03:37.8–03:52.3 — 由人物转向绿意包围的轨道和流水。<br>**`M5`**（AYANAMI (60FPS)）：03:37.6–03:42.9 — 随身听滚远，接倾斜的建筑与天空。<br>**`E01`**（宇多田ヒカル『One Last Kiss』官方MV）：03:42.4–03:52.0 — 巷中动作转到水边侧脸，长音渐退时保留人物和环境光。<br>**`M1`**（感谢你曾来过我的世界:│▌ One Last Kiss）：03:46.208–03:52.792 — 从笑脸切到主画面近黑，仍有角标，声音持续衰减。海浪逐渐可辨，再切到天空。不能把近黑等同于静音。 |
| 21 | `return_by_subtraction` | `narrative_and_camera` | 重访同一空间，用缺席表现时间 | **`S2`**（【芙莉莲/静止系MAD】想不想看花海盛开）：01:35.0–01:37.8 — 桌边群像逐渐减少，视线落到留下的人。<br>**`M3`**（[孤独摇滚/MAD] One Last Kiss 再见了，所有的小孤独）：03:55.0–03:59.0 — 舞台群像、空舞台，随后回到人物。<br>**`S3`**（ヨルシカ - ノーチラス (OFFICIAL VIDEO)）：01:08.4–01:14.1, 03:55.3–04:03.9 — 两次夕空远景在拨弦和尾音中承担不同作用。<br>**`S4`**（ヨルシカ - 春泥棒（OFFICIAL VIDEO））：00:29.8–00:46.0, 01:57.6–02:13.4, 04:26.2–04:41.8 — 狗、伸手、长椅与书在不同光线下回返。 |
| 22 | `attention_relay` | `camera_and_staging` | 沿动作余势把视线交给环境 | **`S1`**（【AMV】Songbirds - 利兹与青鸟）：04:23.4–04:44.0 — 脚步、裙摆、谱页、窗边人物与教室形成由动到静的链条。<br>**`S5`**（『言の葉の庭』予告篇）：01:10.1–01:17.0 — 雨亭人物逐渐退到背景，带水滴的枝条成为可读前景。 |
| 23 | `text_pause_return` | `typography` | 短字卡停顿后切回人物反应 | **`S2`**（【芙莉莲/静止系MAD】想不想看花海盛开）：01:06.3–01:10.3, 02:44.4–02:49.0 — 短暂白底竖排与后续人物旁文字承担不同阅读任务。<br>**`M2`**（【EVA】One Last Kiss城市剪影｜庵野秀明风格）：02:47.4–02:49.0 — 近黑中先出现一行细字，随后恢复车窗与落日，文字仍在。 |
| 24 | `burst_then_linger` | `pacing_and_action` | 短音连切，把时间让给反应 | **`M1`**（感谢你曾来过我的世界:│▌ One Last Kiss）：00:38.875–00:41.333, 01:17.83–01:21.60 — 三次眼部切换各 7 帧，之后药杯和眼镜停 38 帧。另一段让笑容在连续音中展开。两种密度都保留反应。 |
| 25 | `ensemble_response_chain` | `narrative_and_camera` | 用接续的动作交代群像关系 | **`M1`**（感谢你曾来过我的世界:│▌ One Last Kiss）：01:36.33–01:37.63, 02:47.83–02:48.50, 03:17.17–03:29.04 — 同步脚步接到并肩动作。另一组从发光十字落到人物佩饰，后来再见佩饰、交手、告别与门合上。 |
| 26 | `horizon_light_match` | `transitions_and_lighting` | 让同一束光或一条线带人换场 | **`M1`**（感谢你曾来过我的世界:│▌ One Last Kiss）：01:23.50–01:25.25, 02:26.917–02:30.083, 03:48.50–03:52.79 — 暖色脸部渐隐，水面与桥的亮线留下。六幅海面保持相近的浪线，前五幅各 12 帧，末幅 16 帧。尾段再给海浪完整的时间。 |
| 27 | `memory_plane_handoff` | `compositing_and_motion` | 让现实留一会儿，再走进回忆 | **`M1`**（感谢你曾来过我的世界:│▌ One Last Kiss）：02:53.708–03:00.750 — 第 4169 帧站台远景。第 4208 帧大幅面孔与站台共存，第 4232 帧回忆内容已换，边线和人物还在。第 4285 帧附近重心转到人物近景。 |
| 28 | `memory_resolve_face` | `compositing_and_motion` | 先看见表情，再让残影退净 | **`M1`**（感谢你曾来过我的世界:│▌ One Last Kiss）：03:31.458–03:46.208 — 第 5381 帧附近反复见到真嗣。第 5402 帧笑脸已可读，仍有残影。第 5418 帧附近红底明显变净，第 5429 帧切入近黑。可辨到切黑约 27 帧。 |
| 29 | `lyric_anchor_over_cuts` | `subtitle_and_typography` | 镜头在变，读同一句的视线不动 | **`M1`**（感谢你曾来过我的世界:│▌ One Last Kiss）：01:29.04–01:33.38, 03:54.54–04:05.45 — 列车、信号灯和脚步连续变化时，底部小字维持相近读位。尾段钢琴组镜头下方的双行字有大小层级，后续远景撤字。 |
| 30 | `recognition_card_hierarchy` | `typography` | 区分要读的句子和只需认出的字形 | **`M1`**（感谢你曾来过我的世界:│▌ One Last Kiss）：00:17.333–00:19.375, 03:29.042–03:31.458, 04:35.00–04:37.80 — 开场片名约 49 帧。高潮中单幅集标题只占一帧，横竖排、疏密、角落大字与小编号变化，部分画面底部仍有小字。结尾只在右下留短字。 |
| 31 | `return_new_task` | `narrative_and_camera` | 让同一句承担不同的事 | **`study_A`**（Engraved [Anime NYC Best Drama] [O-6yA5aMqcE]）：00:41, 01:35, 02:30, 03:44 — 观察线索。复现动作的承担者。详见 learning/abc.md。<br>**`study_C`**（[AMV] don't look back in anger [amDEn1ZKsZE]）：01:10.5, 01:34.5 — 观察线索。复现动作的承担者。详见 learning/abc.md。 |
| 32 | `delayed_answer` | `narrative_and_camera` | 给迟到的解释留线索 | **`study_A`**（Engraved [Anime NYC Best Drama] [O-6yA5aMqcE]）：00:43, 01:07, 03:39 — 观察线索。先物件再完整动作。详见 learning/abc.md。 |
| 33 | `active_preparation` | `pacing_and_action` | 收束时继续讲事 | **`study_A`**（Engraved [Anime NYC Best Drama] [O-6yA5aMqcE]）：02:15–02:30 — 观察线索。看完预备动作。详见 learning/abc.md。<br>**`study_C`**（[AMV] don't look back in anger [amDEn1ZKsZE]）：00:59–01:11 — 观察线索。看完预备动作。详见 learning/abc.md。 |
| 34 | `offset_peaks` | `pacing_and_action` | 把声音与画面的高点分别标出来 | **`study_A`**（Engraved [Anime NYC Best Drama] [O-6yA5aMqcE]）：02:30, 03:56 — 观察线索。动作完成与反应分记。详见 learning/abc.md。<br>**`study_C`**（[AMV] don't look back in anger [amDEn1ZKsZE]）：01:45–01:52 — 观察线索。动作完成与反应分记。详见 learning/abc.md。 |
| 35 | `motif_relation` | `narrative_and_camera` | 让意象第二次承担新关系 | **`study_A`**（Engraved [Anime NYC Best Drama] [O-6yA5aMqcE]）：02:25, 03:56 — 观察线索。同一物件的距离或主人变化。详见 learning/abc.md。<br>**`study_B`**（【回忆爱玛侬⧸科幻】Love Song【静止画MAD⧸风华回战2025】 [BV1JQaeztEa2]）：02:31.2, 09:25 — 观察线索。同一物件的距离或主人变化。详见 learning/abc.md。 |
| 36 | `internal_motion` | `compositing_and_motion` | 区分切镜和内部动效 | **`study_B`**（【回忆爱玛侬⧸科幻】Love Song【静止画MAD⧸风华回战2025】 [BV1JQaeztEa2]）：02:31.2 — 观察线索。固定主体让边界活动。详见 learning/abc.md。<br>**`study_C`**（[AMV] don't look back in anger [amDEn1ZKsZE]）：02:02 — 观察线索。固定主体让边界活动。详见 learning/abc.md。 |
| 37 | `transition_verb` | `transitions_and_lighting` | 让转场替人物完成一件事 | **`study_A`**（Engraved [Anime NYC Best Drama] [O-6yA5aMqcE]）：03:39 — 观察线索。从运动方向到新目标。详见 learning/abc.md。<br>**`study_B`**（【回忆爱玛侬⧸科幻】Love Song【静止画MAD⧸风华回战2025】 [BV1JQaeztEa2]）：02:37 — 观察线索。从运动方向到新目标。详见 learning/abc.md。<br>**`study_C`**（[AMV] don't look back in anger [amDEn1ZKsZE]）：01:18.87, 01:44 — 观察线索。从运动方向到新目标。详见 learning/abc.md。 |
| 38 | `overlay_attention` | `compositing_and_motion` | 让叠画有先后 | **`study_A`**（Engraved [Anime NYC Best Drama] [O-6yA5aMqcE]）：03:17 — 观察线索。让视线只落在一层。详见 learning/abc.md。<br>**`study_B`**（【回忆爱玛侬⧸科幻】Love Song【静止画MAD⧸风华回战2025】 [BV1JQaeztEa2]）：01:50 — 观察线索。让视线只落在一层。详见 learning/abc.md。 |
| 39 | `familiar_burst` | `pacing_and_action` | 把最密的一刻放在已知材料上 | **`study_C`**（[AMV] don't look back in anger [amDEn1ZKsZE]）：01:45.355–01:46.356, 01:49.359–01:52.321 — 观察线索。已知形体压缩后回到长反应。详见 learning/abc.md。<br>**`study_B`**（【回忆爱玛侬⧸科幻】Love Song【静止画MAD⧸风华回战2025】 [BV1JQaeztEa2]）：02:08–02:31 — 观察线索。已知形体压缩后回到长反应。详见 learning/abc.md。 |
| 40 | `residue_reaction` | `sound` | 把余音交给反应 | **`study_A`**（Engraved [Anime NYC Best Drama] [O-6yA5aMqcE]）：03:44 — 观察线索。脸或环境承接反应。详见 learning/abc.md。<br>**`study_B`**（【回忆爱玛侬⧸科幻】Love Song【静止画MAD⧸风华回战2025】 [BV1JQaeztEa2]）：09:16 — 观察线索。脸或环境承接反应。详见 learning/abc.md。<br>**`study_C`**（[AMV] don't look back in anger [amDEn1ZKsZE]）：01:49 — 观察线索。脸或环境承接反应。详见 learning/abc.md。 |
| 41 | `type_semantic_peak` | `typography` | 让字只强调当前需要读的部分 | **`study_B`**（【回忆爱玛侬⧸科幻】Love Song【静止画MAD⧸风华回战2025】 [BV1JQaeztEa2]）：02:07 — 观察线索。从字回到人物。详见 learning/abc.md。<br>**`study_C`**（[AMV] don't look back in anger [amDEn1ZKsZE]）：01:10.5–01:12.7 — 观察线索。从字回到人物。详见 learning/abc.md。 |
| 42 | `experience_target` | `narrative_and_camera` | 先确定观众离开时带走什么 | **`study_A`**（Engraved [Anime NYC Best Drama] [O-6yA5aMqcE]）：00:06, 03:39, 03:56 — 可用于检验建议的片段，未声称作者做过此测试。比较首尾观看对象。详见 learning/abc.md。 |
| 43 | `pulse_or_subdivision` | `pacing_and_action` | 辨别加密与变速 | **`study_B`**（【回忆爱玛侬⧸科幻】Love Song【静止画MAD⧸风华回战2025】 [BV1JQaeztEa2]）：02:07–02:31 — 可用于检验建议的片段，未声称作者做过此测试。镜内运动与外切分开。详见 learning/abc.md。<br>**`study_C`**（[AMV] don't look back in anger [amDEn1ZKsZE]）：01:45.355–01:46.356 — 可用于检验建议的片段，未声称作者做过此测试。镜内运动与外切分开。详见 learning/abc.md。 |
| 44 | `remove_and_compare` | `review` | 做一次删减对照 | **`study_A`**（Engraved [Anime NYC Best Drama] [O-6yA5aMqcE]）：03:17 — 可用于检验建议的片段，未声称作者做过此测试。逐次移除一项变化。详见 learning/abc.md。<br>**`study_C`**（[AMV] don't look back in anger [amDEn1ZKsZE]）：01:18.87 — 可用于检验建议的片段，未声称作者做过此测试。逐次移除一项变化。详见 learning/abc.md。 |
| 45 | `version_or_refrain` | `review` | 先检查素材有没有重复版本 | **`study_B`**（【回忆爱玛侬⧸科幻】Love Song【静止画MAD⧸风华回战2025】 [BV1JQaeztEa2]）：00:00, 03:14, 06:19.3 — 可用于检验建议的片段，未声称作者做过此测试。检查首尾、时码与新画面。详见 learning/abc.md。 |

---

<a id="m1-24fps-table"></a>
## 3. 核心基准作品 M1（24fps · 6769 帧）逐段结构解剖表

来源：`learning/narrative.md`（[阿虚子KYONKO《感谢你曾来过我的世界》](https://www.bilibili.com/video/BV1254y187SE/)，本地 24fps 副本从第 0 帧计共 6769 帧；视频时间而非歌曲起点；`案例实证(Skill历史拉片)`）。

| 视频时间窗 | 24fps 逐帧可见/可听细节 | 关联手法 ID |
| :--- | :--- | :--- |
| `00:17.33–00:28.67` | 片名、楼间夕阳、山坡远景分别约 49、53、50 帧。第 568 帧见正面人物，约第 601 帧开始见其他轮廓，随后多个人物交错，最后一起入暗。 | `recognition_card_hierarchy`, `one_fixed_plane` |
| `00:29.08–00:31.21` | 城市、电线、路牌、道路、路面字、随身听依次占 9、9、9、12、6、6 帧，随后见到人物（连切同时改变观察距离，环境把观众带进人物生活）。 | `burst_then_linger`, `horizon_light_match` |
| `00:38.88–00:41.33 & 01:17.83–01:21.60` | 眼部各 7 帧，三次后停在药杯和眼镜 38 帧；后段连续音上留住逐渐形成的微笑。 | `burst_then_linger` |
| `01:24–01:31` | 暖色脸部、桥身与水上反光短暂相叠（01:23.50–01:25.25），脸退出后水平亮线仍在；后段信号灯在镜内变色。 | `horizon_light_match`, `one_fixed_plane` |
| `01:29–01:33 & 03:54.54–04:05.45` | 列车、信号灯、脚步连切，底部小字阅读位置稳定；尾段钢琴组下方双行字有大小层级，后续远景撤字。 | `lyric_anchor_over_cuts` |
| `02:26.92–02:30.08` | 六个不同色调的海面保持相近浪线，前五幅各 12 帧，最后一幅 16 帧。 | `horizon_light_match` |
| `02:53.71–03:00.75` | 第 4169 帧见站台与两人距离；第 4208 帧面孔叠入且站台可辨；第 4232 帧回忆内容已换但车与站台边线仍在；约第 4285 帧重心转到近景。 | `memory_plane_handoff` |
| `03:17.17–03:29.04` | 佩饰、反应、空走廊、交到手里、脚步、门合拢；门后才开始密集回顾。 | `ensemble_response_chain` |
| `03:29.04–03:31.46` | 部分集标题单幅只占 1 帧，含横排转竖排、大字偏角、小编号与大留白，部分底部保留小字；与开篇约 2 秒片名形成对照。 | `recognition_card_hierarchy` |
| `03:31.46–03:46.21` | 轮廓与脸交错；第 5402 帧笑脸可读仍有残影，第 5418 帧附近红底明显变净，第 5429 帧近黑；可辨至切黑约 27 帧。 | `memory_resolve_face` |
| `03:46.21 以后` | 主画面近黑约 2.3 秒（声音仍在衰减），海浪渐可辨（03:48.50–03:52.79）；末段双人并肩弹琴（03:54.54–04:15.84）回环 02:32.875 半秒黑白琴键；约 04:35.00–04:37.80 最后短字停在右下。 | `dropout_three_exits`, `horizon_light_match`, `motif_return_with_state_delta`, `recognition_card_hierarchy` |

---

<a id="abc-23-breakdowns"></a>
## 4. 三片深研（study_A / B / C）23 处逐帧动效与转场索引

来源：`learning/abc.md`（`study_A` / `study_C` 按 `24000/1001` fps，`study_B` 依展示时间；零基抽样帧仅标观察位置，不作为新片死模板；`案例实证(Skill历史拉片)`）。

| 编号 | 作品 | 动效/转场观察标题 | 时间区间与零基抽样帧 | 听音与可见变化要点 | 失效反例警示 |
| :-: | :--- | :--- | :--- | :--- | :--- |
| 01 | `study_A` | 白羽落水，脚落在土上 | `00:45.379–00:46.880`<br>帧：`1088 1094 1104 1112 1116 1124` | **听**：第二句低唱，软尾里有落点<br>**看**：双人背影融成蓝面。白色小物落到水面，波纹刚张开，约 00:46.46 切脚落下，土色圆环继续扩。 | 水纹已停，脚却还悬很久 |
| 02 | `study_A` | 先把笑容还回来，再开战 | `02:27.731–02:30.984`<br>帧：`3542 3554 3564 3578 3596 3605 3614 3620` | **听**：末句退去，约 02:30.1 新声起，低部稍后到<br>**看**：手先挡脸，退开见笑。约 02:28.6 提亮，又在 02:29.2 恢复清楚。第二次失焦到浅蓝，芙莉莲从糊到清，景别拉开，接来袭。 | 第一下提亮就把脸冲没，后续只剩白闪 |
| 03 | `study_A` | 光环变水波 | `02:40.577–02:41.411`<br>帧：`3850 3858 3860 3862 3864 3870` | **听**：强声延续，没有完整换段<br>**看**：中心亮环由小到大。约 02:41.04–41.16 褐色与蓝水共存，靴子取代光线，涟漪继续朝外。 | 圆心隔很远，溶成两个互撞的圈 |
| 04 | `study_A` | 两代人的发丝 | `03:17.155–03:18.031`<br>帧：`4727 4732 4737 4740 4743 4748` | **听**：唱到眼睛前，声墙维持<br>**看**：男孩的蓝发后出现横掠的浅色发丝。约 03:17.45–17.90 紫发从相近斜线穿出，蓝天没断，脸的局部替换了旧身体。 | 两双眼等亮叠在一起，很难分清是谁 |
| 05 | `study_A` | 戒圈既是物件，也是取景框 | `03:34.464–03:36.883`<br>帧：`5142 5151 5164 5175 5184 5191 5194 5200` | **听**：长句中段仍有重击，约 03:36.2–36.5 连续攻击<br>**看**：脸失焦，戒圈清楚。暗底特写切到近乎铺满的蓝色边，缝内先见两人，约 03:36.51 完整环边框住背影。圈迅速缩小，暖街在后方显出。 | 陌生圆框旋进旋出，没有物件由来 |
| 06 | `study_A` | 雕像正脸化为背影 | `03:57.279–03:58.321`<br>帧：`5689 5694 5699 5703 5708 5714` | **听**：末句收音，分解键音接手<br>**看**：花冠雕像正面与渐亮的秋林退去，年轻背影在相同头部高度长出，约 03:57.9 周围已经接近白。 | 两个头错开像突然多出一个人 |
| 07 | `study_B` | 一粒字把画幅撑开 | `00:28.733–00:35.200`<br>帧：`431 440 474 482 500 503 524 528` | **听**：琴音渐疏，上升声到歌声<br>**看**：海景先收成小幅几何纹，接近黑时只剩字。00:33.33 中央产生横光，放射线先被小框截住，约 00:34.93 打开成宽幅，地球占据同一中心。 | 框、镜头、字同时乱飞 |
| 08 | `study_B` | 眨眼般换景，光留给眼睛 | `00:44.667–00:47.133`<br>帧：`670 673 674 675 684 698 700 707` | **听**：人声换句附近，气声与下一句跨光斑<br>**看**：约 00:44.87 树景只剩椭圆，下一帧已是海面。右上亮点向外散，约 00:46.53 接近浅白，左脸从亮处回来，右侧字后显。 | 全屏白后无方向地切换人物，字和眼睛一起争读 |
| 09 | `study_B` | 章节字处在光心 | `00:56.533–00:58.467`<br>帧：`848 853 856 861 867 871 873 877` | **听**：问归处的尾声，下一种声线即将进入<br>**看**：暗色旋涡形成小亮孔，白心里显出章节字，暖黄亮区扩到边外，彩色树景约 00:58.13 出来。 | 关键信息小到只能暂停读 |
| 10 | `study_B` | 同一次拥抱的两条入口 | `02:30.533–02:31.800`<br>帧：`2258 2261 2265 2267 2268 2270 2273 2277` | **听**：第一轮最后碎击转为远琴<br>**看**：蓝灰球体张开，外轮廓化成向中心收束的条带，旋成粉蓝，02:31.20 达高亮，人物在其后数帧显形。 | 把脸也跟着旋涡扭曲 |
| 11 | `study_B` | 从拥抱退回一张信纸 | `02:36.667–02:37.267`<br>帧：`2350 2352 2354 2355 2356 2359` | **听**：钢琴已接管，后面还有浪声<br>**看**：约 02:36.8 全幅先虚，02:37.000 出现独立彩点小卡，下一帧已是更小的暖图和大面积黑边。没有连续展示一整段等速缩小。 | 把每张素材都做匀速缩放，无法看出哪次离开当下 |
| 12 | `study_B` | 暗色数字球与彩色相拥 | `08:49.567–08:51.033`<br>帧：`7943 7949 7952 7955 7956 7957 7961 7965` | **听**：第三轮电子段末，约 08:50.8 碎拍收<br>**看**：带数字的黑球先向中心塌缩成黑色拉丝，中心字短时不动，粉蓝扫入，08:50.5 亮场才打开。相同拥抱从不同前景露出。 | 为了炫技把字也旋到读不出来 |
| 13 | `study_B` | 黑边先变成天气 | `09:14.967–09:16.833`<br>帧：`8324 8330 8337 8342 8346 8352` | **听**：独白结束，鸟声逐渐靠近<br>**看**：小幅线稿外的黑色先长出颗粒，约 09:15.90 边界消失。灰白变亮，樱树与街道逐步复色。 | 用全屏雪花盖掉上一句末字 |
| 14 | `study_C` | 从教室向下翻到桌面 | `00:15.515–00:17.267`<br>帧：`372 377 379 389 397 400 407 414` | **听**：主歌韵脚接下一句<br>**看**：保持头像和字母位置，蓝反相后转砖红。字与人一同下沉，线条和色斑占屏，新的伏案背影从上缘进入。 | 字独自浮在屏幕上，人物却从另一方向飞走 |
| 15 | `study_C` | 红线绕过回头的人 | `00:54.888–00:56.431`<br>帧：`1316 1320 1324 1328 1331 1334 1349 1353` | **听**：前句拖尾，下一短句强读<br>**看**：约 00:55.06 红线从上方扫入，头后绕弯、胸前绕出。约 00:55.47 背景先变红版画，人物随后换色，下一镜字才进。 | 全程一根线划过眼睛，空间前后关系消失 |
| 16 | `study_C` | 人物动作、字块和撕纸分拍 | `01:12.322–01:15.284`<br>帧：`1734 1741 1753 1764 1771 1789 1795 1805` | **听**：副歌起首元音、人名、下句接力<br>**看**：跑近后成剪纸人，背后红纸向外裂，人名沿弧补齐。身体弯下再扬起，左右小框从裂口出现，浅色纸面最后接管全屏。 | 每层同速缩放，字与头碰在一起 |
| 17 | `study_C` | 第一次撕的是版面，下一次撕的是画 | `01:17.703–01:19.329`<br>帧：`1863 1867 1871 1877 1889 1893 1897 1902` | **听**：句尾持续到暗室，短器乐空隙在后<br>**看**：书架双框横向退开，圆孔里出现双人，斜纸边横在其间。约 01:18.87 两条毛边分离，暗室的脸和纸从中间出现，边缘最后退出。 | 每次转场都撕，等真撕画时不再特别 |
| 18 | `study_C` | 放射纹长成牵手的底色 | `01:25.752–01:27.588`<br>帧：`2056 2067 2071 2073 2075 2086 2092 2100` | **听**：遗像后的长音，标题句前<br>**看**：黄色放射形先扩大吞掉灰街，原人缩成中心剪影，约 01:26.46 手从圆孔出现，暖色地面接上，再放人群横穿。 | 整帧黄闪，手还没看清就切到人群 |
| 19 | `study_C` | 开门的白与奔跑的白 | `01:33.844–01:35.429`<br>帧：`2250 2256 2262 2266 2267 2273 2281 2288` | **听**：第二副歌起唱到首个大重心<br>**看**：黑门缝已在，人物把门推亮。约 01:34.51 仍能见一个人，下一帧是两人的腿和雪点，接着才看清拉住的手与长方形亮门。 | 无来由加白闪，人物数目变了却无法理解 |
| 20 | `study_C` | 一秒十组画，最后只留一片纸 | `01:45.355–01:46.523`<br>帧：`2526 2530 2534 2538 2542 2548 2550 2554` | **听**：句尾与吉他填句交接<br>**看**：源帧 2526–2549 为十组漫画。两组各 4 帧，其后八组各 2 帧，边缘有环状模糊。2550 回单片纸，2554 回脸。 | 在两帧内放需要逐字读的新信息 |
| 21 | `study_C` | 甩到门把，硬接指尖 | `01:46.898–01:49.234`<br>帧：`2563 2565 2567 2571 2586 2587 2601 2619` | **听**：新长音开头，乐队仍在<br>**看**：横向模糊只在脸到手的移动里。手靠近把手时已经清楚。源帧 2586 仍是门把，2587 直接变成金色田野握住的手。 | 把后一刀也做成甩镜，触感被抹走 |
| 22 | `study_C` | 门口的七十一帧 | `01:49.318–01:52.612`<br>帧：`2621 2622 2635 2654 2687 2692 2693 2700` | **听**：元音延长、鼓组撤走、轻声起句<br>**看**：2621 还在明亮的手，2622 已回暗门。直到 2692 仍是同一构图，人脸从暗里逐渐可见，末端轻虚，2693 才跳到田野。 | 为凑约三秒复制一个没有表演的静帧 |
| 23 | `study_C` | 同一种画格从消失变成留下 | `02:01.705–02:09.129`<br>帧：`2918 2922 2926 2943 2996 3045 3093 3096` | **听**：回复尾音转拨弦，终句重新进入<br>**看**：约 02:01.83 先空纸，02:02.04 第一格加入。格子错开开口、变宽，纸面往上走。约 02:09.13 整页硬切空房。 | 格内都同时高速运动，目光无处停 |

---

<a id="montage-study-catalog"></a>
## 5. MV 与蒙太奇研究目录（montage.md 第一批 15 支 / 第二批 32 支复核与统计边界）

来源：`learning/montage.md` & `learning/sources.md`（全部为 `案例实证(Skill历史拉片)`，仅覆盖实际抽样与局部复听窗口，不推定全片逐帧验证）。

### 5.1 第一批 15 支参考片重点观察窗口

| 作品（可回查链接） | 片内时间窗 | 观察与取舍 |
| :--- | :--- | :--- |
| [水金地火木土天アーメン（《你的颜色》剧中歌歌词 PV）](https://www.youtube.com/watch?v=NdQxlIQAyJE&t=22s) | `22.105–23.857s；33.784–35.369s` | 竖屏右列先出现向左续，23.440s 落地屈膝后仍有收稳时间；33.784–35.369s 上下压暗中央大字承接意象。 |
| [in the pocket（Mr.Children ×《你的颜色》）](https://www.youtube.com/watch?v=ZGvDTx2rf80&t=110s) | `110.986–112.905s` | 同一跳跃在 112.863s 仍悬空，下一帧已转至侧脸；两版裁幅与入点不同。 |
| [デビルじゃないもん（DECO*27 × ピノキオピー feat. 初音ミク）](https://www.youtube.com/watch?v=lMEt3RdqB9Y&t=32s) | `32.700–36.900s` | 小格和印记先收住视野，再让双人特写铺满画面。 |
| [劣等上等（Giga feat. 鏡音リン・レン）](https://www.youtube.com/watch?v=oEkGC2HV7rc&t=27s) | `27–32s` | 字带借铁丝网斜线，同时保留读得清的停顿。 |
| [エゴロック · long ver.（すりぃ feat. 鏡音レン）](https://www.youtube.com/watch?v=zi7-jk4LdX0&t=35s) | `35.042–35.792s` | 两侧让开伸手动作，换景后约 4 帧字列落稳（不可将 4 帧定为通用入场时长）。 |
| [メズマライザー（サツキ feat. 初音ミク・重音テトSV）](https://www.youtube.com/watch?v=19y8YTbvri8&t=70s) | `70.625–73.917s` | 两侧人物保留，中间栏目逐次给题与答案，局部变化即可接拍。 |
| [バグ（25時、ナイトコードで。 × 鏡音レン）](https://www.youtube.com/watch?v=2Ii7UBMxWVw&t=49s) | `49–54s` | 密集构图在句间缩成小警示框，随后重建阅读层级。 |
| [Useless Angel（ナナヲアカリ · English ver.）](https://www.youtube.com/watch?v=omevssFXOoY&t=171s) | `171–175s` | 大标题横跨眉眼、小字角落回应（遮眼属特殊设计，普通译文须避开）。 |
| [ポジティブ☆ダンスタイム（キノシタ feat. 音街ウナ・鏡音リン）](https://www.youtube.com/watch?v=FT91CrPPAqc&t=188s) | `188.320–192.920s` | 两人退出、小字回中央、双人再入，先空出下一次齐唱位置。 |
| [ラグトレイン（稲葉曇 feat. 歌愛ユキ）](https://www.youtube.com/watch?v=UnIhRpIT7nc&t=155s) | `155–160s` | 形象逐个增加后一起睁眼，下方长句保持原位不动。 |
| [VORTEX（《时光代理人 第二季》片头曲 · MadeByBilibili）](https://www.youtube.com/watch?v=KUBqBkGrmso&t=54s) | `54.250–54.625s` | 手贴近镜头后切瞳孔，手臂再引向右上；先追视线再判速度。 |
| [GOTCHA! · Acacia（Pokémon × BUMP OF CHICKEN）](https://www.youtube.com/watch?v=BoZ0Zwab6Oc&t=106s) | `106.356–108.233s` | 亮场后先露弧线和框，再看清街边屏幕（观察原片共同形状）。 |
| [The Colors Within · Official Trailer（《你的颜色》英文预告）](https://www.youtube.com/watch?v=EgBRETgl6hY&t=69s) | `69.450–74.050s` | 颜色收束成小点，再由脚部近景开启新空间。 |
| [LilaS × 86（SawanoHiroyuki[nZk] · Honoka Takahashi）](https://www.youtube.com/watch?v=dfOsUNxc2Xg&t=183s) | `183.016–191.024s (188.689s 眉头收紧, 189.606s 嘴角扬起)` | 关键事件发生在微表情变化内部，而非外切密度。 |
| [Avid × 86（SawanoHiroyuki[nZk] · mizuki）](https://www.youtube.com/watch?v=YGOX7Tj0dMY&t=143s) | `143.685–154.028s` | 钢琴手→待举麦克风→歌手→回琴手，检视发声准备与乐句交接。 |

### 5.2 第二批 32 支参考片重点局部复核窗口

| 作品（可回查链接） | 复核时间/帧号 | 局部实证观察 |
| :--- | :--- | :--- |
| [IRIS OUT 片头 vs 同曲 MV](https://www.youtube.com/watch?v=ux3QETpLcPs&t=132s)（[对照链接](https://www.youtube.com/watch?v=LmZD-TU96q4&t=131s)） | `片头 133.342s / MV 132.174s；片尾 147.02s & 147.11s vs 同曲 145.94s` | 音轨对齐后离场近乎重合，前者保留两帧闭眼、后者躯干延动；片尾字卡成型时点对照。 |
| [《会心の一撃》](https://www.youtube.com/watch?v=83rjdAkLcLc&t=73s) | `74.233–75.133s (27 帧近黑，尾端不含)` | 27 帧近黑期间鼓与乐器继续推进（不可将黑场等同静音）。 |
| [JANE DOE](https://www.youtube.com/watch?v=qYcU41ew_BM&t=62s) | `第 1513 帧过黑` | 第 1513 帧过黑，下一帧即开始回画。 |
| [ED3](https://www.youtube.com/watch?v=HEwAiwttN10&t=51s) | `51.552s` | 51.552s 换至金色天空且声音减轻。 |
| [《オトノケ》](https://www.youtube.com/watch?v=oHC-sU1xBXo&t=146s) | `146–148s` | 观察文字、人群与鞋之间的视觉交接。 |
| [Into the Labyrinth 分栏版](https://www.youtube.com/watch?v=Y-WxdvCiT_c&t=216s) | `196s；216–218s` | 196s 列车结构；216–218s 眼睛被亮色盖住与动作恢复。 |
| [STUDY ME & 制作花絮](https://www.youtube.com/watch?v=Atvsg_zogxo&t=22s)（[对照链接](https://www.youtube.com/watch?v=Pa-bsONhIBI&t=85s)） | `22.708s vs 花絮 85.75s；48.5s / 64s / 86s / 165s / 200s` | 花絮坐姿对照（不沿用花絮音乐）；48.5s / 64s / 86s / 165s 四处采样点核笔画外沿，200s 暗底亮点查是否触碰笔画。 |
| [SPECIALZ](https://www.youtube.com/watch?v=5yb2N3pnztU&t=68s) | `68–75s；约 75.16s` | 手势引导视线，约 75.16s 蓝色眼睛突出。 |
| [秒針を噛む](https://www.youtube.com/watch?v=GJI4Gv7NbmE&t=166s) | `41s；166.23–173.34s；174.5s` | 166.23–173.34s 圆形器物旋转承接贝斯；41s 字在深灰黑下边、174.5s 进入纸面（测量位置须随字移动）。 |
| [唱](https://www.youtube.com/watch?v=pgXpM4l_MwI&t=54s) | `54–78s；124–126s` | 54–78s 背置文字与人物轮廓；124–126s 暗场金框和小字聚合（必读字另验停读）。 |

### 5.3 两批强画面变化与声音起音统计（反机械卡点实证）

- **第一批（15 支片）**：`1946` 次强画面变化中，约 **`43.53%`** 落于候选起音 ±60ms 内，循环错位基线均值为 **`44.51%`**。
- **第二批（32 支片）**：`5573` 个强画面变化中，`2713` 个落于候选起音 ±60ms 内（合并约 **`48.68%`** vs 循环错位参照 **`43.15%`**），其中 `12` 支低于各自错位均值。
- **方法论结论**：强画面变化包含闪白与运动，候选起音包含伴奏，该统计不能确定哪些帧是真实动作接触帧，亦不足以设定自动吸附阈值或为作品打分，必须以实际乐句与动作原速复听为准。

---

<a id="published-literature-and-interviews"></a>
## 6. 专业资料与核心原访谈注册表（Published Literature & Interviews）

*证据类型：全部标为 `专业资料(公开文献/访谈)`，严禁与本机视频拉片混淆*

| 编号 | 文献 / 访谈 / 国际标准 | 核心贡献议题 |
| :--- | :--- | :--- |
| `LIT_WELLS_AFTERSUN` | [Charlotte Wells — Aftersun Interview (The Playlist, 2022-10-21, Page 1 & 2)](https://theplaylist.net/director-charlotte-wells-on-aftersun-and-the-accumulation-artifacts-of-memory-nyff-20221021/) | 独处线索孤立核查；先立温暖再承悲痛；MiniDV 记忆载体与镜面距离；延迟重释；忍痛删减防晒霜爱镜保节奏 |
| `LIT_ROGERS_EEAAO` | [Paul Rogers — Art of the Cut: Everything Everywhere All at Once (Frame.io, 2022-04-13)](https://blog.frame.io/2022/04/13/art-of-the-cut-everything-everywhere-all-at-once/) | 第一幕共情决定第三幕泪点；高密度混剪中的情感锚点与倾听表演；先立规则再破边界与锁画前声音草案；删去无法兑现承诺的支线 |
| `LIT_WELLS_ROGERS` | [Charlotte Wells《晒后假日》& Paul Rogers《瞬息全宇宙》导演/剪辑方法论双访谈索引](https://blog.frame.io/2022/04/13/art-of-the-cut-everything-everywhere-all-at-once/)（关联 `LIT_WELLS_AFTERSUN` + `LIT_ROGERS_EEAAO`） | 前段温暖/共情债为后段真相与泪点赋权；锚定观众离开时带走的体验目标；控制变量试映与果断舍弃心爱镜头 |
| `LIT_MURCH_BLINK` | [Walter Murch — In the Blink of an Eye (2nd ed., 2001) & Cutting from the Heart (MovieMaker, 1998-12-04 全文访谈)](https://www.moviemaker.com/walter-murch-cutting-from-the-heart-3217/) | 剪辑六法则（情感51%/故事23%/节奏10%/视线7%/2D 5%/3D 4%）；眨眼断句；听者反打时机与对话重叠（L-Cut）；《英国病人》梦中闹钟 J-Cut；前序表演决定空景时长与大屏 look-into vs 小屏 look-at |
| `LIT_TAMANO_MONOTYPE` | [玉野ハヅキ — 歌詞を映像で表現！リリック演出推しフォント (Monotype 公式note, 2022-10-04)](https://note.com/monotype_japan/n/nb69a95c42408) | 筑紫Aオールド明朝/Q明朝/明朝同家族混排；UD角ゴ_コンデンス 60/70/80 抜け感与舞台避人；全屏抢眼反致印象稀释；静音亦能感知文字韵律 |
| `LIT_UDON_MORISAWA` | [UDON — わたしの“推し”フォント 第10回 (モリサワ note編集部, 2021-06-23)](https://note.morisawa.co.jp/n/nbfcb2c54ec9e) | PayPay TVCM 不动低优先级字以导引视线；A1明朝/リュウミン/解ミン 宙选字；功能テロップ vs 艺术リリックビデオ分界；多候选实景对比选字 |
| `LIT_TAMANO_UDON` | [玉野ハヅキ（Monotype Japan）& UDON（Morisawa）日系动态字体与歌词排版双访谈索引](https://note.com/monotype_japan/n/nb69a95c42408)（关联 `LIT_TAMANO_MONOTYPE` + `LIT_UDON_MORISAWA`） | 单句语义重心与同家族主次字重分工；静止次要文字以导引视线（PayPay TVCM）；舞台避让人物与世界观字/功能字幕严格分界 |
| `LIT_HENIGHAN_PURDY` | [Craig Henighan & Jill Purdy — Crafting Caught Stealing's Hard-Hitting Sound (A Sound Effect, 2025-10-01)](https://www.asoundeffect.com/caught-stealing-sound-design/) | 车祸闪回声层倒推抽层递进；枪战/击球频段分工与房间IR空间感；追逐戏先删杂音服从音乐律动；高潮后切换海浪风鸟声动态静默反差 |
| `LIT_MURCH_HENIGHAN` | [Walter Murch（MovieMaker 1998）& Craig Henighan / Jill Purdy（A Sound Effect 2025）声画桥接与分层混音双访谈索引](https://www.asoundeffect.com/caught-stealing-sound-design/)（关联 `LIT_MURCH_BLINK` + `LIT_HENIGHAN_PURDY`） | J-Cut 梦中闹钟声画潜入与 L-Cut 听者重叠；重复记忆倒推抽层递进与频段错位分工；先删杂音服务音乐律动与动态静默留白 |
| `LIT_PLUVIA_AMVJAPAN` | [Pluvia — 「Pluvia」さんにインタビューしてみた！AMV-JAPAN 第7回定例VoiceChatより (AMV JAPAN, 2022-05-06)](https://amv-japan.org/column/interview-pluvia) | 核心灵感高光先落时间轴再补衔接；视频 MAD 选镜审美同样高门槛；AE 制作实践与“服务原作而非纯炫 3D/特效”审美红线 |
| `LIT_TSUNA_AMVJAPAN` | [津名（Tsuna）— 「津名」さんにインタビューしてみた！AMV-JAPAN 第4回定例VoiceChat会より (AMV JAPAN, 2021-05-31)](https://amv-japan.org/column/post-37274) | 长镜留白“间（間）”与强音画同步（音ハメ）两极对等美学；大型串烧中 BPM、声音指向与呼吸间的顺畅串联；保护剧情总集编因果闭环与反套路选曲 |
| `LIT_MIZUGOROU_VOL1` | [mizugorou_753 — 「歌詞シンクロ論Vol.１」(AMV JAPAN, 2018-03-27；仅全文通读 Vol.1，未获取 Vol.2/Vol.3)](https://amv-japan.org/column/sinkurovol1) | 歌词同步三阶体系（ストレート直译 / メタファー隐喻 / アンチ反语）；拆句聚焦核心关键词而非逐字图解；反语铺垫（布石）打破长篇审美疲劳 |
| `LIT_SMITH_ATOCC` | Tim J. Smith (2012) AToCC & Smith & Henderson (2008) Edit Blindness | 剪辑盲视；跳视抑制（saccadic masking）；视觉索引与存在恒常性 |
| `LIT_FURY_ROAD_EYETRACE` | George Miller & Margaret Sixel — Mad Max: Fury Road Center-Framed Eye-Trace (Vashi Nedomansky, 2015) | 高速连切准星居中构图（约 2700 镜零搜寻眼动）；以清晰动势视线流取代晃镜混沌剪辑 |
| `LIT_NOODLE_DONGCHANG` | Noodle (2021) 'Smoother animation ≠ Better animation' & Dong Chang 涂抹帧与 24fps 有限动画作画解析 | 24fps 1コマ/2コマ/3コマ 拍律与溜めと詰め蓄势；单帧涂抹（Smear）与 1–2 帧冲击帧（Impact Frames）；60fps AI 补帧（RIFE/DAIN/Optical Flow）四大毁画机制 |
| `LIT_ANNO_MATISSE_EB` | Hideaki Anno《新世纪福音战士》Fontworks Matisse EB 极简标题卡与硬派テロップ设计史研究（Fonts In Use / Anime News Network） | Fontworks Matisse EB 高反差极粗明朝结构性字卡；冈本喜八硬派テロップ美学与极端节奏两极（单帧闪卡 ↔ 长静止镜） |
| `LIT_CHION_ACOUSMATIC` | Michel Chion — Audio-Vision: Sound on Screen（电影声音理论：离画声与主观听点） | 离画声（Acousmatic Sound）隐匿声源与视觉揭晓（De-acousmatization）；主观听点（Point of Audition）滤镜与心理空间定位 |
| `LIT_HURON_CUTTING_MORTON` | David Huron (2006) ITPRA / James Cutting (2021) 1/f ASL / Morton et al. (1976) P-center | 反差效价与蓄力张力；1/f 粉红噪声镜长抗习惯化；元音感知中心 P-center |
| `LIT_STANDARDS_W3C_NETFLIX_ITU` | [W3C (Compositing-1 / JLReq / WCAG 2.1) · Unicode UAX #50 · Netflix TTSG · ITU-R (BS.1770-4 / BT.709 / BT.2100 / BT.1702) · EBU R128 · ATSC A/85 · FFmpeg & Aegisub Official Docs](https://www.w3.org/TR/compositing-1/) | 混合模式公式；日文竖排、UAX #50 与禁则；WCAG 0.04045 对比度与 ≤3Hz 光敏安全；CPS 读速与行字数约束；-14/-23/-24 LUFS 与 -1.0 dBTP；FFmpeg & ASS 官方语法 |
