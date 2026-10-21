import json
import unittest
from app.services.companion_project import ProjectRequest, parse_proposal, source_path


def request(**kw):
    return ProjectRequest.model_validate({"objective":"Change the title", "files":[
        {"path":"index.html","content":"<h1>Old</h1>"}],
        "idempotency_key":"12345678-1234-1234-1234-123456789abc", **kw})


def proposal():
    return {"summary":"Update visible title", "changes":[
        {"path":"index.html","content":"<h1>New</h1>"}],
        "tests":[{"page":"index.html","selector":"h1","expected_text":"New"}]}


class ProjectBudgetTests(unittest.TestCase):
    def test_zero_spend_point_ten_budget_caps_real_request_and_output(self):
        from types import SimpleNamespace as Obj
        from app.services.companion_project import project_request_budget
        settings=Obj(ai_agent_max_total_cost_microusd=250000,
            ai_agent_global_daily_budget_microusd=300000,
            ai_agent_global_monthly_budget_microusd=3000000,
            ai_agent_per_agent_daily_budget_microusd=100000)
        policy=Obj(max_cost_microusd=5000000,max_output_tokens=4096)
        model=Obj(max_output_tokens=4096,input_cost_microusd_per_1k=5000,output_cost_microusd_per_1k=30000)
        def cost(**kw):
            return (kw['input_tokens']*kw['input_rate_per_1k']+kw['output_tokens']*kw['output_rate_per_1k']+999)//1000
        for spent in (0,10000,90000):
            snapshot=Obj(global_daily_spend_microusd=spent,global_monthly_spend_microusd=spent,agent_daily_spend_microusd=spent)
            ceiling,tokens=project_request_budget(settings,policy,model,snapshot,100,cost)
            self.assertEqual(ceiling,100000-spent)
            self.assertLess(tokens,4096)
            self.assertLessEqual(cost(input_tokens=100,output_tokens=tokens,input_rate_per_1k=5000,output_rate_per_1k=30000),ceiling)
        snapshot.agent_daily_spend_microusd=100000
        with self.assertRaises(ValueError):project_request_budget(settings,policy,model,snapshot,100,cost)
        snapshot.agent_daily_spend_microusd=0
        with self.assertRaises(ValueError):project_request_budget(settings,policy,model,snapshot,100000,cost)
        self.assertEqual(settings.ai_agent_per_agent_daily_budget_microusd,100000)


class ProjectContractTests(unittest.TestCase):
    def test_paths_refuse_escape_secrets_and_windows_devices(self):
        for name in ["../x.js","a/../x.html","/x.js","a\\x.js",".env",
                     "a/.git/x.js","NUL.js","a//x.css","https://a/x.js","a.json"]:
            with self.subTest(name=name), self.assertRaises(ValueError): source_path(name)

    def test_only_complete_bounded_json_proposals_are_accepted(self):
        self.assertEqual(parse_proposal(json.dumps(proposal()),request()).changes[0].content,"<h1>New</h1>")
        for text in ["```json\n"+json.dumps(proposal())+"\n```",json.dumps({**proposal(),"command":"npm test"})]:
            with self.assertRaises(ValueError): parse_proposal(text,request())
        with self.assertRaises(ValueError): request(files=[{"path":"x.js","content":"x"*32769}])
        with self.assertRaises(ValueError): request(files=[{"path":"x.js","content":"x"},{"path":"X.js","content":"y"}])

    def test_repairs_keep_the_original_paths_and_postconditions(self):
        original=proposal()
        req=request(repair_paths=["index.html"],tests=original["tests"],failures=["DOM failed"],
            repair_of="12345678-1234-1234-1234-123456789abc")
        self.assertEqual(parse_proposal(json.dumps(original),req).tests,req.tests)
        for changed in [{**original,"changes":[{"path":"other.js","content":"1"}]},
                        {**original,"tests":[{**original["tests"][0],"expected_text":"Old"}]}]:
            with self.assertRaises(ValueError):parse_proposal(json.dumps(changed),req)
        with self.assertRaises(ValueError): request(repair_paths=["index.html"])

    def test_tests_must_target_a_real_html_page_in_the_scoped_copy(self):
        p=proposal();p["tests"][0]["page"]="missing.html"
        with self.assertRaises(ValueError):parse_proposal(json.dumps(p),request())
