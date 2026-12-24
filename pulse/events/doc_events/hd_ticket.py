"""Helpdesk integration: every HD Ticket gets a Pulse Task in its customer's project.

Only active when the Helpdesk app is installed; on other sites HD Ticket events
never fire and the custom fields are never created.

The project comes from the ticket's customer: HD Customer -> ERPNext Customer ->
the oldest open Project for that customer. When there is none, the ticket is
still created (tickets arriving by email must never fail), no Task is made, and
a comment on the ticket says why. Setting the customer later creates the Task on
that save.
"""

import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

CUSTOM_FIELDS = {
    "HD Ticket": [
        {"fieldname": "pulse_task", "label": "Pulse Task", "fieldtype": "Link",
         "options": "Task", "read_only": 1, "no_copy": 1, "insert_after": "ticket_type"},
    ],
    "Task": [
        {"fieldname": "hd_ticket", "label": "Helpdesk Ticket", "fieldtype": "Link",
         "options": "HD Ticket", "read_only": 1, "no_copy": 1, "search_index": 1,
         "insert_after": "pulse_recurring"},
    ],
}

TASK_PRIORITIES = ("Low", "Medium", "High", "Urgent")
NEW_TASK_STATE = "Backlog"


def is_helpdesk_installed():
    return "helpdesk" in frappe.get_installed_apps()


def ensure_custom_fields():
    if is_helpdesk_installed():
        create_custom_fields(CUSTOM_FIELDS, ignore_validate=True)


def after_insert(doc, method=None):
    _sync(doc, is_new=True)


def on_update(doc, method=None):
    # on insert Frappe runs after_insert then on_update; after_insert covers it
    if doc.flags.in_insert:
        return
    _sync(doc, is_new=False)


def _sync(doc, is_new):
    # a side-effect: it must never stop a ticket from being saved
    try:
        create_task_for_ticket(doc, is_new=is_new)
    except Exception:
        frappe.log_error(title="Pulse: Task for Helpdesk ticket failed",
                         message=frappe.get_traceback(), reference_doctype="HD Ticket",
                         reference_name=doc.name)


def create_task_for_ticket(ticket, is_new=False):
    """Create the ticket's Pulse Task once. Returns the Task name, or None."""
    if not frappe.get_meta("HD Ticket").has_field("pulse_task"):
        ensure_custom_fields()

    existing = ticket.get("pulse_task") or frappe.db.get_value(
        "Task", {"hd_ticket": ticket.name}, "name"
    )
    if existing:
        if not ticket.get("pulse_task"):
            _link_ticket(ticket, existing)
        return existing

    project, reason = resolve_project(ticket)
    if not project:
        # say why once: on creation, and again only if an agent changes the customer
        if is_new or ticket.has_value_changed("customer"):
            ticket.add_comment("Comment", _("No Pulse task created: {0}").format(reason))
        return None

    frappe.db.savepoint("pulse_hd_ticket_task")
    try:
        task = frappe.get_doc({
            "doctype": "Task",
            "project": project,
            "subject": ticket.subject or _("Helpdesk ticket {0}").format(ticket.name),
            "description": ticket.description,
            "priority": ticket.priority if ticket.priority in TASK_PRIORITIES else "Medium",
            "workflow_state": NEW_TASK_STATE,
            "status": "Open",
            "hd_ticket": ticket.name,
        })
        # a client raising a ticket in the portal has no rights on Task
        task.insert(ignore_permissions=True)
    except Exception:
        frappe.db.rollback(save_point="pulse_hd_ticket_task")
        raise

    _link_ticket(ticket, task.name)
    label = task.get("issue_key") or task.name
    ticket.add_comment("Comment", _("Pulse task {0} created in project {1}.").format(
        frappe.bold(label), frappe.bold(task.project)))
    task.add_comment("Comment", _("Created from Helpdesk ticket {0}.").format(
        frappe.bold(ticket.name)))
    return task.name


def resolve_project(ticket):
    """Return (project, None) or (None, reason) for the ticket's customer."""
    hd_customer = ticket.get("customer")
    if not hd_customer:
        return None, _("the ticket has no customer.")

    customer = frappe.db.get_value("HD Customer", hd_customer, "erpnext_customer")
    if not customer and frappe.db.exists("Customer", hd_customer):
        customer = hd_customer  # same name, sync not set up
    if not customer:
        return None, _("customer {0} is not linked to an ERPNext Customer.").format(hd_customer)

    projects = frappe.get_all(
        "Project",
        filters={"customer": customer, "status": "Open"},
        order_by="creation asc",
        limit=1,
        pluck="name",
    )
    if not projects:
        return None, _("customer {0} has no open project.").format(customer)
    return projects[0], None


def _link_ticket(ticket, task_name):
    # set_value, not save: avoids re-running ticket hooks, SLA and notifications
    frappe.db.set_value("HD Ticket", ticket.name, "pulse_task", task_name,
                        update_modified=False)
    ticket.pulse_task = task_name
