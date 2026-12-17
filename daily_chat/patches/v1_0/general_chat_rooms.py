# Copyright (c) 2026, Digital Plus and contributors
# For license information, please see license.txt
"""Move from the company/employee chat to rooms of System Users.

Old room ids were hashes of employee pairs and departments, so their messages have no
Daily Chat Room and can't be shown anymore: delete them and their read cursors."""

import frappe


def execute():
	orphans = frappe.db.sql(
		"""SELECT m.name, m.attachment FROM `tabDaily Chat Message` m
		LEFT JOIN `tabDaily Chat Room` r ON r.name = m.room WHERE r.name IS NULL""",
		as_dict=True,
	)
	for m in orphans:
		if m.attachment:
			frappe.delete_doc(
				"Daily Chat Message", m.name, ignore_permissions=True, force=True, delete_permanently=True
			)
		else:
			frappe.db.delete("Daily Chat Message", {"name": m.name})
	frappe.db.sql(
		"""DELETE rd FROM `tabDaily Chat Read` rd
		LEFT JOIN `tabDaily Chat Room` r ON r.name = rd.room WHERE r.name IS NULL"""
	)
	frappe.db.delete("Singles", {"doctype": "Daily Chat Settings", "field": "company"})
	frappe.clear_document_cache("Daily Chat Settings", "Daily Chat Settings")
