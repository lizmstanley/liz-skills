# Skill evals

Each directory is one case for `claude plugin eval`: a `prompt.md` written the way a user would ask, and `graders/` with deterministic checks (regex, the right skill fired) plus an LLM-judged rubric.

```
claude plugin eval <path to this repo>
claude plugin eval <path to this repo> --tag checkpoint-chat
```

Each case runs in an empty workspace, so prompts inline everything the skill needs. Script tests live in `tests/`: `python3 -m unittest discover -s tests`.
