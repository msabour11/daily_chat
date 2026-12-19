# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

`daily_chat` is a Frappe v15 app: a chat panel injected into every Desk page for the enabled **System Users** of a site, and (opt-in by role) into portal pages for **Website Users**. It is a lightweight in-page alternative to Raven, adding Raven-style features in phases.
- **Rooms:** direct chats, private notes ("Self" room) and user-created groups.
- **Search:** people and message text.
- **Retention:** messages expire after `retention_hours`; 0 keeps them.
- **Dependencies:** none beyond Frappe (no ERPNext or HRMS).
- **Translations:** the source strings are English, with Arabic in `daily_chat/translations/ar.csv`.

It started as a port of an employee/company-only chat on fivedegrees.sa. The patch `patches/v1_0/general_chat_rooms.py` deletes the data left over from that version.

## Commands

Run bench commands from `~/frappe-bench15` (bench-level `CLAUDE.md` rules apply). The local dev site with the app installed is `five.degree`.

```bash
bench --site five.degree migrate              # after changing a DocType JSON
bench build --app daily_chat                  # after changing public/js or public/css
bench --site five.degree run-tests --app daily_chat
bench --site five.degree run-tests --module daily_chat.tests.test_api --test test_group_lifecycle
bench --site five.degree execute daily_chat.tasks.purge_expired
pre-commit run --all-files                    # ruff, eslint, prettier, pyupgrade
```

Ruff settings are in `pyproject.toml`. Python and JS both use tabs, as `.editorconfig` sets. pre-commit's prettier hook can fail to install on this machine (a nodeenv error). When it does:
- Run Python linting with the ruff that pre-commit cached.
- Run prettier from `apps/frappe/node_modules/.bin/prettier --use-tabs --tab-width 4 --print-width 99`.

`purge_expired()` calls `frappe.db.commit()`, so tests that use it leave data behind. `TestDailyChat.setUp` deletes everything that belongs to the `dc_*@example.com` test users. For the same reason `setUpClass` saves Daily Chat Settings and `tearDownClass` restores and commits them; keep `SETTINGS_FIELDS` in step when a test changes a new setting.

## Architecture

**A single endpoint.** All client traffic goes to `daily_chat.api.chat(action, payload)` (POST only). `payload` is a JSON string.
- Each call first works out `_kind()`: `"staff"` (enabled System User; Administrator only if the setting is on), `"portal"` (enabled Website User holding a role from `website_roles`) or `None` (gets `{"enabled": False}`). `ALLOWED_SQL` is the same rule as an SQL condition on `tabUser u`.
- Portal rules live in the API: `_users` returns staff only to portal callers, `_open` refuses portal↔portal chats, `_can_create_group`/`_can_manage` are staff-only, and logins are blanked for portal viewers (`sub`, `group_info`).
- It then loads the caller's rooms with `_my_rooms()` and dispatches on `action`:
  - **Client config:** `boot` (the portal has no desk boot; `_client_config()` serves both).
  - **Messages:** `sync`, `send`, `read`, `media`, `sound`, `edit`, `delete`.
  - **Search and direct chats:** `users`, `open`, `search`.
  - **Groups and channels:** `group_create` (`type: "Channel"` for a channel), `group_update`, `group_leave`, `group_info`, `channels` (browse unjoined channels, staff only), `channel_join`.
  - **Reactions:** `react` (toggle one of `REACTIONS`; the same list is in `core.js`).
- Actions in `ROOM_ACTIONS` need a `room` that is in the caller's rooms.

**Rooms are documents.** Each conversation is a `Daily Chat Room` (Direct | Self | Group | Channel) with a child table `Daily Chat Room Member` (`user`, `is_admin`). Groups and channels are both "team" rooms (`team` in `_my_rooms`); channels are joinable by any staff member and skip `max_group_members`.
- "My rooms" is one indexed lookup on the member table. Access always follows current membership, so new group members see the group's history.
- Direct and Self room names are deterministic (`"p"`/`"s"` + `_key()`, a salted SHA-256), so `_ensure_direct()` creates them lazily and idempotently. Group names are random (`"g"` + hash).
- Changing `salt` or `_key()` orphans every Direct and Self room.
- `sync` hides Direct rooms that have no live messages. The client keeps a room opened from search ("pinned") until it has a message.

**Realtime.** `_notify(settings, room, kind, users=None)` calls `frappe.publish_realtime("daily_chat", {room, kind}, user=…, after_commit=True)` for each member (old and new members on group changes, only the reader on `read`). Events carry no content: the client reacts by calling `sync`. The `realtime` setting turns this off; the client then polls every `poll_seconds`, and while the socket is connected it polls only about once a minute. New Single Check fields don't get defaults on existing sites, hence `patches/v1_0/enable_realtime.py`.

**Messages.** `Daily Chat Message.room` links to the room. `edit` (sender, within `allow_edit_minutes`) sets `edited_on`; `delete` (sender or System Manager) blanks the row, removes its File and sets `deleted=1`, keeping a placeholder. `sync` with `since` also returns `updates` (rows modified since then) so edits to older loaded pages reach the client; `_messages()` builds every message dict (with reactions from one grouped query on `Daily Chat Reaction`, named `"rx-" + _key(message:user:emoji)` so toggling is idempotent).

**Threads and mentions.** A reply has `thread_root`; the root keeps `reply_count`/`last_reply_on` (bumping `modified` so `updates` carries the new count). The main stream is `COALESCE(thread_root, '') = ''`; `sync` with `thread` returns that root (`root`) and its replies instead. Unread stats include a thread reply only if the user wrote the root or a reply. `mentions` is a JSON list of logins (kept only if room members); `_mention_like()` matches it in SQL for the per-room `mentioned` count, and `_mention_notifications()` creates a Notification Log (no message text) linking to `/app?dc_room=…&dc_msg=…[&dc_thread=…]`, which `desk.js` turns into `openAt()`. `expires_on` is empty when retention is 0. Every visibility query reuses the `live` SQL fragment: in my rooms, already created, and not expired. Message names (`"msg-" + _key(user:nonce)`) remove duplicate retries. Read cursors are `Daily Chat Read` rows named `"read-" + _key(user:room)`.

**Document cards.** On `send`/`edit`, `_find_document()` takes the first `/app/<route>/<name>` link of this site (absolute links must match `_site_hosts()`), maps the route back to a DocType (`frappe.router.slug` rule) and stores `link_doctype`/`link_name` only if the sender can read it. `_cards()` builds `card` per viewer with `frappe.has_permission`; portal viewers get none.

**Deletion.** Reactions are deleted with their messages (`tasks._delete_messages`, the `delete` action).
- The hourly `tasks.purge_expired` deletes expired messages for good, sending those with attachments through `delete_doc` so their private Files go too.
- It also removes stale read cursors and old empty Direct rooms.
- `tasks.delete_room()` removes a room with all its data; it runs when the last member leaves a group.

**Dashboard.** The workspace "Daily Chat Dashboard" (System Manager only) ships as standard JSON in the module folder: `workspace/`, `number_card/` and `dashboard_chart/` (Frappe imports the last two from those folder names on migrate) and `dashboard_chart_source/` (one Custom source per chart).
- The number cards are `Custom` cards calling `daily_chat/dashboard.py`, which returns counts only (never message text) behind `check_access()`. `frappe.only_for` isn't used because it is skipped during tests.
- Every chart is a `Custom` chart whose source `get()` calls `check_access()`. Don't use Count/Group By charts: Frappe serves their data from a shared Redis cache (`chart-data:<chart>`) before any permission check, so any logged-in user could read it.
- In the workspace `content`, a card or chart block names the widget's **label**, not the document name: Frappe matches blocks by translated label.
- Don't title a workspace "Daily Chat": its route would be `/app/daily-chat` and take over the full-page chat.

**Permissions.** All five DocTypes are System Manager only. The API writes with `ignore_permissions=True`, so `api.py` is the access control.

**Startup.** On the Desk, `boot_session` sets `frappe.boot.daily_chat` (from `_client_config()`) only for participants; on portal pages `web.js` calls the `boot` action. Without a config the JS never mounts or polls.

**Front end.** `public/js/daily_chat/core.js` exports `createChat(cfg, host)`, which builds the whole panel. Two hosts adapt it:
- `desk.js` (bundle `daily_chat.bundle.js`, `app_include_js`): mounts on `app_ready` from `frappe.boot.daily_chat`, places the panel under the navbar (`--dc-*` CSS variables) and enables group dialogs (`host.dialogs`).
- `web.js` (bundle `daily_chat_web.bundle.js`, `web_include_js`): on `frappe.ready`, asks the `boot` action, then mounts a bottom-corner bubble (`.dc-web`). No group dialogs, since `frappe.ui.Dialog` isn't on portal pages. The web bundle already has `frappe.realtime` (lazy connect).
- **Updates:** a `daily_chat` realtime event triggers `refresh()` (one `sync`; calls in flight coalesce). Without a socket it polls every `poll_seconds`, less often when the tab is hidden.
- **Search box:** filters loaded rooms locally, then calls `users` and `search` after a 300 ms debounce. Results are cached in `found`.
- **Groups:** group dialogs are `frappe.ui.Dialog`s with `MultiSelectPills` fed by the `users` action. They use `act()`, which shows server errors; background calls use the silent `api()`.
- **Text and layout:** every string goes through `__()`. The CSS is `public/css/daily_chat.bundle.css`, built by esbuild into a hashed file (never link the source path: assets are cached for 12 h, so an unhashed stylesheet goes stale next to the hashed JS and the panel renders unstyled). Frappe also builds an `rtlcss` copy for RTL languages, which is why the rules use logical properties and avoid physical left/right. The CSS uses logical properties (`inset-inline-end` and the like) so the panel mirrors correctly in LTR and RTL. Desk-only layout rules target `.main-section > #body`; portal rules use `.dc-web`.
- **Views:** `room` plus an optional `thread` decide what the log shows; `select()`, `openThread()` and `closeThread()` all go through `resetView()`. Drafts are kept per room and per thread (`draftKey()`).
- **Mentions:** `@` in the composer looks up `roomPeople()` (the DM peer, or `group_info`) and records `mentioned` label→login, sent as `mentions`.
- **Full page:** the Page `daily-chat` (`daily_chat/daily_chat/page/daily_chat/`) calls `dailyChat.dock(container)`, which moves the same panel into the page with `.dc-full` (CSS grid: list beside conversation); the wrapper's jQuery `hide` event calls `undock()`. Frappe pages have no `on_page_hide`.
- **Share in chat:** `desk.js` adds the menu item on every `form-refresh` (the toolbar clears the menu just before it) and calls `dailyChat.share()`.
- **Desktop notifications and mute:** per browser in localStorage (`notify`, `muted`). `desktopNotify()` fires only from a hidden tab and once across tabs (`notified` stamp); muted rooms skip sound and notifications.
- **Translations:** don't add generic words Frappe already translates (Draft, Message, Share…) to `ar.csv`: app translations apply site-wide and would override them.
- **Letter draft:** an optional button that calls the external method in `settings.mailbox_api`.

When you add a user-facing string, add its Arabic translation to `translations/ar.csv`.
