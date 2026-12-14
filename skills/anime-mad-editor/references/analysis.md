# Local analysis · ローカル解析 · 本地分析

## English

Opt in separately for **music** and **shots**. Ask which tools to use and whether there are constraints before opening any input. Both, either or neither are valid. Selecting shots creates local JPEG thumbnails. If the user declines, continue the brief manually. Reports are local files. Keep them outside the repository.

## 日本語

**音楽のみ／映像のみ／両方／使わない**から選び、対象区間や希望を確認してから実行します。初期状態では両方とも無効です。映像解析では元の映像から JPEG サムネイルを保存します。解析を使わない場合は、指定された時間やカットを基に進めます。出力先はリポジトリの外にしてください。

## 中文

先问“只用音乐、只用分镜、两项都用还是都不用”，再问“范围、偏好、禁用内容有要求吗”。默认全关。分析电影会在本地保存原片缩略图。拒绝不影响常规剪辑。每个允许的区间使用独立输出目录。报告与缩略图不要提交到公开仓库。

## Run · 実行 · 运行

From the installed folder containing `SKILL.md` · インストールしたスキルの直下で実行 · 在包含 SKILL.md 的目录中执行。Python 3.10+，NumPy，Pillow，FFmpeg。

```sh
python -m pip install -r requirements.txt
python scripts/analyze.py music song.wav --out ~/.mad-editor/private/song-a --lang en --start 27 --end 41 --focus bass --pacing fast --min-cut 0.25 --timeline-fps 24
python scripts/analyze.py shots movie.mp4 --out ~/.mad-editor/private/shots-a --lang zh --sample-fps 24 --min-shot 0.15 --labels labels.csv --find 吉他 --find 手部特写 --exclude 太阳
```

Use a fresh output directory. Choose a writable location outside the repository. Interactive mode asks for **y** and then **OK** to confirm the displayed settings (and a separate **y** when `--vision-backend` is enabled). To change them, stop and run again with the desired options. Closed input or a negative answer skips processing. 初回は使用の可否と条件の両方を確認します（ローカル視覚モデルを使う場合はさらに個別確認を行います）。输出路径可自选，`~` 代表用户主目录。直接运行时先答 y，再核对参数输入 OK；启用视觉模型时另有单独确认。脚本不会自动安装依赖或下载模型。

**Agent mode · エージェント実行 · 代理运行**

Only after explicit agreement on the module and requirements, pass `--approved music` or `--approved shots` for that module, plus `--requirements "confirmed summary"` (or `none` if explicitly chosen). Enabling `--vision-backend` additionally requires `--approved-vision` after separate explicit user consent for categories, ranges, exclusions, and local weights. These flags record an operator decision. They do not authenticate consent. Requirements text stays in the local report and does not set options. Convert constraints into flags first. Never infer consent from silence.

エージェントは確認済みの項目にだけ対応するフラグを渡します。ローカル視覚モデルを使う場合は `--approved-vision` の個別確認も必須です。要望欄は記録用です。時間や検索条件は必ずオプションに反映します。

仅当用户选定模块并回答过有无要求后，代理才能传入对应的确认参数；启用本地视觉模型必须另行确认并传入 `--approved-vision`。两项都启用时分别调用，两个目录分开保存。确认参数依赖操作者诚实传达选择，不能用来验证身份。要求摘要会写入本地报告，不要写入隐私信息。对话中的检索、排除和跳过区间必须转换成实际参数。客户不允许读取某段数据时，使用只含许可片段的独立文件。

## Settings · 設定 · 参数

| Option | Effect · 効果 · 说明 |
|---|---|
| `--lang en/ja/zh` | Prompt and report language · 確認とレポートの言語 · 确认问题与报告界面语言 |
| `--start`, `--end` | Absolute seconds, end excluded · 元素材の秒数、終点を含まない · 原素材绝对秒，左闭右开 |
| `--ffmpeg` | Local executable path. Otherwise FFMPEG_BINARY, PATH, then optional imageio-ffmpeg · 実行ファイルの場所 · 可指定可执行文件路径 |
| `--sensitivity` | 0–1, default 0.5. Higher detects more · 高いほど検出増 · 越高越敏感 |
| `music --focus` | all / bass / high. Relative weighting · 帯域の重み · 频段加权，不是滤除其他频段 |
| `music --gap` | Minimum event spacing 0.03–2 s, default 0.09. Independent of `--min-cut` · 打音検出の最短間隔 · 候选起音检测最小间隔，与切镜建议间隔独立 |
| `music --pacing` | fast / balanced / long, default balanced. Adjusts cut suggestion density without altering `hits` · カット提案の密度（検出記録は変更しない）· 偏快切／均衡／偏长镜，仅影响剪辑建议密度，不删改实测起音 |
| `music --min-cut` | Minimum seconds between suggested `cut` cues (0.05–30 s). Defaults: fast 0.22 / balanced 0.55 / long 1.35 · カット提案の最短間隔 · 剪辑建议中最短切镜间隔，独立于 `--gap` |
| `music --timeline-fps` | Output editing rate, default 24 (supports 23.976, 24, 30, 60, etc.) · 編集用フレームレート · 标记使用的成片帧率，首帧为 0，支持 23.976/24/30/60 |
| `shots --sample-fps` | 1–60, default 12. Try 24 for fast cuts · 速いカットは 24 を推奨 · 采样越密，耗时越长 |
| `shots --min-shot` | Minimum cut spacing in seconds, default 0.16 · カット間隔の下限 · 相邻切点最短距离，末镜可能更短 |
| `shots --labels` | Optional UTF-8 CSV with absolute seconds and user tags (`start,end,label`) · 手入力のタグ · 按时间重叠附上用户标签 |
| `shots --find` | Repeatable required concept/tag (ALL must match) · すべて満たす必須条件（複数指定可）· 可重复的包含条件，全部满足才推荐 |
| `shots --exclude` | Repeatable excluded visual concept/tag (ANY hit excludes; never auto-relaxed) · いずれか一致で除外（自動緩和なし）· 可重复的画面排除项，命中任一即剔除，零命中不自动放宽 |
| `shots --exclude-range` | Skip `START-END` in the index and thumbnails · 解析から外す秒数区間 · 在分析和缩略图中跳过指定时段 |
| `shots --motion` | Repeatable motion filter: `still` / `gentle` / `dynamic` · 動きフィルタ · 按镜头运动幅度筛选 |
| `shots --min-duration`, `--max-duration` | Duration bounds in seconds for matched shots · 尺の下限・上限 · 按镜头时长筛选（如找适合长音的长镜头） |
| `shots --min-confidence` | 0–1 threshold for model semantic candidates, default 0.55 · 候補採用しきい値 · 模型语义候选阈值，低于此值进入待复核 |
| `shots --verify-frames` | 1–9 frames sampled per long shot (>= 1.5 s) in authorized ranges, default 3 · 長尺カットの複数フレーム検証数 · 长镜头授权区间内的多帧核验数 |
| `shots --review` | Re-import human review CSV (`start,end,shot,decision,confirmed_labels,rejected_labels,note`); human decisions always override model reruns · 手動確認 CSV の再読込 · 导入人工复核表，人工确认/否决优先且重跑不覆盖 |
| `shots --vision-backend` | Optional local backend: `none` (default) / `onnx_clip` / `transformers` / `open_clip`. Requires `--vision-model` + separate consent (`--approved-vision`). See [vision.md](vision.md) · 任意のローカル視覚バックエンド · 可选本地视觉后端，默认关闭，须单独确认 |
| `shots --vision-model`, `--vision-arch`, `--vision-labels` | Local model directory/checkpoint, optional OpenCLIP arch, repeatable custom concepts · ローカルモデル・独自カテゴリ · 本地模型路径与自定义检索类别，绝不联网下载 |

```csv
start,end,label
30,34.5,演奏
34.5,38,Close-up
```

## How to review a shortlist · 選定結果の確認 · 如何复核选镜

**English**  Keep bookmarks a shot. Required tags, exclusions and pending decisions still apply. Use commas between multiple labels in the viewer. Export the review CSV before closing. Re-import it with `--review` on the same source and timebase. The shortlist CSV excludes unmatched, rejected and pending rows. The review file still records decisions on them.

**日本語**　採用ボタンを押しても必須条件と除外条件は維持されます。検索語はカンマで区切ってください。終了前に確認結果 CSV を保存し、同じ映像、同じ時間軸に `--review` で再適用します。条件外、除外、要確認の行は選定表から外れます。判断の記録は確認結果 CSV に残ります。

**中文**　“保留”只标记偏好。缺少必选项、命中排除项或仍待复核的镜头不会进入选镜表。检索词用逗号分隔。关闭页面前导出复核表。用 `--review` 在同一片源和同一时间基准上回读。确认和否决针对具体标签，重置恢复打开报告时的决定。镜头边界改变后，请核对时间交叠处的复核记录。

    python scripts/analyze.py shots film.mp4 --out ~/mad-private/pass-1 --lang zh --labels tags.csv --find 吉他 --find 手部特写 --exclude 太阳
    python scripts/analyze.py shots film.mp4 --out ~/mad-private/pass-2 --lang zh --labels tags.csv --find 吉他 --find 手部特写 --exclude 太阳 --review review.csv

**Range limits**  `--exclude-range` skips frames in the index, model inputs and thumbnails. Compressed video may require nearby data for seeking. If reading any part of an interval is prohibited, work only with a separate source containing permitted footage. With exclusions, the report uses thumbnails only.

**区間の扱い**　`--exclude-range` は索引、モデル入力、サムネイルから該当部分を外します。圧縮映像ではシーク時に周辺データを読む可能性があります。読み取り自体が禁止されている場合は、許可部分だけの別ファイルを使用してください。除外区間を指定したレポートではサムネイルのみを表示します。

**跳过时段**　`--exclude-range` 会跳过这些时段的索引、模型输入和缩略图。压缩视频在定位时可能读取相邻数据。若客户不允许读取某段的任何数据，先索取仅含许可片段的独立文件。指定跳过时段后，报告只展示缩略图。

## Output · 結果 · 输出

- Open `report.html` locally. Keep `thumbs/` next to it. The page runs 100% offline with strict CSP, switches EN/JA/ZH, and seeks your locally chosen source file without uploading anything. In **Music** mode, toggle tempo segments / beat grid / observed onsets / cut suggestions independently. In **Shots** mode, switch Matches / Needs Review / All Shots, apply multi-condition include/exclude/duration/review filters, inspect multi-frame evidence timestamps, manually Keep/Exclude or confirm/veto semantic candidates, and export `selected-shots.csv` or `review.csv` locally.
- `analysis.json` contains timestamps, scores, query metadata, vision status, and settings without leaking local filesystem paths. `INCOMPLETE` means the run failed. Use a new directory to retry.
- **Music** · `spectrum.csv` six frequency bands in dB relative to the strongest band in this interval. `hits.csv` observed onsets, approximate percussion types and frame numbers (unchanged by `--pacing` or `--min-cut`). `pulse.csv` inferred beat grid restricted to metered tempo segments (never invented in silence or pauses). `tempo_segments.csv` non-overlapping local tempo segments (`start, end, bpm, confidence, state, beat_count, subdivision`), distinguishing subdivision densification from real tempo changes and leaving silence/sustained/unmetered spans empty (`bpm` null/empty). `cut_suggestions.csv` actionable `cut` / `hold` / `review` cues (`time, end_time, frame, end_frame, action, strength, slowmo_candidate, reason_code, reason`); every `cut` aligns within one frame of an observed onset, low-evidence points are marked `review`, and sustained-note `hold` cues only mark slow-motion test windows pending visual frame verification.
- **Shots** · `shots.csv` and `thumbs/` retain the full authorized shot index (with `tags`, `labels`, `semantic_candidates`, `sampled_frames`, `sampling_note`, and `human_review`). `matches.csv` contains query results with evidence. `--include-review` can add flagged low-confidence results. Check `match_status` before editing. `review_queue.csv` separates low-confidence candidates, multi-frame conflicts, and borderline excluded warnings for human review. Visual tags describe physical properties only; never infer plot from color temperature or treat model similarity as confirmed character identity or emotion. Non-detection of an excluded item on sampled frames does not prove absence across unseen frames.
