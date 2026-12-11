# Vendored Front-End Assets

These files are served from `/static/vendor/`. They are checked into the repository so the app works offline and loads no third-party scripts at runtime (SECURITY-13, CSP `script-src 'self'`).

`tests/unit/test_vendored_assets.py` recomputes each SHA-256 and fails if a file differs from this table.

| File | Package | Version | Source | SHA-256 |
| --- | --- | --- | --- | --- |
| `htmx.min.js` | htmx.org | 2.0.11 | https://registry.npmjs.org/htmx.org/-/htmx.org-2.0.11.tgz (`package/dist/htmx.min.js`) | `d6fdc75f204e6bdefa99b69bf1e6d4ac69b8a364f77929f45c13476b4000f717` |
| `pico.min.css` | @picocss/pico | 2.1.1 | https://registry.npmjs.org/@picocss/pico/-/pico-2.1.1.tgz (`package/css/pico.min.css`) | `fbc9a63fc9fc9f72d12fd7fc9806e11fa9f77ae4f9cad146b27003a1119ba3db` |

## Verification done when vendoring (2026-12-11)

1. Each npm tarball's sha512 matched the `dist.integrity` value published by the npm registry.
2. The extracted files are byte-identical to the jsDelivr copies of the same versions.
3. Licenses: htmx is BSD Zero Clause (0BSD); Pico CSS is MIT.

## Updating

1. Download the new tarball from the npm registry.
2. Verify its integrity against the registry.
3. Replace the file.
4. Update this table.
5. Run the tests.

HTMX is configured in `templates/base.html` through the `htmx-config` meta tag: indicator styles off, eval off, script tags off, same-origin requests only.
