"""Fetch a public web page and extract compact, structured UI evidence."""

from __future__ import annotations

import ipaddress
import re
import socket
from typing import Any
from urllib.parse import urljoin, urlparse, urlunparse

import requests
from requests.adapters import HTTPAdapter
from urllib3.connection import HTTPConnection, HTTPSConnection
from urllib3.connectionpool import HTTPConnectionPool, HTTPSConnectionPool
from urllib3.exceptions import ConnectTimeoutError, NameResolutionError, NewConnectionError
from urllib3.util.connection import create_connection
from bs4 import BeautifulSoup, NavigableString, Tag

MAX_HTML_BYTES = 2 * 1024 * 1024
MAX_URL_LENGTH = 2048
MAX_REDIRECTS = 5
REQUEST_TIMEOUT = 10
MAX_LINKS = 25
MAX_ELEMENTS = 80
MAX_VISIBLE_TEXT = 40
MAX_TEXT_LEN = 160
MAX_OPTIONS = 20

BLOCKED_HOST_SUFFIXES = (
    ".localhost",
    ".local",
    ".internal",
    ".intranet",
    ".lan",
    ".home",
    ".corp",
)
BLOCKED_HOSTS = {
    "localhost",
    "localhost.localdomain",
    "metadata.google.internal",
    "metadata",
}
WELL_KNOWN_NAT64_PREFIX = ipaddress.IPv6Network("64:ff9b::/96")
SKIP_INPUT_TYPES = {"hidden", "image", "reset"}


class WebsiteAnalyzerError(Exception):
    def __init__(self, message: str, code: str = "analyze_error") -> None:
        super().__init__(message)
        self.code = code


class _PinnedConnectionMixin:
    def __init__(self, *args: Any, _pinned_ip: str, **kwargs: Any) -> None:
        self._pinned_ip = _pinned_ip
        super().__init__(*args, **kwargs)

    def _new_conn(self) -> socket.socket:
        try:
            sock = create_connection(
                (self._pinned_ip, self.port),
                self.timeout,
                source_address=self.source_address,
                socket_options=self.socket_options,
            )
        except socket.gaierror as exc:
            raise NameResolutionError(self.host, self, exc) from exc
        except socket.timeout as exc:
            raise ConnectTimeoutError(
                self,
                f"Connection to {self.host} timed out. (connect timeout={self.timeout})",
            ) from exc
        except OSError as exc:
            raise NewConnectionError(
                self, f"Failed to establish a connection: {exc}"
            ) from exc
        return sock


class _PinnedHTTPConnection(_PinnedConnectionMixin, HTTPConnection):
    pass


class _PinnedHTTPSConnection(_PinnedConnectionMixin, HTTPSConnection):
    pass


class _PinnedHTTPConnectionPool(HTTPConnectionPool):
    ConnectionCls = _PinnedHTTPConnection


class _PinnedHTTPSConnectionPool(HTTPSConnectionPool):
    ConnectionCls = _PinnedHTTPSConnection


class _PinnedIPAdapter(HTTPAdapter):
    def __init__(self, scheme: str, host: str, port: int, pinned_ip: str) -> None:
        super().__init__(max_retries=0)
        self.scheme = scheme
        self.host = host
        self.port = port
        self.pinned_ip = pinned_ip
        self._pinned_pool = None

    def get_connection_with_tls_context(
        self, request, verify, proxies=None, cert=None
    ):
        from requests.utils import select_proxy

        if select_proxy(request.url, proxies):
            raise requests.exceptions.InvalidProxyURL(
                "Proxies are not allowed for website analysis."
            )
        parsed = urlparse(request.url)
        if parsed.scheme != self.scheme or parsed.hostname != self.host:
            raise requests.exceptions.InvalidURL("Pinned connection host mismatch.")
        pool_cls = (
            _PinnedHTTPSConnectionPool
            if self.scheme == "https"
            else _PinnedHTTPConnectionPool
        )
        self._pinned_pool = pool_cls(
            host=self.host,
            port=self.port,
            maxsize=1,
            block=True,
            _pinned_ip=self.pinned_ip,
        )
        return self._pinned_pool

    def close(self) -> None:
        if self._pinned_pool is not None:
            self._pinned_pool.close()
        super().close()


def analyze_website(url: str) -> dict[str, Any]:
    html, final_url = fetch_public_html(url)
    return parse_html(html, final_url)


def parse_html(html: str, page_url: str) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    hidden_evidence = _hidden_element_evidence(soup)
    for tag in soup(["script", "style", "noscript", "template"]):
        tag.decompose()

    title = ""
    if soup.title and soup.title.string:
        title = _clean_text(soup.title.string, 200)

    form_nodes = soup.find_all("form")
    controls: list[tuple[int, dict[str, Any]]] = []
    links: list[tuple[int, dict[str, Any]]] = []
    for dom_idx, tag in enumerate(soup.find_all(["input", "textarea", "select", "button", "a"])):
        extracted = _extract_element(
            tag, soup, page_url, form_nodes, hidden_evidence
        )
        if not extracted:
            continue
        if extracted["role"] == "link":
            if len(links) < MAX_LINKS:
                links.append((dom_idx, extracted))
        else:
            if len(controls) < MAX_ELEMENTS:
                controls.append((dom_idx, extracted))

    link_budget = max(0, min(MAX_LINKS, MAX_ELEMENTS - len(controls)))
    combined = sorted(controls + links[:link_budget], key=lambda pair: pair[0])
    elements: list[dict[str, Any]] = []
    for counter, (_, extracted) in enumerate(combined, start=1):
        extracted["element_id"] = f"el_{counter:03d}"
        elements.append(extracted)

    forms = [
        _extract_form(form, index, page_url, elements)
        for index, form in enumerate(form_nodes)
    ]
    radio_groups = _radio_groups(elements)
    instructions = _extract_instructions(soup)
    headings = _extract_headings(soup)
    visible_text = _extract_visible_text(soup)

    selectors = []
    for item in elements:
        loc = item.get("locator") or {}
        key = loc.get("css") or ""
        if loc.get("index"):
            key = f"{key}:nth({loc['index']})"
        if key:
            selectors.append(key)

    return {
        "url": page_url,
        "title": title,
        "headings": headings,
        "elements": elements,
        "forms": forms,
        "radio_groups": radio_groups,
        "buttons": [item for item in elements if item.get("role") == "button"],
        "links": [item for item in elements if item.get("role") == "link"],
        "selectors": list(dict.fromkeys(selectors)),
        "instructions": instructions,
        "visible_text": visible_text,
        "visibility_limitations": (
            "Visibility is inferred from static markup and simple embedded CSS, not runtime "
            "verification. External stylesheets, responsive conditions, and JavaScript state "
            "may change it."
        ),
    }


def _hidden_element_evidence(soup: BeautifulSoup) -> dict[int, list[str]]:
    evidence: dict[int, list[str]] = {}
    for style in soup.find_all("style"):
        css = re.sub(r"/\*.*?\*/", "", style.get_text(" "), flags=re.DOTALL)
        for selector_text, body in _top_level_css_rules(css):
            declarations = {}
            for declaration in body.split(";"):
                name, separator, value = declaration.partition(":")
                if separator:
                    declarations[name.strip().lower()] = value.strip().lower()
            if not (
                declarations.get("display", "").split("!")[0].strip() == "none"
                or declarations.get("visibility", "").split("!")[0].strip()
                in {"hidden", "collapse"}
            ):
                continue
            for selector in selector_text.split(","):
                selector = selector.strip()
                if not selector or selector.startswith("@"):
                    continue
                for node in _select(soup, selector):
                    evidence.setdefault(id(node), []).append(
                        f"embedded CSS hides selector {selector}"
                    )

    interactive_tags = ["input", "textarea", "select", "button", "a"]
    for tag in soup.find_all(interactive_tags):
        reasons: list[str] = []
        current = tag
        while current is not None and isinstance(current, Tag):
            style = str(current.get("style") or "").lower()
            declarations = {}
            for declaration in style.split(";"):
                name, separator, value = declaration.partition(":")
                if separator:
                    declarations[name.strip()] = value.split("!", 1)[0].strip()
            if current.has_attr("hidden"):
                reasons.append("hidden attribute")
            if str(current.get("aria-hidden") or "").lower() == "true":
                reasons.append("aria-hidden=true")
            if declarations.get("display") == "none":
                reasons.append("inline display:none")
            if declarations.get("visibility") in {"hidden", "collapse"}:
                reasons.append("inline visibility:hidden")
            if id(current) in evidence:
                reasons.extend(evidence[id(current)])
            if current.name == "dialog" and not current.has_attr("open"):
                reasons.append("closed dialog")
            if current.name == "details" and not current.has_attr("open"):
                inside_summary = any(
                    ancestor.name == "summary"
                    and ancestor.find_parent("details") is current
                    for ancestor in [tag, *tag.parents]
                    if isinstance(ancestor, Tag)
                )
                if not inside_summary:
                    reasons.append("collapsed details")
            current = current.parent if isinstance(current.parent, Tag) else None
        if reasons:
            evidence[id(tag)] = list(dict.fromkeys(reasons))
    return evidence


def _top_level_css_rules(css: str) -> list[tuple[str, str]]:
    rules = []
    cursor = 0
    while cursor < len(css):
        opening = css.find("{", cursor)
        if opening < 0:
            break
        selector = css[cursor:opening].strip()
        depth = 1
        closing = opening + 1
        while closing < len(css) and depth:
            if css[closing] == "{":
                depth += 1
            elif css[closing] == "}":
                depth -= 1
            closing += 1
        if depth:
            break
        if selector and not selector.startswith("@"):
            rules.append((selector, css[opening + 1 : closing - 1]))
        cursor = closing
    return rules


def catalog_by_id(analysis: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {item["element_id"]: item for item in analysis.get("elements") or [] if item.get("element_id")}


def fetch_public_html(url: str) -> tuple[str, str]:
    current = _normalize_url(url)
    headers = {
        "User-Agent": "QA-Test-Design-Agent/1.0 (+local-dev)",
        "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
    }

    last_error = "Website is unavailable."
    for _ in range(MAX_REDIRECTS + 1):
        _assert_safe_url(current)
        parsed = urlparse(current)
        host = (parsed.hostname or "").lower().rstrip(".")
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        addresses = _resolve_public_host(host)
        session = requests.Session()
        session.trust_env = False
        session.mount(
            f"{parsed.scheme}://",
            _PinnedIPAdapter(parsed.scheme, host, port, addresses[0]),
        )
        try:
            try:
                response = session.get(
                    current,
                    headers=headers,
                    timeout=REQUEST_TIMEOUT,
                    allow_redirects=False,
                    stream=True,
                )
            except requests.Timeout as exc:
                raise WebsiteAnalyzerError(
                    "Timed out while fetching the website.",
                    "website_timeout",
                ) from exc
            except requests.RequestException as exc:
                raise WebsiteAnalyzerError(
                    "Website is unavailable.",
                    "website_unavailable",
                ) from exc

            if 300 <= response.status_code < 400:
                location = response.headers.get("Location")
                response.close()
                if not location:
                    raise WebsiteAnalyzerError(
                        "Website returned a redirect without a Location header.",
                        "website_unavailable",
                    )
                current = urljoin(current, location)
                continue

            if response.status_code >= 400:
                response.close()
                raise WebsiteAnalyzerError(
                    f"Website returned HTTP {response.status_code}.",
                    "website_unavailable",
                )

            content_type = (response.headers.get("Content-Type") or "").lower()
            if content_type and "html" not in content_type and "xml" not in content_type:
                response.close()
                raise WebsiteAnalyzerError(
                    "The URL did not return HTML.",
                    "website_unavailable",
                )

            length = response.headers.get("Content-Length")
            if length:
                try:
                    if int(length) > MAX_HTML_BYTES:
                        response.close()
                        raise WebsiteAnalyzerError(
                            "Website response is too large.",
                            "website_unavailable",
                        )
                except ValueError:
                    pass

            html = _read_limited(response)
            return html, current
        finally:
            session.close()

    raise WebsiteAnalyzerError(last_error, "unsafe_redirect")


def _read_limited(response: requests.Response) -> str:
    chunks: list[bytes] = []
    total = 0
    try:
        for chunk in response.iter_content(chunk_size=8192):
            if not chunk:
                continue
            total += len(chunk)
            if total > MAX_HTML_BYTES:
                raise WebsiteAnalyzerError(
                    "Website response is too large.",
                    "website_unavailable",
                )
            chunks.append(chunk)
    finally:
        response.close()

    encoding = response.encoding or "utf-8"
    return b"".join(chunks).decode(encoding, errors="replace")


def _normalize_url(url: str) -> str:
    if not url or not isinstance(url, str):
        raise WebsiteAnalyzerError("A website URL is required.", "invalid_url")
    raw = url.strip()
    if len(raw) > MAX_URL_LENGTH or any(ord(char) < 32 for char in raw):
        raise WebsiteAnalyzerError("The website URL is invalid or too long.", "invalid_url")
    parsed = urlparse(raw)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise WebsiteAnalyzerError(
            "Enter a valid http or https URL.",
            "invalid_url",
        )
    if parsed.username or parsed.password:
        raise WebsiteAnalyzerError(
            "URLs with credentials are not allowed.",
            "unsafe_url",
        )
    try:
        parsed.port
    except ValueError as exc:
        raise WebsiteAnalyzerError("Enter a valid http or https URL.", "invalid_url") from exc
    return urlunparse(
        (parsed.scheme.lower(), parsed.netloc, parsed.path or "/", parsed.params, parsed.query, "")
    )


def _assert_safe_url(url: str) -> None:
    if len(url) > MAX_URL_LENGTH or any(ord(char) < 32 for char in url):
        raise WebsiteAnalyzerError("The website URL is invalid or too long.", "invalid_url")
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise WebsiteAnalyzerError("Only http and https URLs are allowed.", "unsafe_url")
    try:
        parsed.port
    except ValueError as exc:
        raise WebsiteAnalyzerError("Enter a valid http or https URL.", "invalid_url") from exc
    if parsed.username or parsed.password:
        raise WebsiteAnalyzerError("URLs with credentials are not allowed.", "unsafe_url")

    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if "%" in host:
        raise WebsiteAnalyzerError("That host is not allowed.", "unsafe_url")
    if not host:
        raise WebsiteAnalyzerError("Enter a valid http or https URL.", "invalid_url")
    if host in BLOCKED_HOSTS or any(host.endswith(suffix) for suffix in BLOCKED_HOST_SUFFIXES):
        raise WebsiteAnalyzerError(
            "That host is not allowed.",
            "unsafe_url",
        )

    _assert_public_host(host)


def _assert_public_host(host: str) -> None:
    _resolve_public_host(host)


def _resolve_public_host(host: str) -> list[str]:
    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        literal = None

    if literal is not None:
        if _is_blocked_ip(literal):
            raise WebsiteAnalyzerError("That address is not allowed.", "unsafe_url")
        return [str(literal)]

    try:
        infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise WebsiteAnalyzerError(
            "Could not resolve the website hostname.",
            "website_unavailable",
        ) from exc

    if not infos:
        raise WebsiteAnalyzerError(
            "Could not resolve the website hostname.",
            "website_unavailable",
        )

    addresses = []
    for info in infos:
        ip_str = info[4][0]
        try:
            ip = ipaddress.ip_address(ip_str)
        except ValueError as exc:
            raise WebsiteAnalyzerError(
                "The website hostname resolved to an invalid address.",
                "unsafe_url",
            ) from exc
        if _is_blocked_ip(ip):
            raise WebsiteAnalyzerError(
                "That host resolves to a private or reserved address.",
                "unsafe_url",
            )
        addresses.append(str(ip))
    if not addresses:
        raise WebsiteAnalyzerError(
            "Could not resolve the website hostname.",
            "website_unavailable",
        )
    return list(dict.fromkeys(addresses))


def _is_blocked_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if ip.version == 6:
        if ip.ipv4_mapped is not None:
            ip = ip.ipv4_mapped
        elif ip in WELL_KNOWN_NAT64_PREFIX:
            embedded_ipv4 = ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
            return _is_blocked_ip(embedded_ipv4)
        elif ip.sixtofour is not None:
            return _is_blocked_ip(ip.sixtofour)
        elif ip.teredo is not None:
            server, client = ip.teredo
            return _is_blocked_ip(server) or _is_blocked_ip(client)
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
        or not ip.is_global
    )


def _extract_element(
    tag: Tag,
    soup: BeautifulSoup,
    page_url: str,
    form_nodes: list[Tag],
    hidden_evidence: dict[int, list[str]],
) -> dict[str, Any] | None:
    if tag.name == "input" and (tag.get("type") or "text").lower() in SKIP_INPUT_TYPES:
        return None
    if tag.name == "button" and (tag.get("type") or "submit").lower() == "reset":
        return None
    if tag.name == "a":
        href = (tag.get("href") or "").strip()
        if not href:
            return None

    field_type = _field_type(tag)
    role = _role_for(tag, field_type)
    form = tag.find_parent("form")
    form_index = form_nodes.index(form) if form in form_nodes else None
    label = _label_for(tag, soup)
    locator = unique_locator(tag, soup)
    validation = _validation_attrs(tag)
    visibility_state = (
        "initially_hidden"
        if id(tag) in hidden_evidence
        else "predicted_visible"
        if _explicit_inline_visibility(tag)
        else "unknown"
    )
    visibility_evidence = list(hidden_evidence.get(id(tag), []))
    if visibility_state == "predicted_visible":
        visibility_evidence.append(
            "inline display and visibility are explicitly enabled; runtime changes remain possible"
        )
    item: dict[str, Any] = {
        "tag": tag.name,
        "type": field_type,
        "role": role,
        "name": _clean_text(tag.get("name") or "", 80),
        "html_id": _clean_text(tag.get("id") or "", 80),
        "label": label,
        "accessible_name": (
            label
            or (_stable_text(tag) if role in {"button", "link"} else "")
        ),
        "description": _description_for(tag, soup),
        "placeholder": _clean_text(tag.get("placeholder") or "", 80),
        "autocomplete": _clean_text(tag.get("autocomplete") or "", 40),
        "locator": locator,
        "required": bool(validation.get("required")),
        "disabled": tag.has_attr("disabled"),
        "readonly": tag.has_attr("readonly"),
        "validation": validation,
        "form_html_id": _clean_text((form.get("id") if form else "") or "", 80),
        "form_index": form_index,
        "accessibility": {
            "initial_state": visibility_state,
            "evidence": visibility_evidence,
            "prerequisite_actions": [],
        },
    }
    event_handlers = sorted(
        str(attribute)[2:].lower()
        for attribute in tag.attrs
        if str(attribute).lower().startswith("on")
    )
    if event_handlers:
        item["event_handlers"] = event_handlers

    list_id = tag.get("list")
    if list_id:
        datalist = soup.find("datalist", id=str(list_id))
        if datalist:
            options = [
                _clean_text(str(option.get("value") or ""), 80)
                for option in datalist.find_all("option")
            ]
            item["datalist_options"] = [value for value in options if value][:8]
    testid = tag.get("data-testid") or tag.get("data-test") or tag.get("data-cy") or tag.get("data-qa")
    if testid:
        item["data_testid"] = _clean_text(str(testid), 80)

    if role == "checkbox":
        item["checked"] = tag.has_attr("checked")
        item["value"] = _clean_text(tag.get("value") or "on", 80)
    elif role == "radio":
        item["checked"] = tag.has_attr("checked")
        item["value"] = _clean_text(tag.get("value") or "", 80)
        item["group"] = _clean_text(tag.get("name") or "", 80)
    elif role == "select":
        item["multiple"] = tag.has_attr("multiple")
        item["options"] = _select_options(tag)
        selected = next((opt["value"] for opt in item["options"] if opt.get("selected")), "")
        item["selected"] = selected
    elif role == "button":
        item["text"] = _stable_text(tag)
        item["stable_text"] = _stable_text(tag)
        item["button_type"] = (tag.get("type") or "submit").lower()
    elif role == "file":
        item["accept"] = _clean_text(str(tag.get("accept") or ""), 120)
    elif role == "link":
        href = (tag.get("href") or "").strip()
        item["text"] = _stable_text(tag)
        item["stable_text"] = _stable_text(tag)
        item["href"] = _clean_text(href, 300)
        item["has_href"] = tag.has_attr("href")
        item["absolute_href"] = _clean_text(
            _normalize_link_url(urljoin(page_url, href)),
            300,
        )
        if href.startswith("#"):
            fragment = urlparse(href).fragment
            item["fragment_target_exists"] = bool(
                fragment
                and (
                    soup.find(id=fragment)
                    or soup.find(attrs={"name": fragment})
                )
            )
        if tag.has_attr("target"):
            item["target"] = _clean_text(tag.get("target") or "", 80)
        if tag.has_attr("download"):
            item["download"] = _clean_text(tag.get("download") or "", 80)
        item["navigation_kind"] = _link_navigation_kind(item, page_url)
    else:
        item["value"] = _clean_text(tag.get("value") or "", 80)
    return item


def _explicit_inline_visibility(tag: Tag) -> bool:
    declarations = {}
    for declaration in str(tag.get("style") or "").split(";"):
        name, separator, value = declaration.partition(":")
        if separator:
            declarations[name.strip().lower()] = value.strip().lower()
    display = declarations.get("display", "")
    visibility = declarations.get("visibility", "")
    return (
        display.endswith("!important")
        and display.removesuffix("!important").strip() not in {"", "none"}
        and visibility.endswith("!important")
        and visibility.removesuffix("!important").strip() == "visible"
        and id(tag) not in _hidden_ancestor_evidence(tag)
    )


def _hidden_ancestor_evidence(tag: Tag) -> list[str]:
    reasons = []
    current = tag.parent if isinstance(tag.parent, Tag) else None
    while isinstance(current, Tag):
        declarations = {}
        for declaration in str(current.get("style") or "").split(";"):
            name, separator, value = declaration.partition(":")
            if separator:
                declarations[name.strip().lower()] = value.split("!", 1)[0].strip().lower()
        if (
            current.has_attr("hidden")
            or str(current.get("aria-hidden") or "").lower() == "true"
            or declarations.get("display") == "none"
            or declarations.get("visibility") in {"hidden", "collapse"}
            or (current.name == "dialog" and not current.has_attr("open"))
        ):
            reasons.append("hidden ancestor")
        current = current.parent if isinstance(current.parent, Tag) else None
    return reasons


def _stable_text(tag: Tag) -> str:
    parts: list[str] = []
    volatile = re.compile(
        r"(?:views?|likes?|comments?|count|counter|timestamp|badge|price|rating|score|icon)",
        re.IGNORECASE,
    )

    def visit(node: Tag) -> None:
        for child in node.children:
            if isinstance(child, NavigableString):
                parts.append(str(child))
            elif isinstance(child, Tag):
                marker = " ".join(
                    [
                        str(child.get("id") or ""),
                        " ".join(str(value) for value in (child.get("class") or [])),
                        " ".join(str(key) for key in child.attrs if key.startswith("data-")),
                    ]
                )
                text = child.get_text(" ", strip=True)
                if (
                    str(child.get("aria-hidden") or "").lower() == "true"
                    or volatile.search(marker)
                    or (
                        child.name in {"span", "small", "time"}
                        and re.fullmatch(r"\d+(?:[.,]\d+)?(?:[kmb])?\+?", text, re.I)
                    )
                ):
                    continue
                visit(child)

    visit(tag)
    return _clean_text(" ".join(parts), 300)


def _link_navigation_kind(link: dict[str, Any], page_url: str) -> str:
    if "click" in (link.get("event_handlers") or []):
        return "script_controlled"
    if not link.get("has_href"):
        return "no_destination"
    href = str(link.get("href") or "").strip()
    if href.lower().startswith("javascript:"):
        return "script_controlled"
    destination = urlparse(urljoin(page_url, href))
    if destination.scheme.lower() not in {"http", "https"} or not destination.netloc:
        return "unsupported_scheme"
    current = urlparse(page_url)
    if "download" in link:
        return (
            "download"
            if destination.scheme.lower() == current.scheme.lower()
            and destination.netloc.lower() == current.netloc.lower()
            else "unknown_download"
        )
    target = str(link.get("target") or "").strip().lower()
    if target == "_blank":
        return "new_context"
    if target not in {"", "_self"}:
        return "unknown_target"
    if href.startswith("#"):
        return "fragment"
    if (
        destination.scheme.lower() == current.scheme.lower()
        and destination.netloc.lower() == current.netloc.lower()
    ):
        return "same_tab"
    return "external"


def link_has_actionability_evidence(link: dict[str, Any]) -> bool:
    """Return whether static markup provides a usable textual link target."""
    return bool(
        str(link.get("text") or "").strip()
        or str(link.get("label") or "").strip()
        or str(link.get("accessible_name") or "").strip()
    )


def _normalize_link_url(url: str) -> str:
    parsed = urlparse(url)
    if not parsed.scheme or not parsed.netloc:
        return url
    return urlunparse(
        (
            parsed.scheme,
            parsed.netloc,
            parsed.path or "/",
            parsed.params,
            parsed.query,
            parsed.fragment,
        )
    )


def unique_locator(tag: Tag, soup: BeautifulSoup) -> dict[str, Any]:
    candidates: list[tuple[str, str]] = []
    tag_id = tag.get("id")
    if tag_id and _count_ids(soup, str(tag_id)) == 1:
        if _is_safe_identifier(str(tag_id)):
            candidates.append(("id", f"#{tag_id}"))
        else:
            candidates.append(("id_attr", f'{tag.name}[id="{_escape_attr(str(tag_id))}"]'))

    for attr in ("data-testid", "data-test", "data-cy", "data-qa"):
        testid = tag.get(attr)
        if testid:
            candidates.append(("testid", f'{tag.name}[{attr}="{_escape_attr(str(testid))}"]'))
            break

    name = tag.get("name")
    type_attr = (tag.get("type") or "").lower()
    value = tag.get("value")
    if name and type_attr in {"radio", "checkbox"} and value is not None:
        candidates.append(
            ("name_value", f'{tag.name}[name="{_escape_attr(str(name))}"][value="{_escape_attr(str(value))}"]')
        )
    if name:
        if type_attr:
            candidates.append(
                (
                    "name_type",
                    f'{tag.name}[name="{_escape_attr(str(name))}"][type="{_escape_attr(type_attr)}"]',
                )
            )
        candidates.append(("name", f'{tag.name}[name="{_escape_attr(str(name))}"]'))

    aria_label = tag.get("aria-label")
    if aria_label:
        candidates.append(("aria_label", f'{tag.name}[aria-label="{_escape_attr(str(aria_label))}"]'))

    placeholder = tag.get("placeholder")
    if placeholder:
        candidates.append(
            ("placeholder", f'{tag.name}[placeholder="{_escape_attr(str(placeholder))}"]')
        )

    list_id = tag.get("list")
    if list_id:
        candidates.append(
            ("list", f'{tag.name}[list="{_escape_attr(str(list_id))}"]')
        )

    if tag.name == "a":
        href = (tag.get("href") or "").strip()
        if href and len(href) <= 300 and "\n" not in href:
            candidates.append(
                ("href", f'a[href="{_escape_attr(href)}"]')
            )

    if type_attr:
        candidates.append(("type", f'{tag.name}[type="{_escape_attr(type_attr)}"]'))

    for strategy, css in candidates:
        found = _select(soup, css)
        if len(found) == 1 and found[0] is tag:
            return {
                "css": css,
                "index": 0,
                "unique": True,
                "strategy": strategy,
            }

    stable_candidates = [
        (strategy, css)
        for strategy, css in candidates
        if strategy not in {"id", "id_attr", "testid"}
    ]
    for scope in _stable_scope_selectors(tag, soup):
        for strategy, css in stable_candidates:
            scoped_css = f"{scope} {css}"
            found = _select(soup, scoped_css)
            if len(found) == 1 and found[0] is tag:
                return {
                    "css": scoped_css,
                    "index": 0,
                    "unique": True,
                    "strategy": f"scoped_{strategy}",
                }

    anchored_path = _css_path(tag, soup)
    if anchored_path:
        found = _select(soup, anchored_path)
        if len(found) == 1 and found[0] is tag:
            return {
                "css": anchored_path,
                "index": 0,
                "unique": True,
                "strategy": "scoped_structural" if ":nth-" in anchored_path else "structural",
            }

    return {
        "css": anchored_path or tag.name,
        "index": 0,
        "unique": False,
        "strategy": "unreliable",
    }


def _stable_scope_selectors(tag: Tag, soup: BeautifulSoup) -> list[str]:
    scopes: list[str] = []
    current = tag.parent
    while isinstance(current, Tag):
        identifier = current.get("id")
        if identifier and _count_ids(soup, str(identifier)) == 1:
            if _is_safe_identifier(str(identifier)):
                scopes.append(f"#{identifier}")
            else:
                scopes.append(
                    f'{current.name}[id="{_escape_attr(str(identifier))}"]'
                )
        for attr in ("data-testid", "data-test", "data-cy", "data-qa"):
            testid = current.get(attr)
            if testid:
                scopes.append(
                    f'{current.name}[{attr}="{_escape_attr(str(testid))}"]'
                )
                break
        if current.name in {"header", "nav", "main", "footer", "aside", "form"}:
            scopes.append(current.name)
        current = current.parent if isinstance(current.parent, Tag) else None
    return list(dict.fromkeys(scopes))


def _select(soup: BeautifulSoup, css: str) -> list[Tag]:
    try:
        return [node for node in soup.select(css) if isinstance(node, Tag)]
    except Exception:
        return []


def _count_ids(soup: BeautifulSoup, tag_id: str) -> int:
    return len(soup.find_all(id=tag_id))


def _css_path(tag: Tag, soup: BeautifulSoup | None = None) -> str:
    parts: list[str] = []
    current: Tag | None = tag
    depth = 0
    while current is not None and isinstance(current, Tag) and current.name and depth < 16:
        if depth > 0:
            cid = current.get("id")
            if cid and _is_safe_identifier(str(cid)) and (soup is None or _count_ids(soup, str(cid)) == 1):
                parts.append(f"#{cid}")
                break

        parent = current.parent
        if not isinstance(parent, Tag):
            parts.append(current.name)
            break
        if parent.name == "[document]":
            parts.append(current.name)
            break
        same = [child for child in parent.find_all(current.name, recursive=False)]
        if len(same) == 1:
            parts.append(current.name)
        else:
            position = next(
                index for index, child in enumerate(same, start=1) if child is current
            )
            parts.append(f"{current.name}:nth-of-type({position})")
        if current.name in {"html", "body"}:
            break
        current = parent
        depth += 1
    return " > ".join(reversed(parts))


def _extract_form(
    form: Tag,
    form_index: int,
    page_url: str,
    elements: list[dict[str, Any]],
) -> dict[str, Any]:
    raw_action = (form.get("action") or "").strip()
    if raw_action.lower().startswith("javascript:"):
        action_url = ""
    elif raw_action:
        action_url = urljoin(page_url, raw_action)
    else:
        action_url = page_url

    method = (form.get("method") or "get").lower()
    owned_ids = [
        item["element_id"]
        for item in elements
        if item.get("form_index") == form_index
    ]
    inputs = [
        item
        for item in elements
        if item["element_id"] in owned_ids and item["role"] not in {"button", "link"}
    ]
    buttons = [
        item
        for item in elements
        if item["element_id"] in owned_ids and item["role"] == "button"
    ]
    submit = next((item["element_id"] for item in buttons), "")
    heading = form.find_previous(["h1", "h2", "h3"])
    return {
        "form_index": form_index,
        "html_id": _clean_text(form.get("id") or "", 80),
        "name": _clean_text(form.get("name") or "", 80),
        "context": _clean_text(heading.get_text(" ", strip=True) if heading else "", 120),
        "action": _clean_text(action_url, 300),
        "method": method,
        "novalidate": form.has_attr("novalidate"),
        "element_ids": owned_ids,
        "inputs": inputs,
        "buttons": buttons,
        "submit_element_id": submit,
        "action_is_not_expected_redirect": True,
    }


def _radio_groups(elements: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[str, list[dict[str, Any]]] = {}
    for item in elements:
        if item.get("role") != "radio" or not item.get("group"):
            continue
        groups.setdefault(item["group"], []).append(item)
    result = []
    for name, items in groups.items():
        checked = next((item["element_id"] for item in items if item.get("checked")), "")
        result.append(
            {
                "name": name,
                "element_ids": [item["element_id"] for item in items],
                "checked_element_id": checked,
                "values": [item.get("value") or "" for item in items],
                "required": any(item.get("required") for item in items),
            }
        )
    return result


def _select_options(tag: Tag) -> list[dict[str, Any]]:
    options = []
    for option in tag.find_all("option"):
        value = option.get("value")
        text = _clean_text(option.get_text(" ", strip=True), 80)
        if value is None:
            value = text
        parent_group = option.find_parent("optgroup")
        options.append(
            {
                "value": _clean_text(str(value), 80),
                "text": text,
                "selected": option.has_attr("selected"),
                "disabled": option.has_attr("disabled")
                or bool(parent_group and parent_group.has_attr("disabled")),
            }
        )
        if len(options) >= MAX_OPTIONS:
            break
    if options and not tag.has_attr("multiple") and not any(opt["selected"] for opt in options):
        first_enabled = next((opt for opt in options if not opt.get("disabled")), options[0])
        first_enabled["selected"] = True
    return options


def _extract_headings(soup: BeautifulSoup) -> list[str]:
    headings: list[str] = []
    seen: set[str] = set()
    for node in soup.find_all(["h1", "h2", "h3"]):
        cleaned = _clean_text(node.get_text(" ", strip=True), MAX_TEXT_LEN)
        if not cleaned or cleaned in seen:
            continue
        seen.add(cleaned)
        headings.append(cleaned)
        if len(headings) >= 10:
            break
    return headings


def _extract_instructions(soup: BeautifulSoup) -> list[str]:
    texts: list[str] = []
    seen: set[str] = set()
    nodes = []
    nodes.extend(soup.find_all(["legend", "p", "small", "label"]))
    nodes.extend(soup.select("[class*='hint'], [class*='help'], [class*='instruction'], [aria-live]"))
    for node in nodes:
        if not isinstance(node, Tag):
            continue
        cleaned = _clean_text(node.get_text(" ", strip=True), MAX_TEXT_LEN)
        if len(cleaned) < 8 or cleaned in seen:
            continue
        seen.add(cleaned)
        texts.append(cleaned)
        if len(texts) >= 12:
            break
    return texts


def _extract_visible_text(soup: BeautifulSoup) -> list[str]:
    texts: list[str] = []
    seen: set[str] = set()
    for string in soup.stripped_strings:
        cleaned = _clean_text(string, MAX_TEXT_LEN)
        if len(cleaned) < 2 or cleaned in seen:
            continue
        seen.add(cleaned)
        texts.append(cleaned)
        if len(texts) >= MAX_VISIBLE_TEXT:
            break
    return texts


def _field_type(tag: Tag) -> str:
    if tag.name == "textarea":
        return "textarea"
    if tag.name == "select":
        return "select"
    if tag.name == "button":
        return (tag.get("type") or "submit").lower()
    if tag.name == "a":
        return "link"
    return (tag.get("type") or "text").lower()


def _role_for(tag: Tag, field_type: str) -> str:
    if tag.name == "a":
        return "link"
    if tag.name == "button" or field_type in {"submit", "button"}:
        return "button"
    if tag.name == "select" or field_type == "select":
        return "select"
    if field_type == "checkbox":
        return "checkbox"
    if field_type == "radio":
        return "radio"
    if field_type == "file":
        return "file"
    if field_type == "password":
        return "password"
    if field_type == "email":
        return "email"
    return "textbox"


def _validation_attrs(field: Tag) -> dict[str, Any]:
    data: dict[str, Any] = {}
    if field.has_attr("required"):
        data["required"] = True
    if field.has_attr("pattern"):
        data["pattern"] = _clean_text(str(field.get("pattern")), 120)
    for attr in ("minlength", "maxlength", "min", "max", "step"):
        if field.has_attr(attr):
            data[attr] = _clean_text(str(field.get(attr)), 40)
    if field.get("type"):
        data["type"] = str(field.get("type")).lower()
    if field.has_attr("aria-required") and str(field.get("aria-required")).lower() == "true":
        data["required"] = True
    if field.has_attr("disabled"):
        data["disabled"] = True
    if field.has_attr("readonly"):
        data["readonly"] = True
    if field.has_attr("multiple"):
        data["multiple"] = True
    return data


def _label_for(field: Tag, root: Tag | BeautifulSoup) -> str:
    field_id = field.get("id")
    if field_id and hasattr(root, "find"):
        label = root.find("label", attrs={"for": field_id})
        if label:
            return _stable_text(label)

    parent_label = field.find_parent("label")
    if parent_label:
        return _stable_text(parent_label)

    ref_id = field.get("aria-labelledby")
    if ref_id and hasattr(root, "find"):
        parts = [
            _stable_text(ref)
            for token in str(ref_id).split()
            if (ref := root.find(id=token)) is not None
        ]
        return _clean_text(" ".join(part for part in parts if part), 500)

    explicit = field.get("aria-label")
    if explicit:
        return _clean_text(str(explicit), 500)

    return ""


def _description_for(field: Tag, root: Tag | BeautifulSoup) -> str:
    ref_ids = field.get("aria-describedby")
    if not ref_ids or not hasattr(root, "find"):
        return ""
    parts = [
        _stable_text(ref)
        for token in str(ref_ids).split()
        if (ref := root.find(id=token)) is not None
    ]
    return _clean_text(" ".join(part for part in parts if part), 160)


def _is_safe_identifier(value: str) -> bool:
    if not value or not (value[0].isalpha() or value[0] == "_"):
        return False
    return all(ch.isalnum() or ch in "-_" for ch in value)


def _escape_attr(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')[:80]


def _clean_text(value: Any, max_len: int = MAX_TEXT_LEN) -> str:
    raw = "".join(ch if ch >= " " or ch in "\t\n\r" else " " for ch in str(value or ""))
    return " ".join(raw.split())[:max_len]
