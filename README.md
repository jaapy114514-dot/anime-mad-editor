# Anime MAD Editor · v1.2.1

[English](#english) · [日本語](#日本語) · [中文](#中文)

**[Download Skill ZIP · スキルをダウンロード · 下载独立安装包](https://github.com/jaapy114514-dot/anime-mad-editor/releases/latest/download/anime-mad-editor-skill.zip)**　/　[Releases · リリース · 版本记录](https://github.com/jaapy114514-dot/anime-mad-editor/releases)

**[Watch on Bilibili · 本編を見る · B 站完整样片](https://www.bilibili.com/video/BV1RhyTzgEJ2/)**　 / 　[15-second clip · 15 秒の抜粋 · 15 秒节选](examples/colors-15s.mp4)

[![The Colors Within · きみの色 · 你的颜色](examples/three-portraits.jpg)](https://www.bilibili.com/video/BV1RhyTzgEJ2/)

*The Colors Within × Amen, I'm Going Somewhere*　·　03:54　·　24 fps　·　2880 × 1554

## English

[Changes in this source snapshot](RELEASE.md) · [Run the checks](docs/checks.md). The ZIP link above follows the latest published release. To use this exact version, copy `skills/anime-mad-editor` from this tree.

Plan an anime music video with Codex. Compare three written treatments, approve the ideas, then try each one on the same 15 seconds of music. The client can review each step, combine ideas or delegate decisions. The mix follows the scene, dipping under dialogue and returning smoothly.

**You choose what gets analyzed.** Before reading media, the Skill asks which option you want and whether you have any requirements. Both tools are off by default. You can select a time range, skipped `--exclude-range` intervals, drum emphasis, pacing (`fast` / `balanced` / `long`), minimum cut spacing, sampling rate, `--find` / `--exclude` retrieval terms, or an opt-in local visual model.

| Choice | What you get |
|---|---|
| Music only | A six-band spectrum, observed drum/onset hits, local tempo segments (handling tempo changes and pauses without inventing beats), a segmented beat grid, and grounded `cut` / `hold` / `review` suggestions at your editing frame rate |
| Video only | Full authorized shot index, thumbnails, physical visual filters (motion, light, color, detail, length), combinatorial `--find` (AND) / `--exclude` (OR) retrieval, skipped `--exclude-range` enforcement, separate `review_queue`, optional strictly-offline local visual models, and human-override `--review` re-import |
| Both | Two independent reports for comparing the music with the footage |
| Neither | Use your own timecodes and shot notes. Text proposals still work |

Results stay local. Open the interactive offline HTML reports to toggle music layers, review/keep/exclude shots, confirm or veto candidates, seek your own local audio/video file, and export `selected-shots.csv` or `review.csv`. **AI image generation is disabled by default.** Delegating edits or enabling analysis does not turn on image generation or visual models.

> Try it in Codex — “Use music analysis only. Look at 00:27–00:41, emphasize bass, prefer fast cuts when drums are dense, and mark points at 24 fps. Leave the film untouched. Show me the markers before editing.”
>
> Or for shots — “Use shots analysis only with my labels CSV. Find shots matching both guitar and hand close-up while excluding sun, keep uncertain shots in a separate review list, and do not enable any vision model.”

### Source subtitles and trade-offs

**Choose the look first.** Remove dialogue captions, keep a few pivotal lines, keep the original subtitled style or request a track check. New lyrics are a separate choice.

| What you have | How to handle it | What can go wrong |
|---|---|---|
| External or selectable subtitles | Turn them off or make a separate MKV without subtitle tracks. Video and audio are copied without re-encoding. | Forced translations can disappear too. Players may silently reload a sidecar file. |
| Text burned into the picture | Please provide a subtitle-free copy of the same cut when possible. Otherwise try a different shot or adjust its timing. | Removing tracks leaves those pixels intact. Cropping loses framing. Blurring and masks can leave visible patches. |
| Subtitles as a style choice | Preserve the requested lines and move new lyrics away from them. | Quick cuts may interrupt sentences. Two layers of text can compete for attention. |

A file with zero subtitle tracks can still have burned-in text. Check dialogue with captions switched off. The [subtitle tool](skills/anime-mad-editor/references/subtitles.md) checks tracks and makes a separate editing copy. It cannot detect all on-screen text or recover hidden detail.

### Choose the picture quality

Keep the original look by default, compare a short before/after clip, or specify adjustments for selected shots. Denoising can soften line work. Sharpening can add halos. Approving a preview covers only that excerpt.

**Optional still-image tool.** Thanks to CXP-2024, [hihihihi202](https://space.bilibili.com/3546568969947566) on Bilibili, for [gpt-anime-denoise](https://github.com/CXP-2024/gpt-anime-denoise). Install it separately only for denoising existing GPT anime covers or illustrations. The sample film used FFmpeg sharpening and scaling. [Manual and AI installation for the optional tool](skills/anime-mad-editor/references/quality.md#english).

### Install and verify

- **Manual:** From the repository ZIP, copy the inner `skills/anime-mad-editor` folder to `~/.agents/skills/anime-mad-editor`. On Windows, use `%USERPROFILE%\.agents\skills\anime-mad-editor`. The independent Skill ZIP already contains the right folder. Check that `SKILL.md` is immediately inside it.
- **Ask AI:** Attach the local ZIP in Codex and say “Inspect the archive and install only the anime-mad-editor Skill in my user skills folder. Preserve existing versions and check the templates and scripts.” For GitHub, paste this into Codex — `$skill-installer Install the Skill from https://github.com/jaapy114514-dot/anime-mad-editor/tree/main/skills/anime-mad-editor`
- **Verify:** In a new chat, try “$anime-mad-editor Give me three text-only treatments for a school band. Ask about preferences first. No automatic analysis or generated images.” Expect a brief or questions, without a scan. Restart Codex if the Skill is missing.
- **Optional tools:** Subtitle handling needs Python 3.10+ and FFmpeg. Base music and shot analysis also use NumPy and Pillow (`python -m pip install -r requirements.txt`). Optional local visual backends (`onnx_clip`, `transformers`, `open_clip`) are off by default, never download weights silently, and are installed separately ([vision guide & licenses](skills/anime-mad-editor/references/vision.md)). [Commands and outputs](skills/anime-mad-editor/references/analysis.md).

### What to expect

Hold a glance over a sustained note. On the next three beats, cut to a footfall, a key press and the stage. Or let the words carry the rhythm while the camera stays on a face. [See the example timeline](examples/README.md).

Local tempo segments handle tempo shifts and pauses better than a single global BPM, though gradual rubato, syncopated vocals or complex polyrhythms can still need review. Sustained-note hold intervals only suggest candidate windows to test slow motion — audio alone cannot verify whether a shot has enough animation frames. Voices and bass can trigger false hits. Fast pans, dissolves and flashes can obscure cuts. Physical tags do not infer plot from color temperature, and optional visual-model scores are candidate cues only — never confirmed character identity or emotion. Non-detection of an excluded concept on sampled frames does not prove absence across unseen frames. The sample used project-specific rendering code. This package analyzes and plans edits. Full video production requires separate editing and rendering tools. The client templates are in Chinese. Ask Codex to adapt them to your language.

## 日本語

[この版の変更点](RELEASE.md) · [検証手順](docs/checks.md)。上の ZIP は公開済みの最新版です。この版を使うには、このツリーの `skills/anime-mad-editor` をコピーしてください。

アニメの MAD・AMV を Codex と一緒に構成するためのスキルです。まず文章で 3 案を比較し、確認後に同じ楽曲の 15 秒間を使って各案を試作します。気に入った部分を組み合わせたり、工程ごとに判断を任せたりできます。音量は場面に合わせて微調整し、セリフの間は音楽を下げてから自然に戻します。

**解析を使うかどうかは依頼者が選べます。** 初期状態では両方ともオフです。素材を読み込む前に、希望する機能と条件を確認します。対象区間、解析対象外の区間（`--exclude-range`）、低音の強調、カットのテンポ感（速め／標準／長め）、最短カット間隔、検索条件（`--find`／`--exclude`）、任意のローカル視覚モデル（個別確認が必要）などを指定できます。

| 選択 | 得られるもの |
|---|---|
| 音楽のみ | 6 帯域のスペクトル、実測の打音候補、テンポ変化や休止を扱う区間テンポ、区間別の推定拍、および `cut`／`hold`／`review` のカット提案とフレーム番号 |
| 映像のみ | 全許可カット一覧、サムネイル、視覚特徴フィルタ、`--find`（AND）／`--exclude`（OR）の複合検索、解析対象外の区間の除外、`review_queue`、任意の完全オフライン視覚モデル、手動確認 CSV（`--review`）の引き継ぎ |
| 両方 | 音と映像を照らし合わせられる 2 つの独立したレポート |
| 使わない | 指定したタイムコードやメモを基に文章で提案 |

結果はローカルに保存します。オフラインの HTML レポートで拍・打音・カット提案を個別に表示したり、候補カットの採用・除外・CSV 書き出しやローカル再生位置の確認ができます。**AI 画像生成は初期設定で無効です。** 編集を任せても、解析を有効にしても、AI 画像生成や視覚モデルは自動では有効になりません。

> 依頼例　「音楽だけ解析してください。00:27–00:41 の低音を中心に、打音が密集する部分は速めのカット提案にして 24 fps で示してください。映像は解析せず、編集前に結果を見せてください。」
>
> 映像検索の例　「映像だけ解析し、ギターと手元クローズアップの両方を満たすカットを探して、太陽が映るカットは除外してください。確信が低い候補は別に一覧表示し、視覚モデルは使わないでください。」

### 元の字幕をどう扱うか・注意点

**まず残したい雰囲気を確認します。** 元の字幕を消す、一部のセリフだけ残す、演出として残す、先にトラックを調べる、の中から選べます。新しく入れる歌詞は別に決めます。

| 素材の状態 | 対応 | 注意点 |
|---|---|---|
| 外部字幕・選択式の内蔵字幕 | 表示をオフにするか、映像と音声を再圧縮せずに字幕トラックを外した MKV を別に作ります。 | 強制字幕の翻訳も消えます。プレーヤーが外部字幕を再び読み込む場合があります。 |
| 焼き付け字幕 | 可能なら同じ編集版の字幕なし素材をご用意ください。なければ別カットや字幕の出ない区間を選びます。 | トラックを外しても文字は残ります。切り抜くと構図が変わり、ぼかしやマスクには跡が残ることがあります。 |
| 演出として残す字幕 | 指定されたセリフを残し、歌詞が重ならないように配置します。 | 短いカットでセリフが途切れたり、文字が多くて読みにくくなったりします。 |

字幕トラックがゼロでも焼き付け字幕は残る場合があります。字幕をオフにして会話シーンを確認してください。[字幕ツール](skills/anime-mad-editor/references/subtitles.md)はトラックの確認と編集用コピーの作成に対応します。画面の文字の自動判別や隠れた絵の復元には対応していません。

### 画質を選ぶ

初期設定では原画の質感を保ちます。短い区間で調整前後を比較するか、対象カットと処理を指定できます。ノイズ除去で細線が薄くなったり、輪郭強調で白い縁が出たりします。試作の承認だけで全編には適用しません。

**静止画向けのオプション**　[gpt-anime-denoise](https://github.com/CXP-2024/gpt-anime-denoise) を公開してくださった CXP-2024 さん（Bilibili の [hihihihi202](https://space.bilibili.com/3546568969947566) さん）に感謝します。既存の GPT アニメ表紙やイラストのノイズを除去する場合のみ別途導入します。作例の映像には FFmpeg で輪郭強調と拡大を行いました。[手動・AI による導入方法](skills/anime-mad-editor/references/quality.md#日本語)

### インストールと動作確認

- **手動**　リポジトリの ZIP を解凍し、内側の `skills/anime-mad-editor` を `~/.agents/skills/anime-mad-editor` にコピーします。Windows では `%USERPROFILE%\.agents\skills\anime-mad-editor` を使います。単体版 ZIP には必要なフォルダだけが入っています。直下に `SKILL.md` があることを確認してください。
- **AI に依頼**　Codex に ZIP を添付し、「中身を確認し、anime-mad-editor だけをユーザー用スキルとしてインストールしてください。既存版は上書きせず、テンプレートとスクリプトも確認してください」と伝えます。GitHub から直接導入する場合は「`$skill-installer https://github.com/jaapy114514-dot/anime-mad-editor/tree/main/skills/anime-mad-editor をインストールしてください`」と入力します。
- **確認**　新しい会話で「$anime-mad-editor 学園バンドの企画を文章で 3 案ください。先に希望を聞いてください。自動解析と画像生成は使いません」と入力します。素材の解析は始まりません。候補に表示されない場合は Codex を再起動してください。
- **任意の機能**　字幕ツールには Python 3.10 以上と FFmpeg が必要です。基本の音楽・映像解析には `python -m pip install -r requirements.txt` で NumPy と Pillow を導入します。ローカル視覚分類（`onnx_clip` / `transformers` / `open_clip`）は初期設定オフ・別途導入・自動ダウンロードなしです（[視覚分類ガイドとライセンス](skills/anime-mad-editor/references/vision.md)）。[コマンドと出力](skills/anime-mad-editor/references/analysis.md)

### 編集例と制約

伸ばした歌声に視線の動きを重ね、続く 3 拍で足元、鍵盤、ステージへと切り替えます。人物の表情を残し、歌詞の動きで拍を刻む方法もあります。[作例の解説](examples/README.md)

区間テンポ推定によりテンポ変化や休止への追従性が向上しましたが、緩やかなルバートや複雑なシンコペーションは試聴確認が必要です。持続音の保持区間はスロー再生を試せる音声上の目安であり、実際の作画枚数は映像で確認してください。歌声やベースを打音として拾うこともあります。素早いパンやフェードではカットの確認が必要です。色温度から展開を推測せず、視覚モデルのスコアも候補の目安に留まります（人物・感情の確定ではありません）。サンプルフレームで除外語が未検出でも未抽出フレームの不在は保証しません。作例には専用のレンダリング処理を使いました。完成動画の書き出しには別途編集環境が必要です。依頼用テンプレートの原文は中国語です。日本語での出力を指定できます。

## 中文

[本版变化](RELEASE.md) · [复测步骤](docs/checks.md)。顶部 ZIP 指向已公开的最新版本。要使用这份源码对应的版本，请复制本目录中的 `skills/anime-mad-editor`。

用 Codex 和客户一起剪 MAD / AMV。先用三套文字方案确认方向，再用同一段音乐各试剪 15 秒。客户可以混搭，也可以只委托其中几步。默认逐步过目，音乐随情绪轻调，保留对白时平滑压低和恢复。

**是否分析，由客户选择。** 两项默认关闭。开始前先问用哪项、有没有具体要求。可以指定区间、跳过分析的时间段（`--exclude-range`）、鼓点偏好、偏快切／均衡／偏长镜、最短切镜间隔、画面组合检索与排除条件（`--find` / `--exclude`），以及须单独确认的本地视觉模型。

| 选择 | 能得到什么 |
|---|---|
| 只分析音乐 | 六频段频谱、实测起音与鼓点候选、分段节拍（识别变速、区分音符加密、静音与长音不补拍）、分段推算拍格，以及带理由的切镜／保持／复听建议与对应帧号 |
| 只分析电影 | 全量已授权镜头索引、代表帧、物理画面筛选、组合检索（`--find` 全满足 / `--exclude` 任一排除且零命中不自动放宽）、时段筛除、待复核队列、可选纯离线本地视觉后端与人工复核回读（`--review` 重跑不覆盖） |
| 两项都用 | 分别生成音乐和画面报告，可对照选镜 |
| 都不用 | 使用客户指定的时间码和镜头说明，照常给出文字提案 |

结果保存在本地，包含交互式离线 HTML（音乐可独立开关拍格、起音与剪辑建议；画面支持多条件筛选、查看匹配理由与证据帧、手动保留/排除、导出选镜表与可重导入的 `review.csv`）、CSV 和 JSON。**AI 图片生成默认禁用。** “全程你定”和授权分镜均不等于同意生图或载入视觉模型。

> 可以直接说“只分析音乐第 27–41 秒，偏重低频，鼓点密集时偏快切，按 24 fps 标记点位。电影先别扫，剪之前先让我试听和看点位。”
>
> 画面检索示例：“只分析电影，结合我的标签表找同时包含吉他和手部特写的镜头，排除太阳，没把握的单独列出，不要启用视觉模型。”

### 原片有字幕怎么办？有哪些缺点？

**先让客户选择**去掉原字幕、只留几句、保留原字幕的电影感，或先检查字幕轨。原片对白字幕和后加的动态歌词分别确认。

| 片源情况 | 怎么处理 | 缺点和风险 |
|---|---|---|
| 外挂字幕、可关闭的内封字幕 | 关闭外挂或字幕轨，也可另存去掉全部独立字幕轨的 MKV。保留原件，音视频不重新编码。 | 强制显示的剧情翻译可能一起消失。播放器也可能自动重新加载同名外挂。 |
| 字幕已压进画面 | 优先请客户上传同一剪辑版本的无字幕片源。暂时没有就换镜头或调整入出点。 | 去掉字幕轨对硬字幕无效。裁切可能切掉人物、损失清晰度。模糊或遮盖会留下痕迹。 |
| 有意保留原字幕 | 保留客户选定的台词和位置，让新歌词避开原字。 | 快切可能造成断句，双层文字可能抢画面。 |

即使字幕轨数量为零，也要关掉外挂回看对白画面。[字幕工具](skills/anime-mad-editor/references/subtitles.md)可以查轨和生成剪辑副本，无法自动认出所有画内文字，也无法还原被挡住的细节。裁切或遮挡前先给客户看局部对比。

### 画质由客户选择

默认保留原片质感。可以先看同一段画面处理前后的对比，也可以指定镜头和处理方式。降噪可能抹掉细线，锐化可能产生白边。只选试看就只处理试样，满意后再决定是否用于全片。

**可选静图去噪**　感谢 CXP-2024（B 站 UP 主 [hihihihi202](https://space.bilibili.com/3546568969947566)）开源 [gpt-anime-denoise](https://github.com/CXP-2024/gpt-anime-denoise)。仅在选用已有 GPT 动漫封面、插画的去噪功能时需要另装。示例电影画面使用 FFmpeg 锐化和缩放。[查看手动安装与 AI 安装方法](skills/anime-mad-editor/references/quality.md#中文)。

### 安装和验证

- **手动安装**　解压仓库 ZIP，只复制内层 `skills/anime-mad-editor` 文件夹。Windows 放到 `%USERPROFILE%\.agents\skills\anime-mad-editor`，macOS / Linux 放到 `~/.agents/skills/anime-mad-editor`。独立安装包已提取该文件夹。确认打开后能直接看到 `SKILL.md`。
- **请 AI 安装**　在 Codex 附上本地 ZIP，发送“先检查文件，只安装 anime-mad-editor 到当前用户的技能目录。不要覆盖已有版本，安装后核对模板和脚本。” 从 GitHub 直接安装时，可以复制这句给 Codex。`$skill-installer 请安装 https://github.com/jaapy114514-dot/anime-mad-editor/tree/main/skills/anime-mad-editor 中的技能`
- **验证安装**　新开对话，发送“$anime-mad-editor 我想做校园乐队 MAD，先问我需求，只要三套文字方案，不用自动分析和生图。” 应进入需求沟通，不会扫描素材。没找到技能时重启 Codex 再试。
- **可选依赖**　字幕工具只需 Python 3.10+ 和 FFmpeg。基础音乐与分镜分析在技能目录运行 `python -m pip install -r requirements.txt` 安装 NumPy 与 Pillow。可选本地视觉分类后端（`onnx_clip` / `transformers` / `open_clip`）默认关闭、绝不静默下载权重，须另行安装依赖并准备本地模型（[本地视觉分类与安装说明](skills/anime-mad-editor/references/vision.md)）。[具体命令与输出说明](skills/anime-mad-editor/references/analysis.md)

### 剪法示例和局限

同一段长音可以留给人物抬眼，下一组三拍切落脚、触键和舞台全景。也可以不切镜头，让歌词的大小和位置接住节奏。[看样片时间轴](examples/README.md)

分段节拍可处理变速与停顿并抑制常见倍速/半速误跳，但自由速度（Rubato）、复杂切分与无鼓人声段仍需结合 `review` 标记复听确认。长音保持段仅给出“可试慢放区间”的音频提示，不能证明具体镜头原画帧数足够流畅。歌声与贝斯可能被当作鼓点。快速摇镜、闪光和叠化会影响切点。绝不从色温推断剧情，也不把视觉模型相似度写成已确认的人物身份或情绪；抽检帧中未检出禁用画面不保证整段未抽样帧中都没有。慢放可能顿挫，放大无法补回原片虚焦细节。示例片使用了专门的渲染脚本，本仓库不包含一键生成整片的引擎，视频导出需要另外的剪辑与渲染工具。

---

### Credits · 謝辞 · 致谢

- **Used in core analysis & packaging / 利用ツール / 实际使用的基础工具**：
  - [FFmpeg](https://ffmpeg.org/) (LGPL/GPL), [NumPy](https://numpy.org/) (BSD-3-Clause) and [Pillow](https://python-pillow.org/) (MIT-CMU). メディア処理と基本解析に利用しています。用于本地音视频解码、频谱与基础分镜特征分析。
  - OpenAI [skill-creator](https://github.com/openai/skills/tree/main/skills/.system/skill-creator) and [skill-installer](https://github.com/openai/skills/tree/main/skills/.system/skill-installer). パッケージ検証と導入テストに使用（日常編集には不要）。用于开发期包结构校验与安装验证，日常剪辑无需安装。
- **Optional separate installs (off by default) / 任意導入 / 仅供选装**：
  - [ONNX Runtime](https://github.com/microsoft/onnxruntime) (Microsoft / ONNX Runtime contributors, MIT), [Hugging Face Transformers](https://github.com/huggingface/transformers) (Hugging Face Inc., Apache-2.0), [PyTorch](https://github.com/pytorch/pytorch) (PyTorch contributors, BSD-3-Clause), and [OpenCLIP](https://github.com/mlfoundations/open_clip) (ML Foundations / OpenCLIP contributors, MIT). See [vision.md](skills/anime-mad-editor/references/vision.md) for install commands and offline local-weight usage.
  - [gpt-anime-denoise](https://github.com/CXP-2024/gpt-anime-denoise) by CXP-2024 ([hihihihi202](https://space.bilibili.com/3546568969947566) on Bilibili), optional still-image denoiser for existing GPT anime illustrations ([quality.md](skills/anime-mad-editor/references/quality.md)).
- **Read-only documentation references / 参照資料 / 只读参考**：
  - [Remotion Skills](https://github.com/remotion-dev/skills) · [Anthropic Skills](https://github.com/anthropics/skills) · [Superpowers](https://github.com/obra/superpowers) for documentation structure examples (no installation required).

[Skill](skills/anime-mad-editor/SKILL.md) · [Vision / 視覚分類 / 本地视觉](skills/anime-mad-editor/references/vision.md) · [Client brief / 依頼票 / 客户沟通单](skills/anime-mad-editor/templates/client-brief.txt) · [Proposal / 企画案 / 三案模板](skills/anime-mad-editor/templates/proposal.txt) · [Review / 試写 / 审片记录](skills/anime-mad-editor/templates/review.md) · [Checks / 検証 / 自检](docs/checks.md) · [Changelog / 更新履歴 / 更新日志](CHANGELOG.md) · [References / 参考資料 / 参考材料](skills/anime-mad-editor/references/sources.md)

[License / ライセンス / 许可](LICENSE.md) · Text CC BY 4.0 · Code MIT · Media excluded / 映像と音楽は対象外 / 不含样片、截图和第三方素材
