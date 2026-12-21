# Internationalization and Localization (`i18n` / `l10n`)

ASS uses GNU gettext `.po` source catalogs compiled to binary `.mo` catalogs so the core UI, companion tools, native mods, and Shader-Only packages can be localized uniformly across Linux, Windows, and macOS.

## Scope and Catalog Format

- **Catalog Pipeline**: `ass/scripts/manage_lib/ass/l10n.py` compiles `.po` files into `.mo` files and validates that every translated string preserves Dear ImGui `##` and `###` widget ID suffixes.
- **Covered Components**: Localization catalogs apply to `ass-desktop`, `ass-companion-ui`, native C/C++ mods (`bin/`), and Shader-Only filters or sources (`l10n/<lang>.{po,mo}` inside the unified package trunk).
- **Plural Rules**: The runtime `.mo` loader (`ass-desktop/src/ui/i18n.c`) parses the `Plural-Forms` header from the empty-key metadata entry (supporting 3 to 6 plural forms such as Polish, Czech, and Arabic) rather than hardcoding per-language branches.

## OS Locale Auto-Detection and Persistence

- **First Launch**: When no explicit language override is persisted in global user configuration or ECS startup metadata, ASS queries `SDL_GetPreferredLocales()`.
- **Production-Ready Gate**: If an OS locale matches a language flagged `production-ready` in the shipped `l10n` manifest, ASS selects it automatically; otherwise it falls back to source English (`C` / `en`, without splitting `en_US` or `en_GB`).
- **Runtime Switching**: Hot-reload on language change in Setup is preferred when `UILabel` invalidation remains lightweight; otherwise a cold restart prompt is acceptable.

## Typography and Multilingual Font Fallback

- **Primary UI Fonts**: The studio UI ships `Plus Jakarta Sans`, `JetBrains Mono`, and `Lucide`.
- **Script Fallback**: Because `Plus Jakarta Sans` does not cover Cyrillic, Greek, CJK, or Arabic scripts, ASS uses Dear ImGui font merging (`MergeMode = true`) with OS system font fallback or optional downloadable script packs (such as Noto Sans CJK) to keep portable bundles compact.

## Translation Workflow

- **Community Platform**: Community translations are coordinated through Weblate (`l10n.ass-project.org`), keeping `.po` catalogs synchronized with extracted source strings and automated `##`/`###` ID checks.
