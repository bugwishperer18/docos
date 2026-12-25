# Browser libraries and font

Unmodified copies, served by DocOS so that no page depends on another site.

| Files | Package | Version | Licence |
|---|---|---|---|
| `pdf-lib.min.js` | `@cantoo/pdf-lib` | 2.11.1 | MIT |
| `fflate.js` | `fflate` (`umd/index.js`) | 0.8.4 | MIT |
| `instrument-sans/*.woff2` | `@fontsource-variable/instrument-sans` | 5.3.1 | SIL OFL 1.1, see `instrument-sans/OFL.txt` |
| `pdfjs/*.mjs` | `pdfjs-dist` (`legacy/build`) | 6.5.438 | Apache 2.0 |
| `pdfjs/*_nowasm_fallback.js` | `pdfjs-dist` (`wasm`) | 6.5.438 | See the `LICENSE_*` files |

`BUNDLED-LICENSES.txt` holds the notices for code that pdf-lib and pdf.js contain from other projects.

To update one, run `npm pack PACKAGE@VERSION`, copy the same files, change this table, check `BUNDLED-LICENSES.txt` against the new version, and run the unit tests and browser smoke.
Neither Dependabot nor `pip-audit` watches these copies, so check their advisories when dependencies are updated.
