# Roadmap

These milestones describe priorities. Release dates depend on public reference material and reproducible tests.

## Next · Confidence in estimates

- Build a golden regression suite from published Receita Federal examples. Record the source, calendar year, expected amounts and rounding for each case. Document differences before changing calculations.
- Test keyboard navigation, focus after errors, contrast and screen reader announcements in Portuguese and English. Make the first download and offline readiness clearer on mobile.

## Then · More years and imports

- Separate calendar year from filing year in the interface. Version rules by year, show the applicable legal references and reject unsupported years explicitly.
- Add CSV adapters for XP, BTG, Rico, Clear and Nubank as synthetic examples become available. Start with one format per release and test duplicate trades, fees and decimal separators.
- Add Binance and Mercado Bitcoin exports with explicit handling for transfers, time zones and fees. Flag ambiguous records for review.

## Later · Model Context Protocol

- Publish versioned input and output schemas, improve bilingual errors and add examples for clients using restricted directories.
- Extend offline integration tests to cover file permissions and verify that responses omit unnecessary identifiers.

Contributions are welcome. Use invented records and public specifications only. Never attach real statements or tax returns to issues.
