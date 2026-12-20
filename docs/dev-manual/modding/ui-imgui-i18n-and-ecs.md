# UI, Dear ImGui, Localization (l10n), and Flecs ECS Patterns

This guide explains how ASS's UI layer works for modders who have never used **Dear ImGui** (via **Dear Bindings** C11 API in `dcimgui.h`), **GNU gettext** (`.mo` catalogs via `_()` and `n_()`), or **Flecs ECS** during UI rendering.

## Dear ImGui in 2 Minutes (Immediate-Mode Contract)

Unlike retained-mode UI toolkits (Qt, GTK, HTML/DOM), Dear ImGui has **no persistent widget objects**. Every frame, your `ass_mod_render_ui(world)` function re-declares the entire visible UI from scratch.

### No-Retention Pointer Contract (Multi-Frame Example)

Dear ImGui **never** stores `const char *` pointers you pass to `ImGui_TextUnformatted()`, `ImGui_Button()`, `ImGui_Selectable()`, etc. It reads the string **immediately** during that function call to compute layout and emit vertices into the draw list.

```c
/* Frame N: */
const char *label = get_some_string(); /* non real-life example at 60FPS or more, don't copy this, read the whole page */
if (ImGui_Button(label)) {
    /* if we are here, the button have been clicked, trigger some action */
}
/* As soon as ImGui_Button() returns, `label` can be overwritten or freed. */

/* Frame N+1: */
/* Dear ImGui has no memory of Frame N's `label` pointer. You pass it again. */
```

For mutable controls (`ImGui_Checkbox`, `ImGui_SliderFloat`, `ImGui_InputText`), Dear ImGui reads **and mutates** your pointer **during that single call** and returns `true` on the exact frame the value changed.

### How Widget Identity Works (`ImGuiID`, `##`, `###`, `PushID`)

Because there are no widget objects, Dear ImGui tracks active interactions (button press, slider drag, text cursor) across frames using a **32-bit hash (`ImGuiID`)** computed from:

$$\text{ImGuiID} = \text{Hash}(\text{id\_string},\ \text{IDStack.back()})$$

| Label Syntax | Visible Text | Hashed String | When to Use |
| --- | --- | --- | --- |
| `"Save"` | `Save` | `"Save"` | Static label. Caveat: if translation changes mid-drag, the ID changes. |
| `"Save##row0"` | `Save` | `"Save##row0"` | Hides `##row0` from display while disambiguating the hash. |
| `"##en"` | *(empty)* | `"##en"` | Icon/checkbox-only widget with no visible text. |
| `"Enregistrer###SaveBtn"` | `Enregistrer` | `"###SaveBtn"` | Visible text can change (i18n, counters, rename) **without changing the widget ID**. |

In general, **do not** use `SDL_snprintf(buf, sizeof(buf), "Save##%d", i)` every frame. Push the entity ID onto `IDStack` instead:

```c
ImGui_PushIDPtr((const void *)(uintptr_t)ent);
if (ImGui_SmallButton(_("Save###ModNameSomeContextSaveBtn"))) { /* ... */ }
ImGui_PopID();
```

ID needs to be globally unique in the whole ImGui context (application + all mods), failure to do so make the UI actions behaving wrongly without compile error.

## Localization (`_()`, `n_()`, and `.mo` Catalogs)

ASS uses standard GNU Gettext binary `.mo` catalogs with zero external dependencies.

### What Happens Under the Hood

- `.mo` are binary files prepared from `.po` text files and are loaded into memory as raw buffers (`SDL_LoadFile`).
- `_("Save")` (`ass_i18n_gettext`) performs an **$O(\log N)$ binary search** over the sorted original-string table in memory.
   - Mod catalogs are searched first (in reverse load order), then the core ASS catalog, then `msgid` is returned as-is.
   - `n_("1 item", "%lu items", count)` (`ass_i18n_ngettext`) evaluates the language's plural rule and selects the matching form.
- **Zero-copy return**: `_()` returns a **`const char *` pointing directly into the loaded `.mo` buffer** (or `msgid` if untranslated).

### Contract to Remember

> [!IMPORTANT]
> A `const char *` returned by `_()` or `n_()` is **borrowed** and remains valid **only until the next catalog load/unload or locale switch** on the main thread.
> - **Safe**: passing `_("...")` directly to `ImGui_Button(_("Save###ModNameSomeContextSaveBtn"))` or if really really needed to `SDL_snprintf()`.
> - **Unsafe**: storing `const char *s = _("Save");` in a struct or ECS component across frames (if the user switches language or a mod hot-reloads, that `.mo` buffer is freed). If you must persist a translated string, **copy it** into a fixed `char[]` buffer (like `AssUiLabel` does).

## Execution Context, Flecs Phases and Pointer Lifetimes

Understanding when your UI runs relative to Flecs ECS:

- **Simulation / ECS phase (`ecs_progress()`)**: runs `EcsOnUpdate` / `EcsPostUpdate` (potentially multi-threaded with `ASS_ECS_THREADS=4`, where the world is in **readonly/staged** mode).
- **UI phase (`ass_mod_render_ui()` / `ass_mod_render_menu()`)**: runs **after** `ecs_progress()` on the **main thread** only. The world is **not** readonly here, and ImGui calls are valid.

### Minimal Data Duplication

Do **not** mirror ECS components into separate "UI view structs" every frame. Read directly from Flecs (`ecs_get`, `ecs_get_mut`, `ecs_query_iter`) and only call `ecs_modified()` / `ass_profile_mark_unsaved(world, ent)` when a widget returns `true`.

### Common Flecs Traps in UI Code (Right / Wrong)

#### Trap 1: Mutating Archetypes While Iterating (`LOCKED_STORAGE`)

Adding or removing a component (`ecs_add`, `ecs_remove`, `ecs_set` of a new component, `ecs_delete`) **relocates the entity to another Flecs table**. Doing this while an `ecs_each_id` or `ecs_query_iter` loop is open crashes with `LOCKED_STORAGE`.

```c
/* WRONG: ecs_delete() relocates/destroys while `it` holds a table lock! */
ecs_iter_t it = ecs_each_id(world, ecs_id(MyItem));
while (ecs_each_next(&it)) {
    for (int i = 0; i < it.count; i++) {
        ImGui_PushIDPtr((const void *)(uintptr_t)it.entities[i]);
        if (ImGui_SmallButton("X")) {
            ecs_delete(world, it.entities[i]); /* CRASH: LOCKED_STORAGE */
        }
        ImGui_PopID();
    }
}

/* RIGHT: record the pending action and apply it after the loop finishes. */
ecs_entity_t to_delete = 0;
ecs_iter_t it = ecs_each_id(world, ecs_id(MyItem));
while (ecs_each_next(&it)) {
    for (int i = 0; i < it.count; i++) {
        ImGui_PushIDPtr((const void *)(uintptr_t)it.entities[i]);
        if (ImGui_SmallButton("X")) {
            to_delete = it.entities[i];
        }
        ImGui_PopID();
    }
}
if (to_delete != 0) {
    ecs_delete(world, to_delete);
}
```

#### Trap 2: Holding a `const MyComp *` Across a Table Relocation

```c
/* WRONG: `cfg` points into the old table; ecs_add() moves `ent` to a new table! */
const MyConfig *cfg = ecs_get(world, ent, MyConfig);
ecs_add(world, ent, MyTag);
ImGui_Text("%s", cfg->name); /* DANGLING POINTER */

/* RIGHT: re-acquire after any structural change, or finish reading before ecs_add(). */
```

#### Trap 3: Sorting `ecs_each_id` Every Frame

```c
/* WRONG: O(N^2) sort + SDL_snprintf every frame even when nothing changed. */

/* RIGHT: use a cached Flecs order_by query (re-sorts only when tables are dirty). */
static int cmp_my_item(ecs_entity_t e1, const void *p1, ecs_entity_t e2, const void *p2) {
    const MyItem *a = (const MyItem *)p1;
    const MyItem *b = (const MyItem *)p2;
    int c = SDL_strcmp(a->name, b->name);
    return c ? c : ((e1 > e2) - (e1 < e2));
}
```

## Concrete Mod Typologies

### Case A: Simple Settings Widget (Single Profile-Scoped Entity)

```c
void ass_mod_render_ui(ecs_world_t *world) {
    ecs_entity_t mod_ent = ass_profile_get_mod_entity(world, ASS_MOD_ID);
    if (!mod_ent) return;

    MyModSettings *cfg = ecs_get_mut(world, mod_ent, MyModSettings);
    if (!cfg) return;

    if (ImGui_Begin(_("My Mod Settings###MyModWin"), NULL, 0)) {
        bool changed = false;
        changed |= ImGui_Checkbox(_("Enable Feature###MyModEn"), &cfg->enabled);
        changed |= ImGui_SliderFloat(_("Intensity###MyModInt"), &cfg->intensity, 0.0f, 2.0f, "%.2f", 0);
        if (changed) {
            ecs_modified(world, mod_ent, MyModSettings);
            ass_profile_mark_unsaved(world, mod_ent);
        }
    }
    ImGui_End();
}
```

### Case B: Dynamic List of Flecs Entities with Per-Row Controls

- Register a describer in `ass_mod_init()` so your entities also appear cleanly in the core **Unsaved Changes** popup:

```c
static void describe_my_item(ecs_world_t *world, ecs_entity_t e, const void *comp, char *out, size_t n) {
    (void)world; (void)e;
    const MyItem *item = (const MyItem *)comp;
    SDL_snprintf(out, n, _("My Item: %s"), item->name[0] ? item->name : "unnamed");
}

/* Inside ass_mod_init(world, mod_ent, mod_dir): */
ass_ui_register_describer(world, ecs_id(MyItem), mod_ent, describe_my_item);
```

- Render the list using a cached `order_by` query, `ImGui_PushIDPtr`, and deferred delete:

```c
static ecs_query_t *s_q_items = NULL; /* initialized once with order_by = ecs_id(MyItem) */

static void render_my_items_list(ecs_world_t *world) {
    ecs_entity_t to_delete = 0;
    ecs_iter_t it = ecs_query_iter(world, s_q_items);
    while (ecs_query_next(&it)) {
        MyItem *items = ecs_field(&it, MyItem, 0);
        for (int i = 0; i < it.count; i++) {
            ecs_entity_t e = it.entities[i];
            ImGui_PushIDPtr((const void *)(uintptr_t)e);
            if (ImGui_Checkbox("##en", &items[i].enabled)) {
                ecs_modified(world, e, MyItem);
                ass_profile_mark_unsaved(world, e);
            }
            ImGui_SameLine(0.0f, -1.0f);
            ImGui_TextUnformatted(items[i].name);
            ImGui_SameLine(0.0f, -1.0f);
            if (ImGui_SmallButton(_("Delete"))) {
                to_delete = e;
            }
            ImGui_PopID();
        }
    }
    if (to_delete != 0) {
        ecs_delete(world, to_delete);
    }
}
```
