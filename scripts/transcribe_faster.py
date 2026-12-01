#!/usr/bin/env python3
"""Trascrive un file audio in locale con faster-whisper (CTranslate2, solo CPU, int8).

Usato da scripts/transcribe.sh su Linux (anche ARM64) e su Mac senza mlx_whisper.
Nessun dato esce dal computer. Il modello viene scaricato UNA volta con --download, poi si lavora sempre offline.
"""
import argparse
import sys


def main() -> int:
    parser = argparse.ArgumentParser(description="Trascrizione locale con faster-whisper")
    parser.add_argument("audio", nargs="?", help="file audio da trascrivere")
    parser.add_argument("--lang", default="it", help="lingua (codice di 2 lettere)")
    parser.add_argument("--model", default="small", help="modello (tiny, base, small, medium, large-v3-turbo)")
    parser.add_argument("--models-dir", required=True, help="cartella dei modelli")
    parser.add_argument("--download", metavar="MODELLO", help="scarica il modello e basta (serve la rete, una volta)")
    args = parser.parse_args()

    from faster_whisper import WhisperModel  # import tardivo: l'aiuto (--help) funziona anche senza la libreria

    if args.download:
        WhisperModel(args.download, device="cpu", compute_type="int8", download_root=args.models_dir)
        print("Modello '%s' scaricato in %s" % (args.download, args.models_dir))
        return 0
    if not args.audio:
        parser.error("serve il file audio")

    # local_files_only: se il modello non è già sul disco NON scarica nulla e dà errore
    model = WhisperModel(args.model, device="cpu", compute_type="int8",
                         download_root=args.models_dir, local_files_only=True)
    segments, _info = model.transcribe(args.audio, language=args.lang, beam_size=1, vad_filter=True)
    print(" ".join(segment.text.strip() for segment in segments).strip())
    return 0


if __name__ == "__main__":
    sys.exit(main())
