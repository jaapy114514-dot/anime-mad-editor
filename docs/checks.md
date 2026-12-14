# Checks · 検証 · 自检 · v1.2.1

## English

Windows verification covered 38 automated tests. The included 15-second example produced 65 onset candidates, an estimate of 145 BPM and 19 shots. No pretrained vision model was evaluated. Run the commands below from the source root. Test media are temporary and synthetic. Node.js is needed for report tests. A skipped test does not count as a pass. The optional vision execution test uses a synthetic ONNX graph. It does not measure recognition accuracy.

## 日本語

Windows で自動テスト 38 件を実行しました。同梱の 15 秒作例は起音候補 65 件、推定 145 BPM、19 カットです。学習済みモデルの認識精度は未検証です。 ソースのルートで下記のコマンドを実行します。レポート試験には Node.js が必要です。スキップされたテストは合格に含めません。

## 中文

Windows 实测 38 项自动测试。随附的 15 秒样片检出 65 个起音候选、约 145 BPM、19 个镜头。结果仅代表该样片，未验证预训练视觉模型的识别准确率。 在源码根目录执行下列命令。自动测试使用临时合成素材，样片单独复核。报告交互测试需要 Node.js。FFmpeg 放入 PATH，或将 FFMPEG_BINARY 指向本机可执行文件。缺少可选依赖时请核对跳过项。

~~~sh
python -m pip install -r skills/anime-mad-editor/requirements.txt
# Optional ONNX test only / ONNX 試験のみ / 仅 ONNX 接口测试需要
python -m pip install -r skills/anime-mad-editor/requirements-vision.txt
python -B -m unittest discover -s tests -v
python -B checks/check_timing.py --repo . --check-v11
python -B checks/check_shots.py --repo . --check-v12
~~~

- Windows · Python 3.12.14 · NumPy 2.3.5 · Pillow 13.0.0 · FFmpeg 9.0.2 · Node.js 24.22.3
- 90 → 120 BPM with a pause · 途中に休止あり · 中间停顿不补拍，42 个起音。
- 15 s · 24 fps · `--sample-fps 24 --min-shot 0.15` · 19 shots · 18 cuts · 65 onset candidates · 145 BPM.
- ONNX Runtime 1.32.0 · CPU · dynamic and fixed batch · 合成色块和最小计算图。组合筛选、人工否决、推理失败、复核队列和 CSV 导出各自独立检验。

## Manual smoke check · 手動確認 · 手动试用

1. Ask for text concepts only. 文章のみを依頼します。只要求文字时，核对没有分析媒体或自动生图。
2. Open a local report and switch between all three languages. 表示言語を切り替えます。切换语言和标签页，选择同一份本地样片，检查时间码和第二个事件的跳转。
3. Compare the source and installed `SKILL.md` and associated files. 単体 ZIP とソースを照合します。独立包不得夹带用户媒体、模型、缓存或测试材料。

## 项目说明参考

- [Remotion Skills](https://github.com/remotion-dev/skills) 将任务和可复制的提示放在一起。本项目也提供从安装检查到局部返修的完整输入。
- [Anthropic Skills](https://github.com/anthropics/skills) 说明示例范围、环境差异和各自的许可。本项目分开写明文字、媒体和渲染能力。
- [Superpowers](https://github.com/obra/superpowers) 先解释流程，再按使用环境组织上手路径。本项目把手动和 AI 安装分开写。
- 安装位置与使用说明参照 [OpenAI 官方文档](https://learn.chatgpt.com/docs/build-skills)。创作方法的来源另见[剪辑参考](../skills/anime-mad-editor/references/sources.md)。
