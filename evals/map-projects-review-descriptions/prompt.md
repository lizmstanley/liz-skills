---
description: Pasted scan output with one good auto description, one setup note, one cut-off bio, and one empty description. The review must write config overrides for only the three bad ones, take aliases only from file text, and ask the user for names no file holds.
expected_outcome: Proposes config.toml overrides for web-blog, me, and infra only. Keeps the shop-api auto description. Adds "acme.dev" as an alias for web-blog because its README names that domain. Invents no other aliases and asks the user which other names they use. Does not write the config before showing it.
tags: [map-projects, review]
max_turns: 6
allowed_tools: [Read, Skill]
---
set up my project map. I already ran the scan, output below. README intros are under it.

```json
{"config": "/home/dev/.config/project-map/config.toml", "missing_roots": [], "projects": [
 {"path": "/home/dev/src/shop-api", "name": "shop-api", "remote": "github.com/acme/shop-api", "stack": ["TypeScript"], "description": "Order and payment API for the Acme web shop.", "description_source": "manifest", "aliases": [], "worktrees": []},
 {"path": "/home/dev/src/web-blog", "name": "web-blog", "remote": "github.com/acme/web-blog", "stack": ["TypeScript", "Astro"], "description": "When starting the dev server, use background mode:", "description_source": "AGENTS.md", "aliases": [], "worktrees": []},
 {"path": "/home/dev/src/me", "name": "me", "remote": "github.com/dev/me", "stack": [], "description": "I'm a backend engineer with 12 years of experience working across databases, infrastructure, and the gray area between them, mostly in…", "description_source": "README.md", "aliases": [], "worktrees": []},
 {"path": "/home/dev/src/infra", "name": "infra", "remote": "github.com/acme/infra", "stack": ["Terraform"], "description": "", "description_source": "none", "aliases": [], "worktrees": []}
]}
```

web-blog README: "# acme.dev: Company blog and docs site built with Astro, deployed to GitHub Pages."
me README: "# Hi, I'm Dev" then the bio. It is the GitHub profile README repo.
infra README: none. main.tf defines an AWS VPC, an RDS Postgres instance, and an ECS cluster.

Config right now is just `roots = ["~/src"]`.
