from unittest.mock import MagicMock, patch
from pathlib import Path

import pytest
import requests

from tests.conftest import SAMPLE_HTML
from website_analyzer import (
    WebsiteAnalyzerError,
    _PinnedIPAdapter,
    _assert_public_host,
    _assert_safe_url,
    _resolve_public_host,
    analyze_website,
    parse_html,
)


def test_parse_html_extracts_forms_and_selectors():
    data = parse_html(SAMPLE_HTML, "https://example.com/login")
    assert data["title"] == "Login Lab"
    assert data["forms"]
    names = {field["name"] for field in data["forms"][0]["inputs"]}
    assert {"username", "password", "email"} <= names
    assert "#username" in data["selectors"]
    assert any(link["text"] == "About" for link in data["links"])
    required = [field for field in data["forms"][0]["inputs"] if field["name"] == "username"][0]
    assert required["validation"]["required"] is True
    email = [field for field in data["forms"][0]["inputs"] if field["name"] == "email"][0]
    assert email["validation"]["type"] == "email"


def test_link_navigation_metadata_preserves_attributes_and_normalizes_root_urls():
    analysis = parse_html(
        """
        <a id="root" href="https://other.example">Root</a>
        <a id="popup" href="/popup" target="_blank">Popup</a>
        <a id="download" href="/file" download="report.txt">Download</a>
        <a id="remote-download" href="https://other.example/file" download>Remote</a>
        <a id="fragment" href="#target">Fragment</a>
        <div id="target"></div>
        <a id="script" href="javascript:openPage()">Script</a>
        """,
        "https://example.com/page",
    )
    links = {item["html_id"]: item for item in analysis["elements"]}

    assert links["root"]["absolute_href"] == "https://other.example/"
    assert links["root"]["navigation_kind"] == "external"
    assert links["popup"]["target"] == "_blank"
    assert links["popup"]["navigation_kind"] == "new_context"
    assert links["download"]["download"] == "report.txt"
    assert links["download"]["navigation_kind"] == "download"
    assert links["remote-download"]["navigation_kind"] == "unknown_download"
    assert links["fragment"]["fragment_target_exists"] is True
    assert links["fragment"]["navigation_kind"] == "fragment"
    assert links["script"]["navigation_kind"] == "script_controlled"


def test_fragment_controls_get_reliable_structural_and_datalist_locators():
    analysis = parse_html(
        """
        <select><option value="one">One</option><option value="two">Two</option></select>
        <input list="cities">
        <datalist id="cities"><option value="Rome"></datalist>
        """,
        "https://example.com/controls",
    )
    select, datalist_input = analysis["elements"]

    assert select["locator"]["unique"] is True
    assert select["locator"]["css"] == "select"
    assert datalist_input["locator"]["unique"] is True
    assert datalist_input["locator"]["css"] == 'input[list="cities"]'
    assert datalist_input["datalist_options"] == ["Rome"]


def test_static_visibility_distinguishes_hidden_evidence_from_unknown_runtime_state():
    analysis = parse_html(
        """
        <style>#css-hidden { display: none; }</style>
        <div hidden><input id="hidden-parent" type="text"></div>
        <input id="attribute-hidden" type="text" hidden>
        <input id="inline-hidden" type="text" style="visibility:hidden">
        <input id="css-hidden" type="text">
        <input id="unknown" type="text">
        <input id="explicit-visible" type="text"
               style="display:block!important;visibility:visible!important">
        """,
        "https://example.com/visibility",
    )
    controls = {item["html_id"]: item for item in analysis["elements"]}

    for element_id in (
        "hidden-parent",
        "attribute-hidden",
        "inline-hidden",
        "css-hidden",
    ):
        assert controls[element_id]["accessibility"]["initial_state"] == "initially_hidden"
    assert controls["unknown"]["accessibility"]["initial_state"] == "unknown"
    assert (
        controls["explicit-visible"]["accessibility"]["initial_state"]
        == "predicted_visible"
    )
    assert "runtime changes remain possible" in " ".join(
        controls["explicit-visible"]["accessibility"]["evidence"]
    )
    assert "runtime" in analysis["visibility_limitations"].lower()


def test_external_and_responsive_styles_remain_unknown_without_browser_analysis():
    fixture_dir = Path(__file__).parent / "fixtures"
    for filename, element_id in (
        ("visibility_external_styles.html", "externally-hidden"),
        ("visibility_responsive.html", "responsive-control"),
    ):
        analysis = parse_html(
            (fixture_dir / filename).read_text(encoding="utf-8"),
            "https://example.com/visibility",
        )
        element = next(
            item for item in analysis["elements"]
            if item.get("html_id") == element_id
        )
        assert element["accessibility"]["initial_state"] == "unknown"


def test_accessible_names_exclude_unassociated_text_icons_and_descriptions():
    analysis = parse_html(
        """
        <label for="agree">
          <span class="icon" aria-hidden="true">decorative star</span> Agree
          <span class="views">520</span>
        </label>
        <input id="agree" type="checkbox">
        <input id="unnamed" type="checkbox"> Unassociated nearby text
        <span id="hint">Use a short identifier</span>
        <input id="described" aria-describedby="hint">
        """,
        "https://example.com/accessible-names",
    )
    elements = {item.get("html_id"): item for item in analysis["elements"]}

    assert elements["agree"]["accessible_name"] == "Agree"
    assert elements["agree"]["label"] == "Agree"
    assert elements["unnamed"]["accessible_name"] == ""
    assert elements["unnamed"]["label"] == ""
    assert elements["described"]["accessible_name"] == ""
    assert elements["described"]["description"] == "Use a short identifier"


def test_long_unicode_accessible_name_and_unique_unnamed_numeric_locator_are_preserved():
    long_label = "Перевірка введення " + ("докладна назва " * 12)
    analysis = parse_html(
        f"""
        <label for="long-name">{long_label}</label>
        <input id="long-name" type="text">
        <input type="number">
        """,
        "https://example.com/controls",
    )
    named, numeric = analysis["elements"]

    assert named["accessible_name"] == long_label.strip()
    assert named["locator"]["unique"] is True
    assert numeric["locator"]["unique"] is True
    assert numeric["locator"]["css"] == 'input[type="number"]'


def test_repeated_hrefs_use_stable_container_scopes_when_available():
    analysis = parse_html(
        """
        <section id="first-card"><a href="/detail">First item</a></section>
        <section id="second-card"><a href="/detail">Second item</a></section>
        """,
        "https://example.com/cards",
    )
    first, second = analysis["links"]

    assert first["locator"]["unique"] is True
    assert second["locator"]["unique"] is True
    assert first["locator"]["css"] == '#first-card a[href="/detail"]'
    assert second["locator"]["css"] == '#second-card a[href="/detail"]'


def test_parse_html_records_file_datalist_and_handler_names_without_script_code():
    analysis = parse_html(
        """
        <label for="suggested">Suggested</label>
        <input id="suggested" list="suggestions">
        <datalist id="suggestions"><option value="Alpha"></datalist>
        <label for="upload">Upload</label>
        <input id="upload" type="file" accept=".txt">
        <button id="dynamic" onclick="submitOrder()">Add</button>
        """,
        "https://example.com/controls",
    )
    controls = {item["html_id"]: item for item in analysis["elements"]}

    assert controls["suggested"]["datalist_options"] == ["Alpha"]
    assert controls["upload"]["role"] == "file"
    assert controls["upload"]["accept"] == ".txt"
    assert controls["dynamic"]["event_handlers"] == ["click"]
    assert "submitOrder()" not in str(analysis)


def test_select_option_metadata_preserves_values_labels_and_optgroup_disabled_state():
    analysis = parse_html(
        """
        <select id="country">
          <option value="us">United States</option>
          <optgroup label="Unavailable" disabled>
            <option value="xx">Exampleland</option>
          </optgroup>
        </select>
        <input id="choice" type="radio" name="method">
        <input id="agree" type="checkbox">
        """,
        "https://example.com/controls",
    )
    controls = {item["html_id"]: item for item in analysis["elements"]}

    assert controls["country"]["options"] == [
        {
            "value": "us",
            "text": "United States",
            "selected": True,
            "disabled": False,
        },
        {
            "value": "xx",
            "text": "Exampleland",
            "selected": False,
            "disabled": True,
        },
    ]
    assert controls["choice"]["role"] == "radio"
    assert controls["agree"]["role"] == "checkbox"


@pytest.mark.parametrize(
    "url",
    [
        "not-a-url",
        "ftp://example.com",
        "file:///etc/passwd",
        "http://localhost/secret",
        "http://127.0.0.1/",
        "http://[::1]/",
        "http://192.168.1.10/",
        "http://10.0.0.5/",
        "http://169.254.169.254/latest/meta-data",
        "https://user:pass@example.com/",
    ],
)
def test_blocked_or_invalid_urls(url):
    with pytest.raises(WebsiteAnalyzerError) as exc:
        analyze_website(url)
    assert exc.value.code in {"invalid_url", "unsafe_url"}


def test_dns_rebinding_to_loopback_is_blocked():
    loopback = [(None, None, None, None, ("127.0.0.1", 80))]
    with patch("website_analyzer.socket.getaddrinfo", return_value=loopback):
        with pytest.raises(WebsiteAnalyzerError) as exc:
            analyze_website("https://public.example")
        assert exc.value.code == "unsafe_url"


@pytest.mark.parametrize(
    "url",
    [
        "http://2130706433/",
        "http://0177.0.0.1/",
        "http://0x7f000001/",
    ],
)
def test_alternative_ipv4_notations_are_checked_after_resolution(url):
    loopback = [(None, None, None, None, ("127.0.0.1", 80))]
    with patch("website_analyzer.socket.getaddrinfo", return_value=loopback):
        with pytest.raises(WebsiteAnalyzerError) as exc:
            _assert_safe_url(url)
    assert exc.value.code == "unsafe_url"


def test_dns_rebinding_cannot_change_the_pinned_transport_destination():
    public = [(None, None, None, None, ("93.184.216.34", 443))]
    changed = [(None, None, None, None, ("127.0.0.1", 443))]
    with patch(
        "website_analyzer.socket.getaddrinfo",
        side_effect=[public, changed],
    ) as resolver:
        addresses = _resolve_public_host("public.example")
        adapter = _PinnedIPAdapter("https", "public.example", 443, addresses[0])
        request = requests.Request("GET", "https://public.example/path").prepare()
        pool = adapter.get_connection_with_tls_context(request, True)
        connection = pool._new_conn()
        with patch(
            "website_analyzer.create_connection",
            return_value=MagicMock(),
        ) as connect:
            connection._new_conn()

    assert resolver.call_count == 1
    assert connect.call_args.args[0] == ("93.184.216.34", 443)
    assert connection.host == "public.example"
    pool.close()


def test_pinned_adapter_rejects_environment_proxy():
    adapter = _PinnedIPAdapter("https", "public.example", 443, "93.184.216.34")
    request = requests.Request("GET", "https://public.example/").prepare()
    with pytest.raises(requests.exceptions.InvalidProxyURL):
        adapter.get_connection_with_tls_context(
            request,
            True,
            proxies={"https": "http://127.0.0.1:8080"},
        )


@pytest.mark.parametrize(
    "address",
    [
        "64:ff9b::2347:b14f",
        "64:ff9b::5db8:d822",
        "::ffff:5db8:d822",
    ],
)
def test_public_nat64_and_ipv4_mapped_addresses_are_allowed(address):
    with patch(
        "website_analyzer.socket.getaddrinfo",
        return_value=[(None, None, None, None, (address, 443))],
    ):
        _assert_public_host("public.example")


@pytest.mark.parametrize(
    "address",
    [
        "64:ff9b::a00:1",
        "64:ff9b::7f00:1",
        "64:ff9b::a9fe:a9fe",
        "64:ff9b::e000:1",
        "64:ff9b::f000:1",
        "::ffff:0a00:1",
        "2002:a00:1::",
        "2002:7f00:1::",
        "2001:0:4136:e378:8000:0:80ff:fffe",
    ],
)
def test_nat64_and_mapped_addresses_with_non_public_destinations_are_blocked(address):
    with patch(
        "website_analyzer.socket.getaddrinfo",
        return_value=[(None, None, None, None, (address, 443))],
    ):
        with pytest.raises(WebsiteAnalyzerError) as exc:
            _assert_public_host("public.example")
        assert exc.value.code == "unsafe_url"


def test_redirect_to_private_host_is_blocked():
    public_ip = [(None, None, None, None, ("93.184.216.34", 80))]
    redirect = MagicMock()
    redirect.status_code = 302
    redirect.headers = {"Location": "http://127.0.0.1/admin"}
    redirect.close = MagicMock()

    with patch("website_analyzer.socket.getaddrinfo", return_value=public_ip):
        with patch(
            "website_analyzer.requests.Session.get", return_value=redirect
        ) as get:
            with pytest.raises(WebsiteAnalyzerError) as exc:
                analyze_website("https://example.com")
            assert exc.value.code == "unsafe_url"
            get.assert_called_once()
