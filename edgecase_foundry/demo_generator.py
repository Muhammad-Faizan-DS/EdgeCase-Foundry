"""Offline, rule-based edge-case generator used by *Demo mode*.

It detects features in the description with keyword matching and fills a bank
of edge-case templates. Output is less specific than a real LLM, but it lets
the whole application (dashboard, exports, history) run with no API key and
gives the test-suite a deterministic generator.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .models import Category, GenerationSettings, LLMGeneration, LLMSystemAnalysis, LLMTestCase

FEATURES: dict[str, tuple[str, ...]] = {
    "auth": ("login", "log in", "sign in", "password", "account", "authenticat", "register", "sign up", "otp"),
    "payment": ("pay", "payment", "checkout", "card number", "wallet", "invoice", "refund", "price", "fee"),
    "upload": ("upload", "file", "image", "photo", "document", "attachment", "pdf"),
    "scan": ("scan", "card", "rfid", "nfc", "barcode", "qr", "biometric", "fingerprint", "id card"),
    "network": ("online", "internet", "server", "api", "cloud", "sync", "web", "app", "network"),
    "time": ("deadline", "schedule", "date", "time", "booking", "appointment", "slot", "expire", "daily", "late"),
    "inventory": ("stock", "inventory", "seat", "quantity", "capacity", "limit", "available"),
    "notify": ("email", "sms", "notification", "notify", "alert", "message", "reminder"),
    "search": ("search", "filter", "query", "find", "lookup"),
    "multiuser": ("students", "users", "customers", "multiple", "devices", "teachers", "staff", "concurrent"),
    "report": ("report", "export", "dashboard", "summary", "statistics", "analytics"),
    "form": ("form", "enter", "input", "submit", "field", "name", "email", "phone", "age"),
}

ENTITIES = [
    ("attendance", "attendance record"), ("order", "order"), ("payment", "payment"),
    ("booking", "booking"), ("appointment", "appointment"), ("reservation", "reservation"),
    ("ticket", "ticket"), ("grade", "grade entry"), ("result", "result"), ("post", "post"),
    ("message", "message"), ("transaction", "transaction"), ("registration", "registration"),
    ("application", "application"), ("leave", "leave request"), ("loan", "loan request"),
]

ACTORS = [
    "student", "teacher", "admin", "administrator", "customer", "user", "staff", "manager",
    "patient", "doctor", "driver", "seller", "buyer", "employee", "lecturer", "guest",
]


@dataclass
class Template:
    feature: str | None  # None = generic, always eligible
    category: Category
    title: str
    scenario: str
    preconditions: list[str]
    steps: list[str]
    input_data: str
    expected: str
    improvement: str
    likelihood: int
    impact: int
    rationale: str


T = Template
TEMPLATES: list[Template] = [
    T("scan", Category.DUPLICATE, "Same {entity} submitted twice within seconds",
      "A user triggers the same action twice in quick succession (e.g. scans the same card or double-taps submit).",
      ["System is running and the user is valid", "No {entity} exists yet for this user today"],
      ["Perform the action for a valid user", "Repeat the identical action within 2 seconds", "Inspect stored records"],
      "Same valid identifier submitted twice, 1–2 s apart",
      "Exactly one {entity} is stored; the second attempt shows 'already recorded' instead of creating a duplicate.",
      "Enforce a unique constraint (user + session/date) and make the write idempotent.", 5, 3,
      "Double scans/taps are very common; duplicates corrupt counts but are recoverable."),
    T(None, Category.DUPLICATE, "Double-click on the submit button",
      "The user clicks the primary submit button twice before the first request completes.",
      ["A valid form is filled in"], ["Fill in valid data", "Double-click submit rapidly", "Check stored data and confirmation messages"],
      "Two clicks within ~200 ms", "Only one {entity} is created and one confirmation is shown.",
      "Disable the button while a request is in flight and use an idempotency key on the server.", 4, 3,
      "Impatient double-clicks happen regularly, especially on slow connections."),
    T("network", Category.NETWORK, "Connection drops right after the action is sent",
      "The network disconnects after the request leaves the client but before the response arrives.",
      ["Client is online", "Network can be toggled (airplane mode / dev tools)"],
      ["Start the action", "Cut the network immediately after sending", "Restore the network and retry", "Inspect stored records"],
      "Network disabled ~100 ms after submit",
      "The user sees a clear pending/failed state; on retry the {entity} exists exactly once - neither lost nor duplicated.",
      "Queue actions locally with unique IDs and reconcile with the server on reconnect (idempotent retries).", 3, 4,
      "Intermittent connectivity is common on mobile/campus networks and risks lost or doubled data."),
    T("network", Category.NETWORK, "Server is unreachable for several minutes",
      "The backend or database is down while users keep trying to use {system}.",
      ["Backend can be stopped in the test environment"], ["Stop the backend service", "Attempt the main action several times", "Restart the backend", "Verify what was saved"],
      "Backend offline for 5 minutes",
      "The client shows a friendly offline message, does not crash, and buffered actions are synced or clearly reported as failed.",
      "Add offline mode / local buffer, health checks, and user-visible sync status.", 2, 4,
      "Outages are infrequent but affect every user at once."),
    T("network", Category.NETWORK, "Very slow network (high latency) causes timeout",
      "Requests take longer than the client timeout on a congested network.",
      ["Network throttling is available"], ["Throttle to 2G / 3 s latency", "Perform the main action", "Observe UI and stored data"],
      "3000 ms latency, 50 kbps bandwidth",
      "The UI shows progress, times out gracefully, and does not leave a half-saved {entity}.",
      "Use sensible timeouts, retries with backoff, and server-side transactions.", 3, 3,
      "Slow networks are routine; poor handling leads to user confusion and retries."),
    T("scan", Category.INVALID_INPUT, "Unknown or invalid identifier is scanned",
      "A card/code that is not registered in the system (or is unreadable) is presented.",
      ["Scanner/device is online"], ["Present an unregistered or damaged card/code", "Observe device feedback", "Check the database"],
      "Unregistered ID, e.g. 'STU-000000', and a corrupted read",
      "The ID is rejected with a clear message; nothing is recorded and the attempt is logged.",
      "Validate IDs against the registry before writing and log rejected attempts for auditing.", 4, 3,
      "Lost, expired or foreign cards are presented frequently."),
    T("scan", Category.SECURITY, "Someone uses another person's card or code",
      "A user presents a valid card that belongs to someone else (proxy usage).",
      ["Two valid registered users exist"], ["User A presents User B's card", "Observe whether the system accepts it", "Review records"],
      "Valid card of a different person",
      "The system records it but flags suspicious patterns (e.g. same person, two locations) or requires a second factor.",
      "Add photo/biometric confirmation, anomaly detection or periodic manual verification.", 3, 4,
      "Proxy attendance / identity sharing is a well-known abuse pattern."),
    T("multiuser", Category.CONCURRENCY, "Two devices submit the same {entity} simultaneously",
      "The same user's action arrives from two devices/sessions at the same instant.",
      ["Two client devices are connected", "Same user is valid on both"], ["Trigger the action on both devices at the same moment", "Inspect stored records on the server"],
      "Two identical requests within 10 ms",
      "Exactly one {entity} is stored and both devices show a consistent result.",
      "Use database-level unique constraints / transactions rather than check-then-insert logic.", 2, 4,
      "Race conditions are rare but silently corrupt data when they occur."),
    T("inventory", Category.CONCURRENCY, "Last available item claimed by two users at once",
      "Two users try to take the final remaining unit (seat, slot, stock) at the same time.",
      ["Exactly one unit remains"], ["Two users open the item", "Both confirm at the same moment", "Check final quantity and both outcomes"],
      "Capacity = 1, two concurrent requests",
      "Only one user succeeds; the other gets a clear 'no longer available' message; quantity never goes below 0.",
      "Use atomic decrement / row locking and re-check availability inside the transaction.", 3, 5,
      "Overselling causes financial and reputational damage."),
    T("time", Category.TIME_DATE, "Action happens exactly at the deadline",
      "The user acts at the exact cut-off second (e.g. 09:00:00) of a deadline or time window.",
      ["A deadline/time window is configured"], ["Set the clock to 1 s before the deadline and act", "Repeat exactly at the deadline", "Repeat 1 s after"],
      "Timestamps deadline-1s, deadline, deadline+1s",
      "Each attempt is classified according to the documented policy (inclusive/exclusive boundary) consistently.",
      "Define the boundary rule explicitly, use server time, and add unit tests for each boundary.", 4, 3,
      "Many users act near deadlines; off-by-one rules cause disputes."),
    T("time", Category.TIME_DATE, "Device clock or time zone is wrong",
      "The client device clock is set incorrectly or to another time zone.",
      ["Client clock can be changed"], ["Set device time 2 hours ahead / different time zone", "Perform the main action", "Compare stored timestamp with server time"],
      "Client clock +2 h, timezone UTC+5 vs UTC",
      "The server timestamp is authoritative; the {entity} is recorded at the correct time.",
      "Never trust client time; store UTC on the server and convert for display.", 3, 4,
      "Misconfigured device clocks are common and can be exploited."),
    T("time", Category.TIME_DATE, "Date edge cases: midnight, month end and leap day",
      "Actions occur at 23:59:59 → 00:00:00, on 31st of a month, or on 29 February.",
      ["Test clock can be set"], ["Perform the action at 23:59:59", "Repeat at 00:00:00", "Repeat on 29 Feb and 31 Dec"],
      "2028-02-29 00:00:00, 2026-12-31 23:59:59",
      "Records are assigned to the correct day/period; daily reports and limits roll over correctly.",
      "Use timezone-aware date libraries and test period boundaries explicitly.", 2, 3,
      "Rare but frequently mishandled in date arithmetic."),
    T("form", Category.INVALID_INPUT, "Required fields left empty or whitespace only",
      "The user submits a form with blank or space-only required fields.",
      ["Form is open"], ["Leave required fields empty or enter only spaces", "Submit the form"],
      "'' and '   ' in each required field",
      "Submission is blocked with a field-specific message; nothing is saved.",
      "Validate on both client and server, trimming whitespace before checks.", 4, 2,
      "Very common user mistake; usually low harm if validated."),
    T("form", Category.BOUNDARY, "Text input at and beyond maximum length",
      "Fields receive values exactly at, and one character over, their maximum length.",
      ["Maximum field lengths are known"], ["Enter max-length value and submit", "Enter max+1 characters and submit", "Enter a 10,000 character string"],
      "Strings of length N, N+1 and 10,000",
      "Max-length is accepted; longer input is rejected with a message (not truncated silently or crashing).",
      "Define and enforce length limits consistently in UI, API and database schema.", 3, 3,
      "Boundary values are a classic source of defects."),
    T("form", Category.INVALID_INPUT, "Special characters, emoji and other scripts in input",
      "Names or text contain apostrophes, emoji, accented or right-to-left characters.",
      ["Form is open"], ["Enter values such as O'Brien, Zoë, 😀, محمد", "Submit and view the stored data in lists and reports"],
      "O'Brien, Zoë, 😀, محمد, <b>bold</b>",
      "Values are saved and displayed exactly as entered, without errors or garbled text.",
      "Use UTF-8 end-to-end and escape output instead of rejecting legitimate characters.", 3, 2,
      "International names are common; mojibake erodes trust."),
    T(None, Category.SECURITY, "Injection attempt through a text field",
      "A malicious user enters SQL or script payloads into an input field.",
      ["Any text input is available"], ["Enter an SQL injection payload and submit", "Enter a script tag payload and submit", "Open pages that display the value"],
      "' OR 1=1 --   and   <script>alert(1)</script>",
      "Input is stored/rejected safely; no query is altered and no script executes when displayed.",
      "Use parameterised queries, output encoding and a Content-Security-Policy.", 2, 5,
      "Less frequent, but a successful attack exposes or destroys data."),
    T("form", Category.BOUNDARY, "Numeric fields with zero, negative and huge values",
      "Numeric inputs receive 0, negative numbers, decimals or extremely large values.",
      ["A numeric field exists (quantity, amount, age ...)"], ["Enter 0", "Enter -1", "Enter 2.5 where integers are expected", "Enter 99999999999"],
      "0, -1, 2.5, 99999999999",
      "Only values within the valid range are accepted; others get a clear validation message.",
      "Validate ranges and types server-side; use appropriate numeric column types.", 3, 3,
      "Range errors are common and can lead to wrong totals."),
    T("auth", Category.SECURITY, "Repeated wrong passwords (brute force)",
      "Someone tries many wrong passwords for one account.",
      ["A registered account exists"], ["Enter a wrong password 10 times quickly", "Then enter the correct password"],
      "10 wrong attempts within 1 minute",
      "The account or IP is temporarily throttled/locked and the owner is notified; generic error messages reveal nothing.",
      "Add rate limiting, lockout with backoff, and optional MFA.", 3, 5,
      "Credential attacks are constant on internet-facing systems."),
    T("auth", Category.SECURITY, "Session expires in the middle of an action",
      "The user's session/token expires while they are filling in a form.",
      ["Short session timeout configured for testing"], ["Log in and start a long form", "Wait until the session expires", "Submit the form"],
      "Session timeout reached before submit",
      "The user is asked to re-authenticate without losing entered data; no action is performed unauthenticated.",
      "Preserve draft data client-side and refresh tokens gracefully.", 3, 3,
      "Long forms frequently outlive sessions."),
    T("auth", Category.SECURITY, "Normal user accesses an admin-only page directly",
      "A logged-in normal user types an admin URL or calls an admin API endpoint directly.",
      ["A normal user account and an admin-only feature exist"], ["Log in as a normal user", "Open the admin URL / call the admin API directly"],
      "Direct request to an admin route with a normal user's token",
      "Access is denied (HTTP 403) server-side; no admin data is shown.",
      "Enforce authorization on every server endpoint, not just by hiding UI elements.", 2, 5,
      "Broken access control is among the most common serious web flaws."),
    T("payment", Category.DATA_INTEGRITY, "Payment succeeds but confirmation fails",
      "The payment provider charges the user but the callback to {system} fails or arrives late.",
      ["Sandbox payment gateway is configured"], ["Start a payment", "Block or delay the gateway callback", "Check order status and the user's charge"],
      "Callback blocked for 10 minutes",
      "The {entity} is eventually reconciled to 'paid'; the user is never charged twice or left without a record.",
      "Reconcile with the provider via webhooks + periodic status polling; use idempotency keys.", 2, 5,
      "Rare, but money taken without service is a severe trust and legal issue."),
    T("payment", Category.BOUNDARY, "Amounts with rounding, zero and currency edge cases",
      "Prices/amounts involve decimals that round, zero totals, or very large values.",
      ["Pricing rules are configured"], ["Create totals like 0.1 + 0.2", "Apply a 100% discount", "Use a very large quantity"],
      "0.1+0.2, total 0.00, quantity 100000",
      "Totals are exact to the currency's precision; zero-total and large orders follow defined rules.",
      "Use decimal (not float) arithmetic and define rules for zero / maximum amounts.", 3, 4,
      "Rounding errors cause financial discrepancies."),
    T("upload", Category.INVALID_INPUT, "Upload of wrong type, empty or oversized file",
      "The user uploads a 0-byte file, a renamed executable, or a file larger than the limit.",
      ["Upload feature is available"], ["Upload a 0-byte file", "Upload a .exe renamed to .pdf", "Upload a file over the size limit"],
      "0 B file, fake .pdf, 500 MB file",
      "Each file is rejected with a specific message; server resources are protected.",
      "Check size and actual content type (magic bytes) server-side; stream large uploads.", 3, 4,
      "Bad uploads are common and can be used for attacks."),
    T("notify", Category.INTEGRATION, "Email/SMS service fails or is delayed",
      "The external notification provider is down or rate-limits {system}.",
      ["Notification provider can be mocked"], ["Make the provider return errors", "Trigger an action that sends a notification", "Restore provider"],
      "Provider returns HTTP 500 / 429",
      "The main action still succeeds; the notification is retried and failures are logged/visible to admins.",
      "Send notifications asynchronously via a retry queue, decoupled from the main transaction.", 3, 3,
      "Third-party services fail regularly."),
    T("search", Category.INVALID_INPUT, "Search with empty, very long or wildcard query",
      "The user searches with nothing, a huge string, or characters like % and *.",
      ["Data exists to be searched"], ["Search with an empty query", "Search with 5,000 characters", "Search for % and *"],
      "'', 5000-char string, '%', '*'",
      "Results are sensible (or a helpful message), queries stay fast, and no error is shown.",
      "Sanitise and limit queries; escape wildcard characters.", 3, 2,
      "Search is used heavily, so odd queries are inevitable."),
    T("report", Category.PERFORMANCE, "Reports with no data or very large data",
      "A report/dashboard is generated for an empty period or for years of records.",
      ["Database can be seeded"], ["Generate the report for a period with zero records", "Seed 1,000,000 records and generate it again"],
      "0 records; 1,000,000 records",
      "Empty state is shown without errors; large reports complete within an acceptable time or paginate.",
      "Handle empty states, paginate/aggregate in the database, add indexes.", 3, 3,
      "Empty and growing datasets are both guaranteed over the system's life."),
    T("multiuser", Category.PERFORMANCE, "Peak load: many users at the same moment",
      "A large number of users use {system} at the same time (e.g. start of class, sale opening).",
      ["Load-testing tool available"], ["Simulate 500 concurrent users performing the main action", "Monitor response times and error rate", "Verify record counts"],
      "500 concurrent users over 60 s",
      "Response time stays acceptable, no requests are lost, and record counts match requests.",
      "Load-test, add connection pooling/caching, and queue writes if needed.", 3, 4,
      "Usage often spikes at predictable times."),
    T("scan", Category.HARDWARE, "Device loses power or restarts mid-operation",
      "The device/kiosk loses power or restarts while processing or storing data.",
      ["Device stores pending data locally"], ["Perform several actions", "Cut power before sync completes", "Restart and let it sync"],
      "Power loss with 10 unsynced actions",
      "No acknowledged action is lost; pending actions sync after restart without duplicates.",
      "Persist pending actions durably (write-ahead) before acknowledging them.", 2, 4,
      "Power issues are uncommon but cause silent data loss."),
    T(None, Category.UNEXPECTED_ACTION, "User presses Back or refreshes during processing",
      "The user navigates back, refreshes or closes the tab while an action is being processed.",
      ["Main action takes noticeable time"], ["Start the main action", "Immediately press Back or refresh", "Repeat the action"],
      "Browser back / F5 during submission",
      "The system ends in a consistent state with no duplicate or half-saved {entity}; the user can see the outcome.",
      "Use the POST-redirect-GET pattern, idempotent operations and clear status pages.", 4, 3,
      "Users often navigate impatiently."),
    T(None, Category.UNEXPECTED_ACTION, "Actions performed in an unexpected order",
      "The user skips a step, reuses an old link, or acts on an item that was already changed or deleted.",
      ["An item exists that can be modified/deleted"], ["Open the item in two tabs", "Delete or change it in tab 1", "Try to act on it in tab 2"],
      "Stale page / deleted item",
      "The system detects the stale state and shows a clear message instead of failing or overwriting data.",
      "Validate state server-side and use optimistic locking (version numbers).", 3, 3,
      "Multiple tabs and stale pages are common."),
    T(None, Category.DATA_INTEGRITY, "Partial failure during a multi-step save",
      "One part of a multi-step operation fails after earlier parts succeeded.",
      ["Failure can be injected in the data layer"], ["Inject a failure in the second write", "Perform the operation", "Inspect all related tables/records"],
      "Database error on step 2 of 3",
      "Either all changes are saved or none (atomic); the user is told the operation failed.",
      "Wrap related writes in a single transaction; use compensating actions for external calls.", 2, 5,
      "Inconsistent partial data is hard to detect and fix later."),
]


def _detect(description: str) -> dict[str, int]:
    text = description.lower()
    return {f: sum(text.count(k) for k in kws) for f, kws in FEATURES.items() if any(k in text for k in kws)}


def _entity(description: str) -> str:
    text = description.lower()
    for word, entity in ENTITIES:
        if word in text:
            return entity
    return "record"


def _system_name(description: str) -> str:
    first = re.split(r"[.\n]", description.strip(), maxsplit=1)[0]
    m = re.search(r"(?:an?|the)\s+(.{3,60}?(?:system|app|application|platform|portal|website|service|tool))", first, re.I)
    name = m.group(1) if m else " ".join(first.split()[:6])
    return name.strip().title() or "Described System"


def _sentences(description: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", description) if len(s.strip()) > 8]


def build_analysis(description: str, features: dict[str, int]) -> LLMSystemAnalysis:
    text = description.lower()
    actors = sorted({a.title() for a in ACTORS if re.search(rf"\b{a}s?\b", text)}) or ["End user"]
    if "scan" in features:
        actors.append("Scanning device")
    if "network" in features:
        actors.append("Backend server")
    if "payment" in features:
        actors.append("Payment gateway")
    sentences = _sentences(description)
    assumptions = ["Users have valid accounts/identifiers", "Server time is the source of truth"]
    if "network" in features:
        assumptions.append("A reliable network connection is available")
    if "multiuser" in features:
        assumptions.append("Multiple users may act at the same time")
    failure = {
        "network": "Network interruptions between client and server",
        "scan": "Invalid, duplicate or shared identifiers",
        "time": "Deadline and time-zone boundaries",
        "multiuser": "Concurrent updates to the same data",
        "auth": "Authentication and authorization checks",
        "payment": "Payment confirmation and reconciliation",
        "form": "Validation of user-entered data",
        "upload": "Handling of untrusted files",
        "inventory": "Capacity limits under contention",
        "notify": "External notification delivery",
    }
    return LLMSystemAnalysis(
        system_name=_system_name(description),
        summary=(sentences[0] if sentences else description.strip())[:300],
        main_functions=sentences[:5] or [description.strip()[:200]],
        actors=actors,
        assumptions=assumptions,
        failure_points=[v for k, v in failure.items() if k in features] or ["Unexpected or invalid user input"],
    )


def generate_demo(description: str, settings: GenerationSettings) -> LLMGeneration:
    features = _detect(description)
    entity, system = _entity(description), _system_name(description)
    allowed = set(settings.categories or list(Category))

    def relevance(t: Template) -> float:
        base = 1.0 if t.feature is None else (2.0 + features.get(t.feature, -2.0))
        return base + t.likelihood * t.impact / 25

    eligible = [t for t in TEMPLATES if t.category in allowed and (t.feature is None or t.feature in features)]
    if len(eligible) < settings.num_cases:  # top up with less relevant templates
        eligible += [t for t in TEMPLATES if t.category in allowed and t not in eligible]
    ranked = sorted(eligible, key=relevance, reverse=True)

    # Round-robin over categories so the result is diverse, highest relevance first.
    by_cat: dict[Category, list[Template]] = {}
    for t in ranked:
        by_cat.setdefault(t.category, []).append(t)
    chosen: list[Template] = []
    while len(chosen) < settings.num_cases and any(by_cat.values()):
        for cat in list(by_cat):
            if by_cat[cat] and len(chosen) < settings.num_cases:
                chosen.append(by_cat[cat].pop(0))

    fill = lambda s: s.replace("{entity}", entity).replace("{system}", system)  # noqa: E731
    cases = [
        LLMTestCase(
            title=fill(t.title), scenario=fill(t.scenario), category=t.category,
            preconditions=[fill(p) for p in t.preconditions], test_steps=[fill(s) for s in t.steps],
            input_data=fill(t.input_data), expected_result=fill(t.expected),
            suggested_improvement=fill(t.improvement), likelihood=t.likelihood, impact=t.impact,
            risk_rationale=fill(t.rationale),
        )
        for t in chosen
    ]
    return LLMGeneration(analysis=build_analysis(description, features), test_cases=cases)
