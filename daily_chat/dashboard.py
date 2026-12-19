# Copyright (c) 2026, Digital Plus and contributors
# For license information, please see license.txt
"""Numbers for the Daily Chat workspace (Number Cards of type Custom). Counts only, never message
text, and only for System Managers (the same people who can open Daily Chat Settings)."""

import frappe
from frappe import _
from frappe.utils import add_to_date, now_datetime

from daily_chat.api import MESSAGE, _portal_roles, get_settings


def _number(value, fieldtype="Int"):
	return {"value": value or 0, "fieldtype": fieldtype}


def check_access():
	# Not frappe.only_for: that one is skipped while tests run.
	if "System Manager" not in frappe.get_roles():
		raise frappe.PermissionError(_("Only System Managers can see chat statistics."))


def _count(sql, values=None):
	check_access()
	return frappe.db.sql(sql, values or {})[0][0] or 0


@frappe.whitelist()
def messages_today(filters=None):
	now = now_datetime()
	return _number(
		_count(
			"SELECT COUNT(*) FROM `tabDaily Chat Message` WHERE creation >= %(start)s AND deleted = 0",
			{"start": now.replace(hour=0, minute=0, second=0, microsecond=0)},
		)
	)


@frappe.whitelist()
def active_users(filters=None):
	"""People who sent at least one message in the last 7 days."""
	return _number(
		_count(
			"SELECT COUNT(DISTINCT sender) FROM `tabDaily Chat Message` WHERE creation >= %(start)s",
			{"start": add_to_date(now_datetime(), days=-7)},
		)
	)


def _rooms(room_type):
	return _number(
		_count("SELECT COUNT(*) FROM `tabDaily Chat Room` WHERE room_type = %(t)s", {"t": room_type})
	)


@frappe.whitelist()
def direct_chats(filters=None):
	return _rooms("Direct")


@frappe.whitelist()
def groups(filters=None):
	return _rooms("Group")


@frappe.whitelist()
def channels(filters=None):
	return _rooms("Channel")


@frappe.whitelist()
def attachments(filters=None):
	return _number(
		_count("SELECT COUNT(*) FROM `tabFile` WHERE attached_to_doctype = %(dt)s", {"dt": MESSAGE})
	)


@frappe.whitelist()
def attachment_storage(filters=None):
	"""Size of chat attachments, in MB."""
	size = _count(
		"SELECT COALESCE(SUM(file_size), 0) FROM `tabFile` WHERE attached_to_doctype = %(dt)s",
		{"dt": MESSAGE},
	)
	return _number(round(size / (1024 * 1024), 2), "Float")


@frappe.whitelist()
def expiring_soon(filters=None):
	"""Messages that the hourly job will delete within the next 24 hours."""
	now = now_datetime()
	return _number(
		_count(
			"""SELECT COUNT(*) FROM `tabDaily Chat Message`
			WHERE expires_on IS NOT NULL AND expires_on > %(now)s AND expires_on <= %(until)s""",
			{"now": now, "until": add_to_date(now, hours=24)},
		)
	)


@frappe.whitelist()
def website_users(filters=None):
	"""Enabled Website Users who hold one of the roles that allow chat."""
	return _number(
		_count(
			"""SELECT COUNT(DISTINCT u.name) FROM `tabUser` u
			JOIN `tabHas Role` hr ON hr.parent = u.name AND hr.parenttype = 'User'
			WHERE u.enabled = 1 AND u.user_type = 'Website User' AND hr.role IN %(roles)s""",
			{"roles": _portal_roles(get_settings())},
		)
	)
