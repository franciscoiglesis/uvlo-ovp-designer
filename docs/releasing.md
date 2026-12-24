# Release procedure

Use the Python package version in `pyproject.toml` and an annotated Git tag with a leading `v`. For example, package `1.0.0` corresponds to `v1.0.0`. Update the changelog, installation commands and screenshots together.

## Verify the candidate

1. Review the complete diff, licensing, device references, dependency changes and all files intended for distribution. Run the [development checks](../CONTRIBUTING.md).
2. Build in a clean checkout with an empty distribution directory. Use the commands below or the equivalent SHA-256 utility on your platform.
3. Check the package metadata, license, terminal stylesheet and archive contents. Install the wheel and source distribution into separate clean environments. Check the version, catalog, CLI examples and JSON and CSV output.
4. Try the terminal in both an 80 × 24 and a wide window. Exercise device selection, edge changes, invalid inputs, cancellation, plotting, pinned comparison, save, reopen and export.

```sh
python -m build
python -m twine check --strict dist/*
cd dist
sha256sum *.whl *.tar.gz > SHA256SUMS
sha256sum -c SHA256SUMS
```

## Publish on GitHub

1. Verify the destination owner and repository visibility. Push the reviewed commit to `main`. Require successful CI on Linux, macOS and Windows for that exact commit. Stop if any required check fails, is cancelled or cannot run.
2. Create and push the annotated tag on the verified commit. Prepare the GitHub release with installation instructions, model limitations, the wheel, source archive and SHA-256 manifest.
3. Obtain explicit owner approval before a visibility change or first public release. Verify the intended repository and tag again before publishing. CI never changes visibility or publishes packages. Publishing to PyPI requires a separate decision.
4. Confirm the release points to the verified commit. Check visibility and release status, download all three assets and compare them with the local hashes. Test the README installation commands with clean pipx environments.
