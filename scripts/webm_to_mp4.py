# -*- coding: utf-8 -*-
"""把预览台录制的 WebM 转成抖音可上传的 MP4（H.264 / yuv420p）。

用法（项目根目录）：
    python scripts\\webm_to_mp4.py out\\fireworks_20261214_183000.webm
    python scripts\\webm_to_mp4.py in.webm out\\douyin.mp4
    python scripts\\webm_to_mp4.py in.webm out\\douyin.mp4 --music D:\\music\\bgm.mp3

不依赖系统 PATH 里的 ffmpeg：直接复用 imageio-ffmpeg 自带的二进制
（本机已装：imageio_ffmpeg.get_ffmpeg_exe()）。
"""
import os
import subprocess
import sys

try:
    import imageio_ffmpeg
except ImportError:
    sys.exit("请先安装 imageio-ffmpeg：python -m pip install imageio-ffmpeg")


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        sys.exit(__doc__)
    src = args[0]
    dst = args[1] if len(args) > 1 else os.path.splitext(src)[0] + ".mp4"
    music = None
    if "--music" in sys.argv:
        i = sys.argv.index("--music")
        if i + 1 >= len(sys.argv):
            sys.exit("--music 后面要跟音频文件路径")
        music = sys.argv[i + 1]

    if not os.path.isfile(src):
        sys.exit("找不到输入文件: " + src)
    exe = imageio_ffmpeg.get_ffmpeg_exe()
    cmd = [exe, "-y", "-i", src]
    if music:
        cmd += ["-i", music]
    cmd += ["-c:v", "libx264", "-preset", "fast", "-crf", "18",
            "-pix_fmt", "yuv420p", "-r", "30", "-movflags", "+faststart"]
    if music:
        cmd += ["-c:a", "aac", "-b:a", "192k", "-shortest"]
    else:
        cmd += ["-an"]
    cmd.append(dst)
    print("转换:", " ".join(cmd))
    subprocess.check_call(cmd)
    print("完成:", os.path.abspath(dst), os.path.getsize(dst), "bytes")


if __name__ == "__main__":
    main()
