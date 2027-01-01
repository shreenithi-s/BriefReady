from types import SimpleNamespace

import pytest

from app.services.clarification_service import _input_type


@pytest.mark.parametrize(
    "question, expected",
    [
        (
            "Will customers need to pay online when placing orders, or will payment be handled in-person?",
            "text",
        ),
        (
            "What should happen when a customer cancels an order?",
            "text",
        ),
        (
            "Do you have a specific budget range?",
            "text",
        ),
        (
            "When should the website launch?",
            "date",
        ),
        (
            "Could you clarify the concrete target date or timeframe for launch?",
            "text",
        ),
        (
            "How many pages are required?",
            "number",
        ),
        (
            "What visual style should the website use?",
            "text",
        ),
        (
            "Will users need an account or can they order as guests?",
            "text",
        ),
        (
            "How many pages and what features are required?",
            "text",
        ),
        (
            "When a customer cancels an order, what should happen?",
            "text",
        ),
        (
            "What is the target launch date?",
            "date",
        ),
        (
            "How much is the estimated project budget?",
            "text",
        ),
        (
            "Please explain the complete ordering workflow. " * 6,
            "long_text",
        ),
        (
            "When should payment be collected?",
            "text",
        ),
        (
            "What is the delivery date or preferred timeframe?",
            "text",
        ),
    ],
)
def test_conservative_input_detection(question, expected):
    item = SimpleNamespace(
        name="Test requirement",
        description="Test description",
        clarification_question=question,
    )
    assert _input_type(item) == expected
