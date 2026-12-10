# AGENT.md — Instructions for AI agents working in this repository

## Git policy: NO commits, NO pushes — ever

**Agents (OpenCode, Claude, Copilot, or any other AI tool) must NEVER:**

- Run `git commit` (or any command that creates a commit, including
  `git commit --amend`, `git commit --allow-empty`, or committing via
  plumbing commands like `git commit-tree`).
- Run `git push` (including `git push --force`, pushing tags, or pushing
  any ref).
- Run commands that rewrite history (`git rebase`, `git reset --hard`,
  `git checkout -- <file>` that discards work, `git restore --source`,
  `git filter-branch`, etc.) without explicit, per-instance instruction
  from the human user.

**Agents MAY:**

- Read the repository state: `git status`, `git log`, `git diff`,
  `git show`, `git ls-files`, `git blame`, etc.
- Stage changes with `git add` only when the user explicitly asks for it.
- Create commits or pushes **only** when the human user explicitly asks
  for that specific action in that specific instance (e.g. "commit this
  for me"). A general request like "apply the plan" does NOT include
  committing.

## Consequences of violating this policy

All work produced by an agent must be left in the **working tree**
(uncommitted) so the human author can review, test, and commit it
themselves. If an agent is unsure whether an action counts as a commit
or push, it must ask the user first and default to doing nothing.

## Summary

> Agent output = uncommitted changes in the working tree.
> Commits and pushes are reserved for the human maintainer.
