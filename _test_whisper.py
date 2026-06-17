# -*- coding: utf-8 -*-
import os
import sys
import json
import tempfile
from pathlib import Path
from faster_whisper import WhisperModel

os.environ.setdefault('PYTHONIOENCODING', 'utf-8')
os.environ.setdefault('PYTHONUTF8', '1')

audio_path = '../阿良说升学_视频/7644110246536842532_一定要根据就业数据选大学 .mp4'
if not Path(audio_path).exists():
    video_dir = Path('../阿良说升学_视频')
    mp4_files = list(video_dir.glob('*.mp4'))
    if mp4_files:
        audio_path = str(mp4_files[0])
    else:
        print('找不到视频文件')
        sys.exit(1)

print(f'[*] 处理音频: {audio_path}')

model = WhisperModel('base', device='cpu', compute_type='float32')
temp_dir = Path(tempfile.mkdtemp())

chunks = []
for i in range(3):
    chunk_path = temp_dir / f'chunk_{i:04d}.wav'
    os.system(f'ffmpeg -ss {i*30} -t 30 -i "{audio_path}" -ar 16000 -ac 1 -y "{chunk_path}" 2>NUL')
    if chunk_path.exists() and chunk_path.stat().st_size > 1000:
        chunks.append(chunk_path)

print(f'  切成 {len(chunks)} 个片段')

for i, chunk_path in enumerate(chunks):
    segments, _ = model.transcribe(str(chunk_path), language='zh')
    text = ' '.join(s.text.strip() for s in segments)
    print(f'  片段{i}: {text[:80]}')
    chunk_path.unlink(missing_ok=True)

temp_dir.rmdir()
print('[✅] 测试完成')