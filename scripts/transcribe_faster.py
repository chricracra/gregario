#!/usr/bin/env python3
"""Transcribes an audio file locally with faster-whisper (CTranslate2, CPU only, int8).

Used by scripts/transcribe.sh on Linux (also ARM64) and on Mac without mlx_whisper.
No data leaves the computer. The model is downloaded ONCE with --download, then it always works offline.
"""
import argparse
import sys


def main() -> int:
    parser = argparse.ArgumentParser(description="Local transcription with faster-whisper")
    parser.add_argument("audio", nargs="?", help="audio file to transcribe")
    parser.add_argument("--lang", default=None, help="language (2-letter code); by default it is detected automatically")
    parser.add_argument("--model", default="small", help="model (tiny, base, small, medium, large-v3-turbo)")
    parser.add_argument("--models-dir", required=True, help="models folder")
    parser.add_argument("--download", metavar="MODEL", help="only download the model (needs the network, once)")
    args = parser.parse_args()

    from faster_whisper import WhisperModel  # late import: --help works even without the library

    if args.download:
        WhisperModel(args.download, device="cpu", compute_type="int8", download_root=args.models_dir)
        print("Model '%s' downloaded to %s" % (args.download, args.models_dir))
        return 0
    if not args.audio:
        parser.error("the audio file is needed")

    # local_files_only: if the model is not already on disk it does NOT download anything and gives an error
    model = WhisperModel(args.model, device="cpu", compute_type="int8",
                         download_root=args.models_dir, local_files_only=True)
    segments, _info = model.transcribe(args.audio, language=args.lang, beam_size=1, vad_filter=True)
    print(" ".join(segment.text.strip() for segment in segments).strip())
    return 0


if __name__ == "__main__":
    sys.exit(main())
