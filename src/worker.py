"""Cloudflare Python Worker API using the supported D1 database binding."""
import json
import logging
import time
from urllib.parse import parse_qs, urlsplit

from services.d1 import D1Repository
from services.demo import SCENARIOS
from engine.intelligence import tfidf_rank
from engine.evaluation_snapshot import EVALUATION_SNAPSHOT

try:
    from workers import WorkerEntrypoint, Response
except ImportError:  # Allows standard-library tests outside the Workers runtime.
    class WorkerEntrypoint:
        pass

MAX_BODY_CHARS = 16_384
MAX_TEXT = 2_000
MAX_PAGE_SIZE = 100
LOGGER = logging.getLogger("smart-it-service-desk")
_RATE_BUCKETS = {}
_RATE_WINDOW_SECONDS = 60
_RATE_LIMIT = 12

class RequestValidationError(Exception):
    """Invalid client payload, distinct from database/runtime ValueErrors."""

def _json(data, status=200):
    try:
        from workers import Response
        return Response(json.dumps(data, ensure_ascii=False), status=status, headers={
            "content-type":"application/json; charset=utf-8", "access-control-allow-origin":"*",
        })
    except ImportError:
        from js import Response
    return Response.new(json.dumps(data, ensure_ascii=False), {
        "status": status,
        "headers": {"content-type":"application/json; charset=utf-8", "access-control-allow-origin":"*"},
    })

def _valid_text(value, field, limit=MAX_TEXT):
    if not isinstance(value, str):
        return f"{field} must be a string"
    value = value.strip()
    if not value:
        return f"{field} is required"
    if len(value) > limit:
        return f"{field} must be at most {limit} characters"
    return None

def _write_rate_allowed(request):
    """Best-effort per-isolate abuse limit; never retain or log the IP address."""
    headers = getattr(request, "headers", None)
    try:
        client = headers.get("cf-connecting-ip") or "local-client"
    except Exception:
        client = "local-client"
    now = time.time()
    # Cap map growth when an isolate sees many distinct clients.
    if len(_RATE_BUCKETS) > 256:
        for key in list(_RATE_BUCKETS):
            if not _RATE_BUCKETS[key] or now - _RATE_BUCKETS[key][-1] > _RATE_WINDOW_SECONDS:
                _RATE_BUCKETS.pop(key, None)
    recent = [stamp for stamp in _RATE_BUCKETS.get(client, []) if now - stamp < _RATE_WINDOW_SECONDS]
    if len(recent) >= _RATE_LIMIT:
        _RATE_BUCKETS[client] = recent
        return False
    recent.append(now)
    _RATE_BUCKETS[client] = recent
    return True

async def _body(request):
    raw = await request.text()
    if len(raw) > MAX_BODY_CHARS:
        raise RequestValidationError("Request body is too large")
    try:
        value = json.loads(raw)
    except (ValueError, TypeError):
        raise RequestValidationError("Request body must be valid JSON")
    if not isinstance(value, dict):
        raise RequestValidationError("Request body must be a JSON object")
    return value

async def _prepare_repo(env):
    binding = getattr(env, "DB", None)
    if binding is None:
        return None
    repo = D1Repository(binding)
    await repo.seed_if_needed()
    return repo

async def on_fetch(request, env):
    method = request.method.upper()
    parsed = urlsplit(request.url)
    path = parsed.path.rstrip("/") or "/"
    if method == "OPTIONS":
        try:
            from workers import Response
            return Response("", status=204, headers={"access-control-allow-origin":"*","access-control-allow-methods":"GET,POST,OPTIONS","access-control-allow-headers":"content-type"})
        except ImportError:
            from js import Response
        return Response.new("", {"status":204,"headers":{"access-control-allow-origin":"*","access-control-allow-methods":"GET,POST,OPTIONS","access-control-allow-headers":"content-type"}})
    if path == "/api/adapters":
        return _json({"jira":"unavailable: adapter not configured", "slack":"unavailable: adapter not configured", "notion":"unavailable: adapter not configured"})

    is_write = method == "POST" and (
        path in {"/api/tickets", "/api/password-reset"} or path.startswith("/api/password-reset/")
    )
    if is_write:
        if not _write_rate_allowed(request):
            return _json({"error":"Too many demonstration writes; retry in one minute"}, 429)

    if not path.startswith("/api/"):
        assets = getattr(env, "ASSETS", None)
        if assets:
            return await assets.fetch(request)
        try:
            from workers import Response
            return Response("Smart IT Service Desk API. See README for local portal.", status=200, headers={"content-type":"text/plain"})
        except ImportError:
            from js import Response
        return Response.new("Smart IT Service Desk API. See README for local portal.", {"status":200,"headers":{"content-type":"text/plain"}})

    try:
        repo = await _prepare_repo(env)
        if repo is None:
            return _json({"error":"D1 binding unavailable"}, 503)
        if path == "/api/health" and method == "GET":
            return _json({"status":"healthy","mode":"demo","database":"connected","integrations":{"jira":"not configured","slack":"not configured","notion":"not configured"}})

        if path == "/api/overview" and method == "GET":
            tickets = await repo.list_tickets(100)
            articles = await repo.list_articles()
            resets = await repo.list_resets(100)
            audit = await repo.list_audit(100)
            employees = {employee["id"]:employee for employee in await repo.list_employees()}
            for reset in resets:
                reset["employee"] = employees.get(reset["employee_id"], {"id":reset["employee_id"]})
            return _json({"project":"Smart IT Service Desk","mode":"DEMO","tickets":tickets,"articles":articles,"scenarios":[{"name":name,"category":category} for name,_,category in SCENARIOS],"resets":resets,"audit":audit})

        if path == "/api/tickets" and method == "GET":
            return _json({"tickets":await repo.list_tickets(100)})
        if path == "/api/tickets" and method == "POST":
            body = await _body(request)
            for key in ("title", "description"):
                error = _valid_text(body.get(key), key)
                if error: return _json({"error":error}, 400)
            metadata = body.get("metadata", {})
            if not isinstance(metadata, dict) or set(metadata) - {"impact", "urgency", "affected_users", "service_criticality"}:
                return _json({"error":"metadata contains unsupported fields"}, 400)
            if "affected_users" in metadata and (type(metadata["affected_users"]) is not int or not 1 <= metadata["affected_users"] <= 100_000):
                return _json({"error":"affected_users must be an integer from 1 to 100000"}, 400)
            if "service_criticality" in metadata and metadata["service_criticality"] not in {"standard", "critical"}:
                return _json({"error":"service_criticality must be standard or critical"}, 400)
            for key in ("impact", "urgency"):
                if key in metadata and metadata[key] not in {"low", "medium", "high", "critical", "urgent"}:
                    return _json({"error":f"{key} has an unsupported value"}, 400)
            existing = await repo.list_tickets(30)
            result = await repo.create_ticket(body["title"].strip(), body["description"].strip(), existing, metadata)
            return _json(result, 201 if result.get("ticket") else 200)

        if path == "/api/knowledge" and method == "GET":
            articles = await repo.list_articles()
            query = parse_qs(parsed.query).get("q", [""])[0][:MAX_TEXT].strip()
            if query:
                ranked = tfidf_rank(query, articles)
                articles = [{**article, "score":round(score, 4)} for article, score in ranked[:20] if score >= 0.14]
            return _json({"articles":articles})

        if path == "/api/password-reset" and method == "POST":
            body = await _body(request)
            employee_id = body.get("employee_id")
            error = _valid_text(employee_id, "employee_id", 32)
            if error: return _json({"error":error}, 400)
            result = await repo.create_reset(employee_id.strip())
            if result is None: return _json({"error":"Employee not found in fictional demo directory"}, 404)
            return _json(result, 201)

        parts = path.split("/")
        if len(parts) == 5 and parts[1:3] == ["api", "password-reset"] and parts[4] == "approve" and method == "POST":
            request_id = parts[3]
            if not request_id or len(request_id) > 64: return _json({"error":"Invalid reset request id"}, 400)
            body = await _body(request)
            approver = body.get("approver")
            error = _valid_text(approver, "approver", 120)
            if error: return _json({"error":error}, 400)
            result = await repo.approve_reset(request_id, approver.strip())
            if "error" in result: return _json(result, 404 if result["error"] == "Reset request not found" else 409)
            return _json({**result,"simulation_only":True,"message":"Simulated approval recorded; no real password was changed."})

        if path == "/api/evaluations" and method == "GET":
            results = await repo.list_evaluations(50)
            if not results:
                # The saved snapshot is reproducible and avoids heavy benchmark
                # computation inside a 10 ms Workers Free request budget.
                await repo.create_evaluation("bundled-demo-v4", EVALUATION_SNAPSHOT)
                results = await repo.list_evaluations(50)
            return _json({"evaluations":results,"note":"Small fictional scenario set; not a production benchmark."})

        return _json({"error":"Not found"}, 404)
    except RequestValidationError as exc:
        return _json({"error":str(exc)}, 400)
    except Exception as exc:
        # Do not expose SQL, binding internals, or request data to clients.
        LOGGER.error("D1 API failure (%s)", type(exc).__name__)
        return _json({"error":"D1 operation failed; verify database binding and applied migrations"}, 503)

class Default(WorkerEntrypoint):
    """Cloudflare's supported Python Worker entrypoint contract."""
    async def fetch(self, request):
        return await on_fetch(request, self.env)
