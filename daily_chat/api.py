# Copyright (c) 2026, Digital Plus and contributors
# For license information, please see license.txt
"""Daily Chat - server side of the desk chat panel.

Who can chat: every enabled System User ("staff"), plus Website Users holding one of the roles
in Daily Chat Settings > Website user roles ("portal"). Portal users only find and start chats
with staff, and only staff create or manage groups.

The client talks to one endpoint: POST daily_chat.api.chat with `action` and a JSON `payload`.

Actions:
	boot                                      - client settings (the portal widget has no desk boot)
	sync, send, read, media, sound            - conversation traffic
	edit, delete                              - change or remove your own message
	users, open, search                       - find people / open a direct chat / search messages
	group_create, group_update, group_leave,
	group_info                                - manage groups

Changes are pushed with frappe.publish_realtime("daily_chat", {room, kind}) to room members;
the event has no content, the client just calls `sync`.
"""

import base64
import binascii
import json
import re
from urllib.parse import quote, unquote, urlparse

import frappe
from frappe import _
from frappe.utils import add_to_date, cint, flt, get_datetime, now_datetime, sha256_hash

MESSAGE = "Daily Chat Message"
READ = "Daily Chat Read"
ROOM = "Daily Chat Room"
MEMBER = "Daily Chat Room Member"
REACTION = "Daily Chat Reaction"
ACTIONS = (
	"sync",
	"send",
	"read",
	"media",
	"sound",
	"users",
	"open",
	"search",
	"group_create",
	"group_update",
	"group_leave",
	"group_info",
	"boot",
	"edit",
	"delete",
	"react",
	"channels",
	"channel_join",
)
ROOM_ACTIONS = (
	"send",
	"read",
	"media",
	"edit",
	"delete",
	"react",
	"group_update",
	"group_leave",
	"group_info",
)
REACTIONS = ("👍", "❤️", "😂", "🎉", "😮", "😢", "🙏", "✅")
CHANNEL_LIMIT = 30
MENTION_LIMIT = 50
# A desk document link: /app/<route>/<name>, optionally with this site's scheme and host.
DOC_LINK = re.compile(r"(?:https?://([^/\s]+))?/app/([a-z0-9][a-z0-9-]*)/([^\s?#<>\"']+)")
GREEN = {"paid", "completed", "closed", "approved", "active", "delivered", "received", "enabled", "converted"}
RED = {"cancelled", "overdue", "rejected", "expired", "disabled", "lost", "unpaid"}
ONLINE_SECONDS = 300
PAGE_SIZE = 60
SEARCH_LIMIT = 30
USER_LIMIT = 20
SOUND_KEY = "daily_chat_sound"

# Magic bytes per allowed attachment extension.
SIGNATURES = {
	"pdf": (b"%PDF-",),
	"png": (b"\x89PNG\r\n\x1a\n",),
	"jpg": (b"\xff\xd8\xff",),
	"jpeg": (b"\xff\xd8\xff",),
	"webp": (b"RIFF",),
}


# ---------------------------------------------------------------- settings / people


def get_settings():
	return frappe.get_cached_doc("Daily Chat Settings")


def _enabled(settings):
	return bool(settings.enabled)


def _retention(settings):
	"""Message lifetime in hours; 0 keeps messages."""
	return max(0, cint(settings.retention_hours))


def _key(settings, value):
	return sha256_hash(f"{settings.salt or 'daily-chat'}|{value}")[:40]


def _excluded(settings):
	return ("Guest",) if settings.include_administrator else ("Guest", "Administrator")


def _portal_roles(settings):
	"""Roles that let a Website User chat. Never empty, so it can go in an SQL IN clause."""
	return tuple(sorted({r.role for r in settings.get("website_roles") or [] if r.role})) or ("",)


def _kind(settings, user):
	"""'staff' for an enabled System User, 'portal' for an enabled Website User with one of the
	allowed roles, otherwise None (can't chat)."""
	if not user or user in _excluded(settings):
		return None
	row = frappe.db.get_value("User", user, ["enabled", "user_type"], as_dict=True)
	if not row or not row.enabled:
		return None
	if row.user_type == "System User":
		return "staff"
	if row.user_type == "Website User" and set(frappe.get_roles(user)) & set(_portal_roles(settings)):
		return "portal"
	return None


def _is_participant(settings, user):
	return bool(_kind(settings, user))


# SQL condition: user `u` may chat (a System User, or a Website User with an allowed role).
ALLOWED_SQL = """(u.user_type = 'System User' OR (u.user_type = 'Website User' AND EXISTS (
	SELECT 1 FROM `tabHas Role` hr WHERE hr.parent = u.name AND hr.parenttype = 'User'
	AND hr.role IN %(portal_roles)s)))"""


def _online(last_active, now):
	return (
		1 if last_active and 0 <= (now - get_datetime(last_active)).total_seconds() <= ONLINE_SECONDS else 0
	)


def _like(text):
	text = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
	return f"%{text}%"


def _client_config(settings, user, kind):
	"""Settings the client needs. Desk gets it in boot, the portal widget from the `boot` action."""
	staff = kind == "staff"
	return {
		"enabled": 1,
		"kind": kind,
		"retention_hours": _retention(settings),
		"poll_seconds": max(3, cint(settings.poll_seconds) or 8),
		"realtime": cint(settings.realtime),
		"edit_minutes": cint(settings.allow_edit_minutes),
		"max_bytes": int(flt(settings.max_attachment_mb or 1.5) * 1024 * 1024),
		"max_mb": flt(settings.max_attachment_mb or 1.5),
		"allow_groups": 1 if _can_create_group(settings, user, kind) else 0,
		"max_group_members": cint(settings.max_group_members) or 100,
		"mailbox_api": (settings.mailbox_api or "").strip() if staff else "",
		"mailbox_url": (settings.mailbox_url or "").strip() if staff else "",
	}


def boot_session(bootinfo):
	"""Tell the desk whether to start the chat panel, so non-participants never poll."""
	user = frappe.session.user
	if not user or user == "Guest":
		return
	try:
		settings = get_settings()
		kind = _enabled(settings) and _kind(settings, user)
	except Exception:
		frappe.log_error("Daily Chat boot failed")
		return
	if kind:
		bootinfo.daily_chat = _client_config(settings, user, kind)


# ---------------------------------------------------------------- rooms


def _direct_name(settings, a, b):
	if a == b:
		return "s" + _key(settings, a)
	a, b = sorted((a, b))
	return "p" + _key(settings, f"{a}:{b}")


def _ensure_direct(settings, me, other):
	"""Get or create the Direct room of two users (or the Self room when they're the same)."""
	name = _direct_name(settings, me, other)
	if frappe.db.exists(ROOM, name):
		return name
	members = [{"user": me}] if me == other else [{"user": me}, {"user": other}]
	try:
		frappe.get_doc(
			{
				"doctype": ROOM,
				"room_type": "Self" if me == other else "Direct",
				"created_by": me,
				"members": members,
			}
		).insert(ignore_permissions=True, set_name=name)
	except frappe.DuplicateEntryError:
		# Another request (e.g. the other user's tab) created it at the same time.
		frappe.clear_last_message()
	return name


def _my_rooms(settings, account, now, kind="staff"):
	"""Every room the user is a member of, with what the panel needs to list it.
	Portal viewers don't get other people's logins as subtitles."""
	rows = frappe.db.sql(
		"""SELECT r.name, r.room_type, r.title, r.description, m.is_admin
		FROM `tabDaily Chat Room Member` m
		JOIN `tabDaily Chat Room` r ON r.name = m.parent
		WHERE m.parenttype = 'Daily Chat Room' AND m.user = %s""",
		account,
		as_dict=True,
	)
	rooms = {}
	for r in rows:
		rooms[r.name] = {
			"id": r.name,
			"type": r.room_type.lower(),
			"label": r.title or "",
			"self": r.room_type == "Self",
			"team": r.room_type in ("Group", "Channel"),
			"channel": r.room_type == "Channel",
			"description": r.description or "",
			"admin": cint(r.is_admin),
		}

	direct = [k for k, r in rooms.items() if r["type"] == "direct"]
	if direct:
		for p in frappe.db.sql(
			f"""SELECT m.parent, u.name AS login, u.full_name, u.user_image, u.last_active,
				u.enabled, u.user_type, {ALLOWED_SQL} AS allowed
			FROM `tabDaily Chat Room Member` m JOIN `tabUser` u ON u.name = m.user
			WHERE m.parenttype = 'Daily Chat Room' AND m.parent IN %(rooms)s AND m.user <> %(me)s""",
			{"rooms": tuple(direct), "me": account, "portal_roles": _portal_roles(settings)},
			as_dict=True,
		):
			rooms[p.parent].update(
				{
					"label": p.full_name or p.login,
					"peer": p.login,
					"sub": p.login if kind == "staff" else "",
					"portal": 1 if p.user_type == "Website User" else 0,
					"image": p.user_image or "",
					"online": _online(p.last_active, now),
					"inactive": 0 if p.enabled and p.allowed else 1,
				}
			)

	groups = [k for k, r in rooms.items() if r["team"]]
	if groups:
		for g in frappe.db.sql(
			"""SELECT parent, COUNT(*) AS size FROM `tabDaily Chat Room Member`
			WHERE parenttype = 'Daily Chat Room' AND parent IN %(rooms)s GROUP BY parent""",
			{"rooms": tuple(groups)},
			as_dict=True,
		):
			rooms[g.parent]["size"] = g.size
	return rooms


def _members(room):
	return frappe.get_all(
		MEMBER,
		filters={"parent": room, "parenttype": ROOM},
		fields=["user", "is_admin"],
		order_by="idx asc",
	)


def _can_create_group(settings, user, kind):
	"""Only staff create groups; portal users are added by staff."""
	if kind != "staff":
		return False
	return bool(cint(settings.allow_user_groups) or "System Manager" in frappe.get_roles(user))


def _can_manage(room_info, account, kind):
	if kind != "staff":
		return False
	return bool(room_info.get("admin") or "System Manager" in frappe.get_roles(account))


def _notify(settings, room, kind, users=None):
	"""Tell members' open tabs that a room changed. The event carries no content: the client
	calls `sync`, which checks access again."""
	if not cint(settings.realtime):
		return
	if users is None:
		users = [m.user for m in _members(room)]
	for user in dict.fromkeys(users):
		frappe.publish_realtime("daily_chat", {"room": room, "kind": kind}, user=user, after_commit=True)


# ---------------------------------------------------------------- helpers


def _clean(value, size):
	if not isinstance(value, str) or len(value) > size:
		frappe.throw(_("Check the message length or the attachment size"))
	return value.strip()


def _user_list(value, size=200):
	if value in (None, ""):
		return []
	if not isinstance(value, list) or len(value) > size:
		frappe.throw(_("Invalid request"))
	return [_clean(u, 140) for u in value if u]


def _decode_media(media, filename, max_bytes):
	ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
	if ext not in SIGNATURES:
		frappe.throw(_("This attachment type is not allowed"))
	try:
		content = base64.b64decode(media, validate=True)
	except (binascii.Error, ValueError):
		frappe.throw(_("This attachment type is not allowed"))
	if len(content) < 18 or not content.startswith(SIGNATURES[ext]):
		frappe.throw(_("This attachment type is not allowed"))
	if ext == "webp" and content[8:12] != b"WEBP":
		frappe.throw(_("This attachment type is not allowed"))
	if len(content) > max_bytes:
		frappe.throw(_("The attachment is larger than allowed"))
	return content


# ---------------------------------------------------------------- API


@frappe.whitelist(methods=["POST"])
def chat(action="sync", payload=None):
	account = frappe.session.user
	if not account or account == "Guest":
		frappe.throw(_("Please log in"), frappe.PermissionError)

	settings = get_settings()
	kind = _enabled(settings) and _kind(settings, account)
	if not kind:
		return {"enabled": False}

	try:
		data = json.loads(payload or "{}")
	except ValueError:
		frappe.throw(_("Invalid request"))
	if not isinstance(data, dict):
		frappe.throw(_("Invalid request"))
	if action not in ACTIONS:
		frappe.throw(_("Invalid request"))

	if action == "boot":
		return {"enabled": True, "config": _client_config(settings, account, kind)}

	now = now_datetime()
	rooms = _my_rooms(settings, account, now, kind)
	if not any(r["self"] for r in rooms.values()):
		_ensure_direct(settings, account, account)
		rooms = _my_rooms(settings, account, now, kind)

	room = _clean(data.get("room") or "", 45)
	if room and room not in rooms:
		room = ""
	if action in ROOM_ACTIONS and not room:
		frappe.throw(_("This conversation is not available to you"))

	args = {"rooms": tuple(rooms), "user": account, "now": now, "room": room}
	# Messages the user may see: in their rooms, already created and not expired.
	live = """ FROM `tabDaily Chat Message` m
		WHERE m.room IN %(rooms)s AND m.creation <= %(now)s
		AND (m.expires_on IS NULL OR m.expires_on > %(now)s) """

	if action == "sound":
		return _sound(account, data)
	if action == "users":
		return _users(settings, account, kind, data, now)
	if action == "open":
		return _open(settings, account, kind, data, now)
	if action == "search":
		return _search(data, args, live)
	if action == "group_create":
		return _group_create(settings, account, kind, data, now)
	if action == "channels":
		return _channels(kind, rooms, data)
	if action == "channel_join":
		return _channel_join(settings, account, kind, rooms, data, now)
	if action == "react":
		return _react(settings, account, data, args, live)
	if action in ("group_update", "group_leave", "group_info"):
		return _group(settings, action, account, kind, rooms[room], data, now)
	if action == "send":
		return _send(settings, account, rooms[room], data, args, live, now)
	if action in ("edit", "delete"):
		return _edit_or_delete(settings, action, account, data, args, live, now)
	if action in ("media", "read"):
		return _media_or_read(settings, action, account, data, args, live)
	return _sync(settings, account, kind, rooms, room, data, args, live, now)


def _sound(account, data):
	choice = data.get("value")
	if choice not in ("on", "off"):
		frappe.throw(_("Choose to turn the sound on or off"))
	frappe.defaults.set_user_default(SOUND_KEY, choice, account)
	return {"enabled": True, "sound": choice}


def _users(settings, account, kind, data, now):
	"""Search people to chat with. Staff find everyone who may chat; portal users find staff only."""
	q = _clean(data.get("q") or "", 90)
	params = {
		"excluded": (*_excluded(settings), account),
		"limit": USER_LIMIT,
		"portal_roles": _portal_roles(settings),
	}
	conditions = ALLOWED_SQL if kind == "staff" else "u.user_type = 'System User'"
	if q:
		conditions += " AND (u.full_name LIKE %(q)s OR u.name LIKE %(q)s OR u.email LIKE %(q)s)"
		params["q"] = _like(q)
	rows = frappe.db.sql(
		f"""SELECT u.name, u.full_name, u.user_image, u.last_active, u.user_type
		FROM `tabUser` u
		WHERE u.enabled = 1 AND u.name NOT IN %(excluded)s AND {conditions}
		ORDER BY u.full_name, u.name LIMIT %(limit)s""",
		params,
		as_dict=True,
	)
	return {
		"enabled": True,
		"q": q,
		"users": [
			{
				"user": r.name,
				"label": r.full_name or r.name,
				"sub": r.name if kind == "staff" else "",
				"portal": 1 if r.user_type == "Website User" else 0,
				"image": r.user_image or "",
				"online": _online(r.last_active, now),
			}
			for r in rows
		],
	}


def _open(settings, account, kind, data, now):
	other = _clean(data.get("user") or "", 140)
	if other != account:
		other_kind = _kind(settings, other)
		# Portal users may only start chats with staff.
		if not other_kind or (kind == "portal" and other_kind != "staff"):
			frappe.throw(_("This user can't receive messages"))
	name = _ensure_direct(settings, account, other)
	return {"enabled": True, "room": _my_rooms(settings, account, now, kind).get(name)}


def _search(data, args, live):
	q = _clean(data.get("q") or "", 90)
	if len(q) < 2:
		return {"enabled": True, "q": q, "results": []}
	args["q"] = _like(q)
	room_filter = " AND m.room = %(room)s" if args["room"] else ""
	rows = frappe.db.sql(
		"SELECT m.name, m.room, m.creation, m.sender, m.sender_label, m.message, m.thread_root"
		+ live
		+ room_filter
		+ f" AND m.message LIKE %(q)s ORDER BY m.creation DESC LIMIT {SEARCH_LIMIT}",
		args,
		as_dict=True,
	)
	results = []
	for r in rows:
		text = r.message or ""
		at = text.lower().find(q.lower())
		start = max(0, at - 40) if at > 0 else 0
		snippet = ("…" if start else "") + text[start : start + 140]
		results.append(
			{
				"id": r.name,
				"room": r.room,
				"at": str(r.creation),
				"mine": r.sender == args["user"],
				"sender": r.sender_label or r.sender,
				"text": snippet,
				"thread": r.thread_root or "",
			}
		)
	return {"enabled": True, "q": q, "results": results}


def _check_group_users(settings, users):
	for user in users:
		if not _is_participant(settings, user):
			frappe.throw(_("{0} can't be added to a group").format(user))


def _group_create(settings, account, kind, data, now):
	if not _can_create_group(settings, account, kind):
		frappe.throw(_("You are not allowed to create groups"), frappe.PermissionError)
	room_type = "Channel" if data.get("type") == "Channel" else "Group"
	title = _clean(data.get("title") or "", 80)
	if not title:
		frappe.throw(_("Enter a name"))
	users = list(dict.fromkeys(u for u in _user_list(data.get("users")) if u != account))
	# Channels are open to all staff, so only groups have a size limit.
	if room_type == "Group" and len(users) + 1 > (cint(settings.max_group_members) or 100):
		frappe.throw(_("A group can have at most {0} members").format(settings.max_group_members))
	_check_group_users(settings, users)
	doc = frappe.get_doc(
		{
			"doctype": ROOM,
			"room_type": room_type,
			"title": title,
			"description": _clean(data.get("description") or "", 280),
			"created_by": account,
			"members": [{"user": account, "is_admin": 1}] + [{"user": u} for u in users],
		}
	)
	doc.insert(ignore_permissions=True, set_name="g" + frappe.generate_hash(length=12))
	_notify(settings, doc.name, "rooms", [account, *users])
	return {"enabled": True, "room": _my_rooms(settings, account, now, kind).get(doc.name)}


def _group_info(settings, account, kind, info):
	members = _members(info["id"])
	people = {
		u.name: u
		for u in frappe.get_all(
			"User",
			filters={"name": ("in", [m.user for m in members])},
			fields=["name", "full_name", "user_type"],
		)
	}
	staff = kind == "staff"
	rows = []
	for m in members:
		person = people.get(m.user) or frappe._dict(full_name=m.user, user_type="")
		rows.append(
			{
				# Portal viewers don't get other members' logins.
				"user": m.user if staff or m.user == account else "",
				"label": person.full_name or (m.user if staff else _("Member")),
				"portal": 1 if person.user_type == "Website User" else 0,
				"admin": cint(m.is_admin),
				"me": m.user == account,
			}
		)
	return {
		"enabled": True,
		"room": info["id"],
		"title": info["label"],
		"description": info.get("description") or "",
		"channel": 1 if info.get("channel") else 0,
		"can_manage": 1 if _can_manage(info, account, kind) else 0,
		"members": rows,
	}


def _channels(kind, rooms, data):
	"""Channels the user isn't in yet. Portal users can't browse channels."""
	if kind != "staff":
		return {"enabled": True, "channels": []}
	q = _clean(data.get("q") or "", 90)
	params = {"mine": tuple(rooms) or ("",), "limit": CHANNEL_LIMIT}
	conditions = ""
	if q:
		conditions = " AND (r.title LIKE %(q)s OR r.description LIKE %(q)s)"
		params["q"] = _like(q)
	rows = frappe.db.sql(
		f"""SELECT r.name, r.title, r.description,
			(SELECT COUNT(*) FROM `tabDaily Chat Room Member` m
				WHERE m.parent = r.name AND m.parenttype = 'Daily Chat Room') AS size
		FROM `tabDaily Chat Room` r
		WHERE r.room_type = 'Channel' AND r.name NOT IN %(mine)s {conditions}
		ORDER BY size DESC, r.title LIMIT %(limit)s""",
		params,
		as_dict=True,
	)
	return {
		"enabled": True,
		"q": q,
		"channels": [
			{"id": r.name, "label": r.title, "description": r.description or "", "size": r.size} for r in rows
		],
	}


def _channel_join(settings, account, kind, rooms, data, now):
	if kind != "staff":
		frappe.throw(_("You can't join channels"), frappe.PermissionError)
	channel = _clean(data.get("channel") or "", 45)
	if not channel or frappe.db.get_value(ROOM, channel, "room_type") != "Channel":
		frappe.throw(_("This channel doesn't exist"))
	if channel not in rooms:
		doc = frappe.get_doc(ROOM, channel)
		doc.append("members", {"user": account})
		doc.save(ignore_permissions=True)
		_notify(settings, channel, "rooms", [account])
	return {"enabled": True, "room": _my_rooms(settings, account, now, kind).get(channel)}


def _group(settings, action, account, kind, info, data, now):
	if not info["team"]:
		frappe.throw(_("This conversation is not a group"))
	room = info["id"]
	if action == "group_info":
		return _group_info(settings, account, kind, info)

	doc = frappe.get_doc(ROOM, room)
	before = [m.user for m in doc.members]
	if action == "group_leave":
		doc.members = [m for m in doc.members if m.user != account]
	else:
		if not _can_manage(info, account, kind):
			frappe.throw(_("Only group admins can change the group"), frappe.PermissionError)
		title = _clean(data.get("title") or "", 80)
		if title:
			doc.title = title
		if "description" in data:
			doc.description = _clean(data.get("description") or "", 280)
		remove = set(_user_list(data.get("remove")))
		admins = set(_user_list(data.get("admins")))
		current = set(before)
		add = [u for u in dict.fromkeys(_user_list(data.get("add"))) if u not in current]
		_check_group_users(settings, add)
		doc.members = [m for m in doc.members if m.user not in remove]
		for user in add:
			doc.append("members", {"user": user})
		if admins:
			for m in doc.members:
				m.is_admin = 1 if m.user in admins or m.user == account else 0
		if doc.room_type == "Group" and len(doc.members) > (cint(settings.max_group_members) or 100):
			frappe.throw(_("A group can have at most {0} members").format(settings.max_group_members))

	if not doc.members:
		# Nobody left: remove the group and its messages for good.
		from daily_chat.tasks import delete_room

		delete_room(room)
		return {"enabled": True, "left": True}
	if not any(m.is_admin for m in doc.members):
		# Promote a staff member when possible: portal users can't manage groups.
		staff = [m for m in doc.members if _kind(settings, m.user) == "staff"]
		(staff or doc.members)[0].is_admin = 1
	for i, m in enumerate(doc.members, 1):
		m.idx = i
	doc.save(ignore_permissions=True)
	# Old and new members: removed people's panels drop the room, added people's show it.
	_notify(settings, room, "rooms", before + [m.user for m in doc.members])
	if action == "group_leave":
		frappe.db.delete(READ, {"user": account, "room": room})
		return {"enabled": True, "left": True}
	return {"enabled": True, "room": _my_rooms(settings, account, now, kind).get(room)}


def _send(settings, account, info, data, args, live, now):
	room = info["id"]
	if info.get("inactive"):
		frappe.throw(_("This user can no longer receive messages"))
	body = _clean(data.get("text") or "", 2000)
	ref = _clean(data.get("ref") or "", 60)
	filename = _clean(data.get("file") or "", 100)
	nonce = _clean(data.get("nonce") or "", 70)
	media = data.get("media") or ""
	max_bytes = int(flt(settings.max_attachment_mb or 1.5) * 1024 * 1024)
	if not isinstance(media, str) or len(media) > (max_bytes * 4 // 3 + 8):
		frappe.throw(_("The attachment is larger than allowed"))
	if len(nonce) < 16 or not nonce.replace("-", "").isalnum() or not (body or media):
		frappe.throw(_("Write a message or choose an attachment"))

	content = _decode_media(media, filename, max_bytes) if media else None
	if not content:
		filename = ""

	if ref:
		args["ref"] = ref
		if not frappe.db.sql("SELECT m.name" + live + " AND m.room = %(room)s AND m.name = %(ref)s", args):
			frappe.throw(_("The original message has expired. Cancel the quote and send again."))

	# A thread reply: the root must be a live top-level message of this room.
	thread = _clean(data.get("thread") or "", 60)
	if thread:
		args["thread"] = thread
		root = frappe.db.sql(
			"SELECT m.name, m.thread_root"
			+ live
			+ " AND m.room = %(room)s AND m.name = %(thread)s AND m.deleted = 0",
			args,
			as_dict=True,
		)
		if not root or root[0].thread_root:
			frappe.throw(_("This thread is no longer available"))

	# Mentions count only for members of the room (and never yourself).
	wanted = set(_user_list(data.get("mentions"), MENTION_LIMIT))
	mentioned = sorted(wanted & {m.user for m in _members(room)} - {account}) if wanted else []

	ident = "msg-" + _key(settings, f"{account}:{nonce}")
	if frappe.db.exists(MESSAGE, ident):
		return {"enabled": True, "sent": ident}

	recent = frappe.db.count(MESSAGE, {"sender": account, "creation": (">", add_to_date(now, minutes=-1))})
	if recent >= cint(settings.messages_per_minute or 30):
		frappe.throw(_("Please wait a moment before sending again"))

	hours = _retention(settings)
	doc = frappe.get_doc(
		{
			"doctype": MESSAGE,
			"room": room,
			"sender": account,
			"sender_label": frappe.db.get_value("User", account, "full_name") or account,
			"expires_on": add_to_date(now, hours=hours) if hours else None,
			"message": body,
			"reply_to": ref,
			"file_name": filename,
			"thread_root": thread or None,
			"mentions": json.dumps(mentioned) if mentioned else None,
			**dict(zip(("link_doctype", "link_name"), _find_document(body, account), strict=True)),
		}
	)
	doc.insert(ignore_permissions=True, set_name=ident)
	if thread:
		# `modified` moves so clients that loaded the root pick up the new count.
		frappe.db.sql(
			"""UPDATE `tabDaily Chat Message`
			SET reply_count = reply_count + 1, last_reply_on = %(now)s, modified = %(now)s
			WHERE name = %(thread)s""",
			{"now": now, "thread": thread},
		)

	if content:
		file_doc = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": filename,
				"content": content,
				"is_private": 1,
				"attached_to_doctype": MESSAGE,
				"attached_to_name": doc.name,
				"attached_to_field": "attachment",
			}
		)
		file_doc.save(ignore_permissions=True)
		doc.db_set("attachment", file_doc.file_url, update_modified=False)

	_notify(settings, room, "message")
	_mention_notifications(settings, account, info, doc, mentioned)
	return {"enabled": True, "sent": ident}


def _mention_notifications(settings, account, info, doc, mentioned):
	"""A Notification Log (the desk bell) for each mentioned staff member. It holds no message
	text, so disappearing messages don't linger in notifications or emails."""
	where = frappe.utils.escape_html(info["label"]) if info["team"] else _("a direct chat")
	for user in mentioned:
		if _kind(settings, user) != "staff":
			continue
		frappe.get_doc(
			{
				"doctype": "Notification Log",
				"for_user": user,
				"from_user": account,
				"type": "Mention",
				"subject": _("{0} mentioned you in {1}").format(
					frappe.utils.escape_html(doc.sender_label), where
				),
				"link": f"/app?dc_room={doc.room}&dc_msg={doc.name}"
				+ (f"&dc_thread={doc.thread_root}" if doc.thread_root else ""),
			}
		).insert(ignore_permissions=True)


def _react(settings, account, data, args, live):
	"""Toggle one emoji reaction of the user on a message."""
	args["id"] = _clean(data.get("id") or "", 60)
	emoji = data.get("emoji")
	if emoji not in REACTIONS:
		frappe.throw(_("This reaction is not available"))
	found = frappe.db.sql(
		"SELECT m.name, m.deleted" + live + " AND m.room = %(room)s AND m.name = %(id)s",
		args,
		as_dict=True,
	)
	if not found:
		return {"enabled": True, "expired": True}
	if found[0].deleted:
		frappe.throw(_("This message was deleted"))
	message = found[0].name
	name = "rx-" + _key(settings, f"{message}:{account}:{emoji}")
	if frappe.db.exists(REACTION, name):
		frappe.db.delete(REACTION, {"name": name})
		on = False
	else:
		try:
			frappe.get_doc({"doctype": REACTION, "message": message, "user": account, "emoji": emoji}).insert(
				ignore_permissions=True, set_name=name
			)
		except frappe.DuplicateEntryError:
			frappe.clear_last_message()
		on = True
	frappe.db.sql(
		"UPDATE `tabDaily Chat Message` SET modified = %s WHERE name = %s", (now_datetime(), message)
	)
	_notify(settings, args["room"], "update")
	return {"enabled": True, "reacted": on}


def _remove_files(message):
	for name in frappe.get_all(
		"File", filters={"attached_to_doctype": MESSAGE, "attached_to_name": message}, pluck="name"
	):
		frappe.delete_doc("File", name, ignore_permissions=True, delete_permanently=True)


def _edit_or_delete(settings, action, account, data, args, live, now):
	"""Senders edit (within the edit window) or delete their own messages; System Managers
	can delete any. Deleting keeps a placeholder row so replies and counts stay consistent."""
	room = args["room"]
	args["id"] = _clean(data.get("id") or "", 60)
	found = frappe.db.sql(
		"SELECT m.name, m.sender, m.creation, m.deleted, m.attachment"
		+ live
		+ " AND m.room = %(room)s AND m.name = %(id)s",
		args,
		as_dict=True,
	)
	if not found:
		return {"enabled": True, "expired": True}
	row = found[0]
	if row.deleted:
		frappe.throw(_("This message was deleted"))

	if action == "edit":
		if row.sender != account:
			frappe.throw(_("You can only edit your own messages"), frappe.PermissionError)
		minutes = cint(settings.allow_edit_minutes)
		if minutes and now > add_to_date(row.creation, minutes=minutes):
			frappe.throw(_("This message can no longer be edited"))
		text = _clean(data.get("text") or "", 2000)
		if not text and not row.attachment:
			frappe.throw(_("Write a message or choose an attachment"))
		doctype, name = _find_document(text, account)
		frappe.db.set_value(
			MESSAGE,
			row.name,
			{"message": text, "edited_on": now, "link_doctype": doctype, "link_name": name},
		)
	else:
		if row.sender != account and "System Manager" not in frappe.get_roles(account):
			frappe.throw(_("You can only delete your own messages"), frappe.PermissionError)
		_remove_files(row.name)
		frappe.db.delete(REACTION, {"message": row.name})
		frappe.db.set_value(
			MESSAGE,
			row.name,
			{
				"message": "",
				"attachment": "",
				"file_name": "",
				"reply_to": "",
				"deleted": 1,
				"link_doctype": None,
				"link_name": None,
			},
		)
	_notify(settings, room, "update")
	return {"enabled": True, "updated": row.name}


def _media_or_read(settings, action, account, data, args, live):
	room = args["room"]
	args["id"] = _clean(data.get("id") or "", 60)
	found = frappe.db.sql(
		"SELECT m.name, m.creation, m.file_name, m.attachment"
		+ live
		+ " AND m.room = %(room)s AND m.name = %(id)s",
		args,
		as_dict=True,
	)
	if not found:
		return {"enabled": True, "expired": True}
	row = found[0]

	if action == "media":
		if not row.file_name or not row.attachment:
			frappe.throw(_("There is no attachment"))
		file_name = frappe.db.get_value(
			"File", {"file_url": row.attachment, "attached_to_doctype": MESSAGE, "attached_to_name": row.name}
		)
		if not file_name:
			return {"enabled": True, "expired": True}
		content = frappe.get_doc("File", file_name).get_content()
		if isinstance(content, str):
			content = content.encode()
		return {"enabled": True, "file": row.file_name, "media": base64.b64encode(content).decode()}

	cursor = "read-" + _key(settings, f"{account}:{room}")
	last = frappe.db.get_value(READ, cursor, "last_read", for_update=True)
	if not frappe.db.exists(READ, cursor):
		frappe.get_doc({"doctype": READ, "user": account, "room": room, "last_read": row.creation}).insert(
			ignore_permissions=True, set_name=cursor
		)
	elif not last or get_datetime(last) < get_datetime(row.creation):
		frappe.db.set_value(READ, cursor, "last_read", row.creation, update_modified=False)
	# The reader's other tabs update their unread counts.
	_notify(settings, room, "read", [account])
	return {"enabled": True, "seen": True}


def _mention_like(account):
	"""LIKE pattern matching `account` inside the JSON list in Daily Chat Message.mentions."""
	text = json.dumps(account).replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
	return f"%{text}%"


def _sync(settings, account, kind, rooms, room, data, args, live, now):
	result = {"enabled": True, "messages": [], "room": room, "as_of": str(now)}
	result["sound"] = "off" if frappe.defaults.get_user_default(SOUND_KEY, account) == "off" else "on"

	args["me_like"] = _mention_like(account)
	# Thread replies count only for people in the thread (its author or a replier).
	stats = frappe.db.sql(
		"""SELECT m.room AS channel, MAX(m.creation) AS latest,
			MAX(CASE WHEN m.sender <> %(user)s THEN m.creation ELSE NULL END) AS incoming,
			SUM(CASE WHEN m.sender <> %(user)s AND m.creation > COALESCE(r.last_read, '2000-01-01')
				THEN 1 ELSE 0 END) AS unread,
			SUM(CASE WHEN m.sender <> %(user)s AND m.creation > COALESCE(r.last_read, '2000-01-01')
				AND m.mentions LIKE %(me_like)s THEN 1 ELSE 0 END) AS mentioned
		FROM `tabDaily Chat Message` m
		LEFT JOIN `tabDaily Chat Read` r ON r.user = %(user)s AND r.room = m.room
		WHERE m.room IN %(rooms)s AND m.creation <= %(now)s
			AND (m.expires_on IS NULL OR m.expires_on > %(now)s)
			AND (COALESCE(m.thread_root, '') = '' OR EXISTS (
				SELECT 1 FROM `tabDaily Chat Message` t WHERE t.sender = %(user)s
				AND (t.name = m.thread_root OR t.thread_root = m.thread_root)))
		GROUP BY m.room""",
		args,
		as_dict=True,
	)
	for stat in stats:
		r = rooms[stat.channel]
		r["unread"] = int(stat.unread or 0)
		r["mentioned"] = int(stat.mentioned or 0)
		r["latest"] = str(stat.latest)
		if stat.incoming:
			r["incoming"] = str(stat.incoming)
	# Direct chats without live messages stay hidden until opened (search people to start one).
	result["rooms"] = [
		r for r in rooms.values() if r["type"] != "direct" or r.get("latest") or r["id"] == room
	]
	if not room:
		return result

	before = _clean(data.get("before") or str(now), 30)
	try:
		args["before"] = get_datetime(before)
	except Exception:
		frappe.throw(_("Invalid request"))
	edit_until = _edit_cutoff(settings, now)

	# The main stream has top-level messages; a thread view has the replies of one root.
	scope = " AND COALESCE(m.thread_root, '') = ''"
	thread = _clean(data.get("thread") or "", 60)
	if thread:
		args["thread"] = thread
		root = frappe.db.sql(
			MESSAGE_COLUMNS + live + " AND m.room = %(room)s AND m.name = %(thread)s" + scope,
			args,
			as_dict=True,
		)
		if not root:
			result["thread"] = ""
			return result
		result["thread"] = thread
		result["root"] = _messages(root, account, edit_until, kind)[0]
		scope = " AND m.thread_root = %(thread)s"

	rows = frappe.db.sql(
		MESSAGE_COLUMNS
		+ live
		+ scope
		+ f""" AND m.room = %(room)s AND m.creation < %(before)s
		ORDER BY m.creation DESC, m.name DESC LIMIT {PAGE_SIZE + 1}""",
		args,
		as_dict=True,
	)
	result["more"] = len(rows) > PAGE_SIZE
	result["messages"] = _messages(rows[:PAGE_SIZE], account, edit_until, kind)

	# Edits, deletes, reactions and reply counts since the client's last sync, for messages
	# older than this page.
	since = _clean(data.get("since") or "", 30)
	if since:
		try:
			args["since"] = get_datetime(since)
		except Exception:
			frappe.throw(_("Invalid request"))
		changed = frappe.db.sql(
			MESSAGE_COLUMNS
			+ live
			+ scope
			+ f""" AND m.room = %(room)s AND m.modified > %(since)s AND m.creation < %(before)s
			ORDER BY m.modified DESC LIMIT {PAGE_SIZE}""",
			args,
			as_dict=True,
		)
		result["updates"] = _messages(changed, account, edit_until, kind)
	return result


MESSAGE_COLUMNS = """SELECT m.name, m.creation, m.sender, m.sender_label, m.message, m.reply_to,
	m.file_name, m.edited_on, m.deleted, m.thread_root, m.reply_count, m.last_reply_on, m.mentions,
	m.link_doctype, m.link_name,
	TIMESTAMPDIFF(MICROSECOND, %(now)s, m.expires_on) AS remaining"""


def _edit_cutoff(settings, now):
	"""Messages created after this can still be edited (None: no limit)."""
	minutes = cint(settings.allow_edit_minutes)
	return add_to_date(now, minutes=-minutes) if minutes else None


def _reactions(names, account):
	"""{message: [{e: emoji, n: count, mine: 0/1}]} in the order of REACTIONS."""
	found = {}
	if not names:
		return found
	for row in frappe.db.sql(
		"""SELECT message, emoji, COUNT(*) AS n, MAX(user = %(me)s) AS mine
		FROM `tabDaily Chat Reaction` WHERE message IN %(names)s GROUP BY message, emoji""",
		{"names": tuple(names), "me": account},
		as_dict=True,
	):
		found.setdefault(row.message, []).append({"e": row.emoji, "n": row.n, "mine": cint(row.mine)})
	order = {e: i for i, e in enumerate(REACTIONS)}
	for items in found.values():
		items.sort(key=lambda x: order.get(x["e"], 99))
	return found


def _messages(rows, account, edit_until, kind="staff"):
	reactions = _reactions([r.name for r in rows if not r.deleted], account)
	cards = _cards(rows, account, kind)
	mention = json.dumps(account)
	result = []
	for item in rows:
		mine = item.sender == account
		deleted = bool(item.deleted)
		result.append(
			{
				"id": item.name,
				"at": str(item.creation),
				"ms": None if item.remaining is None else int(item.remaining / 1000),
				"mine": mine,
				"sender": item.sender_label or item.sender,
				"text": "" if deleted else item.message or "",
				"ref": "" if deleted else item.reply_to or "",
				"file": "" if deleted else item.file_name or "",
				"edited": 1 if item.edited_on and not deleted else 0,
				"deleted": 1 if deleted else 0,
				"editable": 1
				if mine and not deleted and (edit_until is None or get_datetime(item.creation) > edit_until)
				else 0,
				"thread": item.thread_root or "",
				"replies": cint(item.reply_count),
				"last_reply": str(item.last_reply_on) if item.last_reply_on else "",
				"mentions_me": 1 if not deleted and mention in (item.mentions or "") else 0,
				"reactions": reactions.get(item.name, []),
				"card": cards.get(item.name),
			}
		)
	return result


# ---------------------------------------------------------------- document cards


def _doctype_for_route(route):
	"""Desk routes are the DocType name lower-cased with dashes for spaces (frappe.router.slug)."""
	found = frappe.db.sql(
		"""SELECT name FROM `tabDocType`
		WHERE LOWER(REPLACE(name, ' ', '-')) = %s AND istable = 0 AND issingle = 0 LIMIT 1""",
		route,
		pluck=True,
	)
	return found[0] if found else None


def _site_hosts():
	hosts = {urlparse(frappe.utils.get_url()).netloc}
	request = getattr(frappe.local, "request", None)
	if request is not None and request.host:
		hosts.add(request.host)
	return hosts


def _find_document(text, account):
	"""The first document of this site linked in `text` that the sender may read."""
	hosts = None
	for match in DOC_LINK.finditer(text or ""):
		netloc, route, name = match.groups()
		if netloc:
			hosts = hosts or _site_hosts()
			if netloc not in hosts:
				continue
		doctype = _doctype_for_route(route)
		name = unquote(name.rstrip(".,;:!)"))
		if not doctype or not name or len(name) > 140:
			continue
		if _readable(doctype, name, account):
			return doctype, name
	return None, None


def _readable(doctype, name, user):
	try:
		return bool(
			frappe.db.exists(doctype, name) and frappe.has_permission(doctype, "read", doc=name, user=user)
		)
	except Exception:
		frappe.clear_last_message()
		return False


def _cards(rows, account, kind):
	"""Card data per message, only for documents the viewer may read. Portal users get none."""
	if kind != "staff":
		return {}
	cards, cache = {}, {}
	for row in rows:
		if not row.link_doctype or not row.link_name or row.deleted:
			continue
		key = (row.link_doctype, row.link_name)
		if key not in cache:
			cache[key] = _card(*key, account)
		if cache[key]:
			cards[row.name] = cache[key]
	return cards


def _card(doctype, name, account):
	if not _readable(doctype, name, account):
		return None
	meta = frappe.get_meta(doctype)
	fields = ["name", "docstatus"]
	if meta.title_field and meta.has_field(meta.title_field):
		fields.append(meta.title_field)
	if meta.has_field("status"):
		fields.append("status")
	row = frappe.db.get_value(doctype, name, fields, as_dict=True)
	if not row:
		return None
	status = row.get("status") or ""
	if not status and meta.is_submittable:
		status = {0: "Draft", 1: "Submitted", 2: "Cancelled"}.get(row.docstatus, "")
	key = status.lower()
	color = "green" if key in GREEN else "red" if key in RED else "gray" if key == "draft" else "blue"
	title = row.get(meta.title_field) if meta.title_field else None
	return {
		"doctype": _(doctype),
		"name": name,
		"title": str(title or name),
		"status": _(status) if status else "",
		"color": color if status else "",
		"url": f"/app/{doctype.lower().replace(' ', '-')}/{quote(name, safe='')}",
	}
