import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from pending_journal import PendingJournal
from local_batch import Review, execute

class JournalRecovery(unittest.TestCase):
    def test_restart_blocks_before_any_game_action(self):
        with TemporaryDirectory() as temp:
            path=Path(temp)/"batch.json"
            first=PendingJournal(path)
            review=Review("dark-38",("copy-1",),1000,1500)
            self.assertTrue(first("pending",review))
            restarted=PendingJournal(path)
            result=execute(object(),[],review,recognize_result=None,read_final=None,journal=restarted)
            self.assertEqual(result["reason"],"prior_batch_pending_observe_only")
            self.assertFalse(restarted("pending",review))
            self.assertFalse(restarted("complete",{"target_key":"wrong","level":38,"xp":1000}))
            self.assertTrue(restarted("complete",{"target_key":"dark-38","level":38,"xp":1000}))
            self.assertTrue(restarted("pending",review))

    def test_corrupt_checkpoint_fails_closed(self):
        with TemporaryDirectory() as temp:
            path=Path(temp)/"batch.json"
            path.write_text("{broken")
            result=execute(object(),[],None,recognize_result=None,read_final=None,journal=PendingJournal(path))
            self.assertEqual(result["reason"],"checkpoint_unreadable")

    def test_callback_follows_durable_receipt_and_never_fires_for_invalid_or_duplicate(self):
        with TemporaryDirectory() as temp:
            path=Path(temp)/"batch.json"
            events=[]
            def notify(event):
                disk=PendingJournal(path).load()
                events.append((event,disk["state"],disk["receipt_id"]))
            journal=PendingJournal(path,on_complete=notify)
            review=Review("dark-48-a",("copy-1",),1000,1500)
            self.assertTrue(journal("pending",review))
            self.assertFalse(journal("complete",{"target_key":"other","level":48,"xp":1000}))
            self.assertEqual(events,[])
            receipt={"target_key":"dark-48-a","level":48,"xp":2000}
            self.assertTrue(journal("complete",receipt))
            self.assertFalse(journal("complete",receipt))
            PendingJournal(path,on_complete=notify).load()
            self.assertEqual(len(events),1)
            event,state,receipt_id=events[0]
            self.assertEqual(state,"complete")
            self.assertEqual(event,dict(receipt,event="fgo.ce.batch_completed",receipt_id=receipt_id))

    def test_callback_failure_does_not_undo_or_repeat_confirmed_batch(self):
        with TemporaryDirectory() as temp:
            path=Path(temp)/"batch.json"
            def notify(event):
                raise RuntimeError("supervisor unavailable")
            journal=PendingJournal(path,on_complete=notify)
            self.assertTrue(journal("pending",Review("dark-48-b",("copy-1",),1000,1500)))
            self.assertTrue(journal("complete",{"target_key":"dark-48-b","level":48,"xp":1000}))
            self.assertTrue(journal.callback_failed)
            self.assertEqual(PendingJournal(path).load()["state"],"complete")
