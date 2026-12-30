import sys
import unittest
from pathlib import Path
from PIL import Image
BASE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE/"scripts"))
from material_shadow import Shadow, eligible_by_evidence, ANCHORS, ART_WITH_STATUS, COLS, ROWS

class MaterialShadowTests(unittest.TestCase):
    def setUp(self):
        self.model=Shadow(BASE/"assets/material-shadow-p30")
        self.page=Image.new("RGB",(720,332))
        for box,ref in zip(ANCHORS,self.model.anchors):
            self.page.paste(ref,box[:2])
        self.page.paste(self.model.glyphs["sun"][1],
                        (COLS[0]+ART_WITH_STATUS[0],ROWS[0]+ART_WITH_STATUS[1]))

    def test_does_not_select_from_card_face(self):
        result=self.model.compare(self.page,self.page.copy())
        self.assertEqual(result["proposals"],[(0,0,"sun")])
        self.assertEqual(eligible_by_evidence(result,{}),[])
        v=dict(kind="sun",stars=1,level=1,stored_xp=0,new_from_verified_draw=True,
               kept_copy_elsewhere=True,locked=False,in_use=False)
        self.assertEqual(eligible_by_evidence(result,{(0,0):v}),[(0,0,"sun")])
        for k,bad in [('stored_xp',2082500),('locked',True),('in_use',True),
                      ('level',2),('kept_copy_elsewhere',False),('new_from_verified_draw',False)]:
            self.assertEqual(eligible_by_evidence(result,{(0,0):dict(v,**{k:bad})}),[])

    def test_rejects_changed_and_bad_frames(self):
        blank=Image.new("RGB",self.page.size)
        self.assertEqual(self.model.compare(self.page,blank)["state"],"unverified_page")
        moved=self.page.copy()
        a,b,c,d=ART_WITH_STATUS
        moved.paste((0,0,0),(COLS[0]+a,ROWS[0]+b,COLS[0]+c,ROWS[0]+d))
        self.assertEqual(self.model.compare(self.page,moved)["proposals"],[])
