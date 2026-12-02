const test = require('node:test');
const assert = require('node:assert/strict');
const csv = require('../tools/dataset/label_csv.js');
test('Korean labels, commas, quotes and multiline labels survive CSV round trip', () => {
 const input=[{start_s:5,end_s:21.21,label:'기름 두르기'},{start_s:21.21,end_s:25.53,label:'마늘, "넣기"\n확인'}];
 assert.deepEqual(csv.parse('\uFEFF'+csv.encode(input)),input);
});
test('CRLF and adjacent boundaries preserve numeric times', () => {
 assert.deepEqual(csv.parse('start_s,end_s,label\r\n0.000,1.000,첫 동작\r\n1.000,2.000,다음 동작\r\n'),[{start_s:0,end_s:1,label:'첫 동작'},{start_s:1,end_s:2,label:'다음 동작'}]);
});
test('reject wrong headers, missing times, extra columns and broken quotes', () => {
 for(const text of ['start,end,label\n0,1,x','start_s,end_s,label\n,1,x','start_s,end_s,label\n0,1,x,y','start_s,end_s,label\n0,1,"open']) assert.throws(()=>csv.parse(text));
});
