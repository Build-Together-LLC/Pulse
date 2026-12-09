import frappe


def execute():
	"""Risk score/level and key-result progress were never computed; fill them for existing rows."""
	for name in frappe.get_all("Pulse Risk", pluck="name"):
		doc = frappe.get_doc("Pulse Risk", name)
		doc.run_method("validate")
		doc.db_set({"risk_score": doc.risk_score, "risk_level": doc.risk_level}, update_modified=False)

	from pulse.pulse.doctype.pulse_key_result.pulse_key_result import update_objective_progress

	for name in frappe.get_all("Pulse Key Result", pluck="name"):
		doc = frappe.get_doc("Pulse Key Result", name)
		doc.run_method("validate")
		doc.db_set("progress", doc.progress, update_modified=False)
	for objective in frappe.get_all("Pulse Objective", pluck="name"):
		update_objective_progress(objective)
