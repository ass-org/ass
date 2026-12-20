# Making a full release

This checklist takes the workspace from a green development state to published, verified artifacts. Do not skip the verification gates: each one has caught a real regression before.

## Prerequisites

- Every repository in the workspace is committed and pushed. A release is built from commits, never from a dirty tree.
- All hosts of the test farm are reachable (see the validation campaign page).
- You hold the credentials to publish on the mirror. The tools never ask for a password and never call `sudo`.

## Choose versions

Versions come from `ass/meta/manifest.repo.toml` (`rev` per project) and each repository's `VERSION` file.

- `ass-sdk` carries the public version. The ABI epoch (`ASS_SDK_ABI_VERSION`) is an integer, independent from the patch number. Bump it only when binary compatibility with existing mods breaks.
- `pkg_rev` starts at `1`. It increases only when the same upstream revision is repackaged. It must never be forced to `1` in code.
- Mods carry their own version (`ASS_MOD_VERSION_*`) and must export both `ass_mod_get_version` and `ass_mod_get_abi_version`.

Update the manifest, then regenerate versioned headers:

```sh
ass/manage.py version all
```

## Gate 1: static checks

```sh
ass/manage.py lint all --abi --ruff --licenses
ass/manage.py specs all --check
ass/manage.py docs all
```

Lint and the documentation build must report zero errors and zero warnings, and the specification check zero errors. Fix the cause. Do not silence the check.

## Gate 2: clean build and tests on every host

Wipe previous results, then run the complete chain on the local host:

```sh
ass/manage.py clean all
ass/manage.py verify desktop
ass/manage.py test all --without-gpu
```

Repeat on each remote host:

```sh
ass/remote.py HOST clean-build all
ass/remote.py HOST test all
```

Run the real GPU functional suite on every GPU host, following the validation campaign page. Do not release with a failing test unless it is a documented known gap.

## Gate 3: bundles

Produce binary bundles on each operating system, and one source-only bundle:

```sh
ass/manage.py bundle desktop --overwrite
ass/manage.py bundle all --source-only-bundle --overwrite
ass/remote.py HOST bundle desktop --overwrite
ass/remote.py HOST fetch-artifacts
```

For every bundle, check:

- the archive name follows the pattern of `ball_pattern` in the manifest
- `trusted_mods.json` is present and lists exactly the shipped mods
- the portable layout contains `ass.tag` with the line `portable`
- `bin/ass-launcher` is the entry point (the launcher scripts fall back to `bin/ass` while the launcher does not exist yet)
- the licenses folder lists every third-party component, and `manage.py qa all --sbom` matches it
- no Debug-only files, build directories, or credentials are included

Unpack at least one bundle per operating system in an empty directory and start it with `--help`, then with `--max-frames 60` on a host that has a GPU.

## Gate 4: documentation

Build the site, then publish both parts together:

```sh
ass/manage.py docs all
```

The documentation archive must have `doxygen/` and `mkdocs/` at its first level. The sitemap in the site must also list the first-level folders of the API reference.

## Gate 5: minimal workspace

The minimal workspace (`/mnt/ass/bs` in the reference setup) proves that the build system works without the product code. It contains only hello-world sources and the shared tooling.

1. Copy the updated `ass/` directory (scripts, docs, metadata) over the minimal workspace.
2. Keep the product code minimal: never copy real engine, UI, or encoder sources.
3. Align the SDK layout with the real one: headers under `include/ass`, `include/tx`, and `include/third_party`.
4. Make sure each mod there uses a `meta/targets.toml`, with no hand-written IDE project.
5. Build and check:

```sh
ass/manage.py build sdk
ass/manage.py build mod-skel-source
ass/manage.py docs mkdocs
```

All must succeed on at least Linux, plus one remote host if possible.

## Tag and publish

1. Create the annotated tag in every repository whose `rev` changed.
2. Upload the archives to the distribution base (`ball_base` in the manifest), under the `{rev}` folder.
3. Upload the checksums. Every external download used by the tools must keep a pinned `sha256`.
4. Mirror third-party archives that the tools download, so that no build depends on a remote host outside the project control.
5. Publish the documentation.

Mirror an upstream archive with a command run on the web server:

```sh
curl -fLO --output-dir /path/to/mirror/libs https://upstream.example/archive.tar.gz
sha256sum /path/to/mirror/libs/archive.tar.gz
```

Then pin the printed digest in `ass/meta/externals.toml` (or the matching `meta/*.toml`). The tools write to an `unverified-` file first and rename it only when the digest matches.

## After publication

- Download the published archives on a clean machine and repeat the unpacking check from Gate 3.
- Run `ass/manage.py setup all` on an empty workspace to confirm that all mirrored downloads resolve and verify.
- Record the release in the roadmap and note any known gap in the release notes.
