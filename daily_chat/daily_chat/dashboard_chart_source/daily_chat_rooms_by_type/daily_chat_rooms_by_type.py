# Copyright (c) 2026, Digital Plus and contributors
# For license information, please see license.txt

import frappe
from frappe import _

from daily_chat.dashboard import check_access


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
	"""How many direct chats, groups and channels there are (private notes left out)."""
	check_access()
	rows = frappe.db.sql(
		"""SELECT room_type, COUNT(*) FROM `tabDaily Chat Room`
		WHERE room_type != 'Self'
		GROUP BY room_type
		ORDER BY room_type""",
	)
	return {
		"labels": [_(t) for t, _n in rows],
		"datasets": [{"name": _("Rooms"), "values": [n for _t, n in rows]}],
		"type": "donut",
	}
