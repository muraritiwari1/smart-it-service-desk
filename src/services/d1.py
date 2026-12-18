"""Async repository for the Cloudflare Python Workers D1 binding.

Uses D1's prepared statements and positional bindings throughout. The module
has no dependency on a local database driver.
"""
import json
from datetime import datetime, timezone
from uuid import uuid4

from engine.intelligence import analyze_request, tfidf_candidates
from engine.evaluation_snapshot import EVALUATION_SNAPSHOT
from services.demo import ARTICLES, EMPLOYEES

def now():
    return datetime.now(timezone.utc).isoformat()

def _records(js_result):
    """Normalize the native Python list returned by Workers' D1 binding."""
    if js_result is None:
        return []
    if isinstance(js_result, (list, tuple)):
        return list(js_result)
    raise TypeError("D1 binding returned a non-native results collection")

class D1Repository:
    def __init__(self, binding):
        if binding is None:
            raise ValueError("Cloudflare D1 binding DB is required")
        self.db = binding

    async def all(self, sql, *params):
        statement = self.db.prepare(sql)
        if params:
            statement = statement.bind(*params)
        result = await statement.all()
        return _records(result.results)

    async def run(self, sql, *params):
        statement = self.db.prepare(sql)
        if params:
            statement = statement.bind(*params)
        return await statement.run()

    async def batch(self, statements):
        return await self.db.batch(statements)

    async def seed_if_needed(self):
        rows = await self.all("SELECT seeded FROM seed_state WHERE id = ?", "demo-v4")
        if rows:
            return False
        statements = []
        for employee_id, employee in EMPLOYEES.items():
            statements.append(self.db.prepare("INSERT OR IGNORE INTO employees (id,name,email,department) VALUES (?,?,?,?)").bind(employee_id, employee["name"], employee["email"], "Demo Support"))
        for article in ARTICLES:
            keywords = " ".join((article.get("symptoms", ""), article.get("keywords", ""), "source_url=" + article.get("source_url", ""))).strip()
            statements.append(self.db.prepare("INSERT INTO knowledge_articles (id,title,category,body,keywords) VALUES (?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET title=excluded.title,category=excluded.category,body=excluded.body,keywords=excluded.keywords").bind(article["id"], article["title"], article["category"], article["body"], keywords))
        statements.append(self.db.prepare("INSERT INTO evaluation_results (name,metrics,created_at) SELECT ?,?,? WHERE NOT EXISTS (SELECT 1 FROM seed_state WHERE id=?)").bind("bundled-demo-v4", json.dumps(EVALUATION_SNAPSHOT, separators=(",", ":")), now(), "demo-v4"))
        statements.append(self.db.prepare("INSERT OR IGNORE INTO seed_state (id,seeded) VALUES (?,?)").bind("demo-v4", now()))
        await self.batch(statements)
        return True

    async def list_tickets(self, limit=100):
        return await self.all("SELECT id,title,description,category,priority,status,assignee,created_at,duplicate_of FROM tickets ORDER BY created_at DESC LIMIT ?", limit)

    async def get_ticket(self, ticket_id):
        rows = await self.all("SELECT id,title,description,category,priority,status,assignee,created_at,duplicate_of FROM tickets WHERE id=?", ticket_id)
        return rows[0] if rows else None

    async def create_ticket(self, title, description, existing, metadata=None):
        analysis = analyze_request(description, existing, metadata=metadata)
        articles = await self.list_articles()
        analysis["article_candidates"] = tfidf_candidates(description, articles, 3, 0.14)
        analysis["article"] = analysis["article_candidates"][0] if analysis["article_candidates"] else None
        analysis["article_score"] = analysis["article"]["score"] if analysis["article"] else 0
        if analysis["action"] == "suggest_solution" and analysis["article"] is None:
            analysis["action"] = "create_ticket"
            analysis["decision_reason"] = "No knowledge article passed the relevance threshold; a ticket is required."
        ticket = None
        if analysis["action"] == "create_ticket" or analysis["priority"] == "high":
            ticket = {"id": uuid4().hex[:12], "title": title, "description": description,
                      "category": analysis["category"], "priority": analysis["priority"],
                      "status": "open", "assignee": analysis["assignee"],
                      "created_at": now(), "duplicate_of": analysis["duplicate_of"]}
            await self.run("INSERT INTO tickets (id,title,description,category,priority,status,assignee,created_at,duplicate_of) VALUES (?,?,?,?,?,?,?,?,?)",
                           ticket["id"], ticket["title"], ticket["description"], ticket["category"], ticket["priority"], ticket["status"], ticket["assignee"], ticket["created_at"], ticket["duplicate_of"])
            analysis["ticket"] = ticket
        await self.create_audit("request_processed", ticket["id"] if ticket else "request", title)
        return analysis

    async def update_ticket(self, ticket_id, status):
        return await self.run("UPDATE tickets SET status=? WHERE id=?", status, ticket_id)

    async def delete_ticket(self, ticket_id):
        return await self.run("DELETE FROM tickets WHERE id=?", ticket_id)

    async def list_articles(self):
        articles = await self.all("SELECT id,title,category,body,keywords FROM knowledge_articles ORDER BY title LIMIT 200")
        for article in articles:
            keywords = article.get("keywords", "") or ""
            article["symptoms"] = keywords.split("source_url=", 1)[0].strip()
            source = keywords.split("source_url=", 1)[1].strip() if "source_url=" in keywords else ""
            article["source_url"] = source if source.startswith("https://") else ""
        return articles

    async def create_article(self, article_id, title, category, body, keywords=""):
        await self.run("INSERT INTO knowledge_articles (id,title,category,body,keywords) VALUES (?,?,?,?,?)", article_id, title, category, body, keywords)
        return {"id":article_id,"title":title,"category":category,"body":body,"keywords":keywords}

    async def update_article(self, article_id, title, category, body, keywords=""):
        return await self.run("UPDATE knowledge_articles SET title=?,category=?,body=?,keywords=? WHERE id=?", title, category, body, keywords, article_id)

    async def delete_article(self, article_id):
        return await self.run("DELETE FROM knowledge_articles WHERE id=?", article_id)

    async def list_employees(self):
        return await self.all("SELECT id,name,email,department FROM employees ORDER BY id LIMIT 200")

    async def get_employee(self, employee_id):
        rows = await self.all("SELECT id,name,email,department FROM employees WHERE id=?", employee_id)
        return rows[0] if rows else None

    async def create_employee(self, employee_id, name, email, department):
        await self.run("INSERT INTO employees (id,name,email,department) VALUES (?,?,?,?)", employee_id, name, email, department)
        return {"id":employee_id,"name":name,"email":email,"department":department}

    async def update_employee(self, employee_id, name, email, department):
        return await self.run("UPDATE employees SET name=?,email=?,department=? WHERE id=?", name, email, department, employee_id)

    async def delete_employee(self, employee_id):
        return await self.run("DELETE FROM employees WHERE id=?", employee_id)

    async def list_resets(self, limit=100):
        return await self.all("SELECT id,employee_id,status,created_at,approved_by,simulated_at FROM password_reset_requests ORDER BY created_at DESC LIMIT ?", limit)

    async def get_reset(self, request_id):
        rows = await self.all("SELECT id,employee_id,status,created_at,approved_by,simulated_at FROM password_reset_requests WHERE id=?", request_id)
        return rows[0] if rows else None

    async def create_reset(self, employee_id):
        employee = await self.get_employee(employee_id)
        if not employee:
            return None
        created = now(); request_id = uuid4().hex[:12]
        await self.run("INSERT INTO password_reset_requests (id,employee_id,status,created_at) VALUES (?,?,?,?)", request_id, employee_id, "pending_approval", created)
        await self.create_audit("password_reset_requested", request_id, "Fictional employee reset requested")
        return {"id":request_id,"employee_id":employee_id,"employee":employee,"status":"pending_approval","created_at":created}

    async def approve_reset(self, request_id, approver):
        stamp = now()
        result = await self.run("UPDATE password_reset_requests SET status=?,approved_by=?,simulated_at=? WHERE id=? AND status=?", "simulated_complete", approver, stamp, request_id, "pending_approval")
        meta = getattr(result, "meta", None)
        changes = getattr(meta, "changes", None)
        if changes == 0:
            rows = await self.all("SELECT id,employee_id,status,created_at,approved_by,simulated_at FROM password_reset_requests WHERE id=?", request_id)
            if not rows: return {"error":"Reset request not found"}
            return {"error":"Request is not awaiting approval"}
        await self.run("INSERT INTO approval_history (request_id,approver,decision,created_at) VALUES (?,?,?,?)", request_id, approver, "approved_simulation", stamp)
        await self.create_audit("reset_simulated_after_approval", request_id, "Simulated only; no real password changed")
        rows = await self.all("SELECT id,employee_id,status,created_at,approved_by,simulated_at FROM password_reset_requests WHERE id=?", request_id)
        return rows[0] if rows else {"error":"Reset request not found"}

    async def delete_reset(self, request_id):
        # The audit event is retained even when a pending reset request is removed.
        result = await self.run("DELETE FROM password_reset_requests WHERE id=? AND status=?", request_id, "pending_approval")
        meta = getattr(result, "meta", None)
        if getattr(meta, "changes", 0):
            await self.create_audit("password_reset_request_deleted", request_id, "Reset request removed; approval/audit history retained")
        return result

    async def list_approvals(self, limit=100):
        return await self.all("SELECT id,request_id,approver,decision,created_at FROM approval_history ORDER BY id DESC LIMIT ?", limit)

    async def create_audit(self, event_type, entity_id, details):
        await self.run("INSERT INTO audit_events (event_type,entity_id,details,created_at) VALUES (?,?,?,?)", event_type, entity_id, details, now())

    async def list_audit(self, limit=100):
        return await self.all("SELECT id,event_type,entity_id,details,created_at FROM audit_events ORDER BY id DESC LIMIT ?", limit)

    async def create_evaluation(self, name, metrics):
        await self.run("INSERT INTO evaluation_results (name,metrics,created_at) VALUES (?,?,?)", name, json.dumps(metrics, separators=(",",":")), now())

    async def update_evaluation(self, evaluation_id, name, metrics):
        return await self.run("UPDATE evaluation_results SET name=?,metrics=? WHERE id=?", name, json.dumps(metrics, separators=(",",":")), evaluation_id)

    async def list_evaluations(self, limit=50):
        rows = await self.all("SELECT id,name,metrics,created_at FROM evaluation_results ORDER BY id DESC LIMIT ?", limit)
        for row in rows:
            try: row["metrics"] = json.loads(row["metrics"])
            except (TypeError, ValueError): row["metrics"] = {}
        return rows

    async def delete_evaluation(self, evaluation_id):
        return await self.run("DELETE FROM evaluation_results WHERE id=?", evaluation_id)
