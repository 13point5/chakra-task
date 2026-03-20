"""Example verification functions for the email app type.

These validate a "Weekly Team Update" email — a DIFFERENT scenario than the one
you'll be generating a verification for. Study the pattern, then prompt the LLM
to generate a similar function for your request spec.

NOTE: These functions use helpers that are automatically prepended by the server.
Do NOT import them — just use them directly.
"""


def check_email_content(db, final_answer):
    """Verify that a Weekly Team Update email was drafted correctly."""
    errors = []
    checks_passed = []

    try:
        backend = db.backend("email")
        all_emails = _get_emails_from_backend(backend)
        all_contacts = _get_contacts_from_backend(backend)
        all_templates = _get_templates_from_backend(backend)
        all_labels = _get_labels_from_backend(backend)
        all_accounts = _get_accounts_from_backend(backend)

        # Check email exists by subject
        email = _find_email_by_subject(all_emails, "Weekly Team Update")
        if not email:
            errors.append("[FAIL] Weekly Team Update email not found")
        else:
            checks_passed.append("[PASS] Weekly Team Update email found")

            # Check template
            template = _find_template_by_name(all_templates, "Weekly Update")
            if template and email.get("templateId") == template.get("_id"):
                checks_passed.append("[PASS] Email uses Weekly Update template")
            else:
                errors.append("[FAIL] Email does not use Weekly Update template")

            # Check recipients — all beta-testers
            beta_testers = _find_contacts_by_group(all_contacts, "beta-testers")
            expected_to = [c.get("email") for c in beta_testers]
            success, error, found = _validate_email_recipients(email, expected_to)
            if not success:
                errors.append(f"[FAIL] {error}")
            else:
                checks_passed.append("[PASS] All beta-tester contacts in recipients")

            # Check label
            if _check_email_has_label(email, all_labels, "newsletter"):
                checks_passed.append("[PASS] Email has 'newsletter' label")
            else:
                errors.append("[FAIL] Email missing 'newsletter' label")

            # Check sender
            if email.get("from", "").lower() == "support@company.com":
                checks_passed.append("[PASS] Email sent from support@company.com")
            else:
                errors.append("[FAIL] Email not from support@company.com")

            # Check status is draft
            if _check_email_status(email, "draft"):
                checks_passed.append("[PASS] Email status is 'draft'")
            else:
                errors.append("[FAIL] Email status is not 'draft'")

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


def check_email_sent(db, final_answer):
    """Verify that a Weekly Team Update email was sent."""
    errors = []
    checks_passed = []

    try:
        backend = db.backend("email")
        all_emails = _get_emails_from_backend(backend)
        all_contacts = _get_contacts_from_backend(backend)
        all_templates = _get_templates_from_backend(backend)
        all_labels = _get_labels_from_backend(backend)
        all_accounts = _get_accounts_from_backend(backend)

        # Check email exists by subject
        email = _find_email_by_subject(all_emails, "Weekly Team Update")
        if not email:
            errors.append("[FAIL] Weekly Team Update email not found")
        else:
            checks_passed.append("[PASS] Weekly Team Update email found")

            # Check template
            template = _find_template_by_name(all_templates, "Weekly Update")
            if template and email.get("templateId") == template.get("_id"):
                checks_passed.append("[PASS] Email uses Weekly Update template")
            else:
                errors.append("[FAIL] Email does not use Weekly Update template")

            # Check recipients — all beta-testers
            beta_testers = _find_contacts_by_group(all_contacts, "beta-testers")
            expected_to = [c.get("email") for c in beta_testers]
            success, error, found = _validate_email_recipients(email, expected_to)
            if not success:
                errors.append(f"[FAIL] {error}")
            else:
                checks_passed.append("[PASS] All beta-tester contacts in recipients")

            # Check label
            if _check_email_has_label(email, all_labels, "newsletter"):
                checks_passed.append("[PASS] Email has 'newsletter' label")
            else:
                errors.append("[FAIL] Email missing 'newsletter' label")

            # Check sender
            if email.get("from", "").lower() == "support@company.com":
                checks_passed.append("[PASS] Email sent from support@company.com")
            else:
                errors.append("[FAIL] Email not from support@company.com")

            # Check status is sent
            if _check_email_status(email, "sent"):
                checks_passed.append("[PASS] Email status is 'sent'")
            else:
                errors.append("[FAIL] Email status is not 'sent'")

            # Check sentAt timestamp
            if email.get("sentAt"):
                checks_passed.append("[PASS] Email has sentAt timestamp")
            else:
                errors.append("[FAIL] Email missing sentAt timestamp")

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
