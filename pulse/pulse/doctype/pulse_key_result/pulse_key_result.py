import frappe
from frappe.model.document import Document
from frappe.utils import flt


class PulseKeyResult(Document):
	def validate(self):
		target = flt(self.target_value)
		self.progress = min(100, max(0, flt(self.current_value) / target * 100)) if target else 0

	def on_update(self):
		update_objective_progress(self.parent_objective)

	def on_trash(self):
		update_objective_progress(self.parent_objective, exclude=self.name)


def update_objective_progress(objective, exclude=None):
	"""Objective progress = weight-averaged progress of its key results (weight 0/blank counts as 1)."""
	if not objective:
		return
	krs = frappe.get_all(
		"Pulse Key Result",
		filters={"parent_objective": objective, "name": ["!=", exclude or ""]},
		fields=["progress", "weight"],
	)
	total = sum(flt(k.weight) or 1 for k in krs)
	progress = sum(flt(k.progress) * (flt(k.weight) or 1) for k in krs) / total if total else 0
	frappe.db.set_value("Pulse Objective", objective, "progress", progress)
