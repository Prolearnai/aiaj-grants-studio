import unittest, tempfile, pathlib, os
from unittest.mock import patch
from worker import verify_row, approved, claim
class Controls(unittest.TestCase):
    def test_exact_readback(self):
        self.assertEqual(verify_row(["x"]*8,["x"]*8),"VERIFIED")
        with self.assertRaises(RuntimeError): verify_row(["x"]*8,["y"]*8)
    def test_default_disabled(self):
        with patch.dict(os.environ,{},clear=True):
            with self.assertRaises(RuntimeError): approved(b"",{})
    def test_missing_evidence(self):
        with patch.dict(os.environ,{"GRANTS_LIVE_SUBMIT":"yes"}):
            with self.assertRaises(RuntimeError): approved(b"",{})
    def test_duplicate_lock(self):
        with tempfile.TemporaryDirectory() as d:
            m={"applicant":"synthetic","opportunity":"synthetic","cycle":"test"}
            claim(pathlib.Path(d),m)
            with self.assertRaises(FileExistsError): claim(pathlib.Path(d),m)
if __name__=="__main__": unittest.main()
