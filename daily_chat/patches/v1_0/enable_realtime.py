import frappe


def execute():
	"""New Check fields of a Single don't get their default on existing sites: turn realtime on."""
	saved = frappe.db.sql(
		"SELECT 1 FROM `tabSingles` WHERE doctype = 'Daily Chat Settings' AND field = 'realtime'"
	)
	if not saved:
		frappe.db.set_single_value("Daily Chat Settings", "realtime", 1)
