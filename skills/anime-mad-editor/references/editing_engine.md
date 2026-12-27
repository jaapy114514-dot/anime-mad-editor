# 本地剪辑与工程交换 · 1.6.0

在 Skill 根目录运行。Python 3.10+，使用本机 FFmpeg 与 requirements.txt 的 NumPy、Pillow。先查看各子命令的 `--help`。下列示例假设用户已允许对应操作，素材覆盖指定区间，输出目录是本次工作目录。要求使用者事先安装依赖，不在剪辑时安装软件或下载模型。

```sh
python scripts/editor.py check-gpu --out gpu-check
python scripts/analyze.py music song.flac --out song --start 24 --end 100 --timeline-fps 24 --approved music --requirements none
python scripts/analyze.py shots film.mkv --out film --start 1780 --end 1920 --approved shots --requirements none
python scripts/editor.py propose --music-analysis song/analysis.json --shots-analysis film/analysis.json --video film.mkv --audio song.flac --start 83 --end 98 --out cut --approved edit
python scripts/editor.py revise --music-analysis song/analysis.json --shots-analysis film/analysis.json --video film.mkv --audio song.flac --timeline cut/plan-A.json --revise-range 88-91 --story-plan A --rhythm-plan B --subtitle-plan C --out retake --approved edit
python scripts/editor.py render --music-analysis song/analysis.json --shots-analysis film/analysis.json --video film.mkv --audio song.flac --timeline cut/plan-C.json --out final --lyrics cues.json --approved edit
python scripts/preview_server.py --dir cut --self-test
```

## 让动作或表情持续到读完

需要一段画面不被剪断时，先在新计划上试。把下例另存为 `keep.json`。`start` 与 `end` 是歌曲绝对秒，`reason` 与 `shot` 可省。镜头号只来自这次获准使用的分镜表，先核对镜头起点和长度，再填 `shot`。

```json
[{"start":84.20,"end":86.40,"reason":"保留抬眼到微笑的过程"}]
```

```sh
python scripts/editor.py propose --music-analysis song/analysis.json --shots-analysis film/analysis.json --video film.mkv --audio song.flac --start 83 --end 98 --plans B --keep-ranges keep.json --out held --approved edit
```

- 适用于 `propose` 或不带 `--timeline` 的 `render`。先显式选好音乐窗口。区间就近对齐输出帧，左闭右开，至少一帧。只移除内部剪点，边界可切。没有保护文件时沿用原有节奏。可加 `--no-render` 检查提案，届时还没有源画面跳变检测结果。
- `KEEP` 行同时列请求区间和实际镜头跨度。整镜按 1×、单画面处理，相邻切点用硬切，跳过首尾替帧。保留总帧数。保护不等于冻结，不锁字幕、声音或总片头尾淡入淡出。开关光效仍遵守授权。
- 复看实际源入点、动作和余量。脚本不会识别落地或微笑。`shot` 固定镜头号，从该镜头预留安全边距后开始，例 `{"start":84.20,"end":86.40,"shot":6}`。禁用、待审和过短的镜头不可强选。没有足够素材、解码不足或同一段指定了冲突的镜头号会报错。检查 `forced_reuse`，不要把重复当新镜头。
- 完成渲染后在 `render_stats.review_keep` 和对应镜头查疑似片源内切点。`out_frame` 从零计，`song_s` 可定位回听，`inside_range` 区分保护区内部与两端余量。每次从缓存重组也重查。闪光或高速动作可能误报，低对比切换可能漏报。先看提示前后几帧，再决定是否指定其他镜头。无提示仍要连看。
- 保存计划和 `recipe.json` 保留每镜的 `keep_ranges`。局部 `revise` 继承范围和指定镜头号，未指定编号时允许重新选镜。旧计划若要增加范围请重新规划。NLE 里要手工核对这些意图。

## 渲染和复核

- 时间线窗口和局部调整使用歌曲绝对秒，片源截取点使用影片绝对秒，输出帧从 0 开始，右端不含。旧报告可能缺少文件大小和时间基准，重用前手动核对源和时钟。`--no-render` 只导出提案。复用缓存需要同一输出目录，保留 checkpoint.json 和 cache。独立的 retake 目录用于隔离结果。返修自动向镜头边缘扩展，复查两端的声音、图形和文字。
- A 侧重人物，B 侧重拍点，C 侧重排版空间。没有歌词文件不会自动写词。可用人工标签 `scale:close`、`scale:medium`、`scale:wide`、`cast:名字`、`exit:left` 与 `enter:right`。拍点置信度、构图重心、冷热和运动方向只是排序线索。信息不足时宁可手工调片。
- 默认只出音乐。明确允许原声后，`--source-audio mix` 取首条原声，`center` 要求可用中置声道。引擎只在候选切点上叠短音，做淡变、压低音乐和限幅。J 提前入声，L 延后收声。检查片段中的环境声、对白内容、截字、口型、声峰和权利范围。不适合的地方移除时间线的 audio_bridge 再渲染。
- `--lighting-fx` 明确开启光晕与光效转场。关闭时漏光和耀斑等转为普通转场。禁用 AI 补帧。变速只取实际解码帧。默认交付路径会把 HDR 映射为 SDR，需要 HDR 母版时回到原片另行调色。
- 新计划默认 `--cadence preserve`，压缩时不拉长单帧重音。旧计划缺此字段及直接调用 Python 时默认 `balanced`，倾向减少曝光跳变。两者均限制索引偏离有效速度曲线不超过 1.5 源帧。查看 `effects.evaluate_ramp_cadence` 的漏画数、未使用尾画、单帧拉长数与最大偏差。短片压缩仍可能跳画。
- 普通镜头沿用 153 缓存规则，保护镜头使用 160，二者不混用。配方仍为 schema 1，`layer_source_indices` 依次对应副层，均在等帧率转换、边缘清理后及转场前计数。旧版画面逐帧复现请保留旧版本。
- `--preview-proxy` 首次转码批准的连续区间，适合多轮试剪。含排除范围时不用。代理有损，最终从原片重新渲染。比较 CPU 用 `--no-gpu`。图形后端、解码和编码独立选择。单个着色器的帧率不代表成片速度。
- 光流优先使用明确指定的兼容本地 ONNX。否则使用已安装的 OpenCV DIS 或 2× 零填充粗平移预变形 + 金字塔 LK（含梯度项）+ 采样窗硬切隔离 + 逐对前后向遮挡加权 + 动态 RANSAC 二维仿射分解。探测以切点前最后一个连续镜头为准。复核 `review_motion` 标记下的弱证据、局部运动与微小反向运动。默认完整双向校验，Python 可选 `fb_policy="adaptive"`。旧记录含 brox 的内部标识已更名为 lk。自备模型先核对张量形状、归一化、单位和输出，不根据架构名称承诺兼容。
- 本地审片台只服务指定目录，在可信项目内启动，用完关闭。用 `--page revision_preview_report.html` 切换返修预览。OTIO / FCP7 XML 保留剪点、图层和原声音段。EDL 为简化切表。recipe.json 保存逐帧索引与效果参数。保护镜头的索引基于等帧率解码帧，其余镜头基于清理后的解码帧。合成、曲线、字体和混音仍需回链复建。分享工程前移除私人媒体路径与缓存。


## RC1 分层渲染与交换

--bounded-memory 支持逐层解码和按输出帧同步的分屏、遮罩与变速。每层会使用一个 FFmpeg 进程。RGB 块在 UHD 下限制为一帧。片头片尾清理与拍律采用 96×54 探针。镜头缓存与全分辨率版本隔离。编码器和长转场仍需额外内存，特别是自动分析的长尾。内存遥测中的 child_ffmpeg_peak_rss_mb 表示最大单个子进程，并非系统整体峰值。分屏 composite.params 可选 pixel_aligned 为 true，让 GPU 双分屏按 CPU 的整数裁切和分隔线规则采样。默认保持旧工程取样。

在 Skill 文件夹用已安装的 Blender 4.5 后台导入本工具导出的单视频轨单音乐轨 FCP7 XML。显式传入与 XML 路径相同的本地媒体。要用恒定帧率、分辨率与序列一致的工作副本。输出目录必须尚不存在。

```sh
blender -b --factory-startup --disable-autoexec --python-exit-code 1 --python scripts/blender_conform.py -- --xml edit.xml --video plate.mp4 --music song.wav --out new-vse
```

检查 edit.blend 与 readback.json。脚本会重开工程检查轨道入出点、路径、帧率与时长。只接收硬切，遇到多层、变速、过渡或桥接音轨拒绝导入。字幕、色彩、音量和其他效果需保留烘焙参考。未经实际导入请勿将 XML 结构校验标为 Premiere、Resolve 或 Final Cut 已兼容。

## RC3 创作方向与旧工程

`editor.py propose` 支持 `--plans A B C D E`，按实际委托传子集。仅出时间线加 `--no-render`。`render --plan D` 或 `revise --story-plan D --rhythm-plan E --subtitle-plan C` 沿用同一套编号，旧 A/B/C 工程仍可读。比较段默认 15 秒仅为工具初值，听清乐句再设 `--start` 和 `--end`。单独样片需有对应授权。纸剪 E 可在 slot 标 `emotion_role` 为 `setup`、`release` 或 `reaction`。节奏密度趋势只生成候选，不能证明情绪达到高点。没有标记就不假定角色正在爆发。试剪台的 A/B/C 和 phone_fit D 是同一镜头的局部检验，不能拿来替代五个创作方向。

在音乐分析 JSON 的副本中可选加 `emotion_spans` 数组。每项为歌曲绝对秒数 `start`、`end` 和 `role`（setup、release、reaction）。仅在实听实看后标注，按时间升序，互不重叠。D 参考素材的 `motif:物件` 标签。E 优先匹配 `role:setup`、`role:release`、`role:reaction` 等人工标签。在没有明确标注时，程序只能试探声音密度差异，不能推断剧情。需要完整保留的表演使用 `--keep-ranges`。纸剪的 `emotion_role` 对应同一组角色。任何生成的候选须由人按原速复核，按选择删去未获准的处理。
