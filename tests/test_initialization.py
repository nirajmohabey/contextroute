import unittest
from unittest.mock import patch

from src.pipeline import ContextRouteRAG
from src.utils.data_loader import Document


class InitializationTest(unittest.TestCase):
    def setUp(self):
        with patch("src.pipeline.RetrievalSystem"), patch("src.pipeline.LLMClient"):
            self.rag = ContextRouteRAG()
        documents = [
            Document(name, "A searchable paragraph.", "documentation", {"file_path": name})
            for name in ("one.md", "two.md")
        ]
        self.rag.data_loader.load_documents = lambda directory, ext: (
            documents if directory.name == "documentation" else []
        )

    def test_failed_index_is_not_ready_and_can_be_retried(self):
        add = self.rag.retrieval_system.add_documents
        add.return_value = False
        self.assertFalse(self.rag.initialize())
        self.assertFalse(self.rag.is_initialized)
        self.assertEqual(self.rag.total_documents, 0)
        self.assertEqual(self.rag.document_counts["documentation"], 0)

        add.side_effect = [False, True]
        self.assertTrue(self.rag.initialize())
        self.assertEqual(self.rag.total_documents, 1)
        self.assertEqual(self.rag.document_counts["documentation"], 1)
        self.assertTrue(self.rag.initialize())
        self.assertEqual(add.call_count, 4)


if __name__ == "__main__":
    unittest.main()
