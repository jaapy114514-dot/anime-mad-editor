# Anime MAD Editor

[English](#english) · [日本語](#日本語) · [中文](#中文) · [Install / 安装](#install) · [Checks](docs/checks.md) · [License](LICENSE.md)

**[Download v1.7.0-rc.1 · 下载新版 Skill](https://github.com/jaapy114514-dot/anime-mad-editor/releases/download/v1.7.0-rc.1/anime-mad-editor-skill-v1.7.0-rc.1.zip)** · [SHA-256](https://github.com/jaapy114514-dot/anime-mad-editor/releases/download/v1.7.0-rc.1/SHA256SUMS.txt) · [Stable v1.6.0](https://github.com/jaapy114514-dot/anime-mad-editor/releases/download/v1.6.0/anime-mad-editor-skill-v1.6.0.zip) · [All Releases](https://github.com/jaapy114514-dot/anime-mad-editor/releases) · [1.7.0-rc.1 notes](RELEASE.md)

**同一段副歌，三种剪法。** 先看人物反应、动作落拍和文字构图各自能留下什么，再选择需要细修的版本。

| Preview | English | 日本語 | 中文 |
|---|---|---|---|
| **A** | Character narrative | 人物の表情と物語 | 人物叙事，留住视线与反应 |
| **B** | Action & beat sync | アクションと拍合わせ | 动作卡点与变速，突出接触帧 |
| **C** | Typography & visual design | 歌詞演出と画面構成 | 动态歌词与几何视效，安排阅读停顿 |

## English

Anime MAD Editor is a Codex Skill with local Python and FFmpeg tools for anime music videos. Start with a text brief or compare three sound previews on the same music window. With enough material, `editor.py propose` defaults to 15 seconds per cut. Choose the range or request just one plan. Lyrics require supplied text and timing.

**What changes in RC1** · Review 23 editing techniques, preserve a requested drum cut, audition separate sound stems and compare caption layouts at phone size. The optional bounded-memory path handles layered renders in chunks. See [release notes](RELEASE.md) for constraints.

> Try in Codex — Use $anime-mad-editor. Give me three written treatments for the same 15-second chorus. Explain what lands on the strongest beat. Do not open media or render.

## 日本語

アニメ MAD 制作を支援する Codex スキルです。文章だけで構成を相談できます。素材の使用を許可すると、同じ楽曲区間で人物描写、アクション、歌詞演出の 3 案を音付きで比較できます。素材の長さが十分なら各案は標準で 15 秒です。区間や案は指定できます。

RC1 では 23 の編集手法を参照し、指定したドラムの拍を保護できます。字幕の位置や縁取りをスマホ幅で比べ、別音声を試聴し、変更箇所を元に戻せます。歌詞には利用可能な本文とタイミングが必要です。

> 入力例 — $anime-mad-editor で同じサビの 15 秒を 3 案にしてください。強拍をどの動作で受けるか説明し、今回はファイルを開かず文章だけで提案してください。

## 中文

面向 Codex 的动画 MAD / AMV 剪辑 Skill。先写纸剪方案，也可以在授权后用本地音乐和影片生成有声试剪。默认比较同一段音乐，每案 15 秒，素材不足时按可用区间调整。可指定时间范围或只选其中一案。

**初次体验** · 复制以下任一条到 Codex。

```text
使用 $anime-mad-editor。只写方案，不打开媒体。把同一段 15 秒副歌分别按人物、动作和排版设计，说明最重的一拍分别给谁。
```

```text
使用 $anime-mad-editor。只处理我提供的影片、音乐和定时歌词。获准在本机分析并试剪 00:45 到 01:00，输出 A、B、C 三版有声预览。B 版根据鼓点硬切，C 版避开人物眼睛。保留原文件，先不渲染全片。
```

**三套选项分别解决不同问题**

| 要做的决定 | 可选方案 |
|---|---|
| 自动试剪选哪个方向 | 上方 A 人物叙事、B 动作卡点与变速、C 动态歌词与几何视效 |
| 纸剪如何组织故事 | 连贯叙事、节奏强化、轻意识流 |
| 一句字幕怎么摆 | A 原位、B 换位、C 字重与描边、D 可选放大至 125%。在试剪中比较后再决定 |

选择 [23 条手法](skills/anime-mad-editor/references/craft_knowledge_base.json) 时，先找本片可用的动作与乐句。历史案例在独立的[学习参考](skills/anime-mad-editor/references/sources.md)中。没有对白许可时保持音乐单轨。可选字幕轨可检查或移除，压进画面的文字需要另外处理。

## Install

1. Direct download: [`anime-mad-editor-skill-v1.7.0-rc.1.zip`](https://github.com/jaapy114514-dot/anime-mad-editor/releases/download/v1.7.0-rc.1/anime-mad-editor-skill-v1.7.0-rc.1.zip) + [`SHA256SUMS.txt`](https://github.com/jaapy114514-dot/anime-mad-editor/releases/download/v1.7.0-rc.1/SHA256SUMS.txt) (Pre-release), or browse [Releases](https://github.com/jaapy114514-dot/anime-mad-editor/releases) for [Stable v1.6.0](https://github.com/jaapy114514-dot/anime-mad-editor/releases/download/v1.6.0/anime-mad-editor-skill-v1.6.0.zip). 下载与所需版本相符的 Skill 包。ZIP は展開して使います。
2. Back up the old folder outside the active skills directory. Copy the inner `anime-mad-editor` folder once. 更新前先备份，避免重复安装。展開後は直下に `SKILL.md` があることを確認してください。
3. Use a directory recognized by your Codex installation. [Codex Skills documentation](https://developers.openai.com/codex/skills/) lists `$HOME/.agents/skills/anime-mad-editor/SKILL.md` for a user install. 已有可正常识别的安装可沿用原位置。若未识别，请重启 Codex。
4. Text-only planning needs no media. For local processing, start with Python 3.10+, FFmpeg and FFprobe on PATH. Run the commands below **inside the folder containing SKILL.md**. 处理音视频时先准备本地环境。素材を扱うときだけ依存関係を準備します。

```sh
python -m pip install -r requirements.txt
python -B scripts/editor.py check-gpu
python -B scripts/editor.py propose --help
python -B scripts/lyrics_cli.py check-fonts
```

RC1 also supports `python -B scripts/director_craft.py read-craft`. [More commands / 命令及回滚](RELEASE.md) · [Production / 制作流程](skills/anime-mad-editor/references/production.md) · [Rehearsal / 局部试剪](skills/anime-mad-editor/references/rehearsal.md)

### Privacy and limits · 利用範囲 · 使用边界

The local media scripts need no cloud inference key and do not silently download models. Host chat and package installation may require connectivity. AI image generation, AI frame interpolation, automatic enhancement and atmospheric effects are off by default. Verify preview color, subtitles, mix and timing before delivery.

本地媒体脚本不要求云端推理密钥。默认关闭 AI 生图、AI 补帧、画质增强及额外氛围光效。HDR 预览使用 SDR 映射。手机检查只能提示风险，复杂合成和跨软件交换需在目标设备上复看。

解析とレンダリングはローカルで行います。モデルの自動取得はありません。AI 画像生成、AI 補間、画質補正、追加の光効果は初期設定で無効です。スマホの可読性と他の編集ソフトでの再現性は実機でも確認してください。

### Examples · 作例 · 样片演示

- **[Chainsaw Man: Reze Arc (4K · IRIS OUT) · チェンソーマン レゼ篇 · 电锯人 蕾塞篇（1.6.0 演示）](https://www.bilibili.com/video/BV1ZeUBzVEyx/)** *(Bilibili · Anime MAD Editor 1.6.0)*
- [Your Name. · 君の名は。· 你的名字](https://www.bilibili.com/video/BV1ftUPzJEJC/) *(Bilibili)*
- [The Colors Within · きみの色 · 你的颜色](https://www.bilibili.com/video/BV1RhyTzgEJ2/) *(Bilibili)* · [15 s excerpt](examples/colors-15s.mp4) · [Editing notes](examples/README.md)

[![The Colors Within · きみの色 · 你的颜色](examples/three-portraits.jpg)](https://www.bilibili.com/video/BV1RhyTzgEJ2/)

These earlier edits illustrate creative choices. They do not benchmark the RC1 renderer. 第三方影片、截图与音乐不包含在工具许可内。

### Documentation · 資料 · 文档

[Skill](skills/anime-mad-editor/SKILL.md) · [Director](skills/anime-mad-editor/references/director_workflow.md) · [Analysis](skills/anime-mad-editor/references/analysis.md) · [Subtitles](skills/anime-mad-editor/references/subtitles.md) · [Lyrics](skills/anime-mad-editor/references/kinetic_lyrics.md) · [Engine](skills/anime-mad-editor/references/editing_engine.md) · [更新详解](docs/whats-new-1.7.md) · [Changelog](CHANGELOG.md)

### Credits · 謝辞 · 致谢

- **Used in core analysis & packaging / 利用ツール / 实际使用的基础工具**：
  - [FFmpeg](https://ffmpeg.org/) (LGPL/GPL), [NumPy](https://numpy.org/) (BSD-3-Clause) and [Pillow](https://python-pillow.org/) (MIT-CMU). メディア処理と基本解析に利用しています。用于本地音视频解码、频谱与基础分镜特征分析。
  - OpenAI [skill-creator](https://github.com/openai/skills/tree/main/skills/.system/skill-creator) and [skill-installer](https://github.com/openai/skills/tree/main/skills/.system/skill-installer). パッケージ検証と導入テストに使用（日常編集には不要）。用于开发期包结构校验与安装验证，日常剪辑无需安装。
- **Optional separate installs (off by default) / 任意導入 / 仅供选装**：
  - [ONNX Runtime](https://github.com/microsoft/onnxruntime) (Microsoft / ONNX Runtime contributors, MIT), [Hugging Face Transformers](https://github.com/huggingface/transformers) (Hugging Face Inc., Apache-2.0), [PyTorch](https://github.com/pytorch/pytorch) (PyTorch contributors, BSD-3-Clause), and [OpenCLIP](https://github.com/mlfoundations/open_clip) (ML Foundations / OpenCLIP contributors, MIT). See [vision.md](skills/anime-mad-editor/references/vision.md) for install commands and offline local-weight usage.
  - [gpt-anime-denoise](https://github.com/CXP-2024/gpt-anime-denoise) by CXP-2024 ([hihihihi202](https://space.bilibili.com/3546568969947566) on Bilibili), optional still-image denoiser for existing GPT anime illustrations ([quality.md](skills/anime-mad-editor/references/quality.md)).
- **Read-only architecture & documentation references / 参照資料 / 只读与架构参考（非运行依赖）**：
  - [OpenTimelineIO](https://github.com/AcademySoftwareFoundation/OpenTimelineIO) (ASWF, Apache-2.0) · [PySceneDetect](https://github.com/Breakthrough/PySceneDetect) (BSD-3-Clause) · [libass](https://github.com/libass/libass) (ISC) & [Aegisub](https://github.com/Aegisub/Aegisub) · [Remotion](https://github.com/remotion-dev/remotion) / [Remotion Skills](https://github.com/remotion-dev/skills) · [Motion Canvas](https://github.com/motion-canvas/motion-canvas) (MIT) · [Anthropic Skills](https://github.com/anthropics/skills) · [Superpowers](https://github.com/obra/superpowers). Consulted for NLE interchange schema, no-box subtitle layering, offline review dashboard patterns, and documentation structure (no installation required; see [sources.md](skills/anime-mad-editor/references/learning/sources.md)).

### License · ライセンス · 许可

[LICENSE.md](LICENSE.md) specifies CC BY 4.0 for original instructions, guides and templates, and MIT for the software components listed there. Example media and third-party works are excluded. See [sources and dependencies](skills/anime-mad-editor/references/learning/sources.md).
