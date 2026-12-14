# 编写本 Skill 的参考资料

以下是编写本版时实际查阅的材料，访问日期为 2026 年 12 月 13 日。前三项来自同一网站。它们不自动算作新项目的浏览记录。

- [AMV JAPAN｜Pluvia 访谈](https://amv-japan.org/column/interview-pluvia)。“MAD 作成”部分谈到先从喜欢或已有想法的场景填时间轴。本稿将它用于先选关键镜头、再补中间衔接。
- [AMV JAPAN｜津名访谈](https://amv-japan.org/column/post-37274)。津名谈到长镜头的停留感和 HIROKI 作品中音画同步带来的情绪。用这一差别设计叙事与动作两种试剪方向。
- [AMV JAPAN｜mizugorou_753《歌詞シンクロ論 Vol.１》](https://amv-japan.org/column/sinkurovol1)。借鉴一句歌词只挑关键处与画面同步的思路，把最有信息量的镜头留给重点词。
- [森泽 Morisawa｜动效设计师 UDON 访谈](https://note.morisawa.co.jp/n/nbfcb2c54ec9e)。参考其根据角色、歌声和曲调选择字体，以及使字形呼应词义的做法。
- [Adobe Help Center｜Premiere 音乐自动避让说明](https://helpx.adobe.com/premiere/desktop/add-audio-effects/adjust-volume-and-levels/automatically-duck-audio.html)。用于区分避让对象、压低幅度和渐变时间。[混音指南](editing.md)中的试听数值是本项目建议。

先交付三案文字稿、默认禁用 AI 生图、逐步过目、三个大方案、每案 15 秒试片、音乐随剧情轻调及对白后平滑恢复，来自本项目的客户要求。公开分享 Skill 时，将通用说明与项目素材分开。示例使用自有或获准再分发的文件，避免包含私人路径、歌词全文和未经许可的电影、音乐或字体。

## 致谢与使用范围

- 感谢 CXP-2024（B 站 UP 主 [hihihihi202](https://space.bilibili.com/3546568969947566)）开源 [gpt-anime-denoise](https://github.com/CXP-2024/gpt-anime-denoise)。按原项目说明列明作者与作品链接。此项用于可选的 GPT 动漫静图去噪。参见[使用条件及手动、AI 安装](quality.md)。
- 感谢 OpenAI 的 [skill-creator](https://github.com/openai/skills/tree/main/skills/.system/skill-creator) 和 [skill-installer](https://github.com/openai/skills/tree/main/skills/.system/skill-installer) 开发者。本项目在打包阶段用前者检查格式，用后者验证安装路径。两者都不参与画面渲染。
- 感谢 [Remotion Skills](https://github.com/remotion-dev/skills) · [Anthropic Skills](https://github.com/anthropics/skills) · [Superpowers](https://github.com/obra/superpowers) 的维护者。借鉴范围是 GitHub 文档的组织和示例呈现。三者均非运行依赖。
- 感谢 [FFmpeg](https://ffmpeg.org/)、[NumPy](https://numpy.org/) 与 [Pillow](https://python-pillow.org/) 的开发者。这些是基础本地媒体处理与分析工具库。
- **仅供选装的本地视觉分类依赖**（默认不安装、不启用，仅在客户另行确认启用本地视觉后端时按需安装，详见[本地视觉分类说明](vision.md)）：
  - [ONNX Runtime](https://github.com/microsoft/onnxruntime)（Microsoft / ONNX Runtime 贡献者，MIT 许可）
  - [Hugging Face Transformers](https://github.com/huggingface/transformers)（Hugging Face Inc.，Apache-2.0 许可）与 [PyTorch](https://github.com/pytorch/pytorch)（PyTorch 贡献者，BSD-3-Clause 许可）
  - [OpenCLIP](https://github.com/mlfoundations/open_clip)（ML Foundations / OpenCLIP 贡献者，MIT 许可）
- 若新项目实际采用第三方 Skill 或可选模型，交付说明应同时写明工具名称、原作者、原项目链接、许可证和使用范围，按作者的署名说明致谢。实际用过、仅供选装和只读参考分开列出。
