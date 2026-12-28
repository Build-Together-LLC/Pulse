"""Pulse workflow regression tests.

Covers the core PM loop and, deliberately, the bugs fixed during hardening:
issue-key collisions, subtask groups, delete-with-time, project form-meta, and
recurring tasks landing in To Do.
"""

import json

import frappe
from frappe.tests import IntegrationTestCase


class TestPulseWorkflows(IntegrationTestCase):
    def setUp(self):
        frappe.set_user("Administrator")
        from pulse.erpnext_bridge import ensure_custom_fields, ensure_default_company
        ensure_custom_fields()
        ensure_default_company()
        from pulse.api import spa
        self.project = spa.save_entity(json.dumps({
            "doctype": "Project", "project_name": "PYTEST Project", "status": "Open",
        }))["name"]

    def tearDown(self):
        # time logged by tests lands in the real weekly timesheets: take it out with the tasks
        tasks = frappe.get_all("Task", filters={"project": self.project}, pluck="name")
        if tasks:
            frappe.db.delete("Pulse Timesheet Entry", {"task": ["in", tasks]})
        for t in frappe.get_all("Task", filters={"project": self.project}, pluck="name"):
            frappe.db.set_value("Task", t, "pulse_recurring", None)
            frappe.db.set_value("Task", t, "parent_task", None)
            try:
                frappe.delete_doc("Task", t, force=True, ignore_permissions=True)
            except Exception:
                pass
        for r in frappe.get_all("Pulse Recurring Task", filters={"project": self.project}, pluck="name"):
            frappe.delete_doc("Pulse Recurring Task", r, force=True, ignore_permissions=True)
        if frappe.db.exists("Project", self.project):
            frappe.delete_doc("Project", self.project, force=True, ignore_permissions=True)
        frappe.db.commit()

    # --- core CRUD ---
    def test_create_task_gets_issue_key_and_state(self):
        from pulse.api import spa
        t = spa.create_task(project=self.project, subject="crud", state="To Do")
        self.assertTrue(t["issue_key"])
        self.assertEqual(frappe.db.get_value("Task", t["name"], "workflow_state"), "To Do")

    def test_update_and_move_state(self):
        from pulse.api import spa
        t = spa.create_task(project=self.project, subject="move", state="Backlog")
        spa.update_task(t["name"], priority="High")
        spa.update_task_state(t["name"], "In Progress")
        v = frappe.db.get_value("Task", t["name"], ["priority", "workflow_state"], as_dict=True)
        self.assertEqual(v.priority, "High")
        self.assertEqual(v.workflow_state, "In Progress")

    def test_board_comment_checklist(self):
        from pulse.api import spa
        t = spa.create_task(project=self.project, subject="board", state="Backlog")
        self.assertTrue(spa.get_board(project=self.project))
        self.assertTrue(spa.add_comment(t["name"], "hi"))
        self.assertTrue(spa.add_checklist_item(t["name"], "item"))

    # --- regression: subtask must promote parent to a group ---
    def test_subtask_promotes_parent_group(self):
        from pulse.api import spa
        t = spa.create_task(project=self.project, subject="parent", state="To Do")
        spa.add_subtask(t["name"], "child")
        self.assertEqual(frappe.db.get_value("Task", t["name"], "is_group"), 1)

    # --- regression: deleting a task that has logged time must succeed ---
    def test_delete_task_with_logged_time(self):
        from pulse.api import spa
        from pulse.api import time as timeapi
        t = spa.create_task(project=self.project, subject="timed", state="To Do")
        timeapi.log_time(t["name"], 1.5, note="x")
        self.assertGreaterEqual(timeapi.get_task_time(t["name"]), 1.5)
        spa.delete_task(t["name"])
        self.assertFalse(frappe.db.exists("Task", t["name"]))

    # --- Time tracked is entered by hand and stored on the task, not in a timesheet ---
    def test_set_task_time_stores_hours_on_task(self):
        from pulse.api import spa
        from pulse.api import time as timeapi
        t = spa.create_task(project=self.project, subject="manual time", state="To Do")["name"]

        self.assertEqual(timeapi.set_task_time(t, 4)["time_tracked"], 4.0)
        self.assertEqual(timeapi.set_task_time(t, "2.256")["time_tracked"], 2.26)
        self.assertEqual(frappe.db.get_value("Task", t, "pulse_time_tracked"), 2.26)
        self.assertEqual(spa.get_task(t)["time_tracked"], 2.26)
        self.assertEqual(timeapi.get_task_time_detail(t), [])  # no timesheet entry made
        with self.assertRaises(frappe.ValidationError):
            timeapi.set_task_time(t, -1)
        with self.assertRaises(frappe.ValidationError):
            timeapi.set_task_time(t, "abc")

    # --- a deleted task's timesheet row must not block logging time that week ---
    def test_log_time_ignores_rows_of_deleted_tasks(self):
        from pulse.api import spa
        from pulse.api import time as timeapi
        t = spa.create_task(project=self.project, subject="synced time", state="To Do")["name"]
        timeapi.log_time(t, 1.5, note="synced")
        stale = timeapi.get_task_time_detail(t)[0].name
        frappe.db.set_value("Pulse Timesheet Entry", stale, "task", "TASK-PYTEST-DELETED")
        try:
            self.assertEqual(timeapi.log_time(t, 2, note="synced")["total_hours"], 2.0)
        finally:
            frappe.db.delete("Pulse Timesheet Entry", {"name": stale})

    # --- the board's assignee picker sets a single assignee ---
    def test_set_assignee_replaces_and_clears(self):
        from pulse.api import spa
        frappe.flags.mute_emails = True
        people = []
        for n in ("one", "two"):
            email = f"assignee.{n}.regression@example.com"
            if not frappe.db.exists("User", email):
                frappe.get_doc({"doctype": "User", "email": email, "first_name": n.title(),
                                "send_welcome_email": 0,
                                "roles": [{"role": "Pulse Junior Developer"}]}).insert(ignore_permissions=True)
            people.append(email)
        try:
            t = spa.create_task(project=self.project, subject="picker", state="To Do")["name"]
            self.assertEqual(spa.set_assignee(t, people[0])["assignees"], [people[0]])
            self.assertEqual(spa.set_assignee(t, people[1])["assignees"], [people[1]])
            self.assertEqual(spa.set_assignee(t, people[1])["assignees"], [people[1]])  # same person: unchanged
            self.assertEqual(spa.set_assignee(t, "")["assignees"], [])
        finally:
            frappe.flags.mute_emails = False
            # don't leave test people behind: they'd show up in every assignee picker
            for t_name in frappe.get_all("Task", filters={"project": self.project}, pluck="name"):
                frappe.db.delete("ToDo", {"reference_type": "Task", "reference_name": t_name})
            for email in people:
                frappe.delete_doc("User", email, force=True, ignore_permissions=True)

    # --- regression: issue keys never collide, even after deletions ---
    def test_issue_keys_unique_after_deletion(self):
        from pulse.api import spa
        a = spa.create_task(project=self.project, subject="a", state="To Do")
        spa.delete_task(a["name"])  # counter does not roll back
        b = spa.create_task(project=self.project, subject="b", state="To Do")
        c = spa.create_task(project=self.project, subject="c", state="To Do")
        self.assertNotEqual(b["issue_key"], c["issue_key"])

    # --- regression: New Project form meta returns curated fields ---
    def test_project_form_meta_curated(self):
        from pulse.api import spa
        fns = [f["fieldname"] for f in spa.get_form_meta("Project")["fields"]]
        self.assertIn("project_name", fns)
        self.assertLessEqual(len(fns), 10)

    # --- recurring: generates a task into To Do and advances next_run ---
    def test_recurring_generates_into_todo(self):
        from pulse.api import recurring
        r = recurring.create_recurring(subject="weekly", project=self.project,
                                       interval_count=1, interval_unit="Week", generate_now=1)
        self.assertEqual(len(r["generated"]), 1)
        gt = frappe.get_all("Task", filters={"pulse_recurring": r["name"]},
                            fields=["workflow_state"])
        self.assertEqual(gt[0]["workflow_state"], "To Do")
        self.assertGreater(str(r["next_run"]), frappe.utils.today())

    # --- modules are real editable doctypes ---
    def test_module_doctypes_editable(self):
        from pulse.api import spa
        for dt in ("Pulse Objective", "Pulse Risk", "Pulse Meeting"):
            self.assertTrue(spa.get_form_meta(dt)["fields"])

    # --- regression: audit log resolves issue keys to the Task it links ---
    def test_audit_log_records_task_events(self):
        from pulse.api import audit, spa
        t = spa.create_task(project=self.project, subject="audited", state="To Do")
        spa.add_comment(t["name"], "hello")
        rows = frappe.get_all("Pulse Activity Log", filters={"reference_name": t["name"]},
                              pluck="activity_type")
        self.assertIn("Task Created", rows)
        self.assertIn("Comment Added", rows)
        feed = audit.get_audit_log(project=self.project)
        self.assertIn(f"Task {t['issue_key']}", [e["reference"] for e in feed if e["kind"] == "activity"])
        frappe.db.delete("Pulse Activity Log", {"project": self.project})

    # --- regression: risk score = probability x impact, level from score ---
    def test_risk_score_and_level(self):
        r = frappe.get_doc({"doctype": "Pulse Risk", "risk_title": "PYTEST risk", "project": self.project,
                            "probability": "3-Medium", "impact": "4-Major"}).insert()
        self.assertEqual((r.risk_score, r.risk_level), (12, "High"))
        r.probability, r.impact = "5-Very High", "5-Catastrophic"
        r.save()
        self.assertEqual((r.risk_score, r.risk_level), (25, "Critical"))
        r.probability = "1-Very Low"
        r.impact = "2-Minor"
        r.save()
        self.assertEqual((r.risk_score, r.risk_level), (2, "Low"))
        r.delete()

    # --- regression: a check-in moves the KR value, KR progress and objective progress ---
    def test_okr_check_in_rolls_up(self):
        o = frappe.get_doc({"doctype": "Pulse Objective", "objective_name": "PYTEST objective"}).insert()
        kr1 = frappe.get_doc({"doctype": "Pulse Key Result", "kr_name": "a", "parent_objective": o.name,
                              "target_value": 4, "current_value": 1, "weight": 3}).insert()
        kr2 = frappe.get_doc({"doctype": "Pulse Key Result", "kr_name": "b", "parent_objective": o.name,
                              "target_value": 10, "current_value": 20, "weight": 1}).insert()
        self.assertEqual(kr2.progress, 100)  # capped
        c = frappe.get_doc({"doctype": "Pulse OKR Check-in", "key_result": kr1.name,
                            "check_in_date": frappe.utils.today(), "new_value": 3}).insert()
        self.assertEqual(c.previous_value, 1)
        self.assertEqual(frappe.db.get_value("Pulse Key Result", kr1.name, ["current_value", "progress"]), (3, 75))
        self.assertEqual(frappe.db.get_value("Pulse Objective", o.name, "progress"), (75 * 3 + 100) / 4)
        c.delete()
        kr2.delete()
        self.assertEqual(frappe.db.get_value("Pulse Objective", o.name, "progress"), 75)
        kr1.delete()
        o.delete()

    # --- regression: Pulse Viewer can read the board's core doctypes, nothing more ---
    def test_viewer_reads_tasks_but_cannot_write(self):
        from frappe.permissions import has_permission
        from pulse.install import grant_viewer_read

        grant_viewer_read()
        grant_viewer_read()  # idempotent on migrate
        self.assertEqual(
            frappe.db.count("Custom DocPerm", {"parent": "Task", "role": "Pulse Viewer"}), 1
        )
        email = "viewer.regression@example.com"
        if not frappe.db.exists("User", email):
            frappe.get_doc({"doctype": "User", "email": email, "first_name": "Viewer",
                            "send_welcome_email": 0, "roles": [{"role": "Pulse Viewer"}]}).insert(ignore_permissions=True)
        for dt in ("Task", "Task Type"):
            self.assertTrue(has_permission(dt, "read", user=email), dt)
            self.assertFalse(has_permission(dt, "write", user=email), dt)
            self.assertFalse(has_permission(dt, "create", user=email), dt)

    # --- regression: SPA endpoints honour Pulse row scope (junior sees own/assigned only) ---
    def test_junior_board_and_drawer_are_scoped(self):
        from pulse.api import spa

        email = "junior.regression@example.com"
        if not frappe.db.exists("User", email):
            frappe.get_doc({"doctype": "User", "email": email, "first_name": "Junior",
                            "send_welcome_email": 0,
                            "roles": [{"role": "Pulse Junior Developer"}, {"role": "Projects User"}]}).insert(ignore_permissions=True)
        proj = frappe.get_doc("Project", self.project)
        proj.append("users", {"user": email})
        proj.save(ignore_permissions=True)
        mine = spa.create_task(self.project, "PYTEST mine")["name"]
        theirs = spa.create_task(self.project, "PYTEST theirs")["name"]
        frappe.db.set_value("Task", mine, "_assign", json.dumps([email]))

        frappe.set_user(email)
        board = {t["name"] for c in spa.get_board(project=self.project)["columns"] for t in c["tasks"]}
        self.assertIn(mine, board)
        self.assertNotIn(theirs, board)
        self.assertEqual(spa.get_task(mine)["name"], mine)
        with self.assertRaises(frappe.PermissionError):
            spa.get_task(theirs)
