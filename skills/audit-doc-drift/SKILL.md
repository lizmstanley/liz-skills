---
name: audit-doc-drift
description: Audit a repo's docs and skills for drift - contradictions, stale copies of a rule, broken links and anchors, and pointers to rules that never load. Reports only.
metadata:
  version: "1.0.0"
---

# Audit doc drift

Each rule topic has one owning file. Other files link to it or carry a copy of a short rule, and every copy must say what the owner says. This checks that the invariant holds. It reports; it does not edit.

`<scripts>` below is the `scripts/` folder next to this file.

## 1. The set and the map

- **The set:** the repo's guidance docs and skills (`.claude/skills/*/SKILL.md`, or `skills/*/SKILL.md` in a plugin repo), plus `README.md`, `CONTRIBUTING.md`, agent instruction files, and testing docs. Read each in full; contradictions live in prose, not headings.
- **The ownership map:** a canonical-sources table or banner in the repo. With none, draft one (topic, owner) from what each file covers in most depth, present it as a proposal, and audit against it labeled as such.
- **Copies across repos:** any pair the map lists as a copy (this file, the copy's path). Read both.
- Owners outside the repo (shared skills, external docs) are named, not linked by relative path, and are out of reach unless listed as a copy; say so.

## 2. What counts

Lists, figures, and multi-sentence rationale live only in the owner. A short rule may be copied anywhere, with or without a link.

1. **Contradictions:** two files with incompatible rules (formats, approval counts, an exception in one and none in the other). Quote both.
2. **Ownership violations:** a non-owner carrying the owner's list, figure, or rationale. Editing the owner will leave the copy stale.
3. **Broken links:** a relative link to a file or heading anchor that no longer exists; a relative path to an owner outside the repo.
4. **Map mismatch:** a banner in the docs disagreeing with the map. The shipped banner is taken as intended; report the difference.
5. **Copies that disagree:** a copied rule that now says less, more, or something else than its owner, in the repo or in a listed cross-repo pair. Quote both.
6. **Pointers never loaded:** a skill that says to follow another skill's rule ("per `X`", "follow `X`'s section") where `X` is rarely loaded in the same context, so the rule never reaches the model. Copy the rule in, or make the load explicit.
7. **Prose pointers to moved rules:** text that names a section, step number, or rule ("see section 4", "the retry rule in `X`") that no longer exists or now says something else. The link checker cannot see these.

## 3. Procedure

1. Run `python3 <scripts>/links.py <repo root>`. It checks every relative Markdown link and `#anchor` in tracked `.md` files, using GitHub's heading slugs, and prints `file:line: problem`. Links inside code fences are skipped.
2. Read the set. Per file, note the topics it touches and whether it owns them; non-owners may only link or carry a short copy.
3. Compare any banner with the map. Compare each copy with its owner, newest owner change first: `git log -1 --format=%cs -- <owner>` against the same for the copy. A copy older than its owner's last change is the likeliest to be stale.
4. For each pointer to another skill, run `python3 <scripts>/coload.py <skill> <target>...`. It counts the transcripts on this machine where the skill ran and how many of them also loaded each target. Use the plugin-qualified name (`plugin:skill`) so a same-named skill from another source does not count. Pass `--projects-dir` when transcripts live elsewhere. It reads Claude Code transcripts only; in another agent, skip the count and report each pointer as `load count unknown`. Report every count as `loaded in M of N contexts`; with few contexts, say the count is thin.
5. For each prose pointer to a section or step, open the target and confirm it still says what the pointer claims.

Falsify each finding before raising it. Name the check that would prove it wrong, and run it: the heading really is gone, the copy really differs in meaning and not only in wording, the target really is not loaded some other way. If no such check exists, it is a question. If a finding fails its check, drop it.

When a fix is later made, re-read the whole edited passage for every other part of the same drift (counts, names, sibling sentences), not only the phrase the finding quoted.

## 4. Output

One-line verdict (`No drift found` or `N findings`), then, most actionable first:

- **Contradictions:** both `file:line` quotes, and which is right per the map, or "needs a decision".
- **Ownership violations:** the `file:line` carrying owned detail, its owner, the lines to collapse into a link.
- **Copies that disagree:** both `file:line` quotes, both last-change dates, and which one to change.
- **Pointers never loaded:** `file:line`, the target, `loaded in M of N contexts`, and the rule to copy in.
- **Broken links, prose pointers, and map mismatch:** `file:line` and the fix.

Each finding names its one-line fix. Nothing drifted: one line, stop.
