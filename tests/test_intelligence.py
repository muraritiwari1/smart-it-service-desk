import unittest
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from engine.intelligence import CLASSIFIER, analyze_request, jaccard, tfidf_rank
from services.demo import ARTICLES, DemoService, SCENARIOS
from engine.evaluation import evaluate

class IntelligenceTests(unittest.TestCase):
    def test_scenario_categories(self):
        for name, text, expected in SCENARIOS:
            with self.subTest(name=name): self.assertEqual(CLASSIFIER.predict(text), expected)
    def test_duplicate_similarity(self):
        self.assertEqual(jaccard("vpn failure", "vpn failure"), 1)
        self.assertLess(jaccard("vpn failure", "broken laptop"), .55)
    def test_retrieval_ranks_matching_article(self):
        self.assertEqual(tfidf_rank("VPN remote connection", ARTICLES)[0][0]["id"], "kb-vpn")
    def test_submission_creates_unknown_ticket_and_flags_duplicate(self):
        service=DemoService(); first=service.submit("VPN outage", "VPN outage cannot connect remotely")
        duplicate=service.submit("VPN outage again", "VPN outage cannot connect remotely")
        unknown=service.submit("Mystery", "A completely unusual workflow failure")
        self.assertIsNotNone(first["ticket"]); self.assertEqual(duplicate["duplicate_of"],first["ticket"]["id"])
        self.assertEqual(unknown["action"],"create_ticket"); self.assertEqual(len(service.tickets),3)

    def test_vpn_with_relevant_article_stays_self_service_without_duplicate(self):
        service=DemoService()
        result=service.submit("VPN connection", "VPN remote access tunnel cannot connect from home")
        self.assertEqual(result["category"],"network")
        self.assertEqual(result["action"],"suggest_solution")
        self.assertEqual(result["article"]["id"],"kb-vpn")
        self.assertNotIn("ticket",result)
    def test_reset_requires_approval_and_records_history(self):
        service=DemoService(); request=service.reset_request("E1001")
        self.assertEqual(request["status"],"pending_approval")
        self.assertEqual(service.approve_reset(request["id"],"Examiner")["status"],"simulated_complete")
        self.assertEqual(service.approve_reset(request["id"],"Examiner")["error"],"Request is not awaiting approval")
        self.assertEqual(len(service.audit),2)
    def test_evaluation_computes_metrics(self):
        metrics=evaluate(); self.assertEqual(metrics["scenario_count"],8)
        # The locked held-out corpus intentionally exposes abstentions instead
        # of asserting an inflated target accuracy.
        self.assertAlmostEqual(metrics["classification_accuracy"],5/7)
        self.assertGreater(metrics["knowledge_retrieval_accuracy"],.9)
        self.assertIn("per_class",metrics)
        self.assertGreater(metrics["evaluation_runtime_ms"],0)
        self.assertIn("not Cloudflare Worker CPU",metrics["runtime_note"])
        self.assertEqual(metrics["knowledge_retrieval_hit_rate_at_3"],1)
        self.assertEqual(metrics["priority_accuracy"],1)
        self.assertEqual(metrics["password_reset_workflow_success_rate"],1)
        self.assertEqual(metrics["ticket_creation_success_rate"],1)

    def test_classifier_reports_confidence_and_abstains_on_unrelated_text(self):
        label, confidence, probabilities=CLASSIFIER.predict_with_confidence("Okta SSO account locked")
        self.assertEqual(label,"identity_access")
        self.assertGreater(confidence,.5)
        self.assertAlmostEqual(sum(probabilities.values()),1)
        self.assertEqual(CLASSIFIER.predict("purple elephant under a moon"),"unknown")

    def test_security_and_broad_outage_route_to_human(self):
        security=analyze_request("I clicked phishing email and exposed a credential")
        outage=analyze_request("critical production outage affects everyone",metadata={"service_criticality":"critical","affected_users":80})
        self.assertEqual(security["priority"],"critical")
        self.assertEqual(security["action"],"create_ticket")
        self.assertEqual(outage["priority"],"critical")
        self.assertEqual(outage["action"],"create_ticket")
        explicit=analyze_request("single employee application issue",metadata={"impact":"critical"})
        self.assertEqual(explicit["priority"],"critical")
        self.assertEqual(explicit["action"],"create_ticket")

    def test_duplicate_candidates_are_hints_not_auto_merge(self):
        previous={"id":"t-1","description":"VPN tunnel disconnects for remote work","status":"open"}
        result=analyze_request("Remote VPN tunnel disconnects when working remotely",[previous])
        self.assertEqual(result["duplicate_of"],"t-1")
        self.assertEqual(result["action"],"create_ticket")
        self.assertTrue(result["duplicate_candidates"])

if __name__=="__main__": unittest.main()
