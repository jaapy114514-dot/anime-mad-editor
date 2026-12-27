# 手机复核与导演试剪

适用于已获准在本机试剪的项目窗口。先读导演工作流。每次启用均须核对完整阅读清单、实际鼓击、留白与锁定范围。本页的局部排版试验编号不代表五种剪法。默认不自动采用修改。不会改输入文件，输出目录须为新目录，位于 Skill 之外。所有示例脚本在 Skill 根目录下运行。

## 先准备素材

1. 已审核的编辑器时间线 JSON，使用单一视频和定长音乐。对白声桥、独立音轨与候选池按下文显式选择。当前试剪按 SDR 输出，CPU 合成。原素材 HDR 使用既有映射。直接输入带有 audio_events 的成片报告会被拒绝。请使用原剪辑单。
2. 原始歌词 JSON 数组或含 cues 数组的对象。每条含唯一 id、start、end 及 zh、ja、en 或 text。时间是歌曲绝对秒。不要把对齐报告反过来当原始歌词。没有字幕可省略 --lyrics。标记 locked、user_locked、artistic_expression_protected、intentional_negative_space 的句子保持不动。
3. 给定音频分析和明确的决策单。只在用户指定的范围内移动剪点。根据鼓点硬切时，先听辨鼓击并核对镜头，不能把所有人声起音自动当鼓击。
4. 选择小范围试剪窗口，建议先移位再验收。本命令完整渲染给定窗口并复用未改动的片段缓存。手机探针会增加耗时。GPU 正式输出仍需另行审片。

## 决策单示例

```json
{
  "segments": [
    {"first":0,"end":48,"mode":"drum_hard_cut","max_shift":6,
     "cuts":[{"from":27,"to":24,"tag":"kick"}]},
    {"first":48,"end":96,"mode":"negative_space"}
  ],
  "source_bounds":{"c1":[2,4]},
  "tracks":[{"kind":"eyes","keyframes":[
    {"t":0,"box_norm":[0.29,0.80,0.42,0.93]},
    {"t":1.92,"box_norm":[0.53,0.80,0.69,0.93]}
  ]}],
  "layout_choices":{},
  "codec_probes":true
}
```

- first 包含，end 不含。from 是原切口右镜头首帧，to 是目标帧。从本次输出窗口第 0 帧起算。要求相邻镜头都在可改区间内。按拍移动使用原边界同时求解，单段失败整段不提交。跨段、交叉、重复、过短、无额外可用帧、源区间复用、叠层和保护冲突要先复核。默认最多移动 6 帧，默认最短 2 帧，均可在段内指定。明确要求单帧切镜时指定 min_clip_frames 为 1。
- source_bounds 的键是 clip_id，值为已逐镜确认的可用源秒区间。缺省仅用现有区间，不能因文件够长而跨越真实分镜。变速保留模式与峰值，按新长度重算速度预算，实际帧序列见 rendered.json。
- 除 drum_hard_cut 外，action_sync、velocity_edit、emotional_montage、dreamlike_montage、kinetic_typography、match_cut、negative_space 用于保留原段落画面意图。只有另列 replace_shots 才会尝试选镜。negative_space 还禁止自动改字。
- tracks 支持 eyes、mouth、hands、key_object、original_subtitle 与 manual_avoid。框用左上、右下归一化坐标。关键帧 t、静态框 start/end 按歌曲绝对秒。可用一个 box_norm 配合 start、end、follow=true 做双向光流跟随。跟踪不能识别人脸。切镜、低纹理、遮挡等导致跟踪失败时自动阻止采用，先人工补框再跑。
- layout_choices 用字符串字幕 ID 指定 A、B、C 的候选偏好。A 保留。B 换位。C 保留位置，修改描边和字重。实际字重受字体轴支持限制。没有标注不自动假定画面空闲。指定的候选变差时保留 A。导出的 instructions.json 含时间线和歌词摘要，重用时会拒绝过期决策。

## 执行与撤销

```sh
python scripts/director_craft.py rehearse --timeline timeline.json --video footage.mp4 --audio score.wav --music-analysis music.json --lyrics lyrics.json --decisions instructions.json --width 1280 --height 720 --out take-01
python scripts/director_craft.py restore --record take-01/decision.json --out restored-01
```

只有获得自主返修授权才添加 `--authority autonomous_authorized`。默认仅生成建议和试听，根目录 timeline.json 与 lyrics.json 保留原决定。加授权后也只写新副本。检查 decision.json 的 blocked_by、selected_preview 和 proposed_preview。出现冲突时退出码 1，已写出的候选可以看，但保留原决定。restore 校验原快照摘要，不覆盖原文件。

打开 index.html 按帧比较，编辑决策后另存 JSON 再跑。浏览器定位只用于观看，精确帧数以渲染报告为准。每个版本有独立视频、输入、实际时间线、哈希和质检。source 只在移动或改变切口时生成。合并不同句的选项后再渲一次。缺测、碰撞增加、弱笔画增多、裁切或音轨变化均会限制自动应用。短时阅读和审美检查仍需人看听。

## 手机证据

- local_contrast_review.json 在最终编码前逐帧检查。对平坦底、原生通过、无遮挡且非淡入淡出的小笔画，重新检查局部笔画中心。保留 raw_mobile_contrast 和原始原因。没有降低 4.5 的强对比条件。弱小孤立样本仍需人工复核。
- phone.json 在每句中点取一帧，模拟 320、360、390、414、540 像素宽，四种滤波及四种水平与垂直半像素相位。可选 codec_probes 会在 360 像素 Bicubic 零偏移上额外做 H.264 和 HEVC 单帧编解码。缺少编码器即记录 unknown。模拟不能替代手机屏幕或平台转码盲读。
- stroke_retention 为按字芯覆盖加权的局部亮度对比 ≥2 的采样比例，strong_ink_fraction 使用 4.5。outline_continuity 记录边界字芯像素中四邻域有可见描边的比例。三项为试验性代理量，不能证明具体汉字可辨。检查移动对象时用每帧实际字芯和标注框相交，不逐帧移动排版。

## RC1 试剪扩展

保留原命令。额外设置只在请求相关试剪时使用，实际执行后核对 decision.json 和各版 rendered.json。下列字段可以与原有 segments 并列。

```json
{
  "phone_fit": true,
  "shot_pool": [
    {"shot": 31, "start": 41.0, "end": 44.0, "approved": true,
     "tags": ["雨","近景"], "motion": 0.32, "contact_s": 42.25}
  ],
  "replace_shots": [
    {"clip_id":"c0", "require":["近景"], "prefer":["雨"],
     "avoid":["剧透"], "motion":0.25, "contact_frame":12}
  ],
  "mix_events":[
    {"first":18, "end":43, "source_s":0, "role":"dialogue","stem":"line","gain_db":-10,"duck":true},
    {"first":24, "end":27, "source_s":0, "role":"fx","stem":"hit","gain_db":-5}
  ]
}
```

- 选镜使用经核准的同片源镜头池。shot 唯一，start、end、contact_s 为片源秒。目标镜头必须完整落在可编辑分段内。硬过滤标签、锁定、已用片源和长度后，优先偏好标签，再按运动差距和编号稳定排序。contact_frame 以窗口第 0 帧为基准，要求原速，按时间定位仍需看接触帧。无可用镜头不擅自扩大范围。用户指定硬切会保护右镜头，不能同轮再替换它。
- phone_fit 开启 D 版，保留 C 版加重与描边，将主字缩放设为至少 125%。原词条也可写 font_scale_pct 整数 100 至 135。锁定词句不参加竞争。放大可能挤压版心，只有无新增碰撞且至少一项改善时才考虑。手机压力探针同时检查交叠小区块的局部吞字，不能用于自动判定真人可读。
- 示例需为命令另加 --stem line=line.wav --stem hit=hit.wav。只打开命令指定的本地文件。音轨 ID 必须与清单逐一对应，支持 dialogue、fx、ambience。窗口帧区间左闭右开，最高 32 条，建议使用等采样率无损源。源起点以秒计，增益范围为负 96 到 0 dB。先入后出可跨剪点。只有 duck 为 true 才压低音乐。对照各版都使用同一组外部音轨，仅供试听，不自动采用。删除 mix_events 及 --stem 后另跑可听干声。audio-preview.json 留存文件摘要。试听的 audition.otio 和 audition.xml 含音轨定位。音量、淡化和闪避不能保证在 NLE 原样重现。
- 有原片 J/L 标记时另选 --source-audio mix 或 center，默认 off。声道不足时不可强选 center。画面改变导致声桥变化时会触发 audio_changed，必须人工复核。
- --bounded-memory 让预览复用分块渲染。多人声、长歌词和外部音轨都需要独立听审。不要把音轨测试音用在成片。
