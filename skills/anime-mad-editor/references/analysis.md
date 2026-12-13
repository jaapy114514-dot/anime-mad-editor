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
python scripts/analyze.py music song.wav --out ~/.mad-editor/private/song-a --lang en --start 27 --end 41 --focus bass --timeline-fps 24
python scripts/analyze.py shots movie.mp4 --out ~/.mad-editor/private/shots-a --lang ja --sample-fps 24 --min-shot 0.15
```

Use a fresh output directory. Choose a writable location outside the repository. Interactive mode asks for **y** and then **OK** to confirm the displayed settings. To change them, stop and run again with the desired options. Closed input or a negative answer skips processing. 初回は使用の可否と条件の両方を確認します。変更する場合は一度中止し、引数を変更します。输出路径可自选，`~` 代表用户主目录。直接运行时先答 y，再核对参数输入 OK。需要修改要求就停止后重新设置。脚本不会自动安装依赖。

**Agent mode · エージェント実行 · 代理运行**

Only after explicit agreement on the module and requirements, pass `--approved music` or `--approved shots` for that module, plus `--requirements "confirmed summary"` (or `none` if explicitly chosen). These flags record an operator decision. They do not authenticate consent. Requirements text stays in the local report and does not set options. Convert constraints into flags first. Never infer consent from silence.

エージェントは確認済みの項目にだけ対応するフラグを渡します。要望欄は記録用です。時間や感度は必ずオプションに反映します。

仅当用户选定模块并回答过有无要求后，代理才能传入对应的确认参数。两项都启用时分别调用，两个目录分开保存。确认参数依赖操作者诚实传达选择，不能用来验证身份。要求摘要会写入本地报告，不要写入隐私信息。对话中的“只处理第 27 到 41 秒，偏重低频”必须同时转换成实际区间和频段参数。

## Settings · 設定 · 参数

| Option | Effect · 効果 · 说明 |
|---|---|
| `--lang en/ja/zh` | Prompt and report language · 確認とレポートの言語 · 确认问题与报告界面语言 |
| `--start`, `--end` | Absolute seconds, end excluded · 元素材の秒数、終点を含まない · 原素材绝对秒，左闭右开 |
| `--ffmpeg` | Local executable path. Otherwise FFMPEG_BINARY, PATH, then optional imageio-ffmpeg · 実行ファイルの場所 · 可指定可执行文件路径 |
| `--sensitivity` | 0–1, default 0.5. Higher detects more · 高いほど検出増 · 越高越敏感 |
| `music --focus` | all / bass / high. Relative weighting · 帯域の重み · 频段加权，不是滤除其他频段 |
| `music --gap` | Minimum event spacing 0.03–2 s, default 0.09 · 最短間隔 · 候选起音的最小间隔 |
| `music --timeline-fps` | Output editing rate, default 24 · 編集用フレームレート · 标记使用的成片帧率，首帧为 0 |
| `shots --sample-fps` | 1–60, default 12. Try 24 for fast cuts · 速いカットは 24 を推奨 · 采样越密，耗时越长 |
| `shots --min-shot` | Minimum cut spacing in seconds, default 0.16 · カット間隔の下限 · 相邻切点最短距离，末镜可能更短 |
| `shots --labels` | Optional UTF-8 CSV with absolute seconds and user tags · 手入力のタグ · 按时间重叠附上用户标签 |

```csv
start,end,label
30,34.5,演奏
34.5,38,Close-up
```

## Output · 結果 · 输出

- Open `report.html` locally. Keep `thumbs/` next to it. The page lets you change languages, filter tags and select the same local source to seek. Browsers may not play every codec. 検索と絞り込みが可能です。点选结果可跳转，播放需要浏览器支持原片格式。
- `analysis.json` contains timestamps, scores and settings. `INCOMPLETE` means the run failed. Use a new directory to retry. エラー時は新しい出力先で再実行してください。不要把中断结果当成成片依据。
- **Music** · `spectrum.csv` six frequency bands in dB relative to the strongest band in this interval. These are relative levels. `hits.csv` observed onsets, approximate percussion types and frame numbers. `pulse.csv` inferred pulse, empty if unreliable. A global 60–201 BPM estimate may halve or double the tempo. Voices and bass lines can be mistaken for drums. 推定拍と検出した音は別です。频谱相对本次区间归一化，不能跨歌曲比较绝对响度。鼓型只是候选，变速歌曲建议分段校对。
- **Shots** · `shots.csv` and `thumbs/` index each detected shot by brightness, temperature, saturation, motion, edge detail and length. Check sampled boundaries at the editing frame rate. The detector checks small jumps between steady frames to catch same-palette cuts. A one-sample flash may be suppressed. Fades, pans and fast cuts can be missed or split. 画面特徴と提供されたタグを分けて記録します。人物や感情は自動識別しません。按画面差异检测镜头，使用原片缩略图。人物、剧情、情绪和乐器标签需要已确认的外部时间表或进一步看图核实。
