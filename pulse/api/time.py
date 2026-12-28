"""Pulse time tracking (canonical namespace: pulse.api.time.*).

Simple time logging on tasks — hours only. No billing, no cost, no rates.
Stored on the lightweight Pulse Timesheet / Pulse Timesheet Entry doctypes.
Also serves the Super Productivity plugin (list my tasks, log time, sync status).
"""

import frappe
from frappe import _
from frappe.utils import getdate, today, add_days


def _week_start(date):
    d = getdate(date)
    return add_days(d, -d.weekday())  # Monday of that week


def _resolve(task):
    from pulse.api.spa import resolve_task
    return resolve_task(task)


@frappe.whitelist()
def log_time(task, hours, date=None, note=None, user=None):
    """Log `hours` of work on a task on a date. Hours only — no billing."""
    name = _resolve(task)
    user = user or frappe.session.user
    date = date or today()
    hours = float(hours or 0)
    if hours <= 0:
        frappe.throw("Hours must be greater than zero.")
    _add_entry(name, hours, date, note, user)
    frappe.db.commit()
    return {"ok": True, "task": name, "issue_key": frappe.db.get_value("Task", name, "issue_key"),
            "logged": hours, "total_hours": get_task_time(name)}


MANUAL_ENTRY_NOTE = "Manual entry"


@frappe.whitelist()
def set_task_time(task, hours):
    """Set a task's total tracked hours by hand (the drawer's Time tracked field).

    Entries are never rewritten: the difference from the current total is recorded
    as one entry for the current user today (negative when lowering the total), so
    the log stays auditable and Super Productivity's additive sync keeps working.
    """
    name = _resolve(task)
    if not frappe.has_permission("Task", "write", name):
        frappe.throw(_("You are not allowed to change time on this task."), frappe.PermissionError)
    try:
        hours = float(hours)
    except (TypeError, ValueError):
        frappe.throw(_("Enter the hours as a number, for example 1.5."))
    if hours < 0:
        frappe.throw(_("Hours can't be negative."))
    if hours > 10000:
        frappe.throw(_("That is more hours than a task can plausibly take."))

    current = get_task_time(name)
    delta = round(hours - current, 2)
    if delta:
        _add_entry(name, delta, today(), MANUAL_ENTRY_NOTE, frappe.session.user)
        frappe.db.commit()
    return {"task": name, "total_hours": get_task_time(name), "changed_by": delta}


def _add_entry(task_name, hours, date, note, user):
    """Append an entry to `user`'s Pulse Timesheet for the week of `date`."""
    project = frappe.db.get_value("Task", task_name, "project")
    week = _week_start(date)
    ts_name = frappe.db.get_value("Pulse Timesheet", {"user": user, "week_starting": week}, "name")
    if ts_name:
        doc = frappe.get_doc("Pulse Timesheet", ts_name)
    else:
        doc = frappe.get_doc({"doctype": "Pulse Timesheet", "user": user, "week_starting": week})
    doc.append("entries", {"date": date, "task": task_name, "project": project,
                           "hours": hours, "description": note})
    doc.flags.ignore_permissions = True
    # Saving re-checks every row of the user's week. A row whose task was since
    # deleted would then block all new time for that week, so skip link checks:
    # the task being logged was already resolved to an existing one above.
    doc.flags.ignore_links = True
    doc.save(ignore_permissions=True)


@frappe.whitelist()
def get_task_time(task):
    """Total hours logged against a task (all users)."""
    name = _resolve(task)
    total = frappe.db.sql(
        "SELECT COALESCE(SUM(hours), 0) FROM `tabPulse Timesheet Entry` WHERE task = %s",
        (name,),
    )[0][0]
    return float(total or 0)


@frappe.whitelist()
def get_task_time_detail(task):
    """Per-entry time log for a task (for the drawer)."""
    name = _resolve(task)
    return frappe.db.sql(
        """SELECT tte.name, tte.date, tte.hours, tte.description,
                  tt.user
           FROM `tabPulse Timesheet Entry` tte
           JOIN `tabPulse Timesheet` tt ON tte.parent = tt.name
           WHERE tte.task = %s ORDER BY tte.date DESC""",
        (name,), as_dict=True,
    )


@frappe.whitelist()
def my_tasks(status=None, limit=100):
    """Tasks assigned to the current user — consumed by the Super Productivity plugin."""
    me = frappe.session.user
    filters = [["_assign", "like", f"%{me}%"]]
    if status:
        filters.append(["status", "=", status])
    else:
        filters.append(["status", "not in", ["Completed", "Cancelled"]])
    return frappe.get_all(
        "Task", filters=filters,
        fields=["name", "issue_key", "subject", "status", "workflow_state",
                "project", "priority"],
        order_by="modified desc", limit_page_length=int(limit),
    )
