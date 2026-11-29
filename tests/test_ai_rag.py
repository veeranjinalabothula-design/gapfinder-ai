import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend import database
from backend.generation import generate_quiz_item
from backend import rag_engine


class RetrievalTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.storage = Path(self.temp_dir.name)
        self.patches = [
            patch.object(database, "STORAGE_DIR", self.storage),
            patch.object(database, "UPLOAD_DIR", self.storage / "uploads"),
            patch.object(database, "DB_PATH", self.storage / "study.db"),
        ]
        for item in self.patches:
            item.start()

        database.initialize_database()
        with database.get_connection() as connection:
            self.user_id = connection.execute(
                "INSERT INTO users(email, password_hash, name) VALUES (?, ?, ?)",
                ("student@test.local", "unused", "Student"),
            ).lastrowid
            other_user_id = connection.execute(
                "INSERT INTO users(email, password_hash, name) VALUES (?, ?, ?)",
                ("other@test.local", "unused", "Other"),
            ).lastrowid
            document_id = connection.execute(
                "INSERT INTO documents(user_id, filename, doc_type) VALUES (?, ?, ?)",
                (self.user_id, "biology.txt", "notes"),
            ).lastrowid
            other_document_id = connection.execute(
                "INSERT INTO documents(user_id, filename, doc_type) VALUES (?, ?, ?)",
                (other_user_id, "other.txt", "notes"),
            ).lastrowid
            connection.executemany(
                """
                INSERT INTO chunks(document_id, user_id, content, page_number, section_heading)
                VALUES (?, ?, ?, ?, ?)
                """,
                [
                    (
                        document_id,
                        self.user_id,
                        "Photosynthesis stores light energy in glucose.",
                        1,
                        "Photosynthesis",
                    ),
                    (
                        document_id,
                        self.user_id,
                        "Osmosis moves water across a permeable membrane.",
                        2,
                        "Cell Biology",
                    ),
                    (
                        other_document_id,
                        other_user_id,
                        "Photosynthesis external account private source.",
                        1,
                        "Other",
                    ),
                ],
            )

    def tearDown(self):
        for item in reversed(self.patches):
            item.stop()
        self.temp_dir.cleanup()

    def test_semantic_vectors_are_cached_and_user_scoped(self):
        def fake_embeddings(texts):
            return [
                [1.0, 0.0]
                if "photosynthesis" in text.lower() or "light energy" in text.lower()
                else [0.0, 1.0]
                for text in texts
            ]

        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}), patch.object(
            rag_engine, "_embed_texts", side_effect=fake_embeddings
        ) as embed:
            results = rag_engine.retrieve(self.user_id, "Which process stores light energy?", top_k=1)
            self.assertEqual(results[0]["section_heading"], "Photosynthesis")
            self.assertEqual(embed.call_count, 2)

            with database.get_connection() as connection:
                cached = connection.execute(
                    "SELECT COUNT(*) FROM chunks WHERE user_id = ? AND embedding IS NOT NULL",
                    (self.user_id,),
                ).fetchone()[0]
            self.assertEqual(cached, 2)

            rag_engine.retrieve(self.user_id, "light energy", top_k=1)
            self.assertEqual(embed.call_count, 3)

    def test_local_retrieval_never_returns_another_users_material(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": ""}):
            results = rag_engine.retrieve(self.user_id, "photosynthesis", top_k=5)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["filename"], "biology.txt")


class GroundedGenerationTests(unittest.TestCase):
    def test_multiple_choice_requires_four_distinct_grounded_options(self):
        generated = {
            "prompt": "Which process stores light energy?",
            "expected_answer": "Photosynthesis",
            "explanation": "The cited notes support this answer.",
            "options": ["Photosynthesis", "Osmosis", "Diffusion", "Respiration"],
        }
        source = {
            "citation": "biology.txt, page 1",
            "content": "Photosynthesis stores light energy in glucose.",
        }
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}), patch(
            "backend.generation._generate_json", return_value=generated
        ):
            result = generate_quiz_item("Photosynthesis", source, "multiple_choice")
        self.assertEqual(result["expected_answer"], "Photosynthesis")
        self.assertEqual(len(result["options"]), 4)


if __name__ == "__main__":
    unittest.main()
