#!/usr/bin/env bash
# generate-image.sh: text-to-image and image editing through Kie.ai (Nano Banana 2 / Nano Banana Pro).
# Part of the image-gen skill; the API it calls is described in ../references/api.md.
#
# DRY RUN BY DEFAULT: validates everything, prints each request and the estimated cost, sends nothing.
# Add --apply to create the tasks and spend credits.
#
#   generate-image.sh [options] "prompt"             one image
#   generate-image.sh [options] --batch FILE.json    every entry of a manifest (format in references/api.md)
#   generate-image.sh --upload FILE                  host a local image on Kie (free, deleted after 24 h)
#                                                    and print its URL, for use with --ref
# Options
#   --model M    nano-banana-2 (default) | nano-banana-pro
#   --ratio R    aspect ratio: 16:9 (default), 9:16, 1:1, 4:5, 21:9 ... or auto (edits: keeps the input's shape)
#   --res R      1K | 2K (default) | 4K
#   --format F   jpg (default) | png
#   --ref URL    input/reference image URL; repeat for more (nano-banana-2: max 10, nano-banana-pro: max 8)
#   --name NAME  output file stem, letters/digits/._- only (default image_<time>)
#   --out DIR    output folder (default $OUTPUT_DIR, else ./generated_images/<timestamp>)
#   --apply      actually call the API
#
# Writes <out>/<name>.<format> plus <name>.request.json (the exact request and task id).
# Exit code 1 if anything failed; the summary line says how many.
# Needs bash, curl, jq and KIE_API_KEY (get one at https://kie.ai/api-key): exported, or a
# KIE_API_KEY=... line in ./.env, which is the only line of that file this script reads.
set -euo pipefail

# ---- limits and retries live here, not in the prompt ----------------------------------------------
API="${KIE_API_BASE:-https://api.kie.ai/api/v1}"  # override only to test against a local mock
UPLOAD_API="https://kieai.redpandaai.co/api/file-stream-upload"
CREATE_GAP_S=0.6     # pause between createTask calls: at most ~17 per 10 s, under Kie's 20 per 10 s
CREATE_TRIES=3       # createTask retries only on body code 429 or 500; backoff 5 s, 10 s
POLL_EVERY_S=3
POLL_MAX=60          # 60 x 3 s = 3 min per task once polling starts
MAX_PER_RUN=40       # hard cap on images per invocation (40 x $0.12 = $4.80 worst case)
MAX_PROMPT=20000     # both models
MAX_REFS_NB2=10
MAX_REFS_PRO=8

die() { echo "ERROR: $*" >&2; exit 1; }

price_cents() {  # model res -> cents per image (https://kie.ai/pricing)
  case "$1:$2" in
    nano-banana-2:1K) echo 4 ;; nano-banana-2:2K) echo 6 ;; nano-banana-2:4K) echo 9 ;;
    nano-banana-pro:1K | nano-banana-pro:2K) echo 9 ;; nano-banana-pro:4K) echo 12 ;;
    *) echo 0 ;;
  esac
}

valid_ratio() {  # model ratio
  case " 1:1 2:3 3:2 3:4 4:3 4:5 5:4 9:16 16:9 21:9 auto " in *" $2 "*) return 0 ;; esac
  if [ "$1" = nano-banana-2 ]; then
    case " 1:4 4:1 1:8 8:1 " in *" $2 "*) return 0 ;; esac
  fi
  return 1
}

body_code() { jq -r '.code // -1' <<<"$1" 2>/dev/null || echo -1; }
body_msg() { jq -r '.msg // ""' <<<"$1" 2>/dev/null || true; }

if [ -z "${KIE_API_KEY:-}" ] && [ -f .env ]; then  # read just this one key; never source .env
  KIE_API_KEY=$(sed -n 's/^[[:space:]]*\(export[[:space:]]\{1,\}\)\{0,1\}KIE_API_KEY=//p' .env | tail -n 1 \
    | tr -d '\r' | sed "s/^[\"']//; s/[\"'][[:space:]]*\$//")
fi

require_key() {
  [ -n "${KIE_API_KEY:-}" ] || die "KIE_API_KEY not found: export it, or add a KIE_API_KEY=... line to ./.env
  (get a key at https://kie.ai/api-key)"
}

command -v curl >/dev/null || die "curl not found"
command -v jq >/dev/null || die "jq not found"

# ---- arguments --------------------------------------------------------------------------------------
MODEL=nano-banana-2 RATIO=16:9 RES=2K FMT=jpg NAME="" OUT="" BATCH="" UPLOAD="" PROMPT="" APPLY=0
REFS='[]'
while [ $# -gt 0 ]; do
  case "$1" in
    --model) MODEL=${2:?--model needs a value}; shift 2 ;;
    --ratio) RATIO=${2:?--ratio needs a value}; shift 2 ;;
    --res) RES=${2:?--res needs a value}; shift 2 ;;
    --format) FMT=${2:?--format needs a value}; shift 2 ;;
    --ref) REFS=$(jq -c --arg u "${2:?--ref needs a URL}" '. + [$u]' <<<"$REFS"); shift 2 ;;
    --name) NAME=${2:?--name needs a value}; shift 2 ;;
    --out) OUT=${2:?--out needs a folder}; shift 2 ;;
    --batch) BATCH=${2:?--batch needs a manifest file}; shift 2 ;;
    --upload) UPLOAD=${2:?--upload needs a file}; shift 2 ;;
    --apply) APPLY=1; shift ;;
    -h | --help) sed -n '2,25p' "$0"; exit 0 ;;
    -*) die "unknown option $1 (see --help)" ;;
    *) [ -z "$PROMPT" ] || die "more than one prompt given; quote the prompt"; PROMPT=$1; shift ;;
  esac
done

# ---- --upload: host a local file so it can be passed as --ref -------------------------------------
if [ -n "$UPLOAD" ]; then
  [ -f "$UPLOAD" ] || die "no such file: $UPLOAD"
  require_key
  resp=$(curl -sS --max-time 120 -X POST "$UPLOAD_API" -H "Authorization: Bearer $KIE_API_KEY" \
    -F "file=@$UPLOAD" --form-string "uploadPath=image-gen") || die "upload failed (network); nothing was stored"
  code=$(body_code "$resp")
  [ "$code" = 200 ] || die "upload failed: code $code $(body_msg "$resp")"
  url=$(jq -r '.data.downloadUrl // empty' <<<"$resp")
  [ -n "$url" ] || die "upload returned code 200 but no downloadUrl: $resp"
  echo "$url"
  exit 0
fi

# ---- build the item list (one JSON object per line) ------------------------------------------------
if [ -n "$BATCH" ]; then
  [ -z "$PROMPT" ] || die "give either a prompt or --batch, not both"
  [ -f "$BATCH" ] || die "no such manifest: $BATCH"
  ITEMS=$(jq -c --arg m "$MODEL" --arg r "$RATIO" --arg s "$RES" --arg f "$FMT" '
    .images[] | {name: (.name // ""), prompt: (.prompt // ""), model: (.model // $m),
      aspect_ratio: (.aspect_ratio // $r), resolution: (.resolution // $s),
      output_format: (.output_format // $f), image_input: (.reference_images // .image_input // [])}' "$BATCH") \
    || die "cannot read $BATCH as {\"images\": [...]}"
else
  [ -n "$PROMPT" ] || die "no prompt given (see --help)"
  ITEMS=$(jq -cn --arg n "${NAME:-image_$(date +%H%M%S)}" --arg p "$PROMPT" --arg m "$MODEL" --arg r "$RATIO" \
    --arg s "$RES" --arg f "$FMT" --argjson refs "$REFS" \
    '{name: $n, prompt: $p, model: $m, aspect_ratio: $r, resolution: $s, output_format: $f, image_input: $refs}')
fi
[ -n "$ITEMS" ] || die "nothing to generate"
COUNT=$(wc -l <<<"$ITEMS" | tr -d ' ')
[ "$COUNT" -le "$MAX_PER_RUN" ] || die "$COUNT images requested; the cap is $MAX_PER_RUN per run. Split the manifest."
OUT=${OUT:-${OUTPUT_DIR:-./generated_images/$(date +%Y%m%d_%H%M%S)}}

# ---- validate every item before spending anything --------------------------------------------------
ERRORS="" TOTAL_CENTS=0
dupes=$(jq -rs 'group_by(.name) | map(select(length > 1) | .[0].name) | join(", ")' <<<"$ITEMS")
[ -z "$dupes" ] || ERRORS+="  duplicate names: $dupes"$'\n'
while IFS= read -r item; do
  name=$(jq -r .name <<<"$item") model=$(jq -r .model <<<"$item") ratio=$(jq -r .aspect_ratio <<<"$item")
  res=$(jq -r .resolution <<<"$item") fmt=$(jq -r .output_format <<<"$item")
  plen=$(jq -r '.prompt | length' <<<"$item") nrefs=$(jq -r '.image_input | length' <<<"$item")
  e=""
  [[ "$name" =~ ^[A-Za-z0-9._-]+$ ]] || e+=" name '$name' must be letters, digits, . _ - only;"
  case "$model" in nano-banana-2) maxrefs=$MAX_REFS_NB2 ;; nano-banana-pro) maxrefs=$MAX_REFS_PRO ;;
    *) maxrefs=0; e+=" model '$model' is not nano-banana-2 or nano-banana-pro;" ;; esac
  case "$res" in 1K | 2K | 4K) ;; *) e+=" resolution '$res' is not 1K, 2K or 4K;" ;; esac
  case "$fmt" in jpg | png) ;; *) e+=" format '$fmt' is not jpg or png;" ;; esac
  valid_ratio "$model" "$ratio" || e+=" aspect ratio '$ratio' is not accepted by $model;"
  [ "$plen" -gt 0 ] || e+=" empty prompt;"
  [ "$plen" -le "$MAX_PROMPT" ] || e+=" prompt is $plen chars, max $MAX_PROMPT;"
  [ "$nrefs" -le "$maxrefs" ] || e+=" $nrefs input images, $model takes at most $maxrefs;"
  jq -e '.image_input | all(test("^https?://"))' <<<"$item" >/dev/null \
    || e+=" every input image must be an http(s) URL (host local files with --upload first);"
  [ ! -e "$OUT/$name.$fmt" ] || e+=" $OUT/$name.$fmt already exists;"
  [ -z "$e" ] || ERRORS+="  $name:$e"$'\n'
  TOTAL_CENTS=$((TOTAL_CENTS + $(price_cents "$model" "$res")))
done <<<"$ITEMS"
[ -z "$ERRORS" ] || die "nothing sent; fix these first:"$'\n'"$ERRORS"
COST=$(printf '$%d.%02d' $((TOTAL_CENTS / 100)) $((TOTAL_CENTS % 100)))

payload_of() { jq -c '{model, input: {prompt, image_input, aspect_ratio, resolution, output_format}}' <<<"$1"; }

if [ "$APPLY" -ne 1 ]; then
  echo "DRY RUN: $COUNT image(s), estimated $COST at Kie list prices (https://kie.ai/pricing). Nothing sent."
  echo "Output folder would be: $OUT"
  while IFS= read -r item; do
    echo "--- $(jq -r .name <<<"$item")"
    payload_of "$item" | jq .
  done <<<"$ITEMS"
  [ -n "${KIE_API_KEY:-}" ] || echo "note: no KIE_API_KEY (environment or ./.env); --apply will stop until there is one."
  echo "Re-run with --apply to generate."
  exit 0
fi

require_key
mkdir -p "$OUT"
echo "Generating $COUNT image(s), estimated $COST, into $OUT"

# ---- phase 1: create every task (rate-limited) -----------------------------------------------------
create_task() {  # payload -> prints taskId; returns 1 on failure
  local resp code try=1
  while :; do
    if ! resp=$(curl -sS --max-time 60 -X POST "$API/jobs/createTask" -H "Authorization: Bearer $KIE_API_KEY" \
      -H "Content-Type: application/json" -d "$1"); then
      echo "  createTask: network error; the task may or may not exist, check https://kie.ai/logs before retrying" >&2
      return 1
    fi
    code=$(body_code "$resp")  # Kie answers HTTP 200 even on errors; the body code is what counts
    if [ "$code" = 200 ]; then
      jq -r '.data.taskId // empty' <<<"$resp"
      return 0
    fi
    case "$code" in
      429 | 500)
        if [ "$try" -lt "$CREATE_TRIES" ]; then
          echo "  createTask: code $code, retrying in $((5 * try)) s" >&2
          sleep $((5 * try)); try=$((try + 1)); continue
        fi ;;
      401) echo "  createTask: 401, KIE_API_KEY is invalid" >&2; return 1 ;;
      402) echo "  createTask: 402, not enough credits; top up at https://kie.ai/pricing" >&2; return 1 ;;
    esac
    echo "  createTask: code $code $(body_msg "$resp")" >&2
    return 1
  done
}

TASKS="" FAILED=0 SAVED=0 first=1
while IFS= read -r item; do
  [ "$first" -eq 1 ] || sleep "$CREATE_GAP_S"
  first=0
  name=$(jq -r .name <<<"$item")
  payload=$(payload_of "$item")
  if id=$(create_task "$payload") && [ -n "$id" ]; then
    echo "  $name: task $id"
    jq --arg id "$id" '. + {taskId: $id}' <<<"$payload" >"$OUT/$name.request.json"
    TASKS+="$name"$'\t'"$(jq -r .output_format <<<"$item")"$'\t'"$id"$'\n'
  else
    echo "  $name: FAILED to create task" >&2
    FAILED=$((FAILED + 1))
  fi
done <<<"$ITEMS"

# ---- phase 2: poll each task, download at once -----------------------------------------------------
poll_task() {  # taskId -> prints result URLs one per line; returns 1 on failure
  local id=$1 i resp code state last=""
  for ((i = 1; i <= POLL_MAX; i++)); do
    sleep "$POLL_EVERY_S"
    resp=$(curl -sS --max-time 30 -G "$API/jobs/recordInfo" --data-urlencode "taskId=$id" \
      -H "Authorization: Bearer $KIE_API_KEY") || continue  # network blip: try again next tick
    code=$(body_code "$resp")
    case "$code" in
      200) ;;
      429 | -1) continue ;;
      *) echo "  task $id: code $code $(body_msg "$resp")" >&2; return 1 ;;
    esac
    state=$(jq -r '.data.state // ""' <<<"$resp")
    case "$state" in
      success)
        jq -re '.data.resultJson | fromjson | .resultUrls[]' <<<"$resp" && return 0
        echo "  task $id: success but no resultUrls in $resp" >&2; return 1 ;;
      fail)
        echo "  task $id failed: $(jq -r '"\(.data.failCode // "") \(.data.failMsg // "")"' <<<"$resp")" >&2
        return 1 ;;
      *) [ "$state" = "$last" ] || echo "  task $id: ${state:-unknown}" >&2; last=$state ;;
    esac
  done
  echo "  task $id: no result after $((POLL_MAX * POLL_EVERY_S)) s; it may still finish, see https://kie.ai/logs" >&2
  return 1
}

while IFS=$'\t' read -r name fmt id; do
  [ -n "$id" ] || continue
  if ! urls=$(poll_task "$id"); then
    FAILED=$((FAILED + 1)); continue
  fi
  n=0
  while IFS= read -r url; do
    n=$((n + 1))
    if [ "$n" -eq 1 ]; then dest="$OUT/$name.$fmt"; else dest="$OUT/${name}_$n.$fmt"; fi
    if curl -fsS --max-time 120 -o "$dest" "$url" && [ -s "$dest" ]; then
      echo "Saved: $dest"; SAVED=$((SAVED + 1))
    else
      echo "  $name: download failed for $url (Kie keeps results 14 days; retry the download)" >&2
      FAILED=$((FAILED + 1))
    fi
  done <<<"$urls"
done <<<"$TASKS"

echo "Done: $SAVED saved, $FAILED failed, in $OUT"
[ "$FAILED" -eq 0 ]
