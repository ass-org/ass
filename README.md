# ASS (Advanced Streaming Software)

A cross-platform real-time video compositing and live streaming application built on game-oriented librairies, notably **SDL3 GPU**, **Dear ImGui**, **Flecs ECS**.

> **Documentation & Specifications**: Centralized in [`docs/`](docs/index.md) and [`specs/`](specs/README.md), and published at <https://ass-project.org/docs/>.

## License and Compliance

ASS (Advanced Streaming Software) is free software licensed under the **GNU Affero General Public License version 3** (GNU AGPLv3 or later). See the [`LICENSE`](LICENSE) file for the full license terms.

### Third-Party Compatibility

All embedded dependencies in [`third_party/`](third_party/README.md) (Dear ImGui, Dear Bindings, Flecs, dmon, RenderDoc in-app API, utest.h) are provided under permissive free software licenses (MIT, BSD-2-Clause, Unlicense / Public Domain). These licenses permit combination and distribution under GNU AGPLv3, and their original copyright notices are preserved intact under `third_party/`.

### Modders must use AGPLv3 too

We don't have a linking exception, mods have to be compatible with AGPLv3. For cases you want to create a mod that loads a non AGPLv3 compatible external library, you can have a AGPLv3 mod that spawn a separate non-AGPLv3 process like ass-mod-projectm or ass-browser-source do (even they do it for other reasons than license).
