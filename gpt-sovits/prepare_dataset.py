#!/usr/bin/env python3
"""
한국어 로토무 GPT-SoVITS 학습 데이터셋 준비 스크립트.
- 입력 폴더의 오디오(.wav/.mp3/.flac/.m4a)를 32kHz 모노 16-bit WAV로 변환 (ffmpeg 사용)
- transcripts.tsv(파일명<TAB>대사)를 읽어 GPT-SoVITS v2 형식의 .list 파일 생성
  형식: <절대경로>|rotom_ko|KO|<한국어 대사>
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import wave
from pathlib import Path

AUDIO_EXTS = {".wav", ".mp3", ".flac", ".m4a", ".ogg"}


def load_transcripts(tsv_path: Path) -> dict[str, str]:
    mapping: dict[str, str] = {}
    if not tsv_path.exists():
        return mapping
    for lineno, raw in enumerate(tsv_path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t", 1)
        if len(parts) != 2:
            print(f"[경고] {tsv_path.name}:{lineno} 탭 구분이 없어 건너뜁니다: {line}", file=sys.stderr)
            continue
        name, text = parts[0].strip(), parts[1].strip()
        if name and text:
            mapping[name] = text
            mapping[Path(name).stem] = text
    return mapping


def convert_to_32k_mono(src: Path, dst: Path, has_ffmpeg: bool) -> float:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if has_ffmpeg:
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-loglevel",
                "error",
                "-i",
                str(src),
                "-ac",
                "1",
                "-ar",
                "32000",
                "-sample_fmt",
                "s16",
                str(dst),
            ],
            check=True,
        )
    else:
        if src.suffix.lower() != ".wav":
            raise RuntimeError(f"ffmpeg가 없어 WAV가 아닌 파일을 변환할 수 없습니다: {src.name}")
        shutil.copy2(src, dst)

    with wave.open(str(dst), "rb") as wf:
        frames = wf.getnframes()
        rate = wf.getframerate()
        return frames / float(rate or 1)


def main() -> int:
    parser = argparse.ArgumentParser(description="한국어 로토무 GPT-SoVITS 데이터셋 변환기")
    parser.add_argument("--input", default="gpt-sovits/raw_audio", help="원본 오디오 및 transcripts.tsv 폴더")
    parser.add_argument("--output", default="gpt-sovits/dataset", help="변환 결과 출력 폴더")
    parser.add_argument("--speaker", default="rotom_ko", help="화자 이름 (기본: rotom_ko)")
    parser.add_argument("--min-sec", type=float, default=1.5, help="최소 클립 길이(초)")
    parser.add_argument("--max-sec", type=float, default=12.0, help="최대 클립 길이(초)")
    args = parser.parse_args()

    in_dir = Path(args.input).resolve()
    out_dir = Path(args.output).resolve()
    wav_dir = out_dir / "wavs"
    list_path = out_dir / f"{args.speaker}.list"

    if not in_dir.exists():
        print(f"[오류] 입력 폴더가 없습니다: {in_dir}")
        print("먼저 gpt-sovits/raw_audio 폴더를 만들고 한국어 로토무 .wav 파일과 transcripts.tsv를 넣어 주세요.")
        return 1

    has_ffmpeg = shutil.which("ffmpeg") is not None
    if not has_ffmpeg:
        print("[안내] ffmpeg를 찾지 못해 WAV 파일만 원본 복사합니다. 32kHz 모노 변환을 위해 ffmpeg 설치를 권장합니다.")

    transcripts = load_transcripts(in_dir / "transcripts.tsv")
    audio_files = sorted(p for p in in_dir.iterdir() if p.is_file() and p.suffix.lower() in AUDIO_EXTS)

    if not audio_files:
        print(f"[오류] {in_dir} 에서 오디오 파일을 찾지 못했습니다.")
        return 1

    rows: list[str] = []
    skipped = 0
    total_sec = 0.0

    for idx, src in enumerate(audio_files, start=1):
        out_wav = wav_dir / f"{args.speaker}_{idx:04d}.wav"
        duration = convert_to_32k_mono(src, out_wav, has_ffmpeg)
        if duration < args.min_sec or duration > args.max_sec:
            print(f"[건너뜀] {src.name}: {duration:.2f}초 (권장 범위 {args.min_sec}~{args.max_sec}초)")
            out_wav.unlink(missing_ok=True)
            skipped += 1
            continue

        text = transcripts.get(src.name) or transcripts.get(src.stem) or ""
        if not text:
            print(f"[경고] {src.name}의 대사가 transcripts.tsv에 없습니다. 비워 둔 채 등록합니다.")

        total_sec += duration
        rows.append(f"{out_wav}|{args.speaker}|KO|{text}")

    out_dir.mkdir(parents=True, exist_ok=True)
    list_path.write_text("\n".join(rows) + ("\n" if rows else ""), encoding="utf-8")

    print(f"\n완료! 총 {len(rows)}개 클립 ({total_sec:.1f}초), 건너뜀 {skipped}개")
    print(f"학습 리스트: {list_path}")
    print(f"오디오 폴더: {wav_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
