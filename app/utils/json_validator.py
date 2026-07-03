VALID_SLIDE_TYPES = {"title_slide", "bullet_content", "chart", "image_text"}
REQUIRED_KEYS = {"slide_number", "slide_title", "slide_type", "bullet_points"}


def validate_outline_json(data) -> tuple[bool, list[str]]:
    errors = []

    if not isinstance(data, list):
        return False, ["Top-level value must be a JSON array of slide objects."]

    if len(data) == 0:
        return False, ["Slide list is empty."]

    for i, slide in enumerate(data):
        prefix = f"Slide {i + 1}"

        if not isinstance(slide, dict):
            errors.append(f"{prefix}: expected an object, got {type(slide).__name__}.")
            continue

        for key in REQUIRED_KEYS:
            if key not in slide:
                errors.append(f"{prefix}: missing required key '{key}'.")

        slide_type = slide.get("slide_type")
        if slide_type is not None and slide_type not in VALID_SLIDE_TYPES:
            errors.append(
                f"{prefix}: 'slide_type' is '{slide_type}', must be one of "
                f"{sorted(VALID_SLIDE_TYPES)}."
            )

        bullet_points = slide.get("bullet_points")
        if bullet_points is not None and not isinstance(bullet_points, list):
            errors.append(f"{prefix}: 'bullet_points' must be a list.")

    if errors:
        return False, errors
    return True, []
