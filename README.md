# ClipVert · 竖剪

![ClipVert demo: one command in, three vertical clips out](assets/demo.gif)

**No API key. No LLM. 823 lines of Python. One command turns a long video into vertical clips with word-by-word highlighted captions — all on your own machine.**

```bash
git clone https://github.com/kx6915/clipvert.git
cd clipvert
pip install -r requirements.txt
python -m clipvert podcast.mp4 --clips 3
# → clips/clip_01_*.mp4 + .srt + clips.json
```

Needs Python 3.10+ and FFmpeg on your PATH. No account, no subscription, nothing uploaded.

## How it differs from AutoClip

[AutoClip](https://github.com/zhouxiaoka/autoclip) is the full-featured choice: an LLM picks the moments, tracks the speaker, writes covers, titles and hashtags, and ships a desktop app. ClipVert is the minimalist one: no account, no key, no cloud. It scores moments from the audio signal alone (speech density + loudness jumps + hook words), transcribes locally with Whisper, and the whole thing is 823 lines you can read in one sitting. Pick AutoClip for the full studio; pick ClipVert when you want the smallest tool that does the job.

## 中文

**不用 Key，不用大模型，823 行代码，一条命令把中文长视频切成带逐词字幕的竖屏片。全程本地。**

ClipVert 把长视频（YouTube / Twitch / Kick 链接，或你自己的 MP4）切成带字幕的 9:16 竖屏片段。全部在你自己的机器上跑：不用注册、不用订阅、不上传。

```bash
git clone https://github.com/kx6915/clipvert.git
cd clipvert
pip install -r requirements.txt
python -m clipvert podcast.mp4 --clips 3
# → clips/clip_01_*.mp4 + .srt + clips.json
```

需要 Python 3.10+，FFmpeg 在 PATH 里。

## 跟 AutoClip 的区别

[AutoClip](https://github.com/zhouxiaoka/autoclip) 是功能最全的选择：大模型选段、追踪说话人、写封面标题话题标签，还有桌面端。ClipVert 是极简选择：不用账号、不用 Key、不用云端，纯信号打分选段、本地 Whisper 转录，823 行代码一眼能看完。要全套工作室选 AutoClip；只要一个最小够用的工具，选 ClipVert。

## 演示

**上线演示（网页版实拍，24.5 秒）**：上传一个视频 → 进度条跑完 → 3 条带字幕的竖屏片直接出。YouTube：https://youtube.com/shorts/Eeg_MX5tUok

<video src="https://github.com/kx6915/clipvert/raw/main/demo/launch_short.mp4" controls width="360"></video>

一段 95 秒的中文演讲，一条命令出 3 条竖屏片（whisper `base`，CPU 上约 65 秒）：

![demo clip](demo/poster.png)

| 片 | 标题 | 时间 | 长度 |
|---|---|---|---|
| [clip_01](demo/clip_01_0s.mp4) | 大家好欢迎来到今天的分享先问大家一个问题 | 0.0s–26.7s | 26.7s |
| clip_02 | 头直接讲结果不要浮电观众没有耐心听你讲钱 | 36.8s–60.5s | 23.7s |
| clip_03 | 3秒决定生死甚至一下子就把你抓住了这就是 | 60.6s–91.7s | 31.1s |

演示说明：原片是 AI 语音生成的中文演讲（非真人实拍），仅用于展示流水线；字幕已自动转简体。`base` 模型偶有听错（如“铺垫”听成“浮电”），想要更准可用 `--model small`。完整清单见 [demo/clips.json](demo/clips.json)。

## 它怎么找好片段

没有云端大模型，也不用把整段视频都下载下来：

1. **只下音频先行**（或直接用本地文件），本地 Whisper 转录，带逐词时间戳；
2. 给整条音轨打分：**说话密度**（每秒说了多少）、**音量突变**（相对前两分钟基线突然变响——惊呼、笑声、高潮）、**钩子词**（为什么、其实、关键、注意、揭秘……）；
3. 取分最高的片段，起止对齐到句子边界，互相不重叠；
4. 只截取选中的那几段，裁成 1080x1920，**逐词高亮字幕**直接烧进画面（当前说的词变黄），同时导出 SRT 和 `clips.json`（标题、起止、文案）。

## 网页版

```bash
python -m clipvert.web --port 8000
# 打开 http://127.0.0.1:8000
```

粘贴链接或上传文件，选好条数和模型，点“开始出片”，进度条走完就能逐条预览、下载 MP4 和 SRT。一次只跑一个任务，其余排队。默认只监听本机；要对外提供请自行加鉴权再暴露端口。

## 命令行

```bash
python -m clipvert <链接或本地文件> [选项]

  --clips N       出几条片（默认 3）
  --min-len 30    最短片长秒数（默认 30）
  --max-len 60    最长片长秒数（默认 60）
  --lang zh       转录语言，如 zh（默认自动识别）
  --script hans   中文字形：hans（简体，默认，自动转换）或 hant（保留繁体）
  --model base    whisper 模型：tiny/base/small/medium/large-v3（默认 base）
  --out clips     输出目录（默认 ./clips）
  --keep-work     保留中间文件（音频、ASS 字幕）
```

依赖：Python 3.10+、FFmpeg（PATH 里要有）。转录默认用 `base` 模型，CPU 就能跑；想要更准的中文字幕可以 `--model small`。

## 输出

每条片三个文件：

- `clip_01_42s.mp4` —— 1080x1920 竖屏成片，字幕已烧入
- `clip_01_42s.srt` —— 同款字幕，可导入剪映 / CapCut 再改
- `clips.json` —— 全部片段的标题、起止时间、得分和文案

## 路线图

- [x] 网页界面：一键出片、在线预览、逐词改字幕（预览已上线，逐词改字幕待做）
- [ ] 抖音 / 视频号 / 小红书一键尺寸与封面
- [ ] 本地小模型打分写标题和钩子（Ollama 可选）
- [ ] 人脸居中裁剪（说话人始终在画面中间）
- [ ] 观众反馈学习：你打星的片段越多，选段越准

## 诚实说明

- 选段是信号打分，不是读心术：安静的深度访谈、纯音乐、没有对白的视频，出片效果会打折。
- Whisper 常把中文普通话听成繁体字：默认已自动转简体（`--script hant` 可保留繁体）。`tiny` 模型中文质量一般，`base` 起步；长视频（1 小时以上）转录在 CPU 上需要几分钟。
- YouTube 链接在服务器 / 机房 IP 上可能触发机器人验证（`Sign in to confirm you're not a bot`）：本机使用没问题；在服务器上跑请用 `--cookies-from-browser` 传入你浏览器里 YouTube 的 cookies，或先用本地文件。
- 请只处理你有权使用的视频，遵守平台的服务条款。

## 致谢与来源

思路上受到 [NeonClipping](https://github.com/iamajmeena/neonclipping) 的启发（音频优先找高光、本地 Whisper、竖屏烧字幕这条路线是它先跑通的）。本仓库代码全部原创重写，没有复制上游代码；如需对照，可去读它的实现。

## 许可证

MIT。欢迎 star、提 issue、发 PR。
