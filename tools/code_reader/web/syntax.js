/* Conservative lexical colours only. Tokens are always rendered with textContent, never HTML. */
(function(root){
 'use strict';
 const keywords=new Set(('abstract and as assert async await boolean break case catch class const continue def default delete do double else enum except export extends false final finally float for from function if implements import in instanceof int interface is lambda let long native new none not null of or package pass private protected public raise record return select from where join on insert into values update set create table alter add column references primary key check with group by order limit distinct count true try type typeof undefined union using var void volatile when while yield').split(' '));
 const extensions={js:'JavaScript',jsx:'JSX',ts:'TypeScript',tsx:'TSX',java:'Java',sql:'SQL',py:'Python',json:'JSON',html:'HTML',xml:'XML',css:'CSS',md:'Markdown',properties:'Properties'};
 function language(path){return extensions[path.split('.').pop().toLowerCase()]||'Text';}
 function tokenize(text,path){
  const lang=language(path),python=lang==='Python',sql=lang==='SQL';
  // Whole slices keep multi-line comment/string boundaries across displayed rows.
  const hash=python||lang==='Properties'?'#[^\\n]*|':'';
  const dash=sql?'--[^\\n]*|':'';
  const pattern=new RegExp(hash+dash+'/\\*[\\s\\S]*?(?:\\*/|$)|//[^\\n]*|<!--[^]*?(?:-->|$)|"""[^]*?(?:"""|$)|\'\'\'[^]*?(?:\'\'\'|$)|"(?:[^"\\\\]|\\\\[^])*"|\'(?:[^\'\\\\]|\\\\[^])*\'|`(?:[^`\\\\]|\\\\[^])*`|\\b\\d+(?:\\.\\d+)?\\b|[A-Za-z_$][\\w$]*|\\s+|[^]','gy');
  const tokens=[];let match;
  while((match=pattern.exec(text))!==null){
   const value=match[0];let kind='plain';
   if(value.startsWith('/*')||value.startsWith('//')||value.startsWith('<!--')||(python&&value.startsWith('#'))||(sql&&value.startsWith('--'))||lang==='Properties'&&value.startsWith('#'))kind='comment';
   else if(/^['"`]/.test(value))kind='string';
   else if(/^\d/.test(value))kind='number';
   else if(keywords.has(value.toLowerCase()))kind='keyword';
   else if(/^[A-Z][\w$]*$/.test(value))kind='type';
   else if(/^[A-Za-z_$]/.test(value)&&/^\s*\(/.test(text.slice(pattern.lastIndex)))kind='function';
   else if(/^[{}()[\];,.<>:=+*/!?&|%-]$/.test(value))kind='punctuation';
   const previous=tokens[tokens.length-1];if(previous&&previous.kind===kind)previous.text+=value;else tokens.push({text:value,kind});
  }
  return tokens;
 }
 function lines(text,path){
  const result=[[]];
  for(const token of tokenize(text,path)){
   const parts=token.text.split('\n');
   parts.forEach((part,i)=>{if(i)result.push([]);if(part)result[result.length-1].push({text:part,kind:token.kind});});
  }
  return result;
 }
 const api={language,tokenize,lines};if(typeof module==='object'&&module.exports)module.exports=api;else root.ReaderSyntax=api;
})(typeof window==='object'?window:{});
