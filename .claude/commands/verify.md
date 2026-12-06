# /verify

Run the full check suite and summarise the result:

```bash
make check
```

Report:
- ✅ or ❌ for each tool (ruff, mypy, pytest, typecheck, lint)
- Any errors or warnings, with file + line number
- Whether the suite is green overall

If any check fails, do not proceed to the next task — fix the issue first.
