# Anime MAD Editor

[English](#english) · [日本語](#日本語) · [中文](#中文) · [Install / 安装](#install) · [Checks](docs/checks.md) · [License](LICENSE.md)

**[Download v1.8.5 · 下载新版 Skill](https://github.com/jaapy114514-dot/anime-mad-editor/releases/download/v1.8.5/anime-mad-editor-skill-v1.8.5.zip)** · [SHA-256](https://github.com/jaapy114514-dot/anime-mad-editor/releases/download/v1.8.5/SHA256SUMS.txt) · [Stable v1.6.0](https://github.com/jaapy114514-dot/anime-mad-editor/releases/download/v1.6.0/anime-mad-editor-skill-v1.6.0.zip) · [All Releases](https://github.com/jaapy114514-dot/anime-mad-editor/releases) · [v1.8.5 notes](RELEASE.md)

**五种剪法、45 项 × 30 维导演级手法库、264 项 Motion Prompt 离线动效索引。** 从文字方案到有声试剪、字幕可读性复核与局部可撤销返修，按本片素材与授权推进。

| Direction | English | 日本語 | 中文 |
|---|---|---|---|
| **A** | Character narrative | 人物の表情と物語 | 人物叙事，留住视线与反应 |
| **B** | Action & beat sync | アクションと拍合わせ | 动作卡点与变速，突出接触帧 |
| **C** | Typography & visual design | 歌詞演出と画面構成 | 动态歌词与视觉设计，安排阅读停顿 |
| **D** | Atmospheric stream of consciousness | 情景・意識の流れ | 意境意识流，以意象、光色与视线相连 |
| **E** | Build-up & release | 蓄積と解放 | 蓄力宣泄，交代付出、落点与回应 |

## English

Anime MAD Editor is an offline Codex Skill with local Python and FFmpeg tools for anime MAD / AMV editing. Start with text-only planning or compare sound previews on the same music window (`editor.py propose --plans A B C D E`; defaults to 15 seconds per cut when source permits). Lyrics require supplied text and timing.

**What's new in v1.8.5** · Unified reading protocol (30 core docs + 4 interviews across 5 pages + 22 on-demand deep KB files across 7 guides), a 45-technique × 30-dimension editing KB (`craft_knowledge_base.v2`, 8 read-only isolated candidates), 5 editing directions paired with 5 independent emotion modes, 15 rapid-memory rules with `cadence_audit.py`, `overlay_envelope.py` plus dissolve hard gates (hard cuts on strong beats, anti-double-face, flash ≤ 3/s, A/B vs hard cut), and a 264-entry offline Motion Prompt index (10 revision problems, 30 MAD trial guides) via `motion_prompt.py`. See [release notes](RELEASE.md) and [CHANGELOG](CHANGELOG.md).

> Try in Codex — Use $anime-mad-editor. Give me written treatments for the same 15-second chorus without opening media or rendering. Explain what lands on the strongest beat.

## 日本語

アニメ MAD / AMV 制作を支援するオフライン Codex スキルです。文章だけの構成相談から、素材許可後のローカル有声試写（`editor.py propose --plans A B C D E`、素材が十分なら標準 15 秒）まで対応します。歌詞には利用可能な本文とタイミングが必要です。

**v1.8.5 の主な更新** · コア 30 文書・4 本のインタビュー（5 ページ）・オンデマンド詳細 KB 22 文書（7 分冊）、45 手法 × 30 次元の知識ベース（隔離された未検証候補 8 件）、5 つの編集方向と独立した 5 つの感情設計、記憶の高速カット 15 則と `cadence_audit.py`、2 層合成エンベロープ `overlay_envelope.py` とディゾルブ必須ルール（強拍はハードカット・二重顔防止・閃光は毎秒 3 回以下・A/B 比較）、[Motion Prompt](https://github.com/showheyohtaki/motion-prompt) 由来の 264 件オフライン索引（10 種の修正課題・30 件の試作アドバイス）と `motion_prompt.py` を収録しました。

> 入力例 — $anime-mad-editor で同じサビの 15 秒を構成案として提案してください。強拍をどの動作で受けるか説明し、今回はファイルを開かず文章だけで返してください。

## 中文

面向 Codex 的动画 MAD / AMV 离线剪辑 Skill。可先做纯文字方案，也可在授权后用本地音乐和影片生成有声试剪（`editor.py propose --plans A B C D E`，可指定子集与时间范围；素材充足时默认每案 15 秒）。

**初次体验** · 复制以下任一条到 Codex。

```text
使用 $anime-mad-editor。只写方案，不打开媒体。把同一段 15 秒副歌按人物、动作、排版设计并说明最重的一拍分别给谁。
```

```text
使用 $anime-mad-editor。只处理我提供的影片、音乐和定时歌词。获准在本机分析并试剪 00:45 到 01:00，输出 A、B、C 三版有声预览。B 版根据鼓点硬切，C 版避开人物眼睛。保留原文件，先不渲染全片。
```

**不同决策各自独立**

| 要做的决定 | 可选方案 |
|---|---|
| 创作方向（纸剪 / `propose --plans`） | A 人物叙事、B 动作卡点、C 动态歌词与视觉设计、D 意境意识流、E 蓄力宣泄（可只选子集；旧 A/B/C 工程仍兼容） |
| 情绪铺垫与爆发（`emotion_choice`） | 1 自然铺垫后释放、2 铺垫后骤静或顿悟、3 直接爆发后补原因、4 持续积累不集中爆发、5 不预设铺垫爆发，或 `custom` |
| 单句字幕试剪（`rehearse` 局部对比） | A 原位、B 换位、C 字重与描边、D 可选放大至 125%（不替代上方五种创作方向） |

**v1.8.5 核心内容**

- **统一阅读与校验**：每次启用通读核心层 30 份文档（`read_all.py`）与 4 篇原访谈（共 5 页）；22 份深度知识库（7 本分册）按问题选读。
- **45 项手法 × 30 维知识库**：保留 `craft_knowledge_base.v2` 与全部原 ID，关联 `techniques_30d.json`、手法关系矩阵、导演决策树、跨软件实操手册、证据台账与局限说明；8 项新手法候选保持隔离只读。
- **记忆快切与卡顿排查**：新增 15 条记忆快切判断（`rapid_memory.md`）、`cadence_audit.py` 时间戳与包突发只读审查。
- **转场型叠化与包络工具**：`editing.md#dissolve-gates` 明确硬规则（强鼓与打击接触必硬切、防双脸、连续高光闪叠 ≤ 3 次/秒、同乐句 A/B 对照纯硬切）；提供 `overlay_envelope.py` 规划双层权重表。
- **Motion Prompt 离线检索**：新增 `motion_prompt.py` 与 `motion_prompt.json`（264 项离线索引、10 类返修问题路由、30 项 MAD 试剪建议）。

## Install

1. Direct download: [`anime-mad-editor-skill-v1.8.5.zip`](https://github.com/jaapy114514-dot/anime-mad-editor/releases/download/v1.8.5/anime-mad-editor-skill-v1.8.5.zip) + [`SHA256SUMS.txt`](https://github.com/jaapy114514-dot/anime-mad-editor/releases/download/v1.8.5/SHA256SUMS.txt), or browse [Releases](https://github.com/jaapy114514-dot/anime-mad-editor/releases) for [Stable v1.6.0](https://github.com/jaapy114514-dot/anime-mad-editor/releases/download/v1.6.0/anime-mad-editor-skill-v1.6.0.zip). 下载与所需版本相符的 Skill 包。ZIP は展開して使います。
2. Back up the old folder outside the active skills directory. Copy the inner `anime-mad-editor` folder once. 更新前先备份，避免重复安装。展開後は直下に `SKILL.md` があることを確認してください。
3. Use a directory recognized by your Codex installation. [Codex Skills documentation](https://developers.openai.com/codex/skills/) lists `$HOME/.agents/skills/anime-mad-editor/SKILL.md` for a user install. 已有可正常识别的安装可沿用原位置。若未识别，请重启 Codex。
4. Text-only planning needs no media. For local processing, start with Python 3.10+, FFmpeg and FFprobe on PATH. Run the commands below **inside the folder containing SKILL.md**. 处理音视频时先准备本地环境。素材を扱うときだけ依存関係を準備します。

```sh
python -m pip install -r requirements.txt
python -B scripts/read_all.py --check-structure
python -B scripts/motion_prompt.py --check
python -B scripts/director_craft.py read-craft --index
python -B scripts/editor.py check-gpu
python -B scripts/lyrics_cli.py check-fonts
```

[More commands / 命令及回滚](RELEASE.md) · [Deep KB / 深度知识库](skills/anime-mad-editor/references/kb_deep/README.md) · [Production / 制作流程](skills/anime-mad-editor/references/production.md) · [Rehearsal / 局部试剪](skills/anime-mad-editor/references/rehearsal.md)

### Privacy and limits · 利用範囲 · 使用边界

The local media scripts need no cloud inference key and do not silently download models. Host chat and package installation may require connectivity. AI image generation, AI frame interpolation, automatic enhancement and extra atmospheric glow are off by default. Single numeric aesthetic scores are forbidden. `read_all.py` and `check-kb` verify files and declarations only, not comprehension or viewing; historical timecodes do not represent fresh viewing; FFmpeg/libass synthetic tests do not substitute full anime-master regression. No third-party media, fonts, or interview full texts are bundled.

本地媒体脚本不要求云端推理密钥。默认关闭 AI 生图、AI 补帧、画质增强及额外氛围光效，禁用单一审美总分。`read_all.py` / `check-kb` 仅核验文件与声明，不证明看片或理解；历史拉片时间码不等于本次重看；FFmpeg/libass 合成测试不等于真实动漫母带整片回归。未随包分发第三方影片、音频、字体或访谈原文。HDR 预览使用 SDR 映射。

解析とレンダリングはローカルで行います。AI 画像生成、AI 補間、画質補正、追加の光効果は初期設定で無効です。単一の美観スコアは出力しません。検証スクリプトはファイルと申告内容のみを確認し、視聴や理解を保証するものではありません。第三者の映像・音源・フォント・インタビュー全文は同梱しません。

### Examples · 作例 · 样片演示

- **[Chainsaw Man: Reze Arc (4K · IRIS OUT) · チェンソーマン レゼ篇 · 电锯人 蕾塞篇（1.6.0 演示）](https://www.bilibili.com/video/BV1ZeUBzVEyx/)** *(Bilibili · Anime MAD Editor 1.6.0)*
- [Your Name. · 君の名は。· 你的名字](https://www.bilibili.com/video/BV1ftUPzJEJC/) *(Bilibili)*
- [The Colors Within · きみの色 · 你的颜色](https://www.bilibili.com/video/BV1RhyTzgEJ2/) *(Bilibili)* · [15 s excerpt](examples/colors-15s.mp4) · [Editing notes](examples/README.md)

[![The Colors Within · きみの色 · 你的颜色](examples/three-portraits.jpg)](https://www.bilibili.com/video/BV1RhyTzgEJ2/)

These earlier edits illustrate creative choices from prior releases. They do not benchmark the v1.8.5 renderer. 第三方影片、截图与音乐不包含在工具许可内。

### Documentation · 資料 · 文档

[Skill](skills/anime-mad-editor/SKILL.md) · [Deep KB](skills/anime-mad-editor/references/kb_deep/README.md) · [Motion Prompt Guide](skills/anime-mad-editor/references/kb_deep/motion_prompt.md) · [Director](skills/anime-mad-editor/references/director_workflow.md) · [Analysis](skills/anime-mad-editor/references/analysis.md) · [Subtitles](skills/anime-mad-editor/references/subtitles.md) · [Lyrics](skills/anime-mad-editor/references/kinetic_lyrics.md) · [Engine](skills/anime-mad-editor/references/editing_engine.md) · [v1.7 notes](docs/whats-new-1.7.md) · [Changelog](CHANGELOG.md)

### Credits · 謝辞 · 致谢

- **Motion Prompt（离线动效索引来源 / Offline Motion Index Source / モーション索引の出典）**：
  - **[Motion Prompt](https://github.com/showheyohtaki/motion-prompt)** by Shohei Ohtaki（MIT License · [在线预览 / Gallery](https://showheyohtaki.github.io/motion-prompt/) · 引用快照 [`258f5f35016d1e2104aac9201f24df7a521cbe52`](https://github.com/showheyohtaki/motion-prompt/tree/258f5f35016d1e2104aac9201f24df7a521cbe52)）。264 项离线索引中的外部条目名称、标识与分组来自该项目；中文选用提示、10 类问题路由及 30 项 MAD 试剪建议属本包编写。不执行外部代码、无运行时外部依赖；完整 MIT 许可正文见 [LICENSE.md](LICENSE.md)。
- **Used in core analysis & packaging / 利用ツール / 实际使用的基础工具**：
  - [FFmpeg](https://ffmpeg.org/) (LGPL/GPL), [NumPy](https://numpy.org/) (BSD-3-Clause) and [Pillow](https://python-pillow.org/) (MIT-CMU). メディア処理と基本解析に利用しています。用于本地音视频解码、频谱与基础分镜特征分析。
  - OpenAI [skill-creator](https://github.com/openai/skills/tree/main/skills/.system/skill-creator) and [skill-installer](https://github.com/openai/skills/tree/main/skills/.system/skill-installer). パッケージ検証と導入テストに使用（日常編集には不要）。用于开发期包结构校验与安装验证，日常剪辑无需安装。
- **Optional separate installs (off by default) / 任意導入 / 仅供选装**：
  - [ONNX Runtime](https://github.com/microsoft/onnxruntime) (Microsoft / ONNX Runtime contributors, MIT), [Hugging Face Transformers](https://github.com/huggingface/transformers) (Hugging Face Inc., Apache-2.0), [PyTorch](https://github.com/pytorch/pytorch) (PyTorch contributors, BSD-3-Clause), and [OpenCLIP](https://github.com/mlfoundations/open_clip) (ML Foundations / OpenCLIP contributors, MIT). See [vision.md](skills/anime-mad-editor/references/vision.md) for install commands and offline local-weight usage.
  - [gpt-anime-denoise](https://github.com/CXP-2024/gpt-anime-denoise) by CXP-2024 ([hihihihi202](https://space.bilibili.com/3546568969947566) on Bilibili), optional still-image denoiser for existing GPT anime illustrations ([quality.md](skills/anime-mad-editor/references/quality.md)).
- **Read-only architecture & documentation references / 参照資料 / 只读与架构参考（非运行依赖）**：
  - [OpenTimelineIO](https://github.com/AcademySoftwareFoundation/OpenTimelineIO) (ASWF, Apache-2.0) · [PySceneDetect](https://github.com/Breakthrough/PySceneDetect) (BSD-3-Clause) · [libass](https://github.com/libass/libass) (ISC) & [Aegisub](https://github.com/Aegisub/Aegisub) · [Remotion](https://github.com/remotion-dev/remotion) / [Remotion Skills](https://github.com/remotion-dev/skills) · [Motion Canvas](https://github.com/motion-canvas/motion-canvas) (MIT) · [Anthropic Skills](https://github.com/anthropics/skills) · [Superpowers](https://github.com/obra/superpowers). Consulted for NLE interchange schema, no-box subtitle layering, offline review dashboard patterns, and documentation structure (no installation required; see [sources.md](skills/anime-mad-editor/references/learning/sources.md)).

### License · ライセンス · 许可

[LICENSE.md](LICENSE.md) specifies CC BY 4.0 for original instructions, guides and templates, MIT for the software components listed there, and preserves the MIT license of Motion Prompt (Shohei Ohtaki). Example media and third-party works are excluded. See [sources and dependencies](skills/anime-mad-editor/references/learning/sources.md).
