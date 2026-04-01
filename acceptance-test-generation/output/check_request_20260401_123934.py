def check_request(db, final_answer):
    """Verify that a Sprint Planning project was set up correctly."""
    errors = []
    checks_passed = []

    try:
        backend = db.backend("tracker")
        all_projects = _get_projects_from_backend(backend)
        all_tasks = _get_tasks_from_backend(backend)
        all_sprints = _get_sprints_from_backend(backend)

        # Find active sprint
        active_sprint = None
        for sprint in all_sprints:
            if sprint.get("status", "").lower() == "active":
                active_sprint = sprint
                break

        if not active_sprint:
            errors.append("[FAIL] No active sprint found")
        else:
            checks_passed.append("[PASS] Active sprint found")

        # Check main project exists
        project = _find_project_by_title(all_projects, "Sprint Planning")
        if not project:
            errors.append("[FAIL] Sprint Planning project not found")
        else:
            checks_passed.append("[PASS] Sprint Planning project found")

            # Check icon
            icon = project.get("icon", "")
            if "\U0001f3af" not in icon:
                errors.append("[FAIL] Sprint Planning missing target icon (\U0001f3af)")
            else:
                checks_passed.append("[PASS] Sprint Planning has target icon")

            # Check priority
            if project.get("priority", "").lower() != "critical":
                errors.append("[FAIL] Sprint Planning priority is not 'critical'")
            else:
                checks_passed.append("[PASS] Sprint Planning has critical priority")

            # Check if project is in active sprint
            if active_sprint:
                project_sprint_id = project.get("sprintId")
                if project_sprint_id != active_sprint.get("_id"):
                    errors.append("[FAIL] Sprint Planning project is not in the active sprint")
                else:
                    checks_passed.append("[PASS] Sprint Planning project is in active sprint")

            project_id = project.get("_id")

            # Check required tasks
            required_tasks = [
                "Define Sprint Goals",
                "Review Backlog",
                "Assign Story Points"
            ]
            success, error, found = _validate_project_has_tasks(
                all_tasks, project_id, required_tasks
            )
            if not success:
                errors.append(f"[FAIL] {error}")
            else:
                checks_passed.append("[PASS] All 3 required tasks created")

            # Check task properties
            task_specs = [
                ("Define Sprint Goals", "todo", "high"),
                ("Review Backlog", "todo", "medium"),
                ("Assign Story Points", "todo", "low")
            ]

            for task_name, expected_status, expected_priority in task_specs:
                task = _find_task_by_title(all_tasks, project_id, task_name)
                if task:
                    # Check status
                    if not _check_task_status(task, expected_status):
                        errors.append(f"[FAIL] '{task_name}' status is not '{expected_status}'")
                    else:
                        checks_passed.append(f"[PASS] '{task_name}' has correct status")

                    # Check priority
                    if not _check_task_priority(task, expected_priority):
                        errors.append(f"[FAIL] '{task_name}' priority is not '{expected_priority}'")
                    else:
                        checks_passed.append(f"[PASS] '{task_name}' has correct priority")

                    # Check description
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