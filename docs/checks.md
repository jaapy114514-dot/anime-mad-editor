# Checks · 検証 · 自检

Run from the repository root with the local media dependencies installed. Use a local environment that permits HTTP requests to the loopback address.

```sh
python -B -m unittest discover -s tests -v
python -B checks/check_timing.py --repo . --check-v11
python -B checks/check_shots.py --repo . --check-v12
python -B skills/anime-mad-editor/scripts/editor.py check-gpu
python -B skills/anime-mad-editor/scripts/lyrics_cli.py check-fonts
```

The legacy checks use synthetic signals and supplied labels. The optional ONNX tests depend on the runtimes installed on the test host. Device detection, shader execution, decoding, encoding and NLE imports are separate checks. Record skips and failures along with platform details. In a render, compare requested and written frames, black-frame events, audio peaks, CPU retries, actual source events and manual cue checks.

合成テストで楽曲全体や実写素材の精度は判断できません。请分别保留真实歌曲与影片的样本范围、人工复核、设备和耗时。检查不同语言的文件名、代理复用、只改局部后的缓存、媒体回链及撤回光效和片源声音后的实际输出。
