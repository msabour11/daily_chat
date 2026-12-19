frappe.provide("frappe.dashboards.chart_sources");

frappe.dashboards.chart_sources["Daily Chat Largest Rooms"] = {
	method: "daily_chat.daily_chat.dashboard_chart_source.daily_chat_largest_rooms.daily_chat_largest_rooms.get",
	filters: [],
};
