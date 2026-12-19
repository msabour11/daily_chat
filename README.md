## Daily Chat · المحادثات اليومية

A chat panel for Frappe sites. It sits on every Desk page for System Users and, optionally, on portal pages for Website Users with chosen roles. Each user can message others, keep private notes and talk in groups; messages arrive instantly through Frappe's realtime server. By default messages disappear after 42 hours; set the lifetime to 0 to keep them. It needs only Frappe, not ERPNext or HRMS.

### Features
- **Direct chats and private notes.** Search for a person by name or email to start a chat. A chat shows in the list once it has messages.
- **Groups.** Users create groups and pick their members. Group admins rename the group and add or remove members, and anyone can leave. When the last member leaves, the group and its messages are deleted. System Managers can always create and manage groups; whether other users can create them is a setting.
- **Search.** One box searches your conversations, people and message text. A message result opens the conversation and scrolls to that message. Inside a conversation, the search icon looks only through that conversation.
- **Channels.** Open rooms that any staff member can find in the Channels tab and join. Channel admins manage them like groups; channels have a description and no size limit. Portal users only see channels staff add them to.
- **Threads.** "Reply in thread" under a message opens a thread view; the message shows "N replies". Thread replies count as unread only for the people in that thread (its author and those who replied).
- **Reactions.** Eight emoji (👍 ❤️ 😂 🎉 😮 😢 🙏 ✅) that anyone in the room can toggle on a message.
- **@mentions.** Typing `@` in the composer suggests the room's members. Mentioned staff get a desk notification (the bell) that opens the chat at that message; it carries no message text, so it doesn't outlive disappearing messages. Rooms with unread mentions show an @ badge.
- **Document cards.** Paste a link to a document of the site (`/app/sales-invoice/SINV-0001`) and it shows as a card with its type, title and status. The link is only stored if the sender can read the document, and each viewer gets the card only if they can read it too. Every form has **Share in chat** in its menu.
- **Full-page view.** `/app/daily-chat` (or the expand button in the panel) shows the room list next to the conversation.
- **Dashboard.** System Managers get a "Daily Chat Dashboard" workspace: messages today and per day, active users, top senders, rooms by type, the largest groups and channels, attachments and their size, messages expiring in the next 24 hours, and how many website users may chat. It shows counts only, never message text.
- **Desktop notifications and mute.** The bell in the panel turns on browser notifications for new messages while the tab is in the background; the bell in a conversation's header mutes its sound and notifications. Both are kept per browser.
- **Instant delivery.** The server pushes a small "this room changed" event through Frappe's realtime (socket.io) server, and the panel then fetches the change. Polling keeps working as a fallback when the socket is down.
- **Website (portal) users.** Website Users with a role listed in the settings get a chat bubble on portal pages. They can find and message staff (System Users) and take part in groups staff add them to. They can't see other portal users, create groups or see other people's logins.
- **Edit and delete.** Senders edit their messages (within an optional time window) and delete them. A deleted message stays as a "This message was deleted" placeholder and its attachment is removed. System Managers can delete any message.
- **Disappearing messages.** The hourly job `daily_chat.tasks.purge_expired` deletes expired messages and their attachments for good, with no Deleted Document copy.
- **Attachments.** You can attach images (PNG, JPG, WebP) and PDFs. Each one is checked by type and size and stored as a private File on its message.
- **Unread badges, sound alerts and a mute switch.** Only one browser tab plays the sound.
- **Translations.** The text is in English, with Arabic in `translations/ar.csv`. The panel follows the desk's direction (RTL or LTR).

### Settings (Daily Chat Settings)
- Enabled
- Show Administrator as a contact
- Users can create groups
- Max members per group
- Edit window in minutes (0: no limit)
- Message lifetime in hours (0 keeps messages)
- Refresh interval
- Max messages per user per minute
- Max attachment size
- Instant delivery (realtime); turn off to rely on polling only
- Website user roles: portal users with one of these roles can chat. Leave empty for System Users only.
- Optional letter draft integration: a whitelisted method called with `action=draft`, plus a mailbox URL. Leave the method empty to hide the "Letter" button.

### Access
- Enabled System Users can use the chat (Administrator only when the setting is on), plus enabled Website Users who hold one of the website user roles. On the Desk, `boot_session` turns the panel on only for them; on portal pages the bubble asks the `boot` action first, so nobody else polls the server.
- Realtime events carry only the room id and a kind of change, never message text; the panel always reads through the API.
- The DocTypes are readable only by System Manager. Users reach chat data only through `daily_chat.api.chat`, which checks room membership on every call.

### Install
```bash
bench get-app <repo> && bench --site <site> install-app daily_chat
```

### Upgrading from the employee/company version
The patch `daily_chat.patches.v1_0.general_chat_rooms` deletes messages and read markers from the old employee and department rooms, because they can't be mapped to the new rooms. They would have expired within 42 hours anyway. It also drops the old `company` setting.

Note: `notify.mp3` came from an older panel. Its ID3 tags name it a WhatsApp/Samsung tone, so you may want to replace it with a sound you have rights to.

### Contributing
This app uses `pre-commit` (ruff, eslint, prettier, pyupgrade): `cd apps/daily_chat && pre-commit install`.

Tests: `bench --site <site> run-tests --app daily_chat` (the site needs `allow_tests`).

#### License

mit
