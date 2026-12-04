# Graphify codebase navigation

Use the project Graphify skill and local `graphify-out/` graph to keep codebase context small.

## graphify

- For a codebase task, identify the smallest relevant subsystem. Check that `graphify-out/graph.json` exists and reflects the current branch and significant source changes. Run `graphify update .` when it is stale. Build a missing graph with the installed Graphify skill.
- Query before broad source searches. Use `graphify query "<specific symbols or question>" --budget 500`, `graphify explain "<symbol>"`, or `graphify path "<A>" "<B>"`. Increase scope only when the result is insufficient. Do not load all of `graph.json` or `GRAPH_REPORT.md` for a focused task.
- Treat graph edges as navigation clues. Check relevant source lines before editing or making precise claims. Verify `INFERRED` and `AMBIGUOUS` edges directly. Inspect security, financial, migration, and destructive code and its tests directly.
- If the graph is missing, stale, or inaccurate, use a targeted source search and repair the graph when appropriate. Run focused checks after changes.
- Refresh the graph after significant code changes, branch switches, merges, or pulls with `graphify update .`. For changed documents that matter to the graph, use the Graphify skill's incremental semantic workflow. Avoid full rebuilds and automatic updates for trivial edits.
- Do not index credentials, `.env` files, private keys, database dumps, or generated results. The project exclusions are in `.graphifyignore` and `.gitignore`.
