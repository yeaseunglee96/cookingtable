import json
from pathlib import Path
import unittest

HERE=Path(__file__).resolve().parent


class PolicyTests(unittest.TestCase):
    def test_training_clips_cannot_be_current_model_validation(self):
        p=json.loads((HERE/'eligibility.json').read_text())
        for r in p['records']:
            if r['lora_split']=='train':self.assertFalse(r['evaluation_for_current_lora_allowed'])

    def test_absent_observational_fields_are_not_fabricated(self):
        for f in (HERE/'normalized').glob('*.json'):
            for row in json.loads(f.read_text()):
                self.assertFalse({'verb','object','state','visibility'} & row.keys())
                self.assertFalse(row['human_reviewed'])

    def test_known_bad_and_nonblind_do_not_enter_reference(self):
        p=json.loads((HERE/'eligibility.json').read_text())
        for r in p['records']:
            if r['clip'] in ['ai100-6eab907d3cf8','ai100-4faa3228af34']:
                self.assertFalse(r['conditional_action_reference'])


if __name__=='__main__':unittest.main()
