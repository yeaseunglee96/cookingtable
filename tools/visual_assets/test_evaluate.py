import io,json,tempfile,unittest,urllib.error
from pathlib import Path
from unittest.mock import patch
import evaluate as e

class Response:
 status=200
 def __enter__(self):return self
 def __exit__(self,*args):pass
 def read(self):return json.dumps({'modelVersion':'reported-test-model','responseId':'test-response','usageMetadata':{'promptTokenCount':4,'totalTokenCount':9},'candidates':[{'finishReason':'STOP','content':{'parts':[{'text':json.dumps({'summary':'관계 설명','entities':[],'relations':[],'reading_order':[],'runtime_claim':'알 수 없음','uncertainties':[],'possible_misreadings':[]})}]}}]}).encode()

class EvaluationContract(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.records=self.root/'records';self.records.mkdir()
  e.write(self.records/'protocol.json',{'prompt_sha256':e.sha(e.PROMPT.encode())})
  self.image=self.root/'opaque.png';self.image.write_bytes(b'PNG fixture; no real API call')
  self.scope=patch.multiple(e,ROOT=self.root,RECORDS=self.records);self.scope.start()
  self.secret=patch.object(e,'key',return_value='private-test-key');self.secret.start()
 def tearDown(self):self.secret.stop();self.scope.stop();self.tmp.cleanup()
 def test_only_image_and_neutral_questions_are_sent_and_receipt_is_saved(self):
  with patch.object(e.urllib.request,'urlopen',return_value=Response()) as request:
   receipt=e.evaluate(self.image,'first')
  payload=json.loads(request.call_args.args[0].data)
  self.assertEqual(len(payload['contents']),1)
  self.assertEqual(len(payload['contents'][0]['parts']),2)
  self.assertEqual(payload['contents'][0]['parts'][0]['text'],e.PROMPT)
  self.assertNotIn('systemInstruction',payload);self.assertNotIn('cachedContent',payload)
  self.assertEqual(receipt['state'],'accepted');self.assertEqual(receipt['requested_model'],'gemini-3.8-flash');self.assertEqual(receipt['actual_model'],'reported-test-model')
  self.assertIsNone(receipt['actual_thinking']);self.assertIsNone(receipt['billed_cost'])
  self.assertTrue((self.records/'responses/first.raw.json').exists())
  self.assertNotIn('private-test-key',(self.records/'responses/first.json').read_text(encoding='utf-8'))
 def test_duplicate_run_and_exhausted_budget_do_not_send_requests(self):
  with patch.object(e.urllib.request,'urlopen',return_value=Response()) as request:
   e.evaluate(self.image,'first')
   with self.assertRaises(RuntimeError):e.evaluate(self.image,'first')
   self.assertEqual(request.call_count,1)
  e.write(self.records/'calls.json',[{'run':str(i)} for i in range(12)])
  with patch.object(e.urllib.request,'urlopen') as request:
   with self.assertRaises(RuntimeError):e.evaluate(self.image,'thirteenth')
   request.assert_not_called()
 def test_quota_error_is_saved_redacted_and_never_retried(self):
  error=urllib.error.HTTPError('https://example.invalid',429,'quota',{},io.BytesIO(b'{"error":"private-test-key"}'))
  with patch.object(e.urllib.request,'urlopen',side_effect=error) as request:
   with self.assertRaises(RuntimeError):e.evaluate(self.image,'quota')
   self.assertEqual(request.call_count,1)
  receipt=json.loads((self.records/'responses/quota.json').read_text(encoding='utf-8'))
  self.assertEqual(receipt['http_status'],429);self.assertEqual(receipt['state'],'failed');self.assertTrue(receipt['redacted'])
  self.assertNotIn('private-test-key',(self.records/'responses/quota.raw.json').read_text(encoding='utf-8'))

if __name__=='__main__':unittest.main()
