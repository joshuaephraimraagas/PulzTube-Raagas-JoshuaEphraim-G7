from django.core.exceptions import ValidationError
from django.utils import timezone


def validate_status_business_rules(status, target_date, valid_statuses):
    """
    Shared business-rule validation for ContentItem status and target_date.
    Raises ValidationError with a field-specific dict when violated.
    """
    today = timezone.localdate()
    errors = {}

    if status not in valid_statuses:
        errors['status'] = "Invalid production stage selected."

    if status == 'SCHEDULED':
        if not target_date:
            errors['target_date'] = "Scheduled videos must have a target upload date."
        elif target_date < today:
            errors['target_date'] = "Target upload date for a Scheduled video cannot be in the past."

    if status == 'PUBLISHED' and target_date and target_date > today:
        errors['target_date'] = "A Published video cannot have a future target upload date."

    if errors:
        raise ValidationError(errors)
