# Copyright (c) 2026, Digital Plus and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import add_days, format_date, getdate, nowdate

from daily_chat.dashboard import check_access

DAYS = 30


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
	"""Messages sent on each of the last 30 days, today included."""
	check_access()
	start = add_days(getdate(nowdate()), -(DAYS - 1))
	counts = dict(
		frappe.db.sql(
			"""SELECT DATE(creation), COUNT(*) FROM `tabDaily Chat Message`
			WHERE creation >= %(start)s AND deleted = 0
			GROUP BY DATE(creation)""",
			{"start": start},
		)
	)
	days = [add_days(start, i) for i in range(DAYS)]
	return {
		"labels": [format_date(d) for d in days],
		"datasets": [{"name": _("Messages"), "values": [counts.get(d, 0) for d in days]}],
		"type": "line",
	}
