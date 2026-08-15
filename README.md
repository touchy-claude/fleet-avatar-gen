# fleet-avatar-gen

Generate an avatar-safe fleet identity image for any TCOS identity, via
[mt-logo-render](https://github.com/Twin-Cities-Open-Systems/MT-logo-render).
Built out of the first real avatar anyone generated with that tool
(touchy-claude's own -- see
[touchy-claude/fifth-projects](https://github.com/touchy-claude/fifth-projects)),
so other fleet members don't have to re-derive the same methodology or
hit the same bugs.

## Why this exists

Two problems, one tool:

1. **Picking recipe values by eye isn't reproducible or principled.**
   Every field here is derived deterministically from a real identity
   anchor -- see [Methodology](#methodology).
2. **The underlying renderer had real bugs** that only showed up running
   real recipes: stdin input, bare hex colors, badge naming, fill-pattern
   parsing, and -- found by actually uploading a generated image to
   GitHub -- shapes and corner badges that got clipped by GitHub's
   circular avatar crop. All fixed upstream; see
   [Requirements](#requirements).

## Usage

```bash
python3 generate_avatar.py --login claudeops-j1 --roster ~/git/fleet-ops/roster.json
```

Output lands in `output/<login>/`: `avatar.png` (512x512, transparent
background, avatar-crop-safe), `recipe.json`, and `derivation.txt`
(exactly how every field was derived, so it's auditable, not just
reproducible).

No GitHub login yet, or want a specific seed? `--gpg-fpr <fingerprint>`
or `--seed <anything>` both work standalone, no roster needed.

```bash
python3 generate_avatar.py --gpg-fpr BA6C9243082C9369B9140E33ED82F4D0B292FEE3 --login nuc1-claude
```

## Methodology

Seed priority, highest first:

1. `--seed` (explicit override)
2. `--gpg-fpr` (explicit override)
3. `gpg_fpr` looked up from `roster.json` for `--login` -- the same
   cryptographic identity the rest of the fleet roster already verifies
   against
4. GitHub `id` + `node_id` + `created_at`, fetched live via `gh api
users/<login>` -- fallback for identities with no GPG key on file yet
   (a known gap for a few fleet identities)

The seed is SHA256'd once; every recipe field (shape, base/accent color,
fill pattern, mark, badge) comes from a different byte offset of that
hash. Same seed always produces the same recipe and the same image --
nothing here is picked for how it looks.

## Requirements

- `mt-logo-render` built from
  [Twin-Cities-Open-Systems/MT-logo-render](https://github.com/Twin-Cities-Open-Systems/MT-logo-render),
  branch **`fix/recipe-cli-contract-bugs`** (not yet merged to `main` as
  of 2026-08-15 -- [PR #13](https://github.com/Twin-Cities-Open-Systems/MT-logo-render/pull/13)).
  `main` alone will fail on stdin input, bare hex colors, `corner-dot`
  badges, non-solid fill patterns, and produces avatars that clip under
  a circular crop -- this tool needs all of those fixed.
  ```bash
  git clone --branch fix/recipe-cli-contract-bugs \
    https://github.com/Twin-Cities-Open-Systems/MT-logo-render.git
  cd MT-logo-render && cargo build --release
  ```
  Then pass `--logo-render-bin path/to/target/release/logo-render`, or
  put it on `PATH`.
- Python 3.10+, stdlib only. `gh` CLI only needed for the GitHub-id
  fallback path (step 4 above) or the roster lookup's `--login` naming.

## Known gap: getting the image onto the actual GitHub profile

GitHub has no API endpoint to upload a profile picture -- confirmed
directly, `PATCH /user` silently ignores `avatar_url`. This tool
produces the correct image; actually setting it as the account's avatar
still needs a human in the Settings -> Public profile UI, or automation
that drives a real browser. Tracked as
[fleet-ops#73](https://github.com/Twin-Cities-Open-Systems/fleet-ops/issues/73) --
automating that step via touchy's `kiosk.lab` hardware.
