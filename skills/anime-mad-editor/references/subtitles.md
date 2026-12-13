# Source subtitles · 素材の字幕 · 原片字幕

English · 日本語 · 中文

## English

Ask whether the original dialogue subtitles are part of the desired look. Offer to remove them, retain a few lines, keep them throughout or check the tracks first. Ask about new lyrics separately. Respect the agreed file and scope. For text-only work or a music-only brief, leave the film unopened.

1. **Keep the look.** Note language, timing and placement. A selectable track may disappear when rendered. Check the intended player or export and keep new lyrics clear of the existing lines.
2. **Switch off removable subtitles.** Disable sidecar files in the player and editor. Selectable tracks can be omitted from an editing copy. A forced track may translate signs or foreign dialogue. Confirm that losing all such tracks is acceptable. To retain selected lines, work from the original in an editor.
3. **Check the picture.** With external and embedded subtitles off, review dialogue at several points within the approved section. Zero tracks does not prove clean frames. Soft and burned-in subtitles can coexist. This tool has no OCR or automatic pixel repair.
4. **If text remains**, ask for a subtitle-free copy of the same cut. Check shot timing and framing after replacing the source. Otherwise choose a clean shot or trim the affected portion. Cropping can cut off hands or faces. Blurring or covering text can leave visible patches. Show a short comparison before using a compromise. Keep titles, signs and credits outside the agreed scope intact. AI image generation remains off by default.

## 日本語

元のセリフ字幕を消すか、一部のセリフだけ残すか、作品の雰囲気としてすべて残すか、まずトラックを確認するかを依頼者に聞きます。新しく入れる歌詞は別に確認します。文章だけ、または音楽だけの依頼では映像を開きません。

1. **残す場合**　言語、区間、位置を記録します。選択式字幕は書き出し時に消えることがあるので、完成版で表示を確認します。歌詞との重なりや途中で切れるセリフにも注意します。
2. **消す場合**　外部字幕の自動読み込みを止めます。内蔵字幕はトラックを無効にできます。強制字幕には看板や外国語の訳が含まれる場合があります。すべて外してよいか確認し、一部を残す場合は元の素材を編集します。
3. **映像の確認**　字幕をすべてオフにして、許可された区間の会話シーンを複数確認します。トラックがゼロでも焼き付け字幕は残ります。両方が混在する場合もあります。文字の自動検出や映像の復元には対応していません。
4. **焼き付け字幕の場合**　同じ編集版の字幕なし素材を依頼し、差し替え時に時間と構図を照合します。用意できなければ、別カットや字幕の出ない区間を優先します。トリミングは構図を損ない、ぼかしやマスクは跡が残る場合があります。比較映像を見せ、了承を得て使います。対象外のタイトルや看板、クレジットは残します。AI 画像生成は初期設定で無効です。

## 中文

先问原片字幕要去掉、只留几句、全部保留营造电影感，还是先查字幕轨。新增歌词另问。客户已明确选择时直接照办。仅受托出文字方案或只获准处理音乐时，不打开电影。

1. **有意保留**。记录语言、台词与范围。内封字幕在导出后可能消失，按交付方式渲染或保留相应字幕轨，检查快切断句、画幅裁字和与新歌词重叠的问题。
2. **可关闭的字幕**。关闭播放器与剪辑软件自动加载的同名 SRT、ASS 等外挂，保留原文件。内封字幕可禁用，也可另存不带字幕轨的副本。先确认强制显示的外语对白、招牌翻译是否需要保留。只去掉一部分时，用原文件在编辑器中选轨或选句。
3. **复查原画**。在获准范围内复看多个有对白的片段，注意双语、竖排、顶部和画面中央的字。零字幕轨不代表画面无字。软字幕和硬字幕可以同时存在。未完全核实就注明检查范围。脚本不识别画面文字，也不修复被文字遮挡的像素。
4. **硬字幕**。告诉客户受影响的片段，例如“这几句字幕已经压在人物手部上。能否提供同一剪辑版本的无字幕片源？如果没有，可以换到前一个动作，或保留这句对白的电影感。” 换源后重新核对帧率、片头长短、构图和动作时间码。无法换源时，优先调整入出点或替换镜头。裁切可能丢掉人物或降低有效清晰度，遮挡、模糊可能留下色块或抖动。先给局部对比，接受后再使用。不要误去剧情招牌、片头题字或署名，不擅自调用 AI 修补。
5. **导出复核**。关闭外部字幕自动加载，检查有对白的镜头、切点前后和字幕安全区。按意图保留的字要确实可见，去掉的字不能重新出现。保留的台词与新歌词冲突时，优先调整新歌词的时机、位置或密度。

## Commands · コマンド · 命令

Python 3.10+ · FFmpeg · `--lang en` / `--lang ja` / `--lang zh`

```sh
python scripts/subtitles.py check movie.mkv --lang en
python scripts/subtitles.py strip movie.mkv --out edit-no-tracks.mkv --lang zh
```

- **Check** reads stream information only. **Strip** creates a new local MKV by copying video and audio without re-encoding. It omits all separate subtitle tracks including forced ones, attachments, data tracks and chapters. It leaves the original and sidecars untouched. Allow enough disk space. If no track is present it skips the copy. Unsupported streams or an unrecognized FFmpeg listing require manual inspection. This operation applies to the entire file. For a restricted interval use an approved excerpt.
- **確認と出力**　`check` はトラック情報だけを確認します。`strip` は映像と音声を再圧縮せず、新しい MKV に保存します。強制字幕を含む字幕トラック、添付ファイル、データ、チャプターは引き継ぎません。元ファイルと外部字幕は変更しません。処理対象はファイル全体です。対象区間が限定されている場合は許可済みの抜粋を使ってください。
- **使用方式**　`check` 只查轨道。全片获准并确认去掉全部独立字幕轨时，`strip` 将音视频直接复制到新的 MKV，不重新编码。副本省略强制字幕等所有独立字幕轨、附件、数据轨和章节，原件和外挂保持不变。请指定已存在的输出目录和未使用的文件名，预留接近原片大小的空间。无独立字幕轨时跳过复制。容器不兼容或工具无法识别时转人工核对。只获准处理某段时，只使用该段的已授权节选。

Interactive runs ask first. Only for a confirmed non-interactive task, append `--approved check` or `--approved strip` to match the selected action. A check does not authorize removal. Use `--ffmpeg PATH` or `FFMPEG_BINARY` if required.

自動実行では確認済みの操作に限り同名の承認引数を渡します。確認だけの依頼で字幕を削除しません。

直接运行先确认。仅在客户明确选择后，代理才可为对应操作传入 `--approved check` 或 `--approved strip`。只允许检查不允许去除。参数用于传达决定，无法验证用户身份。工具不会扫描相邻的外挂文件。
