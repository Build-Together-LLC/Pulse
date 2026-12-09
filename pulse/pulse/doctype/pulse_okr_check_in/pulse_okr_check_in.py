import frappe
from frappe.model.document import Document


class PulseOKRCheckin(Document):
	def before_insert(self):
		if self.previous_value is None:
			self.previous_value = frappe.db.get_value("Pulse Key Result", self.key_result, "current_value")

	def after_insert(self):
		# A check-in records the key result's new value; saving the KR recomputes
		# its progress and rolls it up to the objective.
		kr = frappe.get_doc("Pulse Key Result", self.key_result)
		kr.current_value = self.new_value
		kr.save()
