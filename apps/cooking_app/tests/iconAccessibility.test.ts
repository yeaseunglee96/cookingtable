import { test } from "node:test";
import assert from "node:assert/strict";
import { build } from "esbuild";
import Module from "node:module";
import path from "node:path";
async function ui() {
 const mocks:Record<string,string>={
  "@expo/vector-icons":`export const Ionicons='Ionicons'`,
  "react":`export const useRef=x=>({current:x}),useEffect=()=>{},useState=x=>[x,()=>{}]`,
  "react/jsx-runtime":`export const jsx=(type,props)=>({type,props}),jsxs=jsx,Fragment='Fragment'`,
  "react-native":`export const AccessibilityInfo={},Alert={},Animated={},Easing={},Image='Image',Platform={OS:'android'},Pressable='Pressable',StyleSheet={create:x=>x},Switch='Switch',Text='Text',View='View'`,
  "expo-image":`export const Image='Image'`,"expo-router":`export const useSegments=()=>[]`,"react-native-safe-area-context":`export const useSafeAreaInsets=()=>({})`,
  "react-native-svg":`export default 'Svg';export const Defs='Defs',Ellipse='Ellipse',LinearGradient='LinearGradient',Path='Path',RadialGradient='RadialGradient',Stop='Stop'`,
  "../lib/theme":`export const C=new Proxy({},{get:()=>''}),FONT={},s={}`,
 };
 const built=await build({entryPoints:[path.resolve('src/components/ui.tsx')],bundle:true,platform:'node',format:'cjs',jsx:'automatic',write:false,loader:{'.png':'dataurl'},plugins:[{name:'mock',setup(b){b.onResolve({filter:/.*/},a=>mocks[a.path]?{path:a.path,namespace:'mock'}:null);b.onLoad({filter:/.*/,namespace:'mock'},a=>({contents:mocks[a.path],loader:'js'}));}}]});
 const m=new Module(path.resolve('icon-fixture.cjs'),module) as NodeModule & {_compile:(s:string,p:string)=>void};m.filename=path.resolve('icon-fixture.cjs');m._compile(built.outputFiles[0].text,m.filename);return m.exports as typeof import('../src/components/ui');
}
test('장식 아이콘은 접근성 트리에서 숨기고 버튼 이름은 유지한다',async()=>{
 const x=await ui();const icon=x.Icon({name:'images-outline'}) as any;
 assert.equal(icon.props.accessible,false);assert.equal(icon.props.accessibilityElementsHidden,true);assert.equal(icon.props.importantForAccessibility,'no-hide-descendants');assert.equal(icon.props['aria-hidden'],true);
 const button=x.Button({title:'사진 바꾸기',icon:'images-outline',onPress:()=>{}}) as any;assert.equal(button.props.accessibilityLabel,'사진 바꾸기');assert.equal(button.props.accessibilityRole,'button');
 const only=x.Button({title:'',icon:'close',onPress:()=>{}}) as any;assert.equal(only.props.accessibilityLabel,'close');
});
test('아이콘만 있는 직접 버튼은 이름을 갖고 사진 버튼은 명시 이름을 갖는다',async()=>{
 const fs=await import('node:fs'),p=await import('node:path'),parser=await import('@babel/parser');const missing:string[]=[];let namedPhoto=false;
 const visitDir=(dir:string)=>{for(const e of fs.readdirSync(dir,{withFileTypes:true})){const file=p.join(dir,e.name);if(e.isDirectory())visitDir(file);else if(file.endsWith('.tsx')){
  const tree=parser.parse(fs.readFileSync(file,'utf8'),{sourceType:'module',plugins:['typescript','jsx']});
  const visit=(n:any)=>{if(!n||typeof n!=='object')return;if(n.type==='JSXElement'&&n.openingElement.name.name==='Pressable'){
   const attrs=n.openingElement.attributes,label=attrs.find((a:any)=>a.name?.name==='accessibilityLabel');let hasIcon=false,hasText=false;
   const scan=(v:any)=>{if(!v||typeof v!=='object')return;if(v.type==='JSXOpeningElement'&&v.name?.name==='Icon')hasIcon=true;if(v.type==='JSXOpeningElement'&&v.name?.name==='Text')hasText=true;for(const x of Object.values(v))if(Array.isArray(x))x.forEach(scan);else if(x&&typeof x==='object')scan(x)};n.children.forEach(scan);
   if(hasIcon&&!hasText&&!label)missing.push(`${file}:${n.loc.start.line}`);if(label?.value?.value==='사진 바꾸기' || (n.openingElement.name.name==='Pressable' && attrs.some((a:any)=>a.name?.name==='accessibilityLabel'&&a.value?.expression?.value==='사진 바꾸기')))namedPhoto=true;
  }for(const x of Object.values(n))if(Array.isArray(x))x.forEach(visit);else if(x&&typeof x==='object'&&(x as any).type)visit(x)};visit(tree);
 }}};visitDir('src');assert.deepEqual(missing,[]);assert.ok(namedPhoto,'사진 바꾸기 버튼은 명시 이름이 있어야 한다');
});
test('아이콘 글꼴은 공용 Icon으로만 그려 화면 읽기 이름 앞에 빈 글자가 붙지 않는다 (C-02)',async()=>{
 // C-02: 이름 없는 Pressable은 Android에서 자식 글자를 ", "로 이어 이름을 만든다. 아이콘 글꼴 글자가 숨겨지지 않으면
 // 읽을 수 없는 사설 영역 문자가 맨 앞에 붙어 ", 사진 바꾸기"처럼 들린다. 공용 Icon만 그 글자를 숨기므로 직접 import를 막는다.
 const fs=await import('node:fs'),p=await import('node:path');const direct:string[]=[];
 const walk=(dir:string)=>{for(const e of fs.readdirSync(dir,{withFileTypes:true})){const file=p.join(dir,e.name);if(e.isDirectory())walk(file);else if(/\.(tsx?|jsx?)$/.test(file)&&!file.endsWith(p.join('components','ui.tsx'))&&/from\s+["']@expo\/vector-icons/.test(fs.readFileSync(file,'utf8')))direct.push(file);}};
 walk('src');assert.deepEqual(direct,[]);
});
