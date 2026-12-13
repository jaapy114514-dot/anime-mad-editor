# Anime MAD Editor

[English](#english) · [日本語](#日本語) · [中文](#中文)

**[Download Skill ZIP · スキルをダウンロード · 下载独立安装包](https://github.com/jaapy114514-dot/anime-mad-editor/releases/latest/download/anime-mad-editor-skill.zip)**　/　[Releases · リリース · 版本记录](https://github.com/jaapy114514-dot/anime-mad-editor/releases)

**[Watch on Bilibili · 本編を見る · B 站完整样片](https://www.bilibili.com/video/BV1RhyTzgEJ2/)**　 / 　[15-second clip · 15 秒の抜粋 · 15 秒节选](examples/colors-15s.mp4)

[![The Colors Within · きみの色 · 你的颜色](examples/three-portraits.jpg)](https://www.bilibili.com/video/BV1RhyTzgEJ2/)

*The Colors Within × Amen, I'm Going Somewhere*　·　03:54　·　24 fps　·　2880 × 1554

## English

Plan an anime music video with Codex. Compare three written treatments, approve the ideas, then try each one on the same 15 seconds of music. The client can review each step, combine ideas or delegate decisions. The mix follows the scene, dipping under dialogue and returning smoothly.

**You choose what gets analyzed.** Before reading media, the Skill asks which option you want and whether you have any requirements. Both tools are off by default. You can select a time range, a drum emphasis, a sampling rate or shots to exclude.

| Choice | What you get |
|---|---|
| Music only | A six-band spectrum, candidate drum hits, editing frame numbers and a separate estimated beat grid |
| Video only | Shot boundaries, a thumbnail per shot and filters for motion, light, color, detail and length |
| Both | Two independent reports for comparing the music with the footage |
| Neither | Use your own timecodes and shot notes. Text proposals still work |

Results stay local. Open the interactive HTML reports, or use CSV and JSON in your own workflow. **AI image generation is disabled by default.** Delegating edits does not turn it on.

> Try it in Codex — “Use music analysis only. Look at 00:27–00:41, emphasize bass and mark the hits at 24 fps. Leave the film untouched. Show me the markers before editing.”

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
- **Optional tools:** Subtitle handling needs Python 3.10+ and FFmpeg. Music and shot analysis also use NumPy and Pillow. In the installed folder run `python -m pip install -r requirements.txt` and make FFmpeg available. [Commands and outputs](skills/anime-mad-editor/references/analysis.md).

### What to expect

Hold a glance over a sustained note. On the next three beats, cut to a footfall, a key press and the stage. Or let the words carry the rhythm while the camera stays on a face. [See the example timeline](examples/README.md).

Tempo estimates can drift or double. Voices and bass can trigger false hits. Fast pans, dissolves and flashes can obscure cuts. Tags describe visual properties. Confirm character identity and emotion by reviewing the footage. The sample used project-specific rendering code. This package analyzes and plans edits. Full video production requires separate editing and rendering tools. The client templates are in Chinese. Ask Codex to adapt them to your language.

## 日本語

アニメの MAD・AMV を Codex と一緒に構成するためのスキルです。まず文章で 3 案を比較し、確認後に同じ楽曲の 15 秒間を使って各案を試作します。気に入った部分を組み合わせたり、工程ごとに判断を任せたりできます。音量は場面に合わせて微調整し、セリフの間は音楽を下げてから自然に戻します。

**解析を使うかどうかは依頼者が選べます。** 初期状態では両方ともオフです。素材を読み込む前に、希望する機能と条件を確認します。対象区間、低音の強調、映像のサンプリング頻度、除外する場面などを指定できます。

| 選択 | 得られるもの |
|---|---|
| 音楽のみ | 6 帯域のスペクトル、打音の候補とフレーム番号、推定拍の一覧 |
| 映像のみ | カットの境界、サムネイル、動き・明るさ・色調・細かさ・長さによる分類 |
| 両方 | 音と映像を照らし合わせられる 2 つの独立したレポート |
| 使わない | 指定したタイムコードやメモを基に文章で提案 |

結果はローカルに保存します。HTML で確認でき、CSV と JSON も出力します。**AI 画像生成は初期設定で無効です。** 編集を任せても、明示的な依頼がない限り画像は生成しません。

> 依頼例　「音楽だけ解析してください。00:27–00:41 の低音を中心に、24 fps で打点を示してください。映像は解析せず、編集前に結果を見せてください。」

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
- **任意の機能**　字幕ツールには Python 3.10 以上と FFmpeg が必要です。音楽・映像の解析を使う場合は、スキルのフォルダで `python -m pip install -r requirements.txt` を実行すると NumPy と Pillow を導入できます。[コマンドと出力](skills/anime-mad-editor/references/analysis.md)

### 編集例と制約

伸ばした歌声に視線の動きを重ね、続く 3 拍で足元、鍵盤、ステージへと切り替えます。人物の表情を残し、歌詞の動きで拍を刻む方法もあります。[作例の解説](examples/README.md)

拍の推定には倍テンポや半テンポの誤差があり、歌声やベースを打音として拾うこともあります。素早いパンやフェードではカットの確認が必要です。画面の特徴から人物や感情を断定する機能はありません。作例には専用のレンダリング処理を使いました。完成動画の書き出しには別途編集環境が必要です。依頼用テンプレートの原文は中国語です。日本語での出力を指定できます。

## 中文

用 Codex 和客户一起剪 MAD / AMV。先用三套文字方案确认方向，再用同一段音乐各试剪 15 秒。客户可以混搭，也可以只委托其中几步。默认逐步过目，音乐随情绪轻调，保留对白时平滑压低和恢复。

**是否分析，由客户选择。** 两项默认关闭。开始前先问用哪项、有没有具体要求。可以指定区间、鼓点偏好、采样频率和不处理的片段。

| 选择 | 能得到什么 |
|---|---|
| 只分析音乐 | 六频段频谱、鼓点候选、对应帧号，另列推算的节拍网格 |
| 只分析电影 | 镜头起止时间、代表帧，按运动、明暗、色调、饱和度、细节和时长筛选 |
| 两项都用 | 分别生成音乐和画面报告，可对照选镜 |
| 都不用 | 使用客户指定的时间码和镜头说明，照常给出文字提案 |

结果保存在本地，包含交互式 HTML、CSV 和 JSON。**AI 图片生成默认禁用。** “全程你定”和授权分镜均不等于同意生图。

> 可以直接说“只分析音乐第 27–41 秒，偏重低频，按 24 fps 标记鼓点。电影先别扫，剪之前先让我看点位。”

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
- **可选依赖**　字幕工具只需 Python 3.10+ 和 FFmpeg。使用音乐和分镜分析时，还需在技能目录运行 `python -m pip install -r requirements.txt` 安装 NumPy 与 Pillow。纯文字方案不需要这些依赖。[具体命令与输出说明](skills/anime-mad-editor/references/analysis.md)

### 剪法示例和局限

同一段长音可以留给人物抬眼，下一组三拍切落脚、触键和舞台全景。也可以不切镜头，让歌词的大小和位置接住节奏。[看样片时间轴](examples/README.md)

节奏可能出现倍速或半速误判，歌声与贝斯可能被当作鼓点。快速摇镜、闪光和叠化会影响切点。视觉标签不能证明人物身份或情绪。慢放可能顿挫，放大无法补回原片虚焦细节。示例片使用了专门的渲染脚本，本仓库不包含一键生成整片的引擎，视频导出需要另外的剪辑与渲染工具。

---

### Credits · 謝辞 · 致谢

- Thank you to OpenAI for [skill-creator](https://github.com/openai/skills/tree/main/skills/.system/skill-creator) and [skill-installer](https://github.com/openai/skills/tree/main/skills/.system/skill-installer). We used them to validate the package and test installation. パッケージ検証と導入テストに使用しました。感谢两项工具的开发者。它们用于开发验证，日常剪辑无需另装。
- Thanks to the teams behind [Remotion Skills](https://github.com/remotion-dev/skills) · [Anthropic Skills](https://github.com/anthropics/skills) · [Superpowers](https://github.com/obra/superpowers) for their documentation examples. 構成の参考資料です。感谢这些项目的维护者分享文档写法，均无须安装。
- Thanks to the [FFmpeg](https://ffmpeg.org/), [NumPy](https://numpy.org/) and [Pillow](https://python-pillow.org/) contributors. メディア処理と解析に利用しています。感谢这些开源工具的贡献者为媒体处理与分析提供支持。

[Skill](skills/anime-mad-editor/SKILL.md) · [Client brief / 依頼票 / 客户沟通单](skills/anime-mad-editor/templates/client-brief.txt) · [Proposal / 企画案 / 三案模板](skills/anime-mad-editor/templates/proposal.txt) · [Review / 試写 / 审片记录](skills/anime-mad-editor/templates/review.md) · [Checks / 検証 / 自检](docs/checks.md) · [References / 参考資料 / 参考材料](skills/anime-mad-editor/references/sources.md)

[License / ライセンス / 许可](LICENSE.md) · Text CC BY 4.0 · Code MIT · Media excluded / 映像と音楽は対象外 / 不含样片、截图和第三方素材
