// Desk host: the panel sits under the navbar at the end side of every /app page.
import { createChat } from "./core";

function attach(panel, launcher) {
	document.body.append(panel);
	let raf = 0,
		watchHeader = null;
	const measure = new ResizeObserver(place);
	// CSS uses logical properties (inset-inline-end...), so these offsets are measured
	// from the end side of the page: the left in RTL, the right in LTR.
	function positionPanel() {
		raf = 0;
		if (!panel.isConnected) return;
		const bar = document.querySelector(".main-section>.sticky-top");
		if (bar && bar !== watchHeader) {
			if (watchHeader) measure.unobserve(watchHeader);
			watchHeader = bar;
			measure.observe(bar);
		}
		const w = document.documentElement.clientWidth,
			top = Math.ceil(bar?.getBoundingClientRect().height || 48),
			width = Math.min(
				w - 20,
				w < 940 ? 362 : Math.max(316, Math.min(356, Math.round(w * 0.25)))
			);
		const labelWidth = launcher.offsetWidth || 156;
		const target = Math.max(10, Math.min(w - labelWidth - 12, 15));
		const edge = Math.min(
			w - width - 10,
			Math.max(10, target - Math.max(0, width - labelWidth))
		);
		for (const [k, value] of Object.entries({
			top,
			width,
			anchor: target,
			left: edge,
			space: edge + width + 6,
			gap: labelWidth + 52,
		})) {
			const prop = "--dc-" + k,
				val = value + "px";
			if (document.body.style.getPropertyValue(prop) !== val)
				document.body.style.setProperty(prop, val);
		}
	}
	function place() {
		if (!raf) raf = requestAnimationFrame(positionPanel);
	}
	measure.observe(launcher);
	window.addEventListener("resize", place, { passive: true });
	positionPanel();
	return place;
}

function start() {
	if (window.dailyChat) return;
	const cfg = frappe.boot.daily_chat;
	if (!cfg || !cfg.enabled) return;
	const user = frappe.session.user;
	try {
		window.dailyChat = createChat(cfg, {
			user,
			dialogs: true,
			fullView: true,
			home: () =>
				(location.pathname === "/app" || location.pathname.startsWith("/app/")) &&
				frappe.session.user === user,
			attach,
			onRoute: (fn) => frappe.router.on("change", fn),
		});
		openFromLink();
		frappe.router.on("change", openFromLink);
		// Every form gets "Share in chat" in its menu. The toolbar rebuilds the menu right before
		// each "form-refresh", so the item is added on every refresh.
		$(document).on("form-refresh", (e, frm) => {
			if (!frm?.page || frm.meta?.istable || frm.meta?.issingle) return;
			frm.page.add_menu_item(__("Share in chat"), () => {
				if (frm.is_new()) {
					frappe.msgprint(__("Save the document before sharing it."));
					return;
				}
				window.dailyChat.share({ doctype: frm.doctype, name: frm.docname });
			});
		});
	} catch (error) {
		console.warn("Daily Chat initialization skipped", error);
	}
}

// Mention notifications link to /app?dc_room=…&dc_msg=…[&dc_thread=…].
let lastLink = "";
function openFromLink() {
	const params = new URLSearchParams(location.search);
	const room = params.get("dc_room");
	if (!room || location.search === lastLink) return;
	lastLink = location.search;
	window.dailyChat?.openAt({
		room,
		id: params.get("dc_msg") || "",
		thread: params.get("dc_thread") || "",
	});
}

// Desk scripts load before frappe.start_app(); app_ready fires once the desk is up.
$(document).one("app_ready", start);
if (window.frappe && frappe.app && frappe.boot) start();
