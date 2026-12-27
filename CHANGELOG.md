# Changelog · 更新履歴 · 更新日志

## 1.8.5

Changes from `v1.7.0-rc.1` through `1.8.5` (including `1.7.0-rc.2`–`rc.5`, `1.8.0`, `1.8.2`, and `1.8.5`). See [release notes](RELEASE.md), [CHANGELOG_RC4.md](skills/anime-mad-editor/CHANGELOG_RC4.md), [CHANGELOG_RC5.md](skills/anime-mad-editor/CHANGELOG_RC5.md), and [LICENSE.md](LICENSE.md).

### 中文

- **1.8.5**：接入 [Motion Prompt](https://github.com/showheyohtaki/motion-prompt)（MIT，Shohei Ohtaki，快照 `258f5f35016d1e2104aac9201f24df7a521cbe52`）离线索引（`references/kb_deep/motion_prompt.json`，264 项外部条目名称、标识与分组），并编写 `motion_prompt.md`（10 类返修问题分流、30 项 MAD 试剪建议）与只读查询脚本 `scripts/motion_prompt.py`；同步精简 `SKILL.md` 统一阅读入口并保留完整 MIT 许可正文。
- **1.8.2**：在 `references/editing.md#dissolve-gates` 与 `technical_implementation.md#dissolve` 新增转场型叠化硬规则（强鼓与打击接触帧硬切、防双脸、任意一秒连续高光闪叠 ≤ 3 次、纯硬切 A/B 对照）及八支公开教学片观察与边界说明（`research_sources_and_evidence.md#dissolve-evidence`）。
- **1.8.0**：新增快切、局部倒影与动作收束研究（`references/learning/rapid_memory.md`，15 条判断）及本地时间戳与包突发只读审查脚本 `scripts/cadence_audit.py`，更新知识库与文档清单。
- **1.7.0-rc.5**：独立核验修订 RC4（详见 `CHANGELOG_RC5.md`）：补全七处孤立编号、修正混音避让与两遍响度示例、细化画幅损失与字幕字数参考、重审 `d23`/`d24`/`d30` 证据与置信度、强化 `read_only_seed_archive` 只读候选保护。
- **1.7.0-rc.4**：保留全部 45 项手法 ID 与 `craft_knowledge_base.v2` 兼容结构，新增 `references/kb_deep/`（7 本分册、`techniques_30d.json` 30 维主库、决策树、关系矩阵、扩展案例、跨软件实操手册、证据与局限台账、8 项隔离候选库），修复原索引 `#31`–`#45` 占位字段并增加 `scripts/read_all.py` 分页与结构校验（详见 `CHANGELOG_RC4.md`）。
- **1.7.0-rc.3**：扩展五案工作流（`editor.py propose/render/revise` 支持 `A B C D E`、`editorial_planner.py` 五案纸剪、`timelines.py` `emotion_spans` 标记）、独立五种情绪选项（`references/arc.md`）、三片与动效分析（`references/learning/abc.md`）、四篇原访谈（共五页）中文提炼与阅读校验（`references/learning/interviews.md`）。
- **1.7.0-rc.2**：修订手法库、参考观察与导演方案，新增叠画权重工具 `scripts/overlay_envelope.py` 与 `references/emotion.md`（乐句、叠画与情绪排版）。

### English

- **1.8.5**: Adds a 264-entry offline index derived from [Motion Prompt](https://github.com/showheyohtaki/motion-prompt) (MIT, Shohei Ohtaki, snapshot `258f5f35016d1e2104aac9201f24df7a521cbe52`), 10 problem-routing guides and 30 MAD trial notes (`motion_prompt.md`), and the read-only lookup tool `scripts/motion_prompt.py`. Preserves Motion Prompt's MIT license in `LICENSE.md`.
- **1.8.2**: Adds dissolve transition hard gates (`editing.md#dissolve-gates`, `technical_implementation.md#dissolve`) and reference notes for 8 public editing tutorials (`research_sources_and_evidence.md#dissolve-evidence`).
- **1.8.0**: Adds rapid-memory & local-reflection study (`references/learning/rapid_memory.md`, 15 judgments) and read-only timestamp/burst audit script `scripts/cadence_audit.py`.
- **1.7.0-rc.4–rc.5**: Expands `references/kb_deep/` into a 45-technique × 30-dimension director KB (7 guides, decision tree, relations matrix, extended cases, cross-software implementation guide, evidence & limitations ledgers, 8 isolated read-only candidates), adds `scripts/read_all.py`, and verifies/fixes compositing, loudness, caption, and evidence entries.
- **1.7.0-rc.2–rc.3**: Adds `scripts/overlay_envelope.py`, `references/emotion.md`, `references/arc.md`, 5-direction support (`A`–`E`) across `editor.py`/`timelines.py`/`editorial_planner.py`, 5 independent emotion choices, 3-film motion study (`learning/abc.md`), and 4-interview (5-page) reading checks (`learning/interviews.md`).

### 日本語

- **1.8.5**：[Motion Prompt](https://github.com/showheyohtaki/motion-prompt)（MIT, Shohei Ohtaki, snapshot `258f5f35016d1e2104aac9201f24df7a521cbe52`）の 264 件オフライン索引、10 種の修正課題・30 件の MAD 試作アドバイス（`motion_prompt.md`）、読み取り専用検索スクリプト `scripts/motion_prompt.py` を追加し、MIT ライセンス全文を `LICENSE.md` に収録。
- **1.8.2**：ディゾルブ必須ルール（`editing.md#dissolve-gates`）と公開チュートリアル 8 本の参照記録を追加。
- **1.8.0**：記憶の高速カットと局所反射の研究（`rapid_memory.md`・15 則）およびタイムスタンプ確認スクリプト `scripts/cadence_audit.py` を追加。
- **1.7.0-rc.2–rc.5**：5 案方向（`A`–`E`）と感情選択、`overlay_envelope.py`、`read_all.py`、45 手法 × 30 次元の `references/kb_deep/`（7 分冊・隔離候補 8 件）、および合成・音響・字幕・証拠の監査修正を収録。

## 1.7.0-rc.1 · Pre-release

Changes since the public v1.6.0 release, including the 1.6.1 guidance update, 1.6.2 review candidates and 1.7.0 development work. The 1.6.3 plan was folded into this line. See [release notes](RELEASE.md) and [中文详解](docs/whats-new-1.7.md).

### English

- Build on the existing three-cut preview workflow with a 23-technique index, a nine-part director plan, eleven review checks and separate case notes.
- Distinguish in-shot action from a cut. Track rational time, local song alignment, explicit drum cuts, locks, exclusions, replacement decisions and rollback.
- Check caption contrast by glyph, outline, exposure and occlusion. Render alternate layouts and optionally test larger main text at phone width.
- Audition independent stems, verify audio handles and compare sample-level changes. Preserve clean source audio when requested.
- Add optional bounded-memory multilayer rendering, aligned split sampling, isolated highlight rolloff and limited Blender VSE readback. Keep the existing project compatibility identifier.

### 日本語

- 従来の 3 案試写に加え、23 の手法、9 項目の演出プランと 11 項目の確認を整理。作例と技法を分離。
- 動作の接触点とカット点を区別。拍に合わせたカットの保護、指定範囲の差し替え、取り消しに対応。
- 字幕の細線、縁取り、明るい背景、動く前景を確認。スマホ幅で位置、太さ、拡大の候補を比較可能。
- 音声の個別試聴、多層映像の分割処理、Blender での限定的なカット編集の再読み込みを追加。

### 中文

- 1.6.1 完善乐句、动作落拍、字幕和声音审查方法。
- 1.6.2 候选阶段修复字幕覆盖率、源帧映射、跨镜转场与漏测误判。
- 1.7.0 开发阶段加入分段决策、候选镜头池、原画保护、手机字幕对照、分轨试听、可逆返修及可选分层低内存渲染。
- RC1 整理版将手法从 14 条扩展到 23 条。学习案例独立归档，制作流程与技术查阅按需展开。详见[验证范围](docs/checks.md)。

## 1.6.0

- Add phrase-level editing guidance, 16 indexed study examples and targeted review prompts.
- Keep selected music intervals in one shot, with optional shot IDs, revision support, strict decoding and source discontinuity warnings.
- Audit lyric coverage across cuts, measure manual layout zones and compare ink treatments on matched background samples.
- Preserve schema 1 and the legacy cache for ordinary shots. Protected shots use revision 160.

## 1.5.3

- Bound retiming to the sampled speed curve. Protect one-frame accents in new plans and retain a balanced cadence option.
- Separate flashes from cuts and estimate motion on the outgoing shot. Mask invalid vectors and flag ambiguous camera motion.
- Align GLSL and CPU three-panel crops. Refresh visual caches and add per-layer recipe indices.
- Add 18 offline regressions including small brute-force timing oracles, dim scenes and textured GPU output.

## Anime MAD Editor 1.5.2

### English
- **Complex-Motion & Multi-Frame-Hold Optical Flow Fixes (`scripts/optical_flow.py`)**: Added 2× zero-padded photometrically-verified coarse translation pre-warp before 4-level GPU/NumPy LK (resolving fast whip-pans & `hold2`/`hold3` saturation/wrap-around), hard-cut pair isolation inside sample windows (`shot_cut_detected`), per-pair forward-backward reliability weighting, dynamic RANSAC speed bounds, diagonal-line aperture-drift rejection on coherent pans, and static-background tiny-flicker gating. Eliminated all 8 direction misclassifications on the 36-case real 4K *Your Name* benchmark (`1790.997s`, `1793.663s`, `1801.163s`, `1810.247s`) plus hard-cut & fast foreground whip cases (`1910.0s`, `4590.0s`, `6015.0s`).
- **24fps Original-Drawing Cadence Optimizer (`scripts/effects.py`, `scripts/timelines.py`)**: Keeping AI frame interpolation strictly OFF, upgraded `frame_indices` to multi-pass/chain skipped-drawing recovery across `on-2s`/`on-3s`/`on-4s` & mixed-cadence clips (fixing `b+1` getting stuck on the same held drawing), exposure-run judder regularization (eliminating abrupt `>=2`-frame exposure jumps), drawing-density peak attenuation for ultra-sparse (`<=3` drawing) holds, shared `speed_ramp_budget_coeff`, low-motion ramp gating, and `evaluate_ramp_cadence` metrics.
- **`split_3v` Primary-Frame Duplication Fix (`scripts/effects.py`, `scripts/gpu_shader.py`)**: Fixed staged frames 0–3 of `split_3v` on both CPU and GLSL (`1 -> 2 -> 3` panel progression, zero duplicated primary frame).
- **Verification**: 97/97 automated unit tests pass (0 failed, 0 skipped), 6/6 Khronos `glslangValidator` shaders pass, legacy v1.1/v1.2 checks pass, plus 48-case real 4K flow & 10-case cadence benchmarks and visual QA.

### 日本語
- **複雑運動・コマ打ち光流の誤判定を解消（`scripts/optical_flow.py`）**：2 倍ゼロパディング＋測光検証付き粗平行移動プリワープ、サンプル区間内のハードカット自動分離（`shot_cut_detected`）、全ペア前後整合性重み付け、動的 RANSAC 速度上限、斜線アパーチャ誤差の除外、静止背景上の点滅ノイズ抑制を導入。4K 実写検証（全 48 ケース）の方向誤判定を大幅に解消しました。
- **AI 補間オフのまま 24fps 原画変速の滑らかさを最適化（`scripts/effects.py` / `timelines.py`）**：2 コマ・3 コマ・4 コマ打ち混在素材での原画飛び救済（多段・連鎖回復）、露出コマ数の急段差（`>=2` コマ段差）平滑化、極小枚数（3 枚以下）でのピーク自動減衰、共通予算係数と評価関数 `evaluate_ramp_cadence` を追加。
- **`split_3v` 初期フレームの主画面重複バグを GPU/CPU 両方で修正（`scripts/effects.py` / `gpu_shader.py`）**：1→2→3 面へ自然に展開し、Khronos `glslangValidator` 全 6 シェーダー検証および全 97/97 自動テストに合格しました。

### 中文
- **复杂运动与多帧重复（`hold2`/`hold3`）光流方向误判系统修复（`scripts/optical_flow.py`）**：新增 2 倍零填充 + 光度校验粗平移预变形（彻底解决高速甩镜与 2/3 拍一动下的金字塔饱和及周期 FFT 卷绕）、采样窗内硬切边界隔离（`shot_cut_detected`，杜绝跨切点污染为 `opposing_multi`）、逐对前后向遮挡可靠性加权、RANSAC 动态速度上限、斜线孔径漂移抑制以及静态背景微小闪烁过滤；4K《你的名字。》36 例原始基准中 8/8 方向误判全部消除。
- **严守禁用 AI 补帧底线下的 24fps 原画变速拍律优化（`scripts/effects.py`、`scripts/timelines.py`）**：升级 `frame_indices` 为多轮/链式跳画恢复（彻底解决原 `b+1` 在一拍三/一拍四素材上仍停留在同一原画导致漏帧的问题）、曝光持续拍数抖动平滑（消除 `>=2` 帧曝光落差，10 例测试总抖动次数由 `17` 降至 `0`）、极少原画（`<=3` 张）峰值自动衰减、共享解析预算系数 `speed_ramp_budget_coeff`、极低动态静镜门控及 `evaluate_ramp_cadence` 量化诊断；输出 100% 保持真实未修改原画。
- **同步修复 `split_3v` CPU 与 GPU GLSL 主画面重复显示 Bug（`scripts/effects.py`、`scripts/gpu_shader.py`）**：改为干净的 `全屏 -> 二分屏 -> 三分屏` 渐进展开，通过 Khronos `glslangValidator` 全 6 套着色器校验与 97/97 全量自动化测试。

---

## Anime MAD Editor 1.5.1

[English release notes](RELEASE.md) · 露出の重複を避けた動き解析、原音ブリッジ、縦組み、試写と交換を更新。修复重复画格、混音与字幕对齐，重构曲线、缓存和工程交换。旧版算法名称仅供追溯，技术能力以当前实现与实测为准。


## Anime MAD Editor v1.4.5 — Brox + RANSAC 6-DoF Optical Flow, Kishōtenketsu Narrative Pacing, Eye-Trace Continuity, J/L-Cut Bridges & Optical Lighting Craft

### English
- **Brox Illumination-Invariant + RANSAC 6-DoF Affine Optical Flow (`scripts/gpu_shader.py`, `scripts/optical_flow.py`)**: Replaces simple global translation / basic LK limitations with **Brox Brightness + Gradient Constancy ($\gamma$)** on both GPU GLSL (`OPTICAL_FLOW_LK_FRAG_GLSL`) and 4-level NumPy pyramids + global exposure-step pre-compensation (keeps ink contours locked across sudden anime flashes!), **anime contour-guided edge-preserving bilateral smoothing**, **Forward-Backward cycle-consistency occlusion checking**, and **RANSAC 6-DoF affine camera ego-motion compensation + residual multi-body foreground segmentation** (tracks independent opposing foreground runners EVEN on top of panning or rotating cameras!).
- **Expanded Multi-Architecture Persistent ONNX Deep Optical Flow (`scripts/optical_flow.py`)**: Supports **NeuFlow v2** (`[0, 1]`, static-shape auto-resize), **Torchvision RAFT** (`[-1, 1]`), **SEA-RAFT** (`[-1, 1]` + automatic 2-channel flow extraction from multi-output `[flow, uncertainty]`), and **GMFlow / UniMatch** (`[0, 255]`).
- **Kishōtenketsu 4-Act Narrative Pacing, Eye-Trace Continuity & J/L-Cut Audio Bridges (`scripts/timelines.py`, `scripts/exchange.py`, `scripts/preview_server.py`)**: Assigns `ki` (起) / `sho` (承) / `ten` (転) / `ketsu` (結) narrative acts with **Pre-Climax Breath Holds (`breath_before_drop`)** and dynamic ASL shot-length acceleration; extracts thumbnail-derived **Eye-Trace focal coordinates `(focus_x, focus_y)`** and **Lighting Mood (`golden_warm` / `twilight_cool` / `daylight_bright` / `night_shadow` / `neutral_balanced`)** to score smooth gaze flow across cuts and turning-point light contrasts; plans **J-Cut** (audio leads visual cut) and **L-Cut** (audio lingers) bridges and exports them cleanly to `.otio`, FCP7 `.xml`, `.edl`, `.csv`, and `preview_report.html`. Also localized hybrid revision titles clearly (`Hybrid Partial Revision`).
- **11 Optical & Action-Match GPU/CPU Transitions + Non-Destructive Highlight Halation Glow (`scripts/gpu_shader.py`, `scripts/effects.py`, `scripts/editor.py`)**: Added 3 new GPU/CPU transitions — **`light_leak_wipe`** (warm golden-hour / cool twilight Screen-blend film burn), **`anamorphic_flare`** (highlight-extracted horizontal cinema lens flare streak), and **`impact_shake_rgb`** (beat-hit exponentially damped spring camera shake + radial RGB dispersion) — plus a 6th Khronos-validated GLSL shader **`ATMOSPHERE_LIGHT_FRAG_GLSL`** providing opt-in non-destructive highlight **Halation Glow (`--lighting-fx`)** (`luma > 0.72` only in Screen blend so dark anime ink lines stay crisp).
- **Multi-pass verification**: All **64/64 automated tests pass (0 failed, 0 errors, 0 skipped)** across all 6 Khronos-validated GLSL shaders, 10-case adversarial optical flow matrix, 4-architecture DirectML ONNX flow graphs, 4K HDR anime dogfooding + visual frame audit, real `.bat`/HTTP 206 checks, and live browser screenshots.

### 日本語
- **Brox 照明不変＋RANSAC 6-DoF アフィン光流エンジン（`scripts/gpu_shader.py` / `optical_flow.py`）**：単なる 2D FFT 平行移動の限界を突破し、GPU GLSL と 4 層 NumPy 双方に **Brox 輝度＋勾配恒常性**・全体露光段差の事前補正・**アニメ輪郭保持バイラテラル平滑化**・**前後整合性遮蔽チェック**・**RANSAC 6-DoF アフィン背景運動分離** を統合。パンや回転するカメラの上でも前景で逆走する複数キャラを独立追跡します。
- **永続 ONNX 深層光流の 4 アーキテクチャ自動対応**：NeuFlow v2（`[0, 1]`）・RAFT（`[-1, 1]`）・**SEA-RAFT（多出力 `[flow, uncertainty]` 自動抽出）**・**GMFlow / UniMatch（`[0, 255]`）** に対応。
- **起承転結 4 幕リズム・Eye-Trace 視線誘導・光影連続性・J/L-Cut 音声ブリッジ（`scripts/timelines.py` / `exchange.py` / `preview_server.py`）**：ドロップ前のタメ（`breath_before_drop`）と ASL テンポ曲線、サムネイル実測の視線焦点 `(focus_x, focus_y)` と光影ムード評価、J/L-Cut マーカーの NLE 交換出力と試写台表示を追加。ハイブリッド部分修正タイトルも多言語化しました。
- **全 11 種トランジション＆高輝度限定 Halation グロウ（`scripts/gpu_shader.py` / `effects.py`）**：新搭載の **`light_leak_wipe`**（暖/冷フィルム光漏れ）・**`anamorphic_flare`**（横長アナモルフィックフレア）・**`impact_shake_rgb`**（減衰バネ衝撃シェイク＋放射 RGB 収差）と、暗部線画を潰さない任意の高輝度限定 **Halation グロウ（`--lighting-fx`）**（第 6 本目の Khronos 検証済み GLSL シェーダー）を追加。全 **64/64 自動テスト（スキップ 0）** 合格。

### 中文
- **彻底解决 2D FFT 局限：Brox 光照不变 + RANSAC 6-DoF 仿射光流引擎（`scripts/gpu_shader.py`、`scripts/optical_flow.py`）**：在 GPU GLSL（`OPTICAL_FLOW_LK_FRAG_GLSL`）与 4 层 NumPy 金字塔中引入 **Brox 亮度+梯度恒常（$\gamma$）** + 全局曝光突变预补偿（动画闪光/亮度跳变下依然精准锁轨）、**动画轮廓引导边缘保持双边滤波**（防止反向错身角色的流场相互渗透）、**前后向循环一致性遮挡校验**，以及 **RANSAC 6-DoF 仿射相机背景运动剥离与残差前景多目标分割**——即使在相机摇镜或镜头旋转背景下，也能同时精确测出相机平移/旋转角并独立分割出反向奔跑的多位前景角色！
- **持久化 ONNX 深度光流扩充至 4 大主流开源架构**：新增自动适配 **SEA-RAFT**（ECCV 2024，`[-1, 1]` 且自动从多输出 `[info, flow]` 中提取 2 通道光流）与 **GMFlow / UniMatch**（`[0, 255]`），并完整保留 **NeuFlow v2**（静态尺寸 `[0, 1]`）与 **Torchvision RAFT**（`[-1, 1]`）。
- **起承转合四幕叙事节奏、Eye-Trace 视线连贯、光影氛围与 J/L-Cut 声画桥接（`scripts/timelines.py`、`scripts/exchange.py`、`scripts/preview_server.py`）**：为每个镜头规划 `ki/sho/ten/ketsu`（起/承/転/結）叙事幕、**副歌爆发前蓄力留白（`breath_before_drop`）**与 ASL 平均镜长动态加速曲线；基于真实分镜缩略图计算 **Eye-Trace 视觉焦点 `(focus_x, focus_y)`** 与 5 类**光影氛围（`golden_warm`/`twilight_cool`/`daylight_bright`/`night_shadow`/`neutral_balanced`）**，在铺垫段奖励视线平滑衔接与光色统一，在转折点 `ten` 奖励冷暖/明暗戏剧光影反差；自动规划 **J-Cut（声先画后）/ L-Cut（画先声后）** 声画桥接标记，完整写入 `.otio`/`.xml`/`.edl`/`.csv` 并在 `preview_report.html` 中直观展示；同时修复局部返修时间轴标题，准确显示为 `混搭局部返修 (A剧情 + B卡点 + C字幕)`。
- **11 种 GPU/CPU 专业光影与流运动转场 + 非破坏高光 Halation 胶片光晕（`scripts/gpu_shader.py`、`scripts/effects.py`、`scripts/editor.py`）**：新增 **`light_leak_wipe`**（暖调黄金时刻 / 冷调黄昏滤色胶片漏光）、**`anamorphic_flare`**（提取高光水平拉伸宽银幕镜头光斑）与 **`impact_shake_rgb`**（鼓点指数阻尼弹簧震动 + 径向 RGB 色散）；新增第 6 套经 Khronos `glslangValidator` 校验的 GLSL 着色器 **`ATMOSPHERE_LIGHT_FRAG_GLSL`**，提供可选非破坏高光 **Halation 胶片光晕与微暗角（`--lighting-fx`）**（仅对 `luma > 0.72` 高光做 Screen 混合，暗部动画黑线保持 100% 锐利不发灰）。
- **多轮严苛自检全部通过**：**64/64 自动化测试零跳过通过**，完成全 6 套 GLSL 校验、10 场景对抗光流压测、4 架构 DirectML ONNX 实测、4K HDR《你的名字。》实片渲染 + 关键转场/光晕/歌词抽帧目测质检 + 真实 `.bat` 命令行与 Edge 浏览器整页截图复核。

---

## Anime MAD Editor v1.4.4 — Cross-Platform GPU Shaders (All GPUs/OSes & Codex), GPU GLSL & Persistent ONNX Optical Flow, 404-Free HTTP 206 Dashboard & Visual Benchmark Viewer

### English
- **Universal Cross-Platform OpenGL GLSL GPU Shader Engine (`scripts/gpu_shader.py`)**: Works out of the box with ZERO extra `pip` packages across **Windows (Win32 WGL — NVIDIA / AMD / Intel)**, **Linux (Headless EGL `libEGL.so.1` — NVIDIA / AMD Mesa / Intel Mesa, skipping `llvmpipe`)**, **macOS (Headless CGL `OpenGL.framework` 3.2/3.3 Core — Apple Silicon & Intel)**, plus optional **`moderngl`** and fast ROI CPU fallback. Runs **5 Khronos `glslangValidator`-verified GLSL 330 shaders**: all 8 transitions (`spin_whip`, `whip_pan`, `zoom_blur` in/out, `match_flash`, `scale_flow`, `motion_push`, `optical_bloom`, `luma_dissolve`), all 6 composites, sticky-VRAM `u_opacity` lyric blending, and new **GPU 7×7 structure-tensor dense Lucas-Kanade optical flow (`OPTICAL_FLOW_LK_FRAG_GLSL`)**.
- **Live-Probed Universal FFmpeg Hardware Pipeline & Codex `check-gpu` Readiness (`scripts/gpu_shader.py`, `scripts/editor.py`)**: Live-tests BOTH hardware decode (`cuda` / `d3d11va` / `dxva2` / `videotoolbox` / `vaapi` / `qsv`) and hardware encode (`h264_nvenc` / `h264_amf` / `h264_qsv` / `h264_videotoolbox` / `h264_mf` / `libx264`) on real synthetic clips so AMD/Intel machines never mistakenly select CUDA. Added `scripts/editor.py check-gpu` for instant Codex/CLI GPU verification and viewable `gpu_benchmark.html` / `.txt` / `.json` output; removed all machine-specific paths and fixed final-tail lyric flushing.
- **Anime-Aware Multi-Body, Rotational, Zoom & Persistent ONNX Optical Flow (`scripts/optical_flow.py`, `scripts/ort_bridge.py`, `scripts/_ort_node_bridge.mjs`)**: Combines Log-Polar Fourier-Mellin Transform, 4-level GPU GLSL / NumPy pyramidal dense LK (or OpenCV DIS), anime flat-sky structure-tensor texture gating, 4-quadrant curl & radial consistency, 6px border-clamping guards, and persistent NDJSON IPC ONNX Runtime worker (loads `.onnx` once onto DirectML/CUDA/CoreML/CPU, auto-detects static NeuFlow v2 dimensions and Torchvision RAFT `[-1, 1]` vs NeuFlow `[0, 1]` normalization). Reliably separates horizontal & vertical opposing runners, slow/fast rotation (`spin_whip`), zoom in/out (`zoom_blur`), 70% flat-sky pans (`whip_pan`), and static blinking dialogue (`hard_cut`).
- **404-Free Offline HTML5 Review Dashboard & Benchmark Viewer (`scripts/preview_server.py`)**: Permanently fixed the Windows `.bat` `%~dp0` trailing-backslash quote-escaping HTTP 404 bug by switching to `pushd "%~dp0"` + `--dir "."`, portable Python/server fallback, `/` root redirect, pre-launch file verification, `--self-test` HTTP 200/206 check, POSIX `.sh` launcher, and self-contained `gpu_benchmark.html` + `gpu_benchmark.txt` reports (for Windows PCs without `.json` file association).
- **Zero-skip verification**: All **63/63 automated tests pass with 0 failed, 0 errors, 0 skipped**.

### 日本語
- **全 OS・全 GPU 対応ネイティブ OpenGL GLSL シェーダーエンジン（`scripts/gpu_shader.py`）**：追加 `pip` ゼロで Windows WGL（NVIDIA/AMD/Intel）・Linux 無頭 EGL（NVIDIA/AMD/Intel Mesa）・macOS 無頭 CGL（Apple Silicon/Intel）・任意 `moderngl` に対応。Khronos `glslangValidator` 検証済みの 5 本の GLSL 330 シェーダー（全 8 種トランジション・6 種合成・粘着テクスチャ歌詞混合・新 **GPU 構造テンソル密光流**）を標準オンで稼働します。
- **実測プローブ式 FFmpeg ハードウェア加減速＆Codex `check-gpu` 診断**：デコード・エンコード双方を実ストリームでテストして AMD/Intel 機での CUDA 誤選択を防止し、Windows 汎用 `h264_mf` や macOS `h264_videotoolbox` にも対応。`scripts/editor.py check-gpu` で Codex / CLI から 1 秒確認と `gpu_benchmark.html` 生成が可能です。
- **アニメ特化・多主体/回転/ズーム＆永続 ONNX 深層光流（`scripts/optical_flow.py` / `ort_bridge.py`）**：4 層 GPU/NumPy ピラミッド密光流＋テクスチャ重み付け（70% 単色空パンの誤判定防止）＋4 象限旋度/放射整合性＋永続 `onnxruntime-node` ワーカー（NeuFlow v2 静的サイズと RAFT `[-1, 1]` 前処理を自動判定）を実装しました。
- **404 完全解消 HTTP 206 試写台＆可視化ベンチマーク（`scripts/preview_server.py`）**：Windows `.bat` の `%~dp0` 末尾バックスラッシュ起因の 404 バグを `pushd "%~dp0"`＋`--dir "."` で根治し、`/` リダイレクトと `.json` 未関連付け環境でもそのまま開ける `gpu_benchmark.html` / `.txt` を追加しました。全 **63/63 自動テスト（スキップ 0）** 合格。

### 中文
- **全平台/全显卡厂商原生 OpenGL GLSL GPU Shader 引擎（`scripts/gpu_shader.py`）**：确保**每个人（Windows / Linux / macOS · NVIDIA / AMD / Intel / Apple Silicon）及 Codex 启用本 Skill 时默认直接用显卡**，零额外 `pip` 依赖——按系统自动接入 Windows WGL（`opengl32.dll`）、Linux 无头 EGL（`libEGL.so.1`，自动跳过 `llvmpipe` 软件光栅）、macOS 无头 CGL（`OpenGL.framework` 3.2/3.3 Core）或可选 `moderngl`，无显卡/严格沙盒自动安全回退高速 CPU ROI。内置 5 套经 Khronos `glslangValidator` 静态校验的 GLSL 330 着色器：8 种转场（含 `spin_whip` 与 `zoom_blur` 推/拉双向）、6 种分屏遮罩、粘性纹理 + `u_opacity` 歌词混合，以及新增的 **GPU 7×7 结构张量稠密 Lucas-Kanade 光流着色器（`OPTICAL_FLOW_LK_FRAG_GLSL`）**。
- **实测探针式 FFmpeg 全厂商硬件编解码 & Codex `check-gpu` 一键自检（`scripts/gpu_shader.py`、`scripts/editor.py`）**：启动时对真实合成视频流**实测探测硬件解码**（`cuda` / `d3d11va` / `dxva2` / `videotoolbox` / `vaapi` / `qsv`，彻底修复之前未实测导致 AMD/Intel 电脑误选 CUDA 的隐患）与**硬件编码**（`h264_nvenc` / `h264_amf` / `h264_qsv` / `h264_videotoolbox` / `h264_mf` / `libx264`）；新增 `scripts/editor.py check-gpu` 供 Codex 与用户 1 秒核验显卡接入并输出可视化基准页；清除全部本机硬编码路径，并修复时间轴尾部剩余帧遗漏歌词叠加的边界 Bug。
- **动画特化多主体/旋转/缩放与持久化 ONNX 深度光流引擎（`scripts/optical_flow.py`、`scripts/ort_bridge.py`、`scripts/_ort_node_bridge.mjs`）**：升级至 4 层粗到精 GPU GLSL / NumPy 金字塔稠密光流 + 动画平涂天空纹理能量加权 + 4 象限旋度与径向一致性判别 + 6px 边沿钳位隔离，精准分离**横/纵双角色反向奔跑（`opposing_multi` 180°）**、**慢速/高速镜头旋转（`spin_whip`）**、**推近/拉远缩放（`zoom_blur` in/out）**、**70% 平面天空摇镜（`whip_pan`）**与**人物眨眼静镜（`static`）**；ONNX 桥接升级为常驻进程 NDJSON Worker（模型仅加载一次到 DirectML/CUDA/CoreML 显存），自动适配 NeuFlow v2 固定输入尺寸与 `[0, 1]` 归一化、Torchvision RAFT `[-1, 1]` 归一化（支持 `--flow-norm` 指定）。
- **根治离线 HTML5 审片台 404 与 `gpu_benchmark.json` 无法直接打开问题（`scripts/preview_server.py`）**：彻底修复 Windows `.bat` 中 `--dir "%~dp0"` 尾反斜杠转义双引号引发的 `HTTP 404: File not found`，改用 `pushd "%~dp0"` + `--dir "."` + 便携式 Python/服务回退 + 路径清洗 + `/` 自动重定向 + `--self-test` 200/206 自检；同步生成浏览器双击即看的 **`gpu_benchmark.html`** 与记事本可读的 **`gpu_benchmark.txt`**。
- **全量 63/63 自动化测试零跳过通过**：覆盖 5 套 GLSL 着色器校验、全平台 GPU/光流矩阵、NeuFlow/RAFT 持久化 DirectML 推理、真实中文含空格路径 `.bat`/HTTP 206 测试与 `check-gpu` CLI 实测。

---

## Anime MAD Editor v1.4.1 — Non-Blocking Japanese PV Typography, Optical-Flow AMV Transitions & Offline Review Dashboard

### English
- **Zero dark boxes / zero dark oval blobs (`scripts/lyrics_engine.py`)**: Completely removed the dark scrim oval (`use_scrim`) that could muddy character faces. Replaced with Aegisub/Japanese-PV 3-layer glyph-hugging rendering (offset soft drop shadow + tight 1–2px contour + scene-accent bloom) plus **Adaptive Ink Polarity** (`dark_on_light`: crisp deep indigo-charcoal ink with luminous white contour on blinding snow/paper/sky `luma >= 0.62`), and stroke-perimeter WCAG 2.1 measurement (`dark_box_count: 0`).
- **Multi-frame shot-boundary union saliency & Japanese outer-rail *Tategaki* (`縦書き`)**: Samples up to 4 frames spanning ALL timeline shots overlapped by each lyric cue so a mid-lyric cut never lands text on a character's face. Restricts auto-layout strictly to outer safe channels (`bottom_cinema`, `right_tategaki`, `left_tategaki`, sky-gated `top_sky_strip`), keeping the central 72% unobstructed, with authentic vertical punctuation substitution (`ー→｜`, `…→⋮`, `「→﹁`), close-up scale moderation, exact pre-measured non-overlapping secondary ZH/EN line spacing, and outer-rail occlusion protection (foreground occlusion applies only to center-stage display titles, never chewing holes in reading subtitles).
- **Optical-flow AMV transitions, edge-flash cleaner & macro energy-arc pacing (`scripts/effects.py`, `scripts/timelines.py`, `scripts/editor.py`)**: Added `clean_clip_edges` (detects and fixes stray 1–2 frame neighbor-shot cut leaks automatically), pure-NumPy 2D FFT phase-correlation motion estimation (`estimate_motion_direction`), and three pro AMV flow transitions — `whip_pan` (directional 7-tap motion-blur streak + Motion-Tile reflected slide along measured motion direction), `zoom_blur` (4-scale radial zoom blur), and `match_flash` (crisp beat exposure cut) — scheduled along a computed song energy arc (`quiet` / `build` / `climax`).
- **Offline HTML5 preview & QC dashboard (`preview_report.html`)**: Automatically generated by `propose` and `revise` with zero external CDN links, embedded `<video>` players, NLE exchange links, WCAG/dark-box/tategaki badges, and full expandable shotlists.

### 日本語
- **黒枠・黒霧オーバルの完全廃止（`scripts/lyrics_engine.py`）**：顔の視認性を損ねる半透明の黒楕円（`use_scrim`）を全面廃止し、文字輪郭に密着する 3 層構造（ドロップシャドウ＋細身クッキリ輪郭＋シーン強調グロウ）および明背景向け**適応ダークインク極性**（雪・紙・白空で濃紺インク＋白輪郭へ自動切替）、輪郭外周リングベースの WCAG 2.1 計測を導入しました（`dark_box_count: 0`）。
- **複数ショット跨ぎ結合顕著度＆外縁縦書き（`縦書き`）**：歌詞区間に重なる全カットを最大 4 フレーム抽出して最大値合成し、途中のカット切替で人物の顔に文字が乗る事故を防止。自動配置を外縁セーフ帯（`bottom_cinema`・`right_tategaki`・`left_tategaki`・空限定 `top_sky_strip`）に厳格化し、縦書き用約物変換（`ー→｜`、`「→﹁` 等）、クローズアップ時の控えめな縮小、日中英副行の重複ゼロ行間計算、および外縁読書字幕への誤遮蔽ガードを追加しました。
- **光学フロー連動 AMV トランジション・雑フレーム除去・エネルギー弧設計（`scripts/effects.py` / `timelines.py` / `editor.py`）**：カット端の 1〜2 フレーム漏れを自動修復する `clean_clip_edges`、純 NumPy 2D FFT 位相相関による動き方向推定 `estimate_motion_direction`、および実運動方向連動 `whip_pan`（方向性モーションブラー＋ミラー端処理）・`zoom_blur`（放射ズームブラー）・`match_flash`（打音露出フラッシュ）を追加。楽曲のエネルギー帯（`quiet` / `build` / `climax`）に合わせて自動配分します。
- **完全オフライン HTML5 試写ダッシュボード（`preview_report.html`）**：外部通信ゼロで A/B/C プレビュー再生、NLE 交換リンク、WCAG/黒枠ゼロ/縦書き指標、全カット一覧を一括確認できます。

### 中文
- **彻底告别黑块与黑雾椭圆（`scripts/lyrics_engine.py`）**：彻底移除 v1.4.0 中会糊住人物脸部的半透明黑雾底衬（`use_scrim`），改用借鉴 Aegisub 与日系动画 PV 的 **3 层贴字无黑框架构**（柔化偏移投影 + 紧贴字形的 1–2px 锐利描边 + 随画面主色微发光）+ **极亮画面自适应深墨字**（白纸/雪地/亮空 `luma >= 0.62` 时自动切换深靛墨字 + 纯白轮廓，无需加任何黑底），并升级为基于描边外周环的 WCAG 2.1 对比度实测（`dark_box_count: 0`）。
- **跨镜头多帧联合显著性采样 & 日系外侧竖排（`縦書き`）**：每条歌词不再只抽中点 1 帧，而是横跨该歌词覆盖的全部剪辑镜头采样最多 4 帧并取像素级最大值联合显著图，杜绝“切镜后字幕留在下个镜头人物脸上”；自动排版严格限定在画面中央 72% 以外的安全通道（`bottom_cinema`、`right_tategaki`、`left_tategaki`、仅纯空允许的 `top_sky_strip`），内置正规竖排标点转换（`ー→｜`、`…→⋮`、`「→﹁` 等）、特写轻缩字号、多语副行零重叠行距预测量、未唱字保白防发灰修正，以及**外缘阅读字幕防误遮挡保护**（避免桌面笔筒/袖子把外缘歌词啃出缺口，前景遮挡仅用于舞台中央大字演出）。
- **专业 AMV 流运动转场、边界杂帧自动清理与全曲能量弧（`scripts/effects.py`、`scripts/timelines.py`、`scripts/editor.py`）**：新增 `clean_clip_edges`（自动检测并修掉镜头首尾 1–2 帧相邻镜头闪帧泄露）、纯 NumPy 2D FFT 相位相关运动方向估计（`estimate_motion_direction`），以及三类专业 AMV 流运动转场——`whip_pan`（7 抽头方向性动态模糊 + 镜像延边顺势甩镜）、`zoom_blur`（4 尺度径向缩放模糊冲击）与 `match_flash`（利落鼓点暖白曝光闪切），并基于歌曲宏观能量弧线（`quiet` / `build` / `climax`）自动匹配剪辑与转场强度。
- **纯离线 HTML5 试剪审片台（`preview_report.html`）**：`propose` 与 `revise` 自动生成零外链暗色审片页，集成 `<video>` 对比播放、`.otio`/`.xml`/`.edl`/`.csv` 下载入口、WCAG/黑框数为 0/竖排统计与可展开分镜表；并补充了输入音视频路径前置校验。

---

## Anime MAD Editor v1.4.0 — Kinetic Lyrics & Visual Design Engine

### English
- **Character/word time alignment & audio-reactive typography (`scripts/lyrics_engine.py`, `scripts/lyrics_cli.py`)**: Supports Enhanced LRC (`<mm:ss.xx>`), JSON, standard LRC, and multilingual SRT; aligns tokens using 10ms vocal-band RMS and nearby musical onsets when only line timestamps are supplied.
- **Volume-driven font size & drum-driven font weight**: Scales typography dynamically by local RMS loudness (`0.84x–1.24x`) and boosts OpenType Variable Font `wght` axes (`520 → 820`) plus subtle beat pops on observed drum hits.
- **Subject-aware layout, curved/3D transforms & offline foreground occlusion**: Avoids character faces/subjects via offline saliency layout across 6 safe zones; supports `arc_up`, `arc_down`, `wave`, `rotate`, and 8-parameter 3D projective perspective warps (`perspective_left/right/tilt`); adds confidence-gated offline foreground subject occlusion (`--occlusion`) so subjects can stand cleanly in front of lyrics.
- **Trilingual (ZH/JA/EN), palette matching, WCAG 2.1 QC & OpenType font license audit (`scripts/fonts_license.py`)**: Renders synchronized Chinese/Japanese/English tiers harmonized to scene dominant colors; verifies pixel-level WCAG 2.1 contrast (`>= 4.5:1`), safe margins and CPS with automatic feathered elliptical mist remediation; parses real embedded SFNT `name` and `cmap` tables to classify commercial/open licenses (SIL OFL / Apache / MIT vs proprietary OS vendor EULAs) and script coverage.

### 日本語
- **文字・単語単位の同期と音楽連動タイポグラフィ（`scripts/lyrics_engine.py` / `lyrics_cli.py`）**：拡張 LRC・JSON・多言語 SRT に対応し、行時刻のみの場合も 10ms ボーカル帯域エネルギーと近傍打音から文字単位の時刻を自動配分します。
- **音量連動サイズ・打音連動ウェイト**：区間音量に応じて文字サイズを滑らかに変化させ、打音位置で可変フォント（Variable Font `wght` 軸 520→820）の太さと弾むようなアクセントを自動付与します。
- **人物回避レイアウト・弧/回転/3D 透視・オフライン人物遮蔽**：オフライン顕著度解析で人物と重なりにくい領域を選び、弧・波・回転・射影 3D 透視変換および信頼度ゲート付き人物遮蔽（`--occlusion`）に対応しました。
- **日中英 3 言語・主色調連動・WCAG 2.1 検証・フォントライセンス検査（`scripts/fonts_license.py`）**：画面主色調に合わせた光彩・装飾線、WCAG 2.1 コントラスト計測と自動フェザー補正、OpenType `name`/`cmap` バイナリ解析による商用ライセンス分類と 3 言語字形網羅チェックを追加しました。

### 中文
- **歌词逐字对齐与声画联动排版（`scripts/lyrics_engine.py`、`scripts/lyrics_cli.py`）**：支持增强型 LRC（`<mm:ss.xx>`）、JSON、标准 LRC 与多语 SRT；仅提供行级时间戳时，基于 10ms 人声频段能量与邻近起音自动分配逐字时长。
- **音量驱动字号 & 鼓点驱动字重**：按局部 RMS 音量平滑缩放字号（`0.84x–1.24x`），在实测鼓点落拍处真正驱动 OpenType 可变字体 `wght` 轴（`520 → 820`）并叠加轻弹性落拍缩放。
- **人物位置自动排版、弧形/旋转/3D 透视与离线人物遮挡**：通过离线肤色/边缘/背景对比显著图自动避让人物主体；支持 `arc_up`、`arc_down`、`wave`、`rotate` 与真 8 参数 3D 透视投影变换；支持带置信度门槛的纯离线前景人物遮挡字幕（`--occlusion`），复杂画面自动优雅回退前置，避免毛边。
- **中日英三语、画面主色调匹配、WCAG 2.1 可读性修复与字体许可审计（`scripts/fonts_license.py`）**：同步排布中日英多语层级并提取画面主色调与强调色；像素级实测 WCAG 2.1 对比度（`>= 4.5`）、安全边距与阅读速度（CPS），极亮画面自动启用柔和椭圆羽化雾层修复；纯 Python 解析 OpenType `name`/`cmap` 表，准确区分 SIL OFL 等开源商用字体与系统专有 EULA（含防止 Segoe UI 附带子模块 MIT 声明误判），同时核查三语字形覆盖率。

---

## Anime MAD Editor v1.3.0 — Auto-Editing, Preview Rendering, Partial Revision & NLE Exchange

### English
- **Independent auto-editing & 3×15s preview engine (`scripts/timelines.py`, `scripts/effects.py`, `scripts/editor.py`)**: Automatically builds three contrasting timelines (`A` Narrative, `B` Action & Beat Sync, `C` Typography & Visual Design) over the best 15-second audition window and renders `A-v01.mp4`, `B-v01.mp4`, and `C-v01.mp4` with peak-limited synced audio (`alimiter`) and automatic HDR→Rec.709 SDR tonemapping on HDR sources.
- **Action-match transitions, Bezier speed ramps, split-screens/masks & shot deduplication**: Implements `scale_flow`, `motion_push`, `optical_bloom`, and `luma_dissolve`; true-`1.00x`-anchored C² Bezier speed ramps (`fast_in`, `fast_out`, `impact_breath`, zero AI frame interpolation); multi-source `split_2h`, `split_2v`, `split_3v`, `mask_diag`, `mask_circle`, and `mask_letterbox`; and `ShotLedger` non-overlapping shot deduplication.
- **Surgical partial revision, hybrid remixing & checkpoint/resume**: Supports cross-plan directives (e.g. Plan A story + Plan B beats + Plan C subtitles on 30–45s), reusing 100% of untouched clips straight from SHA-256 cache; atomic `checkpoint.json` + `--resume` recovers cleanly from interruptions.
- **Editable NLE project exchange (`scripts/exchange.py`)**: Exports OpenTimelineIO (`.otio`), FCP7/Premiere/DaVinci Resolve XML (`.xml` `xmeml` v4), CMX 3600 EDL (`.edl`), and formula-safe `.csv`.

### 日本語
- **独立自動編集＆15 秒試作エンジン（`scripts/timelines.py` / `effects.py` / `editor.py`）**：A/B/C の 3 案タイムラインを自動構築し、`A-v01.mp4`〜`C-v01.mp4` を自動書き出し。HDR 素材のみ Rec.709 SDR へ自動トーンマップし、音声は真ピーク制限付きで同期します。
- **アクションマッチ・ベジェ変速・分割/マスク・重複防止**：`scale_flow` / `motion_push` / `optical_bloom` / `luma_dissolve`、AI 補間なしの 1.00x 基準ベジェ変速、各種分割・幾何学マスク、および `ShotLedger` による重複カット防止を実装しました。
- **部分リテイク＆異案ミックス・中断再開**：30〜45 秒だけ A の構成＋B のカット＋C の字幕で再生成しつつ、未変更区間は SHA-256 キャッシュを 100% 再利用。`checkpoint.json` と `--resume` により中断から安全に再開できます。
- **編集可能な NLE 交換ファイル（`scripts/exchange.py`）**：OpenTimelineIO（`.otio`）、FCP7/Premiere/Resolve 用 `.xml`、CMX 3600 `.edl`、`.csv` を出力します。

### 中文
- **独立自动剪辑与 3×15 秒有声预览引擎（`scripts/timelines.py`、`scripts/effects.py`、`scripts/editor.py`）**：自动选取对比最鲜明的 15 秒乐段生成三套差异化时间轴（A 人物叙事 / B 动作卡点 / C 动态歌词与几何视效）并并行渲染 `A-v01.mp4`～`C-v01.mp4`；HDR 片源自动无损色调映射至 Rec.709 SDR，音频带防削波真峰值限幅与解码/黑场/响度自检。
- **动作匹配转场、真原画贝塞尔变速、分屏遮罩与镜头去重**：内置 `scale_flow` / `motion_push` / `optical_bloom` / `luma_dissolve` 转场、严格锚定 `1.00x` 的 C² 贝塞尔变速（零 AI 补帧）、多源分屏与几何遮罩（`split_2h` / `split_2v` / `split_3v` / `mask_diag` / `mask_circle` / `mask_letterbox`），以及 `ShotLedger` 区间防重机制。
- **跨方案局部返修与断点续作**：支持自然语言或参数指定“保留 A 方案的剧情，使用 B 方案的卡点和 C 方案的字幕，重新制作第 30 到 45 秒”，仅重建受影响区间，未改动切片 **100% 复用 SHA-256 缓存**；原子化 `checkpoint.json` 与 `--resume` 支持随时中断后零浪费续作。
- **可编辑 NLE 剪辑工程交换（`scripts/exchange.py`）**：同步导出 OpenTimelineIO（`.otio`）、FCP7 / Premiere Pro / DaVinci Resolve XML（`.xml` `xmeml` v4）、CMX 3600 EDL（`.edl`）及防公式注入 `.csv` 镜头表。

---

## Anime MAD Editor v1.2.1

### English

Music analysis keeps timestamps inside the requested range, prevents duplicate same-frame cuts and checks tempo transitions against nearby onsets. The offline report handles Windows line endings, narrow screens and active tabs.

Keep now bookmarks a shot without bypassing tags or exclusions. Pending or rejected shots stay out of the exported shortlist. If a visual model stops, the index remains available and the report identifies the first affected shot. Time exclusions omit frames from analysis. For strict no-read requirements, provide permitted clips separately.

Windows verification covered 38 automated tests. The included 15-second example produced 65 onset candidates, an estimate of 145 BPM and 19 shots. No pretrained vision model was evaluated.

### 日本語

指定区間の時刻と同一フレームの重複カットを修正しました。テンポ変化は近傍の打音で確認します。Windows の改行、狭い画面、タブの選択表示に対応しました。

採用しても必須タグや除外条件を維持します。要確認・除外カットは選定表に含めません。モデル停止時も索引と最初の失敗位置を残します。読み取り自体が禁止されている区間がある場合は、許可部分だけのファイルを使ってください。

Windows で自動テスト 38 件を実行しました。同梱の 15 秒作例は起音候補 65 件、推定 145 BPM、19 カットです。学習済みモデルの認識精度は未検証です。

### 中文

音乐标记限制在所选时间段内，同一帧只建议一次切镜，变速交界改用邻近起音校正。修复 Windows 报告测试、窄屏表格和当前标签页显示。

保留镜头时继续检查必选标签和排除项。选镜表不再混入已排除和待复核的镜头。模型中途失败会保留基础索引并标出首个受影响镜头。仅按标签检索时会注明证据来源。严格禁止读取的区间请使用只含许可部分的文件。

Windows 实测 38 项自动测试。随附的 15 秒样片检出 65 个起音候选、约 145 BPM、19 个镜头。结果仅代表该样片，未验证预训练视觉模型的识别准确率。

## v1.2.0 — Intelligent Shot Indexing, Semantic Classification & Combinatorial Retrieval

### English
- **Combinatorial shot retrieval (`matches`, `matches.csv`, `review_queue`, `review_queue.csv`)**: Preserves `--labels` and the full authorized `shots` index while adding repeatable `--find` (logical AND), `--exclude` (logical OR; never auto-relaxed on zero matches), `--motion`, `--min-duration`, `--max-duration`, and `--min-confidence`. Clearly separates visual exclusions (`--exclude`) from analysis exclusions (`--exclude-range`, omitted from the index and thumbnails).
- **Optional strictly-offline local visual backends (`scripts/vision.py`)**: Added real pluggable local backends for `onnx_clip` (ONNX Runtime, MIT), `transformers` (Hugging Face Transformers Apache-2.0 + PyTorch BSD-3-Clause, `local_files_only=True`), and `open_clip` (OpenCLIP, MIT), plus a deterministic `mock` test hook. Off by default (`--vision-backend none`), requires separate explicit confirmation (`--approved-vision` or separate interactive prompt), never downloads weights silently or calls cloud APIs, and gracefully preserves offline base analysis when optional dependencies or local weights are absent.
- **Evidence, multi-frame verification & human overrides**: Added per-shot `semantic_candidates` (label, source, calibrated score, evidence frame time, frame scores, review status, conflict flag), memory-bounded multi-frame verification on long shots (`--verify-frames`), and human review CSV re-import (`--review review.csv`) where manual confirmations and vetoes always override model reruns.
- **Offline shot-review workstation (`report.html`)**: Upgraded shots mode with Matches / Needs Review / All Shots tabs, multi-condition AND/Exclude/duration/review filters, clickable multi-frame evidence timestamp strips, manual Keep/Exclude and per-candidate confirm/veto buttons, vision status & sampling caveats, and local CSV export (`selected-shots.csv`, `review.csv`) with formula-injection protection.

### 日本語
- **複合条件による素材検索（`matches` / `matches.csv` / `review_queue` / `review_queue.csv`）**：従来の `--labels` と全許可カット一覧 `shots` を保持したまま、複数指定可能な `--find`（AND 条件）、`--exclude`（OR 除外・0 件一致でも自動緩和なし）、`--motion`、`--min-duration` / `--max-duration`、`--min-confidence` を追加しました。画面内容の除外（`--exclude`）と解析対象外の区間（`--exclude-range`、索引とサムネイルから除外）を明確に分離しています。
- **任意の完全オフライン視覚バックエンド（`scripts/vision.py`）**：`onnx_clip`（ONNX Runtime / MIT）、`transformers`（Hugging Face Transformers / PyTorch、`local_files_only=True`）、`open_clip`（OpenCLIP / MIT）の 3 種類の実バックエンドとテスト用モックを実装しました。初期設定オフで個別確認（`--approved-vision`）が必須、自動ダウンロード・クラウド推論なし、依存や重みがない場合は状態を明示してオフライン基本機能を維持します。
- **根拠フレーム・複数フレーム検証・手動優先**：各カットに `semantic_candidates`、長尺カットの複数フレーム検証（`--verify-frames`）、手動確認 CSV の再読込（`--review`）を追加。低スコアやフレーム間不一致は `review_queue` に分離され、手動の採用・却下は再実行しても上書きされません。
- **オフライン試写レポート（`report.html`）**：一致候補／要確認／全カットの切替、多条件フィルタ、複数証拠フレームの時刻ジャンプ、手動採用・除外・候補の承認/却下、選鏡表および再読込用 `review.csv` のローカル書き出しに対応しました。

### 中文
- **组合条件检索与时段筛除（`matches`、`matches.csv`、`review_queue`、`review_queue.csv`）**：完整保留旧 `--labels` 与全量已授权镜头索引 `shots`，新增可重复的 `--find`（全满足 AND）、`--exclude`（任一命中即排除，零命中绝不自动放宽）、`--motion`、`--min-duration` / `--max-duration`、`--min-confidence`。严格区分画面排除（`--exclude`）与跳过分析的时间段（`--exclude-range`，跳过分析，不生成缩略图）。
- **可选纯离线本地开源视觉分类（`scripts/vision.py`）**：接入 `onnx_clip`（ONNX Runtime / MIT）、`transformers`（Hugging Face Transformers / PyTorch，严格 `local_files_only=True`）、`open_clip`（OpenCLIP / MIT）三套真实本地后端与可控测试模拟后端；默认关闭（`--vision-backend none`），启用须单独确认（`--approved-vision` 或交互二次确认），绝不静默下载权重或联网推理，缺依赖或缺权重时保留全部离线基础功能并清楚提示状态。
- **证据帧、长镜头多帧核验与人工优先纠错**：每镜头新增 `semantic_candidates`（候选词、来源、分数、证据帧时间、多帧分值、复核状态与冲突标记）、授权区间内有界内存多帧核验（`--verify-frames`）及人工复核回读（`--review review.csv`），低分与多帧冲突自动进入 `review_queue`，人工确认/否决永远优先且重跑不覆盖。
- **离线审片工作台（`report.html`）**：画面报告升级为推荐候选 / 待复核 / 全部镜头三视图，支持多条件组合筛选、显示匹配与排除理由、点选多帧证据缩略图定位、手动保留/排除与候选确认/否决，并可在纯离线模式下导出选镜表 `selected-shots.csv` 与可重导入的 `review.csv`。

---

## v1.1.0 — Intelligent Music Rhythm Analysis & Precision Beat-Cutting

### English
- **Local tempo segmentation (`tempo_segments`, `tempo_segments.csv`)**: Replaced global-only pulse inference with sliding-window phase-locking + Viterbi decoding, exact changepoint refinement, and octave-continuity verification. Handles tempo changes (with or without pauses), distinguishes subdivision densification (8th/16th notes at constant tempo) from genuine tempo shifts, and leaves silence, sustained notes, and unmetered spans empty (`bpm: null`) without inventing beats.
- **Grounded cut suggestions (`cut_suggestions`, `cut_suggestions.csv`)**: Generates `cut`, `hold`, and `review` cues with localized reasons, frame numbers, optional end times, and strength scores. Added `--pacing {fast,balanced,long}` and `--min-cut` (strictly independent of `--gap`, never modifying observed `hits`). Every `cut` aligns within one frame of an observed onset; quiet pickups, unmetered hits, and tempo-transition accents are flagged `review`; sustained tones emit `hold` cues with audio-only slow-motion test window hints requiring visual frame verification.
- **Interactive trilingual HTML report**: Added independent layer visibility checkboxes (tempo segments, inferred beat grid, observed onsets, cut suggestions), four dedicated music views, score definitions, and local media seeking that preserves timecodes and frame numbers even when browser playback is unavailable.
- **Compatibility fix**: Fixed `scripts/subtitles.py` stream-listing parser to support both FFmpeg 6.x (`Output #0, null,` before `Stream mapping:`) and FFmpeg 7+/9+ ordering.

### 日本語
- **区間テンポ推定 (`tempo_segments`, `tempo_segments.csv`)**：単一の全体 BPM に代わり、スライディング窓の位相ロックと Viterbi 復号、境界の精密探索、オクターブ連続性検査を導入しました。テンポ変化や休止に対応し、同テンポでの音符細分化（8 分・16 分音符化）と実際の変速を区別します。無音・持続音・根拠不足の区間は `bpm: null` のままにし、拍を捏造しません。
- **根拠に基づくカット提案 (`cut_suggestions`, `cut_suggestions.csv`)**：`cut`・`hold`・`review` の各提案を理由・フレーム番号・終了時刻（保持区間）・強度付きで出力します。`--pacing {fast,balanced,long}` と `--min-cut` を追加し、`--gap` と独立させ、実測 `hits` を変更しない設計としました。持続音には「スロー試用候補」の音声目安と作画枚数確認の注意を付記します。
- **三言語オフライン HTML レポート**：区間テンポ・推定拍・検出打音・カット提案の個別表示切替、4 種類の表ビュー、スコア説明、および再生不可環境でも時刻とフレーム番号を確認できるローカル試聴シークに対応しました。
- **互換性修正**：`scripts/subtitles.py` のストリーム解析を FFmpeg 6.x と FFmpeg 7+/9+ の両方の出力順序に対応させました。

### 中文
- **分段节拍识别（`tempo_segments`、`tempo_segments.csv`）**：在保留旧字段的基础上新增滑动窗口相位锁定 + Viterbi 路径解码、无停顿变速切点精修与倍速/半速连续性核验，准确识别变速与停顿，区分恒速音符加密与真实变速；静音、延音与证据不足区间输出 `bpm: null`，不强行补拍。
- **精准卡点与剪辑建议（`cut_suggestions`、`cut_suggestions.csv`）**：输出带理由、帧号、起止时间与强度的 `cut` / `hold` / `review` 建议。新增 `--pacing {fast,balanced,long}` 与 `--min-cut`（独立于起音检测 `--gap`，绝不删改实测 `hits`）。所有 `cut` 严格落在实测起音一帧范围内；弱起、无拍区间与变速边界标为 `review`；长音段输出 `hold` 并明确标注“可试慢放区间（仅音频提示，需复核原片帧数与运动）”。
- **三语离线交互报告升级**：音乐报告新增分段节拍、推算拍格、实测起音、剪辑建议四套独立图层开关与独立明细表，支持点击后在用户自选本地音源中跳转定位，无法解码播放时仍可查时间码与帧号，并附置信度与强度含义说明。
- **兼容性修复**：修复 `scripts/subtitles.py` 在 FFmpeg 6.x 与 FFmpeg 7+/9+ 不同段落顺序下的字幕轨解析兼容性问题。

---

## v1.0.0 — Initial Release
- Baseline Codex Skill workflow, three written proposals, 15s preview flow, opt-in local music/shots analysis, subtitle track check/strip tool, and trilingual documentation.
