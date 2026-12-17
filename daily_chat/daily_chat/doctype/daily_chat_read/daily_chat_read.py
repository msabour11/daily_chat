# Copyright (c) 2026, Digital Plus and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class DailyChatRead(Document):
	"""Read cursor: the creation time of the last message a user has read in a room."""
