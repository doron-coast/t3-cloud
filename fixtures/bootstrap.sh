set -eu
[ "${CLAUDE_CODE_REMOTE:-}" = true ] || exit 0
cd "$CLAUDE_PROJECT_DIR"
mkdir -p repos
for name in instructions client service; do
 if [ ! -d "repos/$name/.git" ]; then
  git clone -q "$name.bundle" "repos/$name"
 fi
 test "$(git -C "repos/$name" rev-parse HEAD)" = "$(git bundle list-heads "$name.bundle" HEAD|cut -d' ' -f1)"
done
echo ready >repos/ready
