#!/usr/bin/env bash
#
# Bakes an "8D audio" effect into Friday Night Funkin' v-slice music files.
#
# Usage:
#   apply_8d_audio.sh <fnf-dir> [hz] [reverb:0|1] [scope:songs|all-music] [jobs]
#
# The same deterministic filter chain is applied to every Inst*.ogg / Voices*.ogg
# file, starting at the same phase, so instrumental and vocal tracks stay in sync.
#
set -euo pipefail

FNF_DIR="${1:?usage: apply_8d_audio.sh <fnf-dir> [hz] [reverb:0|1] [scope:songs|all-music] [jobs]}"
HZ="${2:-0.0833}"
REVERB="${3:-1}"
SCOPE="${4:-songs}"
JOBS="${5:-$(nproc)}"

command -v ffmpeg  >/dev/null || { echo "ffmpeg not found" >&2; exit 1; }
command -v ffprobe >/dev/null || { echo "ffprobe not found" >&2; exit 1; }

if ! [[ "$HZ" =~ ^[0-9]+([.][0-9]+)?$ ]] || ! awk -v hz="$HZ" 'BEGIN { exit !(hz >= 0.01 && hz <= 5.0) }'; then
  echo "Invalid rotation speed '$HZ' Hz (expected 0.01 .. 5.0)" >&2
  exit 1
fi
if [[ "$REVERB" != "0" && "$REVERB" != "1" ]]; then
  echo "Invalid reverb flag '$REVERB' (expected 0 or 1)" >&2
  exit 1
fi

# 1) apulsator: slow sinusoidal auto-pan, identical phase in Inst + Voices.
# 2) stereowiden: a little Haas-style widening for depth.
# 3) aecho: short echoes simulating a room, gives the "space" part of 8D.
FILTER="apulsator=hz=${HZ}:mode=sine:amount=0.9:width=1"
if [[ "$REVERB" == "1" ]]; then
  FILTER+=",stereowiden=delay=20:feedback=0.25:crossfeed=0.2:drymix=0.85,aecho=0.8:0.85:50|90:0.16|0.08"
fi

dirs=("$FNF_DIR/assets/songs")
if [[ "$SCOPE" == "all-music" ]]; then
  for d in \
    "$FNF_DIR/assets/preload/music" \
    "$FNF_DIR/assets/shared/music" \
    "$FNF_DIR/assets/week3/music" \
    "$FNF_DIR/assets/week6/music" \
    "$FNF_DIR/assets/week7/music" \
    "$FNF_DIR/assets/weekend1/music"; do
    [[ -d "$d" ]] && dirs+=("$d")
  done
elif [[ "$SCOPE" != "songs" ]]; then
  echo "Unknown scope '$SCOPE' (expected songs or all-music)" >&2
  exit 1
fi

files=()
for d in "${dirs[@]}"; do
  if [[ -d "$d" ]]; then
    while IFS= read -r -d '' f; do
      files+=("$f")
    done < <(find "$d" -type f -iname '*.ogg' -print0 | sort -z)
  fi
done

if (( ${#files[@]} == 0 )); then
  echo "No .ogg files found under: ${dirs[*]}" >&2
  exit 1
fi

echo "Applying 8D audio: files=${#files[@]} hz=${HZ} reverb=${REVERB} scope=${SCOPE} jobs=${JOBS}"
echo "Filter: ${FILTER}"

export FILTER
export FNF_DIR

process_one() {
  local f="$1"
  local rel="${f#"$FNF_DIR"/}"
  local tmp="${f%.ogg}.8d.tmp.ogg"
  local dur

  dur="$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$f")"
  if [[ -z "$dur" || "$dur" == "N/A" ]]; then
    echo "ERROR: cannot read duration: $rel" >&2
    return 1
  fi

  if ! ffmpeg -nostdin -hide_banner -loglevel error -y -i "$f" \
      -vn -sn -dn \
      -af "$FILTER" \
      -ac 2 -ar 44100 \
      -c:a libvorbis -q:a 4 \
      -t "$dur" \
      -map_metadata -1 \
      "$tmp"; then
    echo "ERROR: ffmpeg failed: $rel" >&2
    rm -f "$tmp"
    return 1
  fi

  mv -f "$tmp" "$f"
  printf '.'
}
export -f process_one

printf '%s\0' "${files[@]}" | xargs -0 -n1 -P "$JOBS" bash -c 'process_one "$1"' _
echo
echo "Done: ${#files[@]} files converted to 8D."
