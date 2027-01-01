import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from server import Companion, Store


class WorkshopUpgrade(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = Store(self.root / 'universe.sqlite3')

    def legacy(self, source='Genesis starter'):
        with self.store.connect() as db:
            db.execute('INSERT INTO entities VALUES (?,?,?,?,?)',
                       ('rachel', 'RACHEL', 'Projektfigur', 'Alt', source))
        self.store.remember('rachel', 'user', 'Vorher')

    def test_existing_installation(self):
        self.legacy()
        before = self.store.history('rachel')
        app = Companion(self.root)
        self.assertEqual(app.store.entity('workshop')['name'], 'WERKSTATT')
        self.assertEqual(app.store.history('workshop'), before)
        self.assertNotIn('rachel', [e['id'] for e in app.store.entities()])

    def test_both_histories_survive_repeated_start(self):
        self.legacy()
        self.store.remember('workshop', 'assistant', 'Danach')
        self.store.remember('jarvis', 'user', 'Unabhängig')
        self.store.remember('rachel', 'user', 'Weiter')
        for _ in range(2):
            app = Companion(self.root)
            self.assertEqual([m['content'] for m in app.store.history('workshop')],
                             ['Vorher', 'Danach', 'Weiter'])
            self.assertEqual(app.store.history('rachel'), [])
            self.assertEqual(len(app.store.history('jarvis')), 1)

    def test_foreign_profile_is_separate(self):
        self.legacy('Eigener Import')
        app = Companion(self.root)
        self.assertEqual(app.store.entity('rachel')['source'], 'Eigener Import')
        self.assertEqual(len(app.store.history('rachel')), 1)
        self.assertEqual(app.store.history('workshop'), [])

    def test_failed_upgrade_rolls_back(self):
        self.legacy()
        with self.store.connect() as db:
            db.execute("""CREATE TRIGGER reject_move BEFORE UPDATE OF entity ON memories
                          BEGIN SELECT RAISE(ABORT, 'test'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            Companion(self.root)
        self.assertEqual(self.store.entity('rachel')['name'], 'RACHEL')
        self.assertEqual(len(self.store.history('rachel')), 1)
        self.assertNotIn('workshop', [e['id'] for e in self.store.entities()])


    def test_foreign_target_does_not_absorb_legacy_history(self):
        self.legacy()
        with self.store.connect() as db:
            db.execute('INSERT INTO entities VALUES (?,?,?,?,?)',
                       ('workshop', 'Custom', 'npc', 'Independent', 'Local'))
        app = Companion(self.root)
        self.assertEqual(app.store.entity('workshop')['name'], 'Custom')
        self.assertEqual(app.store.history('workshop'), [])
        self.assertEqual(len(app.store.history('rachel')), 1)
