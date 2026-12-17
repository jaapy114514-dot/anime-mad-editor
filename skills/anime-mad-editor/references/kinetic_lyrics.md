# 动态歌词与竖排 · 1.6.0

先看 [剪辑引擎](editing_engine.md)。歌词支持 LRC、SRT 或 JSON 数组。使用歌曲绝对秒。以授权文本为准，明确原文和译文。检测到时间错误时修订原文件，别用自动对齐掩盖文字问题。

```json
[{"start":95.36,"end":97.70,"ja":"明日","zh":"明天","en":"TOMORROW","role":"accent","layout":"left_tategaki","words":[{"text":"明","start":95.36,"end":96.38},{"text":"日","start":96.38,"end":97.70}]}]
```

```sh
python scripts/lyrics_cli.py check-fonts
python scripts/lyrics_cli.py design --lyrics cues.json --music-analysis song/analysis.json --video film.mkv --audio song.flac --timeline cut/plan-C.json --out type --approved lyrics
```

优先使用人工逐字时间。缺时间时按能量估计，伴奏会抢走落点，逐句回听。短标题 role=accent 适用于一至五个字的关键词。预留安静拍，避免全曲大字。竖排两位数字合为一格。检查拉丁字母、长音符、标点、读音与断行。多语场景优先保证主语句可读，译文太密时减少语言或另交字幕轨。

按构图选左右或底部，跨镜保留锚点。已有底部字幕时用 `--reserve-bottom` 再检查碰撞。前景遮挡 `--occlusion` 依赖画面估计，避免盖脸和遮住关键文字。不画黑底块。像素渲染和 ASS 的轮廓、字形与动画可能不同。

## 先定停读，后定入场

先读 [创意排版与字幕审美](phrase_design.md)。固定整句起笔点，再考虑动效。默认尝试底部、顶部或两侧竖排。明确指定 `bottom_cinema`、`bottom_center`、`lower_left` 或 `lower_right` 时不能同时要求 `--reserve-bottom`。改用 `auto` 或上方留白。问答中栏、画内透视、特定物件跟踪和自由字形路径需要另外设计，当前预设不会自动完成。

## 怎么读质检

- `lyrics_aligned.json` 的 `layout_coverage` 记录计划采样数、实采数、片段编号与片源秒。单镜从句首、中间、末尾取不同样本。跨镜优先每镜至少一张，最多四张。连续重复的同一源帧可合并。没有时间线时只按输入秒粗采，须核实两个时钟。
- `readability_qc.csv` 的 `missed_clips` 是未采到的时间线序号，从 1 开始。`review_layout` 提示重看。`sample_cap` 表示超过预算，`decode_failed` 表示部分读帧失败。缺视频时占位底图计零实帧。真实视频全部读帧失败时报错。
- `estimated_retime` 表示变速尚无实际取帧索引。`composite`、`transition`、`proxy` 提醒背景与成片可能不同。`review_alignment` 单独标记缺人工逐字时间的句子。先重看未覆盖的剪点，再检查词尾、译文和接触帧。
- `lyrics_qc_summary.json` 汇总复核队列。`background_verified` 只说明各句的抽样没有上述覆盖警告。`wcag_aa_passed` 是样本阈值计数。修改前后均用同一组背景和句中形态比较最低对比度，选定后整句保持同一套字色。两项都不能证明所有动画帧可读或通过无障碍认证。
- 最后看输出尺寸与手机大小两版。人工核验进出场、快速闪切、翻译、细线和局部遮挡。字体元数据只提供线索，交付前确认原始许可、字形覆盖和分发范围。

