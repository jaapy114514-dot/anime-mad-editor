# Anime MAD Editor · 1.6.0

[English](#english) · [日本語](#日本語) · [中文](#中文) · [Release](RELEASE.md) · [Checks](docs/checks.md) · [License](LICENSE.md)

**[Download Skill ZIP · スキルをダウンロード · 下载独立安装包](https://github.com/jaapy114514-dot/anime-mad-editor/releases/download/v1.6.0/anime-mad-editor-skill-v1.6.0.zip)**　/　[Releases · リリース · 版本记录](https://github.com/jaapy114514-dot/anime-mad-editor/releases)

### Demo Videos · 演示样片 · デモ映像

- **[Your Name. (Narrative MAD) · 君の名は。物語 MAD · 【君名 剧情向 MAD】](https://www.bilibili.com/video/BV1ftUPzJEJC/)** *(Bilibili)*
- **[The Colors Within · きみの色 · 你的颜色（B 站完整样片）](https://www.bilibili.com/video/BV1RhyTzgEJ2/)**　/　[15-second clip · 15 秒の抜粋 · 15 秒节选](examples/colors-15s.mp4)

[![The Colors Within · きみの色 · 你的颜色](examples/three-portraits.jpg)](https://www.bilibili.com/video/BV1RhyTzgEJ2/)


*The Colors Within × Amen, I'm Going Somewhere*　·　03:54　·　24 fps　·　2880 × 1554

## English
An offline assistant and CLI for anime music videos. Start with a text brief, optional music and shot analysis, or three comparable previews. Version 1.6.0 adds optional uncut ranges, source discontinuity review and lyric coverage reports. Check cuts, typography and audio by eye and ear.

1. Copy the inner `skills/anime-mad-editor` folder or extract the standalone Skill ZIP into your Codex skills directory. Keep SKILL.md immediately inside anime-mad-editor. Preserve your previous version. Start a fresh chat and try `$anime-mad-editor Give me three text-only ideas for a band. Do not open media.`
2. For local media work use Python 3.10+, FFmpeg, NumPy and Pillow. Run the commands below from the Skill folder. Text planning can be used alone.
3. Select source subtitles independently of new lyrics. Stream copying can remove separate tracks. Burned-in lettering remains in the picture. Ask for a clean source when possible. The preview maps HDR to SDR. Check visual quality before export.

## 日本語

アニメ MAD の構成案、拍とカットの解析、三案の試作、歌詞組み、部分修正をローカルで行います。旧版を保存し、配布 ZIP 内の anime-mad-editor フォルダーを Codex のスキル置き場へ展開します。新しい会話で「素材を開かず文章で三案」と指定できます。映像を扱う場合は下のコマンドをスキルのフォルダーで実行します。

元の字幕と新しい歌詞を別々に選びます。焼き付け字幕には字幕なしの素材を推奨します。プレビューは SDR です。自動選択したカット、文字の位置、原音の前後、字幕の時刻は試写して確認してください。

`--keep-ranges` で動作を残し、`review_keep` と `review_layout` で元映像の切り替わりと歌詞の位置を再確認できます。

## 中文

支持纯文字提案、可选本地音画分析、三案试剪、歌词与返修。先备份旧版。把独立包中的 anime-mad-editor 目录放入 Codex 的用户 Skill 目录，确认下层直接可见 SKILL.md。新会话可测试“只给三套文字方案，不打开素材”。处理媒体时在 Skill 根目录执行下列命令。

原片可选字幕可以单独移除，已压进画面的字幕优先换无字源。成片新歌词独立选择。自动剪辑需要回看，HDR 输入会映射为 SDR。默认关闭 AI 生图、补帧、增强、氛围光效、原声音桥与外部模型。没有模型下载、云推理或密钥要求。

先看 [乐句与画面](skills/anime-mad-editor/references/phrase_design.md)。需要保留动作或表情时，在新计划用 [保护区间](skills/anime-mad-editor/references/editing_engine.md)。按 [歌词检查](skills/anime-mad-editor/references/kinetic_lyrics.md) 核对漏采镜头、字色和停读。

### Local commands · 実行例 · 本地命令

```sh
python -m pip install -r requirements.txt
python scripts/editor.py check-gpu
python scripts/analyze.py --help
python scripts/editor.py propose --help
python scripts/lyrics_cli.py check-fonts
```

- [Skill](skills/anime-mad-editor/SKILL.md) · [Analysis](skills/anime-mad-editor/references/analysis.md) · [Subtitles](skills/anime-mad-editor/references/subtitles.md)
- [Editing & audio](skills/anime-mad-editor/references/editing_engine.md) · [Typography](skills/anime-mad-editor/references/kinetic_lyrics.md) · [Quality](skills/anime-mad-editor/references/quality.md) · [Vision](skills/anime-mad-editor/references/vision.md)
- [Project references](skills/anime-mad-editor/references/sources.md) · [Changelog](CHANGELOG.md) · [Examples](examples/)

GPU, decode and encode capabilities vary independently. Use `--no-gpu` for a CPU comparison. Preview proxies are optional. No model is bundled. Install additional components only for an explicitly selected task. The reference links below include historical development credits.

### Credits · 謝辞 · 致谢

- **Used in core analysis & packaging / 利用ツール / 实际使用的基础工具**：
  - [FFmpeg](https://ffmpeg.org/) (LGPL/GPL), [NumPy](https://numpy.org/) (BSD-3-Clause) and [Pillow](https://python-pillow.org/) (MIT-CMU). メディア処理と基本解析に利用しています。用于本地音视频解码、频谱与基础分镜特征分析。
  - OpenAI [skill-creator](https://github.com/openai/skills/tree/main/skills/.system/skill-creator) and [skill-installer](https://github.com/openai/skills/tree/main/skills/.system/skill-installer). パッケージ検証と導入テストに使用（日常編集には不要）。用于开发期包结构校验与安装验证，日常剪辑无需安装。
- **Optional separate installs (off by default) / 任意導入 / 仅供选装**：
  - [ONNX Runtime](https://github.com/microsoft/onnxruntime) (Microsoft / ONNX Runtime contributors, MIT), [Hugging Face Transformers](https://github.com/huggingface/transformers) (Hugging Face Inc., Apache-2.0), [PyTorch](https://github.com/pytorch/pytorch) (PyTorch contributors, BSD-3-Clause), and [OpenCLIP](https://github.com/mlfoundations/open_clip) (ML Foundations / OpenCLIP contributors, MIT). See [vision.md](skills/anime-mad-editor/references/vision.md) for install commands and offline local-weight usage.
  - [gpt-anime-denoise](https://github.com/CXP-2024/gpt-anime-denoise) by CXP-2024 ([hihihihi202](https://space.bilibili.com/3546568969947566) on Bilibili), optional still-image denoiser for existing GPT anime illustrations ([quality.md](skills/anime-mad-editor/references/quality.md)).
- **Read-only architecture & documentation references / 参照資料 / 只读与架构参考（非运行依赖）**：
  - [OpenTimelineIO](https://github.com/AcademySoftwareFoundation/OpenTimelineIO) (ASWF, Apache-2.0) · [PySceneDetect](https://github.com/Breakthrough/PySceneDetect) (BSD-3-Clause) · [libass](https://github.com/libass/libass) (ISC) & [Aegisub](https://github.com/Aegisub/Aegisub) · [Remotion](https://github.com/remotion-dev/remotion) / [Remotion Skills](https://github.com/remotion-dev/skills) · [Motion Canvas](https://github.com/motion-canvas/motion-canvas) (MIT) · [Anthropic Skills](https://github.com/anthropics/skills) · [Superpowers](https://github.com/obra/superpowers). Consulted for NLE interchange schema, no-box subtitle layering, offline review dashboard patterns, and documentation structure (no installation required; see [sources.md](skills/anime-mad-editor/references/sources.md)).

[Skill](skills/anime-mad-editor/SKILL.md) · [Edit Engine / 自動編集 / 自动剪辑](skills/anime-mad-editor/references/editing_engine.md) · [Kinetic Lyrics / 動的歌詞 / 动态歌词](skills/anime-mad-editor/references/kinetic_lyrics.md) · [Vision / 視覚分類 / 本地视觉](skills/anime-mad-editor/references/vision.md) · [Client brief / 依頼票 / 客户沟通单](skills/anime-mad-editor/templates/client-brief.txt) · [Proposal / 企画案 / 三案模板](skills/anime-mad-editor/templates/proposal.txt) · [Review / 試写 / 审片记录](skills/anime-mad-editor/templates/review.md) · [Checks / 検証 / 自检](docs/checks.md) · [Changelog / 更新履歴 / 更新日志](CHANGELOG.md) · [References / 参考資料 / 参考材料](skills/anime-mad-editor/references/sources.md)

[License / ライセンス / 许可](LICENSE.md) · Text CC BY 4.0 · Code MIT · Media excluded / 映像と音楽は対象外 / 不含样片、截图和第三方素材
