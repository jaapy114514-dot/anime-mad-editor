# Checks · 検証 · 自检

Run these commands in a **source checkout** with the local dependencies installed. The standalone Skill archive omits the repository test suite. Two preview tests require access to the local loopback interface.

```sh
python -B -m unittest discover -s tests -v
python -B checks/check_timing.py --repo . --check-v11
python -B checks/check_shots.py --repo . --check-v12
python -B skills/anime-mad-editor/scripts/editor.py check-gpu
python -B skills/anime-mad-editor/scripts/lyrics_cli.py check-fonts
python -B skills/anime-mad-editor/scripts/director_craft.py read-craft
```

### RC1 observations · 実測範囲 · 历史验收记录

| 检查 | 本机观察 | 不能据此推断 |
|---|---|---|
| 单元测试 | 结构整理前首轮 261/263，两项审片台回环访问在允许本机连接后重跑通过 | 整理文档后重跑了全部 263 项 |
| 精简入口 | 独立包 56 个文件、75 处本地链接，23 条手法、45 条来源关联 | 45 部独立影片或实际剪辑成功率 |
| 节拍及分镜 | 合成信号与给定标签的兼容检查通过 | 自动理解任何歌曲或人物语义 |
| GPU | 一台 Windows 主机测得 GTX 1050 Ti、OpenGL 4.6、CUDA 解码、Intel QSV H.264 编码 | 其他系统或显卡同样可用 |
| 4K 技术片 | HDR 输入映射为 SDR，3840×2160，24 fps，60 秒，1,440 帧。8 个主镜头，7 次长转场，30 句测试字幕 | 整部长片、原生 HDR 母版、平台二压或全部字幕已通过人工检查 |
| 4K 资源记录 | 含备料、渲染和质检约 22 分 11 秒。Python 峰值 1,396 MiB，最高单个 FFmpeg 子进程 1,207 MiB，整卡采样峰值 2,501 MiB | 进程独占显存或相较旧版的加速倍数 |
| 字幕 | 压测中 30 句里有 22 句提示复核。检查原图和约 360 像素宽画面 | 提示数等于错字数或真人盲读结果 |
| 工程交换 | Blender 4.5.17 通过适配脚本回读 24 和 24000/1001 fps 的单视频轨硬切样例 | 复杂时间线、Premiere、Resolve 或 Final Cut 的原生等价 |

### Reproduce and report · 再現と報告 · 反馈

For an optional device comparison, choose two new output files. Save the results outside the repository.

```sh
python -B checks/check_portable.py --out ../mad-auto.json
python -B checks/check_portable.py --cpu --out ../mad-cpu.json
```

Record the revision, OS, Python and FFmpeg versions, GPU and driver, command, frame rate, affected interval, expected result and actual result. Report failures, skips and fallback separately. Remove identifiable paths, keys and private media before sharing logs.

実機で映像、字幕、音声の同期を確認してください。問題があればタイムコードと再現手順を添え、個人情報を除いたログを共有してください。

[安装与回退](../RELEASE.md) · [具体变化](whats-new-1.7.md) · [试剪与返修](../skills/anime-mad-editor/references/rehearsal.md)
