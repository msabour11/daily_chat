# Copyright (c) 2026, Digital Plus and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class DailyChatMessage(Document):
	"""One chat message. Created only through daily_chat.api.chat and
	permanently deleted by daily_chat.tasks.purge_expired after it expires."""
