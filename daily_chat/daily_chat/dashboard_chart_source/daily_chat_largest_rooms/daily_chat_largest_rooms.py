# Copyright (c) 2026, Digital Plus and contributors
# For license information, please see license.txt

import frappe
from frappe import _

from daily_chat.dashboard import check_access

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
	"""The groups and channels with the most members."""
	check_access()
	rows = frappe.db.sql(
		"""SELECT r.title, r.room_type, COUNT(m.name) AS size
		FROM `tabDaily Chat Room` r
		JOIN `tabDaily Chat Room Member` m ON m.parent = r.name AND m.parenttype = 'Daily Chat Room'
		WHERE r.room_type IN ('Group', 'Channel')
		GROUP BY r.name, r.title, r.room_type
		ORDER BY size DESC, r.title
		LIMIT %s""",
		LIMIT,
		as_dict=True,
	)
	return {
		"labels": [f"{'#' if r.room_type == 'Channel' else ''}{r.title}" for r in rows],
		"datasets": [{"name": _("Members"), "values": [r.size for r in rows]}],
		"type": "bar",
	}
