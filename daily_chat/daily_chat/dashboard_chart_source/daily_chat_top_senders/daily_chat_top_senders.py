# Copyright (c) 2026, Digital Plus and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import add_to_date, get_fullname, now_datetime

from daily_chat.dashboard import check_access

DAYS = 30
LIMIT = 10


@frappe.whitelist()
def get(
	chart_name=None,
	chart=None,
	no_cache=None,
	filters=None,
	from_date=None,
	to_date=None,
	timespan=None,
	time_interval=None,
	heatmap_year=None,
):
	"""Who sent the most messages in the last 30 days."""
	check_access()
	rows = frappe.db.sql(
		"""SELECT sender, COUNT(*) AS sent FROM `tabDaily Chat Message`
		WHERE creation >= %(start)s AND deleted = 0
		GROUP BY sender
		ORDER BY sent DESC, sender
		LIMIT %(limit)s""",
		{"start": add_to_date(now_datetime(), days=-DAYS), "limit": LIMIT},
		as_dict=True,
	)
	return {
		"labels": [get_fullname(r.sender) for r in rows],
		"datasets": [{"name": _("Messages"), "values": [r.sent for r in rows]}],
		"type": "bar",
	}
