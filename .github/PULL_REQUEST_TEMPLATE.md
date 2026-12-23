## Summary

## Checklist

- [ ] Runtime code uses only the Python 3.11+ standard library
- [ ] Money and quantities use `decimal.Decimal` (no `float`)
- [ ] File I/O uses `pathlib.Path` and UTF-8
- [ ] Core and CLI remain offline (no network calls)
- [ ] Tests use synthetic data only
- [ ] `python -m unittest discover -s tests -v` passes
- [ ] `python -m irpf_local rules check` passes
- [ ] Tax-rule changes cite `legal_basis`
