from backend.database import get_connection
from backend.passwords import hash_password


DEMO_EMAIL = "student@demo.com"
DEMO_PASSWORD = "demo123"

SAMPLE_NOTES = {
    "Cell Biology": (
        "Cell Biology\n"
        "The cell membrane is a selectively permeable barrier made mainly of a phospholipid bilayer. "
        "It controls which substances enter and leave the cell. Diffusion moves particles from a region "
        "of higher concentration to a region of lower concentration without using cellular energy. "
        "Osmosis is the movement of water through a selectively permeable membrane from a dilute solution "
        "to a more concentrated solution.\n"
        "Mitochondria are the main site of aerobic respiration. They release usable energy from glucose "
        "and contain their own DNA. Ribosomes are the sites of protein synthesis."
    ),
    "Photosynthesis": (
        "Photosynthesis\n"
        "Photosynthesis converts light energy into chemical energy stored in glucose. In plants it occurs "
        "in chloroplasts, which contain chlorophyll to absorb light. The overall process uses carbon dioxide "
        "and water to produce glucose and oxygen. Light intensity, carbon dioxide concentration, and "
        "temperature can limit the rate of photosynthesis. The light-dependent reactions capture energy "
        "and split water, releasing oxygen."
    ),
    "Ecosystems": (
        "Ecosystems\n"
        "A food chain shows how energy passes between organisms. Producers such as green plants make "
        "their own food, while consumers obtain energy by eating other organisms. Decomposers break down "
        "dead material and return nutrients to the environment. Only a fraction of energy is transferred "
        "to the next trophic level because energy is lost as heat and through life processes."
    ),
}

SAMPLE_SYLLABUS = (
    "Biology syllabus\n"
    "Cell Biology\n"
    "Photosynthesis\n"
    "Ecosystems\n"
)

SAMPLE_PAPER = (
    "Biology past paper\n"
    "1. Explain the role of the cell membrane.\n"
    "2. Describe the process of photosynthesis.\n"
    "3. Explain how energy moves through ecosystems.\n"
    "4. Compare diffusion and osmosis in cell biology.\n"
)


def seed_demo():
    with get_connection() as connection:
        connection.execute(
            "INSERT OR IGNORE INTO users(email, password_hash, name) VALUES (?, ?, ?)",
            (DEMO_EMAIL, hash_password(DEMO_PASSWORD), "Alex Morgan"),
        )
        user = connection.execute("SELECT id FROM users WHERE email = ?", (DEMO_EMAIL,)).fetchone()
        user_id = user["id"]
        existing = connection.execute("SELECT COUNT(*) FROM documents WHERE user_id = ?", (user_id,)).fetchone()[0]
        if existing:
            return

        for filename, doc_type, content in (
            ("Biology_Syllabus.txt", "syllabus", SAMPLE_SYLLABUS),
            ("Biology_Study_Notes.txt", "notes", "\n\n".join(SAMPLE_NOTES.values())),
            ("Biology_Past_Paper.txt", "past_paper", SAMPLE_PAPER),
        ):
            cursor = connection.execute(
                "INSERT INTO documents(user_id, filename, doc_type) VALUES (?, ?, ?)",
                (user_id, filename, doc_type),
            )
            document_id = cursor.lastrowid
            sections = content.split("\n\n")
            connection.executemany(
                """
                INSERT INTO chunks(document_id, user_id, content, page_number, section_heading)
                VALUES (?, ?, ?, ?, ?)
                """,
                [(document_id, user_id, text.strip(), index + 1, filename.replace("_", " ").replace(".txt", ""))
                 for index, text in enumerate(sections) if text.strip()],
            )
        for topic, frequency in (("Cell Biology", 2), ("Photosynthesis", 1), ("Ecosystems", 1)):
            connection.execute(
                "INSERT OR IGNORE INTO topics(user_id, name, exam_frequency) VALUES (?, ?, ?)",
                (user_id, topic, frequency),
            )
        connection.execute(
            "INSERT OR IGNORE INTO plans(user_id, days_available, hours_per_day) VALUES (?, 5, 2)",
            (user_id,),
        )


if __name__ == "__main__":
    from backend.database import initialize_database

    initialize_database()
    seed_demo()
