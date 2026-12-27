# 动态歌词与竖排

先看 [剪辑引擎](editing_engine.md)。歌词支持 LRC、SRT 或 JSON 数组。使用歌曲绝对秒。以授权文本为准，明确原文和译文。检测到时间错误时在工作副本修订并保留原文件，别用自动对齐掩盖文字问题。

```json
[{"start":95.36,"end":97.70,"ja":"明日","zh":"明天","en":"TOMORROW","role":"accent","layout":"left_tategaki","words":[{"text":"明","start":95.36,"end":96.38},{"text":"日","start":96.38,"end":97.70}]}]
```

```sh
python scripts/lyrics_cli.py check-fonts
python scripts/lyrics_cli.py design --lyrics cues.json --music-analysis song/analysis.json --video film.mkv --audio song.flac --timeline cut/plan-C.json --out type --approved lyrics
# 可选局部可读性诊断（默认关闭；只报告风险，不改布局/墨色/渲染与旧质检字段；单传 --local-contrast-full-scan 会自动启用诊断）：
python scripts/lyrics_cli.py design --lyrics cues.json --music-analysis song/analysis.json --video film.mkv --audio song.flac --timeline cut/plan-C.json --out type --approved lyrics --local-contrast-review
python scripts/lyrics_cli.py design --lyrics cues.json --music-analysis song/analysis.json --video film.mkv --audio song.flac --timeline cut/plan-C.json --out type --approved lyrics --local-contrast-full-scan --local-contrast-max-frames 240
```

优先使用人工逐字时间。缺时间时按能量估计，伴奏会抢走落点，逐句回听。短标题 role=accent 适用于一至五个字的关键词。在表演或安静拍减少装饰字，保留需要交付的歌词。竖排两位数字合为一格。检查拉丁字母、长音符、标点、读音与断行。多语场景优先保证主语句可读，译文太密时可另交字幕轨，精简语种须符合约定。

按构图选侧边、现有遮幅或底部，跨镜保留锚点。已有底部字幕时用 `--reserve-bottom` 再检查碰撞。前景遮挡 `--occlusion` 依赖画面估计，避免盖脸和遮住关键文字。若发丝抖动或字被挡，先取消穿插，再试两侧分置。像素渲染和 ASS 的轮廓、字形与动画可能不同。

## 先定停读，后定入场

先读 [创意排版与字幕审美](phrase_design.md)。固定整句起笔点，再考虑动效。默认尝试底部、顶部或两侧竖排。明确指定 `bottom_cinema`、`bottom_center`、`lower_left` 或 `lower_right` 时不能同时要求 `--reserve-bottom`。改用 `auto` 或上方留白。`bottom_cinema` 指画面下方的预设区域，使用前先确认是否有足够的黑边。问答中栏、画内透视、特定物件跟踪和自由字形路径需要另外设计，当前预设不会自动完成。

## 怎么读质检

- `lyrics_aligned.json` 的 `layout_coverage` 记录计划采样数、实采数、片段编号与片源秒。单镜从句首、中间、末尾取不同样本。跨镜优先每镜至少一张，最多四张。连续重复的同一源帧可合并。没有时间线时只按输入秒粗采，须核实两个时钟。
- `readability_qc.csv` 的 `missed_clips` 是未采到的时间线序号，从 1 开始。`review_layout` 提示重看。`sample_cap` 表示超过预算，`decode_failed` 表示部分读帧失败。缺视频时占位底图计零实帧。真实视频全部读帧失败时报错。
- `estimated_retime` 表示变速尚无实际取帧索引。`composite`、`transition`、`proxy` 提醒背景与成片可能不同。`review_alignment` 单独标记缺人工逐字时间的句子。先重看未覆盖的剪点，再检查词尾、译文和接触帧。
- `lyrics_qc_summary.json` 汇总复核队列。`background_verified` 只说明各句的抽样没有上述覆盖警告。`wcag_aa_passed` 是样本阈值计数。修改前后均用同一组背景和句中形态比较最低对比度，选定后整句保持同一套字色。两项都不能证明所有动画帧可读或通过无障碍认证。
- 最后看输出尺寸与约 360 像素宽两版。人工核验进出场、快速闪切、翻译、细线和局部遮挡。字体元数据只提供线索，交付前确认原始许可、字形覆盖和分发范围。

## 通过抽样后仍要查什么

1. 在原速导出中分开记录文字进入、首次可读、最后可读和完全退出。亮闪、暗部变化、转场、遮挡与漏采切点要单独复看。对照原文、译文和竖排列末，标出缺失的字与输出帧号。
2. 浅字检查局部亮底，深字检查局部暗底。先看字芯、描边和紧邻背景，再看整句。亮点落在字间、字后或描边外的结果不同。整框均值、中位数或单一百分位都不能代替实读。
3. 同背景、同尺寸、同时间只改变一项，依次比较换位、轮廓、整句换色。原尺寸清楚但缩小后轮廓断开时先减装饰，保持整句字色稳定。入场和退出另查，不把刻意透明的时间当作有效停读。
4. 以上属于人工复核。默认流程只按采样帧汇总字芯与邻环，不改变原有报告或缓存。需要逐字/局部区域诊断时，在 `lyrics_cli.py design` 或 `editor.py`（`propose`/`render`/`revise`）显式启用 `--local-contrast-review`，或直接传 `--local-contrast-full-scan`（两个入口统一自动开启诊断，默认每句帧预算 `--local-contrast-max-frames 240`，超预算帧记录在 `uncovered_frame_gaps` 且不报整段通过）。
5. 诊断导出独立的 `local_contrast_review.json`（含 `analyzer_version`、`observation_scope`、逐帧/逐字素细节、抽样与缺测区间、缓存统计与性能耗时）与 `local_contrast_review.csv`（每句汇总并分别列明原尺寸与 `360px` 手机端的最差帧 `worst_frame` / `worst_frame_mobile_360w` 及最差区域）。`editor.py` 实渲染时优先以 `final_composited_tap` 直接复查含分屏、转场与垂直漂移的最终合成帧；`lyrics_cli.py` 或无渲染直出时明确标为 `primary_source_only`，分屏/转场/时间线缺段/未确认 HDR/无效 `source_indices` 均不给整段 `pass` 或单帧闪白保证。
6. 对比度基于 WCAG 2.1 sRGB/BT.709 SDR 相对亮度假设（未确认色调映射的 HDR 标为 `unknown`），移动端在原分辨率合成后再按全画布 `(0, 0)` 相位做 BOX 缩图（仍无法替代真实手机 OLED 屏幕与动效阅读体验）；字素切分以零额外依赖实现常见 UAX #29 规则，通过 Unicode 17 标准测试集，未承诺全码点覆盖（无法可靠映射时诚实退回 `local_region`）。该开关仅用于风险报告，不自动改色或改渲染；重新以关闭态运行同目录时会清理旧诊断文件避免残留。

7. 无时间线时不虚构源 PTS。帧映射重叠、缺失、未实测的变速、未确认映射的 HDR、漏测区域均不能得出整句通过结论。runtime_unobserved_frame_gaps 记录计划内实际漏测帧。全帧保证只描述诊断覆盖范围，不能保证发现所有视觉风险。
8. 360px 下细衬线与反色描边可能因像素相位被标记复核。low_composited_stroke_separation 提示查看合成后笔画，check_outline_or_antialiasing 提示复核边缘。先查真实手机画面与停留时间，避免依据比值自动加粗或逐帧改色。

## 四类局部吞字人工排查重点

自动检查之外，审片时重点逐字复看四类区域均值容易漏判的场景：同亮度彩色底、暗场单亮点、正反极性交错的斑纹背景，以及雾气与前景遮挡。优先尝试挪位、字重与轮廓；确需切换极性或改用干净字卡时，只在句界或镜头切点变化并保持整句稳定。每一改动均须按实际渲染顺序合成后缩至约 360 像素宽核对，同时检查细衬线和反色描边在不同像素相位下的稳定性，不得自动逐帧翻转字色。


## 逐句试剪与移动切口

处理手机复核、渲染真实候选、移动鼓击边界和撤销时，请遵循[导演试剪流程](rehearsal.md)。旧版 revise 在没有完整布局证据时只生成建议，不代替实际渲染。

## 片名和短字卡

按观众需要读懂、认出或感受到的内容选版式。涉及叠画、留白与情绪大字时，查[字幕与排版如何改变情绪](emotion.md#text-emotion)。

在稳定留白中锁定字心，片名只缓慢收窄一个变化量，首唱或换气时交给具体动作。短句落稳后切回接话者，给观众看清反应。读不完的功能字幕回到固定侧栏，暗段也检查小字。
