"""Basic automated tests for BarangayConnect OOP requirements."""
import json
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from models import Record, Appointment, ServiceRequest
from manager import RecordManager
from exceptions import DuplicateRecordError, RecordNotFoundError, FileOperationError


class BarangayProjectTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.data_file = str(Path(self.temp.name) / "test_data.json")
        self.manager = RecordManager(self.data_file)
        self.future = (date.today() + timedelta(days=2)).isoformat()

    def tearDown(self):
        self.temp.cleanup()

    def test_abstract_base_class(self):
        with self.assertRaises(TypeError):
            Record("ID-1", "Resident", "Clearance", self.future)

    def test_create_read_update_delete_and_persistence(self):
        record = Appointment("APT-1", "Resident One", "Meeting", self.future,
                             "Pending", "Test", "resident@example.com")
        self.manager.add_record(record)
        self.assertEqual(self.manager.find_record("APT-1").status, "Pending")
        self.manager.update_status("APT-1", "Approved")
        self.assertEqual(self.manager.find_record("APT-1").status, "Approved")
        reloaded = RecordManager(self.data_file)
        self.assertEqual(reloaded.find_record("APT-1").status, "Approved")
        self.manager.delete_record("APT-1")
        self.assertIsNone(self.manager.find_record("APT-1"))

    def test_duplicate_id_is_rejected(self):
        self.manager.add_record(ServiceRequest("REQ-1", "Resident", "Clearance", self.future))
        with self.assertRaises(DuplicateRecordError):
            self.manager.add_record(Appointment("REQ-1", "Resident", "Meeting", self.future))

    def test_private_attributes_and_validation(self):
        record = Appointment("APT-2", "Resident", "Meeting", self.future)
        self.assertFalse(hasattr(record, "__name"))
        with self.assertRaises(ValueError):
            record.name = ""

    def test_search_and_owner_filter(self):
        self.manager.add_record(Appointment("APT-3", "Jane Resident", "Kapitan Meeting",
                                            self.future, owner_email="jane@example.com"))
        self.assertEqual(len(self.manager.search_records("kapitan", "jane@example.com")), 1)
        self.assertEqual(len(self.manager.view_records("other@example.com")), 0)

    def test_missing_file_is_created_and_corrupt_file_handled(self):
        self.assertTrue(Path(self.data_file).exists())
        Path(self.data_file).write_text("{broken json", encoding="utf-8")
        recovered = RecordManager(self.data_file)
        self.assertEqual(recovered.records, [])
        self.assertTrue(Path(self.data_file + ".corrupt").exists())
        self.assertTrue(Path(self.data_file).exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
