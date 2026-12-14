# Optional local visual classification · ローカル視覚分類（任意）· 可选本地视觉分类

English · 日本語 · 中文

## English

Local visual classification is **off by default** (`--vision-backend none`). Shots mode works completely offline with shot detection, visual property tags, human `--labels` CSV, combinatorial `--find` / `--exclude`, skipped `--exclude-range`, and `--review` overrides without installing any ML framework.

Only enable a local visual backend after explicitly confirming: target categories, authorized time ranges, excluded concepts/ranges, and the specific local model path you already own. **No silent downloads, no cloud APIs, and no AI image generation.**

### Supported local open-source backends

| Backend flag | Third-party project | Authors | License | Source | Install command |
|---|---|---|---|---|---|
| `onnx_clip` | ONNX Runtime | Microsoft / ONNX Runtime contributors | MIT | https://github.com/microsoft/onnxruntime | `python -m pip install onnxruntime` (or `pip install -r requirements-vision.txt`) |
| `transformers` | Hugging Face Transformers & PyTorch | Hugging Face Inc. & PyTorch contributors | Apache-2.0 / BSD-3-Clause | https://github.com/huggingface/transformers | `python -m pip install transformers torch` |
| `open_clip` | OpenCLIP | ML Foundations / OpenCLIP contributors | MIT | https://github.com/mlfoundations/open_clip | `python -m pip install open-clip-torch torch` |

- **`transformers`**: Point `--vision-model` to a local directory containing a pre-downloaded CLIP, SigLIP / SigLIP2, or Chinese-CLIP checkpoint. Loaded strictly with `local_files_only=True` and `HF_HUB_OFFLINE=1`.
- **`open_clip`**: Point `--vision-model` to an existing local checkpoint file (`.pt` / `.safetensors`) and set `--vision-arch` (e.g. `ViT-B-32`). Never triggers remote downloads.
- **`onnx_clip`**: Lightweight CPU backend requiring no PyTorch. Point `--vision-model` to a local directory containing `visual.onnx`, `label_embeddings.npz`, and optional `config.json`.
- **Priority default categories**: Guitar / instruments, playing actions, hand close-ups, stage, and empty stage / empty shots, automatically extended with your `--find`, `--exclude`, and `--vision-labels` terms.
- **Scores & boundaries**: Scores in `[0, 1]` are sigmoid-calibrated prompt-vs-neutral cosine similarity margins. They are **candidate cues only**, never confirmed character identity, plot, or emotion. Low scores and multi-frame conflicts go into `review_queue`. Human confirmations and vetoes (`--review review.csv`) always take priority and are preserved on reruns. Detecting an excluded concept on any sampled frame excludes the shot; non-detection on sampled frames does not prove absence on every unseen frame.

## 日本語

ローカル視覚分類は**初期設定でオフ**（`--vision-backend none`）です。機械学習パッケージを追加しなくても、カット検出、視覚特徴タグ、手動 CSV（`--labels`）、AND 検索（`--find`）、除外（`--exclude`）、未読区間指定（`--exclude-range`）、手動確認の引き継ぎ（`--review`）が完全オフラインで動作します。

ローカル視覚モデルを有効にする場合は、対象カテゴリ、許可区間、除外項目、および手元にあるローカルモデルのパスを事前に個別確認してください。**自動ダウンロード、クラウド推論、API キー要求、AI 画像生成は一切行いません。**

- **対応バックエンド**：`onnx_clip`（ONNX Runtime / MIT / Microsoft）、`transformers`（Hugging Face Transformers Apache-2.0 + PyTorch BSD-3-Clause）、`open_clip`（OpenCLIP / MIT / ML Foundations）。各導入コマンドは上表および `requirements-vision.txt` を参照してください。
- **オフライン原則**：依存パッケージまたはローカル重みが見つからない場合はダウンロードせず、状態を明示した上でオフラインの基本解析を継続します。
- **スコアと限界**：`semantic_candidates` のスコア（0〜1）は中性プロンプトとの相対類似度であり、人物・感情・ストーリーの確定ではありません。低スコアや長尺カットのフレーム間不一致は `review_queue` に分離されます。手動の確認・却下（`--review`）が常に優先され、再実行でも上書きされません。サンプルフレームで除外語が未検出でも、未抽出フレームに含まれない保証はありません。

## 中文

本地视觉分类**默认关闭**（`--vision-backend none`）。不安装任何深度学习依赖即可完全离线使用自动分镜、物理画面特征标签、人工 CSV（`--labels`）、组合检索（`--find` / `--exclude`）、跳过分析的区间（`--exclude-range`）与人工复核回读（`--review`）。

只有在分析前单独确认目标类别、授权区间、排除项和本地已有模型路径后，才启用本地视觉后端。**绝不静默下载模型、绝不联网推理、绝不索要云端密钥，AI 图片生成继续默认禁用。**

### 可选本地开源视觉后端（单独选装）

| 后端参数 | 第三方项目 | 作者 / 维护团队 | 许可证 | 项目来源 | 安装方式 |
|---|---|---|---|---|---|
| `onnx_clip` | ONNX Runtime | Microsoft / ONNX Runtime 贡献者 | MIT | https://github.com/microsoft/onnxruntime | `python -m pip install onnxruntime`（或 `pip install -r requirements-vision.txt`） |
| `transformers` | Hugging Face Transformers 与 PyTorch | Hugging Face Inc. 与 PyTorch 贡献者 | Apache-2.0 / BSD-3-Clause | https://github.com/huggingface/transformers | `python -m pip install transformers torch` |
| `open_clip` | OpenCLIP | ML Foundations / OpenCLIP 贡献者 | MIT | https://github.com/mlfoundations/open_clip | `python -m pip install open-clip-torch torch` |

- **运行示例（需先获单独确认并使用本地已有权重目录）**：
  ```sh
  python scripts/analyze.py shots movie.mkv --out ~/.mad-editor/private/shots-v12 --lang zh \
    --find 吉他 --find 手部特写 --exclude 太阳 --verify-frames 3 \
    --vision-backend transformers --vision-model ~/local-models/siglip-local \
    --approved shots --approved-vision --requirements "授权区间检索吉他手部特写，排除太阳，使用本地模型"
  ```
- **依赖或权重缺失时的降级**：若未安装可选依赖或 `--vision-model` 路径不存在，脚本绝不尝试联网下载，会在日志、`analysis.json` 与 `report.html` 中清楚提示状态，同时保留全部离线基础分镜与检索功能。
- **分数含义与边界**：`semantic_candidates` 中的分数（0 至 1）为目标提示词相对中性动漫提示词的 Sigmoid 校准余弦相似度边际值，**仅作候选线索**，不得当作已确认的人物身份、剧情或情绪；也不得从色温推断剧情。低分或长镜头多帧分数冲突自动进入 `review_queue`；人工确认或否决（通过报告导出 `review.csv` 并用 `--review` 重新导入）永远优先且重跑不覆盖。抽检帧中检出禁用画面时立即排除，未检出不保证整段未抽样帧中完全没有，长镜头取样偏少处会明确提示复看。

## Local model files · ローカルファイル · 本地模型文件

| Backend | English | 日本語 | 中文 |
|---|---|---|---|
| ONNX | A folder with `visual.onnx` and `label_embeddings.npz`. Use matching image and text encoders. | 画像モデルと同じ空間で作ったテキストベクトルが必要です。 | 文件夹需含左侧两个文件。标签向量必须与视觉模型配套。缺少某标签的向量时无法判定该项。 |
| Transformers | An existing local model and processor directory. | モデルとプロセッサを含むローカルフォルダ。 | 指定本机已有的完整模型及处理器目录。 |
| OpenCLIP | A local checkpoint file and a built-in architecture. | ローカルの重みと組み込みのアーキテクチャ名。 | 指定已有的权重文件和匹配的内置架构名。 |

ONNX expects float NCHW input and one feature vector per image. Each NPZ key names a concept and maps to a vector or a matrix of prompt vectors. `_neutral` is optional. Set `image_size`, RGB `mean`, `std` and `logit_scale` in `config.json` to match the encoder. Scores are similarity cues. If scoring stops, `vision_status.failed_at_shot` identifies the first affected shot. Check it and the remaining shots manually.

推論エラー時は最初の失敗カット以降を手動確認してください。色ブロックによるテストでは実写・アニメの認識精度はわかりません。

ONNX 输入为 NCHW 浮点图像，每张图输出一个向量。NPZ 的键为概念名，值为一个向量或多行提示向量。可附加 `_neutral` 中性向量。请在 `config.json` 填写与模型匹配的输入边长、RGB 均值、标准差和分数缩放系数。未提供中性向量时以零为基准。分数不代表识别正确率。推理中途失败时，`vision_status.failed_at_shot` 指出应从哪一镜起人工复核。只载入可信的本地文件。
