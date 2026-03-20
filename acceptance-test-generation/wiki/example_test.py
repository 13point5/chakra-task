"""Example verification function showing the expected pattern.

This validates a "Team Knowledge Base" template — a DIFFERENT template than the one
you'll be generating a verification for. Study the pattern, then prompt the LLM
to generate a similar function for your template spec.

NOTE: This function uses helpers that are automatically prepended by the server.
Do NOT import them — just use them directly.
"""


def check_template(db, final_answer):
    """Verify that a Team Knowledge Base template was applied correctly."""
    errors = []
    checks_passed = []

    try:
        backend = db.backend("wiki")
        all_pages = _get_pages_from_backend(backend)
        all_blocks = _get_blocks_from_backend(backend)

        # Check main page exists
        kb_page = _find_page_by_title(all_pages, "Team Knowledge Base")
        if not kb_page:
            errors.append("[FAIL] Team Knowledge Base page not found")
        else:
            checks_passed.append("[PASS] Team Knowledge Base page found")

            # Check icon
            icon = kb_page.get("icon", "")
            if "\U0001f4da" not in icon and "\U0001f4d6" not in icon:
                errors.append("[FAIL] Team Knowledge Base missing book icon")
            else:
                checks_passed.append("[PASS] Team Knowledge Base has book icon")

            # Check favorite status
            if not kb_page.get("isFavorite", False):
                errors.append("[FAIL] Team Knowledge Base not marked as favorite")
            else:
                checks_passed.append("[PASS] Team Knowledge Base marked as favorite")

            # Check required sub-pages
            required_subpages = [
                "Best Practices",
                "Common Issues & Solutions",
                "Useful Resources",
            ]
            success, error, found = _validate_page_structure(
                all_pages, kb_page, required_subpages
            )
            if not success:
                errors.append(f"[FAIL] {error}")
            else:
                checks_passed.append("[PASS] All 3 required sub-pages created")

            # Check that sub-pages have content blocks
            for subpage_name in required_subpages:
                child = _find_child_by_title(all_pages, kb_page, subpage_name)
                if child:
                    child_id = child.get("_id")
                    headings = _get_heading_blocks(all_blocks, child_id)
                    paragraphs = _get_paragraph_blocks(all_blocks, child_id)
                    if not headings:
                        errors.append(
                            f"[FAIL] '{subpage_name}' missing heading block"
                        )
                    else:
                        checks_passed.append(
                            f"[PASS] '{subpage_name}' has heading block"
                        )
                    if not paragraphs:
                        errors.append(
                            f"[FAIL] '{subpage_name}' missing paragraph block"
                        )
                    else:
                        checks_passed.append(
                            f"[PASS] '{subpage_name}' has paragraph block"
                        )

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
