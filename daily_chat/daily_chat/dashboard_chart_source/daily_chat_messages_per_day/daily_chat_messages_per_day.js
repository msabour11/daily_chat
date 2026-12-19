frappe.provide("frappe.dashboards.chart_sources");

frappe.dashboards.chart_sources["Daily Chat Messages per Day"] = {
	method: "daily_chat.daily_chat.dashboard_chart_source.daily_chat_messages_per_day.daily_chat_messages_per_day.get",
	filters: [],
};
