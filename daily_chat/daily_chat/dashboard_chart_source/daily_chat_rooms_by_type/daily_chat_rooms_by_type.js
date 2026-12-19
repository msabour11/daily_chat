frappe.provide("frappe.dashboards.chart_sources");

frappe.dashboards.chart_sources["Daily Chat Rooms by Type"] = {
	method: "daily_chat.daily_chat.dashboard_chart_source.daily_chat_rooms_by_type.daily_chat_rooms_by_type.get",
	filters: [],
};
