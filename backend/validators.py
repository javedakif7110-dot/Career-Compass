"""Input and data validation helpers for CareerCompass."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class ValidationResult:
    """Result of validating a user input value."""

    is_valid: bool
    value: object = None
    error: Optional[str] = None


def validate_text_response(text: str, min_length: int = 1, max_length: int = 500) -> ValidationResult:
    """Validate a free-text student answer."""
    if text is None:
        return ValidationResult(False, error="Please enter a response before continuing.")
    cleaned = re.sub(r"\s+", " ", text).strip()
    if len(cleaned) < min_length:
        return ValidationResult(False, error="Please share a short answer so I can tailor your recommendation.")
    if len(cleaned) > max_length:
        return ValidationResult(False, error=f"Please keep your response under {max_length} characters.")
    return ValidationResult(True, value=cleaned)


def validate_tnea_cutoff(raw_input: str | float | int) -> ValidationResult:
    """Validate that a TNEA cutoff is a finite number between 0 and 200."""
    if isinstance(raw_input, bool):
        return ValidationResult(False, error="Please enter a valid numerical TNEA cutoff between 0 and 200.")

    if isinstance(raw_input, (int, float)):
        num = float(raw_input)
    else:
        text = str(raw_input or "").strip()
        match = re.search(r"[-+]?\d+(?:\.\d+)?", text)
        if not match or re.search(r"[a-zA-Z]{4,}", text.replace("out of", "").replace("cutoff", "").replace("marks", "")):
            # Reject clearly non-numeric strings unless they are simple phrases like "192.5" or "cutoff 185"
            if not re.fullmatch(r"(?:my\s+cutoff\s+is\s+|cutoff\s*[:=]?\s*)?[-+]?\d+(?:\.\d+)?(?:\s*/\s*200|\s*out\s+of\s+200|\s*marks)?", text, re.IGNORECASE):
                return ValidationResult(
                    False,
                    error="Please enter a numerical TNEA cutoff between 0 and 200 (for example, 188.5).",
                )
        try:
            num = float(match.group(0))
        except (TypeError, ValueError):
            return ValidationResult(
                False,
                error="Please enter a numerical TNEA cutoff between 0 and 200 (for example, 188.5).",
            )

    if not math.isfinite(num):
        return ValidationResult(False, error="Cutoff must be a finite number between 0 and 200.")
    if num < 0 or num > 200:
        return ValidationResult(
            False,
            error="Your TNEA cutoff must be between 0 and 200. Please enter a valid score out of 200.",
        )

    return ValidationResult(True, value=round(num, 2))


def validate_yes_no(raw_input: str) -> ValidationResult:
    """Parse common affirmative or negative user responses."""
    text = (raw_input or "").strip().lower()
    if not text:
        return ValidationResult(False, error="Please choose Yes or No to continue.")

    yes_tokens = (
        "yes",
        "y",
        "yeah",
        "yep",
        "sure",
        "ok",
        "okay",
        "yes, check my eligibility",
        "check my eligibility",
        "tamil nadu",
        "prefer tamil nadu",
    )
    no_tokens = (
        "no",
        "n",
        "nope",
        "nah",
        "no, maybe later",
        "maybe later",
        "skip",
        "outside tamil nadu",
        "other state",
    )

    if text in yes_tokens or text.startswith("yes"):
        return ValidationResult(True, value=True)
    if text in no_tokens or text.startswith("no"):
        return ValidationResult(True, value=False)
    return ValidationResult(False, error="Please answer with Yes or No (or click one of the suggested buttons).")


def validate_budget_input(raw_input: str | int | float) -> ValidationResult:
    """Validate and normalize an annual college budget in INR.

    Supports preset ranges, '1.2 lakh' / '80k' shorthand, and plain numbers.
    Returns a dict with `max_annual_inr` and `label`.
    """
    if isinstance(raw_input, (int, float)) and not isinstance(raw_input, bool):
        amount = float(raw_input)
        if not math.isfinite(amount) or amount < 0:
            return ValidationResult(False, error="Budget cannot be negative. Please enter an amount in INR.")
        if amount > 5_000_000:
            return ValidationResult(False, error="Please enter a realistic annual college budget in INR.")
        return ValidationResult(
            True,
            value={"max_annual_inr": int(round(amount)), "label": f"Up to ₹{int(round(amount)):,}/year"},
        )

    text = str(raw_input or "").strip()
    if not text:
        return ValidationResult(False, error="Please select a budget range or enter your approximate annual budget in INR.")

    lower = text.lower().replace(",", "")

    preset_map = [
        (("below ₹50,000", "under ₹50,000", "below 50000", "under 50000", "below 50k", "low budget"), 50_000, "Below ₹50,000/year"),
        (("₹50,000 – ₹1,00,000", "₹50,000 - ₹1,00,000", "50000 to 100000", "50k - 1l", "50,000 - 1,00,000"), 100_000, "₹50,000 – ₹1,00,000/year"),
        (("₹1,00,000 – ₹1,50,000", "₹1,00,000 - ₹1,50,000", "100000 to 150000", "1l - 1.5l", "1,00,000 - 1,50,000"), 150_000, "₹1,00,000 – ₹1,50,000/year"),
        (("₹1,50,000+", "above ₹1,50,000", "flexible", "no limit", "any budget"), 500_000, "₹1,50,000+/year (Flexible)"),
    ]
    for triggers, ceiling, label in preset_map:
        if any(t.replace(",", "") in lower for t in triggers):
            return ValidationResult(True, value={"max_annual_inr": ceiling, "label": label})

    # Parse custom numeric inputs like "75000", "1.2 lakhs", "80k"
    lakh_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:lakh|lakhs|lac|lacs|\bl\b)", lower)
    if lakh_match:
        amount = float(lakh_match.group(1)) * 100_000
        if amount < 1000 or amount > 5_000_000:
            return ValidationResult(False, error="Please enter a realistic annual budget (for example, ₹75,000 or 1.2 lakhs).")
        return ValidationResult(
            True,
            value={"max_annual_inr": int(round(amount)), "label": f"Up to ₹{int(round(amount)):,}/year"},
        )

    k_match = re.search(r"(\d+(?:\.\d+)?)\s*k\b", lower)
    if k_match:
        amount = float(k_match.group(1)) * 1_000
        if amount < 1000 or amount > 5_000_000:
            return ValidationResult(False, error="Please enter a realistic annual budget in INR.")
        return ValidationResult(
            True,
            value={"max_annual_inr": int(round(amount)), "label": f"Up to ₹{int(round(amount)):,}/year"},
        )

    if re.search(r"(?:^|\s)-\s*\d+", lower):
        return ValidationResult(False, error="Budget cannot be negative. Please enter a positive annual budget in INR.")

    num_matches = re.findall(r"\d+(?:\.\d+)?", lower)
    if num_matches:
        # If range like "50000 - 100000", take the upper bound
        amount = float(num_matches[-1])
        if amount < 5000 or amount > 5_000_000:
            return ValidationResult(
                False,
                error="Please enter an annual budget in INR between ₹5,000 and ₹50,00,000 (for example, 80000).",
            )
        return ValidationResult(
            True,
            value={"max_annual_inr": int(round(amount)), "label": f"Up to ₹{int(round(amount)):,}/year"},
        )

    return ValidationResult(
        False,
        error="I could not read that budget amount. Please choose a range or enter a number like 85000 or 1.2 lakhs.",
    )
