// Full-page chat at /app/daily-chat. It doesn't start a second chat: it docks the existing
// panel (window.dailyChat from desk.js) into the page and gives it back on leave.
frappe.pages["daily-chat"].on_page_load = (wrapper) => {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("Daily Chat"),
		single_column: true,
	});
	wrapper.dcBody = page.main[0];
	// Frappe has no on_page_hide hook: leaving a page triggers "hide" on its wrapper.
	$(wrapper).on("hide", () => window.dailyChat?.undock());
};

frappe.pages["daily-chat"].on_page_show = (wrapper) => {
	const chat = window.dailyChat;
	if (!chat?.dock) {
		wrapper.dcBody.innerHTML = `<div class="text-muted text-center" style="padding: 60px">${__(
			"Chat isn't available for your user."
		)}</div>`;
		return;
	}
	chat.dock(wrapper.dcBody);
	const params = new URLSearchParams(location.search);
	if (params.get("room")) chat.openAt({ room: params.get("room") });
};
