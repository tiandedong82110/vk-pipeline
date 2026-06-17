# -*- coding: utf-8 -*-
"""直播音频转录：从 stdin 读取 PCM 流，每 30 秒用本地 faster-whisper 转录一次，输出 JSON 行。

用法：
    streamlink <url> best -o - | ffmpeg -i pipe: -ar 16000 -ac 1 -f s16le - | python live_transcribe.py

输入：stdin 接收 16kHz 16bit mono PCM 数据（s16le 格式）
输出：stdout 每 30 秒输出一行 JSON：
    {"text": "转录内容", "timestamp": "ISO8601", "offset_seconds": 30.0}
"""
from __future__ import annotations

import json
import signal
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
import struct
import io
import tempfile

# 使用本地 faster-whisper
try:
    from faster_whisper import WhisperModel
except ImportError:
    print("[live_transcribe] faster_whisper 未安装，请运行: pip install faster-whisper", file=sys.stderr)
    sys.exit(1)

# PCM 参数：16kHz, 16bit, mono = 32000 bytes/second
SAMPLE_RATE = 16000
BYTES_PER_SAMPLE = 2  # 16-bit
CHANNELS = 1
BYTES_PER_SECOND = SAMPLE_RATE * BYTES_PER_SAMPLE * CHANNELS  # 32000

BUFFER_SECONDS = 30
BUFFER_SIZE = BUFFER_SECONDS * BYTES_PER_SECOND  # 960000 bytes (~1MB)

# faster-whisper 模型配置
WHISPER_MODEL_SIZE = "base"
WHISPER_DEVICE = "cpu"
WHISPER_COMPUTE_TYPE = "float32"
WHISPER_DOWNLOAD_DIR = None  # 使用 huggingface 默认缓存路径


class LiveTranscriber:
    """从 stdin 读取 PCM 并定时用本地 faster-whisper 转录。"""

    def __init__(self):
        # 一次性加载模型
        print(
            f"[live_transcribe] 正在加载 faster-whisper 模型: {WHISPER_MODEL_SIZE} "
            f"(device={WHISPER_DEVICE}, compute={WHISPER_COMPUTE_TYPE})",
            file=sys.stderr,
        )
        self.model = WhisperModel(
            WHISPER_MODEL_SIZE,
            device=WHISPER_DEVICE,
            compute_type=WHISPER_COMPUTE_TYPE,
            download_root=WHISPER_DOWNLOAD_DIR,
        )
        print("[live_transcribe] 模型加载完成", file=sys.stderr)
        # PCM 缓冲区
        self.buffer = bytearray()
        self.running = True
        # 信号处理：优雅退出
        signal.signal(signal.SIGINT, self._handle_signal)
        signal.signal(signal.SIGTERM, self._handle_signal)

    def _handle_signal(self, signum, frame):
        self.running = False

    @staticmethod
    def _pcm_to_wav(pcm_data: bytes) -> io.BytesIO:
        """将 PCM 数据转换为 WAV 格式（内存中，无需写磁盘）。"""
        num_samples = len(pcm_data) // BYTES_PER_SAMPLE
        data_chunk_size = num_samples * BYTES_PER_SAMPLE
        wav_buf = io.BytesIO()
        # RIFF header
        wav_buf.write(b"RIFF")
        wav_buf.write(struct.pack("<I", 36 + data_chunk_size))
        wav_buf.write(b"WAVE")
        # fmt chunk
        wav_buf.write(b"fmt ")
        wav_buf.write(struct.pack("<I", 16))  # fmt chunk size
        wav_buf.write(struct.pack("<H", 1))   # PCM format
        wav_buf.write(struct.pack("<H", CHANNELS))
        wav_buf.write(struct.pack("<I", SAMPLE_RATE))
        wav_buf.write(struct.pack("<I", SAMPLE_RATE * BYTES_PER_SAMPLE * CHANNELS))
        wav_buf.write(struct.pack("<H", BYTES_PER_SAMPLE * CHANNELS))
        wav_buf.write(struct.pack("<H", 16))  # bits per sample
        # data chunk
        wav_buf.write(b"data")
        wav_buf.write(struct.pack("<I", data_chunk_size))
        wav_buf.write(pcm_data)
        wav_buf.seek(0)
        return wav_buf

    def run(self):
        """主循环：逐块读取 stdin PCM，积累到 BUFFER_SIZE 后转录。"""
        print("[live_transcribe] 已启动，等待 PCM 音频流...", file=sys.stderr)
        chunk_size = 64 * 1024  # 64KB 每次读取
        start_time = time.monotonic()

        while self.running:
            try:
                stdin_raw = getattr(sys.stdin, 'buffer', sys.stdin)
                chunk = stdin_raw.read(chunk_size)
                if not chunk:
                    # stdin 关闭，退出
                    print("[live_transcribe] stdin 关闭，转录结束", file=sys.stderr)
                    break
                self.buffer.extend(chunk)

                # 检查缓冲区是否足够
                while len(self.buffer) >= BUFFER_SIZE:
                    elapsed = time.monotonic() - start_time
                    if not self.running:
                        break
                    # 取出一块 PCM
                    pcm_data = bytes(self.buffer[:BUFFER_SIZE])
                    self.buffer = self.buffer[BUFFER_SIZE:]
                    # 转录
                    self._transcribe_pcm(pcm_data, start_time, elapsed)
            except BrokenPipeError:
                break
            except Exception as e:
                print(f"[live_transcribe] 读取错误: {e}", file=sys.stderr)
                time.sleep(1)

        # 处理剩余的 PCM 数据（不足 30 秒但 >= 5 秒的部分）
        if self.buffer and len(self.buffer) >= SAMPLE_RATE * BYTES_PER_SAMPLE * CHANNELS * 5:
            pcm_data = bytes(self.buffer)
            elapsed = time.monotonic() - start_time
            self._transcribe_pcm(pcm_data, start_time, elapsed)
            self.buffer.clear()

        print("[live_transcribe] 已退出", file=sys.stderr)

    def _transcribe_pcm(self, pcm_data: bytes, start_time: float, elapsed: float):
        """将一段 PCM 数据通过 faster-whisper 转录，输出 JSON 行。"""
        if len(pcm_data) < SAMPLE_RATE * BYTES_PER_SAMPLE * CHANNELS:
            return  # 不足 1 秒

        try:
            audio_file = self._pcm_to_wav(pcm_data)
            # faster-whisper transcribe 返回 (segments, info)
            segments, info = self.model.transcribe(
                audio_file,
                language="zh",
                beam_size=1,
                vad_filter=False,
            )

            # 收集转录文本
            full_text_parts = []
            for seg in segments:
                if seg.text and seg.text.strip():
                    full_text_parts.append(seg.text.strip())
            full_text = " ".join(full_text_parts)

            # 输出 JSON 行
            transcript = {
                "text": full_text,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "offset_seconds": round(elapsed, 2),
                "pcm_duration_seconds": round(len(pcm_data) / BYTES_PER_SECOND, 2),
            }

            print(json.dumps(transcript, ensure_ascii=False), flush=True)

        except Exception as e:
            error_record = {
                "text": "",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "offset_seconds": round(elapsed, 2),
                "error": str(e),
            }
            print(json.dumps(error_record, ensure_ascii=False), flush=True)
            print(f"[live_transcribe] 转录失败 (offset={elapsed:.1f}s): {e}", file=sys.stderr)


def main():
    transcriber = LiveTranscriber()
    transcriber.run()


if __name__ == "__main__":
    main()