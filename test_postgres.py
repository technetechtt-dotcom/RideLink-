import os
import unittest

@unittest.skipUnless(os.getenv("DATABASE_URL"), "PostgreSQL test database required")
class PostgreSQLTest(unittest.TestCase):
    def test_migration_and_transaction(self):
        from server import init, db
        init()
        init()
        with db() as c:
            self.assertEqual(c.execute("SELECT 1").fetchone()[0], 1)
            self.assertTrue(c.execute("SELECT version FROM schema_versions WHERE version=1").fetchone())
            c.execute("BEGIN IMMEDIATE")
            self.assertEqual(c.execute("SELECT max(0, -1)").fetchone()[0], 0)
