# Security

## What AlgoFlight does on your machine

It compiles and **runs the programs you point it at**: solutions, generators, scorers,
checkers. That is its job, and it means:

- **AlgoFlight is not a sandbox.** Code under test runs as you. It gets a reduced
  environment (an allow-list of variables, so tokens exported in your shell are not passed
  on), a scratch working directory and a time limit. It can still read your files and use
  the network. Do not evaluate code you do not trust outside a container or virtual machine.
- Git worktrees isolate edits, not privileges. They are not a security boundary either.
- `build` and `cmd` entries in `algoflight.toml` are executed. Treat a project file from a
  stranger like a Makefile from a stranger.

## The dashboard

`algoflight dashboard` binds to 127.0.0.1 only, serves GET requests only, executes nothing,
writes nothing, and refuses requests whose `Host` header is not local. It has no
authentication because it is not meant to be reachable from another machine. Do not put it
behind a reverse proxy.

## Data

AlgoFlight makes no network connections. Experiment records contain source hashes, compiler
and machine descriptions, and your hypothesis text; they do not contain your hostname,
username or home path. Source snapshots are stored locally in `.algoflight/objects/`.
Capsules omit source unless you pass `--include-source` and are scrubbed for local paths,
but **read a capsule before you share it**: your hypothesis text and scores are in it.

## Reporting a vulnerability

Please report privately, not in a public issue: use **Security → Report a vulnerability**
on the [repository page](https://github.com/DataAthleteChamp/algoflight/security/advisories/new) (GitHub private vulnerability
reporting). Include the version (`algoflight --version`), your platform, and steps to
reproduce. Good-faith reports are welcome and will be credited if you wish.

In scope: anything that lets a web page or another local user read or change data through
the dashboard; environment or path leakage into candidates or capsules beyond what is
documented; record or journal handling that defeats the integrity checks without write
access to the store.
