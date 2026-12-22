# Video Study · YouTube 音频提取与本地转写

给一个 YouTube 视频或频道链接，Video Study 默认**只下载音轨**，在本机用 Whisper 将语音转成带时间戳的文字。即使视频没有字幕，也能生成字幕文件和可检索的数据集。

如果你想在几十期访谈里找到某句话，可以搜索转写文本，点击同一条记录里的链接，直接回到原视频对应的秒数。

| 你想做什么 | 打开哪个文件 |
| --- | --- |
| 听原声，离线核对一句话 | `01 原始媒体/音频/` 下的音频文件 |
| 在播放器里加载字幕 | `.videostudy/transcripts/` 下的 SRT 字幕文件 |
| 跨视频搜索，或交给脚本和 AI 分析 | `02 文本成果/数据集/校订语音.jsonl` |
| 查看频道里哪些视频已经转写 | `02 文本成果/目录.md` |

> 在 macOS 上添加 `--ocr` 可以同时识别画面文字。适合提取幻灯片、聊天截图或只在屏幕上出现的提示。工具不解释人物动作、默认不区分说话人，也不自动推断内容含义。

## 快速开始

以下以装有 [Homebrew](https://brew.sh/) 的 macOS 为例。需要 Python 3.10 或更高版本。下载音轨和模型需要联网，语音识别在本地运行，无需 API Key。

### 1. 安装工具

```bash
git clone https://github.com/thinkingIsMagic/youtube_export_content.git
cd youtube_export_content
brew install python yt-dlp deno ffmpeg whisper.cpp
```

### 2. 下载一次语音模型

下面使用 [Whisper large-v3-turbo 多语言量化模型](https://huggingface.co/ggerganov/whisper.cpp/blob/main/ggml-large-v3-turbo-q5_0.bin)，约 547 MiB。多个频道可以共用。

```bash
runtime="$HOME/Library/Application Support/VideoStudy/runtime"
mkdir -p "$runtime"
curl -fL --retry 3 \
  https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo-q5_0.bin \
  -o "$runtime/turbo.bin"
```

已有兼容 [whisper.cpp](https://formulae.brew.sh/formula/whisper.cpp) 的模型时，可以跳过下载，用环境变量 `VIDEOSTUDY_MODEL` 指定模型文件的绝对路径。

### 3. 转写第一条视频

在仓库根目录运行下面的命令，试试 19 秒的 [Me at the zoo](https://www.youtube.com/watch?v=jNQXAC9IVRw)。换成其他视频时，保留网址两侧的引号。

```bash
python3 -m videostudy run 'https://www.youtube.com/watch?v=jNQXAC9IVRw' --bundle
```

首次在空目录里运行，终端会打印输出路径和转写进度。例如 `1/1 transcribed, 4 cues` 表示目录里有 1 条视频，已生成转写稿，共 4 条字幕。分段数量会随模型和音频变化。

也可以在 Finder 中双击 `run.command`，按提示输入链接、频道名和视频 ID。只想处理一条视频时，直接运行上面的命令最方便。

## 输出在哪里

默认按频道名保存在**仓库旁边的 `outputs/`**。上面的示例会生成如下文件，已省略日志和部分元数据。

```text
工作目录/
├── youtube_export_content/          # 源码
└── outputs/
    └── jawed/                      # 频道名
        ├── 01 原始媒体/
        │   ├── 音频/               # 原始音轨
        │   └── 视频/               # 启用 OCR 时保留画面流
        └── 02 文本成果/
            ├── 目录.md
            ├── 口述全文.md         # 只读校订语音
            ├── 逐条稿/             # 带时间的口述和画面文字
            └── 数据集/             # 首轮、复识、校订记录与来源
```

隐藏目录 `.videostudy/` 保存续跑状态、日志、字幕与索引。工具首次处理旧版频道时会移动已知工作文件，遇到同名冲突会停止。个人笔记请另存，重建时会更新生成的稿件。若要迁移至另一台机器，请复制包含隐藏目录的整个频道。

**先看一条数据。** JSONL 是每行一个 JSON 对象的文本格式。下面是示例视频中的一条实际记录，为方便阅读展开显示。

```json
{
  "video_id": "jNQXAC9IVRw",
  "start_s": 12.0,
  "end_s": 15.0,
  "text": "And that's cool.",
  "flag": false,
  "url": "https://www.youtube.com/watch?v=jNQXAC9IVRw&t=12s"
}
```

这一句位于第 12 到 15 秒。点击[从第 12 秒回放](https://www.youtube.com/watch?v=jNQXAC9IVRw&t=12s)即可核对。搜索时用 `text` 找内容，用 `video_id` 和起止秒数找上下文。`flag: false` 只表示规则没有发现异常，仍可能有听错的词。

`.videostudy/index/dataset.zip` 包含频道信息、视频目录和索引，**不包含音频或 SRT 文件**。压缩包里有转写全文，分享前请确认内容使用权限和隐私。

## 它是怎么工作的

1. **获取音轨**。yt-dlp 读取频道目录，按视频 ID 下载可用的独立音轨。扩展名取决于来源，示例中的 WebM 文件只有音频。
2. **本地转写**。FFmpeg 把音轨临时转成 16 kHz 单声道 WAV。[whisper.cpp](https://github.com/ggml-org/whisper.cpp) 识别语音、切分句段并写入 SRT。处理结束后清理临时 WAV，保留原始音轨。
3. **建立索引**。程序把每条字幕的开始时间转换成 YouTube 回放链接，再合并同一频道的记录。超过 8 秒的空白、异常重复和时间码问题会进入复查清单。空白也可能只是音乐或停顿。

## 同时提取画面文字（macOS）

需要 Apple 的 Vision 框架和 Swift 编译器。首次使用可运行 `xcode-select --install` 安装命令行工具。以下命令保留音频转写，并另取视频流进行光学字符识别（OCR）。

```bash
python3 -m videostudy run 'https://www.youtube.com/watch?v=jNQXAC9IVRw' --ocr --fps 1 --bundle
```

打开频道下的 **`.videostudy/index/reader.html`** 即可离线搜索，按频道内的视频、来源、屏幕区域筛选，点击时间联网回放。默认视图仅显示口述和可能额外出现的画面文字。机器可能把人名、角标、评论或识别错误当作提示，请以原画面为准。

| 文件 | 内容 |
| --- | --- |
| `01 原始媒体/视频/` | 本地画面流，可能没有声音。占用空间取决于素材长度和清晰度 |
| `.videostudy/ocr/` | 每条视频的抽样统计与连续重复文字合并结果 |
| `.videostudy/index/screen.jsonl` | 全部识别行，含时间、置信度和位置 |
| `.videostudy/index/timeline.jsonl` | 同一视频内按时间排列的口述和画面文字 |
| `.videostudy/index/coverage.jsonl` | 每条视频的口述条数、抽样率、帧数与识别行数 |

- 默认每秒抽一帧。短提示可设 `--fps 2`，长录播可设 `--fps 0.5`。两帧之间出现又消失的文字可能漏掉。OCR 起止时间是抽样估计。`box` 依次表示左、上、宽、高，取画面宽高的千分比。
- 默认识别简体中文、繁体中文和英语，可传 `--ocr-languages zh-Hans,en-US`。调整语言或抽样率会重新扫描选中视频。已有语音转写会复用，画面失败不删除语音。仅用 `index` 可离线重建检索页。
- `kind` 区分 speech（口述）、speech_overlap（接近附近口述）、persistent（固定位置高频文字）、uncertain（短文本或低置信度）和 screen_candidate（其余候选）。原始行全部保留。启用画面功能后，压缩包包含检索页和上述索引，不含媒体文件。聊天截图和直播评论可能含个人信息，分享前请检查。

## 批量处理频道

建议先列目录，再选一两条检查效果。把下面的占位符替换为自己的频道链接、实际输出目录名和视频 ID。

```bash
# 只更新频道目录，不下载音频
python3 -m videostudy fetch 'https://www.youtube.com/@CHANNEL'

# 从 02 文本成果/数据集/catalog.jsonl 复制视频 ID，选两条转写，指定中文
python3 -m videostudy run '频道名' --ids VIDEO_ID_01 VIDEO_ID_02 --language zh

# 处理本地目录中所有尚未转写的视频，默认自动识别语言
python3 -m videostudy run '频道名' --bundle
```

- **频道更新**。重新执行 `fetch` 合并新视频。也可以直接用频道链接执行 `run`，一次完成获取目录和转写。
- **中断续跑**。再次运行同一命令，程序跳过已有可解析 SRT 的视频。进度按视频保存，中途未完成的单条会重新转写。
- **更改位置**。给命令加上 `--output "/path/to/outputs"`。后续按频道名操作时也要指定同一路径。

## 复查与自定义检索

### 对可疑片段再听一遍

```bash
python3 -m videostudy run '频道名' --ids VIDEO_ID_01 --review
```

程序会截取可疑区间及前后几秒，重新识别并单独保存到 `.videostudy/review/`。对照 `segments.jsonl` 和 `recheck.jsonl` 时，两者的时间都以原视频开头为零点。第二遍识别不会覆盖第一版。校订稿优先尝试修复长空白、乱码和连续循环，保留所有候选供核对。长句和有歧义的片段会标记待核。校订文本可能仍有错误，异常区间包含回听所需的前后文，不能直接视作丢失时长。

### 校订与说话人

可用 `--terms examples/game-terms.json` 指定领域词表，格式为标准词对应误识列表。仅在附近的底部画面文字支持且上下文匹配时替换，其余写到 `search_aliases` 供检索。频道保存一份词表副本，后续离线重建时复用。阅读稿与 `校订语音.jsonl` 同步，离线 HTML 和主题匹配仍使用首轮语音。

可选的 `--speakers` 使用 sherpa-onnx 在本机分离匿名声音。先在运行工具的 Python 环境安装依赖，再将两个模型放到运行目录。以下以 macOS 为例。

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install sherpa-onnx numpy
models="$HOME/Library/Application Support/VideoStudy/runtime/speakers"
mkdir -p "$models"
base=https://github.com/k2-fsa/sherpa-onnx/releases/download
curl -fL "$base/speaker-segmentation-models/sherpa-onnx-pyannote-segmentation-3-0.tar.bz2" -o "$models/seg.tar.bz2"
tar -xOf "$models/seg.tar.bz2" sherpa-onnx-pyannote-segmentation-3-0/model.onnx > "$models/seg.onnx"
curl -fL "$base/speaker-recongition-models/3dspeaker_speech_campplus_sv_zh-cn_16k-common.onnx" -o "$models/emb.onnx"
python3 -m videostudy run '频道名' --speakers --review
```

`Speaker 1-A` 表示第一个十分钟内的匿名声音。为限制内存，每十分钟独立分组。多人重叠、音乐或剪辑可能引起错分。标签不表示身份、性别或角色。更换模型时请为旧的 `.videostudy/speakers/` 目录另取名字再重跑。

### 按关键词筛选已有转写

```bash
python3 -m videostudy index '频道名' --topics examples/topics.json --bundle
```

`index` 只读本地素材，不重新下载或转写。可复制 [示例配置](examples/topics.json)，把主题和词表换成自己的内容。

```json
{
  "工程实践": ["性能优化", "冷启动", "profiling"],
  "经验复盘": ["踩坑", "教训", "下次会"]
}
```

程序按字幕逐条匹配关键词，忽略英文大小写。命中记录写入 `.videostudy/index/matches.jsonl`，并附上匹配的主题。这是文本匹配，不会自动识别同义表达。本次未指定 `--topics` 时，旧匹配文件仍留在本地，但不会放进新压缩包。

## 开发与排查

- 查看命令参数可运行 `python3 -m videostudy --help`。运行离线测试用 `python3 -B -m unittest discover -s tests`。
- 某条视频失败时，查看频道下的 `.videostudy/logs/<视频ID>.log`。若已有合法取得的音频，可将它保存为 `01 原始媒体/音频/<视频ID>.m4a` 等支持的格式，再按目录中的 ID 执行 `run`。
- 同一频道请一次运行一个任务。重建索引会更新机器生成的文件，个人笔记请放在 `.videostudy/index/` 之外。
