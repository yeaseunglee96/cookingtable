const assert=require('node:assert/strict');
const syntax=require('./web/syntax.js');
const cases=[
 ['Service.java','public record X(String text) { /* a\n b */ return "<script>alert(1)</script>"; }'],
 ['V3.sql',"-- no SQL execution\nSELECT count(*) FROM run WHERE value=12.5;"],
 ['Panel.tsx','export const Panel = () => <div title="x">{value}</div>;'],
 ['worker.py','def worker():\n    # private text stays text\n    return """line1\nline2"""'],
 ['x.json','{"raw":"<img src=x onerror=alert(1)>","ok":null}'],
 ['x.md','```js\nconst n=1;\n```\nplain text'],
 ['x.xml','<!-- multiline\ncomment -->\n<element value="&amp;"/>']
];
for(const [path,text] of cases){
 assert.equal(syntax.tokenize(text,path).map(t=>t.text).join(''),text,path+' exact raw token reconstruction');
 assert.equal(syntax.lines(text,path).map(row=>row.map(t=>t.text).join('')).join('\n'),text,path+' exact line reconstruction');
 for(const t of syntax.tokenize(text,path))assert.match(t.kind,/^(plain|comment|string|number|keyword|type|function|punctuation)$/);
}
assert.equal(syntax.language('Screen.tsx'),'TSX');
assert.ok(syntax.tokenize('/* first\nsecond */ public class X {}','x.java').some(t=>t.kind==='comment'&&t.text.includes('\n')));
const malicious='<img src=x onerror=alert(1)>';
assert.equal(syntax.tokenize(malicious,'x.html').map(x=>x.text).join(''),malicious);
console.log('7 language roundtrips, multiline scope and fixed token classes PASS; rendering must use textContent.');
