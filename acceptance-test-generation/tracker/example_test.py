"""Example verification function for the project tracker app type.

This validates a "Bug Triage" project — a DIFFERENT scenario than the one
you'll be generating a verification for. Study the pattern, then prompt the LLM
to generate a similar function for your request spec.

NOTE: This function uses helpers that are automatically prepended by the server.
Do NOT import them — just use them directly.
"""


def check_tracker(db, final_answer):
    """Verify that a Bug Triage project was set up correctly."""
    errors = []
    checks_passed = []

    try:
        backend = db.backend("tracker")
        all_projects = _get_projects_from_backend(backend)
        all_tasks = _get_tasks_from_backend(backend)
        all_sprints = _get_sprints_from_backend(backend)

        # Check main project exists
        project = _find_project_by_title(all_projects, "Bug Triage")
        if not project:
            errors.append("[FAIL] Bug Triage project not found")
        else:
            checks_passed.append("[PASS] Bug Triage project found")

            # Check icon
            icon = project.get("icon", "")
            if "\U0001f41b" not in icon:
                errors.append("[FAIL] Bug Triage missing bug icon (\U0001f41b)")
            else:
                checks_passed.append("[PASS] Bug Triage has bug icon")

            # Check priority
            if project.get("priority", "").lower() != "high":
                errors.append("[FAIL] Bug Triage priority is not 'high'")
            else:
                checks_passed.append("[PASS] Bug Triage has high priority")

            project_id = project.get("_id")

            # Check required tasks
            required_tasks = [
                "Categorize Open Bugs",
                "Assign Severity Levels",
                "Schedule Fix Sprints",
            ]
            success, error, found = _validate_project_has_tasks(
                all_tasks, project_id, required_tasks
            )
            if not success:
                errors.append(f"[FAIL] {error}")
            else:
                checks_passed.append("[PASS] All 3 required tasks created")

            # Check that tasks have descriptions
            for task_name in required_tasks:
                task = _find_task_by_title(all_tasks, project_id, task_name)
                if task:
                    desc = task.get("description", "")
                    if not desc or not desc.strip():
                        errors.append(f"[FAIL] '{task_name}' has no description")
                    else:
                        checks_passed.append(f"[PASS] '{task_name}' has description")

        score = 1.0 if len(errors) == 0 else 0.0
        return {
            "score": score,
            "metadata": {
                "passed_checks": checks_passed,
                "failed_checks": errors,
            },
        }

    except Exception as e:
        errors.append(f"[FAIL] Runtime error: {str(e)}")
        return {
            "score": 0.0,
            "metadata": {
                "passed_checks": checks_passed,
                "failed_checks": errors,
            },
        }
