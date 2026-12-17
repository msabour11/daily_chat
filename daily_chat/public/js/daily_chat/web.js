// Website host: a floating chat bubble on portal pages for logged-in users who may chat
// (staff, or Website Users with a role from Daily Chat Settings > Website user roles).
import { CHAT_API, createChat } from "./core";

function attach(panel) {
	panel.classList.add("dc-web");
	document.body.append(panel);
	return () => {};
}

async function start() {
	if (window.dailyChat || location.pathname.startsWith("/app")) return;
	const user = frappe.session?.user || frappe.get_cookie("user_id");
	if (!user || user === "Guest") return;
	let cfg;
	try {
		const r = await frappe.call({
			method: CHAT_API,
			type: "POST",
			args: { action: "boot", payload: "{}" },
			silent: true,
			freeze: false,
		});
		cfg = r?.message?.enabled && r.message.config;
	} catch (e) {
		return;
	}
	if (!cfg) return;
	try {
		window.dailyChat = createChat(cfg, {
			user,
			dialogs: false,
			home: () =>
				!location.pathname.startsWith("/app") && frappe.get_cookie("user_id") === user,
			attach,
			// Portal pages are full page loads; nothing to watch.
			onRoute: () => {},
		});
	} catch (error) {
		console.warn("Daily Chat initialization skipped", error);
	}
}

frappe.ready(start);
