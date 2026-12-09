from frappe.model.document import Document
from frappe.utils import cint, today

# 5x5 matrix: score = probability x impact (1-25).
LEVELS = ((15, "Critical"), (9, "High"), (5, "Medium"), (0, "Low"))


class PulseRisk(Document):
	def validate(self):
		# Options look like "3-Medium" / "4-Major"; the leading digit is the rating.
		p = cint((self.probability or "0").split("-")[0])
		i = cint((self.impact or "0").split("-")[0])
		self.risk_score = p * i
		self.risk_level = next(level for floor, level in LEVELS if self.risk_score >= floor)
		if self.status == "Closed" and not self.closed_date:
			self.closed_date = today()
