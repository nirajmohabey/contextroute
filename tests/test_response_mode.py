import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from openai import OpenAIError

from src.pipeline import ContextRouteRAG


class ResponseModeTest(unittest.TestCase):
    def setUp(self):
        with patch("src.pipeline.RetrievalSystem"), patch.dict("os.environ", {"OPENAI_API_KEY": ""}):
            self.rag = ContextRouteRAG()
        self.rag.is_initialized = True
        self.rag.retrieval_system.classify_query_intent.return_value = "GENERAL"
        self.rag.retrieval_system.search.return_value = [
            {"source_type": "documentation", "source_file": "guide.md", "content": "A sample passage."}
        ]
        self.rag.retrieval_system.get_contradictions.return_value = []

    def check_response(self, expected_model, expected_text):
        with patch("src.pipeline.contextroute_logger.log_pipeline_trace") as trace:
            result = self.rag.query("Where is the guide?", verbose=False)
        self.assertEqual(result["model_used"], expected_model)
        self.assertEqual(result["structured_response"].model_used, expected_model)
        self.assertEqual(trace.call_args.kwargs["model_used"], expected_model)
        self.assertIn(expected_text, result["response"])

    def test_no_key_uses_passages(self):
        self.check_response("retrieval-only", "A sample passage.")

    def test_provider_error_falls_back_to_passages(self):
        provider = self.rag.llm_client.client = Mock()
        provider.chat.completions.create.side_effect = OpenAIError("unavailable")
        self.check_response("retrieval-only", "A sample passage.")

    def test_empty_completion_falls_back_to_passages(self):
        provider = self.rag.llm_client.client = Mock()
        provider.chat.completions.create.return_value = SimpleNamespace(choices=[], usage=None)
        self.check_response("retrieval-only", "A sample passage.")

    def test_completion_reports_returned_model(self):
        provider = self.rag.llm_client.client = Mock()
        completion = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="Generated answer."))],
            model="test-model-version", usage=None,
        )
        provider.chat.completions.create.return_value = completion
        self.check_response("test-model-version", "Generated answer.")


if __name__ == "__main__":
    unittest.main()
