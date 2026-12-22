#!/bin/zsh
cd "${0:A:h}" || exit 1
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
if (( $# )); then
  exec python3 -B -m videostudy "$@"
fi
read 'source?粘贴 YouTube 频道或单条视频链接，或输入已保存的频道名：'
[[ -z "$source" ]] && exit 0
if [[ "$source" == https://* ]]; then
  python3 -B -m videostudy fetch "$source" || exit 1
  read 'source?输入上面显示的频道名以继续（回车仅保存目录）：'
  [[ -z "$source" ]] && exit 0
fi
python3 -B -m videostudy index "$source" || exit 1
open "../outputs/$source/02 文本成果/目录.md"
read 'ids?输入视频 ID，用空格分隔。all 处理该频道目录全部视频，回车退出：'
[[ -z "$ids" ]] && exit 0
args=(run "$source" --review)
read 'choice?同时下载视频画面并识别屏幕文字？[y/N] '
[[ "$choice" == [yY] ]] && args+=(--ocr)
read 'diar?是否标注匿名说话人（需安装模型）？[y/N] '
[[ "$diar" == [yY] ]] && args+=(--speakers)
[[ "$ids" != all ]] && args+=(--ids ${=ids})
exec python3 -B -m videostudy "${args[@]}"
