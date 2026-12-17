// Daily Chat - the chat panel shared by the desk and the website (portal).
// Direct chats, private notes and groups. Talks to daily_chat.api.chat only.
//
// createChat(cfg, host) builds the panel. `host` adapts it to where it runs:
//   host.home()          - should the panel be on this page for this session?
//   host.attach(panel)   - put the panel in the page; returns place(), called on layout changes
//   host.onRoute(fn)     - call fn after in-app navigation
//   host.dialogs         - true where frappe.ui.Dialog exists (group create / manage)
export const CHAT_API = "daily_chat.api.chat";

const TONE_URL = "/assets/daily_chat/sounds/notify.mp3";
// Must match REACTIONS in api.py.
const REACTIONS = ["👍", "❤️", "😂", "🎉", "😮", "😢", "🙏", "✅"];
const ICONS = {
	chat: "M21 11a8 8 0 0 1-8 8H7l-5 3 1.6-5A9 9 0 1 1 21 11Z M7 10h9M7 14h6",
	clock: "M21 13a9 9 0 1 1-18 0 9 9 0 0 1 18 0 M12 8v5l3 2 M10 1h4",
	minus: "M5 12h14",
	plus: "M12 5v14M5 12h14",
	team: "M14 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0 M2 21v-2a5 5 0 0 1 5-5h5a5 5 0 0 1 5 5v2 M17 5a4 4 0 0 1 0 7 M19 14q3 1 3 6",
	person: "M16 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0 M4 21v-1a7 6 0 0 1 7-6h2a7 6 0 0 1 7 6v1",
	sound: "M3 9h4l5-5v16l-5-5H3Z M16 8q4 4 0 8 M19 5q7 7 0 14",
	mute: "M3 9h4l5-5v16l-5-5H3Z M16 9l6 6m0-6-6 6",
	search: "M18 10a8 8 0 1 1-16 0 8 8 0 0 1 16 0 M16 16l6 6",
	back: "M4 12h16m-7-7 7 7-7 7",
	close: "M6 6l12 12M18 6 6 18",
	reply: "M9 5 2 12l7 7v-5q9 0 13 5Q21 9 9 9Z",
	letter: "M2 5h20v14H2Z M2 6l10 7L22 6",
	send: "M22 3 2 12l20 9-4-9 4-9ZM2 12h16",
	file: "M20 12 11 21A6 6 0 0 1 3 13L13 3a4 4 0 0 1 6 6L9 19a2 2 0 1 1-3-3l10-10",
	note: "M5 3h14v13l-5 5H5Z M14 21v-5h5 M9 8h6m-6 4h5",
	pencil: "M4 20h4L19 9l-4-4L4 16Z M13 7l4 4",
	trash: "M4 7h16 M10 11v6 M14 11v6 M6 7l1 13h10l1-13 M9 7V4h6v3",
	hash: "M9 3 7 21M17 3l-2 18M4 9h17M3 15h17",
	bell: "M6 9a6 6 0 0 1 12 0c0 6 3 7 3 7H3s3-1 3-7 M10 20a2 2 0 0 0 4 0",
	bellOff: "M6 9a6 6 0 0 1 12 0c0 6 3 7 3 7H3s3-1 3-7 M10 20a2 2 0 0 0 4 0 M3 3l18 18",
	expand: "M14 4h6v6 M20 4l-7 7 M10 20H4v-6 M4 20l7-7",
	thread: "M4 5h16v10H9l-5 4Z M8 9h8",
	smile: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0 M8 14q4 4 8 0 M9 9h.01M15 9h.01",
};
const icon = (k) => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${ICONS[k]}"/></svg>`;
const esc = (s) => frappe.utils.escape_html(String(s));

export function createChat(cfg, host) {
	const TTL = cfg.retention_hours;
	const user = host.user;
	const storage = "daily_chat:" + user + ":";
	const rtl = frappe.utils.is_rtl();

	// ------------------------------------------------------------ markup
	const panel = document.createElement("aside");
	panel.id = "dc-panel";
	panel.hidden = true;
	panel.dir = rtl ? "rtl" : "ltr";
	panel.setAttribute("aria-label", __("Daily Chat"));
	const hint = TTL
		? `<div class="dc-hint">${icon("clock")}${esc(
				__("Messages disappear after {0} hours", [TTL])
		  )}</div>`
		: "";
	panel.innerHTML = `
<button id="dc-launch">${icon("chat")}${esc(
		__("Daily Chat")
	)}<span class="dc-mark" hidden></span></button>
<div class="dc-box" id="dc-conversations">
	<div class="dc-top">
		<span class="dc-logo">${icon("chat")}</span>
		<div class="dc-grow"><div class="dc-heading">${esc(__("Daily Chat"))}</div>${hint}</div>
		<button class="dc-icon" id="dc-notify" type="button" hidden></button>
		<button class="dc-icon" id="dc-sound" type="button"></button>
		<button class="dc-icon" id="dc-full" type="button" hidden aria-label="${esc(
			__("Open full view")
		)}" title="${esc(__("Open full view"))}">${icon("expand")}</button>
		<button class="dc-icon" id="dc-hide" type="button" aria-label="${esc(
			__("Minimize chat")
		)}" title="${esc(__("Minimize chat"))}">${icon("minus")}</button>
	</div>
	<div class="dc-nav">
		<button id="dc-private" type="button">${icon("person")}${esc(
		__("Chats")
	)}<span class="dc-mark" hidden></span></button>
		<button id="dc-team" type="button">${icon("team")}${esc(
		__("Groups")
	)}<span class="dc-mark" hidden></span></button>
		<button id="dc-channels" type="button">${icon("hash")}${esc(
		__("Channels")
	)}<span class="dc-mark" hidden></span></button>
	</div>
	<div class="dc-wrap dc-filter dc-main-search">${icon(
		"search"
	)}<input type="search" maxlength="90" placeholder="${esc(
		__("Search people, groups or messages")
	)}" aria-label="${esc(__("Search people, groups or messages"))}"></div>
	<div class="dc-person" hidden></div>
	<div class="dc-wrap dc-filter dc-room-search" hidden>${icon(
		"search"
	)}<input type="search" maxlength="90" placeholder="${esc(
		__("Search in this conversation")
	)}" aria-label="${esc(__("Search in this conversation"))}"></div>
	<div class="dc-viewport dc-list"></div>
	<div class="dc-viewport dc-log" role="log" aria-label="${esc(
		__("Conversation messages")
	)}" hidden></div>
	<div class="dc-viewport dc-hits" hidden></div>
	<div class="dc-status" role="status" hidden></div>
	<div class="dc-confirm" hidden></div>
	<div class="dc-compose" hidden>
		<div class="dc-quote" hidden></div>
		<div class="dc-suggest" role="listbox" hidden></div>
		<div class="dc-entry">
			<button class="dc-icon" id="dc-attach" type="button" aria-label="${esc(
				__("Attach an image or PDF")
			)}" title="${esc(__("Image or PDF up to {0} MB", [cfg.max_mb]))}">${icon(
		"file"
	)}</button>
			<input hidden type="file" accept=".png,.jpg,.jpeg,.webp,.pdf">
			<textarea dir="auto" rows="1" maxlength="2000" placeholder="${esc(
				__("Write a message…")
			)}" aria-label="${esc(__("Message text"))}"></textarea>
			<button class="dc-primary" id="dc-send" type="button" aria-label="${esc(
				__("Send message")
			)}" title="${esc(__("Send message"))}" disabled>${icon("send")}</button>
		</div>
	</div>
</div>`;

	const $ = (s) => panel.querySelector(s);
	const make = (tag, cls, text) => {
		const e = document.createElement(tag);
		e.className = cls || "";
		if (text) e.textContent = text;
		return e;
	};
	const btn = (cls, label, func, glyph, tip) => {
		const b = make("button", cls, label);
		b.type = "button";
		b.onclick = func;
		if (glyph) b.insertAdjacentHTML("afterbegin", icon(glyph));
		if (tip) {
			b.title = tip;
			b.setAttribute("aria-label", tip);
		}
		return b;
	};

	const box = $(".dc-box");
	const list = $(".dc-list");
	const log = $(".dc-log");
	const hits = $(".dc-hits");
	const mainSearch = $(".dc-main-search");
	const search = $(".dc-main-search input");
	const roomSearchBar = $(".dc-room-search");
	const roomSearch = $(".dc-room-search input");
	const edit = $("textarea");
	const files = $("input[type=file]");
	const header = $(".dc-person");
	const composer = $(".dc-compose");
	const status = $(".dc-status");
	const confirmBox = $(".dc-confirm");
	const quote = $(".dc-quote");
	const priv = $("#dc-private");
	const team = $("#dc-team");
	const chan = $("#dc-channels");
	const suggest = $(".dc-suggest");
	const launcher = $("#dc-launch");
	const soundKey = $("#dc-sound");
	const sendKey = $("#dc-send");

	// ------------------------------------------------------------ state
	let open = false,
		tab = "chats",
		room = "",
		rooms = [],
		pinned = null,
		messages = [],
		lastSync = "",
		ref = "",
		editing = "",
		roomAsOf = "",
		thread = "",
		root = null,
		pendingOpen = null,
		full = false,
		picker = "",
		suggestions = [],
		upload = null,
		busy = false,
		fresh = false,
		older = false,
		loading = false,
		version = 0,
		painted = "",
		lastRead = "",
		polling = false,
		more = false,
		requestAgain = false,
		active = false,
		searching = false,
		focusMsg = "",
		seekPages = 0,
		layoutKey = "",
		lastAttempt = null,
		expiryTimer,
		autoNote,
		lookupTimer,
		roomLookupTimer,
		viewTick = 0;
	const drafts = new Map();
	const people = new Map(); // room -> [{user, label}] for @mentions
	const mentioned = new Map(); // "@label" typed in the composer -> login
	const found = new Map(); // search text -> {users, results, at}

	const prefs = (k) => {
		try {
			return localStorage.getItem(storage + k);
		} catch (e) {
			return null;
		}
	};
	const store = (k, v) => {
		try {
			localStorage.setItem(storage + k, v);
		} catch (e) {
			// private mode: preferences are not kept
		}
	};
	const home = () => user !== "Guest" && host.home();
	const byId = (id) => rooms.find((r) => r.id === id);
	const name = (r) => (r.self ? __("My notes") : r.label);
	const norm = (s) =>
		String(s || "")
			.toLowerCase()
			.replace(/[أآإ]/g, "ا")
			.replace(/[ى]/g, "ي")
			.replace(/[ة]/g, "ه")
			.replace(/[ـً-ْ]/g, "")
			.trim();
	const nonce = () =>
		crypto.randomUUID
			? crypto.randomUUID()
			: Array.from(crypto.getRandomValues(new Uint32Array(4))).join("-");

	// Background calls: silent, any failure is a generic error.
	const api = async (action, data = {}, method = CHAT_API) => {
		const resp = await frappe.call({
			method,
			type: "POST",
			args: { action, payload: JSON.stringify(data) },
			freeze: false,
			silent: true,
			mute: true,
		});
		if (!resp || resp.exc || !resp.message) throw Error("request failed");
		return resp.message;
	};
	// User actions (dialogs): the server's error message is shown to the user.
	const act = (action, data = {}) =>
		new Promise((resolve, reject) => {
			frappe.call({
				method: CHAT_API,
				type: "POST",
				args: { action, payload: JSON.stringify(data) },
				callback: (r) => resolve(r.message),
				error: (r) => reject(r),
			});
		});

	const note = (s, url) => {
		clearTimeout(autoNote);
		status.replaceChildren();
		status.hidden = !s;
		if (!s) return;
		status.append(document.createTextNode(s));
		if (url && cfg.mailbox_url) {
			const a = make("a", "", __("Open mailbox"));
			a.href = cfg.mailbox_url;
			a.target = "_blank";
			a.rel = "noopener";
			status.append(a);
		}
		autoNote = setTimeout(() => note(""), url ? 17000 : 6500);
	};

	// ------------------------------------------------------------ sound
	let beep = true,
		audio = null,
		soundBusy = false,
		soundVersion = 0,
		pulseTimer,
		replayPulse = false,
		previousIncoming = new Map(),
		dcToneBuffer = null,
		dcToneLoading = null,
		dcToneLive = null;

	function soundButton() {
		soundKey.innerHTML = icon(beep ? "sound" : "mute");
		soundKey.title = beep ? __("Mute message sound") : __("Turn message sound on");
		soundKey.setAttribute("aria-label", soundKey.title);
		soundKey.setAttribute("aria-pressed", String(beep));
		soundKey.setAttribute("aria-busy", String(soundBusy));
	}
	function setSound(value) {
		if (value !== "off" && value !== "on") return;
		beep = value === "on";
		if (!beep && dcToneLive) {
			try {
				dcToneLive.stop();
			} catch (e) {
				// already stopped
			}
		}
		if (prefs("sound") !== value) store("sound", value);
		soundButton();
	}
	beep = prefs("sound") !== "off";
	soundButton();
	window.addEventListener("storage", (e) => {
		if (home() && e.key === storage + "sound" && !soundBusy) {
			soundVersion++;
			setSound(e.newValue);
		}
	});

	function prepareDcTone() {
		if (!audio || dcToneBuffer || dcToneLoading) return;
		try {
			dcToneLoading = fetch(TONE_URL)
				.then((r) => {
					if (!r.ok) throw Error();
					return r.arrayBuffer();
				})
				.then((b) => audio.decodeAudioData(b))
				.then(
					(buf) => {
						dcToneBuffer = buf;
					},
					() => {
						dcToneLoading = null;
					}
				);
		} catch (e) {
			dcToneLoading = null;
		}
	}
	function warmAudio() {
		if (!beep || !home() || panel.hidden) return;
		try {
			const AudioEngine = window.AudioContext || window.webkitAudioContext;
			if (!AudioEngine) return;
			if (!audio || audio.state === "closed") audio = new AudioEngine();
			prepareDcTone();
			if (audio.state !== "running") return audio.resume().catch(() => {});
		} catch (e) {
			// no audio
		}
	}
	const unlockSound = (e) => {
		if (e.isTrusted && audio?.state !== "running") warmAudio();
	};
	for (const type of ["pointerdown", "keydown", "touchend", "click"])
		document.addEventListener(type, unlockSound, { capture: true, passive: true });

	function ding() {
		if (!home() || panel.hidden || !beep || audio?.state !== "running") return false;
		try {
			if (!dcToneBuffer) {
				prepareDcTone();
				if (!dcToneLoading) return false;
				const started = Date.now();
				dcToneLoading.then(() => {
					if (dcToneBuffer && Date.now() - started < 2000 && beep) ding();
				});
				return true;
			}
			if (dcToneLive) dcToneLive.stop();
			const player = audio.createBufferSource();
			player.buffer = dcToneBuffer;
			player.connect(audio.destination);
			player.onended = () => {
				player.disconnect();
				if (dcToneLive === player) dcToneLive = null;
			};
			player.start();
			dcToneLive = player;
			return true;
		} catch (e) {
			return false;
		}
	}
	function flash() {
		clearTimeout(pulseTimer);
		launcher.classList.remove("dc-ringing");
		void launcher.offsetWidth;
		launcher.classList.add("dc-ringing");
		pulseTimer = setTimeout(() => launcher.classList.remove("dc-ringing"), 4550);
	}
	function alertIncoming(stamp) {
		flash();
		replayPulse = document.hidden;
		if (!beep) return;
		const start = Date.now();
		const play = () => {
			if (
				Date.now() - start > 6000 ||
				!beep ||
				!home() ||
				prefs("sound") === "off" ||
				(prefs("heard") || "") >= stamp
			)
				return;
			if (ding()) store("heard", stamp);
		};
		Promise.resolve(warmAudio()).then(() => {
			if (audio?.state !== "running") return;
			// Only one tab plays the tone.
			if (navigator.locks?.request)
				navigator.locks.request("dc-tone-" + storage, play).catch(play);
			else play();
		});
	}
	soundKey.onclick = async () => {
		if (soundBusy || !home()) return;
		const before = beep ? "on" : "off",
			chosen = beep ? "off" : "on";
		soundBusy = true;
		soundVersion++;
		setSound(chosen);
		const preview = beep ? Promise.resolve(warmAudio()) : null;
		try {
			const result = await api("sound", { value: chosen });
			if (result.sound !== chosen) throw Error();
			setSound(chosen);
			if (!beep) note(__("Message sound muted"));
			else {
				flash();
				const played = await Promise.race([
					preview.then(() => ding()),
					new Promise((resolve) => setTimeout(() => resolve(false), 900)),
				]);
				note(
					played
						? __("Message sound on")
						: __("Alert enabled. Check that the browser allows sound.")
				);
			}
		} catch (e) {
			setSound(before);
			note(__("Couldn't save the sound setting. Try again."));
		} finally {
			soundBusy = false;
			soundVersion++;
			soundButton();
		}
	};

	// ------------------------------------------------------------ rooms list
	const mark = (el, n) => {
		const b = el.querySelector(".dc-mark");
		b.hidden = !n;
		b.textContent = n || "";
	};
	function counts(asOf) {
		let d = 0,
			g = 0,
			c = 0,
			latest = "";
		const next = new Map();
		const arrivals = [];
		for (const r of rooms) {
			if (r.channel) c += r.unread || 0;
			else if (r.team) g += r.unread || 0;
			else d += r.unread || 0;
			if (asOf && r.incoming && !r.self) {
				const time = r.incoming;
				next.set(r.id, time);
				if (
					lastSync &&
					r.unread &&
					!isMuted(r.id) &&
					time > (previousIncoming.get(r.id) || lastSync)
				) {
					arrivals.push(r);
					if (time > latest) latest = time;
				}
			}
		}
		mark(priv, d);
		mark(team, g);
		mark(chan, c);
		mark(launcher, d + g + c);
		if (!d && !g && !c) replayPulse = false;
		if (asOf) {
			previousIncoming = next;
			lastSync = asOf;
			if (latest) {
				alertIncoming(latest);
				desktopNotify(arrivals, latest);
			}
		}
	}

	// ------------------------------------------------------------ desktop notifications, mute
	const canNotify = "Notification" in window;
	const notifyOn = () =>
		canNotify && prefs("notify") === "on" && Notification.permission === "granted";
	const notifyKey = $("#dc-notify");
	function notifyButton() {
		notifyKey.hidden = !canNotify;
		const on = notifyOn();
		notifyKey.innerHTML = icon(on ? "bell" : "bellOff");
		notifyKey.title = on
			? __("Turn off desktop notifications")
			: __("Turn on desktop notifications");
		notifyKey.setAttribute("aria-label", notifyKey.title);
		notifyKey.setAttribute("aria-pressed", String(on));
	}
	notifyKey.onclick = async () => {
		if (notifyOn()) {
			store("notify", "off");
			return notifyButton();
		}
		const answer = await Notification.requestPermission();
		if (answer === "granted") {
			store("notify", "on");
			note(__("Desktop notifications on"));
		} else note(__("Notifications are blocked for this site in your browser settings"));
		notifyButton();
	};
	notifyButton();
	// Only while this tab is hidden, and once across tabs (the latest message time is shared).
	function desktopNotify(list, stamp) {
		if (!notifyOn() || !document.hidden || (prefs("notified") || "") >= stamp) return;
		store("notified", stamp);
		for (const r of list.slice(0, 3)) {
			try {
				const n = new Notification(name(r), {
					body: r.mentioned
						? __("You were mentioned")
						: __("{0} unread messages", [r.unread]),
					tag: "daily-chat-" + r.id,
				});
				n.onclick = () => {
					window.focus();
					openAt({ room: r.id });
					n.close();
				};
			} catch (e) {
				// some browsers only allow notifications from a service worker
			}
		}
	}
	const mutedRooms = () => {
		try {
			return new Set(JSON.parse(prefs("muted") || "[]"));
		} catch (e) {
			return new Set();
		}
	};
	const isMuted = (id) => mutedRooms().has(id);
	function toggleMute(id) {
		const set = mutedRooms();
		if (set.has(id)) set.delete(id);
		else set.add(id);
		store("muted", JSON.stringify([...set]));
		note(set.has(id) ? __("Conversation muted") : __("Conversation unmuted"));
		chooseLayout();
	}
	function avatar(label, glyph) {
		const a = make(
			"span",
			"dc-initial",
			String(label || "?")
				.trim()
				.split(/ +/)
				.slice(0, 2)
				.map((w) => w[0])
				.join(" ")
		);
		if (glyph) a.innerHTML = icon(glyph);
		a.setAttribute("aria-hidden", "true");
		return a;
	}
	// Fill a list row or the room header with avatar, name and subtitle.
	function person(r, target) {
		target.classList.toggle("dc-presence", !!r.online && !r.self);
		const a = avatar(r.label, r.channel ? "hash" : r.team ? "team" : r.self ? "note" : "");
		const descr = r.channel
			? r.description || __("{0} members", [r.size || 0])
			: r.team
			? __("{0} members", [r.size || 0])
			: r.self
			? __("Only visible to you")
			: [r.online ? __("Active recently") : "", r.portal ? __("Website user") : "", r.sub]
					.filter(Boolean)
					.join(" · ");
		const body = make("span", "dc-grow");
		body.append(make("span", "dc-title", name(r)), make("span", "dc-sub", descr));
		target.append(a, body);
		if (!r.team && !r.self && r.sub)
			target.title =
				r.sub +
				" · " +
				(r.online ? __("Active in the last 5 minutes") : __("No recent activity"));
	}
	const caption = (left, right) => {
		const c = make("div", "dc-caption");
		c.append(make("span", "", left), make("span", "", right || ""));
		return c;
	};
	const sortRooms = (a, b) =>
		Number(!!b.unread) - Number(!!a.unread) ||
		(b.latest || "").localeCompare(a.latest || "") ||
		Number(!!b.online && !b.self) - Number(!!a.online && !a.self) ||
		Number(!!a.self) - Number(!!b.self) ||
		name(a).localeCompare(name(b));

	const inTab = (r) =>
		tab === "channels" ? !!r.channel : tab === "groups" ? r.team && !r.channel : !r.team;

	function directory() {
		if (room && !full) return;
		const raw = search.value.trim();
		const q = norm(raw);
		const frag = document.createDocumentFragment();
		const items = rooms
			.filter((r) => inTab(r) && (!q || norm([name(r), r.sub].join(" ")).includes(q)))
			.sort(sortRooms);

		const creating = cfg.allow_groups && host.dialogs && !q;
		if (tab === "groups" && creating)
			frag.append(btn("dc-choice dc-new", __("New group"), () => newGroup("Group"), "plus"));
		if (tab === "channels" && creating)
			frag.append(
				btn("dc-choice dc-new", __("New channel"), () => newGroup("Channel"), "plus")
			);
		frag.append(
			caption(
				tab === "channels"
					? __("Your channels")
					: tab === "groups"
					? __("Groups")
					: q
					? __("Chats")
					: __("Recent chats"),
				q ? String(items.length) : ""
			)
		);
		for (const r of items) {
			const b = btn("dc-choice" + (r.id === room ? " dc-active" : ""), "", () =>
				select(r.id)
			);
			b.dataset.r = r.id;
			person(r, b);
			if (isMuted(r.id))
				b.insertAdjacentHTML(
					"beforeend",
					`<span class="dc-muted">${icon("bellOff")}</span>`
				);
			if (r.mentioned) b.append(make("span", "dc-mark dc-at", "@"));
			if (r.unread) b.append(make("span", "dc-mark", String(r.unread)));
			frag.append(b);
		}
		if (!items.length)
			frag.append(
				make(
					"div",
					"dc-empty",
					q
						? __("No matching conversations")
						: tab === "channels"
						? __("You haven't joined any channel yet")
						: tab === "groups"
						? __("You are not in any group yet")
						: __("No recent chats")
				)
			);

		const hit = found.get(raw);
		if (tab === "chats") {
			const shown = new Set(items.map((r) => r.peer).filter(Boolean));
			const others = (hit?.users || []).filter((u) => !shown.has(u.user));
			if (!hit || others.length) {
				frag.append(caption(__("People"), hit ? "" : __("Searching…")));
				for (const u of others) {
					const b = btn("dc-choice", "", () => openWith(u.user));
					b.dataset.u = u.user;
					person({ label: u.label, sub: u.sub, online: u.online, portal: u.portal }, b);
					frag.append(b);
				}
			}
		}
		// Staff browse the channels they haven't joined.
		if (tab === "channels" && cfg.kind === "staff") {
			const other = hit?.channels || [];
			if (!hit || other.length) {
				frag.append(caption(__("Browse channels"), hit ? "" : __("Searching…")));
				for (const ch of other) {
					const b = btn("dc-choice", "", () => joinChannel(ch.id));
					b.dataset.c = ch.id;
					person({ ...ch, team: true, channel: true }, b);
					b.append(make("span", "dc-join", __("Join")));
					frag.append(b);
				}
			}
		}
		if (raw.length >= 2) {
			frag.append(
				caption(__("Messages"), hit ? String(hit.results.length) : __("Searching…"))
			);
			for (const res of hit?.results || []) frag.append(hitRow(res, false));
			if (hit && !hit.results.length) frag.append(make("div", "dc-empty", __("No results")));
		}

		const el = document.activeElement;
		const focus = list.contains(el) ? el.dataset.r || el.dataset.u || el.dataset.c : "";
		const top = list.scrollTop;
		list.replaceChildren(frag);
		if (focus)
			list.querySelector(
				["r", "u", "c"].map((k) => `[data-${k}="${CSS.escape(focus)}"]`).join(",")
			)?.focus({ preventScroll: true });
		list.scrollTop = top;
	}

	function hitRow(res, inRoom) {
		const r = byId(res.room);
		const b = btn("dc-choice dc-hit", "", () => jump(res));
		b.append(avatar(res.sender));
		const body = make("span", "dc-grow");
		const title = make(
			"span",
			"dc-title",
			inRoom ? (res.mine ? __("You") : res.sender) : r ? name(r) : ""
		);
		const when = make(
			"time",
			"",
			res.at.slice(8, 10) + "/" + res.at.slice(5, 7) + " · " + res.at.slice(11, 16)
		);
		when.dir = "ltr";
		title.append(" ", when);
		const text = make(
			"span",
			"dc-sub",
			(inRoom ? "" : (res.mine ? __("You") : res.sender) + ": ") + res.text
		);
		text.dir = "auto";
		body.append(title, text);
		b.append(body);
		return b;
	}

	// Server side people/channel/message search, debounced.
	function lookup() {
		clearTimeout(lookupTimer);
		const raw = search.value.trim();
		const cached = found.get(raw);
		if (cached && Date.now() - cached.at < (raw ? 30000 : 120000)) return;
		lookupTimer = setTimeout(
			async () => {
				if (search.value.trim() !== raw) return;
				try {
					const [users, chans, msgs] = await Promise.all([
						api("users", { q: raw }),
						cfg.kind === "staff" ? api("channels", { q: raw }) : null,
						raw.length >= 2 ? api("search", { q: raw }) : null,
					]);
					if (found.size > 40) found.clear();
					found.set(raw, {
						users: users.users || [],
						channels: chans?.channels || [],
						results: msgs?.results || [],
						at: Date.now(),
					});
				} catch (e) {
					found.set(raw, { users: [], channels: [], results: [], at: Date.now() });
				}
				if (search.value.trim() === raw) directory();
			},
			raw ? 300 : 0
		);
	}
	search.oninput = () => {
		list.scrollTop = 0;
		directory();
		lookup();
	};

	async function openWith(login) {
		if (busy) return;
		try {
			const res = await act("open", { user: login });
			if (!res?.room) return;
			pinned = res.room;
			if (!byId(res.room.id)) rooms.push(res.room);
			search.value = "";
			select(res.room.id);
		} catch (e) {
			// the server already showed why
		}
	}

	async function joinChannel(id) {
		if (busy) return;
		try {
			const res = await act("channel_join", { channel: id });
			if (!res?.room) return;
			if (!byId(res.room.id)) rooms.push(res.room);
			found.clear();
			search.value = "";
			select(res.room.id);
		} catch (e) {
			// the server already showed why
		}
	}

	// Open a search result (or a notification link): the room, its thread, then the message.
	function jump(res) {
		if (!byId(res.room)) return;
		focusMsg = res.id;
		seekPages = 0;
		search.value = "";
		if (room === res.room && thread === (res.thread || "")) {
			showRoomSearch(false);
			seekFocus();
			return;
		}
		if (room !== res.room) select(res.room);
		if (res.thread) openThread(res.thread);
		else if (thread) closeThread();
	}

	// Scroll to the message picked from search, loading older pages if needed.
	function seekFocus() {
		if (!focusMsg || !fresh) return;
		const node = log.querySelector(`[data-id="${CSS.escape(focusMsg)}"]`);
		if (node) {
			node.scrollIntoView({ block: "center" });
			node.classList.add("dc-found");
			setTimeout(() => node.classList.remove("dc-found"), 2600);
			focusMsg = "";
		} else if (more && seekPages++ < 10) {
			setTimeout(loadOlder, 0);
		} else {
			focusMsg = "";
			note(__("The message is no longer available"));
		}
	}

	// ------------------------------------------------------------ in-room search
	function showRoomSearch(on) {
		searching = on;
		roomSearch.value = on ? roomSearch.value : "";
		hits.replaceChildren();
		chooseLayout();
		if (on) roomSearch.focus({ preventScroll: true });
	}
	roomSearch.oninput = () => {
		clearTimeout(roomLookupTimer);
		const q = roomSearch.value.trim();
		const dest = room;
		if (q.length < 2) {
			hits.replaceChildren(make("div", "dc-empty", __("Type at least 2 letters")));
			return;
		}
		roomLookupTimer = setTimeout(async () => {
			try {
				const res = await api("search", { q, room: dest });
				if (room !== dest || roomSearch.value.trim() !== q) return;
				const frag = document.createDocumentFragment();
				frag.append(caption(__("Messages"), String(res.results.length)));
				for (const r of res.results) frag.append(hitRow(r, true));
				if (!res.results.length) frag.append(make("div", "dc-empty", __("No results")));
				hits.replaceChildren(frag);
			} catch (e) {
				note(__("Search failed. Try again."));
			}
		}, 300);
	};
	roomSearch.onkeydown = (e) => {
		if (e.key === "Escape") showRoomSearch(false);
	};

	// ------------------------------------------------------------ groups
	const peopleOptions = (txt) =>
		api("users", { q: txt || "" }).then((r) =>
			(r.users || []).map((u) => ({ value: u.user, description: u.label }))
		);

	function newGroup(type) {
		const channel = type === "Channel";
		const fields = [
			{
				fieldname: "title",
				fieldtype: "Data",
				label: channel ? __("Channel name") : __("Group name"),
				reqd: 1,
				length: 80,
			},
		];
		if (channel)
			fields.push({
				fieldname: "description",
				fieldtype: "Small Text",
				label: __("Description"),
				description: __("Every staff member can find and join a channel."),
			});
		fields.push({
			fieldname: "users",
			fieldtype: "MultiSelectPills",
			label: __("Members"),
			get_data: peopleOptions,
			description: channel
				? __("Optional: people to add now")
				: __("Up to {0} members including you", [cfg.max_group_members]),
		});
		const d = new frappe.ui.Dialog({
			title: channel ? __("New channel") : __("New group"),
			fields,
			primary_action_label: __("Create"),
			primary_action: async (v) => {
				try {
					const res = await act("group_create", {
						type,
						title: v.title,
						description: v.description || "",
						users: v.users || [],
					});
					d.hide();
					if (res?.room) {
						rooms.push(res.room);
						select(res.room.id);
						frappe.show_alert({
							message: channel ? __("Channel created") : __("Group created"),
							indicator: "green",
						});
					}
				} catch (e) {
					// the server already showed why
				}
			},
		});
		d.show();
	}

	async function groupDialog(r) {
		let info;
		try {
			info = await act("group_info", { room: r.id });
		} catch (e) {
			return;
		}
		const manage = !!info.can_manage;
		const channel = !!info.channel;
		const rows = info.members
			.map(
				(m) => `<label class="dc-member">
					${manage && !m.me ? `<input type="checkbox" data-remove="${esc(m.user)}">` : ""}
					<span class="dc-grow"><b>${esc(m.label)}</b> <small class="text-muted">${esc(
					m.user
				)}</small></span>
					${m.admin ? `<span class="indicator-pill blue">${esc(__("Admin"))}</span>` : ""}
				</label>`
			)
			.join("");
		const fields = [];
		if (manage) {
			fields.push({
				fieldname: "title",
				fieldtype: "Data",
				label: channel ? __("Channel name") : __("Group name"),
				default: info.title,
				reqd: 1,
				length: 80,
			});
			if (channel)
				fields.push({
					fieldname: "description",
					fieldtype: "Small Text",
					label: __("Description"),
					default: info.description,
				});
		} else if (info.description)
			fields.push({
				fieldname: "about",
				fieldtype: "HTML",
				options: `<p class="text-muted">${esc(info.description)}</p>`,
			});
		fields.push({
			fieldname: "members_html",
			fieldtype: "HTML",
			label: __("Members"),
			options: `<div class="dc-members"><div class="text-muted small">${esc(
				manage ? __("Tick members to remove them") : __("Members")
			)}</div>${rows}</div>`,
		});
		if (manage)
			fields.push({
				fieldname: "add",
				fieldtype: "MultiSelectPills",
				label: __("Add members"),
				get_data: peopleOptions,
			});
		const d = new frappe.ui.Dialog({
			title: info.title,
			fields,
			primary_action_label: manage ? __("Save") : __("Close"),
			primary_action: async (v) => {
				if (!manage) return d.hide();
				const remove = [...d.$wrapper[0].querySelectorAll("[data-remove]:checked")].map(
					(c) => c.dataset.remove
				);
				try {
					const res = await act("group_update", {
						room: r.id,
						title: v.title,
						...(channel ? { description: v.description || "" } : {}),
						add: v.add || [],
						remove,
					});
					d.hide();
					if (res?.room) Object.assign(r, res.room);
					layoutKey = "";
					refresh();
				} catch (e) {
					// the server already showed why
				}
			},
			secondary_action_label: channel ? __("Leave channel") : __("Leave group"),
			secondary_action: () =>
				frappe.confirm(
					channel ? __("Leave this channel?") : __("Leave this group?"),
					async () => {
						try {
							await act("group_leave", { room: r.id });
							d.hide();
							rooms = rooms.filter((x) => x.id !== r.id);
							select("");
							frappe.show_alert({
								message: channel
									? __("You left the channel")
									: __("You left the group"),
								indicator: "green",
							});
						} catch (e) {
							// the server already showed why
						}
					}
				),
		});
		d.show();
	}

	// ------------------------------------------------------------ conversation
	const visibleMsg = (id) => messages.find((m) => m.id === id && m.end > Date.now());
	function hideConfirm() {
		confirmBox.hidden = true;
		confirmBox.replaceChildren();
		delete confirmBox.dataset.msg;
	}
	function toggle(val) {
		open = val;
		panel.classList.toggle("dc-closed", !open);
		box.hidden = !open;
		expanded();
		store("fold", open ? "0" : "1");
		if (open) {
			refresh();
			if (!room) {
				lookup();
				search.focus({ preventScroll: true });
			}
		} else {
			hideConfirm();
			launcher.focus({ preventScroll: true });
		}
	}
	$("#dc-hide").onclick = () => toggle(false);
	launcher.onclick = () => toggle(!open);

	function chooseLayout() {
		const r = byId(room);
		priv.setAttribute("aria-pressed", String(tab === "chats"));
		team.setAttribute("aria-pressed", String(tab === "groups"));
		chan.setAttribute("aria-pressed", String(tab === "channels"));
		list.hidden = mainSearch.hidden = !!r && !full;
		$("#dc-full").hidden = full || !host.fullView;
		$("#dc-hide").hidden = full;
		header.hidden = composer.hidden = !r;
		log.hidden = !r || searching;
		hits.hidden = roomSearchBar.hidden = !r || !searching;
		header.replaceChildren();
		if (!r) {
			if (full) {
				log.hidden = false;
				log.replaceChildren(make("div", "dc-empty", __("Choose a conversation")));
			}
			return directory();
		}
		if (full) directory();
		if (thread) {
			// Thread view: back goes to the room.
			header.append(btn("dc-icon", "", closeThread, "back", __("Back to the conversation")));
			const body = make("span", "dc-grow");
			body.append(make("span", "dc-title", __("Thread")), make("span", "dc-sub", name(r)));
			header.append(avatar("", "thread"), body);
			return;
		}
		header.append(btn("dc-icon", "", () => select(""), "back", __("Back to conversations")));
		person(r, header);
		header.append(
			btn(
				"dc-icon",
				"",
				() => showRoomSearch(!searching),
				searching ? "close" : "search",
				__("Search in this conversation")
			)
		);
		header.append(
			btn(
				"dc-icon",
				"",
				() => toggleMute(r.id),
				isMuted(r.id) ? "bellOff" : "bell",
				isMuted(r.id) ? __("Unmute conversation") : __("Mute conversation")
			)
		);
		if (r.team && host.dialogs)
			header.append(btn("dc-icon", "", () => groupDialog(r), "team", __("Members")));
	}
	// Start a fresh view (a room, or a thread in it).
	function resetView() {
		version++;
		messages = [];
		root = null;
		fresh = false;
		older = false;
		painted = "";
		ref = "";
		editing = "";
		roomAsOf = "";
		picker = "";
		upload = null;
		more = false;
		searching = false;
		roomSearch.value = "";
		files.value = "";
		lastRead = "";
		mentioned.clear();
		hideSuggest();
		hideConfirm();
		note("");
		log.replaceChildren(make("div", "dc-empty", __("Opening conversation…")));
	}
	const draftKey = () => (thread ? room + "#" + thread : room);
	function select(id) {
		if (busy) return;
		if (room && !editing) drafts.set(draftKey(), edit.value);
		room = id;
		thread = "";
		const r = byId(id);
		if (r) tab = r.channel ? "channels" : r.team ? "groups" : "chats";
		resetView();
		if (!id) focusMsg = "";
		edit.value = drafts.get(room) || "";
		chooseLayout();
		ready();
		if (id) refresh();
		else {
			lookup();
			search.focus({ preventScroll: true });
		}
	}
	function openThread(id) {
		if (busy || !room) return;
		if (!editing) drafts.set(draftKey(), edit.value);
		thread = id;
		resetView();
		edit.value = drafts.get(draftKey()) || "";
		chooseLayout();
		ready();
		refresh();
	}
	function closeThread() {
		if (busy) return;
		const from = thread;
		if (!editing) drafts.set(draftKey(), edit.value);
		thread = "";
		resetView();
		if (from && !focusMsg) focusMsg = from;
		edit.value = drafts.get(room) || "";
		chooseLayout();
		ready();
		refresh();
	}
	const showTab = (name) => () => {
		tab = name;
		select("");
	};
	priv.onclick = showTab("chats");
	team.onclick = showTab("groups");
	chan.onclick = showTab("channels");

	function stopEditing() {
		editing = "";
		edit.value = drafts.get(draftKey()) || "";
		ready();
	}
	function ready() {
		const target = visibleMsg(ref);
		if (!target) ref = "";
		const changing = editing && visibleMsg(editing);
		if (editing && !changing) editing = "";
		quote.replaceChildren();
		quote.hidden = !target && !upload && !changing;
		if (changing) {
			quote.append(
				make("span", "", __("Editing message")),
				btn("dc-icon", "", stopEditing, "close", __("Cancel editing"))
			);
		} else if (target || upload) {
			const parts = [];
			if (target)
				parts.push(
					__("Reply to {0}", [target.sender]) +
						" · " +
						(target.text || target.file).slice(0, 72)
				);
			if (upload) parts.push(upload.name);
			quote.append(
				make("span", "", parts.join(" • ")),
				btn(
					"dc-icon",
					"",
					() => {
						if (upload) {
							upload = null;
							files.value = "";
						} else ref = "";
						ready();
					},
					"close",
					upload ? __("Remove attachment") : __("Cancel quote")
				)
			);
		}
		edit.style.height = "auto";
		edit.style.height = Math.min(84, Math.max(35, edit.scrollHeight)) + "px";
		edit.disabled = busy;
		sendKey.disabled = busy || !fresh || (!edit.value.trim() && !upload);
		$("#dc-attach").disabled = busy || !!editing;
	}
	// ------------------------------------------------------------ @mentions
	async function roomPeople(id) {
		if (people.has(id)) return people.get(id);
		const r = byId(id);
		let list = [];
		if (r?.peer) list = [{ user: r.peer, label: r.label }];
		else if (r?.team) {
			try {
				const info = await api("group_info", { room: id });
				// Portal viewers don't get other members' logins, so they can't mention them.
				list = info.members
					.filter((m) => m.user && !m.me)
					.map((m) => ({ user: m.user, label: m.label }));
			} catch (e) {
				list = [];
			}
		}
		people.set(id, list);
		return list;
	}
	function hideSuggest() {
		suggestions = [];
		suggest.hidden = true;
		suggest.replaceChildren();
	}
	// The "@word" being typed just before the caret, if any.
	function mentionToken() {
		const before = edit.value.slice(0, edit.selectionStart);
		const m = /(^|\s)@([^\s@]{0,30})$/.exec(before);
		return m ? { start: before.length - m[2].length - 1, q: norm(m[2]) } : null;
	}
	async function showSuggest() {
		const token = mentionToken();
		if (!token || !room || editing) return hideSuggest();
		const dest = room;
		const list = await roomPeople(dest);
		if (dest !== room) return;
		suggestions = list.filter((p) => norm(p.label).includes(token.q)).slice(0, 6);
		suggest.replaceChildren(
			...suggestions.map((p, i) => {
				const b = btn("dc-choice", "", () => pickMention(p));
				b.setAttribute("role", "option");
				if (!i) b.classList.add("dc-on");
				person({ label: p.label }, b);
				return b;
			})
		);
		suggest.hidden = !suggestions.length;
	}
	function pickMention(p) {
		const token = mentionToken();
		if (!token) return hideSuggest();
		const label = "@" + p.label;
		mentioned.set(label, p.user);
		const rest = edit.value.slice(edit.selectionStart);
		edit.value = edit.value.slice(0, token.start) + label + " " + rest;
		const caret = token.start + label.length + 1;
		edit.setSelectionRange(caret, caret);
		hideSuggest();
		ready();
		edit.focus();
	}
	// Logins whose "@Full Name" is still in the text.
	const mentionsIn = (text) =>
		[...mentioned].filter(([label]) => text.includes(label)).map(([, login]) => login);

	edit.oninput = () => {
		ready();
		showSuggest();
	};
	edit.onkeydown = (e) => {
		if (!suggest.hidden && (e.key === "Enter" || e.key === "Tab") && suggestions.length) {
			e.preventDefault();
			pickMention(suggestions[0]);
		} else if (!suggest.hidden && e.key === "Escape") {
			hideSuggest();
		} else if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
			e.preventDefault();
			sendKey.click();
		} else if (e.key === "Escape" && editing) stopEditing();
	};

	$("#dc-attach").onclick = () => files.click();
	files.onchange = () => {
		const f = files.files[0];
		if (!f) return;
		if (
			f.size > cfg.max_bytes ||
			f.size < 18 ||
			f.name.length > 100 ||
			!/[.](pdf|png|webp|jpe?g)$/i.test(f.name)
		) {
			note(__("Choose an image or PDF up to {0} MB with a short name", [cfg.max_mb]));
			files.value = "";
			return;
		}
		upload = f;
		ready();
	};
	const fileData = (f) =>
		new Promise((ok, no) => {
			const reader = new FileReader();
			reader.onerror = no;
			reader.onload = () => ok(String(reader.result).split(",")[1]);
			reader.readAsDataURL(f);
		});

	async function saveEdit() {
		const dest = room,
			id = editing;
		busy = true;
		ready();
		try {
			await act("edit", { room: dest, id, text: edit.value.trim() });
			if (room === dest) {
				editing = "";
				edit.value = drafts.get(dest) || "";
				painted = "";
				await refresh();
			}
		} catch (e) {
			// the server already showed why
		} finally {
			busy = false;
			ready();
		}
	}
	function startEditing(m) {
		if (busy || !visibleMsg(m.id)) return;
		if (!editing) drafts.set(room, edit.value);
		editing = m.id;
		ref = "";
		upload = null;
		files.value = "";
		edit.value = m.text;
		ready();
		edit.focus();
	}
	function askDelete(m) {
		const dest = room;
		if (!visibleMsg(m.id)) return;
		hideConfirm();
		confirmBox.dataset.msg = m.id;
		confirmBox.hidden = false;
		const yes = btn("dc-primary", __("Delete"), async () => {
			if (!visibleMsg(m.id) || room !== dest || busy) return;
			busy = true;
			yes.disabled = true;
			try {
				await act("delete", { room: dest, id: m.id });
				hideConfirm();
				if (editing === m.id) stopEditing();
				painted = "";
				await refresh();
			} catch (e) {
				// the server already showed why
			} finally {
				busy = false;
				yes.disabled = false;
				ready();
			}
		});
		confirmBox.append(
			make("div", "", __("Delete this message for everyone?")),
			yes,
			btn("", __("Cancel"), hideConfirm)
		);
	}

	sendKey.onclick = async () => {
		if (busy || !fresh || !room || (!upload && !edit.value.trim())) return;
		if (editing) return saveEdit();
		busy = true;
		ready();
		const dest = room,
			inThread = thread,
			draft = draftKey();
		const text = edit.value.trim();
		hideSuggest();
		// Retrying the same message reuses its nonce, so the server stores it once.
		const key = [
			dest,
			inThread,
			text,
			ref,
			upload?.name,
			upload?.size,
			upload?.lastModified,
		].join("|");
		const token = lastAttempt?.key === key ? lastAttempt.token : nonce();
		lastAttempt = { key, token };
		try {
			const res = await api("send", {
				room: dest,
				text,
				ref,
				thread: inThread,
				mentions: mentionsIn(text),
				nonce: token,
				file: upload?.name || "",
				media: upload ? await fileData(upload) : "",
			});
			if (!res.sent) throw Error();
			lastAttempt = null;
			drafts.delete(draft);
			if (room === dest && thread === inThread) {
				edit.value = "";
				mentioned.clear();
				ref = "";
				upload = null;
				files.value = "";
				note("");
				painted = "";
				fresh = false;
				await refresh();
			}
		} catch (e) {
			if (dest === room)
				note(__("Couldn't send. Check the attachment or quote and try again."));
		} finally {
			busy = false;
			ready();
			if (dest === room) edit.focus({ preventScroll: true });
		}
	};

	async function download(m) {
		if (!visibleMsg(m.id)) return;
		const dest = room;
		try {
			const r = await api("media", { room: dest, id: m.id });
			if (room !== dest || !visibleMsg(m.id) || !r.media) {
				note(__("The attachment has expired"));
				return;
			}
			const raw = atob(r.media);
			const arr = Uint8Array.from(raw, (c) => c.charCodeAt(0));
			const a = make("a");
			a.download =
				__("attachment") +
				"-" +
				m.id.slice(-6) +
				"." +
				r.file.split(".").pop().toLowerCase();
			a.href = URL.createObjectURL(new Blob([arr], { type: "application/octet-stream" }));
			a.click();
			setTimeout(() => URL.revokeObjectURL(a.href), 12000);
		} catch (e) {
			note(__("Couldn't download the attachment"));
		}
	}

	// Optional: save a message as a letter draft through Daily Chat Settings > Draft API method.
	function formal(m) {
		const dest = room;
		if (!visibleMsg(m.id)) return;
		const r = byId(dest);
		hideConfirm();
		confirmBox.dataset.msg = m.id;
		confirmBox.hidden = false;
		const text = make(
			"div",
			"",
			__(
				"Save this message as a permanent letter draft? It won't be sent automatically and the attachment isn't copied."
			)
		);
		const yes = btn("dc-primary", __("Save draft"), async () => {
			if (!visibleMsg(m.id) || room !== dest || busy) return;
			busy = true;
			yes.disabled = true;
			ready();
			try {
				const result = await api(
					"draft",
					{
						ticket: "daily-" + m.id,
						subject: __("Chat follow-up · {0}", [name(r)]).slice(0, 138),
						body: m.sender + " · " + m.at.slice(0, 16) + "\n" + m.text,
						employee_ids: [],
						users: r.peer ? [r.peer] : [],
						needs_reply: 0,
					},
					cfg.mailbox_api
				);
				if (dest === room) {
					hideConfirm();
					note(__("Draft saved · {0}", [result]), true);
				}
			} catch (e) {
				note(__("Couldn't save the draft"));
			} finally {
				busy = false;
				yes.disabled = false;
				ready();
			}
		});
		confirmBox.append(text, yes, btn("", __("Cancel"), hideConfirm));
	}

	function left(m) {
		if (!Number.isFinite(m.end)) return "";
		const n = Math.ceil((m.end - Date.now()) / 60000);
		if (n <= 0) return __("Expired");
		const h = Math.floor(n / 60);
		const parts = [h ? __("{0} h", [h]) : "", n % 60 ? __("{0} min", [n % 60]) : ""];
		return __("Disappears in {0}", [parts.filter(Boolean).join(" ")]);
	}
	async function react(m, emoji) {
		if (!visibleMsg(m.id) && root?.id !== m.id) return;
		picker = "";
		try {
			await act("react", { room, id: m.id, emoji });
			painted = "";
			refresh();
		} catch (e) {
			// the server already showed why
		}
	}
	function reactions(m) {
		const row = make("div", "dc-reactions");
		for (const r of m.reactions || []) {
			const chip = btn("dc-react" + (r.mine ? " dc-on" : ""), r.e + " " + r.n, () =>
				react(m, r.e)
			);
			chip.setAttribute("aria-pressed", String(!!r.mine));
			row.append(chip);
		}
		if (picker === m.id)
			for (const e of REACTIONS) row.append(btn("dc-react dc-pick", e, () => react(m, e)));
		return row.childElementCount ? row : null;
	}
	function message(m, isRoot) {
		const line = make(
			"div",
			"dc-story" +
				(m.mine ? " dc-mine" : "") +
				(m.mentions_me ? " dc-mention" : "") +
				(isRoot ? " dc-root" : "")
		);
		line.dataset.id = m.id;
		if (!m.mine) line.append(avatar(m.sender));
		const b = make("div", "dc-bubble"),
			who = make("div", "dc-name");
		const tm = make(
			"time",
			"",
			m.at.slice(8, 10) + "/" + m.at.slice(5, 7) + " · " + m.at.slice(11, 16)
		);
		tm.dir = "ltr";
		who.append(make("span", "", m.mine ? __("You") : m.sender), tm);
		if (m.edited) who.append(make("span", "dc-edited", __("edited")));
		b.append(who);
		const replies = () => {
			if (thread || !m.replies) return;
			b.append(
				btn(
					"dc-link dc-replies",
					m.replies === 1 ? __("1 reply") : __("{0} replies", [m.replies]),
					() => openThread(m.id),
					"thread"
				)
			);
		};
		if (m.deleted) {
			line.classList.add("dc-deleted");
			b.append(make("div", "dc-msg", __("This message was deleted")));
			replies();
			line.append(b);
			return line;
		}
		const src = m.ref && visibleMsg(m.ref);
		if (src)
			b.append(
				make(
					"div",
					"dc-quote",
					(src.sender + " · " + (src.text || src.file)).slice(0, 100)
				)
			);
		if (m.text) {
			const txt = make("div", "dc-msg", m.text);
			txt.dir = "auto";
			b.append(txt);
		}
		if (m.file)
			b.append(btn("dc-file", m.file, () => download(m), "file", __("Download attachment")));
		if (m.card) {
			const card = make("a", "dc-card");
			card.href = m.card.url;
			card.append(make("span", "dc-card-type", m.card.doctype));
			card.append(make("span", "dc-card-title", m.card.title));
			if (m.card.title !== m.card.name)
				card.append(make("span", "dc-card-name", m.card.name));
			if (m.card.status)
				card.append(make("span", "indicator-pill " + m.card.color, m.card.status));
			b.append(card);
		}
		const chips = reactions(m);
		if (chips) b.append(chips);
		replies();
		const foot = make("div", "dc-tools"),
			rem = make("span", "", left(m));
		if (Number.isFinite(m.end)) rem.dataset.ttl = m.id;
		const tools = make("div", "dc-action");
		tools.append(
			btn(
				"",
				__("Reply"),
				() => {
					if (!busy && visibleMsg(m.id)) {
						ref = m.id;
						ready();
						edit.focus();
					}
				},
				"reply",
				__("Reply to this message")
			)
		);
		if (!thread && !m.thread)
			tools.append(btn("", "", () => openThread(m.id), "thread", __("Reply in thread")));
		tools.append(
			btn(
				"",
				"",
				() => {
					picker = picker === m.id ? "" : m.id;
					painted = "";
					renderLog();
				},
				"smile",
				__("Add a reaction")
			)
		);
		if (m.text && cfg.mailbox_api)
			tools.append(
				btn("", __("Letter"), () => formal(m), "letter", __("Save as a letter draft"))
			);
		if (m.editable && m.text)
			tools.append(btn("", "", () => startEditing(m), "pencil", __("Edit message")));
		if (m.mine) tools.append(btn("", "", () => askDelete(m), "trash", __("Delete message")));
		foot.append(rem, tools);
		b.append(foot);
		line.append(b);
		return line;
	}
	function renderLog(mode) {
		const sig = (m) =>
			[
				m.id,
				m.deleted,
				m.edited,
				m.text,
				m.replies,
				JSON.stringify(m.reactions),
				m.card ? m.card.title + m.card.status : "",
			].join(":");
		const key =
			(root ? sig(root) + "|" : "") + messages.map(sig).join("/") + "-" + more + picker;
		if (painted === key) return;
		const init = !painted;
		painted = key;
		const top = log.scrollTop,
			height = log.scrollHeight;
		const bottom = height - top - log.clientHeight < 65;
		const frag = document.createDocumentFragment();
		if (root) {
			frag.append(message(root, true));
			frag.append(
				caption(
					root.replies === 1 ? __("1 reply") : __("{0} replies", [root.replies || 0]),
					""
				)
			);
		}
		if (more) frag.append(btn("dc-link", __("Older messages"), () => loadOlder()));
		if (thread && !messages.length) {
			frag.append(make("div", "dc-empty", __("No replies yet")));
		} else if (!messages.length) {
			const empty = make("div", "dc-empty");
			empty.innerHTML = icon("chat");
			empty.append(
				make(
					"b",
					"",
					TTL ? __("No messages in the last {0} hours", [TTL]) : __("No messages yet")
				),
				make("span", "", __("Start the conversation by writing a message."))
			);
			frag.append(empty);
		} else messages.forEach((m) => frag.append(message(m)));
		log.replaceChildren(frag);
		log.scrollTop =
			mode === "prepend"
				? top + log.scrollHeight - height
				: bottom || init
				? log.scrollHeight
				: top;
	}
	function expire() {
		clearTimeout(expiryTimer);
		const length = messages.length;
		messages = messages.filter((m) => m.end > Date.now());
		if (messages.length !== length) {
			if (confirmBox.dataset.msg && !visibleMsg(confirmBox.dataset.msg)) hideConfirm();
			if (ref && !visibleMsg(ref)) ready();
			renderLog();
			refresh();
		}
		const ends = messages.map((m) => m.end).filter(Number.isFinite);
		if (ends.length)
			expiryTimer = setTimeout(expire, Math.max(1, Math.min(...ends) - Date.now() + 1));
	}
	function applyRows(res, start, append) {
		if (res.root)
			root = {
				...res.root,
				end:
					res.root.ms === null || res.root.ms === undefined
						? Infinity
						: start + res.root.ms,
			};
		const mapped = res.messages
			.map((m) => ({
				...m,
				end: m.ms === null || m.ms === undefined ? Infinity : start + m.ms,
			}))
			.filter((m) => m.end > Date.now())
			.reverse();
		const known = new Map();
		if (append || older) for (const m of messages) known.set(m.id, m);
		for (const m of mapped) known.set(m.id, m);
		for (const u of res.updates || []) {
			const old = known.get(u.id);
			if (old) known.set(u.id, { ...u, end: old.end });
		}
		messages = [...known.values()].sort((a, b) => a.at.localeCompare(b.at));
		if (!older || append) more = res.more;
		if (append) older = true;
		fresh = true;
		expire();
		renderLog(append ? "prepend" : "");
		ready();
		seekFocus();
	}
	async function loadOlder() {
		if (!more || loading || !messages.length) return;
		const v = version,
			start = Date.now();
		loading = true;
		try {
			const res = await api("sync", { room, thread, before: messages[0].at });
			if (v === version && res.room === room) applyRows(res, start, true);
		} catch (e) {
			note(__("Couldn't load older messages"));
		} finally {
			loading = false;
		}
	}

	async function syncRead() {
		if (
			!open ||
			!room ||
			!fresh ||
			!home() ||
			!active ||
			!messages.length ||
			document.hidden ||
			log.scrollHeight - log.scrollTop - log.clientHeight > 28
		)
			return;
		const r = byId(room),
			last = messages[messages.length - 1],
			v = version;
		if (!r?.unread || lastRead === last.id || !last.end || last.end <= Date.now()) return;
		lastRead = last.id;
		try {
			const x = await api("read", { room, id: last.id });
			if (
				v === version &&
				x.seen &&
				byId(room) &&
				messages[messages.length - 1]?.id === last.id
			) {
				byId(room).unread = 0;
				counts();
			}
		} catch (e) {
			lastRead = "";
		}
	}
	log.onscroll = () => requestAnimationFrame(syncRead);
	new IntersectionObserver(
		(entries) => {
			active = entries[0].isIntersecting;
			if (active) syncRead();
		},
		{ threshold: 0.25 }
	).observe(log);

	function collapse(yes) {
		open = !yes;
		panel.classList.toggle("dc-closed", yes);
		box.hidden = yes;
		expanded();
	}

	function reset() {
		panel.hidden = true;
		lastSync = "";
		previousIncoming.clear();
		replayPulse = false;
		rooms = [];
		messages = [];
		drafts.clear();
		found.clear();
		ref = "";
		upload = null;
		edit.value = "";
		files.value = "";
		lastAttempt = null;
		hideConfirm();
		header.replaceChildren();
		quote.replaceChildren();
		log.replaceChildren();
		list.replaceChildren();
		room = "";
	}

	async function refresh() {
		if (!home() || !panel.isConnected) return;
		if (polling) {
			requestAgain = true;
			return;
		}
		polling = true;
		const sv = soundVersion,
			v = version,
			start = Date.now(),
			requested = open && !document.hidden ? room : "",
			inThread = requested ? thread : "";
		try {
			const res = await api("sync", {
				room: requested,
				thread: inThread,
				since: requested && requested === room ? roomAsOf : "",
			});
			if (v !== version || !home()) return;
			if (!res.enabled) return reset();
			const first = panel.hidden;
			panel.hidden = false;
			rooms = res.rooms;
			// A direct chat opened from search stays listed until it has messages.
			if (room && !byId(room) && pinned?.id === room) rooms.push(pinned);
			if (
				!soundBusy &&
				sv === soundVersion &&
				(first || res.sound !== (beep ? "on" : "off"))
			)
				setSound(res.sound);
			counts(res.as_of);
			// A notification link asked for a room: open it once the room list is in.
			if (pendingOpen && byId(pendingOpen.room)) {
				const target = pendingOpen;
				pendingOpen = null;
				jump(target);
				return;
			}
			if (requested && res.room !== requested) {
				select("");
				return;
			}
			if (inThread && res.thread !== inThread) {
				closeThread();
				note(__("This thread is no longer available"));
				return;
			}
			if (status.dataset.error) {
				delete status.dataset.error;
				note("");
			}
			const k = JSON.stringify(rooms);
			if (first || layoutKey !== k) {
				layoutKey = k;
				if (!searching || !room) chooseLayout();
			}
			if (requested && open) {
				applyRows(res, start, false);
				roomAsOf = res.as_of;
				requestAnimationFrame(syncRead);
			}
		} catch (e) {
			if (!panel.hidden && v === version) {
				status.dataset.error = "1";
				note(__("Couldn't refresh the chat. Retrying."));
			} else if (panel.hidden) console.warn("Daily Chat unavailable");
		} finally {
			polling = false;
			if (requestAgain) {
				requestAgain = false;
				requestAnimationFrame(refresh);
			}
		}
	}

	// ------------------------------------------------------------ placement
	let place = () => {};
	function expanded() {
		launcher.hidden = false;
		launcher.setAttribute("aria-expanded", String(open));
		launcher.setAttribute("aria-controls", "dc-conversations");
		launcher.title = open ? __("Hide chat") : __("Open chat");
		place();
	}
	// Keep page keyboard shortcuts from firing while typing in the panel.
	panel.addEventListener("keydown", (e) => {
		if (e.target.matches("textarea,input") && !e.ctrlKey && !e.metaKey) e.stopPropagation();
	});

	function mount() {
		if (!home()) return;
		if (!panel.isConnected) {
			place = host.attach(panel, launcher) || place;
			collapse(prefs("fold") !== "0");
		}
		place();
		if (panel.hidden || !rooms.length || open) refresh();
	}

	// ------------------------------------------------------------ realtime + polling
	// The server pushes {room, kind} to members; the event has no content, so just sync.
	const socket = () => frappe.realtime?.socket;
	if (cfg.realtime && frappe.realtime?.on) {
		frappe.realtime.on("daily_chat", () => {
			if (home() && panel.isConnected) refresh();
		});
	}
	// While the socket is up, poll only as a safety net (about once a minute).
	const safetyTicks = Math.max(1, Math.round(60 / cfg.poll_seconds));
	const live = () => !!(cfg.realtime && socket()?.connected);

	host.onRoute(() => requestAnimationFrame(mount));
	document.addEventListener("visibilitychange", () => {
		if (!document.hidden && home()) {
			expire();
			mount();
			if (!panel.hidden && rooms.length) refresh();
			if (replayPulse) {
				replayPulse = false;
				flash();
			}
		}
	});
	window.addEventListener("pageshow", () => {
		if (home()) mount();
	});
	setInterval(() => {
		if (!home()) return;
		if (!panel.isConnected) {
			mount();
			return;
		}
		viewTick++;
		if (!document.hidden)
			for (const node of log.querySelectorAll("[data-ttl]")) {
				const m = visibleMsg(node.dataset.ttl);
				if (m) node.textContent = left(m);
			}
		if (live() ? viewTick % safetyTicks : (panel.hidden || document.hidden) && viewTick % 3)
			return;
		refresh();
	}, cfg.poll_seconds * 1000);
	requestAnimationFrame(() => requestAnimationFrame(mount));
	// Open a room (and optionally a thread / message), e.g. from a mention notification.
	function openAt(target) {
		if (!target?.room) return;
		pendingOpen = { room: target.room, id: target.id || "", thread: target.thread || "" };
		if (!open) toggle(true);
		else refresh();
	}
	// Full-page view (/app/daily-chat): move the same panel into the page and back.
	function dock(container) {
		full = true;
		container.append(panel);
		panel.classList.add("dc-full");
		panel.classList.remove("dc-closed");
		open = true;
		box.hidden = false;
		chooseLayout();
		refresh();
		if (!room) lookup();
	}
	function undock() {
		if (!full) return;
		full = false;
		panel.classList.remove("dc-full");
		document.body.append(panel);
		collapse(prefs("fold") !== "0");
		chooseLayout();
		place();
	}
	$("#dc-full").onclick = () => frappe.set_route("daily-chat");

	// "Share in chat" from a form: pick a conversation, send the document's link.
	function share(doc) {
		const url = `${location.origin}/app/${frappe.router.slug(
			doc.doctype
		)}/${encodeURIComponent(doc.name)}`;
		const options = rooms
			.filter((r) => !r.inactive)
			.sort(sortRooms)
			.map((r) => ({ value: r.id, label: name(r) }));
		const d = new frappe.ui.Dialog({
			title: __("Share in chat"),
			fields: [
				{
					fieldname: "room",
					fieldtype: "Select",
					label: __("Conversation"),
					options,
					reqd: 1,
				},
				{ fieldname: "note", fieldtype: "Small Text", label: __("Message") },
			],
			primary_action_label: __("Share"),
			primary_action: async (v) => {
				try {
					await act("send", {
						room: v.room,
						text: ((v.note || "").trim() + "\n" + url).trim(),
						nonce: nonce(),
					});
					d.hide();
					frappe.show_alert({ message: __("Shared"), indicator: "green" });
					openAt({ room: v.room });
				} catch (e) {
					// the server already showed why
				}
			},
		});
		d.show();
	}
	return { mount, refresh, openAt, dock, undock, share };
}
