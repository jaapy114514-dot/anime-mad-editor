# 编写本 Skill 的参考资料

以下按“实际运行依赖 / 仅供选装 / 只读与架构参考”严格分开列明。参考开源项目、学术论文或公开文档不代表原作者参与、授权或背书，也不自动算作新客户项目的浏览记录。

## 1. 创作方法与专业剪辑参考（只读参考）

v1.6.1 补入第二批 32 支参考的本地测量和重点片段复核。可回查的[动作与声音](montage.md)及[排版片段](montage.md)只记录相关窗口。覆盖按实际抽样与局部复听理解，不推定全片逐帧验证。声音设计另参考 [Jennifer Walden 对 Craig Henighan 与 Jill Purdy 的访谈](https://www.asoundeffect.com/caught-stealing-sound/)，对比度概念参考 [W3C 说明](https://www.w3.org/WAI/WCAG21/Understanding/contrast-minimum.html)。这些资料不会触发联网请求或代表无障碍认证。

v1.6.0 的 [15 支参考片与 16 个观察窗口](montage.md) 来自用户提供的本地文件。曾做全片自动筛查和选段听看。作品、作者或发布方按本地文件名整理，未逐一核验网页署名。均为只读参考，运行时无需访问。

《水金地火木土天アーメン》 《你的颜色》剧中歌歌词 PV、《in the pocket》 Mr.Children ×《你的颜色》、《デビルじゃないもん》 DECO*27 × ピノキオピー feat. 初音ミク、《劣等上等》 Giga feat. 鏡音リン・レン、《エゴロック · long ver.》 すりぃ feat. 鏡音レン、《メズマライザー》 サツキ feat. 初音ミク・重音テトSV、《バグ》 25時、ナイトコードで。 × 鏡音レン、《Useless Angel》 ナナヲアカリ · English ver.、《ポジティブ☆ダンスタイム》 キノシタ feat. 音街ウナ・鏡音リン、《ラグトレイン》 稲葉曇 feat. 歌愛ユキ、《VORTEX》 《时光代理人 第二季》片头曲 · MadeByBilibili、《GOTCHA! · Acacia》 Pokémon × BUMP OF CHICKEN、《The Colors Within · Official Trailer》 《你的颜色》英文预告、《LilaS × 86》 SawanoHiroyuki[nZk] · Honoka Takahashi、《Avid × 86》 SawanoHiroyuki[nZk] · mizuki。

### v1.0–v1.2 基础创作与混音参考（访问日期：2026-12-13）
- [AMV JAPAN｜Pluvia 访谈](https://amv-japan.org/column/interview-pluvia)：借鉴“先从有明确想法的核心镜头填时间轴，再补中间衔接”的选镜顺序。
- [AMV JAPAN｜津名访谈](https://amv-japan.org/column/post-37274)：借鉴长镜停留感与强音画同步的对比，设计人物叙事与动作节奏两类试剪方向。
- [AMV JAPAN｜mizugorou_753《歌詞シンクロ論 Vol.１》](https://amv-japan.org/column/sinkurovol1)：借鉴只把最有信息量的镜头留给歌词核心词的思路。
- [森泽 Morisawa｜动效设计师 UDON 访谈](https://note.morisawa.co.jp/n/nbfcb2c54ec9e)：参考按角色、歌声和曲调选字并让字形呼应词义的设计原则。
- [Adobe Help Center｜Premiere 音乐自动避让说明](https://helpx.adobe.com/premiere/desktop/add-audio-effects/adjust-volume-and-levels/automatically-duck-audio.html)：参考对白压低幅度与平滑渐变机制。

### v1.4.1 无遮挡日系 PV 字幕与专业 AMV 流运动转场参考（访问日期：2026-12-15）
- **日系动画 PV 竖排（`縦書き`）与无遮挡构图规范**：[W3C Requirements for Japanese Text Layout (JLREQ)](https://www.w3.org/TR/jlreq/) 与 [Adobe InDesign 日本語縦組み排版指南](https://helpx.adobe.com/jp/indesign/using/vertical-text.html)。用于 `scripts/lyrics_engine.py` 的中心 72% 避脸保留区、`right_tategaki`/`left_tategaki` 外侧纵书与 `VERTICAL_PUNCT_MAP`。
- **Aegisub / ASS 无黑框多层描边与发光技巧**：[Aegisub 官方 ASS 样式文档](https://aegisub.org/docs/latest/styles/)。用于彻底废除黑雾底衬，改用 3 层贴字描边 + 极亮画面自适应深墨字（`dark_on_light`）。
- **专业 AMV Flow Motion / 匹配剪辑 / 甩镜与缩放模糊**：[StudioBinder｜Match Cuts & Creative Transitions](https://www.studiobinder.com/blog/match-cuts-creative-transitions-examples/)、[Adobe｜Match Cut & Action Continuity](https://www.adobe.com/creativecloud/video/post-production/cuts-in-film/match-cut.html)。用于 `whip_pan`、`zoom_blur`、`spin_whip` 与 `match_flash`。

### v1.4.4 全平台 GPU Shader 加速、GLSL 结构张量光流与多主体/旋转/ONNX 深度光流技术参考（访问日期：2026-12-15）
- **NeuFlow v2 与 Torchvision RAFT ONNX 预处理规范**：
  - Zhiyong Zhang et al., *NeuFlow v2: Push the Efficiency-Accuracy Frontier of Optical Flow*（[arXiv](https://arxiv.org/)）及 [ibaiGorordo/ONNX-NeuFlowV2-Optical-Flow](https://github.com/ibaiGorordo/ONNX-NeuFlowV2-Optical-Flow)（`[0, 1]` 归一化、RGB NCHW `[1,3,H,W]` 与固定输入分辨率特征）；[PyTorch / Torchvision Optical Flow RAFT 官方文档](https://pytorch.org/vision/main/models/raft.html)（`[-1, 1]` 输入区间 `(img/255)*2 - 1` 与宽高 8 整除要求）。用于 `scripts/optical_flow.py` 中 `OnnxOpticalFlowBackend` 自动匹配静态/动态输入尺寸、自动区分 RAFT（`neg_one_one`）与 NeuFlow（`zero_one` / `raw_255`）预处理，以及 `ort_bridge.py` 持久化 DirectML/CUDA/CoreML/CPU 推理服务。
- **GLSL 片元着色器结构张量稠密 Lucas-Kanade 光流**：
  - 结构张量（Structure Tensor）局部窗口加权最小二乘光流在 OpenGL GLSL 330 片元着色器中的离屏 FBO 实现思路（参考 [Brown University CS Optical Flow 讲义](https://cs.brown.edu/) 与公开 GLSL Lucas-Kanade 架构资料）。用于 `scripts/gpu_shader.py` 中新增的 `OPTICAL_FLOW_LK_FRAG_GLSL` 4 层金字塔 GPU 稠密光流着色器与动画平面背景纹理能量掩码。
- **跨平台无头 OpenGL 离屏上下文（Windows WGL / Linux EGL / macOS CGL）**：
  - [NVIDIA Technical Blog｜EGL Eye: OpenGL Visualization without an X Server](https://developer.nvidia.com/blog/egl-eye-opengl-visualization-without-x-server/)（Linux `libEGL.so.1` `EGL_OPENGL_API` + `EGL_PBUFFER_BIT` 无 X11 离屏 3.3 Core 上下文）、Apple CGL `OpenGL.framework`（`CGLChoosePixelFormat` + `kCGLOGLPVersion_3_2_Core` + `kCGLPFAAccelerated` 离屏 FBO 渲染），以及 [ModernGL](https://github.com/moderngl/moderngl) 独立上下文设计。用于 `scripts/gpu_shader.py` 实现全系统/全显卡厂商（NVIDIA / AMD / Intel / Apple Silicon）零 `pip` 原生 GPU 加速。
- **Fourier-Mellin 对数极坐标变换与矢量场散度/旋度分析**：
  - [scikit-image Registration & Log-Polar 文档](https://scikit-image.org/)（平移不变旋转与缩放估计）、Till Kroeger et al., *Fast Optical Flow using Dense Inverse Search* (ECCV 2016) 与 [OpenCV `cv::DISOpticalFlow` 官方文档](https://docs.opencv.org/)，以及二维矢量场散度（$\nabla \cdot \mathbf{v} = \partial u/\partial x + \partial v/\partial y$）与旋度（$\nabla \times \mathbf{v} = \partial v/\partial x - \partial u/\partial y$）四象限一致性判别。用于准确分离横纵双主体反向奔跑、快慢旋转（`spin_whip`）、推拉缩放（`zoom_blur`）与 70% 平面蓝天动画摇镜（`whip_pan`）。
- **FFmpeg 跨厂商硬件编解码管线**：
  - [NVIDIA FFmpeg Hardware Acceleration 文档](https://docs.nvidia.com/video-technologies/video-codec-sdk/12.0/ffmpeg-with-nvidia-gpu/index.html) 与 [FFmpeg HWAccelIntro Wiki](https://trac.ffmpeg.org/wiki/HWAccelIntro)（`cuda` / `d3d11va` / `dxva2` / `videotoolbox` / `vaapi` / `h264_nvenc` / `h264_amf` / `h264_qsv` / `h264_videotoolbox` / `h264_mf`）。用于 `detect_hw_pipeline` 实测探针（杜绝在 AMD/Intel 电脑上误选 CUDA）。
- **Khronos GLSL 静态校验**：[Khronos glslang](https://github.com/KhronosGroup/glslang) GLSL 330 Core 规范。

### v1.4.5 Brox+RANSAC 6-DoF 光流、前沿开源光流生态、叙事节奏与光影手法参考（访问日期：2026-12-15）
- **Brox 光照不变变分光流（亮度恒常 + 梯度恒常 $\gamma$）**：
  - Thomas Brox, Andrés Bruhn, Nils Papenberg, Joachim Weickert, *High Accuracy Optical Flow Estimation Based on a Theory for Warping* (ECCV 2004, Saarland University)。用于 `scripts/gpu_shader.py`（`OPTICAL_FLOW_LK_FRAG_GLSL`）与 `scripts/optical_flow.py` 的二阶导数梯度恒常项，防止动画闪光、曝光突变与光斑瞬间破坏光流追踪。
- **动漫光流基准与轮廓保持 / 前后向遮挡校验**：
  - Li Siyao et al., *AnimeRun: 2D Animation Visual Correspondence from Open Source 3D Movies* (NeurIPS 2022, [GitHub: siyao-lu/AnimeRun](https://github.com/siyao-lu/AnimeRun))。针对动画大片平涂色块与锐利轮廓间断的特性，在 `scripts/optical_flow.py` 中引入轮廓引导边缘保持双边滤波（`_edge_preserving_smooth`）与前后向循环一致性遮挡校验（`compute_fb_occlusion_mask`）。
- **RANSAC 6-DoF 仿射相机背景运动剥离与残差前景多目标分割**：
  - 公开计算机视觉运动补偿范式（RANSAC 6-DoF Affine Camera Ego-Motion Compensation & Residual Moving-Object Segmentation，参考 StackOverflow / NTNU / SCITEPRESS 运动目标检测文献）。用于 `scripts/optical_flow.py` 的 `decompose_camera_and_foreground`，即使在相机横摇或旋转背景下，也能剥离背景运动并独立分割出反向奔跑的前景角色。
- **开源深度光流模型接口规范（仅供用户自备本地 `.onnx` 时自动适配）**：
  - **SEA-RAFT**（ECCV 2024 Best Paper Candidate，Princeton Vision & Learning Lab，[GitHub: princeton-vl/SEA-RAFT](https://github.com/princeton-vl/SEA-RAFT)）：支持 `[-1, 1]` 归一化及多输出 `(flow, uncertainty)` 自动提取 2 通道光流张量；
  - **GMFlow / UniMatch**（CVPR 2022 / TPAMI 2023，[GitHub: autonomousvision/unimatch](https://github.com/autonomousvision/unimatch)）：支持 `[0, 255]`（`raw_255`）输入规范；
  - **NeuFlow v2**（[GitHub: neufieldrobotics/NeuFlow_v2](https://github.com/neufieldrobotics/NeuFlow_v2)）与 **Torchvision RAFT**。
- **视频教程、剪辑媒体与中文 MAD 创作文章（叙事节奏、视线引导、声画桥接与光影手法）**：
  - **起承转合四幕节奏、副歌前蓄力留白与动静结合（ASL 平均镜头时长曲线）**：Bilibili MAD/AMV 剪辑教学社区（起承转合结构、留白蓄力、情绪递进与静动对比）及 [StudioBinder｜Pacing & Rhythm in Film Editing](https://www.studiobinder.com/)。用于 `scripts/timelines.py` 的 `ki`/`sho`/`ten`/`ketsu` 四幕分段、`breath_before_drop` 副歌前留白与 ASL 动态加速曲线。
  - **Eye-Trace（视线焦点连贯）与 J-Cut / L-Cut 声画桥接**：[Artlist｜Match Cuts, J-Cuts & L-Cuts Complete Guide](https://artlist.io/blog/)、[Adobe Creative Cloud｜J-Cut & L-Cut Audio Bridges](https://www.adobe.com/creativecloud/video/discover/j-cut-l-cut.html) 与 Walter Murch / 黑泽明 / 乔治·米勒 Eye-Trace 视觉焦点衔接理论。用于 `estimate_visual_focus_and_lighting`、`_score_shot_for_segment` 与 `_plan_audio_bridge`。
  - **电影级光影转场与高光 Halation 光晕**：YouTube AMV 后期教学（After Effects Light Leaks / Optical Flares / Deep Glow / Halation / Impact Camera Shake + RGB Dispersion 工作流分解，屏幕滤色 Screen 混合保暗部线条锐利原则）。用于 `scripts/gpu_shader.py` 与 `scripts/effects.py` 的 `light_leak_wipe`、`anamorphic_flare`、`impact_shake_rgb` 及可选高光 Halation 光晕着色器 `ATMOSPHERE_LIGHT_FRAG_GLSL`。

## 2. 借鉴架构思想的开源项目（只读参考，非运行依赖）

以下开源项目在 v1.3.0–v1.4.5 设计期间查阅其公开架构与文档以借鉴设计范式，**本 Skill 均独立纯 Python/GLSL/FFmpeg 实现，未拷贝其源代码，也不要求用户安装它们**：

- **[OpenTimelineIO](https://github.com/AcademySoftwareFoundation/OpenTimelineIO)**（ASWF，Apache-2.0）：通用剪辑交换模型（`.otio`）。
- **[PySceneDetect](https://github.com/Breakthrough/PySceneDetect)**（BSD-3-Clause）：切点阈值与边界闪帧抑制思路。
- **[libass](https://github.com/libass/libass)**（ISC）与 **[Aegisub](https://github.com/Aegisub/Aegisub)**（BSD-3-Clause）：ASS 逐字卡拉 OK 与无黑框多层字形渲染思路。
- **[Remotion](https://github.com/remotion-dev/remotion)** / **[Remotion Skills](https://github.com/remotion-dev/skills)** 与 **[Motion Canvas](https://github.com/motion-canvas/motion-canvas)**（MIT）：帧级程序化合成、离线审片台交互与文档组织。
- **[ModernGL](https://github.com/moderngl/moderngl)**（MIT）与 **[ONNX-NeuFlowV2-Optical-Flow](https://github.com/ibaiGorordo/ONNX-NeuFlowV2-Optical-Flow)**（MIT）：离屏 OpenGL Shader 渲染架构与 NeuFlow v2 ONNX 张量接口规范。
- **[Anthropic Skills](https://github.com/anthropics/skills)** 与 **[Superpowers](https://github.com/obra/superpowers)**：技能文档结构与示例组织。

## 3. 实际使用的核心运行依赖与开发校验工具

- **核心本地依赖**：[FFmpeg](https://ffmpeg.org/)（LGPL/GPL）、[NumPy](https://numpy.org/)（BSD-3-Clause）、[Pillow](https://python-pillow.org/)（MIT-CMU），以及操作系统原生 OpenGL 驱动（Windows `opengl32.dll` / Linux `libEGL.so.1` / macOS `OpenGL.framework`）。
- **开发期与可选校验工具（日常剪辑无需安装）**：OpenAI [skill-creator](https://github.com/openai/skills/tree/main/skills/.system/skill-creator) / [skill-installer](https://github.com/openai/skills/tree/main/skills/.system/skill-installer)、[Khronos glslangValidator](https://github.com/KhronosGroup/glslang)（离线 GLSL 着色器语法校验）、[Node.js](https://nodejs.org/)（离线报告脚本自检）。

## 4. 仅供选装的第三方工具（默认关闭、绝不自动安装或下载）

- **可选本地视觉分类与深度光流推理后端**（详见 [vision.md](../vision.md) 与 [editing_engine.md](../editing_engine.md)）：
  - [ONNX Runtime](https://github.com/microsoft/onnxruntime)（Python `onnxruntime` 或 Node.js `onnxruntime-node`，支持 CPU / DirectML GPU / CUDA / CoreML，MIT）
  - [OpenCV](https://github.com/opencv/opencv)（可选 `cv2.DISOpticalFlow`，Apache-2.0）
  - [ModernGL](https://github.com/moderngl/moderngl)（可选跨平台 OpenGL 回退后端，MIT）
  - [Hugging Face Transformers](https://github.com/huggingface/transformers)（Apache-2.0）与 [PyTorch](https://github.com/pytorch/pytorch)（BSD-3-Clause）
  - [OpenCLIP](https://github.com/mlfoundations/open_clip)（MIT）
- **可选 GPT 动漫静图去噪**（详见 [quality.md](../quality.md)）：
  - 感谢 CXP-2024（B 站 UP 主 [hihihihi202](https://space.bilibili.com/3546568969947566)）开源 [gpt-anime-denoise](https://github.com/CXP-2024/gpt-anime-denoise)。仅用于客户显式指定的已有 GPT 动漫封面或插画静图去噪。

### v1.6.2 研究索引与同源/同构去重说明（P3-3）

以下仅作只读研究索引与统计去重记录，不将个案漏光、跨曲片尾或固定章节卡收为通用模板：

- **同源片段合并计权**：`E02` 与 `E03` 在高度重合的预告段落内合并计权，避免重复计数同一视觉事件。
- **同构作品分组记录**：`M1` 与 `M3` 归入同一相似结构组管理，不因结构相近重复叠加权重；`M3` 具有独立叙事作用的段落可单独保留作对照样本。

## 同曲与意识流参考

[EVA 与同曲、意识流参考索引](narrative.md)含 E01–E05、M1–M5、S1–S5 的作品、发布者、链接与复核时段。同曲组原始记录来自本地全片信号扫描和重点看片听音。M1 另有按 24 fps 复核的叠画、字卡、乐句与环境观察，按作品编号查询。
