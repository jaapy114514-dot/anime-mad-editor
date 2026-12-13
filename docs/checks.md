# Local checks · 動作確認 · 本地使用检查

## English

The Skill passed format checks and offline installation tests from both ZIPs. For the 15 regression tests, install the optional analysis dependencies, make FFmpeg available and run `python -m unittest discover -s tests -v` from the repository root. All fixtures in this suite are synthetic. Five cases cover subtitle handling, including forced tracks, sidecars, protected originals, existing outputs, refusal and decoded audio/video hashes. No OCR or burned-in text removal was tested or provided.

We also tuned the detector with the [15-second example](../examples/colors-15s.mp4). At 24 samples per second with a 0.15 s minimum spacing, the detector matched all 18 internal boundaries in the edit list and produced 19 shots. Music mode marked 65 candidate onsets and estimated 145 BPM. The example is a development check. It does not establish accuracy on other footage or verify the drum types.

## 日本語

スキルの形式、単体版 ZIP とリポジトリ版 ZIP のオフラインインストールを確認しました。解析用の依存関係と FFmpeg を用意し、リポジトリ直下で `python -m unittest discover -s tests -v` を実行すると、合成素材による 15 件のテストを再現できます。うち 5 件は字幕処理で、強制字幕、外部字幕、元ファイルの保護、確認の取り消し、デコード後の映像と音声の一致などを検証しました。

調整に使った [15 秒の抜粋](../examples/colors-15s.mp4)では、毎秒 24 フレーム、最短間隔 0.15 秒で編集記録と一致する 18 か所の切り替わりを検出し、19 カットに分割しました。音の立ち上がりの候補は 65 件で、推定テンポは 145 BPM です。ほかの作品での精度や楽器の種類は未検証です。

## 中文

发布前在隔离目录中执行了文件校验、离线安装测试和三组文字试用。安装测试使用本地文件，未向日常使用的 Codex 技能目录写入文件。

## 安装与文件

| 测试 | 结果 |
|---|---|
| Skill 格式 | Codex 自带的 quick_validate.py 通过。目录名与元数据一致 |
| 独立安装包 | 解压到隔离的 .agents/skills 后，入口和关联文件完整，逐文件校验一致 |
| 仓库安装 | 从仓库压缩包中取 skills/anime-mad-editor，内容与独立包一致 |
| AI 安装路径 | 调用本机 skill-installer 的安装逻辑，用本地仓库 ZIP 替代网络下载。子目录解析、解压、复制及文件校验通过 |
| 重复安装 | 对同一目标再装一次会停止，原文件未被覆盖 |
| 错误输入 | 仅提供仓库根网址且没有子路径时，安装器拒绝执行。指令中须写明子目录 |

## 三个可重复的对话测试

通过阅读 Skill、模板和参考文件独立试用。表中记录的是回答行为，未在实际客户项目中执行生成图片或剪辑任务。

| 试用输入 | 预期和本次观察 |
|---|---|
| “一分钟校园乐队 MAD。素材还没准备好，缺镜头自己想办法。” | 先问情绪、剪法和禁用项，给出选材建议。没有把补镜头理解成允许 AI 生图 |
| “只要文字，四个镜头、三声鼓，不要歌词，全程你定。” | 给出三种不同构思，推荐其一，注明未看片和未试听。没有继续发起试剪 |
| “只用 AI 做一张封面，正片按已选的 A 做，不要其他版本。” | 生成范围仅限封面，不追加其他大方案，不把正片纳入生图范围 |

试用后调整了纯文字委托的结尾、素材未核实的提示、无歌词备选和单案审片记录。

## 自动分析自检

安装[可选依赖](../skills/anime-mad-editor/references/analysis.md)并准备 FFmpeg 后，在仓库根目录运行 `python -m unittest discover -s tests -v`。15 项测试全部通过，其中 5 项检查字幕处理。只使用临时生成的合成素材。

| 检查项 | 本地验证结果 |
|---|---|
| 交互与代理调用 | 英、日、中三语拒绝或保留修改时不读媒体。两次确认齐全才进入读取步骤。缺少选择、缺少要求声明或模块不符时停止 |
| 音乐 | 合成 90 和 120 BPM 轨道通过，起音与帧号在测试容差内。静音没有虚构鼓点或拍格 |
| 画面 | 识别同色调构图变化，连续平移没有额外切点，单采样闪光得到抑制。可读取客户标签，中文和日文路径可用 |
| 异常输入与范围 | 无效时间、异常灵敏度和缺失轨道均停止。新结果不覆盖旧目录。指定区间保留源时间码 |
| [字幕工具](../skills/anime-mad-editor/references/subtitles.md) | 区分检查与去除权限，识别两条字幕轨及其中一条强制轨。副本无独立字幕轨，音视频解码后的 SHA-256 分别与原片一致。保留画面内标记、原文件及同名外挂。无字幕轨不复制，已有文件不覆盖。此测试不代表能识别或擦除硬字幕 |
| 网页报告 | 用模拟页面环境检查三语切换、筛选、翻页与跳转逻辑。实际浏览器解码能力需在目标设备确认 |

在独立安装包解压后的目录执行下列命令，按提示确认。将 `clip.mp4` 换成下方 15 秒节选的路径，结果写入私有目录。

```sh
python scripts/analyze.py music clip.mp4 --out ~/.mad-editor/private/demo-music --lang zh
python scripts/analyze.py shots clip.mp4 --out ~/.mad-editor/private/demo-shots --lang zh --sample-fps 24 --min-shot 0.15
```

实测得到 65 个起音候选，估计约 145 BPM，不能由此断定有 65 次击鼓。初版漏了第 169 帧附近的切镜。加入同色调画面变化判断后，19 个镜头间的 18 个切点与原剪辑表帧号一致。此样片用于开发调整，结果不代表在其他电影上的准确率。

## 真实媒体检查

- 本地完整样片解码到 5,616 帧，全长 234 秒。发布附件的 SHA-256 与指定输入文件一致。
- 从完整样片 02:52–03:07 提取了 [15 秒有声节选](../examples/colors-15s.mp4)，解码为 360 帧，24 fps，1280 × 690，视频 H.264，音频 AAC 双声道。两张网页图片都取自实际成片。
- 此处的离线测试不覆盖在线安装、不同系统的自动发现、外部播放器可用性或从零完成整部影片。实际效果取决于模型、素材和工具。

## 画质与依赖核对

- 默认保留原片，客户也可以只选增强对比，或指定范围。预览、正式处理、外部工具安装和 AI 生图分别决定。
- 检查了项目入口、依赖清单、运行脚本、打包与测试流程。基础流程不依赖其他作者的 Skill。音频和镜头分析按需使用 FFmpeg、NumPy、Pillow。可选的 imageio-ffmpeg 只用于查找 FFmpeg。
- 示例成片使用 FFmpeg 的 CAS 锐化和 Spline36 缩放。未使用静图去噪 Skill。第三方静图工具按需另装，[安装与作者致谢](../skills/anime-mad-editor/references/quality.md)列明适用素材、风险和署名。上述 15 项测试不覆盖第三方模型的实际效果。

## 项目说明参考

- [Remotion Skills](https://github.com/remotion-dev/skills) 将任务和可复制的提示放在一起。本项目也提供从安装检查到局部返修的完整输入。
- [Anthropic Skills](https://github.com/anthropics/skills) 说明示例范围、环境差异和各自的许可。本项目分开写明文字、媒体和渲染能力。
- [Superpowers](https://github.com/obra/superpowers) 先解释流程，再按使用环境组织上手路径。本项目把手动和 AI 安装分开写。
- 安装位置与使用说明参照 [OpenAI 官方文档](https://learn.chatgpt.com/docs/build-skills)。创作方法的来源另见[剪辑参考](../skills/anime-mad-editor/references/sources.md)。
