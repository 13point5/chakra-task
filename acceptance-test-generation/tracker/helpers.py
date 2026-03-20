from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Tuple


class Backend(ABC):
    @abstractmethod
    def query(self, query: dict[str, Any]) -> Any:
        """Execute a database query.

        Args:
            query: A dict with 'collection' and 'filter' keys, e.g.
                    {"collection": "projects", "filter": {"_id": "0"}}

        Returns:
            List of matching documents (or single document if applicable)
        """
        pass


# =============================================================================
# Helper Functions
# =============================================================================


def _get_projects_from_backend(backend: Backend) -> List[Dict[str, Any]]:
    """Get all projects from backend."""
    result = backend.query({"collection": "projects", "filter": {}})
    if isinstance(result, list):
        return result
    return []


def _get_tasks_from_backend(backend: Backend) -> List[Dict[str, Any]]:
    """Get all tasks from backend."""
    result = backend.query({"collection": "tasks", "filter": {}})
    if isinstance(result, list):
        return result
    return []


def _get_sprints_from_backend(backend: Backend) -> List[Dict[str, Any]]:
    """Get all sprints from backend."""
    result = backend.query({"collection": "sprints", "filter": {}})
    if isinstance(result, list):
        return result
    return []


def _get_members_from_backend(backend: Backend) -> List[Dict[str, Any]]:
    """Get all members from backend."""
    result = backend.query({"collection": "members", "filter": {}})
    if isinstance(result, list):
        return result
    return []


# =============================================================================
# Project Lookup
# =============================================================================


def _find_projects_by_title(
    all_projects: List[Dict[str, Any]], title_pattern: str
) -> List[Dict[str, Any]]:
    """Find projects matching title pattern (case-insensitive).

    Prioritizes exact matches, then falls back to substring matches where
    the search pattern is contained in the project title.
    """
    title_lower = title_pattern.lower()

    # First, try exact match
    exact_matches = [p for p in all_projects if p.get("title", "").lower() == title_lower]
    if exact_matches:
        return exact_matches

    # Fall back to substring match (search pattern in project title)
    return [p for p in all_projects if title_lower in p.get("title", "").lower()]


def _find_project_by_title(
    all_projects: List[Dict[str, Any]], title_pattern: str
) -> Optional[Dict[str, Any]]:
    """Find a single project by title pattern (case-insensitive, flexible matching)."""
    projects = _find_projects_by_title(all_projects, title_pattern)
    return projects[0] if projects else None


# =============================================================================
# Relationship Traversal
# =============================================================================


def _get_tasks_for_project(
    all_tasks: List[Dict[str, Any]], project_id: str
) -> List[Dict[str, Any]]:
    """Get all tasks belonging to a project."""
    return [t for t in all_tasks if t.get("projectId") == project_id]


def _get_projects_in_sprint(
    all_projects: List[Dict[str, Any]], sprint_id: str
) -> List[Dict[str, Any]]:
    """Get all projects in a specific sprint."""
    return [p for p in all_projects if p.get("sprintId") == sprint_id]


def _find_task_by_title(
    all_tasks: List[Dict[str, Any]], project_id: str, title_pattern: str
) -> Optional[Dict[str, Any]]:
    """Find a task by title within a project (case-insensitive, flexible matching)."""
    project_tasks = _get_tasks_for_project(all_tasks, project_id)
    title_lower = title_pattern.lower()

    # Exact match first
    for t in project_tasks:
        if t.get("title", "").lower() == title_lower:
            return t

    # Substring fallback
    for t in project_tasks:
        if title_lower in t.get("title", "").lower():
            return t

    return None


# =============================================================================
# Property Checks
# =============================================================================


def _check_project_has_tag(project: Dict[str, Any], tag: str) -> bool:
    """Check if a project has a specific tag (case-insensitive)."""
    tags = project.get("tags", [])
    if not isinstance(tags, list):
        return False
    tag_lower = tag.lower()
    return any(t.lower() == tag_lower for t in tags if isinstance(t, str))


def _check_task_status(task: Dict[str, Any], status: str) -> bool:
    """Check if a task has a specific status (case-insensitive)."""
    return task.get("status", "").lower() == status.lower()


def _check_task_priority(task: Dict[str, Any], priority: str) -> bool:
    """Check if a task has a specific priority (case-insensitive)."""
    return task.get("priority", "").lower() == priority.lower()


# =============================================================================
# Structure Validation
# =============================================================================


def _validate_project_has_tasks(
    all_tasks: List[Dict[str, Any]],
    project_id: str,
    required_task_titles: List[str],
) -> Tuple[bool, Optional[str], List[str]]:
    """Validate that a project has all required tasks (case-insensitive, flexible matching).

    Returns:
        (success, error_message, found_tasks)
    """
    found_tasks = []
    missing_tasks = []

    for required in required_task_titles:
        found = _find_task_by_title(all_tasks, project_id, required)
        if found:
            found_tasks.append(required)
        else:
            missing_tasks.append(required)

    if missing_tasks:
        return (
            False,
            f"Missing required tasks: {', '.join(missing_tasks)}",
            found_tasks,
        )

    return True, None, found_tasks


def _validate_tasks_have_descriptions(
    all_tasks: List[Dict[str, Any]], task_ids: List[str]
) -> Tuple[bool, Optional[str]]:
    """Validate that tasks have non-empty descriptions."""
    for task_id in task_ids:
        task = next((t for t in all_tasks if t.get("_id") == task_id), None)
        if not task:
            return False, f"Task with id '{task_id}' not found"
        description = task.get("description", "")
        if not description or not description.strip():
            task_title = task.get("title", "Unknown")
            return False, f"Task '{task_title}' has no description"
    return True, None


# =============================================================================
# Status Helpers
# =============================================================================

TODO_STATUSES = ["todo"]
IN_PROGRESS_STATUSES = ["in_progress"]
DONE_STATUSES = ["done"]
BLOCKED_STATUSES = ["blocked"]


def _get_tasks_by_status(
    all_tasks: List[Dict[str, Any]], project_id: str, statuses: List[str]
) -> List[Dict[str, Any]]:
    """Get tasks matching any of the given statuses for a project."""
    project_tasks = _get_tasks_for_project(all_tasks, project_id)
    return [
        t for t in project_tasks
        if t.get("status", "").lower() in [s.lower() for s in statuses]
    ]


def _get_todo_tasks(
    all_tasks: List[Dict[str, Any]], project_id: str
) -> List[Dict[str, Any]]:
    """Get todo tasks for a project."""
    return _get_tasks_by_status(all_tasks, project_id, TODO_STATUSES)


def _get_in_progress_tasks(
    all_tasks: List[Dict[str, Any]], project_id: str
) -> List[Dict[str, Any]]:
    """Get in-progress tasks for a project."""
    return _get_tasks_by_status(all_tasks, project_id, IN_PROGRESS_STATUSES)


def _get_done_tasks(
    all_tasks: List[Dict[str, Any]], project_id: str
) -> List[Dict[str, Any]]:
    """Get done tasks for a project."""
    return _get_tasks_by_status(all_tasks, project_id, DONE_STATUSES)


def _get_blocked_tasks(
    all_tasks: List[Dict[str, Any]], project_id: str
) -> List[Dict[str, Any]]:
    """Get blocked tasks for a project."""
    return _get_tasks_by_status(all_tasks, project_id, BLOCKED_STATUSES)


def _get_task_property(
    task: Dict[str, Any], prop_name: str, default: Any = None
) -> Any:
    """Get property from task, checking both flat and nested locations."""
    if prop_name in task:
        return task[prop_name]
    return task.get("properties", {}).get(prop_name, default)
