# Anime MAD Editor 1.7.0-rc.1

**v1.7.0-rc.1 · Pre-release · リリース候補 · 候选版**

**[Download v1.7.0-rc.1 Skill](https://github.com/jaapy114514-dot/anime-mad-editor/releases/download/v1.7.0-rc.1/anime-mad-editor-skill-v1.7.0-rc.1.zip)** · [SHA-256](https://github.com/jaapy114514-dot/anime-mad-editor/releases/download/v1.7.0-rc.1/SHA256SUMS.txt) · [Stable v1.6.0](https://github.com/jaapy114514-dot/anime-mad-editor/releases/download/v1.6.0/anime-mad-editor-skill-v1.6.0.zip) · [Repository](https://github.com/jaapy114514-dot/anime-mad-editor) · [All releases](https://github.com/jaapy114514-dot/anime-mad-editor/releases)

## 中文

用同一段副歌比较人物反应、动作卡点和文字构图。确定剪法后，单独检查字幕与声音，保留原版用于对照。

- **同段三案**　A 人物叙事，B 动作卡点与变速，C 动态歌词与几何视效。素材充足时默认每版 15 秒。可指定范围或只做一案。
- **导演决策**　23 条手法、9 项剪前方案、11 项剪后自审。按本片镜头和音乐选择，作品出处与时间码独立保存。纸剪另有轻意识流路线。
- **动作与声音**　分开检查换镜和镜内接触。可保护指定鼓点、从已审核的同源镜头池换镜，或加入获准的对白、环境声和音效作局部试听。
- **手机字幕**　核对局部字芯、描边、亮底与运动遮挡。对比原位、换位、调整字重描边和可选的 125% 主字。候选有冲突时保留原决定。
- **渲染与交换**　新增可选的分块多层渲染、像素对齐分屏和 Blender 4.5 硬切工程回读。复杂变速、合成与混音仍需在目标软件复核。

## English

Compare three cuts of the same music window. Plan A follows the characters, B lands actions on accents, and C explores lyrics and graphic composition. Each preview defaults to 15 seconds when the source permits. The separate paper planner also supports a light stream-of-consciousness treatment.

RC1 adds 23 searchable techniques, a nine-part director plan, 11 review checks, lock-aware revisions, stem auditions and phone-width caption comparisons. Bounded-memory rendering and pixel-aligned split crops are optional. Blender readback covers a limited cuts-only workflow.

## 日本語

同じ楽曲区間を、A 人物描写、B アクションと拍合わせ、C 歌詞と画面構成の 3 案で比較できます。素材が十分にあれば各案は標準で 15 秒です。構成案では記憶や情景をつなぐ表現も選べます。

23 の編集手法、9 項目の演出プラン、11 項目の試写チェックに対応します。指定したカットを保護し、音声を個別に試聴できます。字幕は位置、縁取り、拡大をスマホ幅で比較できます。メモリ使用量を抑える分割処理は任意です。Blender での再読み込みは単純なカット編集に限ります。

## Install · 導入 · 安装

1. Download `anime-mad-editor-skill-v1.7.0-rc.1.zip` and `SHA256SUMS.txt` from **Assets**. Verify the checksum. GitHub’s source archives contain the repository. For a Skill install, take the dedicated Skill ZIP.
2. Back up the previous folder outside the active skills directory. Extract the inner `anime-mad-editor` folder to a [Codex skills location](https://developers.openai.com/codex/skills/). Confirm `anime-mad-editor/SKILL.md` exists. Restart Codex if necessary.
3. 先用纯文字测试。媒体处理需要 Python 3.10+、NumPy、Pillow、FFmpeg 及 FFprobe。旧版备份放在 Skill 扫描目录外，回退时换回原文件夹并重新加载。

```text
使用 $anime-mad-editor。只给同一段 15 秒副歌的三套文字方案，不打开文件，不渲染。说清最强一拍怎么处理。
```

## Scope · 確認範囲 · 验证边界

The pre-reorganization RC1 build passed 261 tests on the first pass and two loopback tests on a separate rerun. The documentation reorganization was checked separately. No new full-suite run is claimed for that step.

此前本机 4K 技术样片覆盖 60 秒、24 fps、1,440 帧。手机可读性仍需人工复看。其他显卡、操作系统以及 Premiere、Resolve、Final Cut 的原生回读未全面验证。旧工程兼容标识可显示 1.6.0。

AI 生图、AI 补帧、自动画质增强和额外氛围光效默认关闭。媒体处理脚本无静默权重下载，不要求云端推理密钥。

## Local checks and rollback · 導入確認と復元 · 安装检查与回退

Open a shell in the folder containing `SKILL.md`. 在包含 `SKILL.md` 的目录运行。メディア処理用の環境で実行してください。

```sh
python -m pip install -r requirements.txt
ffmpeg -version
ffprobe -version
python -B scripts/director_craft.py read-craft
python -B scripts/editor.py check-gpu
python -B scripts/lyrics_cli.py check-fonts
```

**Checksum** · 在下载目录任选一种校验方式。将安装包的 64 位十六进制结果与同一发行页的 `SHA256SUMS.txt` 对照。

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath .\anime-mad-editor-skill-v1.7.0-rc.1.zip
```

```sh
# Linux
sha256sum -c SHA256SUMS.txt
# macOS
shasum -a 256 -c SHA256SUMS.txt
```

**Rollback** · Keep project files, source media, fonts and previous outputs separate. Move the RC folder out of the active skills directory, restore the previous folder, and start a new conversation. Keep old project copies for comparison. 遇到新版决策单、音轨或缓存不兼容时，使用旧工程副本，不要将两个版本合并安装。旧版に戻す場合は以前のプロジェクトも別に保持してください。

[Checks](docs/checks.md) · [Detailed changes](docs/whats-new-1.7.md) · [Changelog](CHANGELOG.md) · [License](LICENSE.md)
