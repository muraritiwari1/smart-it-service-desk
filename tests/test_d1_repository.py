"""D1 binding contract tests use a recording fake, never a local DB engine."""
import json
import sys
import types
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

class JSJSON:
    @staticmethod
    def stringify(value): return json.dumps(value)

sys.modules.setdefault("js", types.SimpleNamespace(JSON=JSJSON))

from services.d1 import D1Repository

class Statement:
    def __init__(self, sql): self.sql=sql; self.params=()
    def bind(self, *params): self.params=params; return self
    async def all(self): return SimpleNamespace(results=self.db.rows(self.sql,self.params))
    async def run(self): return self.db.execute(self.sql,self.params)

class FakeD1:
    def __init__(self):
        self.seeded=False; self.prepared=[]; self.executed=[]; self.batches=0
        self.employees=[]; self.articles=[]; self.tickets=[]; self.resets=[]; self.evaluations=[]; self.approvals=[]; self.audit=[]
    def prepare(self,sql):
        s=Statement(sql); s.db=self; self.prepared.append(s); return s
    async def batch(self,statements):
        self.batches+=1
        for s in statements: self.execute(s.sql,s.params)
    def rows(self,sql,args):
        self.executed.append((sql,args))
        if "FROM seed_state" in sql: return [{"seeded":"yes"}] if self.seeded else []
        if "FROM employees WHERE" in sql: return [r for r in self.employees if r["id"]==args[0]]
        if "FROM employees" in sql: return list(self.employees)
        if "FROM knowledge_articles" in sql: return list(self.articles)
        if "FROM tickets WHERE id=?" in sql: return [r for r in self.tickets if r["id"]==args[0]]
        if "FROM tickets" in sql: return list(self.tickets)
        if "FROM password_reset_requests WHERE id=?" in sql: return [r for r in self.resets if r["id"]==args[0]]
        if "FROM password_reset_requests" in sql: return list(self.resets)
        if "FROM evaluation_results" in sql: return list(self.evaluations)
        if "FROM approval_history" in sql: return list(self.approvals)
        if "FROM audit_events" in sql: return list(self.audit)
        return []
    def execute(self,sql,args):
        self.executed.append((sql,args))
        if "INSERT OR IGNORE INTO seed_state" in sql: self.seeded=True
        if "INSERT OR IGNORE INTO employees" in sql:
            self.employees.append(dict(zip(("id","name","email","department"),args)))
        if "INSERT INTO knowledge_articles" in sql:
            article=dict(zip(("id","title","category","body","keywords"),args))
            existing=next((row for row in self.articles if row["id"]==article["id"]),None)
            if existing: existing.update(article)
            else: self.articles.append(article)
        if sql.startswith("INSERT INTO tickets"):
            self.tickets.append(dict(zip(("id","title","description","category","priority","status","assignee","created_at","duplicate_of"),args)))
        if sql.startswith("INSERT INTO password_reset_requests"):
            self.resets.append(dict(zip(("id","employee_id","status","created_at"),args),approved_by=None,simulated_at=None))
        if sql.startswith("UPDATE password_reset_requests"):
            status,approver,stamp,request_id,expected=args
            row=next((r for r in self.resets if r["id"]==request_id and r["status"]==expected),None)
            if row: row.update(status=status,approved_by=approver,simulated_at=stamp)
            return SimpleNamespace(meta=SimpleNamespace(changes=1 if row else 0))
        if sql.startswith("INSERT INTO approval_history"):
            self.approvals.append(dict(zip(("request_id","approver","decision","created_at"),args)))
        if sql.startswith("INSERT INTO audit_events"):
            self.audit.append(dict(zip(("event_type","entity_id","details","created_at"),args)))
        return SimpleNamespace(meta=SimpleNamespace(changes=1))

class D1RepositoryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self): self.db=FakeD1(); self.repo=D1Repository(self.db)
    async def test_idempotent_seed_batches_once(self):
        self.assertTrue(await self.repo.seed_if_needed())
        self.assertFalse(await self.repo.seed_if_needed())
        self.assertEqual(self.db.batches,1)
        self.assertEqual(len(self.db.employees),2)
        self.assertGreaterEqual(len(self.db.articles),14)
        self.assertTrue(any("ON CONFLICT(id) DO UPDATE" in sql for sql,_ in self.db.executed))
    async def test_ticket_creation_retrieval_uses_d1_and_persists_audit(self):
        title="VPN outage '); DROP TABLE tickets;--"
        result=await self.repo.create_ticket(title,"VPN outage cannot connect",[])
        inserts=[(sql,args) for sql,args in self.db.executed if sql.startswith("INSERT INTO tickets")]
        self.assertEqual(len(inserts),1)
        self.assertNotIn(title,inserts[0][0])
        self.assertIn(title,inserts[0][1])
        self.assertEqual(result["ticket"]["title"],title)
        stored=await self.repo.get_ticket(result["ticket"]["id"])
        self.assertEqual(stored["description"],"VPN outage cannot connect")
        self.assertEqual(len(await self.repo.list_tickets()),1)
        self.assertTrue(any("INSERT INTO audit_events" in sql for sql,_ in self.db.executed))
    async def test_reset_requires_fictional_employee_and_approval_is_conditional(self):
        await self.repo.seed_if_needed()
        request=await self.repo.create_reset("E1001")
        self.assertEqual(request["status"],"pending_approval")
        self.assertIsNone(await self.repo.create_reset("not-real"))
        approved=await self.repo.approve_reset(request["id"],"Examiner")
        self.assertEqual(approved["status"],"simulated_complete")
        self.assertEqual(len(await self.repo.list_approvals()),1)
        self.assertTrue(any(event["event_type"]=="reset_simulated_after_approval" for event in await self.repo.list_audit()))
        sql,args=next((s,a) for s,a in self.db.executed if s.startswith("UPDATE password_reset_requests"))
        self.assertIn("WHERE id=? AND status=?",sql)
        self.assertEqual(args[-1],"pending_approval")
        self.assertTrue(any("INSERT INTO approval_history" in s for s,_ in self.db.executed))
    async def test_evaluation_metrics_are_serialized_and_read_back(self):
        await self.repo.create_evaluation("unit-test",{"f1":0.75})
        sql,args=next((s,a) for s,a in self.db.executed if s.startswith("INSERT INTO evaluation_results"))
        self.assertEqual(json.loads(args[1]),{"f1":0.75})
        self.assertIn("?",sql)
    async def test_article_employee_and_history_operations_use_bound_sql(self):
        await self.repo.create_article("kb-test","Test title","software","Test body","test")
        await self.repo.update_article("kb-test","Updated","software","Updated body","test")
        await self.repo.delete_article("kb-test")
        await self.repo.create_employee("E9000","Fictional Person","fictional@example.test","Support")
        await self.repo.update_employee("E9000","Updated Person","fictional@example.test","Support")
        await self.repo.delete_employee("E9000")
        await self.repo.list_approvals()
        await self.repo.list_audit()
        mutations=[(sql,args) for sql,args in self.db.executed if sql.startswith(("INSERT INTO knowledge_articles","UPDATE knowledge_articles","DELETE FROM knowledge_articles","INSERT INTO employees","UPDATE employees","DELETE FROM employees"))]
        self.assertEqual(len(mutations),6)
        self.assertTrue(all("?" in sql and args for sql,args in mutations))
        self.assertTrue(any("FROM approval_history" in sql for sql,_ in self.db.executed))
        self.assertTrue(any("FROM audit_events" in sql for sql,_ in self.db.executed))
    async def test_sql_errors_propagate_to_api_boundary(self):
        class Broken:
            def prepare(self,sql): raise RuntimeError("database internals secret")
        with self.assertRaises(RuntimeError): await D1Repository(Broken()).seed_if_needed()

class WorkerAPITests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        class FakeResponse:
            @staticmethod
            def new(body, init): return SimpleNamespace(body=body,status=init.get("status",200))
        sys.modules["js"] = types.SimpleNamespace(JSON=JSJSON,Response=FakeResponse)
        import worker
        self.worker=worker
    async def test_missing_binding_returns_service_unavailable(self):
        response=await self.worker.on_fetch(SimpleNamespace(method="GET",url="https://desk.test/api/health"),SimpleNamespace())
        self.assertEqual(response.status,503)
        self.assertEqual(json.loads(response.body)["error"],"D1 binding unavailable")
    async def test_malformed_and_oversized_input_return_400(self):
        env=SimpleNamespace(DB=FakeD1())
        malformed=await self.worker.on_fetch(SimpleNamespace(method="POST",url="https://desk.test/api/tickets",text=lambda: _async_value("{")),env)
        oversized=await self.worker.on_fetch(SimpleNamespace(method="POST",url="https://desk.test/api/tickets",text=lambda: _async_value("x"*17000)),env)
        self.assertEqual(malformed.status,400)
        self.assertEqual(oversized.status,400)
    async def test_database_failure_does_not_leak_internal_exception(self):
        class Broken:
            def prepare(self,sql): raise ValueError("SQL_SECRET_DETAIL")
        response=await self.worker.on_fetch(SimpleNamespace(method="GET",url="https://desk.test/api/health"),SimpleNamespace(DB=Broken()))
        self.assertEqual(response.status,503)
        self.assertNotIn("SQL_SECRET_DETAIL",response.body)

    async def test_ticket_http_create_and_retrieval_are_persistent(self):
        env=SimpleNamespace(DB=FakeD1())
        body=json.dumps({"title":"Unknown workflow","description":"A strange workflow problem with no identifiable service"})
        request=SimpleNamespace(method="POST",url="https://desk.test/api/tickets",text=lambda:_async_value(body),headers={"cf-connecting-ip":"test-client"})
        created=await self.worker.on_fetch(request,env)
        self.assertEqual(created.status,201)
        result=json.loads(created.body)
        self.assertEqual(result["category"],"unknown")
        self.assertEqual(result["ticket"]["id"],result["ticket"]["id"])
        listing=await self.worker.on_fetch(SimpleNamespace(method="GET",url="https://desk.test/api/tickets"),env)
        self.assertEqual(listing.status,200)
        self.assertEqual(json.loads(listing.body)["tickets"][0]["id"],result["ticket"]["id"])

    async def test_ticket_metadata_validation_and_rate_limit(self):
        env=SimpleNamespace(DB=FakeD1())
        body=json.dumps({"title":"VPN","description":"VPN remote access","metadata":{"affected_users":True}})
        invalid=await self.worker.on_fetch(SimpleNamespace(method="POST",url="https://desk.test/api/tickets",text=lambda:_async_value(body),headers={"cf-connecting-ip":"bad-meta"}),env)
        self.assertEqual(invalid.status,400)
        self.worker._RATE_BUCKETS.clear()
        request=SimpleNamespace(method="POST",url="https://desk.test/api/tickets",headers={"cf-connecting-ip":"limited-client"})
        for _ in range(self.worker._RATE_LIMIT):
            self.assertNotEqual((await self.worker.on_fetch(request,SimpleNamespace())).status,429)
        limited=await self.worker.on_fetch(request,SimpleNamespace())
        self.assertEqual(limited.status,429)

    async def test_knowledge_search_and_simulated_reset_api_workflow(self):
        env=SimpleNamespace(DB=FakeD1())
        knowledge=await self.worker.on_fetch(SimpleNamespace(method="GET",url="https://desk.test/api/knowledge?q=VPN"),env)
        self.assertEqual(knowledge.status,200)
        self.assertGreaterEqual(len(json.loads(knowledge.body)["articles"]),1)
        request_body=json.dumps({"employee_id":"E1001"})
        created=await self.worker.on_fetch(SimpleNamespace(method="POST",url="https://desk.test/api/password-reset",text=lambda:_async_value(request_body),headers={"cf-connecting-ip":"reset-client"}),env)
        self.assertEqual(created.status,201)
        request_id=json.loads(created.body)["id"]
        approved_body=json.dumps({"approver":"Examiner"})
        approved=await self.worker.on_fetch(SimpleNamespace(method="POST",url=f"https://desk.test/api/password-reset/{request_id}/approve",text=lambda:_async_value(approved_body),headers={"cf-connecting-ip":"approval-client"}),env)
        result=json.loads(approved.body)
        self.assertEqual(approved.status,200)
        self.assertTrue(result["simulation_only"])
        self.assertEqual(result["status"],"simulated_complete")
        overview=await self.worker.on_fetch(SimpleNamespace(method="GET",url="https://desk.test/api/overview"),env)
        self.assertTrue(any(event["event_type"]=="reset_simulated_after_approval" for event in json.loads(overview.body)["audit"]))

async def _async_value(value): return value

if __name__ == "__main__": unittest.main()
