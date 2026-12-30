"""A single-batch write-ahead fence. Call only while holding the runner lock."""
import json
import os
from dataclasses import asdict
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4


class PendingJournal:
    def __init__(self,path,*,on_complete=None):
        """Optional local notification after the completion is durable.

        The observer runs while the caller holds the runner lock. It must only
        notify or enqueue, not touch the game, acquire the lock, or submit.
        On failure the game batch remains complete and recoverable via load().
        """
        if on_complete is not None and not callable(on_complete):
            raise TypeError("on_complete must be callable")
        self.path=Path(path)
        self.on_complete=on_complete
        self.callback_failed=False

    def load(self):
        try:
            value=json.loads(self.path.read_text())
        except FileNotFoundError:
            return {}
        if not isinstance(value,dict) or value.get("state") not in ("pending","complete"):
            raise ValueError("invalid checkpoint, do not submit")
        return value

    def _write(self,value):
        temp=None
        try:
            with NamedTemporaryFile("w",dir=self.path.parent,delete=False) as f:
                temp=Path(f.name)
                json.dump(value,f,ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temp,self.path)
            fd=os.open(self.path.parent,os.O_RDONLY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)

    def __call__(self,state,payload):
        try:
            old=self.load()
            if state=="pending" and old.get("state")!="pending":
                value={"state":"pending","receipt_id":uuid4().hex,"review":asdict(payload)}
            elif state=="complete" and old.get("state")=="pending":
                review=old["review"]
                if (payload.get("target_key")!=review["target_key"] or
                        type(payload.get("level")) is not int or payload["level"]<1 or
                        type(payload.get("xp")) is not int or
                        not 0<payload["xp"]<=review["expected_base_xp"]*3):
                    return False
                value={"state":"complete","receipt_id":old.get("receipt_id") or uuid4().hex,"review":review,"actual":payload}
            else:
                return False
            self._write(value)
            if state=="complete" and self.on_complete is not None:
                self.callback_failed=False
                event={"event":"fgo.ce.batch_completed","receipt_id":value["receipt_id"],
                       "target_key":payload["target_key"],"level":payload["level"],"xp":payload["xp"]}
                try:
                    self.on_complete(event)
                except Exception:
                    self.callback_failed=True
            return True
        except (OSError,ValueError,TypeError,AttributeError,KeyError):
            return False
