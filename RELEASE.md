# Anime MAD Editor 1.8.5

**[Download v1.8.5 Skill](https://github.com/jaapy114514-dot/anime-mad-editor/releases/download/v1.8.5/anime-mad-editor-skill-v1.8.5.zip)** · [SHA-256](https://github.com/jaapy114514-dot/anime-mad-editor/releases/download/v1.8.5/SHA256SUMS.txt) · [Stable v1.6.0](https://github.com/jaapy114514-dot/anime-mad-editor/releases/download/v1.6.0/anime-mad-editor-skill-v1.6.0.zip) · [Repository](https://github.com/jaapy114514-dot/anime-mad-editor) · [All releases](https://github.com/jaapy114514-dot/anime-mad-editor/releases)

## 中文

v1.8.5 整合了 `v1.7.0-rc.2`–`rc.5`、`1.8.0`、`1.8.2` 至 `1.8.5` 的全部升级，保留原有 `craft_knowledge_base.v2` 与 45 项手法原始 ID，扩展为跨 AI 可用的 30 维导演级知识库与离线动效检索工具链。

- **五案方向与情绪设计**　`editor.py propose` 支持 `--plans A B C D E`（A 人物叙事、B 动作卡点、C 动态歌词与视觉设计、D 意境意识流、E 蓄力宣泄），可指定子集；情绪铺垫与爆发作为独立选项（1–5 或 `custom`）记录。旧 A/B/C 工程继续兼容。
- **统一阅读协议与 45×30 维知识库**　每次启用通读核心层 30 份文档（`scripts/read_all.py`）与 4 篇原访谈（共 5 页）；`references/kb_deep/` 共 22 份（7 本分册、`techniques_30d.json`、关系矩阵、决策树、跨软件实操手册、证据与局限台账）按问题选读；8 项新手法候选保持隔离只读。
- **记忆快切与卡顿审查**　新增 `references/learning/rapid_memory.md`（15 条快切与局部倒影判断）与只读时间戳/包突发审查脚本 `scripts/cadence_audit.py`。
- **叠画包络与转场硬规则**　新增 `scripts/overlay_envelope.py` 与 `references/emotion.md`；`references/editing.md#dissolve-gates` 明确强鼓与打击接触必硬切、防双脸、连续高光闪叠 ≤ 3 次/秒、纯硬切 A/B 对照，并附八支公开教学片观察与边界说明。
- **Motion Prompt 离线动效索引**　新增 `scripts/motion_prompt.py` 与 `references/kb_deep/motion_prompt.json`（264 项离线索引、10 类返修问题路由、30 项 MAD 试剪建议）。致谢 Shohei Ohtaki 的 [Motion Prompt](https://github.com/showheyohtaki/motion-prompt)（MIT，快照 `258f5f35016d1e2104aac9201f24df7a521cbe52`）。

## English

v1.8.5 consolidates changes from `v1.7.0-rc.2`–`rc.5`, `1.8.0`, `1.8.2`, and `1.8.5` while keeping `craft_knowledge_base.v2` and all 45 original technique IDs backward-compatible.

- **5 directions & emotion planning**: `editor.py propose` supports `--plans A B C D E` (character narrative, action/beat sync, typography/visual design, atmospheric stream of consciousness, build-up & release) alongside 5 independent emotion modes (`1`–`5` or `custom`). Legacy A/B/C projects remain supported.
- **Unified reading & 45×30-dim KB**: 30 core docs (`scripts/read_all.py`) and 4 interviews across 5 pages, plus 22 on-demand files under `references/kb_deep/` (7 guides, relations matrix, decision tree, cross-software implementation handbook, evidence & limitations ledgers) and 8 read-only isolated candidate entries.
- **Rapid memory & cadence audit**: Adds `references/learning/rapid_memory.md` (15 judgments) and read-only `scripts/cadence_audit.py`.
- **Dissolve gates & overlay envelope**: Adds `scripts/overlay_envelope.py`, `references/emotion.md`, hard rules in `editing.md#dissolve-gates` (hard cuts on strong beats, anti-double-face, flash ≤ 3/s, A/B vs hard cut), and notes on 8 public tutorials.
- **Offline Motion Prompt index**: Adds `scripts/motion_prompt.py` and `references/kb_deep/motion_prompt.json` (264 entries, 10 problem routes, 30 MAD trial guides). Credits Shohei Ohtaki's [Motion Prompt](https://github.com/showheyohtaki/motion-prompt) (MIT, snapshot `258f5f35016d1e2104aac9201f24df7a521cbe52`).

## 日本語

v1.8.5 は `v1.7.0-rc.2`〜`rc.5`・`1.8.0`・`1.8.2`・`1.8.5` の更新を統合し、`craft_knowledge_base.v2` および既存 45 手法の ID 互換性を維持しています。

- **5 つの方向と感情設計**：`editor.py propose --plans A B C D E` に対応し、感情設計（1〜5 / `custom`）を独立記録します。
- **統一閲覧プロトコルと 45×30 次元 KB**：コア 30 文書（`scripts/read_all.py`）と 4 本のインタビュー（5 ページ）、オンデマンド詳細 KB 22 文書（7 分冊・隔離された未検証候補 8 件）。
- **高速カット・合成ルール・オフライン動効索引**：`rapid_memory.md` と `cadence_audit.py`、`overlay_envelope.py` とディゾルブ必須ルール、`motion_prompt.py`（[Motion Prompt](https://github.com/showheyohtaki/motion-prompt) MIT 由来の 264 件オフライン索引・10 課題・30 件の試作アドバイス）を追加しました。

## Install · 導入 · 安装

1. Download `anime-mad-editor-skill-v1.8.5.zip` and `SHA256SUMS.txt` from **Assets**. Verify the checksum. GitHub's source archives contain the repository wrapper; for a Skill install, take the dedicated Skill ZIP.
2. Back up the previous folder outside the active skills directory. Extract the inner `anime-mad-editor` folder to a [Codex skills location](https://developers.openai.com/codex/skills/). Confirm `anime-mad-editor/SKILL.md` exists. Restart Codex if necessary.
3. Text-only planning requires no media. Media tools require Python 3.10+, NumPy, Pillow, FFmpeg, and FFprobe.

```text
使用 $anime-mad-editor。只写方案，不打开媒体。把同一段 15 秒副歌按人物、动作、排版设计并说明最重的一拍分别给谁。
```

## Scope · 確認範囲 · 验证边界

- **Package & check scripts (Windows / Python 3.14)**:
  - `scripts/read_all.py --check-structure`: **OK** (`version: 1.8.5`, `core: 30`, `deep: 22`, `guides: 7`, `techniques: 45`, `dimensions: 30`, `links: 142`, `motion: 264 entries / 11 packs / 30 trials / 10 problems`).
  - `scripts/motion_prompt.py --check`: **OK** (`offline: true`).
  - `checks/check_portable.py --cpu`, `checks/check_timing.py --check-v11`, `checks/check_shots.py --check-v12`: **OK**.
- **Legacy repository unit test suite (`python -B -m unittest discover -s tests`)**: **255/263 passed**, 8 legacy assertions failed (kept intact without silently removing or weakening tests):
  - `test_v170_group_g_director_craft` (3): legacy checks expecting `SKILL.md` to list all `MANDATORY_CORE_DOCS` verbatim and `check-kb --loaded` without `interview_notes`.
  - `test_v170_style_library` (3): legacy checks from the pre-1.8.0 schema (`https://` interview URLs in recall payload, `kb_file` read during recall, all 30 core docs mandatory).
  - `test_v13_editor.test_propose_3x15s_previews_and_exchange_formats` (1): legacy test expecting 3 plans (`A/B/C`) whereas `propose` now defaults to 5 (`A/B/C/D/E`).
  - `test_v145_gpu_flow_and_craft.test_preview_server_http_206_bat_no_404_and_benchmark_html` (1).
- **Boundaries**: AI image generation, AI frame interpolation, auto enhancement, and extra atmosphere glow default OFF. Single numeric aesthetic scores are forbidden. Verification scripts check files and declarations only, not comprehension or viewing. Historical video timecodes are not fresh viewing. Synthetic FFmpeg/libass tests do not replace full anime-master regression. No third-party media, fonts, or interview full texts are bundled.

## Local checks, checksum & rollback

Run inside the folder containing `SKILL.md`:

```sh
python -m pip install -r requirements.txt
ffmpeg -version
ffprobe -version
python -B scripts/read_all.py --check-structure
python -B scripts/motion_prompt.py --check
python -B scripts/director_craft.py read-craft --index
python -B scripts/editor.py check-gpu
python -B scripts/lyrics_cli.py check-fonts
```

**Checksum** (`96681acfc0be796afe679461b1192005462a52d195ee4613489267e9176fa251  anime-mad-editor-skill-v1.8.5.zip`):

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath .\anime-mad-editor-skill-v1.8.5.zip
```

```sh
# Linux
sha256sum -c SHA256SUMS.txt
# macOS
shasum -a 256 -c SHA256SUMS.txt
```

**Rollback**: Keep project files, source media, fonts, and previous outputs separate. Move the v1.8.5 folder out of the active skills directory, restore the previous folder, and start a new conversation. Do not merge two versions in place.

[Checks](docs/checks.md) · [v1.7 notes](docs/whats-new-1.7.md) · [Changelog](CHANGELOG.md) · [License](LICENSE.md)
