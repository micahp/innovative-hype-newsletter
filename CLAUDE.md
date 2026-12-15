# Rules for agents working in this repo

- **No AI attribution, ever.** Commits, commit messages, PR titles, PR bodies and
  PR/issue comments carry no Claude or Anthropic author or committer, no
  `Co-Authored-By` trailer, no "Generated with/by" line and no Claude Code link.
  Commit as `micahp <micahgp@gmail.com>`. Check `git log --format='%an %ae %cn %ce%n%B'`
  and the PR text before pushing. `.claude/settings.json` turns Claude Code's own
  attribution off; this line covers every other tool.
- Read `README.md` and the newest `docs/CONTEXT-*.md` before changing anything,
  and load `.claude/skills/fail-loudly/` before touching any pipeline input.
