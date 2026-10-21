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
