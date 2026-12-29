<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/uncleforce/worthapr/main/docs/images/header-dark.svg">
    <img src="https://raw.githubusercontent.com/uncleforce/worthapr/main/docs/images/header-light.svg" alt="worthapr" width="480">
  </picture>
</p>

<p align="center">Check if a GitHub issue is worth your time before you write any code.</p>

<p align="center">
  <img src="https://raw.githubusercontent.com/uncleforce/worthapr/main/docs/images/demo.gif" alt="worthapr checks three projects and answers ask first, skip and go" width="820">
</p>

## Why

I kept finding issues I wanted to fix, then finding out someone was already on it, or the project closes your PR if you didn't ask first, or they barely merge anything from outside.

All of that is on GitHub already, it's just spread over five pages. worthapr reads them for you.

## Install

You need Python 3.10 or newer.

```bash
pipx install worthapr
```

Or run it once without installing, if you use [uv](https://docs.astral.sh/uv/):

```bash
uvx worthapr owner/repo#123
```

It needs a GitHub token to read from GitHub. If you use the [GitHub CLI](https://cli.github.com) and you're signed in, it finds it by itself. Otherwise put one in `GITHUB_TOKEN`, it doesn't need any permissions.

## Use

```bash
worthapr https://github.com/owner/repo/issues/123
worthapr owner/repo#123
worthapr owner/repo
```

Add `--json` if you want to use it in a script.

## What it checks

- **Is someone on it?** Assignees, open PRs, labels like "in progress", and comments from the last 30 days like "can you assign this to me" or a maintainer saying "I'm working on it".
- **Do you need an OK first?** Reads the contributing guide and the PR template and shows you the line. If they only take accepted issues it looks for that label too.
- **Do they merge outside PRs?** Looks at the last 6 months, up to 300 closed PRs. The team, bots and PRs people closed themselves don't count.
- **Do they have AI rules?** Tells you if they don't take AI-written work and shows you the line so you can read it yourself.

## The answer

It draws the checks as a branch, and the branch only gets back to main if the answer is GO.

```
  ├─╮                            ├─╮                            ├─╮
  │ ✓  nobody is on it           │ ✓  nobody is on it           │ ✗  sara has an open PR
  │ ✓  no assignment rule        │ !  you need an OK first      │ ✓  no assignment rule
  ├─╯                            │ │                            │ │
  ● GO                           │ ○  ASK FIRST                 │ ✗  SKIP
```

- **GO** nothing in your way, or it tells you if they merge less than half
- **ASK FIRST** leave a comment before you start
- **RISKY** they merge less than 30% of outside PRs
- **NOT SURE** something couldn't be checked, or there's too little to judge
- **SKIP** taken, closed, or they don't take outside PRs

## Good to know

It looks for words, it doesn't understand them. It can miss a rule that's written in an unusual way or lives on another site, so read the guide before a big change.

Some projects close your PR and add the change themselves. Those look worse here than they are.

It only reads from GitHub, it never posts anything.

## Something wrong?

If it gives you a wrong answer, [open an issue](https://github.com/uncleforce/worthapr/issues) with the link you tried. That's the most useful thing you can send.

## License

MIT
