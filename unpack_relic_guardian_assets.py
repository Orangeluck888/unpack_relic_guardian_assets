import argparse
import os
import re
import sys
from dataclasses import dataclass
from typing import Optional

from UnityPy.environment import Environment
from UnityPy.enums import ClassIDType
from UnityPy.export import AudioClipConverter, Texture2DConverter


INVALID_FILENAME_CHARS = r'<>:"/\\|?*'


def sanitize_filename(name: str, max_len: int = 160) -> str:
    name = name.strip()
    if not name:
        name = "item"
    # Replace Windows-invalid characters.
    name = re.sub(rf"[{re.escape(INVALID_FILENAME_CHARS)}]", "_", name)
    # Collapse whitespace/odd separators.
    name = re.sub(r"\s+", " ", name).strip()
    return name[:max_len]


def safe_get_name(obj, fallback: str) -> str:
    # Unity objects usually have m_Name for many asset types.
    n = getattr(obj, "m_Name", None)
    return str(n) if n else fallback


@dataclass
class Stats:
    textures_ok: int = 0
    textures_skip: int = 0
    textures_fail: int = 0
    aud_ok: int = 0
    aud_skip: int = 0
    aud_fail: int = 0


def export_textures(
    env: Environment,
    out_dir: str,
    skip_existing: bool = True,
    log_fn=None,
) -> Stats:
    from UnityPy.export import Texture2DConverter

    stats = Stats()
    textures_dir = os.path.join(out_dir, "textures")
    os.makedirs(textures_dir, exist_ok=True)

    for obj in env.objects:
        if obj.type != ClassIDType.Texture2D:
            continue

        obj_id = getattr(obj, "path_id", 0)
        try:
            tex = obj.read(check_read=False)
            tex_name = safe_get_name(tex, f"tex_{obj_id}")
            img = Texture2DConverter.get_image_from_texture2d(tex, flip=True)

            fn = f"{sanitize_filename(tex_name)}_{obj_id}.png"
            fp = os.path.join(textures_dir, fn)
            if skip_existing and os.path.exists(fp):
                stats.textures_skip += 1
                continue

            img.save(fp)
            stats.textures_ok += 1
        except Exception as e:
            stats.textures_fail += 1
            if log_fn:
                log_fn(
                    f"[TEXTURE_FAIL] path_id={obj_id} name={tex_name if 'tex_name' in locals() else '?'} "
                    f"err={type(e).__name__}: {e}"
                )

    return stats


def export_audios(
    env: Environment,
    out_dir: str,
    skip_existing: bool = True,
    log_fn=None,
) -> Stats:
    stats = Stats()
    aud_dir = os.path.join(out_dir, "audio")
    os.makedirs(aud_dir, exist_ok=True)

    for obj in env.objects:
        if obj.type != ClassIDType.AudioClip:
            continue

        obj_id = getattr(obj, "path_id", 0)
        try:
            audio = obj.read(check_read=False)
            base_name = sanitize_filename(safe_get_name(audio, f"audio_{obj_id}"))
            samples = AudioClipConverter.extract_audioclip_samples(audio)

            for sample_filename, data in samples.items():
                # sample_filename already includes extension (e.g. xxx.wav/xxx.ogg)
                # prefix path_id to avoid collisions.
                sample_filename = sanitize_filename(str(sample_filename))
                fp = os.path.join(aud_dir, f"{base_name}_{obj_id}_{sample_filename}")
                if skip_existing and os.path.exists(fp):
                    stats.aud_skip += 1
                    continue
                with open(fp, "wb") as f:
                    f.write(data)
            stats.aud_ok += 1
        except Exception as e:
            stats.aud_fail += 1
            if log_fn:
                log_fn(
                    f"[AUDIO_FAIL] path_id={obj_id} name={base_name if 'base_name' in locals() else '?'} "
                    f"err={type(e).__name__}: {e}"
                )

    return stats


def main() -> int:
    ap = argparse.ArgumentParser(description="Unpack Unity assets via UnityPy (textures/audio export).")
    ap.add_argument(
        "--game-data-dir",
        default=r"D:\Steam\steamapps\common\Relic Guardian\RelicGuardian_Data",
        help="Path to RelicGuardian_Data folder.",
    )
    ap.add_argument(
        "--out",
        required=True,
        help="Output root dir. Will create textures/ and audio/ subfolders.",
    )
    ap.add_argument(
        "--mode",
        choices=["textures_audio", "textures_only", "audio_only"],
        default="textures_audio",
    )
    ap.add_argument("--no-skip-existing", action="store_true", help="Do not skip files that already exist.")
    args = ap.parse_args()

    out_root = args.out
    os.makedirs(out_root, exist_ok=True)

    resources_assets = os.path.join(args.game_data_dir, "resources.assets")
    if not os.path.exists(resources_assets):
        print(f"[ERROR] Not found: {resources_assets}", file=sys.stderr)
        return 2

    print(f"[INFO] Loading Unity environment from: {resources_assets}")
    env = Environment(resources_assets)

    skip_existing = not args.no_skip_existing
    log_fp = os.path.join(out_root, "unpack_log.txt")

    def log(line: str) -> None:
        print(line)
        with open(log_fp, "a", encoding="utf-8") as f:
            f.write(line + "\n")

    log(f"[INFO] Start export. mode={args.mode} skip_existing={skip_existing}")

    if args.mode in ("textures_audio", "textures_only"):
        log("[INFO] Export textures...")
        st = export_textures(env, out_root, skip_existing=skip_existing, log_fn=log)
        log(
            f"[DONE] Textures ok={st.textures_ok} skip={st.textures_skip} fail={st.textures_fail}"
        )

    if args.mode in ("textures_audio", "audio_only"):
        log("[INFO] Export audio...")
        st = export_audios(env, out_root, skip_existing=skip_existing, log_fn=log)
        log(f"[DONE] Audio ok={st.aud_ok} skip={st.aud_skip} fail={st.aud_fail}")

    log("[INFO] All done.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

