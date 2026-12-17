# Copyright (c) 2026, Digital Plus and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class DailyChatSettings(Document):
	def validate(self):
		if (self.retention_hours or 0) < 0:
			frappe.throw(_("Message lifetime cannot be negative (0 keeps messages)"))
		if (self.poll_seconds or 0) < 3:
			frappe.throw(_("Refresh interval must be at least 3 seconds"))
		if (self.messages_per_minute or 0) < 1:
			frappe.throw(_("Max messages per minute must be at least 1"))
		if not (0 < (self.max_attachment_mb or 0) <= 10):
			frappe.throw(_("Max attachment size must be between 0 and 10 MB"))
		if (self.max_group_members or 0) < 2:
			frappe.throw(_("Max members per group must be at least 2"))
		if not self.salt:
			self.salt = frappe.generate_hash(length=32)
