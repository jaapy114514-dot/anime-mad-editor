# 跨软件与程序化技术实现手册（Technical Implementation Guide）

移植示范动作前，按[项目计时与返修对照](motion_prompt.md)把起势、触点、读稳和退出换算到本片的实际音轨与帧率。查 `python scripts/motion_prompt.py --craft transition_verb --full` 比较硬切、遮挡、甩镜与交叉溶解。保留原始工程参数，示范不触发自动加效。

> **所属知识库**：Anime MAD Editor 1.8.5 开放跨 AI 深度工艺知识库（`references/kb_deep/`）  
> **核心定位**：面向导演、剪辑师与跨平台 AI Agent 的可验证工程操作手册，涵盖 Skill 内置 Python 工具链、多层叠画合成数学、24fps 原画拍律与 2.5D 静止画摄影、日系/双语字幕与 Aegisub ASS、声音设计与响度母带，以及已按官方文档核验的 FFmpeg 滤镜配方。  
> **反模板与诚实边界声明（Anti-Template & Epistemic Contract）**：
> 1. **有条件参考起点（Conditional Starting Points）**：本手册中出现的全部帧数、毫秒、不透明度百分比、像素尺寸、分贝（dB）与 LUFS 数值均为**有条件参考起点**，绝非放之四海皆准的硬性模板；实际创作必须结合当前片源亮度、原画拍律（1コマ/2コマ/3コマ）、曲速编曲与委托目标做原速实听实看校准。
> 2. **默认安全底线（默认全关闭）**：`ai_image_generation = false`（禁用 AI 生图）、`ai_frame_interpolation = false`（禁用 AI 补帧）、`auto_quality_enhancement = false`（禁用自动画质增强）、`extra_atmosphere_glow = false`（禁用额外氛围光效）。仅在委托人明确授权对应区间与方式后才局部启用并保留前后对比。
> RC5 校核范围见根目录变更记录。FFmpeg 9.1 合成信号验证只能检验给定样例的时长、像素和解析，不证明任意输入或剪辑效果。工程软件按文档和坐标推导核对。先用授权短片重测真实素材、帧率和色彩管理。

---

## 目录

1. [Skill 内置 Python 工具链实战](#tools)
2. [多层叠画与合成工程](#compositing)
3. [动效曲线、24fps 原画拍律与 2.5D 静止画摄影](#motion-timing)
4. [字幕排版、Aegisub ASS 与 360px / 4:2:0 / WCAG 工程守则](#sec4-subtitles-ass-wcag)
5. [声音设计、J/L-Cut、分轨混音与响度母带](#sound)
6. [已核验 FFmpeg 滤镜配方集](#ffmpeg)
7. [反模板自检清单](#review)
8. [转场型叠化与四个试剪切口](#dissolve)

---

<a id="tools"></a>
## 1. Skill 内置 Python 工具链实战

命令从 Skill 根目录运行，使用 Python 3.10+。本地文档、手法和动效查询只需 Python 标准库。实际媒体处理再按脚本核对 FFmpeg 和[依赖清单](../../requirements.txt)。执行任意媒体读写命令前必须确认已获对应授权，且不在剪辑过程中擅自下载权重或安装第三方包。

### 1.1 强制通读与知识库校验（`scripts/read_all.py` & `scripts/director_craft.py`）

- **逐页通读本地指南与案例**（`scripts/read_all.py`，已核验参数：`--list`、`--page N`、`--chars 200..12000` [默认 `3600`]；按需深库分页开关 `--deep-only` 与 `--include-deep`，默认仅列[核心必读层](../../SKILL.md#reading)，以当前清单为准）：
  ```sh
  python scripts/read_all.py --check-structure   # 仅验证包内结构
  python scripts/read_all.py --list
  python scripts/read_all.py --page 1 --chars 3600
  python scripts/read_all.py --deep-only --list   # 按需分页查阅 references/kb_deep/
  ```
- **导演闭环 11 个已核验子命令**（`scripts/director_craft.py`）：
  `read-craft` | `check-kb` | `recommend` | `plan` | `review` | `revise` | `query-refs` | `stage-lesson` | `bind-drums` | `rehearse` | `restore`

  ```sh
  # 1. 校验本次阅读声明与访谈笔记（wells_1 / wells_2 / tamano / rogers / murch）
  python scripts/director_craft.py check-kb --brief project_brief.json

  # 2. 按音乐/画面特征召回候选手法组合，并逐条复核禁忌
  python scripts/director_craft.py recommend --brief project_brief.json
  python scripts/director_craft.py read-craft --ids color_temperature_lighting_arc memory_plane_handoff
  python scripts/director_craft.py read-craft --ids transition_verb --dims 07 15 25

  # 3. 剪前生成 9 项导演方案（仅当用户显式授权自主推进时附加 --authority autonomous_authorized）
  python scripts/director_craft.py plan --brief project_brief.json --out director_plan.json --out-md director_plan.md

  # 4. 显式绑定用户指定的鼓点硬切边界（0-based 输出帧；返回码为 0 才交下一步）
  python scripts/director_craft.py bind-drums --timeline edit.json --frames 12 24 36 --out drum-decisions.json

  # 5. 初剪后执行 11 项审美自审（禁用单一总分：single_aesthetic_score 永远为 null）
  python scripts/director_craft.py review --timeline timeline.json --out review.json

  # 6. 可逆局部试剪与回滚（不改原文件，输出至新目录）
  python scripts/director_craft.py rehearse --timeline timeline.json --video footage.mp4 --audio score.wav --music-analysis music.json --lyrics lyrics.json --decisions instructions.json --width 1280 --height 720 --out take-01
  python scripts/director_craft.py restore --record take-01/decision.json --out restored-01

  # 7. 按需检索历史案例精确时间码 & 隔离沉淀未验证候选经验（严禁自动覆盖现役 Skill）
  python scripts/director_craft.py query-refs --work-id M1 --query 叠画
  python scripts/director_craft.py stage-lesson --store project_dir/candidate_lessons.json --lesson new_lesson.json
  ```

**导演方案输入与输出对照**。以下按 `scripts/director_craft.py` 定义排列。第 1 至 8 栏用同名 `brief.director_overrides` 文本覆盖。第 9 栏必须传列表到 `brief.director_overrides.intentional_negative_space_slots` 或简报顶层同名字段，输出位置才是 `sections.intentional_negative_space_and_rationale.slots`。写进方案不会自动锁剪点，另用 `--keep-ranges` 并检查生成时间线。

|栏|sections 输出键|检查内容|
|---|---|---|
|1|`core_concept`|一句可复述的核心想法|
|2|`opening_hook_design`|首镜让人认出什么|
|3|`emotion_curve_and_narrative_structure`|铺垫、转折与情绪选择|
|4|`music_sections_and_in_shot_beats`|声部、乐句与镜内重音|
|5|`visual_key_and_color_language`|光色与环境变化|
|6|`camera_motion_and_gaze_continuity`|动势和视线|
|7|`creative_subtitles_and_kinetic_typography`|必读内容、字区与停读|
|8|`motif_callbacks_and_ending_design`|意象重访时什么变了|
|9|`intentional_negative_space_and_rationale`|留白位置与理由，允许空列表|


### 1.2 双层叠画包络生成器（`scripts/overlay_envelope.py`）

`scripts/overlay_envelope.py` 基于零基局部输出帧与 Smoothstep S 曲线 $w(t) = w_0 + (w_1 - w_0)\cdot(3t^2 - 2t^3)$（键外保持端值）规划双层叠画权重表，并以独占模式 `'x'` 写出 `frame,a_weight,b_weight` CSV（防误覆盖已有文件）。

| 模式 (`--mode`) | 对应手法 | 源码强制校验的数学不变量 | 典型试排起手命令（有条件参考起点） | `mix_frame(..., protect_a=)` 支持情况 |
| :--- | :--- | :--- | :--- | :--- |
| **`echo`** | `#19 one_fixed_plane`（`A → A+淡B → A`） | 首键 `weights[0] == 0`，尾键 `weights[-1] == 0`，峰值 `0 < max(weights) < 0.5` | `python scripts/overlay_envelope.py --mode echo --frames 60 --keys 10:0 23:0.20 34:0.20 49:0 --out echo_weights.csv` | **仅 `echo` 模式支持！** 传入 `H×W uint8` 遮罩（`255` = 100% 保护主层 A 的眼/手，`0` = 正常混合） |
| **`handoff`** | `#27 memory_plane_handoff`（`A → A+B → B`） | 首键必须 `weights[0] == 0`（纯 A 起步），尾键 `weights[-1] == 1`（纯 B 终局），单调非递减，至少 1 帧重叠（`0 < w < 1`） | `python scripts/overlay_envelope.py --mode handoff --frames 60 --keys 0:0 12:0 26:0.3 42:1 --out handoff_weights.csv` | **不支持**（源码显式抛出 `ValueError`；需局部渐变进入请在 AE/Fusion/FFmpeg 使用时变遮罩） |
| **`resolve`** | `#28 memory_resolve_face`（`多碎片A → B可辨+A残影 → 净脸B`） | 首键允许 `0 <= weights[0] < 1`（可从已重叠态起步），尾键 `weights[-1] == 1`（B 约定为最终独留目标脸），单调非递减，至少 1 帧重叠 | `python scripts/overlay_envelope.py --mode resolve --frames 45 --keys 0:0.2 16:0.8 30:1 --out resolve_weights.csv` | **不支持**（源码显式抛出 `ValueError`；需提前释放眼区请在 AE/Fusion 对碎片层 A 施加羽化反向遮罩） |

> **Python 试合成注意**：`mix_frame(a, b, weight, mode=..., protect_a=...)` 仅用于已授权同色域 SDR `H×W×3 uint8` RGB 帧预览，不修改音频或字幕，不执行自动正式渲染。

### 1.3 分析、剪辑、字幕与工程交换主干命令

- **音频与分镜分析（`scripts/analyze.py`）**：
  ```sh
  python scripts/analyze.py music song.flac --out song --start 24 --end 100 --timeline-fps 24 --approved music --requirements none
  python scripts/analyze.py shots film.mkv --out film --start 1780 --end 1920 --approved shots --requirements none
  ```
- **五案提案、保护区间、局部返修与渲染（`scripts/editor.py`）**：
  ```sh
  python scripts/editor.py check-gpu --out gpu-check
  # --plans 支持 A B C D E 子集；--keep-ranges 保护完整动作/表情不被内部切碎；新计划默认 --cadence preserve；可选 --no-render / --preview-proxy / --bounded-memory
  python scripts/editor.py propose --music-analysis song/analysis.json --shots-analysis film/analysis.json --video film.mkv --audio song.flac --start 83 --end 98 --plans A B C D E --keep-ranges keep.json --out cut --approved edit
  python scripts/editor.py revise --music-analysis song/analysis.json --shots-analysis film/analysis.json --video film.mkv --audio song.flac --timeline cut/plan-A.json --revise-range 88-91 --story-plan A --rhythm-plan B --subtitle-plan C --out retake --approved edit
  # 仅在明确授权原声时加 --source-audio mix 或 center；仅在明确授权光效时加 --lighting-fx
  python scripts/editor.py render --music-analysis song/analysis.json --shots-analysis film/analysis.json --video film.mkv --audio song.flac --timeline cut/plan-C.json --out final --lyrics cues.json --approved edit
  ```
- **原片字幕核查与剥离（`scripts/subtitles.py`）**：
  ```sh
  python scripts/subtitles.py check movie.mkv --lang zh --approved check
  # 仅当客户确认移除全部独立字幕轨（含强制字幕）时执行；不重编码音视频，不修改原件与外挂
  python scripts/subtitles.py strip movie.mkv --out edit-no-tracks.mkv --lang zh --approved strip
  ```
- **歌词排版与局部对比度诊断（`scripts/lyrics_cli.py`）**：
  ```sh
  python scripts/lyrics_cli.py check-fonts
  # 局部可读性诊断默认关闭；--local-contrast-full-scan 会自动启用诊断（默认每句帧预算 --local-contrast-max-frames 240）
  python scripts/lyrics_cli.py design --lyrics cues.json --music-analysis song/analysis.json --video film.mkv --audio song.flac --timeline cut/plan-C.json --out type --approved lyrics --local-contrast-full-scan --local-contrast-max-frames 240
  ```
  *冲突红线*：指定 `bottom_cinema`、`bottom_center`、`lower_left` 或 `lower_right` 时**不可同时传入 `--reserve-bottom`**。
- **本地审片台与 Blender 单轨硬切回链（`scripts/preview_server.py` & `scripts/blender_conform.py`）**：
  ```sh
  python scripts/preview_server.py --dir cut --self-test
  # 仅接收单视频轨单音乐轨纯硬切 FCP7 XML；遇到多层、变速、过渡或桥接音轨会拒绝导入
  blender -b --factory-startup --disable-autoexec --python-exit-code 1 --python scripts/blender_conform.py -- --xml edit.xml --video plate.mp4 --music song.wav --out new-vse
  ```

---

<a id="compositing"></a>
## 2. 多层叠画与合成工程

### 2.1 W3C 混合模式精确数学与 2D 赛璐璐表现

依据 **W3C Compositing and Blending Level 1**（`https://www.w3.org/TR/compositing-1/`）及 Adobe After Effects 官方文档（`https://helpx.adobe.com/after-effects/using/blending-modes.html`），设归一化颜色通道值 $C_b$（底图）、$C_s$（源/顶图）$\in [0.0, 1.0]$：

| 混合模式 | 精确数学公式 | 对 2D 动画画面与墨线的影响 | 典型适用场景（有条件起点） |
| :--- | :--- | :--- | :--- |
| **Normal (`source-over`)** | 预乘输出 $c_o = \alpha_o C_o = C_s\alpha_s + C_b\alpha_b(1-\alpha_s)$，合成透明度 $\alpha_o = \alpha_s + \alpha_b(1-\alpha_s)$（非预乘颜色 $C_o = c_o/\alpha_o$）；不透明底（$\alpha_b=1$）时化简为 $C_o = \alpha_s C_s + (1-\alpha_s)C_b$ | 无差别线性平均；$\alpha_s \approx 0.5$ 时把黑线与亮面全部折中为中灰 | 干净抠像合成、极短交叉淡化、低权重（12%–32%）+ 眼手保护遮罩的 `#19` |
| **Screen（滤色）** | $1 - (1-C_b)(1-C_s) = C_b + C_s - C_b C_s$ | 纯黑（0）完全透明；亮部温和提亮且比 Add 更不易硬截白 | 暗部/车窗上的记忆轻叠画（`#19`）、星尘/火光叠加、阈值隔离后的柔光晕 |
| **Add / Linear Dodge（相加）** | 8/16-bit：$\min(1, C_b + C_s)$；32-bit 浮点：$C_b + C_s$ | 线性光量叠加；SDR 8/16-bit 下极快顶满 1.0 产生死白硬切 | 透过光（透過光）核心亮点、极短 1–3 帧冲击火光（须控低不透明度或高光遮罩） |
| **Multiply（正片叠底）** | $C_b \times C_s$ | 纯白（1）完全透明；纯黑墨线（0）恒保纯黑，绝不泛白 | 纸张纹理、扫描线稿、暗影氛围融入、白底回忆剪影叠加 |
| **Overlay（叠加）** | $\text{HardLight}(C_s, C_b)$：若 $C_b \le 0.5$ 为 $2C_b C_s$，否则 $1 - 2(1-C_b)(1-C_s)$ | 由**底图**主导对比度拉升；暗部更暗、亮部更亮，易压死赛璐璐阴影与切白高光 | 居中 50% 灰胶片颗粒、低权重（15%–35%）戏剧反差增强 |
| **Soft Light（柔光）** | 若 $C_s \le 0.5$：$C_b - (1-2C_s)C_b(1-C_b)$；若 $C_s > 0.5$：$C_b + (2C_s-1)(D(C_b)-C_b)$，其中 $D(C_b)=((16C_b-12)C_b+4)C_b\ (C_b\le 0.25)$ 或 $\sqrt{C_b}$ | 由**顶图**主导的柔和漫射光调，避免硬裁断，保住赛璐璐平涂过渡 | 温和气氛叠画、色调融合、柔化主次交接过渡 |
| **Lighten / Darken** | $\max(C_b, C_s)$ / $\min(C_b, C_s)$ | 按通道逐像素取最亮/最暗（交叉色通道时可能轻微色偏） | 将亮景记忆严格限定在暗剪影内部（Lighten）或保留深色轮廓线（Darken） |

### 2.2 为什么 50/50 Normal 叠画必定把动画黑线变泥灰？

2D 动画依赖清晰的“纯黑/深色细墨线（$C \approx 0.0\text{–}0.15$）+ 平涂阴影 + 明亮赛璐璐高光（$C \approx 0.85\text{–}1.0$）”层级。当两层以 50/50 Normal 线性混合（$\alpha_s = 0.5$）：
- 黑线（$0.0$）叠在亮高光（$0.95$）上：$0.5(0.0) + 0.5(0.95) = 0.475$（**泥泞中灰**，轮廓分离度腰斩）；
- 暗阴影（$0.10$）叠在亮底（$0.90$）上：$0.5(0.10) + 0.5(0.90) = 0.50$（**全局动态范围向中灰塌缩**）；
- **工程对策**：① 在 `#19 one_fixed_plane` 中把副层限制在主层暗部/窗区，优先压低副层黑位后用 `Screen` 或带保护遮罩的低权重（`< 0.35`）混合；② 在 `#27 memory_plane_handoff` 中采用**非对称 Smoothstep 包络快速掠过 `0.45–0.65` 灰区**（如先稳于 `0.25–0.35` 共存让观众认出新主体，再用 10–16 帧干脆越过 `0.50` 拉满至 `1.0`）；③ 始终坚持**“单层对照优先”**——若关掉副层更干净有力，直接删除叠画。

### 2.3 Straight vs Premultiplied Alpha（根除发丝与指尖黑白毛边）

- **Straight（直通/未预乘）Alpha**：RGB 通道保存未乘透明度的纯净色彩，Alpha 单独控制透明。**推荐作为 AE/Fusion/中间母版（ProRes 4444 RGB+Alpha / PNG 序列）的默认交换规范**，缩放或模糊时不会把黑/白背景色渗入发丝边缘。
- **Premultiplied（预乘）Alpha**：RGB 已预先乘以底色（通常为黑：$C_{pre} = C \cdot \alpha$）。若将 Premultiplied-Black 素材误判为 Straight，二次相乘会产生污浊黑圈（$\alpha^2$）；反之将 Straight 误判为 Premultiplied 则在边缘炸出刺眼白边。
- **修复步骤**：After Effects 中右键素材 → `Interpret Footage > Main > Alpha` 手动对齐 `Straight - Unmatted` 或 `Premultiplied - Matted With Color`；DaVinci Resolve Fusion 中在色彩/缩放操作前后用 `AlphaDivide` → 调色/变形 → `AlphaMultiply` 包裹预乘边缘。

### 2.4 遮罩隔离与眼/手保护工程（Luma / Alpha Matte / Roto Brush 3.0）

- **Alpha Matte vs Luma Matte**：After Effects 现代版本支持 Timeline 直接 Pick-Whip 任意层作为 Track Matte（无须死板相邻堆叠），在线切换 Alpha/Luma 与 Invert；Alpha Matte 适合矢量/抠像透明通道，Luma Matte 适合借高反差黑白水墨/高光直接驱动透明。
- **手动 Bézier / Polygon 抠像 vs Roto Brush 3.0**：AI 辅助的 **Roto Brush 3.0**（AE Layer 面板涂抹、逐帧传播、微调 `Shift Edge`/`Feather`/`Reduce Chatter` 后务必点击 **Freeze** 缓存）大幅提速常规轮廓隔离；但在动画 2コマ/3コマ 抽帧、大幅动作残影（*Obake*）或与背景同色平涂处 AI 易边缘抖动，精细发丝与镜头级合成仍应配合手工 Bézier / Fusion `Polygon` 逐原画帧（Hold 关键帧对齐原画跳变帧）修边。
- **眼/手羽化保护遮罩**：叠画时绝不可让两张等亮人脸正撞出“四只眼”。在副层 B 上围绕主层眼睛、表情中心与关键手部绘制反向大羽化遮罩（AE Mask `Subtract` + Feather 起点 50–120px@1080p；Fusion `Polygon` 接入 `Merge` 蓝色 `Effect Mask` 勾选 `Invert` + `Soft Edge`；或在 `overlay_envelope.py --mode echo` 中传入 `protect_a` 遮罩）。
- **证据诚实原则**：观察已压缩的参考成品 MAD（如 M1/M3）时，**绝不可仅凭画面反推原作者工程内的精确混合模式、轨道数或个位数透明度**；仅记录肉眼可复核的先后秩序与主次留存，再结合上述光学原理独立搭建本地工程。

---

<a id="motion-timing"></a>
## 3. 动效曲线、24fps 原画拍律与 2.5D 静止画摄影

### 3.1 After Effects Speed Graph vs Value Graph 与非插件动势曲线

| 图表类型（`Shift + F3` 开关 Graph Editor 面板；底部图标或右键菜单切换 Speed / Value Graph） | 纵轴物理含义 | 核心优势 | 适用场景（有条件起点） |
| :--- | :--- | :--- | :--- |
| **Speed Graph（速度曲线）** | 瞬时速率（px/s、deg/s；归零即静止） | 调节统一 `Position`（X/Y 联动）的节奏惯性而**不改变空间运动轨迹** | 甩镜（Whip-Pan）、缩放冲击（Zoom Hit）、乐拍节奏推拉 |
| **Value Graph（值曲线）** | 属性真实数值（斜率 = 速度） | 直接可视化并手拉超过目标值的**物理过冲/回弹（Overshoot）**（Position 需先 `Separate Dimensions`） | 弹性文字弹出、撞击回弹衰减、精准 1D 透明度/缩放曲线 |

- **非插件 Whip-Pan / Zoom-Hit 工程配方**：
  1. 在变换前先挂载 **`Motion Tile`**，扩大 `Output Width`/`Height`（起点 `200%–300%`）并勾选 **`Mirror Edges`** 防止高速甩动撕出黑边。
2. 可用 `Transform` 控制位移与快门。`F9` 会把所选帧的速度设为零。需要掠过切口时只缓动远端，切口两侧在 Speed Graph 手动设非零速度，或把最快运动置于两镜的重叠把手内，再裁出相同方向和相近位移的相邻帧。比较无模糊与轻模糊版，若糊掉眼神或墨线就减弱。参见 [Adobe 速度控制](https://helpx.adobe.com/after-effects/desktop/animate-in-after-effects/speed-between-keyframes/speed.html)。
  3. 撞击回弹可用指数衰减表达式（有条件起点，视景别调小振幅）：
     ```javascript
     freq = 8.0; amp = 35; decay = 5.0;
     t = time - effect("Impact_Sec")("Slider");
     if (t > 0) { value + (wiggle(freq, amp) - value) * Math.exp(-decay * t); } else { value; }
     ```
  4. 其他已核验常用 AE 表达式：`linear(t, tMin, tMax, v1, v2)`、`ease(t, tMin, tMax, v1, v2)`、`easeIn()`、`easeOut()`、`thisComp.layer("Leader").transform.position.valueAtTime(time - 0.15)`。

### 3.2 24fps 动画原画拍律保护（为什么禁止默认开启 Optical Flow / RIFE）

以 24 fps 为例，一拍一、二、三分别表示一张画保持 1、2、3 帧。整秒都采用同一拍法时分别是 24、12、8 次曝光组，未必是不同原画。不同图层可混排。先查源帧率、重复帧、单帧重音与拍律，再决定变速。24000/1001 与 24 不应混作同一时钟。

- **Optical Flow / RIFE / DAIN 60fps 补帧的四大已知破坏**：① 把刻意编排的 2s/3s 蓄势停顿（溜め）线性平均化，动作轻飘无重量；② 把无解剖学像素对应关系的单帧残影（Smear）融化成扭曲多肢鬼影；③ 把 1 帧高对比冲击帧糊成迟钝半透明叠化，彻底杀掉打击脆度；④ 引发赛璐璐细墨线逐帧抖动与“肥皂剧感”。
- **各软件保拍律正确做法**：
  - **Skill 引擎**：默认 `ai_frame_interpolation = false`，新计划默认 `--cadence preserve`（压缩变速时不拉长单帧冲击重音，并通过 `effects.evaluate_ramp_cadence` 监控漏画与单帧拉长）。
  - **Resolve**。默认映射下 Windows 用 `Ctrl+R`，macOS 用 `Cmd+R` 切换 Retime Controls。按版本找 Retime Curve 或速度曲线编辑器，用速度点控制变速，Inspector 里的 Retime Process 可试 Nearest。检查漏画和重复帧。旧版入口参见 [Blackmagic 剪辑手册](https://documents.blackmagicdesign.com/UserManuals/DaVinci-Resolve-15-Advanced-Editing.pdf#page=142)。
  - **After Effects**。Time Remapping 时检查帧混合开关。`Ctrl+Alt+H` 或 `Cmd+Option+H` 切换 Hold / Auto Bézier，确认最终关键帧类型。`posterizeTime(12)` 只限制该表达式的采样，不会自动识别混合拍律。参见 [Adobe 快捷键](https://helpx.adobe.com/after-effects/desktop/get-started/keyboard-shortcuts/keyboard-shortcuts-reference.html)。
  - **Premiere**。默认 `R` 选择 Rate Stretch，变速后检查 Time Interpolation 是否为 Frame Sampling，并逐帧复查重音。参见 [Adobe Rate Stretch](https://helpx.adobe.com/premiere/desktop/edit-projects/change-clip-speed/change-clip-speed-and-duration-using-the-rate-stretch-tool.html)。

### 3.3 2.5D 静止画 MAD（Manga / Still MAD）双空物体摄影机绑定

1. **图层分层与补绘（PS / CSP）**：将静态漫画格或插画拆分为前景（FG）、中景主角（MG）、背景（BG），并对角色身后遮挡区进行**补绘（Inpainting）**，导出分层 PSD 或 Straight Alpha PNG。
2. **AE 3D 双空物体绑定（Two-Null Rig，防 Double-Transform 双重变换）**：全图层开 3D 开关 → 新建 Two-Node Camera（起点 35mm/50mm）与两个 3D Null（`CAM_Target_CTRL` 与 `CAM_Master_CTRL`）。**严禁同时把 Camera 设为 `CAM_Target_CTRL` 的子层又把 `Point of Interest` Pick-Whip 至 `CAM_Target_CTRL.transform.position`**（因 Camera 子层的 POI 处于父层局部空间，再引用父层在上一级空间中的 `position` 会导致焦点双重平移跑偏！）。两种正确绑法二选一：
   - **方案 A（同级并列，推荐）**：`Camera` 与 `CAM_Target_CTRL` **同级并列**作为 `CAM_Master_CTRL` 的子层，再将 `Camera.Point of Interest` Pick-Whip 至 `thisComp.layer("CAM_Target_CTRL").transform.position`（二者共享 `CAM_Master_CTRL` 同一坐标空间，零双重变换）。`CAM_Master_CTRL` 管宏观推拉摇移，`CAM_Target_CTRL` 管焦点微调，Camera 局部 Z 管景深推近。
   - **方案 B，串联环绕**。Camera 的父层是 3D Target，Target 的父层是 Master。若瞄准父层锚点，POI 用 `parent.anchorPoint`，只有锚点确在局部原点时才可用零向量。若瞄准另一个层的锚点，则将该点先转世界坐标，再通过相机父层的 `fromWorld` 转入父空间。平移、旋转和非零锚点分别核对，不能重复加父级位移。POI 控制朝向，景深焦距需另测。参见 [Adobe 表达式](https://helpx.adobe.com/after-effects/desktop/work-with-expressions/expression-language-reference/expression-language-reference.html)。
3. **Z 轴景深与缩放补偿**：BG 推至 `+Z`（如 `+1000` 至 `+2000px`）并**等比放大**恢复原构图；MG 主角置 `Z = 0`；FG 拉至 `-Z`（如 `-500` 至 `-1000px`）并**等比缩小**；开启 Camera Depth of Field 锁焦于 MG。**网点防摩尔纹（Moiré）**：漫画精细 halftone 网点在非整数缩放与重度锐化下极易闪烁，宜用高分辨率原图并禁用过度锐化。
4. **解耦镜内微动与外部硬切**：让尘埃粒子、微弱闲置漂移（如次级 Null 上轻微 `wiggle(0.5, 15)`）与边框连续呼吸，与乐拍宏观硬切分层独立，杜绝静态 PPT 僵硬感。

### 3.4 动画摄影（撮影 / Satsuei）与 SDR BT.709 vs HDR BT.2100 高光滚降

- **真摄影 vs 劣质全屏 Bloom**：动画摄影室使用的 **T-Filter / 扩散滤镜（DF / 模拟 Tiffen Pro-Mist）**、**透過光（定向高亮透射）** 与 **光学 Halation（极亮边界暖红微散射）** 全部建立在**严格高光阈值隔离**与**保护人物墨线**之上；无阈值全屏 Glow 会糊死黑线、抬灰暗部并切白肤色。因此本 Skill 默认严格锁定 **`extra_atmosphere_glow = false`**，优先靠原作自然昼夜光色选镜（`#06`）。
- **SDR BT.709 vs HDR BT.2100（PQ / HLG）陷阱**：绝大多数动画蓝光/网络源为 **SDR BT.709**（~100 nits，超 1.0 硬截断）。**BT.2100 PQ（SMPTE ST 2084）** 为绝对亮度编码（最高 10,000 nits，参考漫白 ~203 nits），**HLG** 为相对亮度兼容曲线。若将未规范色调映射（Tone Mapping / Highlight Rolloff）的 HDR 源直接按 Rec.709 剪辑输出，亮面会惨白死切或整体发灰塌陷；建议在 16/32-bit 内部空间平滑滚降高光后再规范映射至统一 BT.709 交付（或通过 `ffprobe` 提前核验片源 `color_space/color_transfer/color_primaries`）。

---

<a id="sec4-subtitles-ass-wcag"></a>
## 4. 字幕排版、Aegisub ASS 与 360px / 4:2:0 / WCAG 工程守则

### 4.1 W3C JLReq & Unicode UAX #50 竖排规范与一线日系字型设计心法

- **竖排硬性规范（`https://www.w3.org/TR/jlreq/` & Unicode UAX #50）**：
  - 行向自上而下、列序自右向左（CSS `writing-mode: vertical-rl`）；
  - **必查旋转/竖排替换字形（OpenType `vert`）**：检查括号 `「」『』()` 的竖排替代字形和方向，不对已替换字形再做统一旋转、**长音符（Choonpu `ー`）必须竖直居中（绝不可横躺！）**、省略号 `…` 与破折号 `—` 竖向沿列中线居中；
  - **纵中横（`縦中横` / `text-combine-upright`）**：两位数字（如 `07`、`24`）或极短 2 字符拉丁缩写合排于单格内，避免读者歪头；
  - **禁则处理（`禁則処理`）**：行头禁则（`、。）」』っ` 严禁落于列首）与行末禁则（`（「『` 严禁孤悬列末）。
- **功能テロップ vs 艺术リリック的分界**（综合 Monotype 玉野ハヅキ访谈与 Morisawa UDON 访谈）：
  - **层级节制**：绝不让全屏所有文字都拥有同等最高冲击力，低优先级文字保持静止才能把视线导向核心语义词；
  - **书体与管线**：抒情明朝可选带柔和墨晕易融画面的 **A1明朝**、快读锐利的 **リュウミン**、温润慢板 **解ミン 宙** 或 **筑紫Aオールド明朝 / 筑紫Q明朝**（配同家族筑紫明朝统一连接词）；嫌常规黑体压画面太重时，可用 **UD角ゴ_コンデンス（60/70/80 长体无衬线）** 兼得高判读与“抜け感”；精细日文竖排的工业标准流为 **`Illustrator 精排竖排/字距 → After Effects 赋动效`**（或专业排版渲染管线导出 Straight Alpha 透明图，防止非东亚引擎把 `ー` 渲染成横杠）。

### 4.2 Netflix Timed Text Style Guides 阅读速率基准（CPS）

作为叙事/功能字幕的行业可读上限起点（`https://partnerhelp.netflixstudios.com/hc/en-us/sections/360000499448-Timed-Text-Style-Guides`）：

| 语言 | 成人上限（CPS） | 儿童上限（CPS） | 单行字数上限与计数规则 |
| :--- | :---: | :---: | :--- |
| **英文（EN）** | **≤ 20 CPS** | ≤ 17 CPS | ≤ 42 字符/行（最多 2 行/句） |
| **日文（JA）** | **≤ 4 CPS** *(Japanese TTSG I.19)* | ≤ 4 CPS | 横排 **≤ 13 全角字/行** *(Japanese TTSG I.5)*；竖排 **≤ 11 全角字/列**（全角计 1，半角计 0.5） |
| **简体中文** | **≤ 9 CPS** | **≤ 7 CPS** | ≤ 16 字/行。繁中和其他交付类别按相应规范核实。 |

上表为翻译字幕参考值，见 [日文指南](https://partnerhelp.netflixstudios.com/hc/en-us/articles/215767517-Japanese-Timed-Text-Style-Guide) 和 [简中指南](https://partnerhelp.netflixstudios.com/hc/en-us/articles/215986007-Chinese-Simplified-Timed-Text-Style-Guide)。不得将通用初筛 `local_readability.py`、`lyrics_engine.py` 当作 Netflix 分语种验收。MAD 还要观察实际可读时长、原生气泡和 360px 试读。竖排区分字符方向、字形替代和字体支持，按 [UAX #50](https://www.unicode.org/reports/tr50/) 对照实际排版，不能仅旋转横排位图。

### 4.3 WCAG 2.1 局部亮度数学、4:2:0 色度模糊与 360px 手机端坍缩

1. **WCAG 2.1 对比度公式**（`https://www.w3.org/TR/WCAG21/`）：
   $$\text{Contrast Ratio} = \frac{L_1 + 0.05}{L_2 + 0.05}, \quad L = 0.2126R + 0.7152G + 0.0722B$$
   其中 8-bit 通道先归一化 $C_{sRGB} = C_{8bit}/255$，线性化采用 W3C **2021 年 5 月更新的标准阈值 `0.04045`**（旧版为 `0.03928`）：若 $C_{sRGB} \le 0.04045$ 则 $C = C_{sRGB}/12.92$，否则 $C = ((C_{sRGB}+0.055)/1.055)^{2.4}$。Level AA 门槛：正常正文 **≥ 4.5:1**，大号字（≥18pt 或 ≥14pt 粗体）**≥ 3.0:1**。
2. **闪光检查**。按最终画面滑动检查任意一秒窗。WCAG 2.1 SC 2.3.1 的两条路径为一般闪光及红闪各不超过三次，或变化低于相应阈值。一次闪光涉及相反方向的变化，不以切镜次数或平均 Hz 代替。审片优先减少闪光，尤其注意饱和红、局部面积和跨镜组合。均值或固定底色都不能作安全证明。无可靠复核就选稳态版本。另按交付方检查广播要求。参见 [W3C SC 2.3.1](https://www.w3.org/WAI/WCAG21/Understanding/three-flashes-or-below-threshold.html)。
3. **局部吞字四类陷阱（全帧均值或 P90 可能漏判）**：① 同亮度彩色底；② 暗场单亮点（眼白、白袖、反光）；③ 正反极性交错斑纹（逆光树叶、百叶窗）；④ 雾气与前景遮挡。必须逐句扫描全跨镜帧并取 `final_composited_tap` 复核。
4. **YCbCr 4:2:0**。典型逐行图像中每 2×2 的四个 Y′ 样本对应一组 Cb、Cr，两个色度平面各为全尺寸样本数的四分之一。亮度分辨率没有随之减半。彩色细字在与背景亮度相近时易因色度降采样丢边。用稳定的明暗差保护字芯，最终在目标码率缩屏看。Rec.709 的非线性 Y′ 与 WCAG 先线性化再算的相对亮度不可混用。
5. **360px 手机端细笔坍缩**：1080p 画布缩至 360px 宽（5.33× 缩小）时，超细明朝横笔宽不足 0.5px 会直接断笔或闪烁，且 2.35:1 宽银幕 132px 底黑边在 360px 下仅剩 ~24px 物理高！务必用 `lyrics_cli.py --local-contrast-full-scan`、`rehearse` 手机探针（`phone.json`）及实导 360px 缩屏双检。

### 4.4 Aegisub / ASS 已核验覆盖标签速查

依据 Aegisub 官方手册（`https://aegisub.org/docs/3.2/ASS_Override_Tags/`）：
- **色序铁律**：ASS 颜色一律为 **`&HBBGGRR&`（蓝-绿-红逆序）**，透明通道为 `&HAA&`（`00` 全不透、`FF` 全透）；`[V4+ Styles]` 颜色含透明度写作 `&HAABBGGRR`。
- **无黑框干净样式**：`[V4+ Styles]` 中设 **`BorderStyle=1`**（清晰轮廓+阴影，无实心脏黑框；`BorderStyle=3` 为实心黑框）。
- **核心覆盖标签**：
  - 轮廓/阴影/微柔化：`\bord<w>`（及 `\xbord`/`\ybord`）、`\shad<d>`（及 `\xshad`/`\yshad`）、`\blur<f>`（浮点高斯柔化，优于整数 `\be`）
  - 对齐/坐标/位移动画：`\an1`–`\an9`（小键盘方位，`\an2` 底中、`\an5` 正中）、`\pos(x,y)`、`\move(x1,y1,x2,y2[,t1,t2])`
  - 淡变/属性渐变/遮罩：`\fad(t1,t2)`（毫秒）、`\t([t1,t2,[accel,]]\tags)`、`\clip(...)` / `\iclip(...)`
- 行内颜色用 `\1c&HBBGGRR&`，轮廓用 `\3c&HBBGGRR&`。Style 颜色用 `&HAABBGGRR`，AA=00 为不透明。透明度用 `\1a&Haa&`。字号写绝对值如 `\fs68`，相对变化使用 `\fscx135\fscy135`，复位时核对样式。参见 [ASS 标签](https://aegisub.org/docs/latest/ass_tags/)。
- **1080p 无框功能字幕有条件起步示例**（注意 BGR 逆序：`#F4F4F6` → `&H00F6F4F4`，`#141418` → `&H00181414`）：
  ```ass
  Style: Default,Noto Sans CJK SC Medium,46,&H00F6F4F4,&H000000FF,&H00181414,&H90000000,0,0,0,0,100,100,1.5,0,1,2.2,1.5,2,80,80,54,1
  Dialogue: 0,0:00:12.00,0:00:14.80,Default,,0,0,0,,{\an2\bord2.2\shad1.5\blur0.7\fad(120,120)}干净无黑框的功能字幕示例
  ```
- **白底试排**。白纸上先试深炭实心 `#141418` 配纸白 `#F2F2F5` 细护边，去掉阴影。下例以 PlayRes 1920×1080 为起点。若细笔画被模糊吃掉，减小 blur 或加字重。横跨黑白分格时先换稳定字区再复核，不能靠微晕保证可读性。
  ```ass
  Style: BrightBG,Noto Sans CJK SC Medium,46,&H00181414,&H000000FF,&H00F5F2F2,&H00000000,0,0,0,0,100,100,1.5,0,1,1.8,0,2,80,80,54,1
  Dialogue: 0,0:00:18.00,0:00:20.60,BrightBG,,0,0,0,,{\an2\1c&H181414&\3c&HF5F2F2&\bord1.8\shad0\blur0.8\fad(120,120)}高亮逆光与白底漫画稳读示例
  ```

---

<a id="sound"></a>
## 5. 声音设计、J/L-Cut、分轨混音与响度母带

### 5.1 J-Cut / L-Cut 声画桥接与余量（Handles）纪律

- **J-Cut（声先画后）**：下一镜音频提前切入上一镜末尾，拉动观众预期进入新场；**L-Cut（画先声后）**：上一镜尾音/环境声延续至下一镜反应面孔下，延续情感余韵。
- **NLE 快捷分离操作**：在 **Premiere Pro** 与 **DaVinci Resolve** 中，按住 **`Alt`（Windows）/ `Option`（macOS）** 拖拽音频边缘（或配合 Premiere 滚动编辑 `N` 键）即可临时绕过音画链接，独立拉出 J-Cut / L-Cut。
- **硬性余量要求**：必须确保源素材在视频入点前（J-Cut）或出点后（L-Cut）保有至少 **0.5–1.5 秒**干净音频余量（Handles），并在音频拼接端点施加 **15–50 ms**（有条件起点）微小淡化防止数字零交叉爆音（Click）。

### 5.2 响度测量、目标选择与编码后复测

| 标准 / 平台 | 积分响度目标 | 最大真峰值上限 | 官方规范与说明 |
| :--- | :---: | :---: | :--- |
| **ITU-R BS.1770** | K 加权、门控响度及真峰值测量。-4 是历史版本，-5 已发布。过采样按采样率与实现核对 | 测量算法不规定统一网络目标 | [ITU 版本表](https://www.itu.int/rec/R-REC-BS.1770/en) |
| **EBU R128（欧洲广播）** | **-23.0 LUFS**（±0.5 LU） | **-1.0 dBTP** | `https://tech.ebu.ch/docs/r/r128.pdf` |
| **ATSC A/85（北美广播）** | **-24.0 LKFS**（数值等价于 LUFS） | **-2.0 dBTP** | `https://www.atsc.org/wp-content/uploads/2015/03/Techniques-for-establishing-and-maintaining-audio-loudness-1.pdf` |
| **网络试听示例** | 可试 −14 LUFS | 可试 −1 dBTP | 以交付要求、编码器及试听为准，不据此承诺平台归一化结果 |

- 真峰值与采样峰值不同。AAC、Opus 等有损编码后的重建峰值可能变化。保留余量，用相同测量方法对编码前后分别复测，超标就回退增益或调限幅后再编码。广播目标见 [EBU R128](https://tech.ebu.ch/docs/r/r128.pdf)。

### 5.3 对白闪避（Dialogue Ducking）、频段雕刻与手机小扬声器验证

- **对白闪避与短停抽吸的听查**（有条件起步参数）：
  - [Premiere Essential Sound](https://helpx.adobe.com/premiere/desktop/add-audio-effects/adjust-volume-and-levels/automatically-duck-audio.html)。标记 Dialogue 和 Music，调整 Ducking 的灵敏度、衰减、时长和相对位置。Outside 控制淡变相对对白的位置。按版本使用自动更新或生成关键帧，复核首字和尾音。重生成前保留手调版本。
  - [Resolve 19.1 Fairlight](https://documents.blackmagicdesign.com/SupportNotes/DaVinci_Resolve_19_1_New_Features_Guide.pdf#page=13)。在音乐轨用轨道 Ducker，选对白触发轨，依次听查 Duck Level、Lookahead、Rise Time、Hold、Recovery。通用侧链压缩器的参数名和可用项可能不同。
  - **检查约 0.35 秒以内的短停是否抽吸**：自然语流中词间呼吸停顿常仅 0.15–0.35 秒；若 Release 过快且无 Hold，音乐会在短换气瞬间猛冲回来又立刻被下一字砸下，产生难听的喘息抽吸感。对策：加入 **Hold（150–350 ms）** 或拉长 **Release（350–700 ms）**，或将相邻短对白合并为同一闪避包络。
- **频段分工与终端翻译检验**：
  - **200–500 Hz（浑浊/箱声区）**：适度衰减可立刻清除发闷感，防止堵死小型扬声器；
  - **1–4 kHz（人声清晰度核心区，5–10 kHz 为临场空气感）**：用动态 EQ 在对白发声时对 BGM 的 1–3.5 kHz 轻挖 `-2` 至 `-4 dB`，比全频暴力压低 -12 dB 更保音乐张力；
  - **手机小扬声器频段（~300 Hz–4 kHz）与单声道折叠核验**：监听总线临时挂 **300–400 Hz 高通滤波**（仅监听勿渲染！）模拟手机低频滚降，确认对白与主旋律不消失；再切换 **Mono 单声道折叠**排查宽立体声效果的**相位抵消（Phase Cancellation）**发虚变空问题。

### 5.4 Master 减 M+E 的证据边界

只有背景逐样本对齐且线性一致，直接相减才可能抵消。T01 前 30 秒记录的 Master 为 −16.1 LUFS，M+E 为 −13.1 LUFS，相减残余为 −5.06 dBFS。残余里可能包含目标对白，数值本身不足以诊断插件、失真类型或干声纯度。
1. 先比较无对白区间、增益、时序、版本、采样率和通道映射，再听对白前后有无伴奏泄漏。
2. 不同压限或编码处理可以作为排查假设，不能写成 T01 已经验证的处理链。
- 已获授权时优先使用独立对白分轨。中置声道和分离结果也要独听再回混，若掩蔽主唱就比较撤去对白的版本。

---

<a id="ffmpeg"></a>
## 6. 已核验 FFmpeg 滤镜配方集

> [FFmpeg 滤镜手册](https://ffmpeg.org/ffmpeg-filters.html)。命令行续行符按 POSIX shell 展示，PowerShell 下合并成一行并删除行尾续行符。合成前核实尺寸、时基、起始时间、颜色和持续时间。下方视觉滤镜例仅输出画面，需保留现有音轨时另行映射并核对同步。

### 6.1 双层混合（`blend` 关键顺序与 RGB 陷阱）、透明叠加与 Luma Matte

> **两大本机实证踩坑点**：
> 1. `blend` 滤镜的输入标签为 `[#0=top][#1=bottom]`，但 **`all_opacity` 在 `normal` 与非 `normal` 模式下的锚定基准截然不同**：
>    - **`normal` 模式**：`out = bottom + (top - bottom) * opacity`（`opacity=0` 输出 `#1(bottom)`，`opacity=0.30` 为 30% `#0(top)` + 70% `#1(bottom)`）；
>    - **所有非 `normal` 混合模式（`screen` / `multiply` / `overlay` / `softlight` / `lighten` / `darken` 等）**：FFmpeg `vf_blend` 按 **`out = top + (blend(top, bottom) - top) * opacity`** 插值——即 **`opacity=0` 恒返回第一输入 `#0(top)`**！因此做“100% 主层 `main_A` + 30% `Screen` 副层 `memory_B`”时，利用 `screen` 交换律必须把 **`[main_a]` 放输入 `#0`、`[mem_b]` 放输入 `#1`**（若反放 `[mem_b][main_a]`，`all_opacity=0.30` 会输出 100% `memory_B` + 仅 30% `main_A`，主次彻底倒挂！）。
> 2. 本节 Screen 示例使用同一色彩空间的平面 RGB，先做 YUV `eq`，再明确转换为 `format=gbrp`。在 YUV 直接按平面做 Screen 会错误处理带中性偏置的色度。普通线性插值可在匹配范围的 YUV 中做，不能把所有 blend 一概而论。gbrp 只说明布局，不能自动线性化或完成 HDR 色彩管理。

```sh
# 配方 1A：Screen 滤色双层叠画（100% 主层 main_A + 30% 副层 memory_B 滤色轻叠；注意 [main_a] 在前！）
ffmpeg -i memory_B.mp4 -i main_A.mp4 \
  -filter_complex "[0:v]format=gbrp[mem_b];[1:v]format=gbrp[main_a];[main_a][mem_b]blend=all_mode=screen:all_opacity=0.30,format=yuv420p[vout]" \
  -map "[vout]" -c:v libx264 -crf 18 -pix_fmt yuv420p out_screen.mp4

# 配方 1B：带灰度遮罩（Luma Matte / 眼手保护遮罩）的叠加（白色=显示 fg，黑色=透明保护 bg）
ffmpeg -i bg_A.mp4 -i fg_B.mp4 -i matte_gray.mp4 \
  -filter_complex "[1:v]format=rgba[fg_a];[2:v]format=gray[m];[fg_a][m]alphamerge[fg_keyed];[0:v][fg_keyed]overlay=0:0:shortest=1,format=yuv420p[vout]" \
  -map "[vout]" -c:v libx264 -crf 18 out_alphamerge.mp4

# 配方 1C：纯不透明度透明叠加（colorchannelmixer 控 alpha，例 35%）
ffmpeg -i base.mp4 -i top.mp4 \
  -filter_complex "[1:v]format=rgba,colorchannelmixer=aa=0.35[top_a];[0:v][top_a]overlay=0:0:shortest=1,format=yuv420p[vout]" \
  -map "[vout]" -c:v libx264 -crf 18 out_opacity.mp4
```

### 6.2 跨镜溶镜/擦除（`xfade` 时间基对齐）

`xfade` 要求双输入拥有**完全一致的分辨率、像素格式、帧率与时间基（`settb=AVTB`）**，`offset` 为过渡起点秒数：

```sh
ffmpeg -i clip_a.mp4 -i clip_b.mp4 \
  -filter_complex "[0:v]fps=24000/1001,format=yuv420p,settb=AVTB[v0];[1:v]fps=24000/1001,format=yuv420p,settb=AVTB[v1];[v0][v1]xfade=transition=fade:duration=0.5:offset=4.5[vout]" \
  -map "[vout]" -c:v libx264 -crf 18 out_xfade.mp4
```

### 6.3 零补帧保原画精准帧切与变速（`trim` + `setpts` + `fps`）

不引入任何 Optical Flow 像素扭曲，按有理数帧率（如 `24000/1001`）严格整帧抽取/重复：

```sh
# 精准截取源帧 [120, 240) 并减速至 0.5x（无补帧无重影；2x 加速改为 0.5*(PTS-STARTPTS)）
ffmpeg -i anime.mp4 \
  -vf "trim=start_frame=120:end_frame=240,setpts=2.0*(PTS-STARTPTS),fps=24000/1001" \
  -an -c:v libx264 -crf 18 out_crisp_slow.mp4
```

### 6.4 声音闪避（`sidechaincompress` 无原生 lookahead 注意）、J/L-Cut 与两遍响度母带

> **官方源码核验提醒**：FFmpeg `sidechaincompress` 支持 `threshold`、`ratio`、`attack`、`release`、`knee`、`makeup`、`detection`、`level_sc`、`mix`，**但没有原生 `lookahead` 或 `hold` 选项**！防止短句抽吸请拉长 `release`（如 450–650ms），或在需要提前预判闪避时将主音乐轨轻微延迟（`adelay`）相对侧链触发轨错开再对齐；同时 **`amix` 默认开启 `normalize=1`（会自动除以输入路数拉低音量），精准混音务必显式设置 `normalize=0` 并做好真峰值检查**。

```sh
# 4A 以音乐长度为混音基准。只对控制支路补静音，不能给 amix 的对白支路无限补零。若要保留超出音乐的对白，改用 longest 并复核结尾。
ffmpeg -i bgm.wav -i dialogue.wav \
  -filter_complex "[1:a]asplit=2[key][vox];[key]apad[sc];[0:a][sc]sidechaincompress=threshold=0.03:ratio=6:attack=15:release=500:knee=4[bgm_d];[bgm_d][vox]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[aout]" \
  -map "[aout]" -c:a pcm_s24le out_ducked.wav

# 配方 4B：确定性时间窗闪避（eval=frame 逐帧重算表达式）
ffmpeg -i bgm.wav -af "volume='if(between(t,10.0,14.5),0.35,1.0)':eval=frame" out_window_duck.wav

# 配方 4C：J/L-Cut 声桥延迟与平滑淡变（adelay 需加 :all=1 作用于全部声道）
ffmpeg -i clip_a.wav -i clip_b.wav \
  -filter_complex "[0:a]afade=t=out:st=3.8:d=0.4:curve=qsin[a0];[1:a]adelay=3200:all=1,afade=t=in:st=3.2:d=0.35:curve=qsin[a1];[a0][a1]amix=inputs=2:duration=longest:dropout_transition=0:normalize=0[aout]" \
  -map "[aout]" out_jl_bridge.wav

# 配方 4D，先测真峰值再做网络试听的两遍归一化。−14 LUFS 是本例目标，并非 EBU R128 的广播目标。
ffmpeg -i mix.wav -af "ebur128=peak=true" -f null -
ffmpeg -i mix.wav -af "loudnorm=I=-14:TP=-1.0:LRA=11:print_format=json" -f null -
# 用本素材首遍数据替换 measured_* 和 offset。仅当目标 LRA 不低于实测且增益不会越过 TP 上限才可能线性处理。检查第二遍返回的 normalization_type，若回退 dynamic 则重新评估目标与听感。
ffmpeg -i mix.wav \
  -af "loudnorm=I=-14:TP=-1.0:LRA=11:measured_I=-16.4:measured_LRA=8.2:measured_TP=-5.1:measured_thresh=-26.8:offset=0.3:linear=true:print_format=json" \
  -ar 48000 -c:a pcm_s24le mix_master_14lufs.wav
```

### 6.5 ASS 硬烧、版本差异审计（`ssim` / `difference`）与 360px 手机预览

```sh
# 配方 5A：携带本地字体目录硬烧 ASS（Windows 下若传绝对路径须转义盘符冒号，推荐使用相对路径）
ffmpeg -i master.mp4 -vf "ass=subs.ass:fontsdir=./fonts" -c:v libx264 -crf 17 -pix_fmt yuv420p -c:a copy out_subbed.mp4

# 配方 5B：A/B 版本像素结构相似度（SSIM）审计 + 像素差分可视化检查（零改动区应呈纯黑）
ffmpeg -i revised.mp4 -i original.mp4 -filter_complex "[0:v][1:v]ssim=stats_file=ssim_audit.log" -f null -
ffmpeg -i revised.mp4 -i original.mp4 -filter_complex "[0:v]format=gbrp[r];[1:v]format=gbrp[o];[r][o]blend=all_mode=difference,format=yuv420p[diff]" -map "[diff]" -c:v libx264 -crf 18 diff_visual.mp4

# 配方 5C：360px 手机端实导压缩预览（使用 area 盒式缩放并按 4:2:0 压制，贴近真实手机端吞字/断笔考验）
ffmpeg -i out_subbed.mp4 -vf "scale=360:-2:flags=area" -c:v libx264 -crf 22 -pix_fmt yuv420p -c:a copy preview_mobile_360w.mp4
```

---

<a id="review"></a>
## 7. 反模板自检清单

交付或推进任何技术步骤前，快速核对以下五条硬边界：
1. **减法先行**：去掉当前添加的特效、叠层、拟音或大字，与干净单层/干声版等响度原速对照——没变好就坚决撤回。
2. **安全底线**：核查 `ai_image_generation`、`ai_frame_interpolation`、`auto_quality_enhancement`、`extra_atmosphere_glow` 四项除非获客户白纸黑字授权，全部保持关闭。
3. **跨终端真实检验**：大屏/原尺寸查视线跳跃与墨线锐度，**360px 实压 4:2:0 缩屏**查细笔画与局部亮斑吞字，**Mono 单声道 + 300Hz HPF** 查相位与手机清晰度。
4. **参数皆为起点**：所有帧数、不透明度、描边像素、释放毫秒数和响度值均为当前片段的起调试点，永不写成跨曲跨片的僵化公式。
5. **严禁反向臆测**：不从压缩参考成片反推精确混合模式/轨道数/混音数值；所有工具日志仅作辅助线索，最终审美裁决永远属于原速实听实看的导演本人。

<a id="dissolve"></a>
## 8. 转场型叠化｜从 A 交给 B

先剪通纯硬切版，圈出**非得让观众同时看见新旧变化的那一刻**。如果答案只是“这个切口有点怪”，先改入出点、动作方向或选镜。执行前读[硬规则](../editing.md#dissolve-gates)。下表各行共用第 8.1 节的余量、色彩和声音检查。四种选择按剪辑任务划分，速度与混合方式可独立调整。

| 分流 | 先听、再看 | 首选 |
|---|---|---|
| 打击、撞击、回答要立刻成立 | 强鼓音头、触碰或视线突变必须干净 | 硬切，保护整段接触动作 |
| 两个焦点交班 | 连音内有同位物件，下一句要看清新目标 | 交叉溶解 |
| 让人感到已经等了很久 | 旧动作已收，长音跨过一次状态变化 | 常规慢叠化 |
| 在密集镜组里省略一小步 | 弱起、连奏或拖尾，两侧动作方向相容 | 叠化快切 |
| 光把场景带过去 | 画内已有光源，声音有可辨的升起和回落 | 高光叠加溶解 |
| 边界 | 转场型叠化的任务是让 A 交给 B，共存型叠画的任务是让观众同时读两条信息。 | 后者走[已有分支](director_decision_tree.md)，本节只处理交接 |

### 8.1 四种做法共用的检查

**先标三帧。** 找出 A 最后必须看清的动作、准备交接的声音事件、B 第一次必须读懂的变化。让两端分别落在干净的 A、B 上。原速试播时标出眼睛实际转向 B 的帧，和声音标记比较。若 B 太早抢眼，后移转场或放缓入端。若 B 的关键动作已经过去，提前结束或缩短。视觉交接不必落在时间线图标的中心。

**核对余量帧（Handles）。** 以原硬切点为零，转场向前占 L 帧、向后占 R 帧，B 入点前要有 L 帧，A 出点后要有 R 帧。按输出时间核算，变速、抽帧和嵌套镜头要映射回源时间确认。例如在同帧率、正常速度下，居中 12 帧用 B 头 6、A 尾 6。若 B 只有 2 帧而 A 有 10 帧，能把交接向后挪时可试前 2 后 10，否则缩短或硬切。还要看 A、B 本身够不够长。原片自带下一镜、残字、坏帧都不算可用余量。逐帧看水纹、发梢或摄影机运动是否意外定住，并查下一个锁拍与总长有没有漂移。

**选择混合方式，再调时间曲线。**

| 模式 | 可迁移的判断 | 中段检查 |
|---|---|---|
| Cross Dissolve | A 渐退，B 渐入。用普通交叉作基准。手工复现时让下层 A 保持不透明，上层 B 在重合段由透明到不透明，避免两层同时淡出而漏底。 | 看中点及前后几帧。黑线变灰先检查两边黑白边缘是否错位。 |
| Film Dissolve | Adobe 的 Film 在线性光中混合。其他软件先核对工作空间、混合设置与显示变换。在线性光中已合成时，两种结果可能很接近。 | 同入出点、同曲线比较眼线、亮窗和肤色。更亮也可能更淡，按可读性选。 |
| Additive Dissolve | 先把 B 的光加到 A，再减去 A，最后只剩 B。观察是否出现高于两端的亮峰。按亮度决定谁先出现的 Luma 与淡到纯白的 Dip to White 都不能直接等同。 | 看波形与画面，亮窗纹理、人物瞳孔、白字幕任何一项被吞就减弱或撤回。 |

**过 50% 发灰时分开排查。** 先用同一不透明画面接自身，若仍暗下去，查双淡、下层黑底或色彩变换。若仅两张不同画面发灰，先调构图使主体错开或让一镜先空出来，再试前后缓、中段较快的单调曲线，缩短两边势均力敌的时间。若只是一张亮脸抢先出现，偏移交接点。不要用整体加对比、额外白闪或随机回跳掩盖重影。

**声音单独处理。** 保留原音乐拍位与电平。获准用片源声时，检查剪辑软件是否连带加了音频交叉淡化，先保起音、辅音与尾字，再决定是否让环境声提前进或延后走。只准用歌时，下面的声音标记全部取自歌内。保持同一乐句、等响度和相同出口做 A/B，先有声原速，后静音看交接，再逐帧查异常。说不出具体改善就用纯硬切版。

### 8.2 四个可试的切口

以下帧长均为 **24 fps 时间线的试剪起点**，其他帧率按相同时长换算后再依听感修剪，例如 8 帧在 30 fps 约为 10 帧。示例为新设计的 MAD 场景。数值不代表教程工程参数或内置渲染预设。

#### 交叉溶解｜让视线沿着物件换场

- **画面与声音**　A 的动作收完，B 有相近轮廓或运动轨迹。用弱拍上的和声变化承接视线，让下一句起音落在已经看清的 B 上。观众能把两个场景里的物件联系起来。
- **试剪**　先用 Cross 8–12 帧，居中时两侧各备 4–6 帧。对齐主轮廓，检查前、中、后三处是否沿一个方向移动。亮度突沉再对照 Film。若出现双轮廓，先缩短交接。
- **正例**　孩子合上怀表，金属尾音中表盘换成同位置的站钟。分针开始动时只留站钟，观众已经从个人时间走到公共空间。
- **禁区与退路**　两个圆大小差到像套环、秒针相反或下一声正是重击时，改在表盖碰合处做同形硬切。没有干净余量就让声音过桥。

#### 常规慢叠化｜让时间留下可见的变化

- **画面与声音**　固定机位或缓慢同向移动，人物已经完成动作，长元音、弦乐延音或环境尾声仍在。让观众看出同一地点变了什么。
- **试剪**　从 24–48 帧试起，居中时每边备 12–24 帧。先定不动的窗框、岸线或地平线，再对照 Cross 与 Film。让等待感留在纯 A 或纯 B，双轮廓只短暂经过。下一句关键字前收清。
- **正例**　人从长椅起身并走出画面。延音里同一长椅从傍晚转到积雪，下一句落在空座上。若有授权，让冬风先于积雪出现。
- **禁区与退路**　窗框漂移、两张脸相撞、手势在半途消失，都会把时间流逝变成错接。先等人出画，或用空景隔开两次硬切。长音不要求长溶。

#### 叠化快切｜保住重击，省略中间动作

- **画面与声音**　快镜组有清楚的起点与结果，中间是已经看懂的重复动作。只在连奏、弱拍或同一声尾的缝隙里试软切，保住速度感和动作方向。
- **试剪**　先剪整组硬切，只替换一个接缝。Cross 先试 3–6 帧，例如前 2 后 2 需 B 头、A 尾各 2 帧。逐帧确认中间镜有独立可读的动作，前后两道转场不能吃掉它。遇到二拍、三拍原画按实际姿态数检查。
- **正例**　鞋跟踏地与底鼓硬切。鞋尖掀起的水花沿同方向短溶到车窗雨痕，下一记军鼓硬切到门锁扣住。水花接雨痕省去路程，两次接触仍清楚。
- **禁区与退路**　拳头落点、歌词爆破音、第一次出现的新角色或短到只剩半透明的中间镜，直接硬切。仍像顿挫就查重复边帧、源镜自带切口、帧序和时间戳，删掉无贡献的中间镜。

#### 高光叠加溶解｜把亮峰交给声音

- **画面与声音**　A、B 已有方向相容的光，乐句带反向吸气、镲尾或持续上扬的泛音。用一瞬亮峰把观众的目光从旧光源送到新空间。仅在允许相应光效时使用。
- **试剪**　Additive 先试 4–8 帧，居中时每边备 2–4 帧。逐帧找到实测最亮处，把它对准声音的膨胀顶点。偏亮镜头会拉偏峰值，移动整个区间再复查余量。先减加亮贡献或缩小到有光区域，检查导出后的亮部与相邻闪动。
- **正例**　隧道出口的小块天光在上扬泛音中接到海面碎光。人声再起前海平线已经稳定，白字幕在亮峰后才出现。
- **禁区与退路**　大块白底互撞、饱和红交替、眼神或必读字被冲白，立即换成普通交叉、亮点同位硬切或延长单镜。按[硬规则](../editing.md#dissolve-gates)检查任意滑动一秒内的总闪数，不能按整数秒分桶。

[八支视频的原意、抽查时码与一手文档](research_sources_and_evidence.md#dissolve-evidence) · [案例检索](cases_and_timecodes_index.md#dissolve-cases)
