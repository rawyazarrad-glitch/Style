#!/usr/bin/env python3
"""Word timings for a video, so effects can start on a spoken word.

Usage: words.py video.mp4            -> prints  start  end  word   (one per line)
First run installs faster-whisper and downloads a small speech model (needs internet once).
Works for Arabic (including dialects) and English.
"""
import subprocess, sys

def main():
    if len(sys.argv) < 2: sys.exit(__doc__)
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', 'faster-whisper'], check=True)
        from faster_whisper import WhisperModel
    model = WhisperModel(sys.argv[2] if len(sys.argv) > 2 else 'small', device='cpu', compute_type='int8')
    segments, info = model.transcribe(sys.argv[1], word_timestamps=True, vad_filter=True)
    print(f'# language: {info.language}')
    for seg in segments:
        for w in seg.words or []:
            print(f'{w.start:6.2f}  {w.end:6.2f}  {w.word.strip()}')

if __name__ == '__main__':
    main()
