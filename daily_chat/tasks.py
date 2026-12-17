# Copyright (c) 2026, Digital Plus and contributors
# For license information, please see license.txt
"""Really delete expired chat data (messages are deleted, not hidden)."""

import frappe
from frappe.utils import add_to_date, cint, now_datetime

from daily_chat.api import MESSAGE, REACTION, READ, ROOM

BATCH = 5000


def _delete_messages(filters):
	# Reactions first: they point at the messages.
	names = frappe.get_all(MESSAGE, filters=filters, pluck="name")
	for start in range(0, len(names), 1000):
		frappe.db.delete(REACTION, {"message": ("in", names[start : start + 1000])})
	# Messages with an attachment go through delete_doc so their private File is removed too.
	with_files = frappe.get_all(
		MESSAGE, filters={**filters, "attachment": ("is", "set")}, pluck="name", limit=BATCH
	)
	for name in with_files:
		frappe.delete_doc(MESSAGE, name, ignore_permissions=True, force=True, delete_permanently=True)
	# The rest can be removed in bulk.
	frappe.db.delete(MESSAGE, filters)


def delete_room(room):
	"""Delete a room with all its messages and read cursors."""
	_delete_messages({"room": room})
	frappe.db.delete(READ, {"room": room})
	frappe.delete_doc(ROOM, room, ignore_permissions=True, force=True, delete_permanently=True)


def purge_expired():
	now = now_datetime()
	_delete_messages({"expires_on": ("<=", now)})

	hours = cint(frappe.db.get_single_value("Daily Chat Settings", "retention_hours"))
	if hours > 0:
		cutoff = add_to_date(now, hours=-hours)
		# Read cursors older than the message lifetime point at nothing anymore.
		frappe.db.delete(READ, {"last_read": ("<", cutoff)})
		# Direct chats with no messages left are recreated on demand.
		empty = frappe.db.sql(
			"""SELECT r.name FROM `tabDaily Chat Room` r
			WHERE r.room_type = 'Direct' AND r.creation < %s
				AND NOT EXISTS (SELECT 1 FROM `tabDaily Chat Message` m WHERE m.room = r.name)
			LIMIT %s""",
			(cutoff, BATCH),
			pluck=True,
		)
		for room in empty:
			delete_room(room)

	frappe.db.commit()
