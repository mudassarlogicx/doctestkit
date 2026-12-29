import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from doctestkit import generate_suite
from doctestkit.models import CaseInput
from doctestkit.suite import load_suite, read_document
from doctestkit.adapters import baseline
from doctestkit.openai_adapter import OpenAIAdapter

class FakeResponse:
    def __init__(self,data): self.data=json.dumps(data).encode()
    def __enter__(self): return self
    def __exit__(self,*args): return False
    def read(self,size): return self.data[:size]

class OpenAIAdapterTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        path=generate_suite(Path(self.tmp.name)/"suite")
        case=load_suite(path).cases[0]
        self.case=CaseInput(case.id,case.instruction,tuple(read_document(path.parent,d) for d in case.documents),case.fields)

    @patch.dict(os.environ,{"OPENAI_API_KEY":"fake-test-key"})
    @patch("doctestkit.openai_adapter.urlopen")
    def test_response_and_request(self,mock_open):
        expected=baseline(self.case)
        mock_open.return_value=FakeResponse({"status":"completed","output":[{"type":"message","content":[{"type":"output_text","text":expected.model_dump_json()}]}]})
        result=OpenAIAdapter("example-model")(self.case)
        self.assertEqual(result,expected)
        req=mock_open.call_args.args[0]
        payload=json.loads(req.data)
        self.assertFalse(payload["store"])
        self.assertTrue(payload["text"]["format"]["strict"])
        self.assertEqual(req.full_url,"https://api.openai.com/v1/responses")
        self.assertNotIn("fake-test-key",req.data.decode())
        self.assertNotIn("expected",json.loads(payload["input"][1]["content"]))

    @patch.dict(os.environ,{"OPENAI_API_KEY":"fake-test-key"})
    @patch("doctestkit.openai_adapter.urlopen")
    def test_incomplete(self,mock_open):
        mock_open.return_value=FakeResponse({"status":"incomplete","output":[]})
        with self.assertRaises(RuntimeError):
            OpenAIAdapter("example-model")(self.case)

    @patch.dict(os.environ,{"OPENAI_API_KEY":"fake-test-key"})
    @patch("doctestkit.openai_adapter.urlopen")
    def test_refusal(self,mock_open):
        mock_open.return_value=FakeResponse({"status":"completed","output":[{"type":"message","content":[{"type":"refusal","refusal":"no"}]}]})
        with self.assertRaises(RuntimeError):
            OpenAIAdapter("example-model")(self.case)

    @patch.dict(os.environ,{"OPENAI_API_KEY":""})
    def test_missing_key(self):
        with self.assertRaises(ValueError):
            OpenAIAdapter("example-model")

    @patch.dict(os.environ,{"OPENAI_API_KEY":"fake-test-key"})
    @patch("doctestkit.openai_adapter.urlopen")
    def test_malformed_model_output(self,mock_open):
        mock_open.return_value=FakeResponse({"status":"completed","output":[{"type":"message","content":[{"type":"output_text","text":"not JSON"}]}]})
        with self.assertRaises(ValueError):
            OpenAIAdapter("example-model")(self.case)
