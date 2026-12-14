# Changelog · 更新履歴 · 更新日志

## Anime MAD Editor v1.2.1

### English

Music analysis keeps timestamps inside the requested range, prevents duplicate same-frame cuts and checks tempo transitions against nearby onsets. The offline report handles Windows line endings, narrow screens and active tabs.

Keep now bookmarks a shot without bypassing tags or exclusions. Pending or rejected shots stay out of the exported shortlist. If a visual model stops, the index remains available and the report identifies the first affected shot. Time exclusions omit frames from analysis. For strict no-read requirements, provide permitted clips separately.

Windows verification covered 38 automated tests. The included 15-second example produced 65 onset candidates, an estimate of 145 BPM and 19 shots. No pretrained vision model was evaluated.

### 日本語

指定区間の時刻と同一フレームの重複カットを修正しました。テンポ変化は近傍の打音で確認します。Windows の改行、狭い画面、タブの選択表示に対応しました。

採用しても必須タグや除外条件を維持します。要確認・除外カットは選定表に含めません。モデル停止時も索引と最初の失敗位置を残します。読み取り自体が禁止されている区間がある場合は、許可部分だけのファイルを使ってください。

Windows で自動テスト 38 件を実行しました。同梱の 15 秒作例は起音候補 65 件、推定 145 BPM、19 カットです。学習済みモデルの認識精度は未検証です。

### 中文

音乐标记限制在所选时间段内，同一帧只建议一次切镜，变速交界改用邻近起音校正。修复 Windows 报告测试、窄屏表格和当前标签页显示。

保留镜头时继续检查必选标签和排除项。选镜表不再混入已排除和待复核的镜头。模型中途失败会保留基础索引并标出首个受影响镜头。仅按标签检索时会注明证据来源。严格禁止读取的区间请使用只含许可部分的文件。

Windows 实测 38 项自动测试。随附的 15 秒样片检出 65 个起音候选、约 145 BPM、19 个镜头。结果仅代表该样片，未验证预训练视觉模型的识别准确率。

## v1.2.0 — Intelligent Shot Indexing, Semantic Classification & Combinatorial Retrieval

### English
- **Combinatorial shot retrieval (`matches`, `matches.csv`, `review_queue`, `review_queue.csv`)**: Preserves `--labels` and the full authorized `shots` index while adding repeatable `--find` (logical AND), `--exclude` (logical OR; never auto-relaxed on zero matches), `--motion`, `--min-duration`, `--max-duration`, and `--min-confidence`. Clearly separates visual exclusions (`--exclude`) from analysis exclusions (`--exclude-range`, omitted from the index and thumbnails).
- **Optional strictly-offline local visual backends (`scripts/vision.py`)**: Added real pluggable local backends for `onnx_clip` (ONNX Runtime, MIT), `transformers` (Hugging Face Transformers Apache-2.0 + PyTorch BSD-3-Clause, `local_files_only=True`), and `open_clip` (OpenCLIP, MIT), plus a deterministic `mock` test hook. Off by default (`--vision-backend none`), requires separate explicit confirmation (`--approved-vision` or separate interactive prompt), never downloads weights silently or calls cloud APIs, and gracefully preserves offline base analysis when optional dependencies or local weights are absent.
- **Evidence, multi-frame verification & human overrides**: Added per-shot `semantic_candidates` (label, source, calibrated score, evidence frame time, frame scores, review status, conflict flag), memory-bounded multi-frame verification on long shots (`--verify-frames`), and human review CSV re-import (`--review review.csv`) where manual confirmations and vetoes always override model reruns.
- **Offline shot-review workstation (`report.html`)**: Upgraded shots mode with Matches / Needs Review / All Shots tabs, multi-condition AND/Exclude/duration/review filters, clickable multi-frame evidence timestamp strips, manual Keep/Exclude and per-candidate confirm/veto buttons, vision status & sampling caveats, and local CSV export (`selected-shots.csv`, `review.csv`) with formula-injection protection.

### 日本語
- **複合条件による素材検索（`matches` / `matches.csv` / `review_queue` / `review_queue.csv`）**：従来の `--labels` と全許可カット一覧 `shots` を保持したまま、複数指定可能な `--find`（AND 条件）、`--exclude`（OR 除外・0 件一致でも自動緩和なし）、`--motion`、`--min-duration` / `--max-duration`、`--min-confidence` を追加しました。画面内容の除外（`--exclude`）と解析対象外の区間（`--exclude-range`、索引とサムネイルから除外）を明確に分離しています。
- **任意の完全オフライン視覚バックエンド（`scripts/vision.py`）**：`onnx_clip`（ONNX Runtime / MIT）、`transformers`（Hugging Face Transformers / PyTorch、`local_files_only=True`）、`open_clip`（OpenCLIP / MIT）の 3 種類の実バックエンドとテスト用モックを実装しました。初期設定オフで個別確認（`--approved-vision`）が必須、自動ダウンロード・クラウド推論なし、依存や重みがない場合は状態を明示してオフライン基本機能を維持します。
- **根拠フレーム・複数フレーム検証・手動優先**：各カットに `semantic_candidates`、長尺カットの複数フレーム検証（`--verify-frames`）、手動確認 CSV の再読込（`--review`）を追加。低スコアやフレーム間不一致は `review_queue` に分離され、手動の採用・却下は再実行しても上書きされません。
- **オフライン試写レポート（`report.html`）**：一致候補／要確認／全カットの切替、多条件フィルタ、複数証拠フレームの時刻ジャンプ、手動採用・除外・候補の承認/却下、選鏡表および再読込用 `review.csv` のローカル書き出しに対応しました。

### 中文
- **组合条件检索与时段筛除（`matches`、`matches.csv`、`review_queue`、`review_queue.csv`）**：完整保留旧 `--labels` 与全量已授权镜头索引 `shots`，新增可重复的 `--find`（全满足 AND）、`--exclude`（任一命中即排除，零命中绝不自动放宽）、`--motion`、`--min-duration` / `--max-duration`、`--min-confidence`。严格区分画面排除（`--exclude`）与跳过分析的时间段（`--exclude-range`，跳过分析，不生成缩略图）。
- **可选纯离线本地开源视觉分类（`scripts/vision.py`）**：接入 `onnx_clip`（ONNX Runtime / MIT）、`transformers`（Hugging Face Transformers / PyTorch，严格 `local_files_only=True`）、`open_clip`（OpenCLIP / MIT）三套真实本地后端与可控测试模拟后端；默认关闭（`--vision-backend none`），启用须单独确认（`--approved-vision` 或交互二次确认），绝不静默下载权重或联网推理，缺依赖或缺权重时保留全部离线基础功能并清楚提示状态。
- **证据帧、长镜头多帧核验与人工优先纠错**：每镜头新增 `semantic_candidates`（候选词、来源、分数、证据帧时间、多帧分值、复核状态与冲突标记）、授权区间内有界内存多帧核验（`--verify-frames`）及人工复核回读（`--review review.csv`），低分与多帧冲突自动进入 `review_queue`，人工确认/否决永远优先且重跑不覆盖。
- **离线审片工作台（`report.html`）**：画面报告升级为推荐候选 / 待复核 / 全部镜头三视图，支持多条件组合筛选、显示匹配与排除理由、点选多帧证据缩略图定位、手动保留/排除与候选确认/否决，并可在纯离线模式下导出选镜表 `selected-shots.csv` 与可重导入的 `review.csv`。

---

## v1.1.0 — Intelligent Music Rhythm Analysis & Precision Beat-Cutting

### English
- **Local tempo segmentation (`tempo_segments`, `tempo_segments.csv`)**: Replaced global-only pulse inference with sliding-window phase-locking + Viterbi decoding, exact changepoint refinement, and octave-continuity verification. Handles tempo changes (with or without pauses), distinguishes subdivision densification (8th/16th notes at constant tempo) from genuine tempo shifts, and leaves silence, sustained notes, and unmetered spans empty (`bpm: null`) without inventing beats.
- **Grounded cut suggestions (`cut_suggestions`, `cut_suggestions.csv`)**: Generates `cut`, `hold`, and `review` cues with localized reasons, frame numbers, optional end times, and strength scores. Added `--pacing {fast,balanced,long}` and `--min-cut` (strictly independent of `--gap`, never modifying observed `hits`). Every `cut` aligns within one frame of an observed onset; quiet pickups, unmetered hits, and tempo-transition accents are flagged `review`; sustained tones emit `hold` cues with audio-only slow-motion test window hints requiring visual frame verification.
- **Interactive trilingual HTML report**: Added independent layer visibility checkboxes (tempo segments, inferred beat grid, observed onsets, cut suggestions), four dedicated music views, score definitions, and local media seeking that preserves timecodes and frame numbers even when browser playback is unavailable.
- **Compatibility fix**: Fixed `scripts/subtitles.py` stream-listing parser to support both FFmpeg 6.x (`Output #0, null,` before `Stream mapping:`) and FFmpeg 7+/9+ ordering.

### 日本語
- **区間テンポ推定 (`tempo_segments`, `tempo_segments.csv`)**：単一の全体 BPM に代わり、スライディング窓の位相ロックと Viterbi 復号、境界の精密探索、オクターブ連続性検査を導入しました。テンポ変化や休止に対応し、同テンポでの音符細分化（8 分・16 分音符化）と実際の変速を区別します。無音・持続音・根拠不足の区間は `bpm: null` のままにし、拍を捏造しません。
- **根拠に基づくカット提案 (`cut_suggestions`, `cut_suggestions.csv`)**：`cut`・`hold`・`review` の各提案を理由・フレーム番号・終了時刻（保持区間）・強度付きで出力します。`--pacing {fast,balanced,long}` と `--min-cut` を追加し、`--gap` と独立させ、実測 `hits` を変更しない設計としました。持続音には「スロー試用候補」の音声目安と作画枚数確認の注意を付記します。
- **三言語オフライン HTML レポート**：区間テンポ・推定拍・検出打音・カット提案の個別表示切替、4 種類の表ビュー、スコア説明、および再生不可環境でも時刻とフレーム番号を確認できるローカル試聴シークに対応しました。
- **互換性修正**：`scripts/subtitles.py` のストリーム解析を FFmpeg 6.x と FFmpeg 7+/9+ の両方の出力順序に対応させました。

### 中文
- **分段节拍识别（`tempo_segments`、`tempo_segments.csv`）**：在保留旧字段的基础上新增滑动窗口相位锁定 + Viterbi 路径解码、无停顿变速切点精修与倍速/半速连续性核验，准确识别变速与停顿，区分恒速音符加密与真实变速；静音、延音与证据不足区间输出 `bpm: null`，不强行补拍。
- **精准卡点与剪辑建议（`cut_suggestions`、`cut_suggestions.csv`）**：输出带理由、帧号、起止时间与强度的 `cut` / `hold` / `review` 建议。新增 `--pacing {fast,balanced,long}` 与 `--min-cut`（独立于起音检测 `--gap`，绝不删改实测 `hits`）。所有 `cut` 严格落在实测起音一帧范围内；弱起、无拍区间与变速边界标为 `review`；长音段输出 `hold` 并明确标注“可试慢放区间（仅音频提示，需复核原片帧数与运动）”。
- **三语离线交互报告升级**：音乐报告新增分段节拍、推算拍格、实测起音、剪辑建议四套独立图层开关与独立明细表，支持点击后在用户自选本地音源中跳转定位，无法解码播放时仍可查时间码与帧号，并附置信度与强度含义说明。
- **兼容性修复**：修复 `scripts/subtitles.py` 在 FFmpeg 6.x 与 FFmpeg 7+/9+ 不同段落顺序下的字幕轨解析兼容性问题。

---

## v1.0.0 — Initial Release
- Baseline Codex Skill workflow, three written proposals, 15s preview flow, opt-in local music/shots analysis, subtitle track check/strip tool, and trilingual documentation.
