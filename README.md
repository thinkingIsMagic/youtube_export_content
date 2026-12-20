# Video Study

把 YouTube 频道或单条视频整理成可搜索、可回放的音频转写资料库。默认输出保留原话、时间码、视频 ID 和来源链接。研究主题由使用者选择。

## 快速开始

已配置好的 Mac 可直接双击 `run.command`。输入频道链接更新目录，输入已有频道名可离线重建索引。输入具体视频 ID 转写选集，输入 `all` 处理目录内全部视频。每次只对同一个频道运行一个任务。

新环境需要 Python 3.10+、yt-dlp、FFmpeg（含 ffprobe）、whisper.cpp 的 whisper-cli 和多语言模型。YouTube 下载建议配合 Deno。Python 代码只使用标准库。以下示例适用于已安装 Homebrew 的 Mac，在代码目录中执行。

```bash
brew install python yt-dlp ffmpeg whisper-cpp deno
mkdir -p "$HOME/Library/Application Support/VideoStudy/runtime"
curl -fL https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo-q5_0.bin \
  -o "$HOME/Library/Application Support/VideoStudy/runtime/turbo.bin"
python3 -m videostudy --help
```

程序优先查找上述 runtime 目录中的 whisper-cli 和 yt_dlp 模块，缺少时从 PATH 调用外部程序。可通过 VIDEOSTUDY_RUNTIME 指定运行环境，通过 VIDEOSTUDY_MODEL 指定已有模型文件。首次设置时请检查 ffmpeg、ffprobe 与 whisper-cli 能否在终端中运行。

## 命令行

以下链接和频道名为占位示例。命令行传入单条视频 URL 时只处理该条，已保存的频道数据保留。

```bash
python3 -m videostudy fetch 'https://www.youtube.com/@CHANNEL'
python3 -m videostudy run '频道名' --ids VIDEO_ID_01 VIDEO_ID_02 --language zh
python3 -m videostudy run '频道名' --review
python3 -m videostudy index '频道名' --bundle
python3 -m videostudy index '频道名' --topics examples/topics.json --bundle
```

- `fetch` 获取或合并目录。频道 ID 用于识别同一频道，重名频道另建目录，改名保留原目录。单条链接导入已有频道后，交互菜单的 all 仍指该频道整个历史目录。
- `run` 下载音频并用本机 Whisper 识别。默认自动判断语言，已存在可解析 SRT 时跳过。单条失败会继续后续任务并返回非零退出码。可把有权使用的音频放在 audio 下，文件名用视频 ID，扩展名用 m4a、webm、wav、mp3 等小写格式。强制重跑前自行备份并移走对应 SRT。
- `index` 只读本地素材。可用 `--output 路径` 覆盖默认的同级 outputs 目录。每次重建覆盖机器索引，人工笔记请保存在 index 之外。

## 数据约定

每个频道独立保存。channel.json 记录身份，catalog.jsonl 记录视频列表，audio 存放音轨，transcripts 存放带时间戳的 SRT，review 存放补听片段，logs 存放运行日志。临时 WAV 在转写后自动释放。

| index 内文件 | 用途 |
| --- | --- |
| index.md | 视频链接与转写状态 |
| segments.jsonl | 原始识别条目 |
| audit.jsonl | 疑似空白、重复或时间异常的片段 |
| recheck.jsonl | 补听结果，已转换成视频绝对秒数 |
| matches.jsonl | 指定主题文件时生成的匹配记录 |
| dataset.zip | 使用 --bundle 时打包目录和索引 |

JSONL 为 UTF-8，每行一个 JSON 对象。以 video_id、start_s、end_s 关联上下文。flag 表示可能需要复查。--review 会对疑似异常区间重新识别，保留两版，不自动合并。识别有误差，尤其是多人叠音、噪声和音乐。不含画面理解、说话人识别或自动生成专业结论。

关键词配置是主题名到词表的映射，采用不区分大小写的子串匹配。省略 --topics 时保留先前的 matches.jsonl，但本次压缩包不包含它。需要更复杂的分析时，单独编写读取 segments.jsonl 的程序。按频道保存自定义配置、案例、总结和输出，不必改动核心代码。

## 开发与发布

catalog.py 管理目录，media.py 调用音频工具，transcript.py 解析和检查时间码，export.py 生成索引，__main__.py 调度命令。运行 `python3 -B -m unittest discover -s tests` 执行离线测试。

只将 video-study 作为代码仓库。模型、二进制、频道素材、日志、人工标注及个人配置请留在仓库外。数据包包含转写正文，分享前检查隐私与使用权限。发布前由作者选择许可证。
