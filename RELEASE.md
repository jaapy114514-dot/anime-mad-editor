# Anime MAD Editor v1.2.1

## English

Music analysis keeps timestamps inside the requested range, prevents duplicate same-frame cuts and checks tempo transitions against nearby onsets. The offline report handles Windows line endings, narrow screens and active tabs.

Keep now bookmarks a shot without bypassing tags or exclusions. Pending or rejected shots stay out of the exported shortlist. If a visual model stops, the index remains available and the report identifies the first affected shot. Time exclusions omit frames from analysis. For strict no-read requirements, provide permitted clips separately.

Windows verification covered 38 automated tests. The included 15-second example produced 65 onset candidates, an estimate of 145 BPM and 19 shots. No pretrained vision model was evaluated.

## 日本語

指定区間の時刻と同一フレームの重複カットを修正しました。テンポ変化は近傍の打音で確認します。Windows の改行、狭い画面、タブの選択表示に対応しました。

採用しても必須タグや除外条件を維持します。要確認・除外カットは選定表に含めません。モデル停止時も索引と最初の失敗位置を残します。読み取り自体が禁止されている区間がある場合は、許可部分だけのファイルを使ってください。

Windows で自動テスト 38 件を実行しました。同梱の 15 秒作例は起音候補 65 件、推定 145 BPM、19 カットです。学習済みモデルの認識精度は未検証です。

## 中文

音乐标记限制在所选时间段内，同一帧只建议一次切镜，变速交界改用邻近起音校正。修复 Windows 报告测试、窄屏表格和当前标签页显示。

保留镜头时继续检查必选标签和排除项。选镜表不再混入已排除和待复核的镜头。模型中途失败会保留基础索引并标出首个受影响镜头。仅按标签检索时会注明证据来源。严格禁止读取的区间请使用只含许可部分的文件。

Windows 实测 38 项自动测试。随附的 15 秒样片检出 65 个起音候选、约 145 BPM、19 个镜头。结果仅代表该样片，未验证预训练视觉模型的识别准确率。

**Install · インストール · 安装**　`anime-mad-editor-skill.zip` → `anime-mad-editor/SKILL.md`

[Example · 作例 · B 站样片](https://www.bilibili.com/video/BV1RhyTzgEJ2/)
