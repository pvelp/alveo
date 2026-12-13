#!/usr/bin/env bash
# Run only from trusted main. Read three data files, never run code from the PR.
set -euo pipefail
repo=pvelp/alveo
PR=$(gh api "repos/$repo/pulls?state=open&base=main&head=pvelp:release-please--branches--main" \
  --jq '.[] | select(.user.login=="github-actions[bot]") | .number')
if [[ -z "$PR" ]]; then
  echo "No open release proposal."
  exit 0
fi
[[ $PR =~ ^[0-9]+$ ]]
head=$(gh api "repos/$repo/pulls/$PR")
jq -e --arg repo "$repo" '.base.ref == "main" and .state == "open" and
  .head.repo.full_name == $repo and .user.login == "github-actions[bot]" and
  .head.ref == "release-please--branches--main"' <<<"$head" >/dev/null
branch=$(jq -r .head.ref <<<"$head")
sha=$(jq -r .head.sha <<<"$head")
temp=$(mktemp -d)
for name in .release-please-manifest.json pyproject.toml uv.lock; do
  gh api -H 'Accept: application/vnd.github.raw+json' "repos/$repo/contents/$name?ref=$sha" > "$temp/$name"
done
if [[ $(jq -r '.["."]' .release-please-manifest.json) == 0.0.0 ]]; then
  jq -e '.["."] == "0.1.0-alpha.1"' "$temp/.release-please-manifest.json"
fi
cp "$temp/pyproject.toml" "$temp/old-project"
cp "$temp/uv.lock" "$temp/old-lock"
python3 scripts/core_publication.py normalize --root "$temp"
if cmp -s "$temp/old-project" "$temp/pyproject.toml" && cmp -s "$temp/old-lock" "$temp/uv.lock"; then
  exit 0
fi
# The API rejects the whole update if the branch changed after reading the PR.
jq -n --arg repo "$repo" --arg branch "$branch" --arg sha "$sha" \
  --rawfile project "$temp/pyproject.toml" --rawfile lock "$temp/uv.lock" '
  {query: "mutation($input: CreateCommitOnBranchInput!) { createCommitOnBranch(input:$input) { commit { oid } } }",
   variables: {input: {branch: {repositoryNameWithOwner:$repo,branchName:$branch},
   message:{headline:"chore(release): align PEP 440 metadata and uv lock"},expectedHeadOid:$sha,
   fileChanges:{additions:[{path:"pyproject.toml",contents:($project|@base64)},
                           {path:"uv.lock",contents:($lock|@base64)}]}}}}' |
  gh api graphql --input - --jq '.data.createCommitOnBranch.commit.oid'
