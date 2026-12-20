import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, now_datetime

# A task in any of these is done with: it stays in its sprint when the sprint closes.
FINISHED_STATUSES = ("Completed", "Cancelled")
FINISHED_BOARD_STATES = ("Done", "Cancelled")


class PulseSprint(Document):
	def validate(self):
		self.validate_dates()
		self.sync_is_active()
		self.enforce_single_active_sprint()

	def validate_dates(self):
		if self.start_date and self.end_date and self.start_date > self.end_date:
			frappe.throw(_("Start Date cannot be after End Date."))

	def sync_is_active(self):
		self.is_active = 1 if self.status == "Active" else 0

	def enforce_single_active_sprint(self):
		"""A project may have at most one Active sprint at a time."""
		if self.status != "Active":
			return
		existing = frappe.get_all(
			"Pulse Sprint",
			filters={
				"project": self.project,
				"status": "Active",
				"name": ["!=", self.name or ""],
			},
			pluck="name",
		)
		if existing:
			frappe.throw(
				_("Project {0} already has an active sprint ({1}). Close it first.").format(
					self.project, existing[0]
				)
			)

	def after_insert(self):
		# A sprint created after the previous one closed picks up what that one left
		# unfinished (when it closed there was no next sprint to move it to).
		if self.status != "Completed":
			previous = self.get_previous_completed_sprint()
			if previous:
				frappe.get_doc("Pulse Sprint", previous).carry_over_unfinished_tasks(self.name)

	def on_update(self):
		self.recalculate_tasks()
		before = self.get_doc_before_save()
		just_closed = self.status == "Completed" and (
			before is None or before.status != "Completed"
		)
		if just_closed:
			target = self.get_next_sprint()
			if target:
				self.carry_over_unfinished_tasks(target)

	def recalculate_tasks(self):
		"""Roll task counts up from the Tasks linked to this sprint.

		Progress is measured in task count (Pulse does not use story points).
		Actual effort lives on the timesheets. Tasks carried over to a later sprint
		still count as planned here, so a closed sprint keeps its commitment.
		"""
		rows = frappe.get_all(
			"Task",
			filters={"pulse_sprint": self.name},
			fields=["status"],
		)
		carried = frappe.db.count(
			"Pulse Sprint Carryover",
			{"parent": self.name, "parenttype": "Pulse Sprint", "parentfield": "carried_over"},
		)
		planned = len(rows) + carried
		completed = sum(1 for r in rows if r.status == "Completed")
		# Use db_set to avoid recursive save loops.
		self.db_set("planned_tasks", planned, update_modified=False)
		self.db_set("completed_tasks", completed, update_modified=False)
		self.db_set("carried_over_tasks", carried, update_modified=False)
		if self.status == "Completed":
			self.db_set("velocity", completed, update_modified=False)

	# ------------------------------------------------------------------
	# Carry-over of unfinished tasks
	# ------------------------------------------------------------------

	def get_next_sprint(self):
		"""The project's open sprint that unfinished work should move into.

		The Active sprint if there is one, else the earliest Planned sprint.
		"""
		candidates = frappe.get_all(
			"Pulse Sprint",
			filters={
				"project": self.project,
				"status": ["in", ["Active", "Planned"]],
				"name": ["!=", self.name],
			},
			fields=["name", "status", "start_date", "creation"],
		)
		if not candidates:
			return None
		candidates.sort(
			key=lambda s: (
				s.status != "Active",
				s.start_date is None,
				str(s.start_date or ""),
				s.creation,
			)
		)
		return candidates[0].name

	def get_previous_completed_sprint(self):
		previous = frappe.get_all(
			"Pulse Sprint",
			filters={
				"project": self.project,
				"status": "Completed",
				"name": ["!=", self.name],
			},
			order_by="end_date desc, modified desc",
			limit=1,
			pluck="name",
		)
		return previous[0] if previous else None

	def get_unfinished_tasks(self):
		tasks = frappe.get_all(
			"Task",
			filters={"pulse_sprint": self.name},
			fields=["name", "subject", "status", "workflow_state"],
			order_by="pulse_rank asc, creation asc",
		)
		return [t for t in tasks if not is_task_finished(t)]

	def carry_over_unfinished_tasks(self, target):
		"""Move this sprint's unfinished tasks to `target` and record each move here."""
		tasks = self.get_unfinished_tasks()
		if not tasks:
			return []

		target_label = frappe.db.get_value("Pulse Sprint", target, "sprint_name") or target
		moved_on = now_datetime()
		for t in tasks:
			row = self.append("carried_over", {
				"task": t.name,
				"subject": t.subject,
				"board_state": t.workflow_state or t.status,
				"moved_to": target,
				"moved_on": moved_on,
			})
			row.db_insert()
			# set_value, not a Task save: a carry-over must not fail on an unrelated
			# Task validation (dates, dependencies) and leave the sprint half-moved.
			frappe.db.set_value("Task", t.name, "pulse_sprint", target)
			frappe.get_doc("Task", t.name).add_comment(
				"Info",
				_("Carried over from sprint {0} to {1}: not finished when {0} closed.").format(
					frappe.bold(self.sprint_name), frappe.bold(target_label)
				),
			)

		self.recalculate_tasks()
		frappe.get_doc("Pulse Sprint", target).recalculate_tasks()
		return [t.name for t in tasks]


def is_task_finished(task):
	return task.status in FINISHED_STATUSES or task.workflow_state in FINISHED_BOARD_STATES
