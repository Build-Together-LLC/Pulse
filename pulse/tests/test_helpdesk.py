"""Helpdesk integration: an HD Ticket creates one Pulse Task in its customer's project."""

import unittest

import frappe
from frappe.tests import IntegrationTestCase

PREFIX = "PYTEST HD"


@unittest.skipUnless("helpdesk" in frappe.get_installed_apps(), "Helpdesk not installed")
class TestHelpdeskTicketTask(IntegrationTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        frappe.flags.mute_emails = True
        from pulse.events.doc_events.hd_ticket import ensure_custom_fields
        from pulse.erpnext_bridge import ensure_default_company
        ensure_custom_fields()
        self.company = ensure_default_company()
        self.customer = self._customer(f"{PREFIX} Client")
        self.project = frappe.get_doc({
            "doctype": "Project", "project_name": f"{PREFIX} Project", "status": "Open",
            "customer": self.customer, "company": self.company,
        }).insert(ignore_permissions=True).name
        self.lonely = self._customer(f"{PREFIX} No Project")

    def tearDown(self):
        frappe.flags.mute_emails = False
        for t in frappe.get_all("HD Ticket", filters={"subject": ["like", f"{PREFIX}%"]},
                                pluck="name"):
            frappe.delete_doc("HD Ticket", t, force=True, ignore_permissions=True)
        for t in frappe.get_all("Task", filters={"project": self.project}, pluck="name"):
            frappe.delete_doc("Task", t, force=True, ignore_permissions=True)
        frappe.delete_doc("Project", self.project, force=True, ignore_permissions=True)
        for c in (self.customer, self.lonely):
            if frappe.db.exists("HD Customer", c):
                frappe.delete_doc("HD Customer", c, force=True, ignore_permissions=True)
            frappe.delete_doc("Customer", c, force=True, ignore_permissions=True)
        frappe.db.commit()

    def _customer(self, name):
        if not frappe.db.exists("Customer", name):
            frappe.get_doc({
                "doctype": "Customer", "customer_name": name, "customer_type": "Company",
                "customer_group": frappe.get_all("Customer Group", {"is_group": 0},
                                                 pluck="name", limit=1)[0],
                "territory": frappe.get_all("Territory", {"is_group": 0},
                                            pluck="name", limit=1)[0],
            }).insert(ignore_permissions=True)
        if not frappe.db.exists("HD Customer", name):
            frappe.get_doc({"doctype": "HD Customer", "customer_name": name,
                            "erpnext_customer": name}).insert(ignore_permissions=True)
        return name

    def _ticket(self, subject, customer=None, priority="High"):
        return frappe.get_doc({
            "doctype": "HD Ticket", "subject": f"{PREFIX} {subject}",
            "description": "Login page is broken", "raised_by": "client@example.com",
            "priority": priority, "customer": customer,
        }).insert(ignore_permissions=True)

    def _comments(self, ticket):
        return frappe.get_all("Comment", filters={"reference_doctype": "HD Ticket",
                                                  "reference_name": ticket.name,
                                                  "comment_type": "Comment"},
                              pluck="content")

    def test_ticket_creates_one_linked_task_in_customer_project(self):
        ticket = self._ticket("login bug", customer=self.customer)
        task_name = frappe.db.get_value("HD Ticket", ticket.name, "pulse_task")
        self.assertTrue(task_name)
        task = frappe.get_doc("Task", task_name)
        self.assertEqual(task.project, self.project)
        self.assertEqual(task.hd_ticket, ticket.name)
        self.assertEqual(task.subject, ticket.subject)
        self.assertEqual(task.priority, "High")
        self.assertEqual(task.workflow_state, "Backlog")
        self.assertTrue(task.issue_key)

        # saving the ticket again must not create a second task
        ticket.reload()
        ticket.description = "still broken"
        ticket.save(ignore_permissions=True)
        self.assertEqual(frappe.db.count("Task", {"hd_ticket": ticket.name}), 1)

    def test_ticket_without_customer_gets_task_once_customer_is_set(self):
        ticket = self._ticket("no customer yet")
        self.assertFalse(frappe.db.get_value("HD Ticket", ticket.name, "pulse_task"))
        notes = self._comments(ticket)
        self.assertEqual(len(notes), 1)
        self.assertIn("no customer", notes[0])

        ticket.reload()
        ticket.customer = self.customer
        ticket.save(ignore_permissions=True)
        task_name = frappe.db.get_value("HD Ticket", ticket.name, "pulse_task")
        self.assertEqual(frappe.db.get_value("Task", task_name, "project"), self.project)

    def test_customer_without_project_is_skipped_with_note(self):
        ticket = self._ticket("orphan", customer=self.lonely)
        self.assertFalse(frappe.db.get_value("HD Ticket", ticket.name, "pulse_task"))
        self.assertEqual(frappe.db.count("Task", {"hd_ticket": ticket.name}), 0)
        notes = self._comments(ticket)
        self.assertEqual(len(notes), 1)
        self.assertIn("no open project", notes[0])
