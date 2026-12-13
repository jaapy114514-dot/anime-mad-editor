# Image quality options · 画質の選択 · 画质选择

## English

**The client decides.** Keep the original look by default. Choose a short A/B preview, or specify the shots and adjustments. Preserve the original source and compare the same frames at the same size, then watch motion at normal speed. Inspect hair, dark gradients, intentional grain and lettering. Denoising may erase detail, sharpening may create halos, and enlarging a soft frame cannot restore every line. A preview covers only that excerpt. Apply any approved settings within the agreed scope.

**Optional denoising for existing GPT anime stills.** Thank you to CXP-2024, [hihihihi202](https://space.bilibili.com/3546568969947566) on Bilibili, for [gpt-anime-denoise](https://github.com/CXP-2024/gpt-anime-denoise). Install it separately only if the client selects this option for a supplied cover or illustration. It can soften faint shading and fine text. It does not account for motion between frames. This package does not include its code, models or an automatic video pipeline. Accepting denoising leaves AI image generation disabled.

- **Manual** — Download the original repository ZIP from the project link above. Extract the folder containing `SKILL.md`, `denoise.py` and `setup_env.py` to `~/.agents/skills/gpt-anime-denoise`. Keep existing installations intact. Inspect the setup script and run `python setup_env.py` in that folder. Review the proposed dependencies before accepting. The first run may download models. Check disk space, start a new session, then test a copy of one approved still.
- **Ask AI** — “Check whether gpt-anime-denoise is already installed. If missing, use $skill-installer with repository CXP-2024/gpt-anime-denoise, path . and name gpt-anime-denoise. Preserve existing files. Check SKILL.md and setup_env.py, explain dependencies and model downloads, and ask before starting them. Do not process any media yet.”

**Development credits.** Thanks to OpenAI for [skill-creator](https://github.com/openai/skills/tree/main/skills/.system/skill-creator) and [skill-installer](https://github.com/openai/skills/tree/main/skills/.system/skill-installer). We used their validation and installation tools in packaging tests. Normal editing does not depend on either one. Record actual third-party tools and creators in each project's credits, with links and the shots or assets they affected.

## 日本語

**画質は依頼者が選べます。** 初期設定では原画の質感を保ちます。同じ区間で調整前後を試すか、処理するカットと内容を指定できます。元の素材を残し、同じフレームを同じ大きさで比べてから、通常速度でも確認します。髪の線、暗部、意図的な粒子感、文字に注目してください。ノイズ除去で細い線が消えたり、輪郭強調で白い縁が出たりします。拡大しても失われた細部を完全には戻せません。試作だけの依頼を全編に広げません。

**既存の GPT アニメ静止画に限る任意の機能。** [gpt-anime-denoise](https://github.com/CXP-2024/gpt-anime-denoise) を公開してくださった CXP-2024 さん（Bilibili の [hihihihi202](https://space.bilibili.com/3546568969947566) さん）に感謝します。提供済みの表紙やイラストで希望する場合のみ別途導入します。淡い陰影や小さな文字が薄くなることがあり、映像のフレーム間の一貫性は保証されません。コードやモデルは同梱していません。ノイズ除去を選んでも AI 画像生成は有効になりません。

- **手動導入**　上記の公式リポジトリから ZIP を取得します。`SKILL.md`、`denoise.py`、`setup_env.py` が直下にあるフォルダを `~/.agents/skills/gpt-anime-denoise` に置きます。既存版を上書きせず、スクリプトを確認した上でそのフォルダで `python setup_env.py` を実行します。依存関係と容量を確認してから進めてください。初回実行時にはモデルを取得する場合があります。新しいセッションで許可された静止画のコピーを 1 枚だけ試します。
- **AI に依頼**　「gpt-anime-denoise が未導入なら、$skill-installer でリポジトリ CXP-2024/gpt-anime-denoise のルート（パス .）を gpt-anime-denoise という名前で導入してください。既存版を上書きせず、SKILL.md と setup_env.py を確認し、依存関係とモデルのダウンロードは量を説明して承認を待ってください。まだ画像や動画は処理しないでください。」

**開発協力への感謝**　パッケージの検証と導入テストには OpenAI の [skill-creator](https://github.com/openai/skills/tree/main/skills/.system/skill-creator) と [skill-installer](https://github.com/openai/skills/tree/main/skills/.system/skill-installer) を利用しました。両ツールの開発者に感謝します。通常の編集に追加導入は不要です。作品ごとに実際に使用したツール名、作者、リンク、対象カットを記録してください。

## 中文

**画质由客户决定。** 默认保留原片。客户可以只看短片对比，也可以指定镜头和处理方式。保留原文件，取同一时刻、同样大小的画面并排比较，再按正常速度回放。重点看发丝、暗部渐变、颗粒、笔触和小字。降噪可能抹掉纹理，锐化可能出现白边，放大无法还原所有细节。只同意试样时不处理整片。按确认范围应用，逐段记录采用或回退的理由。

**可选的 GPT 动漫静图去噪。** 感谢 CXP-2024（B 站 UP 主 [hihihihi202](https://space.bilibili.com/3546568969947566)）开源 [gpt-anime-denoise](https://github.com/CXP-2024/gpt-anime-denoise)。只有选用这项功能才需要另装，适合已有的 GPT 动漫封面和插画。处理可能淡化阴影或小字，直接套用到电影每一帧可能闪烁。本仓库不包含对方的代码、模型或自动逐帧处理流程。选择去噪不代表允许生成图片。

- **手动安装**　打开上方原项目，下载源码 ZIP。解压后把直接包含 `SKILL.md`、`denoise.py` 和 `setup_env.py` 的文件夹放到 `~/.agents/skills/gpt-anime-denoise`。Windows 可用 `%USERPROFILE%\.agents\skills\gpt-anime-denoise`。已有安装请先核对，保留原版本。阅读脚本后，在该目录运行 `python setup_env.py`。先看依赖与下载量，按需确认。第一次运行可能下载模型。另开对话确认可用后，用一张经允许的图片副本试验。
- **请 AI 安装**　可以直接发送“检查是否已装 gpt-anime-denoise。缺少时，请用 $skill-installer 从 CXP-2024/gpt-anime-denoise 的仓库根目录安装，路径填 .，名称填 gpt-anime-denoise。不要覆盖旧版。核对 SKILL.md 和 setup_env.py，说明依赖、模型下载和磁盘占用，等我同意再下载和配置。暂不处理任何素材。”

**开发致谢**　感谢 OpenAI 的 [skill-creator](https://github.com/openai/skills/tree/main/skills/.system/skill-creator) 与 [skill-installer](https://github.com/openai/skills/tree/main/skills/.system/skill-installer) 开发者。本项目使用它们完成格式检查和安装测试。日常剪辑无须额外安装这两项。实际交付时列出用到的每项第三方 Skill、作者、项目链接和处理范围，仅参考过的项目单独注明。

## Sources · 参考資料 · 来源

- [gpt-anime-denoise](https://github.com/CXP-2024/gpt-anime-denoise) · [Setup](https://github.com/CXP-2024/gpt-anime-denoise/blob/main/setup_env.py) · [Creator / 作者](https://space.bilibili.com/3546568969947566)
- [OpenAI Skills](https://github.com/openai/skills) · [Editing references / 編集資料 / 剪辑参考](sources.md)
