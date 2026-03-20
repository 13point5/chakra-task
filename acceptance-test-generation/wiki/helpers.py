from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Tuple


class Backend(ABC):
    @abstractmethod
    def query(self, query: dict[str, Any]) -> Any:
        """Execute a database query.

        Args:
            query: A dict with 'collection' and 'filter' keys, e.g.
                    {"collection": "users", "filter": {"_id": "0"}}

        Returns:
            List of matching documents (or single document if applicable)
        """
        pass


# =============================================================================
# Helper Functions
# =============================================================================


def _get_pages_from_backend(backend: Backend) -> List[Dict[str, Any]]:
    """Get all pages from backend."""
    result = backend.query({"collection": "pages", "filter": {}})
    if isinstance(result, list):
        return result
    return []


def _get_blocks_from_backend(backend: Backend) -> List[Dict[str, Any]]:
    """Get all blocks from backend."""
    result = backend.query({"collection": "blocks", "filter": {}})
    if isinstance(result, list):
        return result
    return []


def _find_pages_by_title(
    all_pages: List[Dict[str, Any]], title_pattern: str
) -> List[Dict[str, Any]]:
    """Find pages matching title pattern (case-insensitive).

    Prioritizes exact matches, then falls back to substring matches where
    the search pattern is contained in the page title.
    """
    title_lower = title_pattern.lower()

    # First, try exact match
    exact_matches = [p for p in all_pages if p.get("title", "").lower() == title_lower]
    if exact_matches:
        return exact_matches

    # Fall back to substring match (search pattern in page title)
    return [p for p in all_pages if title_lower in p.get("title", "").lower()]


def _find_page_by_title(
    all_pages: List[Dict[str, Any]], title_pattern: str
) -> Optional[Dict[str, Any]]:
    """Find a single page by title pattern (case-insensitive, flexible matching)."""
    pages = _find_pages_by_title(all_pages, title_pattern)
    return pages[0] if pages else None


def _get_child_pages(
    all_pages: List[Dict[str, Any]], parent_id: str
) -> List[Dict[str, Any]]:
    """Get all pages with a specific parentId."""
    return [p for p in all_pages if p.get("parentId") == parent_id]


def _get_blocks_for_page(
    all_blocks: List[Dict[str, Any]], page_id: str
) -> List[Dict[str, Any]]:
    """Get all blocks for a page."""
    return [b for b in all_blocks if b.get("pageId") == page_id]


def _check_page_has_collaborator(
    page: Dict[str, Any], email: str, access_level: Optional[str] = None
) -> bool:
    """Check if page has a collaborator with given email and optionally access level (case-insensitive)."""
    sharing_metadata = page.get("sharingMetadata")
    if not isinstance(sharing_metadata, dict):
        return False

    collaborators = sharing_metadata.get("collaborators", [])
    if not isinstance(collaborators, list):
        return False

    email_lower = email.lower()
    for collab in collaborators:
        if isinstance(collab, dict):
            collab_email = collab.get("email", "")
            if collab_email and email_lower in collab_email.lower():
                if access_level is None:
                    return True
                if collab.get("accessLevel") == access_level:
                    return True
    return False


def _check_page_is_published(page: Dict[str, Any]) -> bool:
    """Check if page is published."""
    published_metadata = page.get("publishedMetadata")
    if isinstance(published_metadata, dict):
        return published_metadata.get("isPublished", False)
    return False


def _check_page_is_public(page: Dict[str, Any]) -> bool:
    """Check if page is public."""
    sharing_metadata = page.get("sharingMetadata")
    if isinstance(sharing_metadata, dict):
        return sharing_metadata.get("isPublic", False)
    return False


def _find_child_by_title(
    all_pages: List[Dict[str, Any]], parent_page: Dict[str, Any], child_title: str
) -> Optional[Dict[str, Any]]:
    """Find a child page by title under a parent (case-insensitive, flexible matching)."""
    parent_id = parent_page.get("_id")
    child_pages = _get_child_pages(all_pages, parent_id)
    return _find_page_by_title(child_pages, child_title)


def _validate_page_structure(
    all_pages: List[Dict[str, Any]],
    parent_page: Dict[str, Any],
    required_children: List[str],
) -> Tuple[bool, Optional[str], List[str]]:
    """Validate that a parent page has all required child pages (case-insensitive, flexible matching).

    Returns:
        (success, error_message, found_children)
    """
    parent_id = parent_page.get("_id")
    child_pages = _get_child_pages(all_pages, parent_id)

    found_children = []
    missing_children = []

    for required in required_children:
        found = _find_child_by_title(all_pages, parent_page, required)
        if found:
            found_children.append(required)
        else:
            missing_children.append(required)

    if missing_children:
        return (
            False,
            f"Missing required children: {', '.join(missing_children)}",
            found_children,
        )

    return True, None, found_children


def _check_page_is_child_of(
    parent_page: Dict[str, Any], child_page: Dict[str, Any]
) -> bool:
    """Check if child_page is a child of parent_page (by ID relationship)."""
    return child_page.get("parentId") == parent_page.get("_id")


def _check_email_matches(collab_email: str, target_email: str) -> bool:
    """Check if collaborator email matches target (case-insensitive)."""
    return collab_email.lower() == target_email.lower()


def _validate_pages_have_content(
    all_pages: List[Dict[str, Any]],
    all_blocks: List[Dict[str, Any]],
    page_ids: List[str],
    min_blocks: int = 1,
) -> Tuple[bool, Optional[str]]:
    """Validate that pages have at least min_blocks content blocks."""
    for page_id in page_ids:
        blocks = _get_blocks_for_page(all_blocks, page_id)
        if len(blocks) < min_blocks:
            page = next((p for p in all_pages if p.get("_id") == page_id), None)
            page_title = page.get("title", "Unknown") if page else "Unknown"
            return (
                False,
                f"Page '{page_title}' has fewer than {min_blocks} content blocks",
            )
    return True, None


def _validate_access_levels(
    page: Dict[str, Any], required_levels: List[str]
) -> Tuple[bool, Optional[str]]:
    """Validate that page has collaborators with required access levels."""
    sharing_metadata = page.get("sharingMetadata", {})
    collaborators = sharing_metadata.get("collaborators", [])

    found_levels = set()
    for collab in collaborators:
        if isinstance(collab, dict):
            level = collab.get("accessLevel")
            if level:
                found_levels.add(level)

    missing_levels = [level for level in required_levels if level not in found_levels]
    if missing_levels:
        return False, f"Missing access levels: {', '.join(missing_levels)}"

    return True, None


def _check_page_has_links(all_blocks: List[Dict[str, Any]], page_id: str) -> bool:
    """Check if a page has links (bookmark blocks or content with URLs)."""
    blocks = _get_blocks_for_page(all_blocks, page_id)
    for block in blocks:
        block_type = block.get("type")
        properties = block.get("properties", {})
        if block_type == "bookmark" or properties.get("url"):
            return True
        content = block.get("content", "")
        if "http" in content.lower() or "link" in content.lower():
            return True
    return False


# =============================================================================
# Block Type and Property Helpers
# =============================================================================

# Block type constants (canonical camelCase names)
BULLETED_LIST_TYPES = ["bulletedList"]
NUMBERED_LIST_TYPES = ["numberedList"]
HEADING1_TYPES = ["heading1"]
HEADING2_TYPES = ["heading2"]
HEADING3_TYPES = ["heading3"]
ALL_HEADING_TYPES = ["heading1", "heading2", "heading3"]
TODO_TYPES = ["todo"]
CALLOUT_TYPES = ["callout"]
BOOKMARK_TYPES = ["bookmark"]
CODE_TYPES = ["code"]
PARAGRAPH_TYPES = ["paragraph"]


def _get_blocks_by_type(
    all_blocks: List[Dict[str, Any]], page_id: str, block_types: List[str]
) -> List[Dict[str, Any]]:
    """Get all blocks matching any of the given types for a page."""
    return [
        b for b in all_blocks
        if b.get("pageId") == page_id and b.get("type") in block_types
    ]


def _get_todo_blocks(
    all_blocks: List[Dict[str, Any]], page_id: str
) -> List[Dict[str, Any]]:
    """Get todo/checkbox blocks for a page."""
    return _get_blocks_by_type(all_blocks, page_id, TODO_TYPES)


def _get_heading_blocks(
    all_blocks: List[Dict[str, Any]], page_id: str, level: Optional[int] = None
) -> List[Dict[str, Any]]:
    """Get heading blocks for a page."""
    if level is not None:
        types = [f"heading{level}", f"heading_{level}"]
    else:
        types = ALL_HEADING_TYPES
    return _get_blocks_by_type(all_blocks, page_id, types)


def _get_callout_blocks(
    all_blocks: List[Dict[str, Any]], page_id: str
) -> List[Dict[str, Any]]:
    """Get callout blocks for a page."""
    return _get_blocks_by_type(all_blocks, page_id, CALLOUT_TYPES)


def _get_code_blocks(
    all_blocks: List[Dict[str, Any]], page_id: str
) -> List[Dict[str, Any]]:
    """Get code blocks for a page."""
    return _get_blocks_by_type(all_blocks, page_id, CODE_TYPES)


def _get_bookmark_blocks(
    all_blocks: List[Dict[str, Any]], page_id: str
) -> List[Dict[str, Any]]:
    """Get bookmark blocks for a page."""
    return _get_blocks_by_type(all_blocks, page_id, BOOKMARK_TYPES)


def _get_bulleted_list_blocks(
    all_blocks: List[Dict[str, Any]], page_id: str
) -> List[Dict[str, Any]]:
    """Get bulleted list blocks for a page."""
    return _get_blocks_by_type(all_blocks, page_id, BULLETED_LIST_TYPES)


def _get_numbered_list_blocks(
    all_blocks: List[Dict[str, Any]], page_id: str
) -> List[Dict[str, Any]]:
    """Get numbered list blocks for a page."""
    return _get_blocks_by_type(all_blocks, page_id, NUMBERED_LIST_TYPES)


def _get_paragraph_blocks(
    all_blocks: List[Dict[str, Any]], page_id: str
) -> List[Dict[str, Any]]:
    """Get paragraph/text blocks for a page."""
    return _get_blocks_by_type(all_blocks, page_id, PARAGRAPH_TYPES)


def _get_block_property(
    block: Dict[str, Any], prop_name: str, default: Any = None
) -> Any:
    """Get property from block, checking both flat and nested locations."""
    if prop_name in block:
        return block[prop_name]
    return block.get("properties", {}).get(prop_name, default)
