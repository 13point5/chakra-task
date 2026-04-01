def check_request(db, final_answer):
    """Verify that the Meeting Notes page was updated correctly with calendar icon and sub-pages."""
    errors = []
    checks_passed = []

    try:
        backend = db.backend("wiki")
        all_pages = _get_pages_from_backend(backend)
        all_blocks = _get_blocks_from_backend(backend)

        # Find the Meeting Notes page
        meeting_notes_page = _find_page_by_title(all_pages, "Meeting Notes")
        if not meeting_notes_page:
            errors.append("[FAIL] Meeting Notes page not found")
        else:
            checks_passed.append("[PASS] Meeting Notes page found")

            # Check calendar icon
            icon = meeting_notes_page.get("icon", "")
            if "\U0001f4c5" not in icon:  # 📅 calendar emoji
                errors.append("[FAIL] Meeting Notes missing calendar icon (📅)")
            else:
                checks_passed.append("[PASS] Meeting Notes has calendar icon")

            # Check favorite status
            if not meeting_notes_page.get("isFavorite", False):
                errors.append("[FAIL] Meeting Notes not marked as favorite")
            else:
                checks_passed.append("[PASS] Meeting Notes marked as favorite")

            # Check required sub-pages
            required_subpages = [
                "Action Items",
                "Decisions Log",
                "Discussion Topics"
            ]
            success, error, found = _validate_page_structure(
                all_pages, meeting_notes_page, required_subpages
            )
            if not success:
                errors.append(f"[FAIL] {error}")
            else:
                checks_passed.append("[PASS] All 3 required sub-pages created")

            # Check that exactly 3 sub-pages exist (no more, no less)
            meeting_notes_id = meeting_notes_page.get("_id")
            all_children = _get_child_pages(all_pages, meeting_notes_id)
            if len(all_children) != 3:
                errors.append(f"[FAIL] Expected exactly 3 sub-pages, found {len(all_children)}")
            else:
                checks_passed.append("[PASS] Exactly 3 sub-pages exist")

            # Check that each sub-page has required content blocks
            for subpage_name in required_subpages:
                child = _find_child_by_title(all_pages, meeting_notes_page, subpage_name)
                if child:
                    child_id = child.get("_id")
                    headings = _get_heading_blocks(all_blocks, child_id)
                    paragraphs = _get_paragraph_blocks(all_blocks, child_id)
                    
                    if not headings:
                        errors.append(f"[FAIL] '{subpage_name}' missing heading block")
                    else:
                        checks_passed.append(f"[PASS] '{subpage_name}' has heading block")
                    
                    if not paragraphs:
                        errors.append(f"[FAIL] '{subpage_name}' missing paragraph block")
                    else:
                        checks_passed.append(f"[PASS] '{subpage_name}' has paragraph block")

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