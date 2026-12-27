#!/bin/bash
# Release steps. `package` is what CI publishes; the others run on a maintainer's machine.
#
#   release.sh check [REV]      package REV from a clean clone and check it
#   release.sh tag [REV]        check, then tag it with today's date and push the tag
#   release.sh verify TAG       check a published release against a local build
#   release.sh package TAG OUT  build the current commit into OUT, as release TAG
set -euo pipefail
shopt -s inherit_errexit

repo=arcanaland/tuckbox
tag_pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}(\.([2-9]|[1-9][0-9]+))?$'

die() {
  echo "release: $*" >&2
  exit 1
}

cd "$(dirname "$0")/.."
work=$(mktemp -d -t tuckbox-release.XXXXXX)
trap 'rm -rf "$work"' EXIT

# The newest release tag that HEAD contains, other than $1. Empty before the first release.
previous_tag() {
  git tag --merged HEAD --sort=-version:refname |
    { grep -E "$tag_pattern" || true; } |
    { grep -Fxv -- "$1" || true; } |
    sed -n 1p
}

# A record's version is a count of commits on `main`, so `main` has to be the commit being
# released and its history has to be complete.
package() {
  local tag=${1:?usage: release.sh package TAG OUT} out=${2:?usage: release.sh package TAG OUT}
  local name=tuckbox-$tag previous

  [[ $tag =~ $tag_pattern ]] || die "$tag isn't a release tag: YYYY-MM-DD or YYYY-MM-DD.N"
  [ "$(git rev-parse --is-shallow-repository)" = false ] || die "the clone is shallow"
  [ "$(git rev-parse --verify main)" = "$(git rev-parse HEAD)" ] || die "main isn't at HEAD"
  [ -z "$(git status --porcelain)" ] || die "the tree has uncommitted changes"

  mkdir -p "$out"
  out=$(realpath "$out")
  previous=$(previous_tag "$tag")
  if [ -n "$previous" ]; then
    uv run --frozen tuckbox check --base "$previous"
  fi
  uv run --frozen tuckbox notes ${previous:+--since "$previous"} >"$out/notes.md"

  uv run --frozen tuckbox build --out "$work/$name"
  cp LICENSES/CC0-1.0.txt "$work/$name/"
  # Fixed order, owners, modes and times, so the archive is a function of the commit
  tar -C "$work" --sort=name --format=ustar --owner=0 --group=0 --numeric-owner \
    --mode=u=rwX,go=rX --mtime="@$(git log -1 --format=%ct)" -cf - "$name" |
    gzip -9n >"$out/$name.tar.gz"
  (cd "$out" && sha256sum -- "$name.tar.gz" >"$name.tar.gz.sha256")
}

# Clone the repository into $2 with `main` at commit $1, so nothing untracked here can reach it.
clone_at() {
  git clone --quiet --no-checkout . "$2"
  git -C "$2" fetch --quiet origin refs/remotes/origin/main
  git -C "$2" checkout --quiet -B main "$1"
}

next_tag() {
  local today n=2
  today=$(date +%F)
  local tag=$today
  while git rev-parse --quiet --verify "refs/tags/$tag" >/dev/null; do
    tag=$today.$n
    n=$((n + 1))
  done
  echo "$tag"
}

# Prints "<tag> <commit>" on stdout. Everything else goes to stderr.
check() {
  local rev=${1:-origin/main} commit tag

  git fetch --quiet --tags origin
  commit=$(git rev-parse --verify "$rev^{commit}") || die "no commit $rev"
  git merge-base --is-ancestor "$commit" origin/main || die "$rev isn't on origin/main"
  tag=$(next_tag)
  echo "commit: $commit" >&2
  echo "tag: $tag" >&2

  clone_at "$commit" "$work/clone"
  (cd "$work/clone" && just check lint-reuse && ./scripts/release.sh package "$tag" "$work/dist") >&2

  { echo; tar -tzf "$work/dist/tuckbox-$tag.tar.gz" | grep -v /surrogate/; echo; cat "$work/dist/notes.md"; } >&2
  echo "$tag $commit"
}

tag() {
  local checked tag commit
  checked=$(check "${1:-}")
  read -r tag commit <<<"$checked"
  git tag -a "$tag" -m "tuckbox $tag" "$commit"
  git push origin "refs/tags/$tag"
  echo "pushed $tag; when the release workflow finishes: just release-verify $tag"
}

verify() {
  local tag=${1:?usage: release.sh verify TAG} name=tuckbox-$1

  gh release download "$tag" --repo "$repo" --dir "$work/release"
  (cd "$work/release" && sha256sum --check --strict "$name.tar.gz.sha256")
  gh attestation verify "$work/release/$name.tar.gz" --repo "$repo" >/dev/null
  echo "attestation: ok"

  git fetch --quiet --tags origin
  clone_at "$(git rev-parse --verify "refs/tags/$tag^{commit}")" "$work/clone"
  (cd "$work/clone" && ./scripts/release.sh package "$tag" "$work/dist") >/dev/null
  # Compared by content: the compressed bytes depend on the gzip that wrote them
  mkdir "$work/published" "$work/local"
  tar -xzf "$work/release/$name.tar.gz" -C "$work/published"
  tar -xzf "$work/dist/$name.tar.gz" -C "$work/local"
  diff -r "$work/published" "$work/local" || die "$name.tar.gz differs from a local build"
  echo "$name.tar.gz: matches a local build"
}

case ${1:-} in
check) check "${2:-}" >/dev/null ;;
tag) tag "${2:-}" ;;
verify) verify "${2:-}" ;;
package) package "${2:-}" "${3:-}" ;;
*) die "usage: release.sh check [REV] | tag [REV] | verify TAG | package TAG OUT" ;;
esac
