#!/usr/bin/env bash
# Publish UserVoice (and its active demo instance) to GitHub + GitHub Pages.
#
# End-to-end flow, idempotent and re-runnable for data refreshes:
#   1. optionally re-fetch reviews   (--fetch)
#   2. lint + production build check (title from --title / VITE_APP_TITLE,
#      defaulting to the product name; the deploy workflow sets the
#      deployed demo instance's title itself)
#   3. commit any working-tree changes (unless --no-commit)
#   4. create the GitHub repo under the org if it does not exist yet
#   5. enable GitHub Pages (Actions source) and allow the target branch
#      to deploy (before pushing, so the first workflow run passes)
#   6. push the branch (triggers the deploy workflow)
#
# Usage:
#   scripts/publish.sh [owner/repo] [--fetch] [--title TITLE] [--no-commit]
#
# Examples:
#   scripts/publish.sh                        # CCAgentOrg/uservoice, no re-fetch
#   scripts/publish.sh --fetch                # refresh public/apps.json, publish
#   scripts/publish.sh CCAgentOrg/uservoice --fetch --title "eRupee Voice"
#
# Env overrides: GH_OWNER (CCAgentOrg), GH_REPO (uservoice),
# TARGET_BRANCH (master), COMMIT_MSG, GH_VISIBILITY (public).

set -euo pipefail

cd "$(dirname "$0")/.."

OWNER="${GH_OWNER:-CCAgentOrg}"
REPO_NAME="${GH_REPO:-uservoice}"
TARGET_BRANCH="${TARGET_BRANCH:-master}"
VISIBILITY="${GH_VISIBILITY:-public}"
COMMIT_MSG="${COMMIT_MSG:-Publish UserVoice dashboard}"
TITLE="${VITE_APP_TITLE:-UserVoice}"
FETCH=0
NO_COMMIT=0

for arg in "$@"; do
  case "$arg" in
    --fetch) FETCH=1 ;;
    --no-commit) NO_COMMIT=1 ;;
    --title) : ;;  # value consumed by the --title pass below
    --title=*) TITLE="${arg#--title=}" ;;
    */*)
      OWNER="${arg%%/*}"; REPO_NAME="${arg#*/}" ;;
    -h|--help)
      sed -n '2,30p' "$0"; exit 0 ;;
    *)
      echo "error: unknown argument: $arg (see --help)" >&2; exit 2 ;;
  esac
done
# --title "Some Title" (space-separated) support:
prev=""
for arg in "$@"; do
  if [ "$prev" = "--title" ]; then TITLE="$arg"; fi
  prev="$arg"
done

FULL="$OWNER/$REPO_NAME"
echo "==> Publishing $FULL (branch: $TARGET_BRANCH, title: $TITLE)"

# --- Preflight -------------------------------------------------------------
for cmd in git gh bun; do
  command -v "$cmd" >/dev/null || { echo "error: $cmd not found in PATH" >&2; exit 1; }
done
gh auth status --hostname github.com >/dev/null

# --- 1. Optional data refresh ---------------------------------------------
if [ "$FETCH" = 1 ]; then
  if [ -f config/instance.json ]; then
    echo "==> Fetching all dashboards (instance mode, all reviews)"
    python3 scripts/fetch_reviews.py --instance config/instance.json --all-reviews
    if [ -n "${GEMINI_API_KEY:-}${OPENROUTER_API_KEY:-}" ]; then
      echo "==> Generating missing per-app AI summaries"
      python3 scripts/generate_summaries.py || echo "warning: summary generation incomplete (apps keep prior summaries where present)"
    fi
  else
    echo "==> Fetching reviews (scripts/fetch_reviews.py, active preset)"
    python3 scripts/fetch_reviews.py
  fi
fi

# --- 2. Verify: lint + build ----------------------------------------------
echo "==> Lint + build check"
bun run lint
VITE_APP_TITLE="$TITLE" bun run build

# --- 3. Commit working-tree changes ----------------------------------------
if [ "$NO_COMMIT" = 0 ] && [ -n "$(git status --porcelain)" ]; then
  echo "==> Committing changes: $COMMIT_MSG"
  git add -A
  git commit -m "$COMMIT_MSG"
else
  echo "==> No changes to commit"
fi

# --- 4. Create repo if needed (no push yet), ensure origin -----------------
# Pages + deployment-branch policy are configured BEFORE the first push
# (step 5): pushing first makes the deploy workflow fail with
# 'Branch "master" is not allowed to deploy to github-pages'.
if gh repo view "$FULL" >/dev/null 2>&1; then
  echo "==> Repo $FULL exists"
else
  echo "==> Creating $FULL ($VISIBILITY) under $OWNER"
  gh repo create "$FULL" --"$VISIBILITY" \
    --description "UserVoice engine — Google Play reviews dashboard (demo instances are presets in config/)"
fi
URL="$(gh repo view "$FULL" --json url --jq .url)"
if git remote get-url origin >/dev/null 2>&1; then
  git remote set-url origin "$URL"
else
  git remote add origin "$URL"
fi

# --- 5. Enable GitHub Pages + allow TARGET_BRANCH to deploy ----------------
if gh api "repos/$FULL/pages" >/dev/null 2>&1; then
  echo "==> GitHub Pages already enabled"
else
  echo "==> Enabling GitHub Pages (build_type: workflow)"
  if ! gh api -X POST "repos/$FULL/pages" -f build_type=workflow >/dev/null 2>&1; then
    echo "   (Pages enable skipped/failed — enable manually: repo Settings → Pages → Source: GitHub Actions)"
  fi
fi
printf '%s' '{"deployment_branch_policy":{"protected_branches":false,"custom_branch_policies":true}}' \
  | gh api --method PUT "repos/$FULL/environments/github-pages" --input - >/dev/null 2>&1 || true
if gh api "repos/$FULL/environments/github-pages/deployment-branch-policies" \
     --jq ".branch_policies[].name" 2>/dev/null | grep -qx "$TARGET_BRANCH"; then
  echo "==> Branch $TARGET_BRANCH already allowed to deploy to github-pages"
else
  echo "==> Allowing branch $TARGET_BRANCH to deploy to github-pages"
  gh api --method POST "repos/$FULL/environments/github-pages/deployment-branch-policies" \
    -f name="$TARGET_BRANCH" >/dev/null 2>&1 || true
fi

# --- 6. Push (this triggers the deploy workflow) ---------------------------
echo "==> Pushing HEAD:$TARGET_BRANCH"
git push -u origin "HEAD:$TARGET_BRANCH"

# --- Summary ----------------------------------------------------------------
REPO_URL="$(gh repo view "$FULL" --json url --jq .url)"
echo ""
echo "Published:"
echo "  Repo:  $REPO_URL"
PAGES_URL="$(gh api "repos/$FULL/pages" --jq .html_url 2>/dev/null || true)"
if [ -n "${PAGES_URL:-}" ]; then
  echo "  Pages: $PAGES_URL"
fi
echo "  Deploy: check with  gh run list -R $FULL --limit 1"
echo "          (first Pages build can take a minute after enabling)"
