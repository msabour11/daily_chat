# Copyright (c) 2026, Digital Plus and contributors
# For license information, please see license.txt

import frappe


def after_install():
	# Saving runs DailyChatSettings.validate, which sets a random salt for this site.
	frappe.get_single("Daily Chat Settings").save(ignore_permissions=True)
