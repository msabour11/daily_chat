# Copyright (c) 2026, Digital Plus and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class DailyChatRoom(Document):
	"""A conversation: Direct (two users), Self (private notes) or Group.

	Created and changed only through daily_chat.api.chat. Membership is read from the
	Daily Chat Room Member child table, so access always follows current members."""
