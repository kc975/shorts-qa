"""Make a video's sound louder. The picture stays the same.

Usage: python3 louder.py INPUT OUTPUT LEVEL    (LEVEL is 1 to 10)
"""
import os
import subprocess
import sys

source, target, level = sys.argv[1], sys.argv[2], int(sys.argv[3])
if not 1 <= level <= 10 or os.path.realpath(source) == os.path.realpath(target):
    sys.exit("LEVEL must be 1 to 10, and OUTPUT must be a new file.")
sound = f"volume={4 * level}dB,acompressor=threshold=-47dB:ratio=20:attack=1:knee=1"
subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-i", source, "-c:v", "copy", "-af", sound,
                "-c:a", "aac", target], check=True)
print(f"Saved {target} at level {level}.")
