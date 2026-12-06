#!/bin/bash
# Path guards shared by the rehearsal scripts (source, do not execute).
#
# A script that takes a user-supplied --data must never `rm -rf` outside the
# directories it owns. Two kinds of destinations are allowed:
#   local     -> <repo>/data/local/...      (scratch rehearsal data)
#   evidence  -> <repo>/docs/evidence/...   (committed evidence)
# Everything else (the repo root, data/, data/questions, data/records, docs/,
# /, empty) is refused with exit code 2 before any file is touched.
#
# Deletion is never implicit: callers pass RESET=1 only for an explicit user
# flag, and the directory is cleared only after the path guard has passed.

path_realpath() {
  # realpath that does not require the path to exist (python, portable)
  /usr/bin/python3 -c 'import os,sys; print(os.path.realpath(sys.argv[1]))' "$1"
}

# guard_data_path <root> <path> <script-name> [local|evidence|any]
# Echoes the resolved absolute path; returns 2 (and prints why) when unsafe.
guard_data_path() {
  local root="$1" raw="$2" name="$3" kind="${4:-any}"
  local root_real local_root evidence_root path_real
  root_real="$(path_realpath "$root")"
  local_root="$root_real/data/local"
  evidence_root="$root_real/docs/evidence"

  if [ -z "$raw" ]; then
    echo "$name: refusing an empty --data" >&2
    return 2
  fi
  case "$raw" in
    /*) path_real="$(path_realpath "$raw")" ;;
    *) path_real="$(path_realpath "$root_real/$raw")" ;;
  esac

  # Named official locations are refused in every mode (docs/evidence/<sub> is
  # allowed through the evidence mode below, but docs/evidence itself is not).
  case "$path_real" in
    "/"|"$root_real"|"$root_real/data"|"$root_real/data/questions"|"$root_real/data/records"|"$root_real/docs"|"$root_real/docs/evidence")
      echo "$name: refusing --data $raw (resolves to the official path $path_real)" >&2
      return 2
      ;;
  esac

  case "$kind" in
    local)
      case "$path_real" in
        "$local_root"/?*) echo "$path_real"; return 0 ;;
      esac
      echo "$name: --data must live under $local_root (got $path_real)" >&2
      return 2
      ;;
    evidence)
      case "$path_real" in
        "$evidence_root"/?*) echo "$path_real"; return 0 ;;
      esac
      echo "$name: --data must live under $evidence_root (got $path_real)" >&2
      return 2
      ;;
    *)
      case "$path_real" in
        "$local_root"/?*) echo "$path_real"; return 0 ;;
        "$evidence_root"/?*) echo "$path_real"; return 0 ;;
      esac
      echo "$name: --data must live under $local_root or $evidence_root (got $path_real)" >&2
      return 2
      ;;
  esac
}

# guard_kind <root> <resolved-path> -> echoes "local" or "evidence"
guard_kind() {
  local root_real="$1" path_real="$2"
  case "$path_real" in
    "$root_real/data/local/"*) echo local ;;
    "$root_real/docs/evidence/"*) echo evidence ;;
    *) echo other ;;
  esac
}

# prepare_data_dir <resolved-path> <kind> <reset 0|1> <script-name>
# Aborts on a non-empty directory unless RESET=1; clears only after the guard.
prepare_data_dir() {
  local path="$1" kind="$2" reset="$3" name="$4"
  if [ -e "$path" ] && [ -n "$(ls -A "$path" 2>/dev/null)" ]; then
    if [ "$reset" != "1" ]; then
      local flag="--reset"
      [ "$kind" = "evidence" ] && flag="--reset-evidence"
      echo "$name: refusing to reuse non-empty $path; pass $flag to clear it or choose another --data" >&2
      return 2
    fi
    rm -rf "$path" || return 1
  fi
  mkdir -p "$path/questions" || return 1
}
