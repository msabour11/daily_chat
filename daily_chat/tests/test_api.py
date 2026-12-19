# Copyright (c) 2026, Digital Plus and contributors
# For license information, please see license.txt

import base64
import json
import uuid
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_to_date, now_datetime

from daily_chat import api, tasks

PNG = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"\0" * 32).decode()
PORTAL_ROLE = "Daily Chat Test Portal"


def _user(email, user_type="System User", enabled=1):
	if not frappe.db.exists("User", email):
		frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": email.split("@")[0],
				"send_welcome_email": 0,
				"user_type": user_type,
			}
		).insert(ignore_permissions=True)
	frappe.db.set_value("User", email, {"enabled": enabled, "user_type": user_type})
	return email


def call(as_user, action, **data):
	frappe.set_user(as_user)
	try:
		return api.chat(action, json.dumps(data))
	finally:
		frappe.set_user("Administrator")


def send(as_user, room, text="hello", **extra):
	return call(as_user, "send", room=room, text=text, nonce=uuid.uuid4().hex, **extra)


SETTINGS_FIELDS = (
	"enabled",
	"retention_hours",
	"allow_user_groups",
	"max_group_members",
	"messages_per_minute",
	"allow_edit_minutes",
	"realtime",
)


class TestDailyChat(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		# purge_expired commits mid-test, so changed settings would stay on the site: keep the
		# original values and put them back in tearDownClass.
		saved = frappe.get_single("Daily Chat Settings")
		cls.saved_settings = {f: saved.get(f) for f in SETTINGS_FIELDS}
		cls.saved_roles = [r.role for r in saved.website_roles]
		cls.a = _user("dc_a@example.com")
		cls.b = _user("dc_b@example.com")
		cls.c = _user("dc_c@example.com")
		cls.web = _user("dc_web@example.com", user_type="Website User")
		cls.off = _user("dc_off@example.com", enabled=0)
		if not frappe.db.exists("Role", PORTAL_ROLE):
			frappe.get_doc({"doctype": "Role", "role_name": PORTAL_ROLE, "desk_access": 0}).insert(
				ignore_permissions=True
			)
		cls.cust = _user("dc_cust@example.com", user_type="Website User")
		cls.cust2 = _user("dc_cust2@example.com", user_type="Website User")
		for login in (cls.cust, cls.cust2):
			if PORTAL_ROLE not in frappe.get_roles(login):
				frappe.get_doc("User", login).add_roles(PORTAL_ROLE)

	@classmethod
	def tearDownClass(cls):
		# Roll back first: the commit below must save only the settings restore, not the test
		# users, rooms and logs still uncommitted (FrappeTestCase rolls back only after this).
		frappe.db.rollback()
		settings = frappe.get_single("Daily Chat Settings")
		settings.update(cls.saved_settings)
		settings.set("website_roles", [{"role": r} for r in cls.saved_roles])
		settings.save(ignore_permissions=True)
		frappe.db.commit()  # nosemgrep: the restore must survive the test rollback
		frappe.clear_document_cache("Daily Chat Settings", "Daily Chat Settings")
		super().tearDownClass()

	def setUp(self):
		# purge_expired commits, so rooms from earlier runs can survive the test rollback.
		users = (self.a, self.b, self.c, self.web, self.off, self.cust, self.cust2)
		rooms = frappe.db.sql(
			"SELECT DISTINCT parent FROM `tabDaily Chat Room Member` WHERE user IN %s", [users], pluck=True
		)
		for room in rooms:
			tasks.delete_room(room)
		for name in frappe.get_all("Daily Chat Message", filters={"sender": ("in", users)}, pluck="name"):
			frappe.delete_doc("Daily Chat Message", name, force=True, delete_permanently=True)
		frappe.db.delete("Daily Chat Read", {"user": ("in", users)})
		frappe.db.delete("Notification Log", {"for_user": ("in", users), "link": ("like", "/app?dc_room=%")})
		settings = frappe.get_single("Daily Chat Settings")
		settings.update(
			{
				"enabled": 1,
				"retention_hours": 42,
				"allow_user_groups": 1,
				"max_group_members": 100,
				"messages_per_minute": 1000,
				"allow_edit_minutes": 0,
				"realtime": 1,
				"website_roles": [],
			}
		)
		settings.save(ignore_permissions=True)
		frappe.clear_document_cache("Daily Chat Settings", "Daily Chat Settings")

	def set_settings(self, **values):
		for k, v in values.items():
			frappe.db.set_single_value("Daily Chat Settings", k, v)
		frappe.clear_document_cache("Daily Chat Settings", "Daily Chat Settings")

	def set_portal_roles(self, *roles):
		settings = frappe.get_single("Daily Chat Settings")
		settings.set("website_roles", [{"role": r} for r in roles])
		settings.save(ignore_permissions=True)
		frappe.clear_document_cache("Daily Chat Settings", "Daily Chat Settings")

	# ------------------------------------------------------------ participants

	def test_non_participants_are_disabled(self):
		self.assertEqual(call(self.web, "sync"), {"enabled": False})
		self.assertEqual(call(self.off, "sync"), {"enabled": False})
		self.assertTrue(call(self.a, "sync")["enabled"])

	def test_self_room_created_on_sync(self):
		rooms = call(self.a, "sync")["rooms"]
		self.assertTrue(any(r["self"] for r in rooms))

	# ------------------------------------------------------------ direct

	def test_open_is_idempotent_and_private(self):
		first = call(self.a, "open", user=self.b)["room"]
		second = call(self.b, "open", user=self.a)["room"]
		self.assertEqual(first["id"], second["id"])
		room = first["id"]

		sent = send(self.a, room, "secret", file="x.png", media=PNG)["sent"]
		synced = call(self.b, "sync", room=room)
		self.assertEqual(synced["room"], room)
		self.assertEqual([m["text"] for m in synced["messages"]], ["secret"])
		self.assertEqual(synced["messages"][0]["file"], "x.png")
		self.assertEqual(next(r for r in synced["rooms"] if r["id"] == room)["unread"], 1)

		# A third user can't see, send to or download from the room.
		self.assertEqual(call(self.c, "sync", room=room)["room"], "")
		self.assertFalse(any(r["id"] == room for r in call(self.c, "sync")["rooms"]))
		with self.assertRaises(frappe.ValidationError):
			send(self.c, room)
		with self.assertRaises(frappe.ValidationError):
			call(self.c, "media", room=room, id=sent)
		self.assertTrue(call(self.b, "media", room=room, id=sent)["media"])

		call(self.b, "read", room=room, id=sent)
		synced = call(self.b, "sync")
		self.assertEqual(next(r for r in synced["rooms"] if r["id"] == room)["unread"], 0)

	def test_cannot_open_non_participant(self):
		with self.assertRaises(frappe.ValidationError):
			call(self.a, "open", user=self.web)

	# ------------------------------------------------------------ groups

	def test_group_lifecycle(self):
		room = call(self.a, "group_create", title="Ops", users=[self.b])["room"]
		gid = room["id"]
		self.assertEqual(room["size"], 2)
		self.assertTrue(room["admin"])
		send(self.a, gid, "welcome")
		self.assertEqual(len(call(self.b, "sync", room=gid)["messages"]), 1)

		# Only admins can edit.
		with self.assertRaises(frappe.PermissionError):
			call(self.b, "group_update", room=gid, add=[self.c])
		with self.assertRaises(frappe.ValidationError):
			call(self.c, "group_info", room=gid)

		call(self.a, "group_update", room=gid, add=[self.c], remove=[self.b])
		info = call(self.c, "group_info", room=gid)
		self.assertEqual({m["user"] for m in info["members"]}, {self.a, self.c})
		# The new member sees the history; the removed one loses access.
		self.assertEqual(len(call(self.c, "sync", room=gid)["messages"]), 1)
		self.assertEqual(call(self.b, "sync", room=gid)["room"], "")

		# When the last admin leaves, someone else becomes admin; the last one out deletes it.
		call(self.a, "group_leave", room=gid)
		self.assertTrue(call(self.c, "group_info", room=gid)["can_manage"])
		call(self.c, "group_leave", room=gid)
		self.assertFalse(frappe.db.exists("Daily Chat Room", gid))
		self.assertFalse(frappe.db.exists("Daily Chat Message", {"room": gid}))

	def test_group_limits(self):
		self.set_settings(max_group_members=2)
		with self.assertRaises(frappe.ValidationError):
			call(self.a, "group_create", title="Big", users=[self.b, self.c])
		with self.assertRaises(frappe.ValidationError):
			call(self.a, "group_create", title="Web", users=[self.web])
		self.set_settings(allow_user_groups=0)
		with self.assertRaises(frappe.PermissionError):
			call(self.a, "group_create", title="No", users=[self.b])

	# ------------------------------------------------------------ search

	def test_user_search(self):
		found = [u["user"] for u in call(self.a, "users", q="dc_")["users"]]
		self.assertIn(self.b, found)
		self.assertNotIn(self.a, found)
		self.assertNotIn(self.web, found)
		self.assertNotIn(self.off, found)

	def test_message_search_scope(self):
		ab = call(self.a, "open", user=self.b)["room"]["id"]
		bc = call(self.b, "open", user=self.c)["room"]["id"]
		send(self.a, ab, "pineapple for a and b")
		send(self.b, bc, "pineapple for b and c")
		texts = [r["text"] for r in call(self.a, "search", q="pineapple")["results"]]
		self.assertEqual(texts, ["pineapple for a and b"])
		self.assertEqual(len(call(self.b, "search", q="pineapple")["results"]), 2)
		self.assertEqual(len(call(self.b, "search", q="pineapple", room=bc)["results"]), 1)
		# Wildcards are matched literally.
		self.assertEqual(call(self.a, "search", q="%%")["results"], [])

		frappe.db.set_value(
			"Daily Chat Message", {"room": ab}, "expires_on", add_to_date(now_datetime(), hours=-1)
		)
		self.assertEqual(call(self.a, "search", q="pineapple")["results"], [])

	# ------------------------------------------------------------ retention

	def test_retention(self):
		room = call(self.a, "open", user=self.c)["room"]["id"]
		self.set_settings(retention_hours=0)
		kept = send(self.a, room, "forever")["sent"]
		self.assertIsNone(frappe.db.get_value("Daily Chat Message", kept, "expires_on"))
		self.assertIsNone(call(self.c, "sync", room=room)["messages"][0]["ms"])

		self.set_settings(retention_hours=42)
		gone = send(self.a, room, "short", file="y.png", media=PNG)["sent"]
		frappe.db.set_value("Daily Chat Message", gone, "expires_on", add_to_date(now_datetime(), hours=-1))
		tasks.purge_expired()
		self.assertTrue(frappe.db.exists("Daily Chat Message", kept))
		self.assertFalse(frappe.db.exists("Daily Chat Message", gone))
		self.assertFalse(frappe.db.exists("File", {"attached_to_name": gone}))

	# ------------------------------------------------------------ portal users

	def test_portal_users(self):
		# No roles configured: Website Users can't chat.
		self.assertEqual(call(self.cust, "sync"), {"enabled": False})
		self.set_portal_roles(PORTAL_ROLE)
		self.assertEqual(call(self.web, "sync"), {"enabled": False})
		config = call(self.cust, "boot")["config"]
		self.assertEqual(config["kind"], "portal")
		self.assertFalse(config["allow_groups"])
		self.assertEqual(call(self.a, "boot")["config"]["kind"], "staff")

		# Portal users find staff only; staff find portal users too.
		found = {u["user"] for u in call(self.cust, "users", q="dc_")["users"]}
		self.assertIn(self.a, found)
		self.assertNotIn(self.cust2, found)
		self.assertIn(self.cust, {u["user"] for u in call(self.a, "users", q="dc_")["users"]})

		# Portal users open chats with staff, not with each other.
		room = call(self.cust, "open", user=self.a)["room"]
		self.assertEqual(room["sub"], "")
		send(self.cust, room["id"], "need help")
		self.assertEqual(call(self.a, "sync", room=room["id"])["messages"][0]["text"], "need help")
		with self.assertRaises(frappe.ValidationError):
			call(self.cust, "open", user=self.cust2)
		self.assertTrue(call(self.a, "open", user=self.cust2)["room"]["portal"])

		# Staff add portal users to groups; portal users can't create or manage them.
		with self.assertRaises(frappe.PermissionError):
			call(self.cust, "group_create", title="Mine", users=[self.a])
		gid = call(self.a, "group_create", title="Support", users=[self.cust, self.cust2])["room"]["id"]
		info = call(self.cust, "group_info", room=gid)
		self.assertFalse(info["can_manage"])
		self.assertEqual({m["user"] for m in info["members"]}, {"", self.cust})
		with self.assertRaises(frappe.PermissionError):
			call(self.cust, "group_update", room=gid, remove=[self.a])

		# Taking the role away ends access, and staff see the chat as inactive.
		self.set_portal_roles()
		self.assertEqual(call(self.cust, "sync"), {"enabled": False})
		synced = call(self.a, "sync")
		self.assertTrue(next(r for r in synced["rooms"] if r["id"] == room["id"])["inactive"])
		with self.assertRaises(frappe.ValidationError):
			send(self.a, room["id"])

	# ------------------------------------------------------------ edit / delete

	def test_edit_and_delete(self):
		room = call(self.a, "open", user=self.b)["room"]["id"]
		mid = send(self.a, room, "first", file="z.png", media=PNG)["sent"]
		with self.assertRaises(frappe.PermissionError):
			call(self.b, "edit", room=room, id=mid, text="changed")
		with self.assertRaises(frappe.PermissionError):
			call(self.b, "delete", room=room, id=mid)

		since = call(self.b, "sync", room=room)["as_of"]
		call(self.a, "edit", room=room, id=mid, text="second")
		synced = call(self.b, "sync", room=room, since=since)
		msg = synced["messages"][0]
		self.assertEqual((msg["text"], msg["edited"], msg["editable"]), ("second", 1, 0))
		self.assertEqual([m["id"] for m in synced["updates"]], [mid])
		self.assertTrue(call(self.a, "sync", room=room)["messages"][0]["editable"])

		# The edit window.
		self.set_settings(allow_edit_minutes=5)
		frappe.db.set_value(
			"Daily Chat Message",
			mid,
			"creation",
			add_to_date(now_datetime(), minutes=-10),
			update_modified=False,
		)
		self.assertFalse(call(self.a, "sync", room=room)["messages"][0]["editable"])
		with self.assertRaises(frappe.ValidationError):
			call(self.a, "edit", room=room, id=mid, text="third")

		# Delete clears the content and removes the file.
		call(self.a, "delete", room=room, id=mid)
		msg = call(self.b, "sync", room=room)["messages"][0]
		self.assertEqual((msg["deleted"], msg["text"], msg["file"]), (1, "", ""))
		self.assertFalse(frappe.db.exists("File", {"attached_to_name": mid}))
		with self.assertRaises(frappe.ValidationError):
			call(self.a, "delete", room=room, id=mid)

	# ------------------------------------------------------------ realtime

	def test_notify_targets_members(self):
		gid = call(self.a, "group_create", title="Live", users=[self.b])["room"]["id"]

		def targets(func):
			with patch("frappe.publish_realtime") as publish:
				func()
			return {c.kwargs["user"] for c in publish.call_args_list if c.args[0] == "daily_chat"}

		self.assertEqual(targets(lambda: send(self.b, gid, "hi")), {self.a, self.b})
		mid = frappe.db.get_value("Daily Chat Message", {"room": gid}, "name")
		self.assertEqual(targets(lambda: call(self.a, "read", room=gid, id=mid)), {self.a})
		# Removed members are told too, so their panel drops the group.
		self.assertEqual(
			targets(lambda: call(self.a, "group_update", room=gid, remove=[self.b])), {self.a, self.b}
		)
		self.set_settings(realtime=0)
		self.assertEqual(targets(lambda: send(self.a, gid, "quiet")), set())

	# ------------------------------------------------------------ channels

	def test_channels(self):
		self.set_portal_roles(PORTAL_ROLE)
		created = call(self.a, "group_create", type="Channel", title="General", description="All staff")
		self.assertTrue(created["room"]["channel"])
		cid = created["room"]["id"]

		# Staff browse and join; portal users can't.
		self.assertIn(cid, [c["id"] for c in call(self.b, "channels", q="Gener")["channels"]])
		self.assertEqual(call(self.cust, "channels")["channels"], [])
		with self.assertRaises(frappe.PermissionError):
			call(self.cust, "channel_join", channel=cid)
		self.assertEqual(call(self.b, "channel_join", channel=cid)["room"]["id"], cid)
		self.assertNotIn(cid, [c["id"] for c in call(self.b, "channels")["channels"]])
		send(self.a, cid, "hello channel")
		self.assertEqual(call(self.b, "sync", room=cid)["messages"][0]["text"], "hello channel")

		# Channels don't have the group size limit, and groups can't be joined.
		self.set_settings(max_group_members=2)
		self.assertTrue(call(self.c, "channel_join", channel=cid)["room"])
		gid = call(self.b, "group_create", title="Private", users=[self.a])["room"]["id"]
		with self.assertRaises(frappe.ValidationError):
			call(self.c, "channel_join", channel=gid)

	# ------------------------------------------------------------ threads

	def test_threads(self):
		gid = call(self.a, "group_create", title="Team", users=[self.b, self.c])["room"]["id"]
		root = send(self.a, gid, "question")["sent"]
		send(self.b, gid, "answer", thread=root)

		main = call(self.a, "sync", room=gid)
		self.assertEqual([m["text"] for m in main["messages"]], ["question"])
		self.assertEqual(main["messages"][0]["replies"], 1)
		view = call(self.c, "sync", room=gid, thread=root)
		self.assertEqual(view["root"]["id"], root)
		self.assertEqual([m["text"] for m in view["messages"]], ["answer"])

		# A reply can't start its own thread.
		with self.assertRaises(frappe.ValidationError):
			send(self.a, gid, "nested", thread=view["messages"][0]["id"])

		# Replies are unread for the thread's people (the root author), not for everyone.
		def unread(login):
			return next(r for r in call(login, "sync")["rooms"] if r["id"] == gid)["unread"]

		self.assertEqual(unread(self.a), 1)
		self.assertEqual(unread(self.c), 1)  # only "question"

		self.assertEqual(call(self.c, "search", q="answer")["results"][0]["thread"], root)

	# ------------------------------------------------------------ reactions

	def test_reactions(self):
		room = call(self.a, "open", user=self.b)["room"]["id"]
		mid = send(self.a, room, "nice")["sent"]

		def mine(login):
			return call(login, "sync", room=room)["messages"][0]["reactions"]

		call(self.b, "react", room=room, id=mid, emoji="👍")
		call(self.a, "react", room=room, id=mid, emoji="👍")
		self.assertEqual(mine(self.a), [{"e": "👍", "n": 2, "mine": 1}])
		call(self.b, "react", room=room, id=mid, emoji="👍")  # toggles off
		self.assertEqual(mine(self.b), [{"e": "👍", "n": 1, "mine": 0}])

		with self.assertRaises(frappe.ValidationError):
			call(self.b, "react", room=room, id=mid, emoji="💩")
		with self.assertRaises(frappe.ValidationError):
			call(self.c, "react", room=room, id=mid, emoji="👍")

		call(self.a, "delete", room=room, id=mid)
		self.assertFalse(frappe.db.exists("Daily Chat Reaction", {"message": mid}))

	# ------------------------------------------------------------ mentions

	def test_mentions(self):
		gid = call(self.a, "group_create", title="Mentions", users=[self.b])["room"]["id"]
		# c isn't a member and a can't mention themselves: only b is kept.
		mid = send(self.a, gid, "hi @dc_b", mentions=[self.b, self.c, self.a])["sent"]
		self.assertEqual(json.loads(frappe.db.get_value("Daily Chat Message", mid, "mentions")), [self.b])

		synced = call(self.b, "sync", room=gid)
		self.assertTrue(synced["messages"][0]["mentions_me"])
		self.assertEqual(next(r for r in synced["rooms"] if r["id"] == gid)["mentioned"], 1)
		self.assertFalse(call(self.a, "sync", room=gid)["messages"][0]["mentions_me"])

		logs = frappe.get_all(
			"Notification Log",
			filters={"for_user": self.b, "type": "Mention", "link": ("like", f"%{mid}%")},
			fields=["subject"],
		)
		self.assertEqual(len(logs), 1)
		self.assertNotIn("hi @dc_b", logs[0].subject)  # no message text in notifications
		self.assertFalse(
			frappe.db.exists("Notification Log", {"for_user": self.c, "link": ("like", f"%{mid}%")})
		)

	# ------------------------------------------------------------ document cards

	def test_document_cards(self):
		todo = frappe.get_doc({"doctype": "ToDo", "description": "card test", "allocated_to": self.a}).insert(
			ignore_permissions=True
		)
		# A ToDo is readable by the person it's assigned to, not by others.
		self.assertTrue(frappe.has_permission("ToDo", "read", doc=todo.name, user=self.a))
		self.assertFalse(frappe.has_permission("ToDo", "read", doc=todo.name, user=self.b))

		room = call(self.a, "open", user=self.b)["room"]["id"]
		mid = send(self.a, room, f"see {frappe.utils.get_url()}/app/todo/{todo.name}")["sent"]
		stored = frappe.db.get_value("Daily Chat Message", mid, ["link_doctype", "link_name"])
		self.assertEqual(tuple(stored), ("ToDo", todo.name))
		card = call(self.a, "sync", room=room)["messages"][0]["card"]
		self.assertEqual((card["name"], card["url"]), (todo.name, f"/app/todo/{todo.name}"))
		# The viewer can't read it: no card, only the plain link text.
		self.assertIsNone(call(self.b, "sync", room=room)["messages"][0]["card"])

		def link_of(sent):
			return frappe.db.get_value("Daily Chat Message", sent["sent"], "link_doctype")

		# Not stored when the sender can't read it, or when the link points at another site.
		self.assertIsNone(link_of(send(self.b, room, f"/app/todo/{todo.name}")))
		self.assertIsNone(link_of(send(self.a, room, f"https://elsewhere.example/app/todo/{todo.name}")))

		# Editing the text away drops the card.
		call(self.a, "edit", room=room, id=mid, text="no link now")
		self.assertIsNone(frappe.db.get_value("Daily Chat Message", mid, "link_doctype"))

	def test_full_page_is_open_to_users(self):
		frappe.set_user(self.a)
		try:
			self.assertTrue(frappe.get_doc("Page", "daily-chat").is_permitted())
		finally:
			frappe.set_user("Administrator")

	# ------------------------------------------------------------ dashboard

	def test_dashboard_numbers(self):
		from daily_chat import dashboard

		room = call(self.a, "open", user=self.b)["room"]["id"]
		send(self.a, room)
		frappe.set_user("Administrator")
		self.assertGreaterEqual(dashboard.messages_today()["value"], 1)
		self.assertGreaterEqual(dashboard.direct_chats()["value"], 1)
		self.assertGreaterEqual(dashboard.active_users()["value"], 1)
		# Only System Managers get the numbers.
		frappe.set_user(self.a)
		try:
			with self.assertRaises(frappe.PermissionError):
				dashboard.messages_today()
		finally:
			frappe.set_user("Administrator")

	def test_dashboard_charts(self):
		from frappe.utils import get_fullname

		from daily_chat.daily_chat.dashboard_chart_source.daily_chat_messages_per_day import (
			daily_chat_messages_per_day as per_day,
		)
		from daily_chat.daily_chat.dashboard_chart_source.daily_chat_rooms_by_type import (
			daily_chat_rooms_by_type as by_type,
		)
		from daily_chat.daily_chat.dashboard_chart_source.daily_chat_top_senders import (
			daily_chat_top_senders as senders,
		)

		room = call(self.a, "open", user=self.b)["room"]["id"]
		send(self.a, room)
		frappe.set_user("Administrator")
		top = senders.get()
		self.assertIn(get_fullname(self.a), top["labels"])
		days = per_day.get()
		self.assertEqual(len(days["labels"]), per_day.DAYS)
		self.assertGreaterEqual(days["datasets"][0]["values"][-1], 1)
		self.assertGreaterEqual(sum(by_type.get()["datasets"][0]["values"]), 1)
		# Custom sources check access on every call, unlike Frappe's cached Count charts.
		frappe.set_user(self.a)
		try:
			for source in (senders, per_day, by_type):
				with self.assertRaises(frappe.PermissionError):
					source.get()
		finally:
			frappe.set_user("Administrator")
