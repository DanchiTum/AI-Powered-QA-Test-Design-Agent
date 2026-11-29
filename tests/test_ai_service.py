import ast
import re
from collections import Counter
from datetime import date
from unittest.mock import patch

import ai_service
from ai_service import (
    AIServiceError,
    DEPTH_CONFIG,
    deterministic_tests,
    generate_tests,
    render_playwright_code,
    sanitize_tests,
)
from tests.conftest import SAMPLE_HTML
from website_analyzer import parse_html


def _analysis():
    return parse_html(SAMPLE_HTML, "https://example.com/login")


def _model_scenario(test):
    assertions = []
    for assertion in test["assertions"]:
        normalized = dict(assertion)
        if isinstance(normalized.get("after_action_index"), int):
            normalized["after_action_index"] -= 1
        assertions.append(normalized)
    return {
        "type": test["type"],
        "title": test["title"],
        "actions": [
            action for action in test["actions"] if action.get("op") != "goto"
        ],
        "assertions": assertions,
    }


def test_sanitize_drops_invented_selectors_and_error_text():
    analysis = _analysis()
    username_id = next(item["element_id"] for item in analysis["elements"] if item["name"] == "username")
    raw = [
        {
            "id": "TC-099",
            "type": "negative",
            "title": "Invalid password",
            "description": "Invented",
            "steps": ["Submit wrong password"],
            "expected_result": 'The page shows "Your password is invalid!"',
            "actions": [
                {"op": "goto", "url": "https://evil.example"},
                {"op": "fill", "selector": "#not-real", "value": "secret-pass"},
                {"op": "click", "selector": ".nope"},
            ],
        },
        {
            "id": "TC-001",
            "type": "negative",
            "title": "Empty username",
            "description": "Required field",
            "expected_result": "",
            "actions": [
                {"op": "goto", "url": "https://example.com/login"},
                {"op": "fill", "element_id": username_id, "value": ""},
            ],
            "assertions": [
                {"op": "expect_html5_invalid", "element_id": username_id},
            ],
        },
        {
            "id": "TC-002",
            "type": "negative",
            "title": "Invented server error",
            "description": "This expected text is not in the page evidence.",
            "expected_result": 'The page shows "Your username is invalid!"',
            "actions": [
                {"op": "goto", "url": "https://example.com/login"},
                {"op": "fill", "element_id": username_id, "value": ""},
            ],
            "assertions": [
                {"op": "expect_html5_invalid", "element_id": username_id},
            ],
        },
    ]
    cleaned = sanitize_tests(raw, analysis, ["negative"])
    assert len(cleaned) == 1
    assert cleaned[0]["id"] == "TC-001"
    assert "Your username is invalid" not in cleaned[0]["expected_result"]
    assert cleaned[0]["actions"][0]["url"] == "https://example.com/login"


def test_generated_python_is_valid_and_avoids_invented_messages():
    analysis = _analysis()
    tests = deterministic_tests(analysis, ["functional", "negative"])
    code = render_playwright_code(tests, analysis)
    ast.parse(code)
    assert "to_be_visible" in code
    assert "Your password is invalid!" not in code
    assert "SuperSecretPassword" not in code
    assert "tomsmith" not in code
    assert "pytest.skip" not in code


def test_unknown_visibility_uses_dom_presence_and_visible_assertions_need_evidence():
    unknown = parse_html(
        '<button id="control">Control</button>',
        "https://example.com/unknown-visibility",
    )
    button_id = unknown["elements"][0]["element_id"]
    rejected = sanitize_tests(
        [
            {
                "type": "functional",
                "actions": [{"op": "goto", "url": unknown["url"]}],
                "assertions": [{"op": "expect_visible", "element_id": button_id}],
            }
        ],
        unknown,
        ["functional"],
    )
    assert rejected == []

    evidence = parse_html(
        '<button id="control" style="display:block!important;'
        'visibility:visible!important">Control</button>',
        "https://example.com/known-visibility",
    )
    visible_button = evidence["elements"][0]
    visible_tests = sanitize_tests(
        [
            {
                "type": "functional",
                "actions": [{"op": "goto", "url": evidence["url"]}],
                "assertions": [
                    {"op": "expect_visible", "element_id": visible_button["element_id"]}
                ],
            }
        ],
        evidence,
        ["functional"],
    )
    assert any(
        assertion.get("op") == "expect_visible"
        and assertion.get("element_id") == visible_button["element_id"]
        for test in visible_tests
        for assertion in test["assertions"]
    )
    assert not any(
        assertion.get("op") == "expect_visible"
        for test in deterministic_tests(unknown, ["functional"])
        for assertion in test["assertions"]
    )


def test_hidden_multistep_controls_are_omitted_with_a_specific_diagnostic():
    analysis = parse_html(
        """
        <form>
          <label for="first">First step</label><input id="first">
          <section id="later" hidden>
            <label for="second">Second step</label><input id="second">
          </section>
          <button type="button" onclick="showNextStep()">Next</button>
        </form>
        """,
        "https://example.com/wizard",
    )
    result = generate_tests(
        analysis,
        ["functional"],
        depth="comprehensive",
        mode="rule_based_only",
    )
    hidden = next(
        item for item in analysis["elements"] if item.get("html_id") == "second"
    )
    assert not any(
        action.get("element_id") == hidden["element_id"]
        for test in deterministic_tests(analysis, ["functional"])
        for action in test["actions"]
    )
    diagnostic = next(
        item
        for item in result["summary"]["uncovered_primary_controls"]
        if item["element_id"] == hidden["element_id"]
    )
    assert "initially hidden" in diagnostic["reason"]


def test_non_latin_test_names_transliterate_to_readable_python_identifiers():
    analysis = parse_html(
        '<label for="name">Назва профілю</label><input id="name">',
        "https://example.com/profile",
    )
    tests = deterministic_tests(analysis, ["functional"])

    assert len(tests) == 1
    assert tests[0]["function_name"].startswith("test_enter_and_clear_nazva_profilyu")
    assert tests[0]["function_name"].isidentifier()


def test_generated_code_only_imports_dependencies_it_uses_and_is_pep8_sized():
    analysis = parse_html(
        '<label><input id="choice" type="checkbox"> Choice</label>',
        "https://example.com/checkboxes",
    )
    tests = deterministic_tests(analysis, ["functional"])
    code = render_playwright_code(tests, analysis)
    ast.parse(code)
    assert "import os" not in code
    assert "import pytest" not in code
    assert max(map(len, code.splitlines())) <= 88

    login_analysis = _analysis()
    login_tests = deterministic_tests(login_analysis, ["functional"])
    login_code = render_playwright_code(login_tests, login_analysis)
    ast.parse(login_code)
    assert "import os" not in login_code
    assert "import pytest" not in login_code
    assert max(map(len, login_code.splitlines())) <= 88


def test_assertion_deduplication_preserves_assertions_across_state_changes():
    analysis = parse_html(
        """
        <input id="choice" type="checkbox">
        <input id="name" type="text">
        """,
        "https://example.com/form",
    )
    checkbox = next(item for item in analysis["elements"] if item["role"] == "checkbox")
    textbox = next(item for item in analysis["elements"] if item["role"] == "textbox")
    cleaned = sanitize_tests(
        [
            {
                "id": "TC-001",
                "type": "functional",
                "title": "Check choice and enter name",
                "description": "Verifies a checkbox and text field.",
                "actions": [
                    {"op": "goto", "url": analysis["url"]},
                    {"op": "check", "element_id": checkbox["element_id"]},
                    {"op": "fill", "element_id": textbox["element_id"], "value": "QA"},
                ],
                "assertions": [
                    {
                        "op": "expect_checked",
                        "element_id": checkbox["element_id"],
                        "after_action_index": 2,
                    },
                    {
                        "op": "expect_checked",
                        "element_id": checkbox["element_id"],
                        "after_action_index": 3,
                    },
                    {
                        "op": "expect_value",
                        "element_id": textbox["element_id"],
                        "value": "QA",
                        "after_action_index": 3,
                    },
                    {
                        "op": "expect_checked",
                        "element_id": checkbox["element_id"],
                        "after_action_index": 3,
                    },
                ],
            }
        ],
        analysis,
        ["functional"],
    )

    assert len(cleaned) == 1
    assert [
        (assertion["op"], assertion.get("after_action_index"))
        for assertion in cleaned[0]["assertions"]
    ] == [("expect_checked", 2), ("expect_value", 3)]

    transition = parse_html(
        '<input id="choice" type="checkbox">',
        "https://example.com/checkboxes",
    )
    generated = deterministic_tests(transition, ["functional"], depth="extended")
    check_uncheck = next(
        test
        for test in generated
        if [action["op"] for action in test["actions"]]
        == ["goto", "check", "uncheck"]
    )
    assert [
        (assertion["op"], assertion.get("after_action_index"))
        for assertion in check_uncheck["assertions"]
    ] == [("expect_checked", 2), ("expect_unchecked", 3)]


def test_generate_marks_ai_rule_based_and_hybrid_origins_and_fallback_reason():
    analysis = _analysis()
    with patch(
        "ai_service._chat",
        side_effect=AIServiceError("Ollama is unavailable.", "ollama_unavailable"),
    ):
        fallback = generate_tests(analysis, ["functional"], depth="quick")

    assert fallback["generation_source"] == "rule_based_fallback"
    assert fallback["model"] is None
    assert fallback["duration_seconds"] >= 0
    assert fallback["summary"]["fallback_reason"] == "Ollama is unavailable."
    assert fallback["summary"]["ollama_error"] == "Ollama is unavailable."
    assert {test["origin"] for test in fallback["tests"]} == {"rule_based_fallback"}

    ai_candidate = _model_scenario(
        deterministic_tests(analysis, ["functional"], depth="quick")[0]
    )
    with patch("ai_service._chat", return_value={"tests": [ai_candidate]}):
        hybrid = generate_tests(analysis, ["functional"], depth="quick")

    assert hybrid["generation_source"] == "hybrid"
    assert "ai" in {test["origin"] for test in hybrid["tests"]}
    assert "hybrid" in {test["origin"] for test in hybrid["tests"]}
    signatures = {
        (tuple(test["steps"]), test["expected"])
        for test in hybrid["tests"]
    }
    assert len(signatures) == len(hybrid["tests"])


def test_generate_uses_model_name_reported_by_ollama():
    analysis = _analysis()
    ai_candidate = _model_scenario(
        deterministic_tests(analysis, ["functional"], depth="quick")[0]
    )
    with patch(
        "ai_service._chat",
        return_value={"tests": [ai_candidate], "_model": "qwen3:4b:latest"},
    ):
        result = generate_tests(
            analysis,
            ["functional"],
            depth="quick",
            model="qwen3:4b",
        )

    assert result["generation_source"] in {"ai", "hybrid"}
    assert result["model"] == "qwen3:4b:latest"
    assert result["summary"]["model"] == "qwen3:4b:latest"


def test_generation_summary_retains_per_request_diagnostics_and_rule_count():
    analysis = _analysis()
    candidate = _model_scenario(
        deterministic_tests(analysis, ["functional"], depth="quick")[0]
    )
    diagnostic = {
        "request": 1,
        "prompt_tokens": 23,
        "generated_tokens": 45,
        "model_load_seconds": 0.1,
        "inference_seconds": 0.3,
        "completion_reason": "stop",
    }
    with patch(
        "ai_service._chat",
        return_value={
            "tests": [candidate],
            "_model": "qwen3:4b",
            "_diagnostics": diagnostic,
        },
    ):
        result = generate_tests(analysis, ["functional"], depth="quick")

    summary = result["summary"]
    assert summary["ollama_requests"][0]["prompt_tokens"] == 23
    assert summary["ollama_requests"][0]["generated_tokens"] == 45
    assert summary["accepted_ai_scenarios"] == 1
    assert summary["rule_based_scenario_count"] == summary["rule_based_scenarios"]


def test_expected_result_is_derived_from_verified_assertions():
    analysis = _analysis()
    username = next(
        item for item in analysis["elements"] if item["name"] == "username"
    )
    cleaned = sanitize_tests(
        [
            {
                "id": "TC-001",
                "type": "functional",
                "title": "Username is visible",
                "description": "Checks the username field.",
                "expected_result": "The page title is Login Lab.",
                "actions": [{"op": "goto", "url": analysis["url"]}],
                "assertions": [
                    {"op": "expect_attached", "element_id": username["element_id"]}
                ],
            }
        ],
        analysis,
        ["functional"],
    )

    assert len(cleaned) == 1
    assert cleaned[0]["expected_result"] == (
        f"Verify Username ({username['element_id']}) is present in the DOM."
    )


def test_deterministic_tests_interleave_requested_types_and_respect_depth_caps():
    analysis = _analysis()
    for depth, config in DEPTH_CONFIG.items():
        tests = deterministic_tests(analysis, ["functional", "negative"], depth=depth)
        assert len(tests) <= config["max"]
        assert {item["type"] for item in tests} == {"functional", "negative"}
        assert len({item["id"] for item in tests}) == len(tests)
        assert [item["id"] for item in tests] == [
            f"TC-{index:03d}" for index in range(1, len(tests) + 1)
        ]
        assert all(
            tests[index]["type"] != tests[index - 1]["type"]
            for index in range(1, min(len(tests), 4))
        )

        functional = deterministic_tests(analysis, ["functional"], depth=depth)
        negative = deterministic_tests(analysis, ["negative"], depth=depth)
        assert len(functional) <= config["max"]
        assert len(negative) <= config["max"]
        assert all(item["type"] == "functional" for item in functional)
        assert all(item["type"] == "negative" for item in negative)


def test_checkbox_uncheck_scenario_asserts_both_states_in_execution_order():
    analysis = parse_html(
        """
        <form>
          <label><input id="choice" type="checkbox"> Choice</label>
        </form>
        """,
        "https://example.com/checkboxes",
    )
    tests = deterministic_tests(analysis, ["functional"], depth="extended")
    transition = next(test for test in tests if test["title"] == "Check and uncheck Choice")
    checkbox_id = next(item["element_id"] for item in analysis["elements"] if item["role"] == "checkbox")

    assert [action["op"] for action in transition["actions"]] == ["goto", "check", "uncheck"]
    assert [
        (assertion["op"], assertion["after_action_index"])
        for assertion in transition["assertions"]
    ] == [("expect_checked", 2), ("expect_unchecked", 3)]
    assert transition["preconditions"] == ["Choice is initially unchecked."]
    assert transition["steps"].index("Verify Choice (el_001) is checked.") < transition["steps"].index(
        "Uncheck Choice (el_001)."
    )

    code = render_playwright_code([transition], analysis)
    check_line = code.index(f'page.locator("#choice").check()')
    checked_assertion = code.index(f'expect(page.locator("#choice")).to_be_checked()')
    uncheck_line = code.index(f'page.locator("#choice").uncheck()')
    unchecked_assertion = code.index(f'expect(page.locator("#choice")).not_to_be_checked()')
    assert check_line < checked_assertion < uncheck_line < unchecked_assertion
    assert checkbox_id in transition["assertions"][0]["element_id"]

    checked_analysis = parse_html(
        '<label><input id="choice" type="checkbox" checked> Choice</label>',
        "https://example.com/checkboxes",
    )
    checked_tests = deterministic_tests(
        checked_analysis,
        ["functional"],
        depth="extended",
    )
    uncheck = next(
        test for test in checked_tests
        if test["title"] == "Uncheck and re-check Choice"
    )
    assert [action["op"] for action in uncheck["actions"]] == [
        "goto",
        "uncheck",
        "check",
    ]
    assert [
        (assertion["op"], assertion["after_action_index"])
        for assertion in uncheck["assertions"]
    ] == [
        ("expect_checked", 1),
        ("expect_unchecked", 2),
        ("expect_checked", 3),
    ]

    uncheck_recheck = next(
        test for test in checked_tests if test["title"] == "Uncheck and re-check Choice"
    )
    assert [
        (assertion["op"], assertion["after_action_index"])
        for assertion in uncheck_recheck["assertions"]
    ] == [
        ("expect_checked", 1),
        ("expect_unchecked", 2),
        ("expect_checked", 3),
    ]

    two_checkbox_analysis = parse_html(
        """
        <label><input id="first" type="checkbox"> First</label>
        <label><input id="second" type="checkbox"> Second</label>
        """,
        "https://example.com/checkboxes",
    )
    combination_tests = deterministic_tests(
        two_checkbox_analysis,
        ["functional"],
        depth="extended",
    )
    uncheck_both = next(
        test for test in combination_tests if test["title"] == "Uncheck both checkboxes"
    )
    assert [action["op"] for action in uncheck_both["actions"]] == [
        "goto",
        "check",
        "check",
        "uncheck",
        "uncheck",
    ]
    assert [
        (assertion["op"], assertion["after_action_index"])
        for assertion in uncheck_both["assertions"]
    ] == [
        ("expect_checked", 2),
        ("expect_checked", 3),
        ("expect_unchecked", 4),
        ("expect_unchecked", 5),
    ]
    assert "Check First" in uncheck_both["description"]
    assert "Uncheck Second" in uncheck_both["description"]
    assert uncheck_both["description"] == " ".join(
        step.rstrip(".") for step in uncheck_both["steps"]
    ) + "."
    assert "Verify Second (el_002) is unchecked." in uncheck_both["expected_result"]


def test_sanitizer_adds_checked_transition_before_unchecking_initially_unchecked_checkbox():
    analysis = parse_html(
        '<label><input id="choice" type="checkbox"> Choice</label>',
        "https://example.com/checkboxes",
    )
    checkbox_id = analysis["elements"][0]["element_id"]
    cleaned = sanitize_tests(
        [
            {
                "id": "TC-001",
                "type": "functional",
                "title": "Uncheck the choice",
                "description": "Unchecks a checkbox after confirming the state transition.",
                "actions": [
                    {"op": "goto", "url": analysis["url"]},
                    {"op": "uncheck", "element_id": checkbox_id},
                ],
                "assertions": [
                    {"op": "expect_unchecked", "element_id": checkbox_id},
                ],
            }
        ],
        analysis,
        ["functional"],
    )

    assert len(cleaned) == 1
    test = cleaned[0]
    assert [action["op"] for action in test["actions"]] == ["goto", "check", "uncheck"]
    assert [
        (assertion["op"], assertion.get("after_action_index"))
        for assertion in test["assertions"]
    ] == [
        ("expect_checked", 2),
        ("expect_unchecked", 3),
    ]


def test_sanitizer_rejects_bad_action_order_action_only_and_invalid_numeric_text():
    analysis = parse_html(
        '<input id="amount" type="number">',
        "https://example.com/numbers",
    )
    amount = analysis["elements"][0]["element_id"]
    invalid_order = {
        "type": "functional",
        "title": "Fill amount",
        "actions": [
            {"op": "fill", "element_id": amount, "value": "12"},
            {"op": "goto"},
        ],
        "assertions": [{"op": "expect_value", "element_id": amount, "value": "12"}],
    }
    bad_numeric_value = {
        "type": "negative",
        "title": "Reject alphabetic amount",
        "actions": [
            {"op": "goto"},
            {"op": "fill", "element_id": amount, "value": "abc"},
        ],
        "assertions": [{"op": "expect_html5_invalid", "element_id": amount}],
    }
    action_only = {
        "type": "functional",
        "title": "Fill amount",
        "actions": [
            {"op": "goto"},
            {"op": "fill", "element_id": amount, "value": "12"},
        ],
        "assertions": [],
    }
    assert sanitize_tests(
        [invalid_order, bad_numeric_value, action_only],
        analysis,
        ["functional", "negative"],
    ) == []


def test_numeric_constraints_and_optional_empty_values_are_evidence_based():
    constrained = parse_html(
        '<input id="amount" type="number" min="1" max="9" step="2">',
        "https://example.com/numbers",
    )
    numeric_tests = deterministic_tests(
        constrained,
        ["functional", "negative"],
        "extended",
    )
    assert any(
        assertion.get("op") == "expect_html5_valid"
        for test in numeric_tests
        for assertion in test["assertions"]
    )
    assert all(
        action.get("value") != "abc"
        for test in numeric_tests
        for action in test["actions"]
    )

    optional = parse_html(
        '<input id="note" type="text">',
        "https://example.com/forms",
    )
    optional_tests = deterministic_tests(optional, ["negative"], "extended")
    assert not any(
        action.get("op") == "fill"
        and action.get("value") == ""
        and any(
            assertion.get("op") == "expect_html5_invalid"
            and assertion.get("element_id") == action.get("element_id")
            for assertion in test["assertions"]
        )
        for test in optional_tests
        for action in test["actions"]
    )


def test_dropdown_selection_requires_and_generates_selected_value_assertion():
    analysis = parse_html(
        '<select id="color"><option value="red">Red</option>'
        '<option value="blue">Blue</option></select>',
        "https://example.com/options",
    )
    select_id = analysis["elements"][0]["element_id"]
    raw = {
        "type": "functional",
        "title": "Select blue",
        "actions": [
            {"op": "goto"},
            {"op": "select_option", "element_id": select_id, "value": "blue"},
        ],
        "assertions": [
            {
                "op": "expect_selected_option",
                "element_id": select_id,
                "value": "blue",
            }
        ],
    }
    cleaned = sanitize_tests([raw], analysis, ["functional"])
    assert len(cleaned) == 1
    assert any(
        assertion.get("op") == "expect_selected_option"
        and assertion.get("value") == "blue"
        for assertion in cleaned[0]["assertions"]
    )
    raw["assertions"] = []
    assert sanitize_tests([raw], analysis, ["functional"]) == []


def test_dropdown_rejects_option_text_as_a_value_and_generates_ordered_transitions():
    analysis = parse_html(
        """
        <label for="country">Country</label>
        <select id="country">
          <option value="us">United States</option>
          <optgroup label="Unavailable" disabled>
            <option value="xx">Exampleland</option>
          </optgroup>
          <option value="ca">Canada</option>
        </select>
        """,
        "https://example.com/country",
    )
    select = analysis["elements"][0]
    invalid = {
        "type": "functional",
        "actions": [
            {"op": "select_option", "element_id": select["element_id"], "value": "United States"}
        ],
        "assertions": [
            {
                "op": "expect_selected_option",
                "element_id": select["element_id"],
                "value": "United States",
            }
        ],
    }
    rejected = Counter()
    rejection_details = []
    assert sanitize_tests(
        [invalid],
        analysis,
        ["functional"],
        rejection_reasons=rejected,
        rejection_details=rejection_details,
    ) == []
    assert rejected["unsupported_action_or_selector"] == 1
    assert rejection_details[0]["scenario_index"] == 1
    assert "Country" in rejection_details[0]["scenario"]
    assert rejection_details[0]["reason"] == "unsupported_action_or_selector"

    tests = deterministic_tests(analysis, ["functional"], depth="extended", max_tests=32)
    transition = next(test for test in tests if test["title"].startswith("Change Country"))
    assert [
        action["value"]
        for action in transition["actions"]
        if action["op"] == "select_option"
    ] == ["us", "ca"]
    assert [
        (assertion["value"], assertion["after_action_index"])
        for assertion in transition["assertions"]
        if assertion["op"] == "expect_selected_option"
    ] == [("us", 1), ("us", 2), ("ca", 3)]
    assert "Canada" in transition["description"]
    assert 'value="ca"' in transition["description"]
    assert all(
        action.get("value") != "xx"
        for test in tests
        for action in test["actions"]
        if action.get("op") == "select_option"
    )


def test_select_titles_do_not_repeat_option_text_from_nested_labels():
    analysis = parse_html(
        """
        <label>Open this select menu
          <select id="choice" name="my-select">
            <option value="">Open this select menu</option>
            <option value="one">One</option>
            <option value="two">Two</option>
          </select>
        </label>
        """,
        "https://example.com/select",
    )

    selection = next(
        test for test in deterministic_tests(analysis, ["functional"])
        if any(action.get("op") == "select_option" for action in test["actions"])
    )
    assert selection["title"].startswith("Change my-select from")
    assert selection["function_name"].startswith("test_change_my_select_from")
    assert "Open this select menu Open this select menu" not in selection["title"]
    assert [action["value"] for action in selection["actions"][1:]] == ["one", "two"]


def test_radio_scenarios_use_radio_language_and_generated_function_names():
    analysis = parse_html(
        """
        <label><input id="card" type="radio" name="payment" value="card">Card</label>
        <label><input id="cash" type="radio" name="payment" value="cash">Cash</label>
        <label><input id="agree" type="checkbox">Agree</label>
        """,
        "https://example.com/payment",
    )
    tests = deterministic_tests(analysis, ["functional"], depth="extended", max_tests=32)
    radio_test = next(test for test in tests if "radio options" in test["title"].lower())
    code = render_playwright_code(tests, analysis)

    assert "checkbox" not in radio_test["title"].lower()
    assert "radio option" in radio_test["description"].lower()
    assert radio_test["function_name"].startswith("test_select_radio_options")
    assert f"def {radio_test['function_name']}(" in code
    assert len({test["function_name"] for test in tests}) == len(tests)
    assert any(
        assertion.get("op") == "expect_unchecked"
        for assertion in radio_test["assertions"]
    )


def test_generic_password_form_is_not_login_and_skip_link_is_not_asserted_visible():
    analysis = parse_html(
        """
        <h1>Create account</h1>
        <a class="skip-link" href="#main">Skip to content</a>
        <main id="main">
          <form id="account">
            <label>Password <input type="password" name="password"></label>
            <button type="submit">Create account</button>
          </form>
        </main>
        """,
        "https://example.com/register",
    )
    tests = deterministic_tests(
        analysis,
        ["functional", "negative"],
        "extended",
        requirements={"error_indicators": ["Account rejected"]},
    )
    assert not any("login" in test["title"].lower() for test in tests)
    skip_ids = {
        element["element_id"]
        for element in analysis["elements"]
        if element.get("role") == "link"
        and "skip" in (element.get("text") or "").lower()
    }
    assert skip_ids
    assert not any(
        assertion.get("op") == "expect_visible"
        and assertion.get("element_id") in skip_ids
        for test in tests
        for assertion in test["assertions"]
    )


def test_login_form_keeps_client_side_field_checks_without_authentication_claims():
    analysis = parse_html(
        """
        <h1>Sign in</h1>
        <form>
          <label for="username">Username</label>
          <input id="username" name="username" autocomplete="username">
          <label for="password">Password</label>
          <input id="password" name="password" type="password" autocomplete="current-password">
          <button type="submit">Sign in</button>
        </form>
        """,
        "https://example.com/login",
    )
    tests = deterministic_tests(analysis, ["functional"], depth="standard", max_tests=32)
    elements = {item["html_id"]: item for item in analysis["elements"]}
    client_side_checks = [
        test
        for test in tests
        if not test["requires_configuration"]
        and any(
            action.get("op") == "fill"
            and action.get("element_id") in {
                elements["username"]["element_id"],
                elements["password"]["element_id"],
            }
            for action in test["actions"]
        )
    ]

    assert len(client_side_checks) == 2
    assert all(
        not any(action.get("op") == "click" for action in test["actions"])
        and any(assertion.get("op") == "expect_value" for assertion in test["assertions"])
        for test in client_side_checks
    )
    assert not any(
        phrase in test["expected_result"].lower()
        for test in client_side_checks
        for phrase in ("logged in", "dashboard", "authentication succeeded")
    )


def test_ollama_health_check_refuses_non_local_endpoints():
    with patch("ai_service.requests.get") as get:
        status = ai_service.check_ollama(ollama_url="http://169.254.169.254:11434")

    assert status["ollama"] is False
    assert status["model_available"] is False
    get.assert_not_called()


def test_ollama_health_check_bypasses_environment_proxies():
    with patch("ai_service.requests.get") as get:
        get.return_value.json.return_value = {"models": [{"name": "qwen3:4b"}]}
        status = ai_service.check_ollama(ollama_url="http://127.0.0.1:11434")
        assert status["model_available"] is True
        assert get.call_args.kwargs["proxies"] == {
            "http": None,
            "https": None,
        }


def test_ai_only_never_falls_back_and_rule_based_only_never_calls_ollama():
    analysis = parse_html(
        '<label><input id="choice" type="checkbox"> Choice</label>',
        "https://example.com/checkboxes",
    )
    with patch("ai_service._chat", return_value={"tests": []}) as chat:
        with patch(
            "ai_service.deterministic_tests",
            side_effect=AssertionError("fallback used"),
        ):
            try:
                generate_tests(analysis, ["functional"], mode="ai_only")
            except AIServiceError as exc:
                assert exc.code == "no_usable_ai_tests"
            else:
                raise AssertionError("AI Only should fail without accepted AI scenarios")
        assert chat.call_count == 2

    with patch("ai_service._chat", side_effect=AssertionError("Ollama called")):
        result = generate_tests(
            analysis,
            ["functional"],
            mode="rule_based_only",
        )
    assert result["generation_source"] == "rule_based_only"
    assert result["summary"]["ai_request_count"] == 0
    assert {test["origin"] for test in result["tests"]} == {"rule_based"}


def test_hybrid_skips_ai_when_static_analysis_has_no_supported_controls():
    analysis = parse_html(
        '<button type="button" onclick="addElement()">Add element</button>',
        "https://example.com/dynamic",
    )
    with patch("ai_service._chat", side_effect=AssertionError("Ollama called")):
        try:
            generate_tests(analysis, ["functional"], mode="hybrid")
        except AIServiceError as exc:
            assert exc.code == "no_usable_tests"
            assert "dynamic behavior remains untested" in exc.details["fallback_reason"]
        else:
            raise AssertionError("Unsupported JavaScript behavior must not be invented")



def test_accepted_ai_scenario_survives_a_timed_out_repair_request():
    analysis = _analysis()
    ai_candidate = _model_scenario(
        deterministic_tests(analysis, ["functional"], depth="quick")[0]
    )
    invalid_candidate = {
        "type": "functional",
        "title": "Invalid",
        "actions": [{"op": "unsupported"}],
    }
    with patch(
        "ai_service._chat",
        side_effect=[
            {"tests": [ai_candidate, invalid_candidate], "_model": "qwen3:4b"},
            AIServiceError("repair timed out", "ai_timeout"),
        ],
    ) as chat:
        result = generate_tests(analysis, ["functional"], depth="quick")

    assert chat.call_count == 2
    assert result["summary"]["accepted_ai_scenarios"] == 1
    assert result["summary"]["ollama_error"] == "repair timed out"
    assert "repair attempt" in result["summary"]["fallback_reason"]
    assert result["generation_source"] == "hybrid"
    assert "ai" in {test["origin"] for test in result["tests"]}


def test_user_requirements_are_redacted_before_the_ollama_request():
    analysis = _analysis()
    response = ai_service.requests.Response()
    response.status_code = 200
    response._content = (
        b'{"model":"qwen3:4b","prompt_eval_count":12,"eval_count":5,'
        b'"load_duration":500000000,"prompt_eval_duration":125000000,'
        b'"eval_duration":250000000,"total_duration":875000000,'
        b'"done_reason":"length","message":{"content":"{\\"tests\\": []}"}}'
    )
    with patch("ai_service.requests.post", return_value=response) as post:
        result = ai_service._chat(
            analysis,
            ["functional"],
            desired_count=3,
            covered_tests=[],
            depth="quick",
            ollama_url="http://localhost:11434",
            model="qwen3:4b",
            timeout=10,
            test_requirements="Check the profile. Password: never-send-this-secret",
        )

    request_payload = post.call_args.kwargs["json"]
    prompt = request_payload["messages"][1]["content"]
    expected_ids = [
        item["element_id"] for item in ai_service._compact_evidence(analysis)["elements"]
    ]
    assert "Check the profile" in prompt
    assert "never-send-this-secret" not in prompt
    assert request_payload["think"] is False
    assert request_payload["options"]["num_ctx"] == 2048
    assert 256 <= request_payload["options"]["num_predict"] <= 768
    assert request_payload["format"]["properties"]["tests"]["maxItems"] == 3
    action_id_schema = (
        request_payload["format"]["properties"]["tests"]["items"]["properties"]
        ["actions"]["items"]["properties"]["element_id"]
    )
    assert action_id_schema["enum"] == expected_ids
    assert result["_usage"] == {"input": 12, "output": 5}
    assert result["_truncated"] is True
    assert result["_diagnostics"]["prompt_tokens"] == 12
    assert result["_diagnostics"]["generated_tokens"] == 5
    assert result["_diagnostics"]["model_load_seconds"] == 0.5
    assert result["_diagnostics"]["prompt_eval_seconds"] == 0.125
    assert result["_diagnostics"]["inference_seconds"] == 0.25
    assert result["_diagnostics"]["completion_reason"] == "length"


def test_configured_login_outcome_runs_with_environment_guard_instead_of_unconditional_skip():
    analysis = _analysis()
    tests = deterministic_tests(
        analysis,
        ["functional"],
        "extended",
        requirements={
            "success_url": "https://example.com/dashboard",
            "success_indicator": "Welcome back",
        },
    )
    submit_test = next(
        test for test in tests
        if any(action.get("op") == "click" for action in test["actions"])
    )
    assert submit_test["requires_configuration"] is False

    code = render_playwright_code([submit_test], analysis)
    assert "import os" in code
    assert "import pytest" in code
    assert "if not qa_username or not qa_password or not qa_email:" in code
    assert 'expect(page).to_have_url("https://example.com/dashboard")' in code
    assert 'page.goto(TARGET_URL, wait_until="domcontentloaded")' in code
    assert code.index(
        'page.goto(TARGET_URL, wait_until="domcontentloaded")'
    ) < code.index(".fill(qa_username)")
    assert code.index("if not qa_username or not qa_password or not qa_email:") < code.index(
        "pytest.skip"
    )
    assert "pytest.skip('Configure a verified" not in code


def test_trusted_generated_checkbox_and_dropdown_templates_run_on_local_fixture():
    from playwright.sync_api import sync_playwright

    fixture = """
    <label><input id="first" type="checkbox"> First</label>
    <label><input id="second" type="checkbox"> Second</label>
    <label for="color">Color</label>
    <select id="color">
      <option value="red">Red</option>
      <option value="blue">Blue</option>
    </select>
    """
    analysis = parse_html(fixture, "https://fixture.invalid/controls")
    generated = deterministic_tests(analysis, ["functional"], "extended")
    selected_tests = [
        next(
            test for test in generated
            if [action.get("op") for action in test["actions"]]
            == ["goto", "check", "check", "uncheck", "uncheck"]
        ),
        next(
            test for test in generated
            if any(
                action.get("op") == "select_option"
                and action.get("value") == "blue"
                for action in test["actions"]
            )
        ),
    ]
    code = render_playwright_code(selected_tests, analysis)
    namespace = {}
    exec(compile(code, "<trusted deterministic template>", "exec"), namespace)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        page.route(
            "**/*",
            lambda route: route.fulfill(content_type="text/html", body=fixture),
        )
        for test in selected_tests:
            namespace[test["function_name"]](page)
        assert not page.locator("#first").is_checked()
        assert not page.locator("#second").is_checked()
        assert page.locator("#color").input_value() == "blue"
        browser.close()


def test_generated_link_navigation_popup_fragment_and_download_run_locally():
    from playwright.sync_api import sync_playwright

    fixture = """
    <a id="same" href="/destination">Same tab</a>
    <a id="popup" href="/popup" target="_blank">Popup</a>
    <a id="file" href="/file" download="report.txt">Download</a>
    <a id="fragment" href="#section">Section</a>
    <div id="section">Target section</div>
    """
    analysis = parse_html(fixture, "https://fixture.invalid/links")
    tests = deterministic_tests(analysis, ["functional"], "extended")
    assert len(tests) == 4
    code = render_playwright_code(tests, analysis)
    ast.parse(code)
    assert "with page.expect_popup() as popup_info:" in code
    assert "expect(popup_page).to_have_url(" in code
    assert "with page.expect_download() as download_info:" in code
    assert 'download.suggested_filename == "report.txt"' in code
    namespace = {}
    exec(compile(code, "<trusted link template>", "exec"), namespace)

    def fulfill(route):
        requested_url = route.request.url
        if requested_url.endswith("/links"):
            route.fulfill(content_type="text/html", body=fixture)
        elif requested_url.endswith("/file"):
            route.fulfill(
                body=b"fixture content",
                headers={
                    "Content-Type": "text/plain",
                    "Content-Disposition": 'attachment; filename="report.txt"',
                },
            )
        else:
            route.fulfill(content_type="text/html", body="<p>Destination</p>")

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        context = browser.new_context()
        context.route("**/*", fulfill)
        page = context.new_page()
        for test in tests:
            namespace[test["function_name"]](page)
        assert page.url == "https://fixture.invalid/links#section"
        context.close()
        browser.close()


def test_unnamed_select_and_datalist_scenarios_execute_with_verified_locators():
    from playwright.sync_api import sync_playwright

    fixture = """
    <select><option value="one">One</option><option value="two">Two</option></select>
    <input list="cities">
    <datalist id="cities"><option value="Rome"></datalist>
    """
    analysis = parse_html(fixture, "https://fixture.invalid/unnamed-select")
    assert all(element["locator"]["unique"] for element in analysis["elements"])
    tests = deterministic_tests(analysis, ["functional"], "extended")
    assert len(tests) == 2
    code = render_playwright_code(tests, analysis)
    ast.parse(code)
    namespace = {}
    exec(compile(code, "<unnamed select fixture>", "exec"), namespace)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        page.route(
            "**/*",
            lambda route: route.fulfill(content_type="text/html", body=fixture),
        )
        for test in tests:
            namespace[test["function_name"]](page)
        assert page.locator("select").input_value() == "two"
        assert page.locator('input[list="cities"]').input_value() == ""
        browser.close()


def test_unsupported_link_outcomes_are_not_generated_or_accepted():
    analysis = parse_html(
        """
        <a id="placeholder" href="#">Placeholder</a>
        <a id="missing-fragment" href="#missing">Missing section</a>
        <a id="script" href="javascript:openPage()">Script navigation</a>
        <a id="named" href="/destination" target="named-window">Named window</a>
        """,
        "https://fixture.invalid/links",
    )
    links = {
        element["html_id"]: element
        for element in analysis["elements"]
        if element.get("role") == "link"
    }

    assert deterministic_tests(analysis, ["functional"]) == []
    assert {
        link["navigation_kind"] for link in links.values()
    } == {"fragment", "script_controlled", "unknown_target"}
    script_link = links["script"]
    rejected = sanitize_tests(
        [
            {
                "type": "functional",
                "actions": [
                    {"op": "goto", "url": analysis["url"]},
                    {"op": "click", "element_id": script_link["element_id"]},
                ],
                "assertions": [
                    {
                        "op": "expect_url",
                        "value": script_link["absolute_href"],
                    }
                ],
            }
        ],
        analysis,
        ["functional"],
    )
    assert rejected == []


def test_sanitizer_deduplicates_repeated_actions_and_scenarios_across_titles():
    analysis = parse_html(
        '<label><input id="choice" type="checkbox"> Choice</label>',
        "https://example.com/checkboxes",
    )
    checkbox = analysis["elements"][0]["element_id"]
    first = {
        "id": "TC-001",
        "type": "functional",
        "title": "Check choice",
        "actions": [
            {"op": "goto"},
            {"op": "check", "element_id": checkbox},
            {"op": "check", "element_id": checkbox},
        ],
        "assertions": [
            {"op": "expect_checked", "element_id": checkbox, "after_action_index": 2},
            {"op": "expect_checked", "element_id": checkbox, "after_action_index": 3},
        ],
    }
    second = {
        **first,
        "id": "TC-099",
        "title": "A different name for the same behavior",
        "actions": first["actions"][:2],
        "assertions": first["assertions"][:1],
    }
    cleaned = sanitize_tests([first, second], analysis, ["functional"])
    assert len(cleaned) == 1
    assert [action["op"] for action in cleaned[0]["actions"]] == ["goto", "check"]
    assert len(cleaned[0]["assertions"]) == 1


def test_scenario_limit_is_counted_as_rejected_in_generation_diagnostics():
    analysis = parse_html(
        '<input id="first" type="checkbox"><input id="second" type="checkbox">',
        "https://example.com/checkboxes",
    )
    first, second = [item["element_id"] for item in analysis["elements"]]
    rejected = Counter()
    cleaned = sanitize_tests(
        [
            {
                "type": "functional",
                "title": "Check first",
                "actions": [{"op": "check", "element_id": first}],
                "assertions": [{"op": "expect_checked", "element_id": first}],
            },
            {
                "type": "functional",
                "title": "Check second",
                "actions": [{"op": "check", "element_id": second}],
                "assertions": [{"op": "expect_checked", "element_id": second}],
            },
        ],
        analysis,
        ["functional"],
        max_tests=1,
        rejection_reasons=rejected,
    )

    assert len(cleaned) == 1
    assert rejected["scenario_limit_reached"] == 1


def test_model_schema_is_compact_and_navigation_is_generated_by_python():
    schema = ai_service.TEST_SCHEMA
    assert schema["properties"]["tests"]["maxItems"] == 4
    item = schema["properties"]["tests"]["items"]
    assert item["properties"]["actions"]["maxItems"] == 4
    assert item["properties"]["assertions"]["maxItems"] == 6
    action = item["properties"]["actions"]["items"]
    assertion = item["properties"]["assertions"]["items"]

    assert item["required"] == ["type", "actions", "assertions"]
    assert set(item["properties"]) == {"type", "actions", "assertions"}
    assert "goto" not in action["properties"]["op"]["enum"]
    assert "click" not in action["properties"]["op"]["enum"]
    assert "set_file" not in action["properties"]["op"]["enum"]
    assert "description" not in item["properties"]
    assert "expected_result" not in item["properties"]
    assert "expect_file_name" not in assertion["properties"]["op"]["enum"]


def test_nonnegative_scenario_mislabeled_by_model_is_reclassified_as_functional():
    analysis = parse_html(
        '<label for="nickname">Nickname</label>'
        '<input id="nickname" type="text">',
        "https://example.com/profile",
    )
    element_id = analysis["elements"][0]["element_id"]
    scenario = {
        "type": "negative",
        "actions": [{"op": "fill", "element_id": element_id, "value": ""}],
        "assertions": [
            {"op": "expect_value", "element_id": element_id, "value": ""}
        ],
    }

    accepted = sanitize_tests(
        [scenario],
        analysis,
        ["functional", "negative"],
    )
    rejected = sanitize_tests([scenario], analysis, ["negative"])

    assert len(accepted) == 1
    assert accepted[0]["type"] == "functional"
    assert rejected == []


def test_development_logs_model_response_shape_without_echoing_values(caplog):
    import json
    import logging

    analysis = _analysis()
    response = ai_service.requests.Response()
    response.status_code = 200
    content = json.dumps(
        {
            "tests": [
                {
                    "type": "functional",
                    "title": "private-value",
                    "actions": [],
                    "assertions": [],
                }
            ]
        }
    )
    response._content = json.dumps(
        {"message": {"content": content}, "model": "qwen3:4b"}
    ).encode()

    with patch.dict("os.environ", {"FLASK_DEBUG": "1"}):
        with patch("ai_service.requests.post", return_value=response):
            with caplog.at_level(logging.DEBUG, logger="ai_service"):
                ai_service._chat(
                    analysis,
                    ["functional"],
                    desired_count=3,
                    covered_tests=[],
                    depth="standard",
                    ollama_url="http://localhost:11434",
                    model="qwen3:4b",
                    timeout=10,
                )

    assert "Ollama raw response format" in caplog.text
    assert "model_response" in caplog.text
    assert "private-value" not in caplog.text


def test_number_inputs_do_not_receive_unsupported_or_invented_negative_values():
    analysis = parse_html(
        '<input id="amount" type="number">',
        "https://example.com/number",
    )
    number_id = analysis["elements"][0]["element_id"]
    rejected = Counter()
    cleaned = sanitize_tests(
        [
            {
                "type": "functional",
                "title": "Fill number with text",
                "actions": [{"op": "fill", "element_id": number_id, "value": "abc"}],
                "assertions": [
                    {"op": "expect_value", "element_id": number_id, "value": "abc"}
                ],
            }
        ],
        analysis,
        ["functional"],
        rejection_reasons=rejected,
    )

    assert cleaned == []
    assert rejected["invalid_numeric_fill_value"] == 1
    assert deterministic_tests(
        analysis,
        ["negative"],
        depth="extended",
        max_tests=32,
    ) == []


def test_negative_numeric_scenarios_use_only_explicit_html_constraints():
    unconstrained = parse_html(
        '<input id="amount" type="number">',
        "https://example.com/number",
    )
    constrained = parse_html(
        '<input id="amount" type="number" min="1" max="9">',
        "https://example.com/number",
    )

    assert deterministic_tests(
        unconstrained,
        ["negative"],
        depth="extended",
        max_tests=32,
    ) == []
    negative = deterministic_tests(
        constrained,
        ["negative"],
        depth="extended",
        max_tests=32,
    )
    assert negative
    values = {
        action.get("value")
        for test in negative
        for action in test["actions"]
        if action.get("element_id") == constrained["elements"][0]["element_id"]
    }
    assert values == {"0", "10"}


def test_number_inputs_generate_valid_keyboard_and_evidence_based_clear_tests():
    from playwright.sync_api import sync_playwright

    fixture = '<label for="amount">Amount</label><input id="amount" type="number" min="1" max="9" step="2">'
    analysis = parse_html(fixture, "https://fixture.invalid/number")
    tests = deterministic_tests(
        analysis,
        ["functional"],
        depth="extended",
        max_tests=32,
    )
    clear_test = next(
        test for test in tests
        if test["title"] == "Exercise numeric values and clear Amount"
    )
    assert clear_test["type"] == "functional"
    assert [
        action.get("value")
        for action in clear_test["actions"]
        if action.get("op") == "type"
    ] == ["1"]
    assert [
        action.get("value")
        for action in clear_test["actions"]
        if action.get("op") == "fill"
    ] == ["1", ""]
    assert any(
        assertion.get("op") == "expect_html5_valid"
        for assertion in clear_test["assertions"]
    )

    code = render_playwright_code([clear_test], analysis)
    namespace = {}
    exec(compile(code, "<trusted number template>", "exec"), namespace)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        page.route("**/*", lambda route: route.fulfill(content_type="text/html", body=fixture))
        namespace[clear_test["function_name"]](page)
        assert page.locator("#amount").input_value() == ""
        assert page.locator("#amount").evaluate("(input) => input.validity.valid")
        browser.close()


def test_unnamed_checkbox_and_numeric_input_use_unique_css_locators_in_browser():
    from playwright.sync_api import sync_playwright

    fixture = """
    <input type="checkbox"> Unassociated checkbox text
    <input type="number" min="-2" max="2" step="0.5">
    """
    analysis = parse_html(fixture, "https://fixture.invalid/unnamed-controls")
    checkbox, number = analysis["elements"]
    assert checkbox["label"] == ""
    assert checkbox["locator"]["unique"] is True
    assert number["locator"]["unique"] is True

    tests = deterministic_tests(
        analysis,
        ["functional"],
        depth="extended",
        max_tests=16,
    )
    checkbox_test = next(
        test for test in tests
        if any(action.get("element_id") == checkbox["element_id"] for action in test["actions"])
    )
    number_test = next(
        test for test in tests
        if any(action.get("element_id") == number["element_id"] for action in test["actions"])
    )
    number_values = [
        action["value"]
        for action in number_test["actions"]
        if action.get("op") == "fill" and action.get("value")
    ]
    assert any(value.startswith("-") for value in number_values)
    assert any("." in value for value in number_values)

    code = render_playwright_code([checkbox_test, number_test], analysis)
    ast.parse(code)
    namespace = {}
    exec(compile(code, "<unnamed control fixture>", "exec"), namespace)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        page.route(
            "**/*",
            lambda route: route.fulfill(content_type="text/html", body=fixture),
        )
        namespace[checkbox_test["function_name"]](page)
        assert not page.locator('input[type="checkbox"]').is_checked()
        namespace[number_test["function_name"]](page)
        assert page.locator('input[type="number"]').input_value() == ""
        browser.close()


def test_multi_select_scenario_exercises_all_enabled_options_in_browser():
    from playwright.sync_api import sync_playwright

    fixture = """
    <label for="choices">Choices</label>
    <select id="choices" multiple>
      <option value="alpha">Alpha</option>
      <option value="disabled" disabled>Disabled</option>
      <option value="beta">Beta</option>
      <option value="gamma">Gamma</option>
    </select>
    """
    analysis = parse_html(fixture, "https://fixture.invalid/multi-select")
    tests = deterministic_tests(
        analysis,
        ["functional"],
        depth="extended",
        max_tests=16,
    )
    test = next(
        test for test in tests
        if any(action.get("op") == "select_options" for action in test["actions"])
    )
    action = next(action for action in test["actions"] if action.get("op") == "select_options")
    assert action["values"] == ["alpha", "beta", "gamma"]
    code = render_playwright_code([test], analysis)
    ast.parse(code)
    namespace = {}
    exec(compile(code, "<multi-select fixture>", "exec"), namespace)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        page.route(
            "**/*",
            lambda route: route.fulfill(content_type="text/html", body=fixture),
        )
        namespace[test["function_name"]](page)
        selected = page.locator("#choices").evaluate(
            "(select) => Array.from(select.selectedOptions, option => option.value)"
        )
        assert selected == ["alpha", "beta", "gamma"]
        browser.close()


def test_required_number_clear_is_negative_and_constrained_date_value_is_iso_valid():
    analysis = parse_html(
        """
        <form>
          <label for="amount">Amount</label>
          <input id="amount" type="number" required>
          <label for="arrival">Arrival</label>
          <input id="arrival" type="date" min="2025-03-03" max="2025-03-20" step="3">
        </form>
        """,
        "https://example.com/typed-inputs",
    )
    tests = deterministic_tests(
        analysis,
        ["functional", "negative"],
        depth="extended",
        max_tests=32,
    )
    number_clear = next(
        test for test in tests
        if test["title"] == "Reject empty value for Amount"
    )
    date_id = next(
        item["element_id"]
        for item in analysis["elements"]
        if item.get("html_id") == "arrival"
    )
    date_test = next(
        test for test in tests
        if test["type"] == "functional"
        and any(
            action.get("element_id") == date_id and action.get("value")
            for action in test["actions"]
        )
    )
    date_value = next(
        action["value"]
        for action in date_test["actions"]
        if action.get("element_id") == date_id and action.get("value")
    )

    assert number_clear["type"] == "negative"
    assert any(
        assertion.get("op") == "expect_html5_invalid"
        for assertion in number_clear["assertions"]
    )
    assert date_value == "2025-03-03"
    assert ai_service._parse_html_date_value(date_value) is not None
    assert (date.fromisoformat(date_value) - date.fromisoformat("2025-03-03")).days % 3 == 0
    date_step_negative = next(
        test
        for test in tests
        if test["type"] == "negative"
        and any(
            action.get("element_id") == date_id
            and action.get("value") == "2025-03-04"
            for action in test["actions"]
        )
    )
    assert any(
        assertion.get("op") == "expect_html5_invalid"
        for assertion in date_step_negative["assertions"]
    )

    date_id = next(item["element_id"] for item in analysis["elements"] if item.get("html_id") == "arrival")
    malformed = {
        "type": "functional",
        "actions": [{"op": "fill", "element_id": date_id, "value": "03/03/2025"}],
        "assertions": [{"op": "expect_value", "element_id": date_id, "value": "03/03/2025"}],
    }
    rejected = Counter()
    assert sanitize_tests(
        [malformed],
        analysis,
        ["functional"],
        rejection_reasons=rejected,
    ) == []
    assert rejected["invalid_date_fill_value"] == 1


def test_unsupported_specialized_inputs_never_receive_generic_sample_text():
    analysis = parse_html(
        """
        <input id="date" type="date">
        <input id="time" type="time">
        <input id="datetime" type="datetime-local">
        <input id="month" type="month">
        <input id="week" type="week">
        <input id="url" type="url">
        """,
        "https://example.com/specialized",
    )
    tests = deterministic_tests(analysis, ["functional"], depth="extended", max_tests=32)
    type_by_id = {item["element_id"]: item["type"] for item in analysis["elements"]}
    fills = [
        action
        for test in tests
        for action in test["actions"]
        if action.get("op") in {"fill", "type"}
    ]

    assert fills
    assert all(action.get("value") != "sample_input" for action in fills)
    assert {
        type_by_id[action["element_id"]]
        for action in fills
    } == {"date"}
    assert all(
        action["value"] == ""
        or re.fullmatch(r"\d{4}-\d{2}-\d{2}", action["value"])
        for action in fills
    )


def test_uncheck_both_checkboxes_establishes_both_checked_states_first():
    analysis = parse_html(
        """
        <input id="first" type="checkbox">
        <input id="second" type="checkbox">
        """,
        "https://example.com/checkboxes",
    )
    tests = deterministic_tests(analysis, ["functional"], depth="extended", max_tests=32)
    test = next(item for item in tests if item["title"] == "Uncheck both checkboxes")
    first, second = [item["element_id"] for item in analysis["elements"]]

    assert [action.get("op") for action in test["actions"]] == [
        "goto",
        "check",
        "check",
        "uncheck",
        "uncheck",
    ]
    assert [
        (assertion["op"], assertion["element_id"], assertion["after_action_index"])
        for assertion in test["assertions"]
    ] == [
        ("expect_checked", first, 2),
        ("expect_checked", second, 3),
        ("expect_unchecked", first, 4),
        ("expect_unchecked", second, 5),
    ]


def test_unnamed_checkbox_group_keeps_primary_controls_and_skips_image_only_navigation():
    analysis = parse_html(
        """
        <nav><a href="https://github.com"><img src="fork.svg" alt="Fork me on GitHub"></a></nav>
        <main><form><input type="checkbox"><input type="checkbox"></form></main>
        """,
        "https://example.test/checkboxes",
    )
    checkboxes = [item for item in analysis["elements"] if item["role"] == "checkbox"]
    assert [item["locator"]["unique"] for item in checkboxes] == [True, True]
    assert checkboxes[0]["locator"]["css"] != checkboxes[1]["locator"]["css"]

    tests = deterministic_tests(analysis, ["functional"], depth="comprehensive", max_tests=96)
    checkbox_ids = {item["element_id"] for item in checkboxes}
    covered = {
        action["element_id"]
        for test in tests
        for action in test["actions"]
        if action.get("element_id") in checkbox_ids
    }
    assert covered == checkbox_ids
    assert not any(
        action.get("op") == "click"
        and analysis["elements"][0]["element_id"] == action.get("element_id")
        for test in tests
        for action in test["actions"]
    )


def test_native_constraints_are_generated_without_form_membership():
    analysis = parse_html(
        """
        <input id="email" type="email" required>
        <input id="url" type="url">
        <input id="number" type="number" min="1" max="5" step="2">
        <input id="code" pattern="[A-Z]{3}" minlength="3">
        """,
        "https://example.test/inputs",
    )
    tests = deterministic_tests(
        analysis,
        ["functional", "negative"],
        depth="comprehensive",
        max_tests=96,
    )
    invalid_values = {
        action.get("value")
        for test in tests
        if test["type"] == "negative"
        for action in test["actions"]
        if action.get("op") == "fill"
    }
    assert {"", "not-an-email", "not-a-url", "0", "6"}.issubset(invalid_values)
    assert any(
        test["type"] == "functional"
        and any(action.get("value") == "" for action in test["actions"])
        for test in tests
    )


def test_invalid_ai_email_requires_invalidity_assertion():
    analysis = parse_html(
        '<label for="email">Email</label><input id="email" type="email">',
        "https://example.test/email",
    )
    email_id = analysis["elements"][0]["element_id"]
    accepted = sanitize_tests(
        [
            {
                "type": "functional",
                "actions": [
                    {"op": "goto", "url": analysis["url"]},
                    {"op": "fill", "element_id": email_id, "value": "invalid-email"},
                ],
                "assertions": [
                    {"op": "expect_value", "element_id": email_id, "value": "invalid-email"}
                ],
            }
        ],
        analysis,
        ["functional", "negative"],
    )
    assert accepted == []


def test_sanitizer_remaps_assertion_stage_when_it_establishes_checkbox_precondition():
    analysis = parse_html(
        '<input id="choice" type="checkbox">',
        "https://example.com/checkboxes",
    )
    checkbox_id = analysis["elements"][0]["element_id"]
    cleaned = sanitize_tests(
        [
            {
                "type": "functional",
                "title": "Uncheck choice",
                "actions": [{"op": "uncheck", "element_id": checkbox_id}],
                "assertions": [
                    {
                        "op": "expect_unchecked",
                        "element_id": checkbox_id,
                        "after_action_index": 1,
                    }
                ],
            }
        ],
        analysis,
        ["functional"],
    )

    assert len(cleaned) == 1
    assert [action["op"] for action in cleaned[0]["actions"]] == [
        "goto",
        "check",
        "uncheck",
    ]
    assert [
        (assertion["op"], assertion["after_action_index"])
        for assertion in cleaned[0]["assertions"]
    ] == [("expect_checked", 2), ("expect_unchecked", 3)]


def test_unconfigured_login_template_keeps_field_checks_and_defers_submission():
    analysis = _analysis()
    username = next(item for item in analysis["elements"] if item.get("name") == "username")
    password = next(item for item in analysis["elements"] if item.get("role") == "password")
    submit = next(item for item in analysis["elements"] if item.get("role") == "button")
    scenario = {
        "type": "functional",
        "title": "Submit login",
        "actions": [
            {"op": "fill", "element_id": username["element_id"], "value": "QA_USERNAME"},
            {"op": "fill", "element_id": password["element_id"], "value": "QA_PASSWORD"},
            {"op": "click", "element_id": submit["element_id"]},
        ],
        "assertions": [
            {
                "op": "expect_value",
                "element_id": username["element_id"],
                "value": "QA_USERNAME",
                "after_action_index": 1,
            },
            {
                "op": "expect_value",
                "element_id": password["element_id"],
                "value": "QA_PASSWORD",
                "after_action_index": 2,
            },
        ],
    }
    cleaned = sanitize_tests([scenario], analysis, ["functional"])
    assert len(cleaned) == 1
    assert cleaned[0]["requires_configuration"] is True
    assert "Manual configuration required before submission" in cleaned[0]["steps"][-1]
    code = render_playwright_code(cleaned, analysis)

    navigation = 'page.goto(TARGET_URL, wait_until="domcontentloaded")'
    assert navigation in code
    assert code.index(navigation) < code.index(".fill(qa_username)")
    assert code.index(".fill(qa_password)") < code.index(
        "Post-submit destination or server response"
    )
    assert ".click()" not in code
    assert "Verify" in cleaned[0]["expected_result"]


def test_password_input_only_scenario_uses_synthetic_value_without_credentials():
    analysis = _analysis()
    password = next(item for item in analysis["elements"] if item.get("role") == "password")
    cleaned = sanitize_tests(
        [
            {
                "type": "functional",
                "title": "Verify password field",
                "actions": [
                    {
                        "op": "fill",
                        "element_id": password["element_id"],
                        "value": "model-generated-password",
                    }
                ],
                "assertions": [
                    {
                        "op": "expect_value",
                        "element_id": password["element_id"],
                        "value": "model-generated-password",
                    }
                ],
            }
        ],
        analysis,
        ["functional"],
    )

    assert len(cleaned) == 1
    assert cleaned[0]["actions"][1]["value"] == "QA_TEST_PASSWORD"
    assert cleaned[0]["assertions"][0]["value"] == "QA_TEST_PASSWORD"
    code = render_playwright_code(cleaned, analysis)
    assert "import os" not in code
    assert "model-generated-password" not in code
    assert "QA_TEST_PASSWORD" in code


def test_generic_password_form_is_not_classified_as_login_or_submitted():
    analysis = parse_html(
        """
        <h1>Create account</h1>
        <form>
          <label>New password <input id="new-password" name="password"
            type="password" autocomplete="new-password"></label>
          <button type="submit">Create account</button>
        </form>
        """,
        "https://example.com/register",
    )
    form = analysis["forms"][0]

    assert ai_service._is_login_form(form) is False
    tests = deterministic_tests(analysis, ["functional"], "extended", max_tests=32)
    assert not any(action["op"] == "click" for test in tests for action in test["actions"])
    password_test = next(
        test for test in tests
        if any(action.get("element_id") == analysis["elements"][0]["element_id"] for action in test["actions"])
    )
    assert "QA_TEST_PASSWORD" in str(password_test["test_data"])
    code = render_playwright_code(tests, analysis)
    assert "import os" not in code
    assert "pytest.skip" not in code


def test_dynamic_standalone_button_is_not_misclassified_as_form_submission():
    analysis = parse_html(
        '<button id="add" onclick="addElement()">Add Element</button>',
        "https://example.com/add",
    )
    button_id = analysis["elements"][0]["element_id"]
    rejected = Counter()
    cleaned = sanitize_tests(
        [
            {
                "type": "functional",
                "title": "Add element",
                "actions": [{"op": "click", "element_id": button_id}],
                "assertions": [
                    {"op": "expect_attached", "element_id": button_id}
                ],
            }
        ],
        analysis,
        ["functional"],
        rejection_reasons=rejected,
    )

    assert cleaned == []
    assert rejected["unverified_dynamic_button_behavior"] == 1
    fallback = deterministic_tests(analysis, ["negative"], max_tests=32)
    assert fallback == []


def test_hidden_skip_link_is_not_asserted_visible_from_static_markup():
    analysis = parse_html(
        """
        <a class="skip" href="#main">Skip to content</a>
        <main id="main">
          <label for="name">Name</label><input id="name" type="text">
        </main>
        """,
        "https://example.com/content",
    )
    skip = next(item for item in analysis["elements"] if item.get("text") == "Skip to content")
    tests = deterministic_tests(analysis, ["functional"], max_tests=32)

    assert not any(
        assertion.get("element_id") == skip["element_id"]
        and assertion.get("op") == "expect_visible"
        for test in tests
        for assertion in test["assertions"]
    )
    assert skip["element_id"] not in str(ai_service._compact_evidence(analysis))


def test_unconstrained_form_without_expected_outcome_has_no_submission_placeholder():
    analysis = _analysis()
    tests = deterministic_tests(analysis, ["functional"], "extended", max_tests=32)

    assert not any(action["op"] == "click" for test in tests for action in test["actions"])
    assert not any(test["requires_configuration"] for test in tests)
    code = render_playwright_code(tests, analysis)
    assert "pytest.skip" not in code
    assert "import pytest" not in code


def test_generation_adapts_to_distinct_input_coverage_instead_of_fixed_eight():
    fields = "".join(
        f'<label for="field-{index}">Field {index}</label>'
        f'<input id="field-{index}" type="text">'
        for index in range(10)
    )
    analysis = parse_html(fields, "https://example.com/many-fields")
    with patch("ai_service._chat", return_value={"tests": []}):
        result = generate_tests(analysis, ["functional"], mode="hybrid")

    assert result["summary"]["target_max"] == 10
    assert len(result["tests"]) == 10
    assert len({test["title"] for test in result["tests"]}) == 10
    assert {test["origin"] for test in result["tests"]} == {"rule_based_fallback"}


def test_diverse_controls_are_prioritized_before_repeated_checkbox_variations():
    checkboxes = "".join(
        f'<input id="choice-{index}" type="checkbox">'
        for index in range(8)
    )
    analysis = parse_html(
        f"""
        {checkboxes}
        <input id="amount" type="number" min="1" max="10">
        <select id="color">
          <option value="red" selected>Red</option>
          <option value="blue">Blue</option>
        </select>
        """,
        "https://example.com/controls",
    )
    tests = deterministic_tests(
        analysis,
        ["functional"],
        "standard",
        max_tests=8,
    )

    assert any(
        action.get("element_id") == "el_009" and action.get("op") == "fill"
        for test in tests
        for action in test["actions"]
    )
    assert any(
        action.get("op") == "select_option"
        for test in tests
        for action in test["actions"]
    )
    assert any(
        any(action.get("op") in {"check", "uncheck"} for action in test["actions"])
        and any(assertion.get("op") == "expect_checked" for assertion in test["assertions"])
        for test in tests
    )
    assert len({test["title"] for test in tests}) == len(tests)


def test_generated_input_types_and_file_selection_run_on_local_fixture():
    from playwright.sync_api import sync_playwright

    fixture = """
    <label for="text">Text</label><input id="text" type="text">
    <label for="area">Textarea</label><textarea id="area"></textarea>
    <label for="range">Range</label>
    <input id="range" type="range" min="1" max="9" step="2">
    <label for="date">Date</label><input id="date" type="date">
    <label for="color">Color</label><input id="color" type="color">
    <label for="file">File</label><input id="file" type="file">
    <label for="suggested">Suggested</label>
    <input id="suggested" list="suggestions">
    <datalist id="suggestions"><option value="Alpha"></datalist>
    """
    analysis = parse_html(fixture, "https://fixture.invalid/inputs")
    tests = deterministic_tests(
        analysis,
        ["functional"],
        "extended",
        max_tests=32,
    )
    chosen = [
        next(
            test for test in tests
            if any(
                action.get("element_id") == element["element_id"]
                and action.get("op") in {"fill", "set_file"}
                for action in test["actions"]
            )
        )
        for element in analysis["elements"]
        if element.get("html_id") in {"text", "area", "range", "date", "color", "file", "suggested"}
    ]
    code = render_playwright_code(chosen, analysis)
    ast.parse(code)
    assert ".files[0].name" in code
    assert "fakepath" not in code
    namespace = {}
    exec(compile(code, "<trusted deterministic input template>", "exec"), namespace)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        page.route(
            "**/*",
            lambda route: route.fulfill(content_type="text/html", body=fixture),
        )
        catalog = {item["element_id"]: item for item in analysis["elements"]}
        for test in chosen:
            namespace[test["function_name"]](page)
            action = next(
                action
                for action in reversed(test["actions"])
                if action.get("op") in {"fill", "set_file"}
            )
            element = catalog[action["element_id"]]
            if action["op"] == "set_file":
                actual_name = page.locator(element["locator"]["css"]).evaluate(
                    "(input) => input.files[0] ? input.files[0].name : null"
                )
                assert actual_name == action["value"]
            else:
                value = page.locator(element["locator"]["css"]).input_value()
                assert value == action["value"]
        browser.close()
