#!/usr/bin/env python3
"""Generate an avatar-safe fleet identity image via mt-logo-render.

Every recipe field is derived deterministically from a real identity
anchor -- preferring a GPG fingerprint (the same cryptographic identity
the rest of the fleet roster verifies against) over GitHub account
metadata, so two runs for the same identity always produce the same
image, and the choice is never an aesthetic one.

Seed priority, highest first:
  1. --seed (explicit override, any string)
  2. --gpg-fpr (explicit override)
  3. gpg_fpr looked up from roster.json for --login
  4. GitHub id + node_id + created_at, fetched live via `gh api users/<login>`

Requires a build of mt-logo-render with the avatar-crop-safe geometry fix
(Twin-Cities-Open-Systems/MT-logo-render, branch `fix/recipe-cli-contract-bugs`
as of 2026-08-15 -- PR #13, not yet merged to main). Pass its binary path
via --logo-render-bin, or have `logo-render` on PATH.
"""

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

SHAPES = ["circle", "square", "triangle", "hex"]
FILL_KINDS = ["solid", "pie", "split", "stripe"]
MARKS = ["check", "x", "dot", None]
BADGES = ["corner-dot", "corner-check", None]


def byte(h: str, i: int) -> int:
    return int(h[i * 2 : i * 2 + 2], 16)


def derive_recipe(seed: str, size: int = 512) -> tuple[dict, str]:
    """Derive a full recipe from a seed string. Returns (recipe, derivation_notes)."""
    h = hashlib.sha256(seed.encode()).hexdigest()

    base_color = h[0:6]
    accent_color = h[6:12]

    shape = SHAPES[byte(h, 6) % 4]

    fill_kind = FILL_KINDS[byte(h, 7) % 4]
    if fill_kind == "solid":
        fill = "solid"
    elif fill_kind == "pie":
        degrees = (byte(h, 8) % 12) * 30 + 30
        fill = f"pie:{degrees}"
    elif fill_kind == "split":
        segments = (byte(h, 8) % 2) + 2
        fill = f"split:{segments}"
    else:
        count = (byte(h, 8) % 4) + 2
        fill = f"stripe:{count}"

    mark = MARKS[byte(h, 9) % 4]
    badge = BADGES[byte(h, 10) % 3]

    recipe = {
        "shape": shape,
        "size": f"{size}x{size}",
        "base_color": base_color,
        "accent_color": accent_color,
        "fill": fill,
    }
    if mark:
        recipe["mark"] = mark
    if badge:
        recipe["badge"] = badge

    notes = (
        f"seed = {seed!r}\n"
        f"sha256(seed) = {h}\n\n"
        f"base_color   = hex[0:6]  = {base_color}\n"
        f"accent_color = hex[6:12] = {accent_color}\n"
        f"shape  = SHAPES[byte(6) % 4]     -> byte(6)={byte(h,6)}  -> {shape}\n"
        f"fill   = FILL_KINDS[byte(7) % 4] -> byte(7)={byte(h,7)}  -> {fill}\n"
        f"mark   = MARKS[byte(9) % 4]      -> byte(9)={byte(h,9)}  -> {mark}\n"
        f"badge  = BADGES[byte(10) % 3]    -> byte(10)={byte(h,10)} -> {badge}\n"
    )
    return recipe, notes


def resolve_seed(args) -> str:
    if args.seed:
        return args.seed
    if args.gpg_fpr:
        return args.gpg_fpr

    if args.login and args.roster:
        roster_path = Path(args.roster)
        if roster_path.exists():
            roster = json.loads(roster_path.read_text())
            for tier in roster["tiers"]:
                for person in tier["people"]:
                    if person.get("github") == args.login and person.get("gpg_fpr"):
                        print(
                            f"Using GPG fingerprint from {roster_path} for {args.login}",
                            file=sys.stderr,
                        )
                        return person["gpg_fpr"]

    if not args.login:
        sys.exit("No seed available: pass --seed, --gpg-fpr, or --login (with --roster or gh access)")

    print(
        f"No GPG fingerprint found for {args.login}; falling back to GitHub id/node_id/created_at",
        file=sys.stderr,
    )
    out = subprocess.run(
        ["gh", "api", f"users/{args.login}"], capture_output=True, text=True, check=True
    )
    user = json.loads(out.stdout)
    return f"{user['id']}:{user['node_id']}:{user['created_at']}"


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--login", help="GitHub login of the identity (used for roster lookup, gh api fallback, and output naming)")
    p.add_argument("--seed", help="Explicit seed override (any string)")
    p.add_argument("--gpg-fpr", help="Explicit GPG fingerprint override")
    p.add_argument("--roster", default="roster.json", help="Path to fleet-ops roster.json for GPG fingerprint lookup (default: ./roster.json)")
    p.add_argument("--size", type=int, default=512, help="Square size in pixels (default: 512)")
    p.add_argument("--logo-render-bin", default="logo-render", help="Path to the logo-render binary (default: 'logo-render' on PATH)")
    p.add_argument("--out", default="output", help="Output directory (default: ./output)")
    args = p.parse_args()

    if not args.login and not args.seed and not args.gpg_fpr:
        p.error("need at least one of --login, --seed, --gpg-fpr")

    seed = resolve_seed(args)
    recipe, notes = derive_recipe(seed, size=args.size)

    name = args.login or hashlib.sha256(seed.encode()).hexdigest()[:12]
    out_dir = Path(args.out) / name
    out_dir.mkdir(parents=True, exist_ok=True)

    (out_dir / "recipe.json").write_text(json.dumps(recipe, indent=2) + "\n")
    (out_dir / "derivation.txt").write_text(notes)

    result = subprocess.run(
        [args.logo_render_bin, "render", "--targets", "png,ansi", json.dumps(recipe)],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        sys.exit(f"logo-render failed:\n{result.stderr}")

    render_out = json.loads(result.stdout)
    png_path = Path(render_out["outputs"]["png"]["path"])
    if png_path.exists():
        (out_dir / "avatar.png").write_bytes(png_path.read_bytes())
        print(f"Wrote {out_dir / 'avatar.png'}")
    else:
        sys.exit(f"logo-render reported success but {png_path} doesn't exist")

    print(f"Recipe:  {out_dir / 'recipe.json'}")
    print(f"Notes:   {out_dir / 'derivation.txt'}")


if __name__ == "__main__":
    main()
