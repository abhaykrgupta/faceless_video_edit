#!/usr/bin/env python3
"""CLI entrypoint: turn a script.txt + images/ folder into a finished MP4."""
import argparse
import os
import sys

from core.render import render_video


def main():
    parser = argparse.ArgumentParser(description="Turn a script + images into a finished faceless video.")
    parser.add_argument("script", help="Path to script.txt")
    parser.add_argument("--images", help="Path to images/ folder (default: sibling 'images' dir next to script)")
    parser.add_argument("--profile", required=True, help="Channel profile name (mystery, emotional, pets)")
    parser.add_argument("--format", choices=["reel", "long"], default="reel")
    parser.add_argument("--lang", choices=["en", "hi"], default="en")
    parser.add_argument("--hook", default=None, help="Hook title text for the first ~3 seconds")
    parser.add_argument("--out", default=None, help="Output mp4 path (default: <script_dir>/out/final.mp4)")
    parser.add_argument("--voice", default=None, help="Override the profile's default Kokoro voice")
    parser.add_argument("--speed", type=float, default=None, help="Override the profile's default speed")
    parser.add_argument("--no-captions", action="store_true", help="Disable captions and skip whisper timing")
    parser.add_argument("--no-auto-animation", action="store_true",
                         help="Disable Smart Profiles auto animation (motion/transitions work as before)")
    parser.add_argument("--pace", choices=["fast", "normal", "slow"], default="fast",
                         help="Image pace: multiplies max shot length (fast=1.0x, normal=1.3x, slow=1.7x)")
    args = parser.parse_args()

    script_path = os.path.abspath(args.script)
    script_dir = os.path.dirname(script_path)
    images_dir = os.path.abspath(args.images) if args.images else os.path.join(script_dir, "images")

    if not os.path.isfile(script_path):
        sys.exit(f"Script not found: {script_path}")
    if not os.path.isdir(images_dir):
        sys.exit(f"Images folder not found: {images_dir}")

    def cli_progress(stage, detail, percent):
        if stage == "warning":
            print(f"WARNING: {detail}")

    out_path = render_video(
        script_path=script_path,
        images_dir=images_dir,
        profile_name=args.profile,
        fmt=args.format,
        lang=args.lang,
        hook_title=args.hook,
        job_dir=script_dir,
        out_path=os.path.abspath(args.out) if args.out else None,
        voice_override=args.voice,
        speed_override=args.speed,
        captions=not args.no_captions,
        auto_animation=not args.no_auto_animation,
        pace=args.pace,
        progress_cb=cli_progress,
    )
    print(f"Done: {out_path}")


if __name__ == "__main__":
    main()
