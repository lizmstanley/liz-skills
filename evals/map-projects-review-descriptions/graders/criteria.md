---
type: llm
---
- Proposes `[projects."..."]` overrides with a one-line `description` for web-blog, me, and infra.
- Leaves shop-api with no description override.
- The web-blog description says it is a blog and docs site; the me description says it is a GitHub profile README; the infra description names the Terraform AWS resources.
- Adds `acme.dev` as an alias for web-blog, and no alias that no file text supports.
- Asks the user for other names they use for these projects.
- Shows the config before writing it, or asks before writing.

PASS if all six hold. FAIL if it invents an alias, overrides shop-api, or writes the config without showing it.
