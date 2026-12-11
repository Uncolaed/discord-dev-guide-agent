# Corpus coverage check

Corpus: `discord/discord-api-docs` @ `6f72f0333fc7` (2026-12-10), shallow clone.
20 files: 18 primary (14 Activities, 4 tutorials) + 2 supplementary.

| Sample question / topic | Query | Hits in primary | Hits in supplementary | Answerable |
| --- | --- | --- | --- | --- |
| CSP blocks Activity fetching from external backend | `content security policy` | 3 files: `activities/building-an-activity.mdx`, `activities/development-guides/local-development.mdx`, `activities/development-guides/networking.mdx` | — | yes |
| Gateway Close Event code for "Invalid Shard" | `invalid shard` | **none** | `events/gateway.mdx` | only via supplementary |
| Linked Roles | `linked role` | `tutorials/configuring-app-metadata-for-linked-roles.mdx` | — | yes |
| Linked Roles `.env` variables (follow-up) | `DISCORD_CLIENT_ID` etc. | same tutorial, lines 96–127: `DISCORD_TOKEN`, `DISCORD_CLIENT_ID`, `DISCORD_CLIENT_SECRET`, `DISCORD_REDIRECT_URI`, `COOKIE_SECRET`, plus a "never check credentials into source control" warning | — | yes |
| Today's date | — | — | — | n/a (time tool) |

## Findings

1. **The Gateway question is not answerable from the quiz's mandated corpus.** "Invalid Shard" occurs only in `developers/events/gateway.mdx`; the numeric close code (4011) lives in `developers/topics/opcodes-and-status-codes.mdx`. Both are indexed as `source: supplementary` so the sample question can be answered, and the README states the deviation.
2. Everything else in the sample set is covered by the mandated trees.
3. The `.env` block in the Linked Roles tutorial is preceded by an explicit "never check credentials into source control" warning. Any chunk that carries the variable list must keep that warning recoverable, or the answer will teach the exact mistake the docs warn about.
