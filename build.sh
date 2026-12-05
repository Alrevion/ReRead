#!/bin/zsh
# ./build.sh               build ReRead.app (WordCraft + patch.py), test, install, turn on automatic updates
# ./build.sh update [tag]  move to the latest WordCraft release; the installed app stays if anything fails
# ./build.sh auto [tag]    the same, run daily by launchd from a copy of these files: silent unless it fails
# ./build.sh check         logic test and a full round in a window of the installed app
set -euo pipefail
cd "$0:A:h"
export PATH="$HOME/.cargo/bin:$HOME/.local/bin:/opt/homebrew/bin:$PATH" LANG=en_US.UTF-8

APP="$HOME/Applications/ReRead.app"
LIB=${REREAD_LIB:-"$HOME/Library/Application Support/ReRead"}
CACHE="$HOME/Library/Caches/ReRead"   # source, translations and build output: safe to delete
SRC="$CACHE/wordcraft"
I18N="$CACHE/craft-i18n"
NEW="$CACHE/stage/ReRead.app"
LOG="$LIB/update.log"
REPORT="$LIB/update-error.txt"
AGENT=com.alrevion.reread.update
MODE=${1:-install}

if [[ $MODE == check ]]; then
  exec /usr/bin/python3 -B test_reread.py live
fi

mkdir -p "$LIB" "$CACHE"
# the newer of what these files pin and what is installed, so a rebuild never goes back a version
TAG=$({ cat UPSTREAM; cat "$LIB/installed" 2>/dev/null || true; } | sort -V | tail -1)
OLD=$TAG
STEP=check

# automatic runs show a failure as a dialog with a button that copies the report
fail_dialog() {
  {
    echo "ReRead: автообновление не удалось"
    echo "Версия: $OLD -> $TAG, этап: $STEP, $(date '+%F %T')"
    echo "Проект: $(cat PROJECT 2>/dev/null || pwd)   журнал: $LOG"
    echo
    tail -n 80 "$LOG"
  } > "$REPORT"
  local button=$(osascript - "$TAG" <<'OSA'
on run argv
  return button returned of (display dialog "Не получилось обновить ReRead (" & item 1 of argv & "). Прежняя версия осталась и работает. Скопируйте ошибку и вставьте её Claude." with title "ReRead" buttons {"Закрыть", "Скопировать ошибку"} default button 2 with icon caution)
end run
OSA
)
  if [[ $button == "Скопировать ошибку" ]]; then pbcopy < "$REPORT"; fi
}

finish() {
  local code=$?
  # only this run's lock: an install hands it to the agent, which may hold it by now
  if [[ "$(cat "$CACHE/lock/pid" 2>/dev/null)" == "$$" ]]; then rm -rf "$CACHE/lock"; fi
  if (( code != 0 )) && [[ $MODE == auto ]]; then
    # a release that does not build is not retried every day; a failed download is
    [[ $STEP == (check|download) ]] || echo "$TAG" > "$LIB/failed"
    fail_dialog
  fi
}

# one run at a time
if ! mkdir "$CACHE/lock" 2>/dev/null; then
  if kill -0 "$(cat "$CACHE/lock/pid" 2>/dev/null)" 2>/dev/null; then
    echo "another build of ReRead is running"; [[ $MODE == auto ]] && exit 0 || exit 1
  fi
  rm -rf "$CACHE/lock"; mkdir "$CACHE/lock"
fi
echo $$ > "$CACHE/lock/pid"
[[ $MODE == auto ]] && exec > "$LOG" 2>&1
trap finish EXIT

if [[ $MODE == (update|auto) ]]; then
  if [[ -n "${2:-}" ]]; then
    TAG=$2
  else
    if ! JSON=$(curl -fsSL --max-time 60 https://api.github.com/repos/storytold/wordcraft/releases/latest); then
      # offline is not an error, two weeks without an answer is
      [[ $MODE == auto && -z $(find "$LIB/last-check" -mtime +14 2>/dev/null) ]] && exit 0
      echo "cannot ask GitHub for the latest release"; exit 1
    fi
    TAG=$(print -r -- "$JSON" | /usr/bin/python3 -c 'import json,sys;print(json.load(sys.stdin)["tag_name"])')
    touch "$LIB/last-check"
    if [[ $TAG == $OLD ]]; then echo "Already on $TAG, the latest release"; exit 0; fi
    if [[ $MODE == auto && $TAG == "$(cat "$LIB/failed" 2>/dev/null)" ]]; then echo "$TAG failed before"; exit 0; fi
  fi
  echo "Updating $OLD -> $TAG"
fi
STEP=release   # a tag that is not a release is not tried again every day
[[ "$TAG" =~ '^v[0-9]+\.[0-9]+\.[0-9]+$' ]] || { echo "not a release tag: $TAG"; exit 1; }

STEP=download
[[ -d "$SRC/.git" ]] || git clone -q --depth 1 --branch "$TAG" https://github.com/storytold/wordcraft "$SRC"
git -C "$SRC" rev-parse -q --verify "refs/tags/$TAG" >/dev/null || git -C "$SRC" fetch -q --depth 1 origin "refs/tags/${TAG}:refs/tags/${TAG}"   # braces: zsh reads $TAG:r as a modifier
git -C "$SRC" checkout -qf "refs/tags/$TAG"
# translations and dictionaries, pinned by the release itself
REV=$(<"$SRC/craft-i18n.rev")
[[ -d "$I18N/.git" ]] || { git init -q "$I18N"; git -C "$I18N" remote add origin https://github.com/storytold/craft-i18n; }
git -C "$I18N" cat-file -e "$REV" 2>/dev/null || git -C "$I18N" fetch -q --depth 1 origin "$REV"
git -C "$I18N" checkout -qf "$REV"
(cd "$SRC" && cargo fetch -q --locked)

STEP=patch
rm -rf "$CACHE/stage"
mkdir -p "$NEW/Contents/MacOS" "$NEW/Contents/Resources"
swift icon.swift "$CACHE/stage/icon.png"
/usr/bin/python3 -B patch.py "$SRC" "$CACHE/stage/icon.png"

STEP=build
(cd "$SRC" && CRAFT_I18N_DIR="$I18N" CARGO_TARGET_DIR="$CACHE/target" nice cargo build --release --locked -p wordcraft)

STEP=bundle
VERSION=${TAG#v}
cp "$CACHE/target/release/wordcraft" "$NEW/Contents/MacOS/ReRead"
cp "$SRC"/{LICENSE-MIT,LICENSE-APACHE,NOTICE,ATTRIBUTION.md} "$NEW/Contents/Resources/"
echo "ReRead is a modified build of WordCraft $VERSION (see patch.py)." > "$NEW/Contents/Resources/MODIFIED.txt"
SET="$CACHE/stage/AppIcon.iconset"
mkdir "$SET"
for n in 16 32 128 256 512; do
  sips -z $n $n "$CACHE/stage/icon.png" --out "$SET/icon_${n}x${n}.png" >/dev/null
  sips -z $((n*2)) $((n*2)) "$CACHE/stage/icon.png" --out "$SET/icon_${n}x${n}@2x.png" >/dev/null
done
iconutil -c icns "$SET" -o "$NEW/Contents/Resources/AppIcon.icns"
PLIST="$NEW/Contents/Info.plist"
sed -e "s/@VERSION@/$VERSION/g" -e "s/@SHORT_VERSION@/$VERSION/g" -e "s/@BUILD_SHA@/reread/g" \
  "$SRC/packaging/macos/Info.plist.in" > "$PLIST"
printf 'APPL????' > "$NEW/Contents/PkgInfo"
for pair in CFBundleName=ReRead CFBundleDisplayName=ReRead CFBundleExecutable=ReRead \
  CFBundleIdentifier=com.alrevion.reread CFBundleIconFile=AppIcon; do
  plutil -replace "${pair%%=*}" -string "${pair#*=}" "$PLIST"
done
# every launch opens the localhost control channel the MCP server talks to
plutil -replace LSEnvironment -json '{"WORDCRAFT_CONTROL_PORT":"7981"}' "$PLIST"
xattr -cr "$NEW"
codesign --force --sign "Apple Development" "$NEW" 2>/dev/null || codesign --force --sign - "$NEW"

# nothing is installed unless the new build passes a real round
STEP=test
export REREAD_QUIET=1   # the test window never comes to the front
REREAD_APP="$NEW" /usr/bin/python3 -B test_reread.py live

STEP=install
RUNNING="$APP/Contents/MacOS/ReRead"
if [[ $MODE == auto ]]; then
  # never close the owner's window: wait until they do
  if pgrep -f "$RUNNING" >/dev/null; then
    osascript -e "display notification \"Закройте ReRead, и обновление $TAG установится\" with title \"ReRead\""
    while pgrep -f "$RUNNING" >/dev/null; do sleep 60; done
  fi
elif pgrep -f "$RUNNING" >/dev/null; then
  # ReRead refuses to quit while anything is unsaved (a document, a comment being typed)
  /usr/bin/python3 -B -c 'import reread as r, sys
try:
    r.call("app.quit")
except Exception as e:
    sys.exit(f"not installed: ReRead did not close ({e}). Save or close ReRead and run again.")'
  for i in {1..20}; do pgrep -f "$RUNNING" >/dev/null || break; sleep 0.5; done
  pgrep -f "$RUNNING" >/dev/null && pkill -f "$RUNNING"
  echo "closed the running ReRead"
fi
mkdir -p "$HOME/Applications" "$HOME/ReRead" "$LIB/build"
rm -rf "$APP.new"
cp -R "$NEW" "$APP.new"
rm -rf "$APP" "$CACHE/stage"
mv "$APP.new" "$APP"
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister -f "$APP"
cp reread.py design.py "$LIB/"
echo "$TAG" > UPSTREAM
echo "$TAG" > "$LIB/installed"
rm -f "$LIB/failed" "$REPORT"
# an automatic update says what it installed, so a new WordCraft release is never missed
if [[ $MODE == auto ]]; then
  osascript -e "display notification \"ReRead обновлён: WordCraft $TAG\" with title \"ReRead\"" || true
fi

if [[ $MODE != auto ]]; then
  # automatic updates run from a copy, so they need no access to the project folder
  if [[ $PWD != "$LIB/build" ]]; then
    cp build.sh patch.py compare.rs review_layout.rs icon.swift reread.py design.py test_reread.py UPSTREAM "$LIB/build/"
    pwd > "$LIB/build/PROJECT"
  fi
  PL="$HOME/Library/LaunchAgents/$AGENT.plist"
  plutil -create xml1 "$PL"
  plutil -insert Label -string $AGENT "$PL"
  plutil -insert ProgramArguments -json "[\"/bin/zsh\",\"$LIB/build/build.sh\",\"auto\"]" "$PL"
  plutil -insert RunAtLoad -bool true "$PL"
  plutil -insert StartCalendarInterval -json '{"Hour":13,"Minute":0}' "$PL"
  launchctl bootout "gui/$UID/$AGENT" 2>/dev/null || true
  rm -rf "$CACHE/lock"   # the agent starts at once and takes the lock itself
  launchctl bootstrap "gui/$UID" "$PL"
  claude mcp remove -s user reread >/dev/null 2>&1 || true
  claude mcp add -s user reread -- /usr/bin/python3 -B "$LIB/reread.py" mcp
fi
echo "Ready: $APP ($TAG)"
