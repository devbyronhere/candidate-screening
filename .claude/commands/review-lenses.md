---
description: Review a PR with the lens reviewers in .claude/review, verify every finding, then write it up. Posts nothing without asking.
argument-hint: <PR number>
---

# Review a PR through the lenses

Review PR `$ARGUMENTS` with the lens reviewers in [.claude/review/](../review/README.md). Read-only until Byron says yes to posting.

## 1. Read the PR
Run:
```
gh pr view $ARGUMENTS --json title,body,baseRefName,headRefName,files,url
gh pr diff $ARGUMENTS
```
Work out the merge base (`git fetch origin <base> <head>` then `git merge-base origin/<base> origin/<head>`) and review the diff against it, not against the tip of the base branch. If the PR number is missing or `gh` fails, stop and say so.

## 2. Pick the lenses
Read `.claude/review/README.md` and apply its routing table to the changed paths:
- Any change outside `docs/`: always `correctness` and `conventions`.
- Docs-only PR: `conventions` only.
- Add the lenses the table names for each changed path, plus `tests-evals` when `src/` changed and `tests/` and `evals/` didn't.

Say which lenses you picked and why, in one line each, before starting them.

## 3. Run one agent per lens, in parallel
Start all chosen lenses in one message, one subagent each, so they run at the same time. Each one is read-only: Read, Grep, Glob, and Bash for `git` and `gh` read commands only. No edits, no posting, no live evals.

Give each agent this brief, filled in:
> You are the `<lens>` reviewer for PR `<number>` (`<title>`) in this repo. Base `<base>`, head `<head>`, merge base `<sha>`. Read `.claude/review/PROTOCOL.md`, then `.claude/review/lenses/<lens>.md`, then the diff (`git diff <merge-base>...origin/<head>`). Follow the protocol exactly. Return only your findings in the protocol's one-line format, with any `suggestion` blocks. If you find nothing, return nothing.

## 4. Collect and verify
- Merge the findings. Drop duplicates (same line and same defect); keep the clearest wording and note which lenses raised it.
- Verify every remaining finding against the code yourself, or with one verifier agent given the findings and the diff, not your conclusions. For each: open the file, read the callers, confirm the input and the wrong output are real, and confirm the cited rule exists and says what the finding claims.
- Drop anything that doesn't hold up. Downgrade a severity that's overstated. Keep a short list of what was dropped and why.

## 5. Write it up
Use the `/by-ai:review-writeup` skill on the verified findings. Never leave raw findings as the final answer. Include which lenses ran, and the dropped list in one line each.

## 6. Offer to post, never post unasked
End by asking Byron whether to post the verified findings as **one PR review** with inline comments on the cited lines. Show the full text of each comment in the reply so he can approve it as is.

Only after he says yes, post it with one `gh api` call to `repos/{owner}/{repo}/pulls/<number>/reviews` using event `COMMENT`.

Never:
- approve or request changes,
- merge,
- comment on issues,
- post more than the one review he approved.
